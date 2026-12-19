#!/usr/bin/env python3
"""Live demo dashboard and runtime mode switcher (T42).

Read-only by design: it tails the CSV files the controller already writes and
never opens its own P4Runtime connection, so it cannot steal mastership from
``controller/main.py``.

Data sources (all optional, whatever exists is shown):
  port_stats.csv      per-port tx counters  -> pps / kbit/s per port (uplinks labelled)
  lb_events.csv       lb_event_counter      -> cumulative value and rate per event
  register_stats.csv  T41 register telemetry (port_util / path_util / best_hop / best_util)
  failover.csv        T16 failover events
If ``register_stats.csv`` is missing, registers can instead be read over bmv2
Thrift (``simple_switch_CLI``, read-only) with ``--registers thrift``
(``auto`` does this when ``run/switches.json`` and ``simple_switch_CLI`` exist).

Mode switching goes through the controller's local control API (T13,
``127.0.0.1:50099``, one JSON object per line).  When the controller was started
without it, the dashboard stays in read-only mode and says so.

  python3 -m controller.dashboard                      # Web UI on http://127.0.0.1:8099/
  python3 -m controller.dashboard --tui                # terminal mode (ecmp/flowlet/ca + Enter)
  python3 -m controller.dashboard --once --json        # one snapshot to stdout
  python3 -m controller.dashboard --latest             # newest results/<name>_<mode>/<stamp>/
"""
import argparse
import collections
import csv
import glob
import io
import json
import os
import re
import shutil
import socket
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if REPO not in sys.path:
    sys.path.insert(0, REPO)

from common import bmv2_cli  # noqa: E402
from common.topo import Topology  # noqa: E402
from controller import constants as C  # noqa: E402

DEFAULT_CTRL_ADDR = "127.0.0.1:50099"   # same default as the T13 control API
DEFAULT_HTTP_PORT = 8099
DEFAULT_TOPO = os.path.join(REPO, "configs", "topologies", "leafspine_4x2.json")
HISTORY_LEN = 120
MAX_FAILOVER_ROWS = 50
MAX_BEST_HOP_CHANGES = 30
LEAF_REGISTERS = ("port_util", "path_util", "best_hop", "best_util")
SPINE_REGISTERS = ("port_util",)

PORT_STATS = "port_stats.csv"
LB_EVENTS = "lb_events.csv"
REGISTER_STATS = "register_stats.csv"
FAILOVER = "failover.csv"


# --------------------------------------------------------------------------- CSV
class CsvTail:
    """Incrementally read new complete rows of a CSV file that is still growing.

    A partially written last line is left for the next poll.  When the file is
    replaced or truncated (a new controller run), reading restarts from the top
    and ``poll()`` reports ``reset=True``.
    """

    def __init__(self, path):
        self.path = path
        self.offset = 0
        self.header = None
        self.ident = None
        self.last_growth = None   # file mtime when new rows were last read

    def poll(self):
        """Return ``(rows, reset)``; rows are dicts keyed by the header."""
        try:
            st = os.stat(self.path)
        except OSError:
            reset = self.header is not None
            self.offset, self.header, self.ident = 0, None, None
            return [], reset
        ident = (st.st_dev, st.st_ino)
        reset = False
        if self.header is not None and (ident != self.ident or st.st_size < self.offset):
            self.offset, self.header = 0, None
            reset = True
        self.ident = ident
        if st.st_size == self.offset:
            return [], reset
        with open(self.path, "rb") as f:
            f.seek(self.offset)
            chunk = f.read()
        end = chunk.rfind(b"\n")
        if end < 0:
            return [], reset
        self.offset += end + 1
        self.last_growth = st.st_mtime
        lines = chunk[:end + 1].decode("utf-8", errors="replace").splitlines()
        rows = []
        for rec in csv.reader(io.StringIO("\n".join(lines))):
            if not rec:
                continue
            if self.header is None:
                self.header = rec
                continue
            if len(rec) != len(self.header):
                continue
            rows.append(dict(zip(self.header, rec)))
        return rows, reset


def _num(s, cast=float, default=None):
    try:
        return cast(s)
    except (TypeError, ValueError):
        return default


# ------------------------------------------------------------------ topology
class Labels:
    """Human-readable names for ports and best_hop values (works without topo)."""

    def __init__(self, topo=None):
        self.topo = topo
        self.port_peer = {}      # (switch, port) -> neighbour name
        self.uplinks = {}        # leaf -> {port: spine}
        if topo is None:
            return
        for link in topo.links:
            if link.a_port is not None:
                self.port_peer[(link.a, link.a_port)] = link.b
            if link.b_port is not None:
                self.port_peer[(link.b, link.b_port)] = link.a
        for leaf in topo.leaves():
            self.uplinks[leaf] = {p: sp for sp, p in topo.uplinks(leaf)}

    def peer(self, sw, port):
        return self.port_peer.get((sw, port))

    def is_uplink(self, sw, port):
        return port in self.uplinks.get(sw, {})

    def role(self, sw):
        if self.topo is not None and sw in self.topo.switches:
            return self.topo.switches[sw]["role"]
        return "spine" if sw.startswith("spine") else "leaf"

    def switch_order(self, names):
        def key(n):
            m = re.match(r"([a-z]+)(\d+)$", n)
            return (0 if n.startswith("leaf") else 1, m.group(1) if m else n,
                    int(m.group(2)) if m else 0, n)
        return sorted(names, key=key)


