"""Unit tests for Role B control-plane fast failover (T16).

Needs no root, Mininet, or bmv2: ``python3 -m pytest tests/test_ctrl_failover.py -q``.
"""
import csv
import json
import os
import sys

import pytest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, REPO)

from common.topo import Topology  # noqa: E402
from controller import constants as C  # noqa: E402
from controller.failover import (  # noqa: E402
    FAILOVER_CSV_HEADER,
    LinkFailoverManager,
    reconcile_routes,
)
from controller.p4rt import MODIFY  # noqa: E402

TOPO_4X2 = os.path.join(REPO, "configs", "topologies", "leafspine_4x2.json")


class FakeClient:
    """In-memory SwitchClient double recording P4Runtime writes and PacketOuts."""

    def __init__(self, name, thrift_port=9090):
        self.name = name
        self.thrift_port = thrift_port
        self.writes = []
        self.counters = {}
        self.packet_outs = []

    def write_table(self, table, match=None, action=None, params=None,
                    default=False, update=MODIFY, priority=None):
        self.writes.append((table, match, action, params, default, update))

    def write_table_batch(self, entries):
        for table, match, action, params, default, update, _ in entries:
            self.writes.append((table, match, action, params, default, update))

    def read_counter(self, counter):
        return dict(self.counters.get(counter, {}))

    def packet_out(self, payload, egress_port=0):
        self.packet_outs.append((payload, egress_port))


def make_clients(topo):
    return {
        sw: FakeClient(sw, thrift_port=9090 + idx)
        for idx, sw in enumerate(sorted(topo.switches))
    }


def make_4x4_topo():
    """Build a small 4-leaf x 4-spine topology in memory for multi-spine tests."""
    from common.topo import Link
    from topology.gen_leaf_spine import build
    raw = build(4, 4, 2, 1000, "0.1ms", {}, "test_4x4")
    links = [Link(**lk) for lk in raw["links"]]
    return Topology(
        name=raw["name"], num_leaves=raw["num_leaves"],
        num_spines=raw["num_spines"], hosts_per_leaf=raw["hosts_per_leaf"],
        switches=raw["switches"], hosts=raw["hosts"], links=links,
        defaults=raw.get("defaults", {}),
    )


def test_reconcile_4x2_down_and_restore():
    topo = Topology.load(TOPO_4X2)
    clients = make_clients(topo)
    buckets = {lf: tuple(p for _, p in topo.uplinks(lf)) for lf in topo.leaves()}
    lpm = {(s, d): None for s in topo.leaves() for d in topo.leaves() if s != d}

    # Fail leaf1-spine1 (leaf1 port 3 -> spine1, port 4 -> spine2)
    updated = reconcile_routes(clients, topo, {("leaf1", "spine1")}, buckets, lpm)
    assert updated == ["leaf1", "leaf2", "leaf3", "leaf4"]

    # leaf1: ECMP buckets moved to port 4 only; its ipv4_lpm stays untouched
    l1_ecmp = [w for w in clients["leaf1"].writes if w[0] == C.TBL_ECMP]
    l1_lpm = [w for w in clients["leaf1"].writes if w[0] == C.TBL_IPV4]
    assert len(l1_ecmp) == C.ECMP_BUCKETS
    assert all(w[3] == {"port": 4} and w[5] == MODIFY for w in l1_ecmp)
    assert l1_lpm == []

    # leaf2/3/4: ECMP untouched; only 10.0.1.0/24 pinned to port 4 (spine2)
    for other in ("leaf2", "leaf3", "leaf4"):
        ecmp_w = [w for w in clients[other].writes if w[0] == C.TBL_ECMP]
        lpm_w = [w for w in clients[other].writes if w[0] == C.TBL_IPV4]
        assert ecmp_w == []
        assert len(lpm_w) == 1
        assert lpm_w[0][1] == {"hdr.ipv4.dstAddr": ("10.0.1.0", 24)}
        assert lpm_w[0][2] == "MyIngress.forward_to_port"
        assert lpm_w[0][3] == {"port": 4}
        assert lpm_w[0][5] == MODIFY

    # Idempotent re-run performs zero writes
    for c in clients.values():
        c.writes.clear()
    assert reconcile_routes(clients, topo, {("leaf1", "spine1")}, buckets, lpm) == []
    assert all(len(c.writes) == 0 for c in clients.values())

    # Restore leaf1-spine1 -> ECMP restored on leaf1, forward_to_leaf restored on leaf2/3/4
    updated = reconcile_routes(clients, topo, set(), buckets, lpm)
    assert updated == ["leaf1", "leaf2", "leaf3", "leaf4"]
    l1_ports = {w[3]["port"] for w in clients["leaf1"].writes if w[0] == C.TBL_ECMP}
    assert l1_ports == {3, 4}
    for other in ("leaf2", "leaf3", "leaf4"):
        lpm_w = [w for w in clients[other].writes if w[0] == C.TBL_IPV4]
        assert len(lpm_w) == 1
        assert lpm_w[0][2] == "MyIngress.forward_to_leaf"
        assert lpm_w[0][3] == {"dst_leaf": 1}


