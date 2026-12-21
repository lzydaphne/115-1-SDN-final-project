#!/usr/bin/env python3
"""P4Runtime controller for the leaf-spine fabric.

Startup:  push pipeline -> install routes / ECMP / multicast -> queue rates
          -> print "READY" (experiments/run_experiment.py waits for this line)
Runtime:  probe sender (CA mode), port-stats / event monitor, link failover.

  python3 -m controller.main --topo configs/topologies/leafspine_4x2.json \
      --switches run/switches.json --mode ca
"""
import argparse
import os
import signal
import sys
import threading

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, REPO)

import json  # noqa: E402

from common import bmv2_cli  # noqa: E402
from common.topo import Topology  # noqa: E402
from controller import constants as C  # noqa: E402
from controller import routing  # noqa: E402
from controller.cli import ControlServer, DEFAULT_CTRL_ADDR, read_counters_snapshot  # noqa: E402
from controller.failover import LinkFailoverManager  # noqa: E402
from controller.monitor import PortStatsMonitor  # noqa: E402
from controller.p4rt import SwitchClient, load_p4info  # noqa: E402
from controller.probe import ProbeSender  # noqa: E402


def parse_args():
    p = argparse.ArgumentParser()
    p.add_argument("--topo", required=True)
    p.add_argument("--switches", default=os.path.join(REPO, "run", "switches.json"),
                   help="written by topology/network.py")
    p.add_argument("--p4info", default=os.path.join(REPO, "build", "lb.p4info.txtpb"))
    p.add_argument("--bmv2-json", default=os.path.join(REPO, "build", "lb.json"))
    p.add_argument("--mode", choices=sorted(C.LB_MODES), default="ecmp")
    p.add_argument("--probe-interval-ms", type=float, default=None,
                   help="0 disables probes (default: 50 in ca mode, 0 in ecmp mode). "
                        "Probe load per leaf downlink = (leaves-1)/interval pps; "
                        "keep it well below the fabric rate_pps")
    p.add_argument("--monitor-interval-s", type=float, default=0.5)
    p.add_argument("--out-dir", default=os.path.join(REPO, "logs"),
                   help="where port_stats.csv / lb_events.csv / failover.csv are written")
    p.add_argument("--no-failover", action="store_true",
                   help="disable control-plane failover (CA then relies on data-plane failover only)")
    p.add_argument("--flowlet-timeout-ms", type=float, default=None,
                   help="flowlet gap threshold written to the flowlet_timeout_us register "
                        "(default: FLOWLET_TIMEOUT_US in p4src/include/defines.p4)")
    p.add_argument("--path-timeout-ms", type=float, default=None,
                   help="CA: a path with no probe for this long is dead (data-plane failover); "
                        "written to the path_timeout_us register (default: PATH_TIMEOUT_US)")
    p.add_argument("--no-cost-shift", action="store_true",
                   help="do not write port_cost_shift (CA sees utilisation only, not link capacity)")
    p.add_argument("--failover-interval-ms", type=float, default=50.0,
                   help="failover detector polling interval in ms (default: 50)")
    p.add_argument("--failover-detector", choices=["counter", "probe", "event"],
                   default="counter",
                   help="link failure detection method (default: counter)")
    p.add_argument("--failover-event-file", default=None,
                   help="JSONL failure event file when --failover-detector=event")
    p.add_argument("--ctrl-addr", default=DEFAULT_CTRL_ADDR,
                   help="localhost host:port for runtime CLI (default: %s; '' to disable)"
                        % DEFAULT_CTRL_ADDR)
    return p.parse_args()