def expand_registers(sw, regs, topo):
    """Raw register arrays -> rows shaped like T41's ``register_stats.csv``."""
    rows = []
    if topo is None or sw not in topo.switches:
        for reg, vals in regs.items():
            for idx, val in enumerate(vals):
                if val:
                    rows.append({"switch": sw, "register": reg, "index": idx,
                                 "key": "idx=%d" % idx, "value": val})
        return rows
    is_leaf = topo.switches[sw]["role"] == "leaf"
    if is_leaf:
        ports = [topo.hosts[h]["port"] for h in topo.hosts_of_leaf(sw)]
        ports += [p for _, p in topo.uplinks(sw)]
    else:
        ports = [topo.port_towards(sw, lf) for lf in topo.leaves()]
    pu = regs.get("port_util")
    if pu is not None:
        for p in sorted(ports):
            if p < len(pu):
                rows.append({"switch": sw, "register": "port_util", "index": p,
                             "key": "port=%d" % p, "value": pu[p]})
    if not is_leaf:
        return rows
    first_up = topo.switches[sw]["first_uplink_port"]
    for dst in topo.leaves():
        if dst == sw:
            continue
        dst_id = topo.leaf_id(dst)
        path = regs.get("path_util")
        if path is not None:
            for _, port in topo.uplinks(sw):
                idx = dst_id * C.MAX_SPINES + (port - first_up)
                if idx < len(path):
                    rows.append({"switch": sw, "register": "path_util", "index": idx,
                                 "key": "dst=%s,uplink=%d" % (dst, port), "value": path[idx]})
        for reg in ("best_hop", "best_util"):
            arr = regs.get(reg)
            if arr is not None and dst_id < len(arr):
                rows.append({"switch": sw, "register": reg, "index": dst_id,
                             "key": "dst=%s" % dst, "value": arr[dst_id]})
    return rows


def parse_register_dump(output, registers):
    """Parse several ``register_read <name>`` outputs from one CLI session."""
    parsed = {}
    for reg in registers:
        m = re.search(r"(?:^|[\s.])%s\s*=\s*([0-9,\s-]*)$" % re.escape(reg), output, re.M)
        if m:
            parsed[reg] = [int(x) for x in m.group(1).replace(" ", "").split(",") if x]
    return parsed


def thrift_register_reader(thrift_port, registers):
    out = bmv2_cli.run_cli(thrift_port, ["register_read %s" % r for r in registers], timeout=5)
    return parse_register_dump(out, registers)


class ThriftRegisterSource:
    """Read-only register polling over bmv2 Thrift (fallback when T41 CSV is absent)."""

    def __init__(self, topo, switches_path, reader=thrift_register_reader):
        with open(switches_path) as f:
            self.sw_info = json.load(f)
        self.topo = topo
        self.reader = reader
        self.errors = {}

    def poll(self):
        rows = []
        for sw, info in sorted(self.sw_info.items()):
            role = self.topo.switches[sw]["role"] if self.topo and sw in self.topo.switches \
                else ("spine" if sw.startswith("spine") else "leaf")
            regs = LEAF_REGISTERS if role == "leaf" else SPINE_REGISTERS
            try:
                raw = self.reader(int(info["thrift_port"]), regs)
                if not raw:
                    raise RuntimeError("no register in simple_switch_CLI output")
                self.errors.pop(sw, None)
            except Exception as exc:  # switch gone / CLI timeout: keep the rest alive
                self.errors[sw] = str(exc)
                continue
            rows.extend(expand_registers(sw, raw, self.topo))
        return rows


class BackgroundRegisterSource(threading.Thread):
    """Runs a register source on its own cadence so slow ``simple_switch_CLI``
    calls (~0.3 s each) never delay the CSV refresh or a mode switch."""

    def __init__(self, source, interval_s=2.0):
        super().__init__(daemon=True, name="dashboard-registers")
        self.source = source
        self.interval_s = interval_s
        self.active = threading.Event()      # cleared while register_stats.csv is used
        self.active.set()
        self.stop_event = threading.Event()
        self._lock = threading.Lock()
        self._rows = None

    @property
    def errors(self):
        return self.source.errors

    def run(self):
        while not self.stop_event.is_set():
            if self.active.is_set():
                rows = self.source.poll()
                with self._lock:
                    self._rows = rows
            self.stop_event.wait(self.interval_s)

    def poll(self):
        """Return the newest batch once (``None`` when nothing new)."""
        with self._lock:
            rows, self._rows = self._rows, None
        return rows

    def stop(self):
        self.stop_event.set()


# ------------------------------------------------------------------- control
class ControlClient:
    """Client for the T13 controller control API (JSON line request/response)."""

    def __init__(self, addr=DEFAULT_CTRL_ADDR, timeout=1.0):
        host, port = addr.rsplit(":", 1)
        self.addr = addr
        self.host, self.port = host, int(port)
        self.timeout = timeout

    def request(self, payload, timeout=None):
        timeout = self.timeout if timeout is None else timeout
        with socket.create_connection((self.host, self.port), timeout=timeout) as s:
            s.settimeout(timeout)
            s.sendall((json.dumps(payload) + "\n").encode("utf-8"))
            data = b""
            while not data.endswith(b"\n"):
                chunk = s.recv(65536)
                if not chunk:
                    break
                data += chunk
        if not data:
            raise RuntimeError("empty response from controller %s" % self.addr)
        try:
            return json.loads(data.decode("utf-8"))
        except ValueError as exc:
            raise RuntimeError("bad reply from controller %s: %s" % (self.addr, exc))

    def status(self):
        """Return ``{"available": bool, ...}``; never raises.

        ``busy`` is set when the API exists but did not answer in time (T13 serves
        one client at a time, e.g. while a set_mode is reprogramming switches).
        """
        try:
            resp = self.request({"cmd": "status"})
        except socket.timeout as exc:
            return {"available": False, "busy": True, "addr": self.addr,
                    "error": "timed out: %s" % exc}
        except (OSError, RuntimeError) as exc:
            return {"available": False, "addr": self.addr, "error": str(exc)}
        if not resp.get("ok"):
            return {"available": False, "addr": self.addr,
                    "error": resp.get("error", "status failed")}
        return {"available": True, "addr": self.addr, "mode": resp.get("mode"),
                "probes_active": resp.get("probes_active"),
                "switches": resp.get("switches", [])}

    def set_mode(self, mode, switch=None):
        resp = self.request({"cmd": "set_mode", "mode": mode, "switch": switch}, timeout=10.0)
        if not resp.get("ok"):
            raise RuntimeError(resp.get("error", "set_mode failed"))
        return resp


NO_CONTROL_HINT = ("read-only: no controller control API at %s. Mode switching needs the "
                   "T13 control API (controller/main.py --ctrl-addr %s); monitoring still works.")


