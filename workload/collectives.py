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
think time, source ports, and the optional knobs below (they are not pattern
arguments; the experiment runner forwards every other workload key here):

  start_jitter_ms   each message starts later by U(0, start_jitter_ms) ms
  chunks            split one message into this many back-to-back flows
  chunk_gap_ms      pause between those pieces (flowlet gap; same 5-tuple)

Chunk pieces are separate flows (the agent wire format stays one message per
TCP connection) that share ``sport`` when ``seed`` is set. The tag gains
``/m<id>/c<i>`` so the pieces of one message can be grouped. ``chunk_gap_ms``
should be longer than FLOWLET_TIMEOUT_US (50 ms).

  python3 -m workload.collectives perm2 --size-mb 2.5 --iterations 3 --seed 1 -o run/flows.json
  python3 -m workload.collectives perm2 --chunks 4 --chunk-gap-ms 100 --seed 1 -o run/flows.json
  python3 -m workload.collectives ring_allreduce --size-mb 8 --start-jitter-ms 50 -o run/flows.json
"""
import argparse
import json
import os
import random
import re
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


def _one_flow(topo, src, dst, size_bytes, start_s, tag, deps):
    return {"id": None, "src": src, "dst": dst, "dst_ip": topo.hosts[dst]["ip"],
            "size_bytes": size_bytes, "start_s": start_s, "deps": deps, "tag": tag}


def single(topo, size_bytes, src=None, dst=None, start_s=0.0, tag="single"):
    """One flow. Defaults to the first host and the first host of the next leaf.

    Used as the single chunked TCP next to the UDP sequence streams (E4 / T31).
    """
    hosts = topo.host_names()
    src = src or hosts[0]
    if dst is None:
        idx = topo.hosts_per_leaf if len(hosts) > topo.hosts_per_leaf else len(hosts) - 1
        dst = hosts[idx]
    if src not in topo.hosts or dst not in topo.hosts:
        raise ValueError("unknown single src/dst %s -> %s" % (src, dst))
    if src == dst:
        raise ValueError("single src and dst are the same")
    flow = _one_flow(topo, src, dst, size_bytes, start_s, tag, [])
    flow["id"] = 0
    return [flow]


def incast(topo, size_bytes, dst=None, start_s=0.0, tag="incast"):
    """Parameter-server incast: every host except ``dst`` sends ``size_bytes`` to it."""
    hosts = topo.host_names()
    dst = dst or hosts[0]
    if dst not in topo.hosts:
        raise ValueError("unknown incast dst %s" % dst)
    flows = []
    for src in hosts:
        if src == dst:
            continue
        flows.append(_one_flow(topo, src, dst, size_bytes, start_s, tag, []))
        flows[-1]["id"] = len(flows) - 1
    return flows


def pipeline(topo, size_bytes, order="interleave", start_s=0.0, tag="pipeline"):
    """Pipeline parallelism: rank i forwards ``size_bytes`` to rank i+1.

    Stage i waits until it has received stage i-1 (the sender sees that dep).
    ``interleave`` puts neighbouring stages on different leaves.
    """
    ranks = rank_order(topo, order)
    flows = []
    prev = None
    for i in range(len(ranks) - 1):
        src, dst = ranks[i], ranks[i + 1]
        deps = [] if prev is None else [prev]
        flows.append(_one_flow(topo, src, dst, size_bytes, start_s, tag, deps))
        flows[-1]["id"] = len(flows) - 1
        prev = flows[-1]["id"]
    return flows


def multi_job(topo, size_bytes, jobs=2, mice=4, mice_bytes=10000, job_seed=1,
              order="sequential", start_s=0.0, tag="job"):
    """Several stride-permutations at once, plus background mice flows.

    Hosts are dealt round-robin into ``jobs`` groups. Each group runs one
    permutation (every member sends once). ``mice`` extra flows of
    ``mice_bytes`` are drawn from ``job_seed`` so the pairing does not depend
    on the source-port seed.
    """
    if int(jobs) < 1:
        raise ValueError("jobs must be >= 1")
    hosts = rank_order(topo, order)
    groups = [hosts[i::int(jobs)] for i in range(int(jobs))]
    groups = [g for g in groups if len(g) >= 2]
    if not groups:
        raise ValueError("not enough hosts for jobs=%s" % jobs)
    flows = []
    for ji, group in enumerate(groups):
        stride = max(1, len(group) // 2)
        if stride % len(group) == 0:
            stride = 1
        for i, src in enumerate(group):
            dst = group[(i + stride) % len(group)]
            if dst == src:
                continue
            flows.append(_one_flow(topo, src, dst, size_bytes, start_s,
                                   "%s%d" % (tag, ji), []))
            flows[-1]["id"] = len(flows) - 1
    rng = random.Random(int(job_seed))
    for _ in range(int(mice)):
        src, dst = rng.sample(hosts, 2)
        flows.append(_one_flow(topo, src, dst, int(mice_bytes), start_s, "mice", []))
        flows[-1]["id"] = len(flows) - 1
    return flows


PATTERNS = {
    "ring_allreduce": ring_allreduce,
    "all_to_all": all_to_all,
    "perm2": perm2,
    "single": single,
    "incast": incast,
    "pipeline": pipeline,
    "multi_job": multi_job,
}

SPORT_RANGE = (20000, 60000)
_CHUNK_TAG = re.compile(r"/m(\d+)/c(\d+)$")


def expand_chunks(flows, chunks, chunk_gap_s):
    """Split every message into ``chunks`` flows on one 5-tuple.

    Piece 0 keeps the original deps (remapped to the last piece of each
    dependency, so the next message waits for the whole previous one).
    Later pieces depend only on the previous piece and wait ``chunk_gap_s``.
    ``chunks <= 1`` returns ``flows`` unchanged.
    """
    chunks = int(chunks)
    if chunks <= 1:
        return flows
    if chunk_gap_s < 0:
        raise ValueError("chunk_gap_ms must be >= 0")
    groups = []
    for f in flows:
        size = int(f["size_bytes"])
        n = min(chunks, max(1, size))
        base, rem = divmod(size, n)
        sizes = [base + (1 if i < rem else 0) for i in range(n)]
        group = []
        for i, sz in enumerate(sizes):
            g = dict(f)
            g["size_bytes"] = sz
            if i == 0:
                g["deps"] = list(f["deps"])
                g["_orig_deps"] = list(f["deps"])
            else:
                g["deps"] = []
                g["gap_s"] = float(chunk_gap_s)
            g["tag"] = "%s/m%d/c%d" % (f.get("tag", ""), f["id"], i)
            group.append(g)
        groups.append(group)
    orig_last = {}
    out = []
    for orig, group in zip(flows, groups):
        for i, g in enumerate(group):
            g["id"] = len(out)
            if i > 0:
                g["deps"] = [len(out) - 1]
            out.append(g)
        orig_last[orig["id"]] = group[-1]["id"]
    for g in out:
        if "_orig_deps" in g:
            g["deps"] = [orig_last[d] for d in g.pop("_orig_deps")]
    return out


def _chunk_index(flow):
    match = _CHUNK_TAG.search(flow.get("tag") or "")
    return int(match.group(2)) if match else 0


def _message_key(flow):
    """Identity of one logical message, shared by its chunk pieces."""
    tag = flow.get("tag") or ""
    match = _CHUNK_TAG.search(tag)
    if match:
        return (flow.get("iter"), tag[:match.start()], int(match.group(1)))
    return (flow.get("iter"), flow["id"])


def _apply_start_jitter(flows, start_jitter_ms, seed):
    """Delay each message start by U(0, start_jitter_ms). Chunk pieces stay put.

    Roots (no deps) move ``start_s``. Flows that already wait on a barrier add
    the delay to ``gap_s``, because their start is ``deps_done + gap_s``.
    The RNG is not the source-port RNG, so jitter does not change 5-tuples.
    """
    if not start_jitter_ms:
        return
    if start_jitter_ms < 0:
        raise ValueError("start_jitter_ms must be >= 0")
    rng = random.Random("start_jitter:%s" % ("" if seed is None else int(seed)))
    span = float(start_jitter_ms) / 1000.0
    for f in flows:
        if _chunk_index(f) > 0:
            continue
        delay = rng.uniform(0.0, span)
        if f["deps"]:
            f["gap_s"] = float(f.get("gap_s", 0.0)) + delay
        else:
            f["start_s"] = float(f["start_s"]) + delay


def _assign_sports(flows, seed, chunks):
    if seed is None:
        return
    rng = random.Random(seed)
    if int(chunks) <= 1:
        # Same call as before chunks existed: one port per flow, this RNG only.
        ports = rng.sample(range(*SPORT_RANGE), len(flows))
        for f, port in zip(flows, ports):
            f["sport"] = port
        return
    order = []
    index = {}
    for f in flows:
        key = _message_key(f)
        if key not in index:
            index[key] = len(order)
            order.append(key)
    ports = rng.sample(range(*SPORT_RANGE), len(order))
    for f in flows:
        f["sport"] = ports[index[_message_key(f)]]


def build_flows(topo, pattern, size_bytes, iterations=1, think_s=0.0, seed=None,
                start_jitter_ms=0.0, chunks=1, chunk_gap_ms=0.0, rcv_pkts=None, **kw):
    """Repeat one iteration of ``pattern`` ``iterations`` times.

    Iteration k starts on each host ``think_s`` after that host has finished
    everything it sent or received in iteration k-1 (a local barrier: deps must
    be observable by the sender). ``think_s`` models GPU compute between
    collectives and is also the gap that lets FLOWLET / CA re-pick a path, so
    keep it > FLOWLET_TIMEOUT_US.

    ``seed`` (int) gives every flow a distinct, reproducible source port.
    With ``chunks`` > 1 the pieces of one message share that port.

    ``start_jitter_ms`` and ``chunks`` / ``chunk_gap_ms`` implement the
    optional knobs in docs/plans/project-plan.md section 3.1. Defaults keep
    the previous flow list (apart from chunk tags, which are only added when
    ``chunks`` > 1).
    """
    if int(chunks) < 1:
        raise ValueError("chunks must be >= 1")
    if float(chunk_gap_ms) < 0:
        raise ValueError("chunk_gap_ms must be >= 0")
    one = expand_chunks(PATTERNS[pattern](topo, size_bytes, **kw),
                        chunks, float(chunk_gap_ms) / 1000.0)
    flows = []
    prev = []                                   # flows of iteration k-1
    for k in range(iterations):
        base = len(flows)
        cur = []
        for f in one:
            g = dict(f, id=base + f["id"], deps=[base + d for d in f["deps"]],
                     iter=k, gap_s=float(f.get("gap_s", 0.0)), sport=None)
            if k > 0 and not f["deps"]:
                g["deps"] = sorted(p["id"] for p in prev if g["src"] in (p["src"], p["dst"]))
                g["gap_s"] = float(think_s)
            cur.append(g)
        flows += cur
        prev = cur
    _apply_start_jitter(flows, float(start_jitter_ms), seed)
    _assign_sports(flows, seed, chunks)
    # Optional. Absent -> the agent caps buffers at DEFAULT_RCV_PKTS.
    # 0 -> agent leaves the socket buffers alone (ceiling measurements).
    if rcv_pkts is not None:
        for f in flows:
            f["rcv_pkts"] = int(rcv_pkts)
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
    p.add_argument("--start-jitter-ms", type=float, default=0.0,
                   help="random start delay per message, uniform in [0, this]")
    p.add_argument("--chunks", type=int, default=1,
                   help="split each message into N flows that share a source port")
    p.add_argument("--chunk-gap-ms", type=float, default=0.0,
                   help="idle gap between chunks (should exceed flowlet timeout)")
    p.add_argument("--rcv-pkts", type=int, default=None,
                   help="stamp rcv_pkts on every flow; 0 disables the socket-buffer cap")
    p.add_argument("--order", choices=["interleave", "sequential"], default=None)
    p.add_argument("--src", default=None, help="single-flow source host, e.g. h11")
    p.add_argument("--dst", default=None, help="single or incast destination host")
    p.add_argument("--jobs", type=int, default=None)
    p.add_argument("--mice", type=int, default=None)
    p.add_argument("--mice-bytes", type=int, default=None)
    p.add_argument("--job-seed", type=int, default=None)
    p.add_argument("-o", "--output", required=True)
    a = p.parse_args()
    kw = {}
    for name in ("order", "src", "dst", "jobs", "mice", "mice_bytes", "job_seed"):
        value = getattr(a, name)
        if value is not None:
            kw[name] = value
    topo = Topology.load(a.topo)
    flows = build_flows(topo, a.pattern, int(a.size_mb * 1e6), a.iterations, a.think_s,
                        a.seed, start_jitter_ms=a.start_jitter_ms, chunks=a.chunks,
                        chunk_gap_ms=a.chunk_gap_ms, rcv_pkts=a.rcv_pkts, **kw)
    with open(a.output, "w") as f:
        json.dump({"pattern": a.pattern, "size_mb": a.size_mb, "flows": flows}, f, indent=1)
    print("wrote %d flows to %s" % (len(flows), a.output))


if __name__ == "__main__":
    main()
