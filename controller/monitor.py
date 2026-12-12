"""Periodic telemetry -> CSV (consumed by analysis/).

CSV schemas (docs/interfaces.md):
  port_stats.csv:     time_s, switch, port, tx_packets, tx_bytes      (cumulative)
  lb_events.csv:      time_s, switch, event, packets                   (cumulative)
  register_stats.csv: time_s, switch, register, index, key, value      (T41, contract issue #8)
"""
import csv
import re
import threading
import time

from common import bmv2_cli
from controller import constants as C

REGISTER_CSV_HEADER = ["time_s", "switch", "register", "index", "key", "value"]
LEAF_REGISTERS = ("port_util", "path_util", "best_hop", "best_util")
SPINE_REGISTERS = ("port_util",)


def read_switch_registers(thrift_port, registers):
    """Read multiple BMv2 register arrays in one ``simple_switch_CLI`` call."""
    if not registers:
        return {}
    out = bmv2_cli.run_cli(thrift_port, ["register_read %s" % r for r in registers])
    parsed = {}
    for reg in registers:
        pat = re.compile(r"(?:^|[\s.])%s\s*=\s*([0-9,\s-]+)$" % re.escape(reg), re.M)
        m = pat.search(out)
        if not m:
            raise RuntimeError("cannot parse register_read %s output:\n%s" % (reg, out))
        parsed[reg] = [int(x) for x in m.group(1).replace(" ", "").split(",") if x]
    return parsed


def _active_ports(topo, sw):
    if topo.switches[sw]["role"] == "leaf":
        host_ports = [topo.hosts[h]["port"] for h in topo.hosts_of_leaf(sw)]
        uplink_ports = [p for _, p in topo.uplinks(sw)]
        return sorted(host_ports + uplink_ports)
    return sorted(topo.port_towards(sw, lf) for lf in topo.leaves())


def extract_register_rows(now, sw, regs, topo):
    """Convert raw register arrays for ``sw`` into CSV rows."""
    rows = []
    if topo is None:
        for reg_name, vals in regs.items():
            for idx, val in enumerate(vals):
                if val:
                    rows.append([now, sw, reg_name, idx, "idx=%d" % idx, val])
        return rows

    port_util = regs.get("port_util")
    if port_util is not None:
        for port in _active_ports(topo, sw):
            if port < len(port_util):
                rows.append([now, sw, "port_util", port, "port=%d" % port, port_util[port]])

    if topo.switches[sw]["role"] != "leaf":
        return rows

    leaves = topo.leaves()
    first_up = topo.switches[sw]["first_uplink_port"]
    uplinks = topo.uplinks(sw)

    path_util = regs.get("path_util")
    if path_util is not None:
        for dst in leaves:
            if dst == sw:
                continue
            dst_id = topo.leaf_id(dst)
            for _, port in uplinks:
                u_idx = port - first_up
                idx = dst_id * C.MAX_SPINES + u_idx
                if idx < len(path_util):
                    rows.append([now, sw, "path_util", idx,
                                 "dst=%s,uplink=%d" % (dst, port), path_util[idx]])

    for reg_name in ("best_hop", "best_util"):
        arr = regs.get(reg_name)
        if arr is None:
            continue
        for dst in leaves:
            if dst == sw:
                continue
            dst_id = topo.leaf_id(dst)
            if dst_id < len(arr):
                rows.append([now, sw, reg_name, dst_id, "dst=%s" % dst, arr[dst_id]])
    return rows


class PortStatsMonitor(threading.Thread):
    def __init__(self, clients, interval_s, csv_path, events_csv_path=None,
                 topo=None, registers_csv_path=None, reg_reader=read_switch_registers):
        super().__init__(daemon=True, name="monitor")
        self.clients = clients
        self.interval_s = interval_s
        self.csv_path = csv_path
        self.events_csv_path = events_csv_path
        self.topo = topo
        self.registers_csv_path = registers_csv_path
        self.reg_reader = reg_reader
        self.stop_event = threading.Event()

    def _registers_for(self, sw):
        if self.topo is None or self.topo.switches[sw]["role"] == "leaf":
            return LEAF_REGISTERS
        return SPINE_REGISTERS

    def sample_once(self, now, port_w, ev_w=None, reg_w=None):
        """Take one telemetry snapshot across all switches."""
        for sw, client in self.clients.items():
            for port, (pkts, nbytes) in sorted(client.read_counter(C.CTR_EGRESS).items()):
                if pkts:
                    port_w.writerow([now, sw, port, pkts, nbytes])
            if ev_w:
                for idx, (pkts, _) in sorted(client.read_counter(C.CTR_EVENTS).items()):
                    if pkts:
                        ev_w.writerow([now, sw, C.EVENTS.get(idx, idx), pkts])
            if reg_w:
                try:
                    regs = self.reg_reader(client.thrift_port, self._registers_for(sw))
                    for row in extract_register_rows(now, sw, regs, self.topo):
                        reg_w.writerow(row)
                except Exception as exc:
                    if not self.stop_event.is_set():
                        print("[monitor] register read %s failed: %s" % (sw, exc), flush=True)

    def run(self):
        t0 = time.time()
        ev_f = open(self.events_csv_path, "w", newline="") if self.events_csv_path else None
        ev_w = csv.writer(ev_f) if ev_f else None
        if ev_w:
            ev_w.writerow(["time_s", "switch", "event", "packets"])
        reg_f = open(self.registers_csv_path, "w", newline="") if self.registers_csv_path else None
        reg_w = csv.writer(reg_f) if reg_f else None
        if reg_w:
            reg_w.writerow(REGISTER_CSV_HEADER)
        try:
            with open(self.csv_path, "w", newline="") as f:
                w = csv.writer(f)
                w.writerow(["time_s", "switch", "port", "tx_packets", "tx_bytes"])
                while not self.stop_event.wait(self.interval_s):
                    now = round(time.time() - t0, 3)
                    try:
                        self.sample_once(now, w, ev_w, reg_w)
                    except Exception as exc:
                        if self.stop_event.is_set():
                            break
                        print("[monitor] poll error: %s" % exc, flush=True)
                    f.flush()
                    if ev_f:
                        ev_f.flush()
                    if reg_f:
                        reg_f.flush()
        finally:
            if ev_f:
                ev_f.close()
            if reg_f:
                reg_f.close()

    def stop(self):
        self.stop_event.set()
