"""T44: incast, pipeline, multi-job + mice, 4x4 and oversubscription."""
import os
import sys

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, REPO)

from common.topo import Topology  # noqa: E402
from workload.collectives import PATTERNS, build_flows  # noqa: E402

TOPO = os.path.join(REPO, "configs", "topologies", "leafspine_4x2.json")
TOPO_4X4 = os.path.join(REPO, "configs", "topologies", "leafspine_4x4.json")
TOPO_OVERSUB = os.path.join(REPO, "configs", "topologies", "leafspine_4x2_oversub.json")


def _leaf(topo, host):
    return topo.hosts[host]["leaf"]


def test_incast_is_many_to_one():
    t = Topology.load(TOPO)
    flows = PATTERNS["incast"](t, 50_000, dst="h11")
    assert len(flows) == len(t.hosts) - 1
    assert {f["dst"] for f in flows} == {"h11"}
    assert "h11" not in {f["src"] for f in flows}
    assert all(f["size_bytes"] == 50_000 and not f["deps"] for f in flows)
    try:
        PATTERNS["incast"](t, 10, dst="nope")
    except ValueError:
        pass
    else:
        raise AssertionError("unknown dst should fail")


def test_pipeline_is_a_cross_leaf_chain():
    t = Topology.load(TOPO)
    flows = PATTERNS["pipeline"](t, 40_000)
    assert len(flows) == len(t.hosts) - 1
    assert flows[0]["deps"] == []
    for prev, cur in zip(flows, flows[1:]):
        assert cur["deps"] == [prev["id"]]
        assert cur["src"] == prev["dst"]
        assert _leaf(t, cur["src"]) != _leaf(t, cur["dst"])
        assert cur["src"] in (prev["src"], prev["dst"])


def test_multi_job_runs_permutations_plus_mice():
    t = Topology.load(TOPO)
    flows = PATTERNS["multi_job"](t, 80_000, jobs=2, mice=4, mice_bytes=1000, job_seed=1)
    jobs = [f for f in flows if f["tag"] != "mice"]
    mice = [f for f in flows if f["tag"] == "mice"]
    assert len(mice) == 4
    assert all(f["size_bytes"] == 1000 and not f["deps"] for f in mice)
    assert all(f["size_bytes"] == 80_000 and not f["deps"] for f in jobs)
    by_tag = {}
    for f in jobs:
        by_tag.setdefault(f["tag"], []).append(f)
    assert len(by_tag) == 2
    for group in by_tag.values():
        assert len(group) == len({f["src"] for f in group}) == 4
        assert len({_leaf(t, f["src"]) for f in group}) == 4
    again = PATTERNS["multi_job"](t, 80_000, jobs=2, mice=4, mice_bytes=1000, job_seed=1)
    assert [(f["src"], f["dst"], f["tag"]) for f in flows] == [
        (f["src"], f["dst"], f["tag"]) for f in again]
    other = PATTERNS["multi_job"](t, 80_000, jobs=2, mice=4, mice_bytes=1000, job_seed=2)
    assert [(f["src"], f["dst"]) for f in mice] != [
        (f["src"], f["dst"]) for f in other if f["tag"] == "mice"]


def test_new_patterns_keep_paired_sports():
    t = Topology.load(TOPO)
    for name in ("incast", "pipeline", "multi_job"):
        a = build_flows(t, name, 100_000, iterations=2, think_s=0.5, seed=1)
        b = build_flows(t, name, 100_000, iterations=2, think_s=0.5, seed=1)
        c = build_flows(t, name, 100_000, iterations=2, think_s=0.5, seed=2)
        assert [f["sport"] for f in a] == [f["sport"] for f in b]
        assert [f["sport"] for f in a] != [f["sport"] for f in c]
        assert len(a) == 2 * len(PATTERNS[name](t, 100_000))


def test_4x4_and_oversubscription_shapes():
    wide = Topology.load(TOPO_4X4)
    assert (wide.num_leaves, wide.num_spines, wide.hosts_per_leaf) == (4, 4, 2)
    assert len(wide.hosts) == 8 and len(wide.uplinks("leaf1")) == 4
    assert wide.switches["leaf1"]["first_uplink_port"] == 3

    over = Topology.load(TOPO_OVERSUB)
    assert (over.num_leaves, over.num_spines, over.hosts_per_leaf) == (4, 2, 4)
    assert over.hosts_per_leaf > over.num_spines
    assert len(over.hosts) == 16
    assert over.switches["leaf1"]["first_uplink_port"] == 5
    flows = PATTERNS["perm2"](over, 10_000)
    for leaf in over.leaves():
        out = [f for f in flows if over.hosts[f["src"]]["leaf"] == leaf]
        assert len(out) == 4
        assert len({over.hosts[f["dst"]]["leaf"] for f in out}) == 1
