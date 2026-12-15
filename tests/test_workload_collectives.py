"""T30: start_jitter_ms and chunks / chunk_gap_ms. No root, Mininet, or bmv2."""
import os
import sys
import threading
import time

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, REPO)

from common.topo import Topology  # noqa: E402
from workload.agent import Agent  # noqa: E402
from workload.collectives import SPORT_RANGE, build_flows  # noqa: E402

TOPO = os.path.join(REPO, "configs", "topologies", "leafspine_4x2.json")


def topo():
    return Topology.load(TOPO)


def test_defaults_match_unchunked_flows():
    t = topo()
    plain = build_flows(t, "perm2", 80_000, iterations=2, think_s=0.5, seed=1)
    explicit = build_flows(t, "perm2", 80_000, 2, 0.5, 1,
                           start_jitter_ms=0, chunks=1, chunk_gap_ms=0)
    assert plain == explicit
    assert all(f["start_s"] == 0.0 for f in plain if f["iter"] == 0)
    assert len({f["sport"] for f in plain}) == len(plain)


def test_jitter_does_not_change_sports_and_stays_inside_the_window():
    t = topo()
    base = build_flows(t, "perm2", 80_000, iterations=2, think_s=0.5, seed=3)
    jittered = build_flows(t, "perm2", 80_000, iterations=2, think_s=0.5, seed=3,
                           start_jitter_ms=50)
    assert [f["sport"] for f in base] == [f["sport"] for f in jittered]
    assert [f["sport"] for f in jittered] != [
        f["sport"] for f in build_flows(t, "perm2", 80_000, 2, 0.5, 4, start_jitter_ms=50)]
    span = 0.05
    for f in jittered:
        if f["iter"] == 0:
            assert 0.0 <= f["start_s"] <= span
            assert f["gap_s"] == 0.0
        else:
            assert f["start_s"] == 0.0
            assert 0.5 <= f["gap_s"] <= 0.5 + span
            assert f["deps"]
    # Same seed -> same delays.
    again = build_flows(t, "perm2", 80_000, iterations=2, think_s=0.5, seed=3,
                        start_jitter_ms=50)
    assert [f["start_s"] for f in jittered] == [f["start_s"] for f in again]
    assert [f["gap_s"] for f in jittered] == [f["gap_s"] for f in again]
    assert max(f["start_s"] for f in jittered if f["iter"] == 0) > 0.0


def test_chunks_share_sport_and_sum_to_the_message():
    t = topo()
    size = 1000
    flows = build_flows(t, "perm2", size, iterations=2, think_s=0.5, seed=1,
                        chunks=4, chunk_gap_ms=100)
    assert len(flows) == 2 * len(t.hosts) * 4
    assert [f["id"] for f in flows] == list(range(len(flows)))
    by_id = {f["id"]: f for f in flows}
    for f in flows:
        for d in f["deps"]:
            dep = by_id[d]
            assert f["src"] in (dep["src"], dep["dst"])
            assert dep["iter"] <= f["iter"]
        assert SPORT_RANGE[0] <= f["sport"] < SPORT_RANGE[1]
    # One perm2 message -> 4 pieces, same sport, sizes sum to size, gap 100 ms.
    messages = {}
    for f in flows:
        key = (f["iter"], f["src"], f["dst"])
        messages.setdefault(key, []).append(f)
    assert len(messages) == 2 * len(t.hosts)
    for pieces in messages.values():
        pieces.sort(key=lambda f: f["id"])
        assert len(pieces) == 4
        assert len({p["sport"] for p in pieces}) == 1
        assert sum(p["size_bytes"] for p in pieces) == size
        assert pieces[0]["tag"].endswith("/c0")
        for prev, cur in zip(pieces, pieces[1:]):
            assert cur["deps"] == [prev["id"]]
            assert cur["gap_s"] == 0.1
            assert cur["src"] == prev["src"] and cur["dst"] == prev["dst"]
    # Chunk gap is not jittered; only the first piece of a later iteration waits think_s.
    later_roots = [f for f in flows if f["iter"] == 1 and f["tag"].endswith("/c0")]
    assert later_roots and all(f["gap_s"] == 0.5 and f["deps"] for f in later_roots)