# --------------------------------------------------------------------- state
class DashboardState:
    """Aggregates CSV rows into the snapshot served to the UI.  Not thread-safe."""

    def __init__(self, labels=None):
        self.labels = labels or Labels()
        self.reset_all()

    def reset_all(self):
        self.ports = {}       # (sw, port) -> dict
        self.events = {}      # (sw, event) -> dict
        self.registers = {}   # (sw, reg, key) -> dict
        self.failovers = []
        self.best_hop_changes = collections.deque(maxlen=MAX_BEST_HOP_CHANGES)
        self.last_t = {}      # stream ("ports" / "events") -> newest time_s seen
        self.sample_time = None

    def reset_registers(self):
        self.registers = {}

    def _advance(self, stream, t):
        """Track ``time_s`` per CSV; a jump backwards means the monitor restarted.

        Per stream, because one poll reads port_stats.csv up to "now" before
        lb_events.csv starts again from its own first sample.
        """
        last = self.last_t.get(stream)
        if last is not None and t + 1.0 < last:
            self.reset_all()
            last = None
        self.last_t[stream] = t if last is None else max(last, t)
        self.sample_time = max(self.last_t.values())

    def ingest_ports(self, rows):
        for r in rows:
            t = _num(r.get("time_s"))
            port = _num(r.get("port"), int)
            pkts = _num(r.get("tx_packets"), int)
            nbytes = _num(r.get("tx_bytes"), int)
            if None in (t, port, pkts, nbytes):
                continue
            self._advance("ports", t)
            key = (r["switch"], port)
            cur = self.ports.get(key)
            if cur is None:
                self.ports[key] = {"t": t, "packets": pkts, "bytes": nbytes, "pps": None,
                                   "bps": None, "history": collections.deque(maxlen=HISTORY_LEN)}
                continue
            dt = t - cur["t"]
            if dt <= 0:
                continue
            if pkts < cur["packets"] or nbytes < cur["bytes"]:   # counter reset
                cur.update(t=t, packets=pkts, bytes=nbytes, pps=None, bps=None)
                continue
            cur["pps"] = (pkts - cur["packets"]) / dt
            cur["bps"] = (nbytes - cur["bytes"]) * 8.0 / dt
            cur.update(t=t, packets=pkts, bytes=nbytes)
            cur["history"].append(round(cur["pps"], 2))

    def ingest_events(self, rows):
        for r in rows:
            t = _num(r.get("time_s"))
            pkts = _num(r.get("packets"), int)
            if t is None or pkts is None:
                continue
            self._advance("events", t)
            key = (r["switch"], r["event"])
            cur = self.events.get(key)
            if cur is None or pkts < cur["packets"]:
                self.events[key] = {"t": t, "packets": pkts, "rate": None}
                continue
            dt = t - cur["t"]
            if dt > 0:
                cur["rate"] = (pkts - cur["packets"]) / dt
                cur.update(t=t, packets=pkts)

    def ingest_registers(self, rows, t=None):
        for r in rows:
            val = _num(r.get("value"), int)
            if val is None:
                continue
            rt = _num(r.get("time_s"), default=t)
            key = (r["switch"], r["register"], r["key"])
            prev = self.registers.get(key)
            if r["register"] == "best_hop" and prev is not None and prev["value"] \
                    and prev["value"] != val:   # 0 = not set yet: convergence, not a switch
                self.best_hop_changes.append({
                    "time_s": rt, "switch": r["switch"], "key": r["key"],
                    "old": prev["value"], "new": val,
                    "old_label": self.hop_label(r["switch"], prev["value"]),
                    "new_label": self.hop_label(r["switch"], val)})
            self.registers[key] = {"value": val, "index": _num(r.get("index"), int), "t": rt}

    def ingest_failover(self, rows):
        for r in rows:
            self.failovers.append({
                "event": r.get("event"), "link": r.get("link"), "detector": r.get("detector"),
                "fault_time_s": _num(r.get("fault_time_s")),
                "detect_time_s": _num(r.get("detect_time_s")),
                "update_done_time_s": _num(r.get("update_done_time_s")),
                "update_ms": _num(r.get("update_ms")),
                "affected_switches": [s for s in (r.get("affected_switches") or "").split(";")
                                      if s],
            })
        del self.failovers[:-MAX_FAILOVER_ROWS]

    def hop_label(self, sw, port):
        if not port:
            return "-"
        return self.labels.uplinks.get(sw, {}).get(port, "port %d" % port)

    def link_states(self):
        """Latest state per link from failover.csv: ``{link: "down"|"up"}``."""
        out = {}
        for ev in self.failovers:
            out[ev["link"]] = ev["event"]
        return out

    def snapshot(self):
        lab = self.labels
        switches = {}
        for (sw, port), cur in self.ports.items():
            switches.setdefault(sw, {"role": lab.role(sw), "ports": []})["ports"].append({
                "port": port, "peer": lab.peer(sw, port), "uplink": lab.is_uplink(sw, port),
                "tx_packets": cur["packets"], "tx_bytes": cur["bytes"],
                "pps": cur["pps"], "kbps": None if cur["bps"] is None else cur["bps"] / 1000.0,
                "history": list(cur["history"])})
        for sw in switches.values():
            sw["ports"].sort(key=lambda p: p["port"])

        events = {}
        for (sw, ev), cur in self.events.items():
            events.setdefault(sw, {})[ev] = {"packets": cur["packets"], "rate": cur["rate"]}
        event_names = [C.EVENTS[i] for i in sorted(C.EVENTS)]
        event_names += sorted({e for d in events.values() for e in d} - set(event_names))

        port_util, path_util, best_hop = {}, {}, {}
        for (sw, reg, key), cur in self.registers.items():
            kv = dict(p.split("=", 1) for p in key.split(",") if "=" in p)
            if reg == "port_util":
                port = cur["index"] if cur["index"] is not None else _num(kv.get("port"), int)
                port_util.setdefault(sw, []).append({"port": port, "peer": lab.peer(sw, port),
                                                     "value": cur["value"]})
            elif reg == "path_util":
                up = _num(kv.get("uplink"), int)
                path_util.setdefault(sw, []).append({
                    "dst": kv.get("dst", key), "uplink": up,
                    "spine": lab.uplinks.get(sw, {}).get(up), "value": cur["value"]})
            elif reg in ("best_hop", "best_util"):
                ent = best_hop.setdefault(sw, {}).setdefault(kv.get("dst", key),
                                                             {"dst": kv.get("dst", key)})
                if reg == "best_hop":
                    ent["port"] = cur["value"]
                    ent["spine"] = self.hop_label(sw, cur["value"])
                else:
                    ent["util"] = cur["value"]
        for rows in port_util.values():
            rows.sort(key=lambda x: x["port"] if x["port"] is not None else -1)
        for rows in path_util.values():
            rows.sort(key=lambda x: (x["dst"], x["uplink"] if x["uplink"] is not None else -1))
        best = {sw: sorted(v.values(), key=lambda x: x["dst"]) for sw, v in best_hop.items()}

        order = lab.switch_order(set(switches) | set(events) | set(port_util) | set(best))
        return {
            "sample_time_s": self.sample_time,
            "switch_order": order,
            "switches": switches,
            "events": events,
            "event_names": event_names,
            "registers": {"port_util": port_util, "path_util": path_util, "best_hop": best},
            "best_hop_changes": list(self.best_hop_changes)[::-1],
            "failover": self.failovers[::-1],
            "link_states": self.link_states(),
        }