def test_reconcile_4x4_spreads_remote_leaves_across_live_spines():
    topo = make_4x4_topo()
    clients = make_clients(topo)
    buckets = {lf: tuple(p for _, p in topo.uplinks(lf)) for lf in topo.leaves()}
    lpm = {(s, d): None for s in topo.leaves() for d in topo.leaves() if s != d}

    reconcile_routes(clients, topo, {("leaf1", "spine1")}, buckets, lpm)
    # leaf1 removes port 3 (spine1), keeps ports 4, 5, 6
    l1_ports = {w[3]["port"] for w in clients["leaf1"].writes if w[0] == C.TBL_ECMP}
    assert l1_ports == {4, 5, 6}
    # leaf2, leaf3, leaf4 pick distinct healthy spine ports among {4, 5, 6}
    pinned = {
        other: clients[other].writes[0][3]["port"]
        for other in ("leaf2", "leaf3", "leaf4")
    }
    assert set(pinned.values()) == {4, 5, 6}


def test_reconcile_all_uplinks_down_does_not_crash():
    topo = Topology.load(TOPO_4X2)
    clients = make_clients(topo)
    buckets = {lf: tuple(p for _, p in topo.uplinks(lf)) for lf in topo.leaves()}
    lpm = {(s, d): None for s in topo.leaves() for d in topo.leaves() if s != d}
    # Should log warning and not raise ValueError
    reconcile_routes(clients, topo, {("leaf1", "spine1"), ("leaf1", "spine2")}, buckets, lpm)
    assert buckets["leaf1"] == (3, 4)


@pytest.mark.parametrize("sender,port,peer", [
    ("leaf1", 3, "spine1-eth1"),
    ("spine1", 1, "leaf1-eth3"),
])
def test_rx_arrival_during_confirming_tx_read(sender, port, peer):
    topo = Topology.load(TOPO_4X2)
    clients = make_clients(topo)
    rx = {peer: 0}
    mgr = LinkFailoverManager(clients, topo, interval_s=.02,
                              rx_reader=lambda name: rx.get(name, 0))
    tx = {}
    clients[sender].counters[C.CTR_EGRESS] = tx
    assert mgr.step(now_mono=0) == []
    tx[port] = (3, 150)
    assert mgr.step(now_mono=.02) == []

    def read_during_delivery(counter):
        rx[peer] = 6
        return {port: (6, 300)}

    clients[sender].read_counter = read_during_delivery
    assert mgr.step(now_mono=.04) == []
    assert not mgr.failed_links
    assert not any(c.writes for c in clients.values())

    # Sustained loss after the late delivery must still trigger a real event.
    clients[sender].read_counter = lambda _: {port: (9, 450)}
    assert mgr.step(now_mono=.06) == []
    clients[sender].read_counter = lambda _: {port: (12, 600)}
    assert mgr.step(now_mono=.08) == [("down", ("leaf1", "spine1"), None)]


@pytest.mark.parametrize("latest", [None, 0])
def test_unavailable_or_reset_rx_during_confirmation(latest):
    topo = Topology.load(TOPO_4X2)
    clients = make_clients(topo)
    samples = iter([50, 50, 50, latest, 50])

    def read_rx(name):
        return next(samples) if name == "spine1-eth1" else 0

    mgr = LinkFailoverManager(clients, topo, interval_s=.02, rx_reader=read_rx)
    for step in range(4):
        clients["leaf1"].counters[C.CTR_EGRESS] = {3: (50 + step * 3, 0)}
        assert mgr.step(now_mono=step * .02) == []
    assert not mgr.failed_links


