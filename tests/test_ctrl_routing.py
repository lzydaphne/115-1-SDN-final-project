"""Unit tests for Role B routing helpers (``port_cost_shift``).

Needs no root, Mininet, or bmv2: ``python3 -m pytest tests/test_ctrl_routing.py -q``.
"""
import os
import sys

import pytest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, REPO)

from common import bmv2_cli  # noqa: E402
from common.topo import Link, Topology  # noqa: E402
from controller import routing  # noqa: E402

TOPO_4X2 = os.path.join(REPO, "configs", "topologies", "leafspine_4x2.json")
TOPO_4X2_ASYM = os.path.join(REPO, "configs", "topologies", "leafspine_4x2_asym.json")
TOPO_4X2_UNLIMITED = os.path.join(REPO, "configs", "topologies", "leafspine_4x2_unlimited.json")


class DummyClient:
    def __init__(self, name, thrift_port):
        self.name = name
        self.thrift_port = thrift_port
        self.table_writes = []
        self.batch_writes = []
        self.mcast_writes = []

    def write_table(self, table, match=None, action=None, params=None,
                    default=False, update=None, priority=None):
        self.table_writes.append((table, match, action, params, default, update, priority))

    def write_table_batch(self, entries):
        self.batch_writes.append(list(entries))

    def write_multicast_group(self, grp_id, ports):
        self.mcast_writes.append((grp_id, list(ports)))


def _dummy_clients(topo):
    return {sw: DummyClient(sw, 9090 + idx) for idx, sw in enumerate(sorted(topo.switches))}


def test_compute_port_cost_shifts_symmetric_4x2():
    topo = Topology.load(TOPO_4X2)
    shifts = routing.compute_port_cost_shifts(topo)
    assert len(shifts) == 16
    assert all(val == 0 for val in shifts.values())
    for h_info in topo.hosts.values():
        assert (h_info["leaf"], h_info["port"]) not in shifts


def test_compute_port_cost_shifts_asymmetric_4x2():
    topo = Topology.load(TOPO_4X2_ASYM)
    shifts = routing.compute_port_cost_shifts(topo)
    assert len(shifts) == 16
    assert shifts[("leaf4", 4)] == 1
    assert shifts[("spine2", 4)] == 1
    for key, val in shifts.items():
        if key not in {("leaf4", 4), ("spine2", 4)}:
            assert val == 0, key
    for h_info in topo.hosts.values():
        assert (h_info["leaf"], h_info["port"]) not in shifts


def test_compute_port_cost_shifts_unlimited_zero_rates():
    topo = Topology.load(TOPO_4X2_UNLIMITED)
    shifts = routing.compute_port_cost_shifts(topo)
    assert len(shifts) == 16
    assert all(val == 0 for val in shifts.values())


def test_compute_port_cost_shifts_mixed_unshaped_rounding_and_clamp():
    topo = Topology(
        name="synthetic_mixed",
        num_leaves=2,
        num_spines=1,
        hosts_per_leaf=1,
        switches={
            "leaf1": {"role": "leaf", "leaf_id": 1, "mac": "02:00:00:00:01:00", "first_uplink_port": 2},
            "leaf2": {"role": "leaf", "leaf_id": 2, "mac": "02:00:00:00:02:00", "first_uplink_port": 2},
            "spine1": {"role": "spine", "spine_id": 1, "mac": "02:00:00:ff:01:00"},
        },
        hosts={
            "h11": {"leaf": "leaf1", "port": 1, "ip": "10.0.1.1", "mac": "08:00:00:00:01:01", "gw_ip": "10.0.1.254"},
        },
        links=[
            Link(a="h11", b="leaf1", a_port=None, b_port=1, rate_pps=100),
            Link(a="leaf1", b="spine1", a_port=2, b_port=1, rate_pps=None),
            Link(a="leaf1", b="spine1", a_port=3, b_port=2, rate_pps=0),
            Link(a="leaf1", b="spine1", a_port=4, b_port=3, rate_pps=1000),
            Link(a="leaf1", b="spine1", a_port=5, b_port=4, rate_pps=800),
            Link(a="leaf1", b="spine1", a_port=6, b_port=5, rate_pps=700),
            Link(a="leaf2", b="spine1", a_port=2, b_port=6, rate_pps=250),
            Link(a="leaf2", b="spine1", a_port=3, b_port=7, rate_pps=1),
        ],
    )
    shifts = routing.compute_port_cost_shifts(topo)
    assert ("leaf1", 1) not in shifts
    expected = {
        ("leaf1", 2): 0, ("spine1", 1): 0,   # rate_pps=None -> unshaped (0)
        ("leaf1", 3): 0, ("spine1", 2): 0,   # rate_pps=0 -> unshaped (0)
        ("leaf1", 4): 0, ("spine1", 3): 0,   # 1000/1000 -> log2(1)=0
        ("leaf1", 5): 0, ("spine1", 4): 0,   # 1000/800=1.25 -> round(0.32)=0
        ("leaf1", 6): 1, ("spine1", 5): 1,   # 1000/700=1.43 -> round(0.51)=1
        ("leaf2", 2): 2, ("spine1", 6): 2,   # 1000/250=4 -> log2(4)=2
        ("leaf2", 3): 8, ("spine1", 7): 8,   # 1000/1 -> clamped to MAX_PORT_COST_SHIFT (8)
    }
    assert shifts == expected