# ------------------------------------------------------------------ dashboard
class Dashboard:
    """Owns the tails, optional register source and control client; thread-safe."""

    def __init__(self, data_dir, topo=None, control=None, register_source=None):
        self.data_dir = data_dir
        self.topo = topo
        self.control = control
        self.register_source = register_source
        self.state = DashboardState(Labels(topo))
        self.tails = {name: CsvTail(os.path.join(data_dir, name))
                      for name in (PORT_STATS, LB_EVENTS, REGISTER_STATS, FAILOVER)}
        self.control_status = {"available": False, "disabled": control is None}
        self.lock = threading.Lock()         # guards state / snapshot
        self.poll_lock = threading.Lock()    # serialises poll() (Poller vs. set_mode)
        self.last_poll = None
        self.last_message = None
        self.switching = threading.Event()   # set while a set_mode request is in flight
        self.status_misses = 0

    def _register_origin(self):
        if self.tails[REGISTER_STATS].header is not None:
            return "csv"
        if self.register_source is not None:
            return "thrift"
        return None

    def poll(self):
        with self.poll_lock:
            self._poll()

    def _poll(self):
        polled = {name: tail.poll() for name, tail in self.tails.items()}
        ctrl = None
        if self.control is not None and not self.switching.is_set():
            ctrl = self.control.status()
        use_thrift = self.register_source is not None and \
            self.tails[REGISTER_STATS].header is None
        if isinstance(self.register_source, BackgroundRegisterSource):
            (self.register_source.active.set if use_thrift
             else self.register_source.active.clear)()
        thrift_rows = self.register_source.poll() if use_thrift else None
        with self.lock:
            st = self.state
            if polled[PORT_STATS][1] or polled[LB_EVENTS][1]:
                st.reset_all()
            if polled[REGISTER_STATS][1]:
                st.reset_registers()
            if polled[FAILOVER][1]:
                st.failovers = []
            st.ingest_ports(polled[PORT_STATS][0])
            st.ingest_events(polled[LB_EVENTS][0])
            st.ingest_registers(polled[REGISTER_STATS][0])
            if thrift_rows:
                st.ingest_registers(thrift_rows, t=st.sample_time)
            st.ingest_failover(polled[FAILOVER][0])
            if ctrl is not None:
                # keep the last good status through a couple of "busy" timeouts so the
                # UI does not flap to read-only while the controller is reprogramming
                if ctrl.get("busy") and self.control_status.get("available") \
                        and self.status_misses < 3:
                    self.status_misses += 1
                else:
                    self.status_misses = 0
                    self.control_status = ctrl
            self.last_poll = time.time()

    def set_mode(self, mode, switch=None):
        if not isinstance(mode, str) or mode not in C.LB_MODES:
            raise ValueError("invalid mode %r (choose from %s)"
                             % (mode, ", ".join(sorted(C.LB_MODES))))
        if switch is not None and not isinstance(switch, str):
            raise ValueError("invalid switch %r" % (switch,))
        if self.control is None:
            raise PermissionError("control disabled (--no-control): dashboard is read-only")
        self.switching.set()
        try:
            resp = self.control.set_mode(mode, switch)
        except socket.timeout as exc:
            raise TimeoutError("controller %s did not answer in time (%s); the mode change "
                               "may still be applied, check the status" % (self.control.addr, exc))
        except OSError as exc:
            raise PermissionError(NO_CONTROL_HINT % (self.control.addr, self.control.addr)
                                  + " (%s)" % exc)
        finally:
            self.switching.clear()
        with self.lock:
            self.last_message = "mode set to %s (%s) at %s" % (
                resp.get("mode", mode), resp.get("switch", switch or "all"),
                time.strftime("%H:%M:%S"))
        self.poll()
        return resp

    def snapshot(self):
        with self.lock:
            snap = self.state.snapshot()
            ages = [t.last_growth for t in self.tails.values() if t.last_growth]
            ctrl = dict(self.control_status)
            ctrl["busy"] = bool(ctrl.get("busy")) or self.status_misses > 0 \
                or self.switching.is_set()
            if self.control is None:
                ctrl["hint"] = "control disabled (--no-control): read-only monitoring"
            elif not ctrl.get("available") and ctrl["busy"]:
                ctrl["hint"] = ("controller control API at %s is not answering (busy or "
                                "stuck); retrying" % self.control.addr)
            elif not ctrl.get("available"):
                ctrl["hint"] = NO_CONTROL_HINT % (self.control.addr, self.control.addr)
            snap.update({
                "data_dir": self.data_dir,
                "topology": self.topo.name if self.topo else None,
                "files": {n: t.header is not None for n, t in self.tails.items()},
                "data_age_s": round(time.time() - max(ages), 1) if ages else None,
                "register_source": self._register_origin(),
                "register_errors": dict(self.register_source.errors)
                if self.register_source is not None else {},
                "control": ctrl,
                "modes": sorted(C.LB_MODES, key=C.LB_MODES.get),
                "message": self.last_message,
                "now": time.time(),
            })
            return snap


