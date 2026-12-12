"""Unit tests for Role B register telemetry monitor (T41).

Needs no root, Mininet, or bmv2: ``python3 -m pytest tests/test_ctrl_monitor.py -q``.
"""
import csv
import io
import os
import sys

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, REPO)

from common import bmv2_cli  # noqa: E402
from common.topo import Topology  # noqa: E402
from controller import constants as C  # noqa: E402
from controller.monitor import (  # noqa: E402
    LEAF_REGISTERS,
    REGISTER_CSV_HEADER,
    SPINE_REGISTERS,
    PortStatsMonitor,
    read_switch_registers,
)

TOPO_4X2 = os.path.join(REPO, "configs", "topologies", "leafspine_4x2.json")


class DummyClient:
    def __init__(self, name, thrift_port):
        self.name = name
        self.thrift_port = thrift_port
        self.counters = {C.CTR_EGRESS: {3: (10, 10000)}, C.CTR_EVENTS: {3: (4, 0)}}

    def read_counter(self, name):
        return dict(self.counters.get(name, {}))


def test_read_switch_registers_batch_parsing(monkeypatch):
    def fake_run_cli(thrift_port, commands, timeout=10):
        assert thrift_port == 9090
        assert commands == [
            "register_read port_util",
            "register_read path_util",
            "register_read best_hop",
            "register_read best_util",
        ]
        return (
            "Obtaining JSON from switch...\n"
            "RuntimeCmd: port_util= 0, 1, 2, 15, 3\n"
            "RuntimeCmd: path_util= 0, 0, 0, 0, 0, 0, 0, 0, 9, 4\n"
            "RuntimeCmd: best_hop= 0, 0, 4\n"
            "RuntimeCmd: best_util= 0, 0, 4\n"
        )

    monkeypatch.setattr(bmv2_cli, "run_cli", fake_run_cli)
    regs = read_switch_registers(9090, LEAF_REGISTERS)
    assert regs["port_util"] == [0, 1, 2, 15, 3]
    assert regs["path_util"][8] == 9 and regs["path_util"][9] == 4
    assert regs["best_hop"][2] == 4
    assert regs["best_util"][2] == 4


def test_monitor_samples_leaf_and_spine_registers():
    topo = Topology.load(TOPO_4X2)
    clients = {sw: DummyClient(sw, 9090 + i) for i, sw in enumerate(sorted(topo.switches))}

    def fake_reg_reader(thrift_port, reg_names):
        if reg_names == SPINE_REGISTERS:
            arr = [0] * C.MAX_PORTS
            arr[1] = 12
            arr[4] = 35
            return {"port_util": arr}
        port_util = [0] * C.MAX_PORTS
        port_util[3] = 7
        port_util[4] = 2
        path_util = [0] * (C.MAX_LEAVES * C.MAX_SPINES)
        path_util[2 * C.MAX_SPINES + 0] = 19  # dst=leaf2, uplink port 3 (idx 0)
        path_util[2 * C.MAX_SPINES + 1] = 5   # dst=leaf2, uplink port 4 (idx 1)
        best_hop = [0] * C.MAX_LEAVES
        best_hop[2] = 4
        best_util = [0] * C.MAX_LEAVES
        best_util[2] = 5
        return {
            "port_util": port_util,
            "path_util": path_util,
            "best_hop": best_hop,
            "best_util": best_util,
        }

    mon = PortStatsMonitor(clients, 0.5, "p.csv", "e.csv",
                           topo=topo, registers_csv_path="r.csv",
                           reg_reader=fake_reg_reader)
    p_buf, e_buf, r_buf = io.StringIO(), io.StringIO(), io.StringIO()
    p_w, e_w, r_w = csv.writer(p_buf), csv.writer(e_buf), csv.writer(r_buf)
    r_w.writerow(REGISTER_CSV_HEADER)
    mon.sample_once(1.5, p_w, e_w, r_w)

    r_buf.seek(0)
    rows = list(csv.DictReader(r_buf))
    # leaf1: 4 port_util + 6 path_util (3 remote leaves * 2 uplinks) + 3 best_hop + 3 best_util = 16
    l1_rows = [r for r in rows if r["switch"] == "leaf1"]
    assert len(l1_rows) == 16
    by_reg_key = {(r["register"], r["key"]): int(r["value"]) for r in l1_rows}
    assert by_reg_key[("port_util", "port=3")] == 7
    assert by_reg_key[("path_util", "dst=leaf2,uplink=3")] == 19
    assert by_reg_key[("path_util", "dst=leaf2,uplink=4")] == 5
    assert by_reg_key[("best_hop", "dst=leaf2")] == 4
    assert by_reg_key[("best_util", "dst=leaf2")] == 5

    # spine1: only 4 port_util rows (ports 1..4)
    s1_rows = [r for r in rows if r["switch"] == "spine1"]
    assert len(s1_rows) == 4
    assert {r["register"] for r in s1_rows} == {"port_util"}
    assert any(r["key"] == "port=4" and int(r["value"]) == 35 for r in s1_rows)


def test_monitor_survives_thrift_error():
    topo = Topology.load(TOPO_4X2)
    clients = {"leaf1": DummyClient("leaf1", 9090)}

    def failing_reader(tp, regs):
        raise RuntimeError("thrift timeout")

    mon = PortStatsMonitor(clients, 0.5, "p.csv", "e.csv",
                           topo=topo, registers_csv_path="r.csv",
                           reg_reader=failing_reader)
    p_buf, e_buf, r_buf = io.StringIO(), io.StringIO(), io.StringIO()
    mon.sample_once(0.5, csv.writer(p_buf), csv.writer(e_buf), csv.writer(r_buf))
    # port_stats and lb_events must still be written despite Thrift error
    assert "leaf1,3,10,10000" in p_buf.getvalue()
    assert "leaf1,probe_rx,4" in e_buf.getvalue()
