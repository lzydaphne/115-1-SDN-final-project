#!/usr/bin/env python3
"""Runtime control CLI and local control-API server (T13).

Allows switching ``lb_mode``, reading P4Runtime counters, and reading / writing /
resetting BMv2 registers while the network and controller are running, without
stealing P4Runtime mastership from ``controller/main.py``.

Examples:
  python3 -m controller.cli status
  python3 -m controller.cli set-mode ca
  python3 -m controller.cli counters --switch leaf1 --json
  python3 -m controller.cli reg-read leaf1 path_ts --index 8
  python3 -m controller.cli reg-write leaf1 port_util 3 42
  python3 -m controller.cli reg-reset leaf1 port_util
"""
import argparse
import json
import os
import socket
import sys
import threading

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if REPO not in sys.path:
    sys.path.insert(0, REPO)

from common import bmv2_cli  # noqa: E402
from common.topo import Topology  # noqa: E402
from controller import constants as C  # noqa: E402
from controller import routing  # noqa: E402
from controller.p4rt import SwitchClient, load_p4info  # noqa: E402

DEFAULT_CTRL_ADDR = "127.0.0.1:50099"

COUNTER_ALIASES = {
    "egress": C.CTR_EGRESS,
    "uplink": C.CTR_UPLINK_CHOICE,
    "events": C.CTR_EVENTS,
    C.CTR_EGRESS: C.CTR_EGRESS,
    C.CTR_UPLINK_CHOICE: C.CTR_UPLINK_CHOICE,
    C.CTR_EVENTS: C.CTR_EVENTS,
}


def parse_host_port(addr):
    host, port_s = addr.rsplit(":", 1)
    return host, int(port_s)


def read_counters_snapshot(clients, switch=None, counter=None):
    """Collect counter readings from ``clients`` into a JSON-serializable dict."""
    if switch is not None and switch not in clients:
        raise KeyError("unknown switch: %s" % switch)
    targets = [switch] if switch else sorted(clients)
    if counter in (None, "all"):
        ctr_names = [C.CTR_EGRESS, C.CTR_UPLINK_CHOICE, C.CTR_EVENTS]
    else:
        if counter not in COUNTER_ALIASES:
            raise ValueError("unknown counter: %s" % counter)
        ctr_names = [COUNTER_ALIASES[counter]]

    data = {}
    for sw in targets:
        sw_out = {}
        for cname in ctr_names:
            raw = clients[sw].read_counter(cname)
            if cname == C.CTR_EVENTS:
                sw_out[cname] = {
                    C.EVENTS.get(idx, str(idx)): pkts
                    for idx, (pkts, _) in sorted(raw.items())
                    if pkts
                }
            else:
                sw_out[cname] = {
                    str(idx): {"packets": pkts, "bytes": nbytes}
                    for idx, (pkts, nbytes) in sorted(raw.items())
                    if pkts or nbytes
                }
        data[sw] = sw_out
    return data


class ControlServer(threading.Thread):
    """Localhost JSON-line RPC server embedded in ``controller/main.py``.

    Binds synchronously in ``__init__`` so it is already accepting connections
    before ``controller/main.py`` prints ``READY``.
    """

    def __init__(self, addr, handler):
        super().__init__(daemon=True, name="ctrl-api")
        host, port = parse_host_port(addr)
        self.handler = handler
        self.stop_event = threading.Event()
        self._sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self._sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self._sock.bind((host, port))
        self._sock.listen(8)
        self._sock.settimeout(0.2)
        bound_host, bound_port = self._sock.getsockname()
        self.addr = "%s:%d" % (bound_host, bound_port)

    def _serve_client(self, conn):
        with conn:
            f_in = conn.makefile("r", encoding="utf-8")
            line = f_in.readline()
            if not line:
                return
            try:
                req = json.loads(line)
                resp = self.handler(req)
            except Exception as exc:
                resp = {"ok": False, "error": str(exc)}
            conn.sendall((json.dumps(resp) + "\n").encode("utf-8"))

    def run(self):
        try:
            while not self.stop_event.is_set():
                try:
                    conn, _ = self._sock.accept()
                except socket.timeout:
                    continue
                except OSError:
                    break
                self._serve_client(conn)
        finally:
            try:
                self._sock.close()
            except OSError:
                pass

    def stop(self):
        self.stop_event.set()
        try:
            self._sock.close()
        except OSError:
            pass