class Poller(threading.Thread):
    def __init__(self, dashboard, interval_s):
        super().__init__(daemon=True, name="dashboard-poll")
        self.dashboard = dashboard
        self.interval_s = interval_s
        self.stop_event = threading.Event()

    def run(self):
        while True:
            try:
                self.dashboard.poll()
            except Exception as exc:
                print("[dashboard] poll error: %s" % exc, file=sys.stderr, flush=True)
            if self.stop_event.wait(self.interval_s):
                break

    def stop(self):
        self.stop_event.set()


# ----------------------------------------------------------------------- HTTP
LOOPBACK_NAMES = ("127.0.0.1", "localhost", "::1")


def make_handler(dashboard, loopback_only=True):
    class Handler(BaseHTTPRequestHandler):
        server_version = "SDNDashboard/1.0"
        timeout = 10    # a stalled client cannot pin a handler thread forever

        def log_message(self, fmt, *args):  # keep the demo terminal quiet
            pass

        def _send(self, code, body, ctype="application/json"):
            data = body if isinstance(body, bytes) else json.dumps(body).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", ctype + "; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(data)

        def _host_ok(self):
            """Loopback binds only answer to loopback Host/Origin (blocks DNS rebinding)."""
            if not loopback_only:
                return True
            for hdr in ("Host", "Origin"):
                val = self.headers.get(hdr)
                if val is None:
                    continue
                if hdr == "Origin":
                    val = val.split("://", 1)[-1]
                host = val.rsplit("]", 1)[0].lstrip("[") if val.startswith("[") \
                    else val.rsplit(":", 1)[0]
                if host not in LOOPBACK_NAMES:
                    self._send(403, {"ok": False, "error": "%s %r not allowed" % (hdr, val)})
                    return False
            return True

        def do_GET(self):
            if not self._host_ok():
                return
            path = self.path.split("?", 1)[0]
            if path in ("/", "/index.html"):
                self._send(200, INDEX_HTML.encode("utf-8"), "text/html")
            elif path == "/api/state":
                self._send(200, dashboard.snapshot())
            else:
                self._send(404, {"ok": False, "error": "not found"})

        def do_POST(self):
            if not self._host_ok():
                return
            if self.path.split("?", 1)[0] != "/api/mode":
                self._send(404, {"ok": False, "error": "not found"})
                return
            # JSON-only so a cross-site form post cannot flip the mode (needs CORS preflight)
            if self.headers.get("Content-Type", "").split(";")[0].strip() != "application/json":
                self._send(415, {"ok": False, "error": "Content-Type must be application/json"})
                return
            try:
                length = int(self.headers.get("Content-Length") or 0)
                if not 0 <= length <= 4096:
                    raise ValueError("bad Content-Length")
                req = json.loads(self.rfile.read(length) or b"{}")
                mode = req.get("mode")
                switch = req.get("switch") or None
            except (ValueError, AttributeError):
                self._send(400, {"ok": False, "error": "bad JSON body"})
                return
            try:
                resp = dashboard.set_mode(mode, switch)
            except ValueError as exc:
                self._send(400, {"ok": False, "error": str(exc)})
            except PermissionError as exc:
                self._send(503, {"ok": False, "error": str(exc)})
            except TimeoutError as exc:
                self._send(504, {"ok": False, "error": str(exc)})
            except Exception as exc:
                self._send(502, {"ok": False, "error": str(exc)})
            else:
                self._send(200, {"ok": True, "mode": resp.get("mode", mode),
                                 "switch": resp.get("switch", switch or "all")})
    return Handler


def make_server(dashboard, host="127.0.0.1", port=DEFAULT_HTTP_PORT):
    srv = ThreadingHTTPServer((host, port),
                              make_handler(dashboard, loopback_only=host in LOOPBACK_NAMES))
    srv.daemon_threads = True
    return srv


# ----------------------------------------------------------------- text / TUI
def _fmt(v, nd=1):
    return "-" if v is None else ("%.*f" % (nd, v))


def render_text(snap, width=100):
    """Plain-text rendering of a snapshot (terminal mode and ``--once``)."""
    out = []
    ctrl = snap["control"]
    mode = ctrl.get("mode") if ctrl.get("available") else None
    out.append("SDN leaf-spine dashboard  topo=%s  data=%s  age=%ss  t=%ss" % (
        snap.get("topology") or "?", snap["data_dir"], _fmt(snap.get("data_age_s")),
        _fmt(snap.get("sample_time_s"))))
    if ctrl.get("available"):
        out.append("controller: mode=%s probes_active=%s (%s)" % (
            mode, ctrl.get("probes_active"), ctrl.get("addr")))
    else:
        out.append(ctrl.get("hint") or "controller: unavailable")
    if snap.get("message"):
        out.append(snap["message"])
    out.append("-" * min(width, 100))

    out.append("%-8s %-5s %-9s %10s %10s %12s" % ("switch", "port", "peer", "pps", "kbit/s",
                                                  "tx_packets"))
    for sw in snap["switch_order"]:
        info = snap["switches"].get(sw)
        if not info:
            continue
        for p in info["ports"]:
            if info["role"] == "leaf" and not p["uplink"] and p["peer"] is not None:
                continue   # host-facing leaf ports: keep the table to the fabric
            peer = ("->" + p["peer"]) if p["peer"] else ""
            out.append("%-8s %-5d %-9s %10s %10s %12d" % (
                sw, p["port"], peer, _fmt(p["pps"]), _fmt(p["kbps"]), p["tx_packets"]))

    if snap["events"]:
        out.append("")
        names = [e for e in snap["event_names"]
                 if any(e in d for d in snap["events"].values())]
        out.append("lb_event_counter (total / per s)")
        out.append("%-8s " % "switch" + " ".join("%16s" % n for n in names))
        for sw in snap["switch_order"]:
            d = snap["events"].get(sw)
            if not d:
                continue
            cells = []
            for n in names:
                e = d.get(n)
                cells.append("%16s" % ("-" if e is None else "%d/%s" % (e["packets"],
                                                                         _fmt(e["rate"], 0))))
            out.append("%-8s " % sw + " ".join(cells))

    regs = snap["registers"]
    if regs["best_hop"] or regs["port_util"]:
        out.append("")
        out.append("registers (source: %s; DRE bytes)" % snap.get("register_source"))
        for sw in snap["switch_order"]:
            bh = regs["best_hop"].get(sw)
            pu = regs["port_util"].get(sw)
            pa = regs["path_util"].get(sw)
            parts = []
            if pu:
                parts.append("port_util " + " ".join(
                    "p%s=%d" % (x["port"], x["value"]) for x in pu))
            if bh:
                parts.append("best_hop " + " ".join(
                    "%s:%s" % (x["dst"], x.get("spine", "-")) for x in bh))
            if pa:
                parts.append("path_util " + " ".join(
                    "%s/%s=%d" % (x["dst"], x["spine"] or x["uplink"], x["value"]) for x in pa))
            if parts:
                out.append("%-8s %s" % (sw, " | ".join(parts)))

    if snap["best_hop_changes"]:
        out.append("")
        out.append("best_hop changes (newest first)")
        for c in snap["best_hop_changes"][:5]:
            out.append("  t=%ss %s %s: %s -> %s" % (_fmt(c["time_s"]), c["switch"], c["key"],
                                                    c["old_label"], c["new_label"]))

    if snap["failover"]:
        out.append("")
        out.append("failover events (newest first)")
        for ev in snap["failover"][:8]:
            out.append("  %-4s %-14s %-8s detect=%s update=%sms switches=%s" % (
                ev["event"], ev["link"], ev["detector"],
                time.strftime("%H:%M:%S", time.localtime(ev["detect_time_s"]))
                if ev["detect_time_s"] else "-",
                _fmt(ev["update_ms"]), ",".join(ev["affected_switches"])))
    return "\n".join(out)


