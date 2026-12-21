"""Control-plane fast failover (T16).

Monitors fabric links for failures (including ``tc netem loss 100%`` where
interfaces stay UP and ``operstate`` cannot detect outages) and updates leaf
forwarding tables via P4Runtime:
  - On the directly-attached leaf: MODIFY ``ecmp_bucket_to_port`` to remove
    dead uplinks.
  - On remote leaves: MODIFY ``ipv4_lpm`` for the affected destination leaf's
    /24 to ``forward_to_port`` toward a healthy spine (preserving full ECMP
    for traffic between unaffected leaves).
  - On link restoration: restore both ``ecmp_bucket_to_port`` and ``ipv4_lpm``.

Supported detectors (selectable via ``--failover-detector``):
  - ``counter`` (default): compares BMv2 ``egress_port_counter`` delta against
    peer Linux interface ``rx_packets`` delta. Works in all modes (ECMP /
    FLOWLET / CA) with zero probe overhead while links are healthy.
  - ``probe``: polls data-plane ``path_ts`` register via Thrift CLI (requires
    probes to be active).
  - ``event``: tails a JSONL event file (simulated hardware PORT_STATUS).
"""
import csv
import json
import os
import threading
import time

from common import bmv2_cli
from controller import constants as C
from controller import routing
from controller.p4rt import MODIFY
from controller.probe import build_probe

FAILOVER_CSV_HEADER = [
    "event", "link", "detector", "fault_time_s",
    "detect_time_s", "update_done_time_s", "update_ms", "affected_switches",
]


def read_sysfs_rx_packets(intf_name):
    """Return kernel rx_packets for ``intf_name``, or None if unavailable."""
    try:
        with open("/sys/class/net/%s/statistics/rx_packets" % intf_name) as f:
            return int(f.read().strip())
    except OSError:
        return None


def fabric_endpoints(topo):
    """Return canonical list of ``(leaf, leaf_port, spine, spine_port)``."""
    out = []
    for link in topo.fabric_links():
        if topo.switches[link.a]["role"] == "leaf":
            out.append((link.a, link.a_port, link.b, link.b_port))
        else:
            out.append((link.b, link.b_port, link.a, link.a_port))
    out.sort(key=lambda x: (topo.leaf_id(x[0]), topo.switches[x[2]]["spine_id"]))
    return out


def reconcile_routes(clients, topo, failed_links, applied_buckets, applied_lpm):
    """Bring leaf ECMP buckets and per-leaf LPM routes in line with ``failed_links``.

    ``failed_links`` is a set of ``(leaf, spine)`` pairs.
    Mutates ``applied_buckets`` ({leaf: tuple(ports)}) and ``applied_lpm``
    ({(src_leaf, dst_leaf): port_or_None}) in place.
    Returns sorted list of switches whose tables were updated.
    """
    updated = set()
    leaves = topo.leaves()
    for leaf in leaves:
        all_uplinks = topo.uplinks(leaf)
        live_uplinks = [(sp, p) for sp, p in all_uplinks if (leaf, sp) not in failed_links]
        live_ports = tuple(p for _, p in live_uplinks)

        if not live_ports:
            print("[failover] WARN: %s has no live uplinks" % leaf, flush=True)
        elif applied_buckets.get(leaf) != live_ports:
            routing.install_ecmp_buckets(clients[leaf], list(live_ports), update=MODIFY)
            applied_buckets[leaf] = live_ports
            updated.add(leaf)

        live_spine_set = {sp for sp, _ in live_uplinks}
        for dst_leaf in leaves:
            if dst_leaf == leaf:
                continue
            valid = [(sp, p) for sp, p in live_uplinks if (dst_leaf, sp) not in failed_links]
            key = (leaf, dst_leaf)
            if not valid:
                print("[failover] WARN: no live path %s -> %s" % (leaf, dst_leaf), flush=True)
                continue
            if {sp for sp, _ in valid} == live_spine_set:
                desired_port = None
            else:
                idx = (topo.leaf_id(leaf) - 1) % len(valid)
                desired_port = valid[idx][1]
            if applied_lpm.get(key) != desired_port:
                if desired_port is None:
                    routing.set_leaf_route_ecmp(clients[leaf], topo, dst_leaf, update=MODIFY)
                else:
                    routing.set_leaf_route_port(clients[leaf], topo, dst_leaf,
                                                desired_port, update=MODIFY)
                applied_lpm[key] = desired_port
                updated.add(leaf)
    return sorted(updated)