def test_counter_detector_blackhole_no_false_positives_and_recovery(tmp_path):
    topo = Topology.load(TOPO_4X2)
    clients = make_clients(topo)
    rx = {topo.intf_name(sw, p): 0 for sw in topo.switches for p in range(1, 6)}

    def set_egress(sw, port, pkts):
        clients[sw].counters.setdefault(C.CTR_EGRESS, {})[port] = (pkts, pkts * 1000)

    csv_path = str(tmp_path / "failover.csv")
    mgr = LinkFailoverManager(
        clients, topo, interval_s=0.05, csv_path=csv_path,
        detector="counter", probes_active=False, recovery_probe_interval_s=0.1,
        rx_reader=lambda intf: rx.get(intf, 0),
    )

    with open(csv_path, "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(FAILOVER_CSV_HEADER)

        # t=0.00 baseline
        assert mgr.step(w, fh, now_mono=0.00) == []

        # t=0.05 normal traffic: tx and peer rx both grow -> no failover
        set_egress("leaf1", 3, 50)
        rx["spine1-eth1"] = 50
        assert mgr.step(w, fh, now_mono=0.05) == []

        # t=0.10 boundary race: 10 packets tx, 0 rx on single poll -> NOT down yet
        set_egress("leaf1", 3, 60)
        assert mgr.step(w, fh, now_mono=0.10) == []
        assert mgr.failed_links == set()

        # t=0.15 packets arrive -> resets blackout cleanly
        rx["spine1-eth1"] = 60
        assert mgr.step(w, fh, now_mono=0.15) == []
        assert mgr.failed_links == set()

        # t=0.20 netem 100% loss starts: tx grows by 8, rx stays 60 (strike 1)
        set_egress("leaf1", 3, 68)
        assert mgr.step(w, fh, now_mono=0.20) == []
        assert mgr.failed_links == set()

        # t=0.25 TCP stalled (d_tx=0, d_rx=0) -> strike 1 preserved, not yet 0.15s
        assert mgr.step(w, fh, now_mono=0.25) == []
        assert mgr.failed_links == set()

        # t=0.35 still d_rx=0 after 0.15s -> triggers DOWN!
        ev = mgr.step(w, fh, now_mono=0.35)
        assert len(ev) == 1 and ev[0][:2] == ("down", ("leaf1", "spine1"))
        assert ("leaf1", "spine1") in mgr.failed_links
        assert mgr.applied_buckets["leaf1"] == (4,)
        assert mgr.applied_lpm[("leaf2", "leaf1")] == 4

        # t=0.50 while down, sparse recovery probes are injected to leaf1 & another leaf
        assert mgr.step(w, fh, now_mono=0.50) == []
        assert len(clients["leaf1"].packet_outs) == 1
        assert len(clients["leaf2"].packet_outs) == 1

        # t=0.55 only one direction receives packets -> NOT restored yet
        rx["spine1-eth1"] = 61
        assert mgr.step(w, fh, now_mono=0.55) == []
        assert ("leaf1", "spine1") in mgr.failed_links

        # t=0.60 second direction also receives packets -> RESTORED!
        rx["leaf1-eth3"] = 1
        ev = mgr.step(w, fh, now_mono=0.60)
        assert len(ev) == 1 and ev[0][:2] == ("up", ("leaf1", "spine1"))
        assert mgr.failed_links == set()
        assert mgr.applied_buckets["leaf1"] == (3, 4)
        assert mgr.applied_lpm[("leaf2", "leaf1")] is None

        # Verify RX is snapshotted strictly before TX on every poll (no idle skew)
        order = []
        orig_rx = mgr._detector.rx_reader
        orig_read = clients["leaf1"].read_counter

        def spy_rx(intf):
            if intf == "spine1-eth1":
                order.append("rx")
            return orig_rx(intf)

        def spy_tx(ctr):
            order.append("tx")
            return orig_read(ctr)

        mgr._detector.rx_reader = spy_rx
        clients["leaf1"].read_counter = spy_tx
        assert mgr.step(w, fh, now_mono=0.65) == []
        assert order == ["rx", "tx"]

    with open(csv_path) as f:
        rows = list(csv.DictReader(f))
    assert len(rows) == 2
    assert rows[0]["event"] == "down" and rows[0]["link"] == "leaf1-spine1"
    assert rows[0]["detector"] == "counter"
    assert rows[0]["affected_switches"] == "leaf1;leaf2;leaf3;leaf4"
    assert rows[1]["event"] == "up" and rows[1]["link"] == "leaf1-spine1"


def test_probe_detector_stale_and_recovery():
    topo = Topology.load(TOPO_4X2)
    clients = make_clients(topo)
    regs = {clients[lf].thrift_port: [0] * (C.MAX_LEAVES * C.MAX_SPINES) for lf in topo.leaves()}

    def bump_probes(ts, exclude=()):
        for lf in topo.leaves():
            tp = clients[lf].thrift_port
            for sp_idx, sp in enumerate(topo.spines()):
                if (lf, sp) in exclude:
                    continue
                for other in topo.leaves():
                    if other == lf:
                        continue
                    regs[tp][topo.leaf_id(other) * C.MAX_SPINES + sp_idx] = ts

    mgr = LinkFailoverManager(
        clients, topo, interval_s=0.05, detector="probe", probes_active=True,
        reg_reader=lambda tp, name: list(regs[tp]),
    )

    bump_probes(1000)
    assert mgr.step(now_mono=0.0) == []
    bump_probes(2000, exclude={("leaf1", "spine1")})
    assert mgr.step(now_mono=0.1) == []
    # After stale_timeout_s (0.25s) without leaf1-spine1 advancing -> DOWN
    bump_probes(3000, exclude={("leaf1", "spine1")})
    ev = mgr.step(now_mono=0.30)
    assert len(ev) == 1 and ev[0][:2] == ("down", ("leaf1", "spine1"))
    # Recovery when leaf1-spine1 probes advance again
    bump_probes(4000)
    ev = mgr.step(now_mono=0.35)
    assert len(ev) == 1 and ev[0][:2] == ("up", ("leaf1", "spine1"))


def test_event_file_detector(tmp_path):
    topo = Topology.load(TOPO_4X2)
    clients = make_clients(topo)
    ev_file = tmp_path / "events.jsonl"
    csv_path = str(tmp_path / "failover.csv")

    mgr = LinkFailoverManager(
        clients, topo, interval_s=0.05, csv_path=csv_path,
        detector="event", event_file=str(ev_file),
    )

    with open(csv_path, "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(FAILOVER_CSV_HEADER)
        assert mgr.step(w, fh, now_mono=0.0) == []
        ev_file.write_text(json.dumps({"link": ["spine1", "leaf1"], "state": "down", "time_s": 100.5}) + "\n")
        ev = mgr.step(w, fh, now_mono=0.05)
        assert len(ev) == 1 and ev[0] == ("down", ("leaf1", "spine1"), 100.5)

    with open(csv_path) as f:
        rows = list(csv.DictReader(f))
    assert len(rows) == 1 and rows[0]["fault_time_s"] == "100.500000"


def test_real_p4info_protobuf_requests():
    """When build/lb.p4info.txtpb and p4runtime exist, validate real WriteRequests."""
    import threading
    from controller import p4rt

    p4info_path = os.path.join(REPO, "build", "lb.p4info.txtpb")
    if p4rt.p4runtime_pb2 is None or not os.path.exists(p4info_path):
        return

    topo = Topology.load(TOPO_4X2)
    p4info = p4rt.load_p4info(p4info_path)

    class StubConn:
        device_id = 0

        def __init__(self):
            self.reqs = []
            self.client_stub = self

        def Write(self, req):
            self.reqs.append(req)

    clients = {}
    for sw in topo.switches:
        c = p4rt.SwitchClient.__new__(p4rt.SwitchClient)
        c.name = sw
        c.thrift_port = 9090
        c.p4info = p4info
        c.conn = StubConn()
        c._lock = threading.Lock()
        clients[sw] = c

    buckets = {lf: tuple(p for _, p in topo.uplinks(lf)) for lf in topo.leaves()}
    lpm = {(s, d): None for s in topo.leaves() for d in topo.leaves() if s != d}

    upd = reconcile_routes(clients, topo, {("leaf1", "spine1")}, buckets, lpm)
    assert upd == ["leaf1", "leaf2", "leaf3", "leaf4"]
    # 16 ECMP bucket updates packed into a single P4Runtime WriteRequest
    assert len(clients["leaf1"].conn.reqs) == 1
    assert len(clients["leaf1"].conn.reqs[0].updates) == C.ECMP_BUCKETS
    for lf in ("leaf2", "leaf3", "leaf4"):
        assert len(clients[lf].conn.reqs) == 1
        assert len(clients[lf].conn.reqs[0].updates) == 1
        assert clients[lf].conn.reqs[0].updates[0].type == MODIFY

    upd_restore = reconcile_routes(clients, topo, set(), buckets, lpm)
    assert upd_restore == ["leaf1", "leaf2", "leaf3", "leaf4"]