def run_tui(dashboard, interval_s):
    commands = collections.deque()
    if sys.stdin.isatty():
        def read_stdin():
            for line in sys.stdin:
                commands.append(line.strip())
        threading.Thread(target=read_stdin, daemon=True, name="tui-stdin").start()
    status = ""
    try:
        while True:
            while commands:
                cmd = commands.popleft().lower()
                if cmd in ("q", "quit", "exit"):
                    return
                mode = {"e": "ecmp", "f": "flowlet", "c": "ca"}.get(cmd, cmd)
                if not mode:
                    continue
                try:
                    dashboard.set_mode(mode)
                    status = "mode -> %s" % mode
                except Exception as exc:
                    status = "set-mode failed: %s" % exc
            dashboard.poll()
            cols = shutil.get_terminal_size((100, 40)).columns
            sys.stdout.write("\x1b[H\x1b[2J" + render_text(dashboard.snapshot(), cols) + "\n\n")
            sys.stdout.write("[ecmp|flowlet|ca|e|f|c] + Enter to switch mode, q to quit"
                             + ("   " + status if status else "") + "\n")
            sys.stdout.flush()
            time.sleep(interval_s)
    except KeyboardInterrupt:
        pass


# ------------------------------------------------------------------------ CLI
def latest_results_dir(root):
    """Newest ``<root>/<name>_<mode>/<stamp>/`` that has a port_stats.csv."""
    cands = glob.glob(os.path.join(root, "*", "*", PORT_STATS))
    if not cands:
        return None
    return os.path.dirname(max(cands, key=os.path.getmtime))


def resolve_topo(path, data_dir):
    """``--topo`` wins; else the run's own config.json; else the repo default."""
    if path:
        return Topology.load(path)
    cfg_path = os.path.join(data_dir, "config.json")
    try:
        with open(cfg_path) as f:
            rel = json.load(f).get("topology")
        if rel:
            cand = rel if os.path.isabs(rel) else os.path.join(REPO, rel)
            if os.path.exists(cand):
                return Topology.load(cand)
    except (OSError, ValueError):
        pass
    return Topology.load(DEFAULT_TOPO) if os.path.exists(DEFAULT_TOPO) else None


def build_parser():
    p = argparse.ArgumentParser(description="Live demo dashboard / runtime mode switcher (T42)")
    p.add_argument("--data-dir", default=os.path.join(REPO, "logs"),
                   help="directory with port_stats.csv etc. (controller --out-dir; default logs/)")
    p.add_argument("--latest", action="store_true",
                   help="use the newest results/<name>_<mode>/<stamp>/ instead of --data-dir")
    p.add_argument("--topo", default=None,
                   help="topology JSON (default: from <data-dir>/config.json, else leafspine_4x2)")
    p.add_argument("--switches", default=os.path.join(REPO, "run", "switches.json"))
    p.add_argument("--registers", choices=["auto", "csv", "thrift"], default="auto",
                   help="register source: csv = register_stats.csv only; thrift = read-only "
                        "simple_switch_CLI polling when the CSV is absent; "
                        "auto = thrift if available")
    p.add_argument("--ctrl-addr", default=DEFAULT_CTRL_ADDR,
                   help="controller control API host:port (T13; default %s)" % DEFAULT_CTRL_ADDR)
    p.add_argument("--no-control", action="store_true",
                   help="never contact the controller; read-only monitoring")
    p.add_argument("--host", default="127.0.0.1", help="HTTP bind address (default 127.0.0.1)")
    p.add_argument("--port", type=int, default=DEFAULT_HTTP_PORT)
    p.add_argument("--interval", type=float, default=1.0, help="refresh interval in seconds")
    p.add_argument("--tui", action="store_true", help="terminal mode instead of the Web UI")
    p.add_argument("--once", action="store_true", help="print one snapshot and exit")
    p.add_argument("--json", action="store_true", help="with --once: print JSON")
    return p


def build_dashboard(a):
    data_dir = a.data_dir
    if a.latest:
        data_dir = latest_results_dir(os.path.join(REPO, "results"))
        if data_dir is None:
            raise SystemExit("no results/<name>_<mode>/<stamp>/port_stats.csv found")
    topo = resolve_topo(a.topo, data_dir)
    reg_src = None
    if a.registers in ("auto", "thrift") and \
            not os.path.exists(os.path.join(data_dir, REGISTER_STATS)):
        usable = os.path.exists(a.switches) and shutil.which("simple_switch_CLI")
        if usable:
            reg_src = ThriftRegisterSource(topo, a.switches)
        elif a.registers == "thrift":
            raise SystemExit("--registers thrift needs %s and simple_switch_CLI" % a.switches)
    control = None if a.no_control else ControlClient(a.ctrl_addr)
    return Dashboard(data_dir, topo=topo, control=control, register_source=reg_src)