def send_control_request(addr, payload, timeout=5.0):
    """Send one JSON-line request to ``ControlServer`` and return parsed response."""
    host, port = parse_host_port(addr)
    with socket.create_connection((host, port), timeout=timeout) as s:
        s.settimeout(timeout)
        s.sendall((json.dumps(payload) + "\n").encode("utf-8"))
        data = b""
        while not data.endswith(b"\n"):
            chunk = s.recv(65536)
            if not chunk:
                break
            data += chunk
    if not data:
        raise RuntimeError("empty response from controller %s" % addr)
    resp = json.loads(data.decode("utf-8"))
    if not resp.get("ok"):
        raise RuntimeError(resp.get("error", "controller request failed"))
    return resp


def _load_switches(switches_path):
    with open(switches_path) as f:
        return json.load(f)


def _thrift_port(switches_path, switch):
    sw_info = _load_switches(switches_path)
    if switch not in sw_info:
        raise SystemExit("unknown switch '%s' (known: %s)"
                         % (switch, ", ".join(sorted(sw_info))))
    return int(sw_info[switch]["thrift_port"])


def _direct_clients(topo, switches_path, p4info_path, switch=None):
    sw_info = _load_switches(switches_path)
    p4info = load_p4info(p4info_path)
    targets = [switch] if switch else list(topo.switches)
    clients = {}
    for sw in targets:
        info = sw_info[sw]
        clients[sw] = SwitchClient(sw, info["grpc_port"], info["device_id"],
                                   info["thrift_port"], p4info)
    return clients


def _cmd_status(args):
    resp = send_control_request(args.ctrl_addr, {"cmd": "status"})
    if args.json:
        print(json.dumps(resp, indent=2))
    else:
        print("mode=%s probes_active=%s switches=%s" % (
            resp["mode"], resp["probes_active"], ",".join(resp["switches"])))


def _cmd_set_mode(args):
    if args.direct:
        topo = Topology.load(args.topo)
        clients = _direct_clients(topo, args.switches, args.p4info, args.switch)
        try:
            for c in clients.values():
                c.conn.MasterArbitrationUpdate()
            if args.switch:
                routing.set_switch_cfg(clients[args.switch], topo, args.switch, args.mode)
            else:
                routing.set_mode(clients, topo, args.mode)
        finally:
            for c in clients.values():
                c.shutdown()
        resp = {"ok": True, "mode": args.mode, "switch": args.switch or "all", "direct": True}
    else:
        resp = send_control_request(args.ctrl_addr, {
            "cmd": "set_mode", "mode": args.mode, "switch": args.switch,
        })
    if args.json:
        print(json.dumps(resp, indent=2))
    else:
        print("mode set to %s (target=%s)" % (resp["mode"], resp.get("switch", "all")))


def _cmd_counters(args):
    if args.direct:
        topo = Topology.load(args.topo)
        clients = _direct_clients(topo, args.switches, args.p4info, args.switch)
        try:
            data = read_counters_snapshot(clients, switch=args.switch, counter=args.counter)
        finally:
            for c in clients.values():
                c.shutdown()
    else:
        resp = send_control_request(args.ctrl_addr, {
            "cmd": "counters", "switch": args.switch, "counter": args.counter,
        })
        data = resp["counters"]

    if args.json:
        print(json.dumps(data, indent=2))
        return
    for sw, ctrs in sorted(data.items()):
        print("[%s]" % sw)
        for cname, entries in ctrs.items():
            if not entries:
                continue
            print("  %s:" % cname)
            for k, v in entries.items():
                if isinstance(v, dict):
                    print("    [%s] packets=%d bytes=%d" % (k, v["packets"], v["bytes"]))
                else:
                    print("    %s=%d" % (k, v))