def test_apply_port_cost_shifts_writes_both_ends_via_bmv2_cli(monkeypatch):
    topo = Topology.load(TOPO_4X2_ASYM)
    clients = _dummy_clients(topo)
    calls = []

    def fake_register_write(thrift_port, register, index, value):
        calls.append((thrift_port, register, index, value))

    monkeypatch.setattr(bmv2_cli, "register_write", fake_register_write)
    shifts = routing.apply_port_cost_shifts(clients, topo)

    expected_calls = [
        (clients[sw].thrift_port, routing.REG_PORT_COST_SHIFT, port, shift)
        for (sw, port), shift in sorted(shifts.items())
    ]
    assert calls == expected_calls
    assert len(calls) == 16
    assert (clients["leaf4"].thrift_port, "port_cost_shift", 4, 1) in calls
    assert (clients["spine2"].thrift_port, "port_cost_shift", 4, 1) in calls
    host_endpoints = {(clients[h["leaf"]].thrift_port, h["port"]) for h in topo.hosts.values()}
    assert all((tp, port) not in host_endpoints for tp, _, port, _ in calls)


def test_apply_port_cost_shifts_skips_missing_register_and_propagates_other_errors(capsys):
    topo = Topology.load(TOPO_4X2_ASYM)
    clients = _dummy_clients(topo)
    seen = []

    def missing_reg_writer(thrift_port, register, index, value):
        seen.append((thrift_port, index))
        if thrift_port == clients["leaf1"].thrift_port:
            raise RuntimeError("register_write port_cost_shift 3 0 failed:\nInvalid register name")

    routing.apply_port_cost_shifts(clients, topo, reg_writer=missing_reg_writer)
    # Only the first port on leaf1 is attempted before skipping that switch; others continue.
    leaf1_attempts = [idx for tp, idx in seen if tp == clients["leaf1"].thrift_port]
    assert leaf1_attempts == [3]
    assert len(seen) == 15
    assert "has no port_cost_shift register" in capsys.readouterr().out

    def conn_error_writer(thrift_port, register, index, value):
        raise RuntimeError("simple_switch_CLI failed (rc=1): Connection refused")

    with pytest.raises(RuntimeError, match="Connection refused"):
        routing.apply_port_cost_shifts(clients, topo, reg_writer=conn_error_writer)

    def bad_index_writer(thrift_port, register, index, value):
        raise RuntimeError("register_write port_cost_shift 99 0 failed:\nInvalid index")

    with pytest.raises(RuntimeError, match="Invalid index"):
        routing.apply_port_cost_shifts(clients, topo, reg_writer=bad_index_writer)


def test_install_all_applies_port_cost_shifts(monkeypatch):
    topo = Topology.load(TOPO_4X2_ASYM)
    clients = _dummy_clients(topo)
    events = []

    monkeypatch.setattr(
        bmv2_cli, "set_queue_depth",
        lambda tp, depth: events.append(("depth", tp, depth)),
    )
    monkeypatch.setattr(
        bmv2_cli, "set_queue_rate",
        lambda tp, port, rate: events.append(("rate", tp, port, rate)),
    )
    monkeypatch.setattr(
        bmv2_cli, "register_write",
        lambda tp, reg, port, val: events.append(("reg", tp, reg, port, val)),
    )

    routing.install_all(clients, topo, "ca")

    rate_indices = [i for i, ev in enumerate(events) if ev[0] == "rate"]
    reg_events = [(i, ev) for i, ev in enumerate(events) if ev[0] == "reg"]
    assert rate_indices and reg_events
    assert min(i for i, _ in reg_events) > max(rate_indices)

    reg_calls = [ev[1:] for _, ev in reg_events]
    assert len(reg_calls) == 16
    assert (clients["leaf4"].thrift_port, "port_cost_shift", 4, 1) in reg_calls
    assert (clients["spine2"].thrift_port, "port_cost_shift", 4, 1) in reg_calls