def main(argv=None):
    a = build_parser().parse_args(argv)
    dash = build_dashboard(a)
    if a.once:
        dash.poll()
        snap = dash.snapshot()
        print(json.dumps(snap, indent=2) if a.json else render_text(snap))
        return
    if dash.register_source is not None:
        dash.register_source = BackgroundRegisterSource(dash.register_source,
                                                        max(2.0, a.interval))
        dash.register_source.start()
    if a.tui:
        try:
            run_tui(dash, a.interval)
        finally:
            if dash.register_source is not None:
                dash.register_source.stop()
        return
    poller = Poller(dash, a.interval)
    poller.start()
    srv = make_server(dash, a.host, a.port)
    print("dashboard on http://%s:%d/  (data: %s)" % (a.host, srv.server_address[1],
                                                       dash.data_dir), flush=True)
    if a.host not in LOOPBACK_NAMES:
        print("WARNING: bound to %s; anyone who can reach it can switch modes" % a.host,
              flush=True)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        poller.stop()
        if isinstance(dash.register_source, BackgroundRegisterSource):
            dash.register_source.stop()
        srv.server_close()


INDEX_HTML = r"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>SDN leaf-spine dashboard</title>
<style>
:root{--bg:#0f1419;--panel:#171e26;--line:#2a3440;--fg:#d8dee6;--dim:#8592a0;
 --ecmp:#5b9bd5;--flowlet:#e0a03c;--ca:#4fbf8a;--bad:#e5534b;--good:#4fbf8a}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--fg);font:14px/1.4 system-ui,sans-serif}
header{display:flex;flex-wrap:wrap;gap:16px;align-items:center;padding:12px 18px;
 border-bottom:1px solid var(--line);background:var(--panel);position:sticky;top:0}
h1{font-size:17px;margin:0;font-weight:600}
h2{font-size:14px;margin:0 0 8px;color:var(--dim);font-weight:600;text-transform:uppercase;
 letter-spacing:.04em}
.mode{font-weight:700;padding:2px 10px;border-radius:4px;background:var(--line)}
.btn{border:1px solid var(--line);background:#1f2833;color:var(--fg);padding:6px 14px;
 border-radius:5px;cursor:pointer;font-weight:600}
.btn:hover:not(:disabled){border-color:var(--fg)}
.btn.on{color:#0f1419}
.btn:disabled{opacity:.4;cursor:not-allowed}
.btn[data-m=ecmp].on{background:var(--ecmp)}.btn[data-m=flowlet].on{background:var(--flowlet)}
.btn[data-m=ca].on{background:var(--ca)}
.dim{color:var(--dim)}.bad{color:var(--bad)}.good{color:var(--good)}
.note{padding:8px 18px;background:#2b2410;color:#f0cf7a;border-bottom:1px solid var(--line)}
main{display:grid;grid-template-columns:repeat(auto-fit,minmax(430px,1fr));gap:14px;padding:14px}
section{background:var(--panel);border:1px solid var(--line);border-radius:6px;padding:12px 14px}
table{border-collapse:collapse;width:100%;font-variant-numeric:tabular-nums}
th,td{padding:3px 6px;text-align:right;border-bottom:1px solid var(--line);white-space:nowrap}
th:first-child,td:first-child,td.l,th.l{text-align:left}
th{color:var(--dim);font-weight:500}
.bar{height:8px;background:var(--ecmp);border-radius:2px;min-width:1px}
svg.spark{width:120px;height:22px;vertical-align:middle}
svg.spark polyline{fill:none;stroke:var(--ca);stroke-width:1.5}
.cell{display:inline-block;min-width:36px;padding:1px 4px;border-radius:3px;text-align:center}
</style></head><body>
<header>
 <h1>Leaf-spine load balancing</h1>
 <span>mode <span id="mode" class="mode">?</span></span>
 <span id="buttons"></span>
 <span id="ctrl" class="dim"></span>
 <span id="meta" class="dim" style="margin-left:auto"></span>
</header>
<div id="note" class="note" hidden></div>
<main>
 <section style="grid-column:1/-1"><h2>Fabric port throughput (packets/s)</h2><div id="ports"></div></section>
 <section><h2>lb_event_counter (total, per s)</h2><div id="events"></div></section>
 <section><h2>best_hop (leaf → dst leaf)</h2><div id="besthop"></div><div id="bhchg"></div></section>
 <section><h2>path_util (leaf → dst via spine, DRE cost bytes)</h2><div id="pathutil"></div></section>
 <section><h2>port_util (DRE bytes)</h2><div id="portutil"></div></section>
 <section style="grid-column:1/-1"><h2>Failover events (failover.csv)</h2><div id="failover"></div></section>
</main>
<script>
"use strict";
const $=id=>document.getElementById(id);
function el(tag,attrs,...kids){const e=document.createElement(tag);
 for(const [k,v] of Object.entries(attrs||{})){if(k==="class")e.className=v;else if(k==="style")e.style.cssText=v;else e.setAttribute(k,v);}
 for(const k of kids){if(k==null)continue;e.append(k instanceof Node?k:document.createTextNode(String(k)));}return e;}
const f1=v=>v==null?"-":(Math.abs(v)>=100?v.toFixed(0):v.toFixed(1));
function table(head,rows){const t=el("table");t.append(el("tr",{},...head.map(h=>el("th",{},h))));
 for(const r of rows)t.append(el("tr",{},...r.map(c=>c instanceof Node&&c.tagName==="TD"?c:el("td",{},c))));return t;}
function spark(vals){const NS="http://www.w3.org/2000/svg",s=document.createElementNS(NS,"svg");
 s.setAttribute("class","spark");s.setAttribute("viewBox","0 0 120 22");s.setAttribute("preserveAspectRatio","none");
 if(vals.length>1){const mx=Math.max(1,...vals),pl=document.createElementNS(NS,"polyline");
  pl.setAttribute("points",vals.map((v,i)=>(i*120/(vals.length-1)).toFixed(1)+","+(21-v/mx*20).toFixed(1)).join(" "));s.append(pl);}
 return s;}
function heat(v,max){const a=max>0?Math.min(1,v/max):0;
 return el("span",{class:"cell",style:"background:rgba(229,83,75,"+(0.12+0.7*a).toFixed(2)+")"},v);}
let busy=false;
async function setMode(m){busy=true;render.last&&render(render.last);
 try{const r=await fetch("/api/mode",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({mode:m})});
  const j=await r.json();if(!j.ok)alert("set mode failed: "+j.error);}catch(e){alert(e);}
 busy=false;tick();}
function render(s){render.last=s;
 const c=s.control,avail=!!c.available;
 $("mode").textContent=avail?(c.mode||"?"):"unknown";
 $("mode").style.background=avail?`var(--${c.mode})`:"";$("mode").style.color=avail?"#0f1419":"";
 const b=$("buttons");b.replaceChildren(...s.modes.map(m=>{const x=el("button",{class:"btn"+(avail&&c.mode===m?" on":""),"data-m":m},m.toUpperCase());
  x.disabled=!avail||busy;x.title=avail?"switch all switches to "+m:(c.hint||"");x.onclick=()=>setMode(m);return x;}));
 $("ctrl").textContent=avail?`controller ${c.addr} · probes ${c.probes_active?"on":"off"}${c.busy?" · busy":""}`:(c.busy?"controller not answering":"read-only");
 $("meta").textContent=`${s.topology||""} · ${s.data_dir} · data age ${s.data_age_s==null?"-":s.data_age_s+"s"}`;
 const notes=[];if(!avail&&c.hint)notes.push(c.hint);if(s.message)notes.push(s.message);
 if(!s.files["port_stats.csv"])notes.push("waiting for port_stats.csv in "+s.data_dir);
 $("note").hidden=!notes.length;$("note").textContent=notes.join("  ·  ");
 // ports
 const rows=[];let maxp=1;
 for(const sw of s.switch_order){const i=s.switches[sw];if(!i)continue;for(const p of i.ports)if(p.pps)maxp=Math.max(maxp,p.pps);}
 const ls=s.link_states||{};
 for(const sw of s.switch_order){const i=s.switches[sw];if(!i)continue;
  for(const p of i.ports){if(i.role==="leaf"&&!p.uplink&&p.peer)continue;
   const link=i.role==="leaf"?`${sw}-${p.peer}`:`${p.peer}-${sw}`,st=ls[link];
   rows.push([sw,p.port,el("td",{class:"l"},p.peer?"→ "+p.peer:"",st==="down"?el("span",{class:"bad"}," ✖ down"):null),
    f1(p.pps),f1(p.kbps),p.tx_packets,
    el("td",{class:"l",style:"width:30%"},el("div",{class:"bar",style:`width:${(100*(p.pps||0)/maxp).toFixed(1)}%`})),
    el("td",{},spark(p.history))]);}}
 $("ports").replaceChildren(rows.length?table(["switch","port","peer","pps","kbit/s","tx pkts","",""],rows):el("p",{class:"dim"},"no port samples yet"));
 // events
 const names=s.event_names.filter(n=>Object.values(s.events).some(d=>n in d));
 $("events").replaceChildren(names.length?table(["switch",...names],s.switch_order.filter(sw=>s.events[sw]).map(sw=>[sw,...names.map(n=>{const e=s.events[sw][n];return e?`${e.packets} (${f1(e.rate)})`:"-";})])):el("p",{class:"dim"},"no lb_events.csv samples yet"));
 // registers
 const R=s.registers,src=s.register_source?`source: ${s.register_source}`:"no register source (needs register_stats.csv from T41, or --registers thrift)";
 const bh=s.switch_order.filter(sw=>R.best_hop[sw]);
 $("besthop").replaceChildren(el("p",{class:"dim"},src),bh.length?table(["leaf","dst","best hop","best_util"],bh.flatMap(sw=>R.best_hop[sw].map(x=>[sw,x.dst,x.spine??"-",x.util??"-"]))):"");
 $("bhchg").replaceChildren(s.best_hop_changes.length?el("div",{},el("h2",{style:"margin-top:10px"},"recent best_hop changes"),table(["t (s)","leaf","dst","from","to"],s.best_hop_changes.slice(0,8).map(x=>[f1(x.time_s),x.switch,x.key.replace("dst=",""),x.old_label,x.new_label]))):"");
 let mx=1;for(const v of Object.values(R.path_util))for(const x of v)mx=Math.max(mx,x.value);
 const pu=s.switch_order.filter(sw=>R.path_util[sw]);
 $("pathutil").replaceChildren(pu.length?table(["leaf","dst","via","path_util (bytes)"],pu.flatMap(sw=>R.path_util[sw].map(x=>[sw,x.dst,x.spine||("port "+x.uplink),el("td",{},heat(x.value,mx))]))):el("p",{class:"dim"},"-"));
 let mq=1;for(const v of Object.values(R.port_util))for(const x of v)mq=Math.max(mq,x.value);
 const qu=s.switch_order.filter(sw=>R.port_util[sw]);
 $("portutil").replaceChildren(qu.length?table(["switch","port","peer","port_util (bytes)"],qu.flatMap(sw=>R.port_util[sw].map(x=>[sw,x.port,el("td",{class:"l"},x.peer?"→ "+x.peer:""),el("td",{},heat(x.value,mq))]))):el("p",{class:"dim"},"-"));
 // failover
 const fmt=t=>t?new Date(t*1000).toLocaleTimeString():"-";
 $("failover").replaceChildren(s.failover.length?table(["event","link","detector","fault","detected","tables updated","update ms","switches"],s.failover.map(e=>[el("td",{class:e.event==="down"?"bad":"good"},e.event),e.link,e.detector,fmt(e.fault_time_s),fmt(e.detect_time_s),fmt(e.update_done_time_s),f1(e.update_ms),e.affected_switches.join(", ")])):el("p",{class:"dim"},"no failover events"));
}
async function tick(){try{const r=await fetch("/api/state",{cache:"no-store"});render(await r.json());}
 catch(e){$("note").hidden=false;$("note").textContent="dashboard server unreachable: "+e;}}
tick();setInterval(tick,1000);
</script></body></html>
"""


if __name__ == "__main__":
    main()