def _cmd_reg_read(args):
    tp = _thrift_port(args.switches, args.switch)
    if args.index is not None:
        val = bmv2_cli.register_read(tp, args.register, args.index)
        out = {"switch": args.switch, "register": args.register,
               "index": args.index, "value": val}
        print(json.dumps(out) if args.json else "%s[%d] = %d" % (args.register, args.index, val))
    else:
        vals = bmv2_cli.register_read_all(tp, args.register)
        out = {"switch": args.switch, "register": args.register, "values": vals}
        if args.json:
            print(json.dumps(out))
        elif args.all:
            print("%s = %s" % (args.register, vals))
        else:
            nz = {i: v for i, v in enumerate(vals) if v != 0}
            print("%s (len=%d, nonzero=%s)" % (args.register, len(vals), nz))


def _cmd_reg_write(args):
    tp = _thrift_port(args.switches, args.switch)
    bmv2_cli.register_write(tp, args.register, args.index, args.value)
    out = {"ok": True, "switch": args.switch, "register": args.register,
           "index": args.index, "value": args.value}
    print(json.dumps(out) if args.json else "wrote %s.%s[%d] = %d" % (
        args.switch, args.register, args.index, args.value))


def _cmd_reg_reset(args):
    tp = _thrift_port(args.switches, args.switch)
    bmv2_cli.register_reset(tp, args.register)
    out = {"ok": True, "switch": args.switch, "register": args.register}
    print(json.dumps(out) if args.json else "reset %s.%s" % (args.switch, args.register))


def build_parser():
    p = argparse.ArgumentParser(description="Runtime control CLI for P4 leaf-spine controller")
    p.add_argument("--topo", default=os.path.join(REPO, "configs", "topologies", "leafspine_4x2.json"))
    p.add_argument("--switches", default=os.path.join(REPO, "run", "switches.json"))
    p.add_argument("--ctrl-addr", default=DEFAULT_CTRL_ADDR,
                   help="controller RPC address host:port (default: %s)" % DEFAULT_CTRL_ADDR)
    p.add_argument("--p4info", default=os.path.join(REPO, "build", "lb.p4info.txtpb"))
    p.add_argument("--json", action="store_true", help="output JSON")

    sub = p.add_subparsers(dest="command", required=True)

    sp = sub.add_parser("status", help="show live controller status")
    sp.set_defaults(func=_cmd_status)

    sp = sub.add_parser("set-mode", help="switch lb_mode at runtime")
    sp.add_argument("mode", choices=sorted(C.LB_MODES))
    sp.add_argument("--switch", default=None, help="target one switch (default: all)")
    sp.add_argument("--direct", action="store_true",
                    help="connect directly via P4Runtime instead of controller API")
    sp.set_defaults(func=_cmd_set_mode)

    sp = sub.add_parser("counters", help="read P4Runtime counters")
    sp.add_argument("--switch", default=None)
    sp.add_argument("--counter", default="all",
                    choices=["all", "egress", "uplink", "events",
                             C.CTR_EGRESS, C.CTR_UPLINK_CHOICE, C.CTR_EVENTS])
    sp.add_argument("--direct", action="store_true")
    sp.set_defaults(func=_cmd_counters)

    sp = sub.add_parser("reg-read", help="read a BMv2 register (or single index)")
    sp.add_argument("switch")
    sp.add_argument("register")
    sp.add_argument("--index", type=int, default=None)
    sp.add_argument("--all", action="store_true", help="print full array including zeros")
    sp.set_defaults(func=_cmd_reg_read)

    sp = sub.add_parser("reg-write", help="write a single BMv2 register element")
    sp.add_argument("switch")
    sp.add_argument("register")
    sp.add_argument("index", type=int)
    sp.add_argument("value", type=int)
    sp.set_defaults(func=_cmd_reg_write)

    sp = sub.add_parser("reg-reset", help="reset all elements of a BMv2 register to 0")
    sp.add_argument("switch")
    sp.add_argument("register")
    sp.set_defaults(func=_cmd_reg_reset)
    return p


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)
    args.func(args)


if __name__ == "__main__":
    main()
