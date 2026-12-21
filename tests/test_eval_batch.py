"""Batch runner expansion and the analysis helpers that do not need run data."""
import json
import os
import sys

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, REPO)

from analysis import report  # noqa: E402
from experiments import batch  # noqa: E402


def test_matrix_configs_exist_and_expand_interleaved():
    with open(batch.MATRIX) as f:
        matrix = json.load(f)
    for exp in (k for k in matrix if not k.startswith("_")):
        runs = batch.expand(matrix, exp)
        for r in runs:
            assert os.path.exists(os.path.join(REPO, r["config"])), r
        assert len({batch.key(r) for r in runs}) == len(runs)
    e2 = batch.expand(matrix, "e2")
    # every mode of seed 1 runs before any run of seed 2 (same machine load)
    assert [r["mode"] for r in e2[:3]] == ["ecmp", "flowlet", "ca"]
    assert {r["seed"] for r in e2[:3]} == {1}


def test_crc16_is_bmv2_crc16():
    assert report.crc16_arc(b"123456789") == 0xBB3D        # CRC-16/ARC check value


def test_ecmp_uplink_in_range():
    with open(os.path.join(REPO, "configs", "topologies", "exp_4x2.json")) as f:
        topo = json.load(f)
    f = {"src": "h11", "dst_ip": "10.0.2.1", "sport": 28805}
    assert report.ecmp_uplink(topo, f) in range(topo["num_spines"])


def test_jain():
    assert report.jain([1, 1]) == 1.0
    assert report.jain([1, 0]) == 0.5