class CounterDetector:
    """Detect link blackholes by comparing BMv2 egress counters vs peer RX."""

    def __init__(self, topo, confirm_polls=2, min_tx_pkts=3, confirm_s=0.15,
                 rx_reader=read_sysfs_rx_packets):
        self.topo = topo
        self.endpoints = fabric_endpoints(topo)
        self.confirm_polls = confirm_polls
        self.min_tx_pkts = min_tx_pkts
        self.confirm_s = confirm_s
        self.rx_reader = rx_reader
        self._prev_tx = {}      # (sw, port) -> int
        self._prev_rx = {}      # intf_name -> int
        self._blackout = {}     # (leaf, spine, dir_idx) -> [since_mono, tx_sum, polls]
        self._down_rx = {}      # (leaf, spine) -> [seen_ls, seen_sl]

    def _read_all_rx(self):
        rx = {}
        for leaf, lport, spine, sport in self.endpoints:
            for sw, port in ((leaf, lport), (spine, sport)):
                intf = self.topo.intf_name(sw, port)
                rx[intf] = self.rx_reader(intf)
        return rx

    def _read_all_egress(self, clients):
        egress = {}
        for sw, client in clients.items():
            egress[sw] = client.read_counter(C.CTR_EGRESS)
        return egress

    def _direction_deltas(self, egress, rx_snap, tx_sw, tx_port, rx_sw, rx_port):
        tx_now = egress.get(tx_sw, {}).get(tx_port, (0, 0))[0]
        rx_intf = self.topo.intf_name(rx_sw, rx_port)
        rx_now = rx_snap.get(rx_intf)
        tx_key = (tx_sw, tx_port)
        tx_prev = self._prev_tx.get(tx_key)
        rx_prev = self._prev_rx.get(rx_intf)
        self._prev_tx[tx_key] = tx_now
        if rx_now is not None:
            self._prev_rx[rx_intf] = rx_now
        if tx_prev is None or rx_prev is None or rx_now is None:
            return None, None
        return max(0, tx_now - tx_prev), max(0, rx_now - rx_prev)

    def poll(self, clients, failed_links, now_mono):
        """Return list of ``(event, (leaf, spine), fault_time_s)`` transitions."""
        # Read peer RX strictly BEFORE BMv2 TX so packets traversing during the
        # snapshot appear in TX now and RX on the next poll (never RX-first /
        # TX-next, which would falsely trip when traffic stops).
        rx_snap = self._read_all_rx()
        egress = self._read_all_egress(clients)
        transitions = []
        for leaf, lport, spine, sport in self.endpoints:
            link_key = (leaf, spine)
            dirs = (
                (0, self._direction_deltas(egress, rx_snap, leaf, lport, spine, sport)),
                (1, self._direction_deltas(egress, rx_snap, spine, sport, leaf, lport)),
            )
            if link_key in failed_links:
                seen = self._down_rx.setdefault(link_key, [False, False])
                for idx, (_, d_rx) in dirs:
                    if d_rx is not None and d_rx > 0:
                        seen[idx] = True
                if seen[0] and seen[1]:
                    self._down_rx.pop(link_key, None)
                    for idx in (0, 1):
                        self._blackout.pop((leaf, spine, idx), None)
                    transitions.append(("up", link_key, None))
                continue

            tripped = False
            for idx, (d_tx, d_rx) in dirs:
                if d_tx is None or d_rx is None:
                    continue
                bkey = (leaf, spine, idx)
                if d_rx > 0:
                    self._blackout.pop(bkey, None)
                    continue
                if d_tx > 0:
                    st = self._blackout.get(bkey)
                    if st is None:
                        st = [now_mono, 0, 0]
                        self._blackout[bkey] = st
                    st[1] += d_tx
                    st[2] += 1
                st = self._blackout.get(bkey)
                if st is None or st[1] < self.min_tx_pkts:
                    continue
                if st[2] < self.confirm_polls and now_mono - st[0] < self.confirm_s - 1e-6:
                    continue
                # RX may have advanced while the switch RPCs were in flight.
                # Recheck only the suspected direction before changing routes.
                peer = (spine, sport) if idx == 0 else (leaf, lport)
                intf = self.topo.intf_name(*peer)
                latest = self.rx_reader(intf)
                if latest is None or latest != rx_snap[intf]:
                    self._blackout.pop(bkey, None)
                    self._prev_rx[intf] = latest
                    continue
                tripped = True
                break
            if tripped:
                self._down_rx[link_key] = [False, False]
                for idx in (0, 1):
                    self._blackout.pop((leaf, spine, idx), None)
                transitions.append(("down", link_key, None))
        return transitions


