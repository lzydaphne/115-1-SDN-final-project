"""T12 tooling. Checks the sweep files and that report copies measurements only."""
import json
import os
import sys

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, REPO)

from common.topo import Topology  # noqa: E402
from workload.calibrate import (  # noqa: E402
    T12_CONFIGS, T43_CONFIGS, format_report, lab_commands, report_directory,
)

BASE = os.path.join(REPO, "configs", "topologies", "leafspine_4x2.json")


def _fabric_rates(path):
    topo = Topology.load(path)
    return sorted({link.rate_pps for link in topo.fabric_links()})


def test_sweep_topologies_change_only_rate_or_depth():
    base = Topology.load(BASE)
    assert base.defaults["fabric_rate_pps"] == 1000
    assert base.defaults["queue_depth_pkts"] == 64
    assert _fabric_rates(BASE) == [1000]

    cases = {
        "leafspine_4x2_unlimited.json": (0, 64, [0]),
        "leafspine_4x2_q16.json": (1000, 16, [1000]),
        "leafspine_4x2_q256.json": (1000, 256, [1000]),
        "leafspine_4x2_pps500.json": (500, 64, [500]),
        "leafspine_4x2_pps2000.json": (2000, 64, [2000]),
    }
    for name, (rate, depth, links) in cases.items():
        path = os.path.join(REPO, "configs", "topologies", name)
        topo = Topology.load(path)
        assert (topo.num_leaves, topo.num_spines, topo.hosts_per_leaf) == (
            base.num_leaves, base.num_spines, base.hosts_per_leaf)
        assert topo.defaults["fabric_rate_pps"] == rate
        assert topo.defaults["queue_depth_pkts"] == depth
        assert _fabric_rates(path) == links


def test_commands_name_every_config_and_no_result_numbers():
    text = "\n".join(lab_commands())
    for cfg in T12_CONFIGS:
        assert cfg in text
        assert os.path.isfile(os.path.join(REPO, cfg))
        with open(os.path.join(REPO, cfg)) as fh:
            doc = json.load(fh)
        assert doc["workload"]["rcv_pkts"] == 0
    assert "t43_perm2_ecmp.json" in text
    assert "fct_mean_s" not in text


def test_report_copies_measured_fields_only(tmp_path):
    summary = {
        "name": "t12_perm2_4x2", "mode": "ecmp", "git_commit": "abc",
        "flows_finished": 32, "flows_expected": 32,
        "fct_mean_s": 1.25, "fct_p99_s": 4.5,
        "iter_times_s": [7.0, 3.5], "iter_time_median_s": 3.5,
        "cause": "do not copy",
    }
    flows = "flow_id,fct_s\n0,1.0\n1,4.0\n"
    ports = (
        "time_s,switch,port,tx_packets,tx_bytes\n"
        "0.0,leaf1,3,10,1000\n"
        "2.0,leaf1,3,2010,3001000\n"
    )
    out = format_report(summary, [
        {"fct_s": "1.0"}, {"fct_s": "4.0"},
    ], [
        {"time_s": "0.0", "switch": "leaf1", "port": "3", "tx_packets": "10", "tx_bytes": "1000"},
        {"time_s": "2.0", "switch": "leaf1", "port": "3", "tx_packets": "2010", "tx_bytes": "3001000"},
    ])
    assert "cause" not in out
    assert "do not copy" not in out
    assert '"fct_mean_s": 1.25' in out or "fct_mean_s: 1.25" in out
    assert "fct_min_s: 1.0" in out
    assert "fct_max_s: 4.0" in out
    assert '"d_packets": 2000' in out
    assert '"packets_per_s": 1000.0' in out

    run = tmp_path / "run"
    run.mkdir()
    (run / "summary.json").write_text(json.dumps(summary))
    (run / "flows.csv").write_text(flows)
    (run / "port_stats.csv").write_text(ports)
    assert report_directory(str(run)) == out


def test_report_says_when_files_are_missing(tmp_path):
    text = report_directory(str(tmp_path))
    assert "summary.json: not present" in text
    assert "flows.csv: not present" in text
    assert "port_stats.csv: not present" in text


def test_calibration_doc_rows_are_filled():
    text = open(os.path.join(REPO, "docs", "calibration.md")).read()
    names = [os.path.basename(cfg).replace(".json", "") for cfg in T12_CONFIGS + T43_CONFIGS]
    for name in names:
        assert name in text
    seen = []
    for line in text.splitlines():
        if line.startswith("| t12_") or line.startswith("| t43_"):
            assert "未量測" not in line
            seen.append(line.split("|")[1].strip())
    assert len(seen) == len(names)
    for name, cell in zip(names, seen):
        assert cell.startswith(name)
