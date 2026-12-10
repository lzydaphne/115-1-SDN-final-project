#!/usr/bin/env python3
"""Generate GPU-cluster communication patterns as a flow list (JSON).

Flow schema (docs/interfaces.md, "flows.json"):
  {"id", "src", "dst", "dst_ip", "size_bytes", "start_s", "deps": [flow ids], "tag",
   "iter", "gap_s", "sport"}
A flow starts at ``start_s`` (relative to the experiment t0) *and* ``gap_s``
after all ``deps`` are finished as seen by the sender host (it sent them, or
fully received them). Generators must only use deps that are local to the sender.
``sport`` fixes the TCP source port (null = kernel picks one), so with the same
seed every mode sees exactly the same 5-tuples (paired comparison).

Pattern functions return one iteration; ``build_flows`` adds iterations,
think time and source ports:

  python3 -m workload.collectives perm2 --size-mb 2.5 --iterations 3 --seed 1 -o run/flows.json
  python3 -m workload.collectives ring_allreduce --size-mb 8 -o run/flows.json
"""
import argparse
import json
import os
import random
import sys

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, REPO)

from common.topo import Topology  # noqa: E402


def rank_order(topo: Topology, order):
    """Map GPU ranks to hosts. ``interleave`` puts neighbours on different leaves
    so every ring hop crosses the fabric (worst case for ECMP)."""
    if order == "sequential":
        return topo.host_names()
    per_leaf = [topo.hosts_of_leaf(leaf) for leaf in topo.leaves()]
    return [hosts[i] for i in range(topo.hosts_per_leaf) for hosts in per_leaf]


def ring_allreduce(topo, size_bytes, order="interleave", start_s=0.0, tag="ring"):
    """Ring all-reduce = reduce-scatter + all-gather: 2(N-1) steps, each rank
    sends one chunk (size/N) to its right neighbour; step k of rank i waits for
    step k-1 from rank i-1 (true data dependency)."""
    ranks = rank_order(topo, order)
    n = len(ranks)
    chunk = max(1, size_bytes // n)
    flows, prev = [], {}
    for step in range(2 * (n - 1)):
        cur = {}
        for i, src in enumerate(ranks):
            dst = ranks[(i + 1) % n]
            fid = len(flows)
            deps = [prev[(i - 1) % n]] if step > 0 else []
            flows.append({"id": fid, "src": src, "dst": dst,
                          "dst_ip": topo.hosts[dst]["ip"], "size_bytes": chunk,
                          "start_s": start_s, "deps": deps,
                          "tag": "%s/step%d" % (tag, step)})
            cur[i] = fid
        prev = cur
    return flows


def perm2(topo, size_bytes, stride=None, start_s=0.0, tag="perm2"):
    """Stride permutation: host i -> host i+stride (hosts in leaf order, wraps).

    With the default stride = hosts_per_leaf every host sends to the host in the
    same position on the next leaf, so each leaf has hosts_per_leaf flows to the
    same destination leaf: with 2 uplinks, ECMP puts both on one uplink half of
    the time. This is the stress case from docs/plans/project-plan.md 3.2 (a ring
    whose neighbouring ranks sit on different leaves); an adjacent ring
    (h11 -> h12 -> h21 ...) has only one cross-leaf flow per leaf and never collides.
    """
    hosts = topo.host_names()
    stride = stride or topo.hosts_per_leaf
    flows = []
    for i, src in enumerate(hosts):
        dst = hosts[(i + stride) % len(hosts)]
        flows.append({"id": len(flows), "src": src, "dst": dst,
                      "dst_ip": topo.hosts[dst]["ip"], "size_bytes": size_bytes,
                      "start_s": start_s, "deps": [], "tag": tag})
    return flows


def all_to_all(topo, size_bytes, start_s=0.0, tag="a2a"):
    """MoE-style all-to-all: every rank sends size/N to every other rank at once."""
    hosts = topo.host_names()
    chunk = max(1, size_bytes // len(hosts))
    flows = []
    for src in hosts:
        for dst in hosts:
            if src != dst:
                flows.append({"id": len(flows), "src": src, "dst": dst,
                              "dst_ip": topo.hosts[dst]["ip"], "size_bytes": chunk,
                              "start_s": start_s, "deps": [], "tag": tag})
    return flows


# TODO(WORKLOAD): 其他 pattern，例如
#   - incast / parameter server（多對一）
#   - pipeline parallelism（相鄰 stage 之間大量點對點）
#   - 多個 job 同時跑 + 背景小流量（mice flows），讓 CA 的優勢更明顯
#   - chunks：一筆訊息分段送、段與段之間停 chunk_gap_s（產生 flowlet 間隔）


PATTERNS = {"ring_allreduce": ring_allreduce, "all_to_all": all_to_all, "perm2": perm2}

SPORT_RANGE = (20000, 60000)


def build_flows(topo, pattern, size_bytes, iterations=1, think_s=0.0, seed=None, **kw):
    """Repeat one iteration of ``pattern`` ``iterations`` times.

    Iteration k starts on each host ``think_s`` after that host has finished
    everything it sent or received in iteration k-1 (a local barrier: deps must
    be observable by the sender). ``think_s`` models GPU compute between
    collectives and is also the gap that lets FLOWLET / CA re-pick a path, so
    keep it > FLOWLET_TIMEOUT_US.

    ``seed`` (int) gives every flow a distinct, reproducible source port.
    """
    one = PATTERNS[pattern](topo, size_bytes, **kw)
    flows = []
    prev = []                                   # flows of iteration k-1
    for k in range(iterations):
        base = len(flows)
        cur = []
        for f in one:
            g = dict(f, id=base + f["id"], deps=[base + d for d in f["deps"]],
                     iter=k, gap_s=0.0, sport=None)
            if k > 0 and not f["deps"]:
                g["deps"] = sorted(p["id"] for p in prev if g["src"] in (p["src"], p["dst"]))
                g["gap_s"] = float(think_s)
            cur.append(g)
        flows += cur
        prev = cur
    if seed is not None:
        ports = random.Random(seed).sample(range(*SPORT_RANGE), len(flows))
        for f, port in zip(flows, ports):
            f["sport"] = port
    return flows


def main():
    p = argparse.ArgumentParser(description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("pattern", choices=sorted(PATTERNS))
    p.add_argument("--topo", default="configs/topologies/leafspine_4x2.json")
    p.add_argument("--size-mb", type=float, default=8.0, help="total tensor size per rank")
    p.add_argument("--iterations", type=int, default=1)
    p.add_argument("--think-s", type=float, default=0.0)
    p.add_argument("--seed", type=int, default=None)
    p.add_argument("-o", "--output", required=True)
    a = p.parse_args()
    topo = Topology.load(a.topo)
    flows = build_flows(topo, a.pattern, int(a.size_mb * 1e6), a.iterations, a.think_s, a.seed)
    with open(a.output, "w") as f:
        json.dump({"pattern": a.pattern, "size_mb": a.size_mb, "flows": flows}, f, indent=1)
    print("wrote %d flows to %s" % (len(flows), a.output))


if __name__ == "__main__":
    main()