class ProbeRegisterDetector:
    """Detect link failures by polling data-plane ``path_ts`` registers."""

    def __init__(self, topo, stale_timeout_s=0.25,
                 reg_reader=bmv2_cli.register_read_all):
        self.topo = topo
        self.stale_timeout_s = stale_timeout_s
        self.reg_reader = reg_reader
        self._last_val = {}         # (leaf, spine, other_leaf) -> int
        self._last_change = {}      # (leaf, spine) -> float (monotonic)

    def poll(self, clients, failed_links, now_mono):
        transitions = []
        leaves = self.topo.leaves()
        for leaf in leaves:
            first_up = self.topo.switches[leaf]["first_uplink_port"]
            vals = self.reg_reader(clients[leaf].thrift_port, "path_ts")
            for spine, port in self.topo.uplinks(leaf):
                link_key = (leaf, spine)
                u_idx = port - first_up
                advanced = False
                for other in leaves:
                    if other == leaf:
                        continue
                    reg_idx = self.topo.leaf_id(other) * C.MAX_SPINES + u_idx
                    if reg_idx >= len(vals):
                        continue
                    v = vals[reg_idx]
                    k = (leaf, spine, other)
                    prev = self._last_val.get(k)
                    self._last_val[k] = v
                    if v > 0 and (prev is None or v != prev):
                        advanced = True
                if advanced:
                    self._last_change[link_key] = now_mono
                    if link_key in failed_links:
                        transitions.append(("up", link_key, None))
                elif link_key not in failed_links and link_key in self._last_change:
                    if now_mono - self._last_change[link_key] >= self.stale_timeout_s - 1e-6:
                        transitions.append(("down", link_key, None))
        return transitions


class EventFileDetector:
    """Watch a JSONL event file for simulated PORT_STATUS notifications."""

    def __init__(self, topo, event_file):
        self.topo = topo
        self.event_file = event_file
        self._offset = 0

    def _canonical(self, a, b):
        if self.topo.switches[a]["role"] == "leaf":
            return (a, b)
        return (b, a)

    def poll(self, clients, failed_links, now_mono):
        if not self.event_file or not os.path.exists(self.event_file):
            return []
        transitions = []
        with open(self.event_file) as f:
            f.seek(self._offset)
            for line in f:
                line = line.strip()
                if not line:
                    continue
                ev = json.loads(line)
                link_key = self._canonical(ev["link"][0], ev["link"][1])
                state = ev["state"]
                fault_t = ev.get("time_s")
                if state == "down" and link_key not in failed_links:
                    transitions.append(("down", link_key, fault_t))
                elif state == "up" and link_key in failed_links:
                    transitions.append(("up", link_key, fault_t))
            self._offset = f.tell()
        return transitions