def test_chunk_sports_stable_across_calls_and_differ_by_seed():
    t = topo()
    kw = dict(iterations=1, chunks=3, chunk_gap_ms=100)
    a = [f["sport"] for f in build_flows(t, "all_to_all", 900, seed=2, **kw)]
    b = [f["sport"] for f in build_flows(t, "all_to_all", 900, seed=2, **kw)]
    c = [f["sport"] for f in build_flows(t, "all_to_all", 900, seed=9, **kw)]
    assert a == b and a != c
    assert len(set(a)) < len(a)          # pieces share a port
    assert len(set(a)) == len(a) // 3


def test_ring_chunk_dependency_waits_for_the_whole_previous_message():
    t = topo()
    one = build_flows(t, "ring_allreduce", 800, chunks=4, chunk_gap_ms=100, seed=1)
    by_id = {f["id"]: f for f in one}
    # A step that already had a data dependency must wait for the last piece.
    waited = [f for f in one if f["tag"].endswith("/c0") and f["deps"]]
    assert waited
    for f in waited:
        dep = by_id[f["deps"][0]]
        assert dep["tag"].endswith("/c3")
        assert f["src"] in (dep["src"], dep["dst"])


def test_bad_chunk_and_jitter_values_raise():
    t = topo()
    try:
        build_flows(t, "perm2", 100, chunks=0)
    except ValueError:
        pass
    else:
        raise AssertionError("chunks=0 should fail")
    try:
        build_flows(t, "perm2", 100, chunk_gap_ms=-1)
    except ValueError:
        pass
    else:
        raise AssertionError("negative chunk gap should fail")
    try:
        build_flows(t, "perm2", 100, start_jitter_ms=-1)
    except ValueError:
        pass
    else:
        raise AssertionError("negative jitter should fail")


def _free_port():
    import socket
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


def test_chunked_flows_reuse_source_port_on_loopback(tmp_path):
    """Two pieces, one sport, a gap: both complete (no TIME_WAIT bind failure)."""
    dport = _free_port()
    sport = 41000
    flows = [
        {"id": 0, "src": "h11", "dst": "h21", "dst_ip": "127.0.0.1",
         "size_bytes": 20000, "start_s": 0.0, "deps": [], "tag": "perm2/m0/c0",
         "iter": 0, "gap_s": 0.0, "sport": sport, "dport": dport},
        {"id": 1, "src": "h11", "dst": "h21", "dst_ip": "127.0.0.1",
         "size_bytes": 20000, "start_s": 0.0, "deps": [0], "tag": "perm2/m0/c1",
         "iter": 0, "gap_s": 0.05, "sport": sport, "dport": dport},
    ]
    t0 = time.time() + 0.2
    rx = Agent("h21", flows, t0, str(tmp_path / "rx.csv"), port=dport)
    tx = Agent("h11", flows, t0, str(tmp_path / "tx.csv"), port=_free_port())
    threads = [threading.Thread(target=a.run, args=(5,)) for a in (rx, tx)]
    for th in threads:
        th.start()
    for th in threads:
        th.join(6)
    assert not any(th.is_alive() for th in threads)
    assert tx.records and {row[0] for row in tx.records} == {0, 1}
    starts = sorted(float(row[5]) for row in tx.records)
    # gap_s is 50 ms; allow scheduler slack but require a real pause.
    assert starts[1] - starts[0] >= 0.04


def test_zero_jitter_starts_within_20ms_on_loopback(tmp_path):
    t = topo()
    flows = build_flows(t, "perm2", 8000, seed=1)
    dport = _free_port()
    for f in flows:
        f["dst_ip"] = "127.0.0.1"
        f["dport"] = dport
    # Only leaf1's two sends, so one receiver agent is enough.
    flows = [f for f in flows if f["src"] in ("h11", "h12")]
    t0 = time.time() + 0.3
    rx = Agent("h21", flows, t0, str(tmp_path / "rx.csv"), port=dport)
    senders = []
    threads = [threading.Thread(target=rx.run, args=(5,))]
    for host in ("h11", "h12"):
        agent = Agent(host, flows, t0, str(tmp_path / ("%s.csv" % host)), port=_free_port())
        senders.append(agent)
        threads.append(threading.Thread(target=agent.run, args=(5,)))
    for th in threads:
        th.start()
    for th in threads:
        th.join(6)
    assert not any(th.is_alive() for th in threads)
    starts = [float(row[5]) for agent in senders for row in agent.records]
    assert len(starts) == 2
    assert max(starts) - min(starts) < 0.020