def main():
    a = parse_args()
    topo = Topology.load(a.topo)
    with open(a.switches) as f:
        sw_info = json.load(f)
    p4info = load_p4info(a.p4info)
    os.makedirs(a.out_dir, exist_ok=True)

    clients = {}
    for sw in topo.switches:
        i = sw_info[sw]
        clients[sw] = SwitchClient(sw, i["grpc_port"], i["device_id"], i["thrift_port"],
                                   p4info, log_dir=a.out_dir)
        clients[sw].install_pipeline(a.p4info, a.bmv2_json)
    routing.install_all(clients, topo, a.mode, cost_shift=not a.no_cost_shift)
    for reg, ms in (("flowlet_timeout_us", a.flowlet_timeout_ms),
                    ("path_timeout_us", a.path_timeout_ms)):
        if ms is not None:
            for sw in topo.leaves():
                bmv2_cli.register_write(clients[sw].thrift_port, reg, 0, int(ms * 1000))

    threads = []
    probe_ms = a.probe_interval_ms if a.probe_interval_ms is not None else \
        (50.0 if a.mode == "ca" else 0.0)
    state_lock = threading.Lock()
    state = {"mode": a.mode, "probe_thread": None}
    if probe_ms > 0:
        state["probe_thread"] = ProbeSender([clients[l] for l in topo.leaves()], probe_ms / 1000.0)
        threads.append(state["probe_thread"])
    threads.append(PortStatsMonitor(clients, a.monitor_interval_s,
                                    os.path.join(a.out_dir, "port_stats.csv"),
                                    os.path.join(a.out_dir, "lb_events.csv"),
                                    topo=topo,
                                    registers_csv_path=os.path.join(a.out_dir, "register_stats.csv")))
    failover_mgr = None
    if not a.no_failover:
        failover_mgr = LinkFailoverManager(
            clients, topo,
            interval_s=a.failover_interval_ms / 1000.0,
            csv_path=os.path.join(a.out_dir, "failover.csv"),
            detector=a.failover_detector,
            event_file=a.failover_event_file,
            probes_active=probe_ms > 0,
        )
        threads.append(failover_mgr)

    def handle_ctrl_request(req):
        cmd = req.get("cmd")
        if cmd == "status":
            with state_lock:
                pt = state["probe_thread"]
                return {"ok": True, "mode": state["mode"],
                        "probes_active": pt is not None and pt.is_alive(),
                        "switches": sorted(clients)}
        if cmd == "set_mode":
            new_mode = req["mode"]
            if new_mode not in C.LB_MODES:
                return {"ok": False, "error": "invalid mode: %s" % new_mode}
            sw = req.get("switch")
            with state_lock:
                if sw:
                    if sw not in clients:
                        return {"ok": False, "error": "unknown switch: %s" % sw}
                    routing.set_switch_cfg(clients[sw], topo, sw, new_mode)
                else:
                    routing.set_mode(clients, topo, new_mode)
                    state["mode"] = new_mode
                    if a.probe_interval_ms is None:
                        pt = state["probe_thread"]
                        if new_mode == "ca" and (pt is None or not pt.is_alive()):
                            pt = ProbeSender([clients[l] for l in topo.leaves()], 0.05)
                            pt.start()
                            state["probe_thread"] = pt
                            if failover_mgr is not None:
                                failover_mgr.probes_active = True
                        elif new_mode != "ca" and pt is not None and pt.is_alive():
                            pt.stop()
                            state["probe_thread"] = None
                            if failover_mgr is not None:
                                failover_mgr.probes_active = False
            return {"ok": True, "mode": new_mode, "switch": sw or "all"}
        if cmd == "counters":
            return {"ok": True, "counters": read_counters_snapshot(
                clients, switch=req.get("switch"), counter=req.get("counter"))}
        return {"ok": False, "error": "unknown cmd: %s" % cmd}

    if a.ctrl_addr:
        threads.append(ControlServer(a.ctrl_addr, handle_ctrl_request))
    for t in threads:
        t.start()

    print("mode=%s probes=%sms switches=%d" % (a.mode, probe_ms, len(clients)))
    print("READY", flush=True)

    done = threading.Event()
    signal.signal(signal.SIGTERM, lambda *_: done.set())
    signal.signal(signal.SIGINT, lambda *_: done.set())
    done.wait()
    with state_lock:
        if state["probe_thread"] is not None:
            state["probe_thread"].stop()
    for t in threads:
        t.stop()
    for c in clients.values():
        c.shutdown()


if __name__ == "__main__":
    main()
