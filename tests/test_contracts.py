"""Fast checks that need no root / Mininet / bmv2:  python3 -m pytest tests -q

They guard the shared conventions in docs/interfaces.md so that one module's
change does not silently break another's.
"""
import glob
import json
import os
import re
import sys

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, REPO)

from common.topo import Topology  # noqa: E402
from controller import constants as C  # noqa: E402
from workload.collectives import PATTERNS, SPORT_RANGE, build_flows  # noqa: E402

TOPOS = sorted(glob.glob(os.path.join(REPO, "configs", "topologies", "*.json")))


def p4_defines():
    text = open(os.path.join(REPO, "p4src", "include", "defines.p4")).read()
    vals = {}
    for name, val in re.findall(r"const\s+bit<\d+>\s+(\w+)\s*=\s*(\w+);", text):
        vals[name] = int(val, 0)
    for name, val in re.findall(r"#define\s+(\w+)\s+(\d+)", text):
        vals[name] = int(val)
    return vals


def test_constants_match_p4():
    d = p4_defines()
    assert d["TYPE_PROBE"] == C.TYPE_PROBE
    assert d["CPU_PORT"] == C.CPU_PORT
    assert d["ROLE_LEAF"] == C.ROLE_LEAF and d["ROLE_SPINE"] == C.ROLE_SPINE
    assert d["LB_MODE_ECMP"] == C.LB_MODES["ecmp"]
    assert d["LB_MODE_FLOWLET"] == C.LB_MODES["flowlet"]
    assert d["LB_MODE_CA"] == C.LB_MODES["ca"]
    assert d["NUM_EVENTS"] == C.NUM_EVENTS
    for idx, name in C.EVENTS.items():
        assert d["EV_" + name.upper()] == idx, name
    assert d["MCAST_GRP_UPLINKS"] == C.MCAST_GRP_UPLINKS
    assert d["MCAST_GRP_LEAVES"] == C.MCAST_GRP_LEAVES
    for k in ("MAX_PORTS", "MAX_LEAVES", "MAX_SPINES", "ECMP_BUCKETS"):
        assert d[k] == getattr(C, k), k


def test_topologies_follow_plan():
    assert TOPOS
    for path in TOPOS:
        t = Topology.load(path)
        assert len(t.leaves()) == t.num_leaves and len(t.spines()) == t.num_spines
        assert t.num_leaves < C.MAX_LEAVES and t.num_spines <= C.MAX_SPINES
        for leaf in t.leaves():
            lid = t.leaf_id(leaf)
            first = t.switches[leaf]["first_uplink_port"]
            ports = [p for _, p in t.uplinks(leaf)]
            assert ports == list(range(first, first + t.num_spines)), leaf
            assert max(ports) < C.MAX_PORTS
            for h in t.hosts_of_leaf(leaf):
                assert t.hosts[h]["ip"].startswith("10.0.%d." % lid)
                assert t.hosts[h]["port"] < first
        for sp in t.spines():
            for leaf in t.leaves():
                assert t.port_towards(sp, leaf) == t.leaf_id(leaf)


def test_patterns_produce_valid_flows():
    t = Topology.load(TOPOS[0])
    for name, gen in PATTERNS.items():
        flows = gen(t, 1_000_000)
        ids = {f["id"] for f in flows}
        assert ids == set(range(len(flows))), name
        for f in flows:
            assert f["src"] != f["dst"] and f["src"] in t.hosts and f["dst"] in t.hosts
            for d in f["deps"]:
                dep = flows[d]
                # deps must be observable by the sender host
                assert f["src"] in (dep["src"], dep["dst"]), (name, f, dep)
            json.dumps(f)


def test_build_flows_iterations_and_seed():
    t = Topology.load(TOPOS[0])
    for name in PATTERNS:
        one = PATTERNS[name](t, 1_000_000)
        flows = build_flows(t, name, 1_000_000, iterations=3, think_s=0.5, seed=1)
        assert len(flows) == 3 * len(one)
        assert [f["id"] for f in flows] == list(range(len(flows)))
        for f in flows:
            for d in f["deps"]:
                dep = flows[d]
                assert dep["iter"] <= f["iter"]
                assert f["src"] in (dep["src"], dep["dst"]), (name, f, dep)
            if f["iter"] > 0 and f["gap_s"] > 0:
                assert f["deps"], f          # think time only after a local barrier
        sports = [f["sport"] for f in flows]
        assert len(set(sports)) == len(sports)
        assert all(SPORT_RANGE[0] <= p < SPORT_RANGE[1] for p in sports)
        # same seed -> same 5-tuples (paired comparison across modes)
        assert sports == [f["sport"] for f in build_flows(t, name, 1_000_000, 3, 0.5, 1)]
        assert sports != [f["sport"] for f in build_flows(t, name, 1_000_000, 3, 0.5, 2)]


def test_perm2_loads_each_leaf_with_one_destination_leaf():
    t = Topology.load(TOPOS[0])
    flows = PATTERNS["perm2"](t, 1_000_000)
    assert len(flows) == len(t.hosts)
    for leaf in t.leaves():
        out = [f for f in flows if t.hosts[f["src"]]["leaf"] == leaf]
        dst_leaves = {t.hosts[f["dst"]]["leaf"] for f in out}
        assert len(out) == t.hosts_per_leaf and len(dst_leaves) == 1 and leaf not in dst_leaves