class LinkFailoverManager(threading.Thread):
    """Poll fabric link health, update P4 tables on failure/recovery, log CSV."""

    def __init__(self, clients, topo, interval_s=0.05, csv_path=None,
                 detector="counter", event_file=None, probes_active=False,
                 recovery_probe_interval_s=0.2, rx_reader=read_sysfs_rx_packets,
                 reg_reader=bmv2_cli.register_read_all):
        super().__init__(daemon=True, name="failover")
        self.clients = clients
        self.topo = topo
        self.interval_s = interval_s
        self.csv_path = csv_path
        self.detector_name = detector
        self.probes_active = probes_active
        self.recovery_probe_interval_s = recovery_probe_interval_s
        self.stop_event = threading.Event()
        self.failed_links = set()

        self.applied_buckets = {
            leaf: tuple(p for _, p in topo.uplinks(leaf))
            for leaf in topo.leaves()
        }
        self.applied_lpm = {
            (src, dst): None
            for src in topo.leaves() for dst in topo.leaves() if src != dst
        }
        self._last_recovery_probe = 0.0
        self._probe_seq = 0

        if detector == "counter":
            self._detector = CounterDetector(
                topo, confirm_s=max(0.15, 3.0 * interval_s), rx_reader=rx_reader)
        elif detector == "probe":
            self._detector = ProbeRegisterDetector(topo, reg_reader=reg_reader)
        elif detector == "event":
            self._detector = EventFileDetector(topo, event_file)
        else:
            raise ValueError("unknown failover detector: %s" % detector)

    def _maybe_send_recovery_probes(self, now_mono):
        """While links are down in non-probe modes, inject sparse probes to detect recovery."""
        if not self.failed_links or self.probes_active or self.detector_name != "counter":
            return
        if now_mono - self._last_recovery_probe < self.recovery_probe_interval_s:
            return
        self._last_recovery_probe = now_mono
        leaves = self.topo.leaves()
        targets = set()
        for leaf, _ in self.failed_links:
            targets.add(leaf)
            for other in leaves:
                if other != leaf:
                    targets.add(other)
                    break
        pkt = build_probe(self._probe_seq)
        self._probe_seq += 1
        for leaf in sorted(targets):
            self.clients[leaf].packet_out(pkt)

    def _record_event(self, writer, fh, event, link_key, fault_t, detect_t, done_t, switches):
        if writer is None:
            return
        writer.writerow([
            event,
            "%s-%s" % link_key,
            self.detector_name,
            "" if fault_t is None else ("%.6f" % fault_t),
            "%.6f" % detect_t,
            "%.6f" % done_t,
            "%.3f" % ((done_t - detect_t) * 1000.0),
            ";".join(switches),
        ])
        fh.flush()

    def step(self, writer=None, fh=None, now_mono=None):
        """Run one poll-and-reconcile cycle (public for deterministic unit tests)."""
        now_mono = time.monotonic() if now_mono is None else now_mono
        self._maybe_send_recovery_probes(now_mono)
        transitions = self._detector.poll(self.clients, self.failed_links, now_mono)
        for event, link_key, fault_t in transitions:
            detect_t = time.time()
            if event == "down":
                self.failed_links.add(link_key)
            else:
                self.failed_links.discard(link_key)
            updated = reconcile_routes(self.clients, self.topo, self.failed_links,
                                       self.applied_buckets, self.applied_lpm)
            done_t = time.time()
            print("[failover] %s %s-%s detector=%s updated=%s (%.2f ms)" % (
                event.upper(), link_key[0], link_key[1], self.detector_name,
                ",".join(updated), (done_t - detect_t) * 1000.0), flush=True)
            self._record_event(writer, fh, event, link_key, fault_t, detect_t, done_t, updated)
        return transitions

    def run(self):
        fh = None
        writer = None
        try:
            if self.csv_path:
                fh = open(self.csv_path, "w", newline="")
                writer = csv.writer(fh)
                writer.writerow(FAILOVER_CSV_HEADER)
                fh.flush()
            # Take initial baseline sample immediately before waiting.
            self.step(writer, fh)
            while not self.stop_event.wait(self.interval_s):
                try:
                    self.step(writer, fh)
                except Exception as exc:
                    if self.stop_event.is_set():
                        break
                    print("[failover] poll error: %s" % exc, flush=True)
        finally:
            if fh:
                fh.close()

    def stop(self):
        self.stop_event.set()
