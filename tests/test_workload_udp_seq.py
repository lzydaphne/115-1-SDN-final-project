"""T31: UDP sequence stream. Loopback only; no Mininet."""
import json
import os
import socket
import sys
import threading
import time

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, REPO)

from workload.collectives import PATTERNS, build_flows  # noqa: E402
from workload.udp_seq import (  # noqa: E402
    JSONL_FIELDS, pack_packet, read_jsonl, recv_stream, send_stream, stream_stats,
    unpack_packet, write_jsonl,
)
from common.topo import Topology  # noqa: E402

TOPO = os.path.join(REPO, "configs", "topologies", "leafspine_4x2.json")
CFG = os.path.join(REPO, "experiments", "configs", "t31_udp_seq_linkfail.json")


def test_packet_roundtrip_is_fixed_size():
    raw = pack_packet(7, 123.5, 200)
    assert len(raw) == 200
    assert unpack_packet(raw) == (7, 123.5)
    try:
        pack_packet(0, 0.0, 4)
    except ValueError:
        pass
    else:
        raise AssertionError("short packet should fail")


def test_fifty_missing_packets_at_500_pps():
    """A hole of 50 seqs at a perfect 500 pps schedule.

    Gap between the arrivals on either side is 51/500 = 0.102 s.
    plans/tasks.md T33 calls a 50-packet hole about 100 ms ± 2 ms; 0.102 s
    is that gap exactly, not a measured lab result.
    """
    seqs = list(range(100)) + list(range(150, 200))
    records = [{"flow": "h11-h21", "seq": s, "send_time": s / 500.0,
                "recv_time": s / 500.0} for s in seqs]
    stats = stream_stats(records)
    assert stats["packets"] == 150
    assert stats["missing"] == 50
    assert abs(stats["interruption_s"] - (51 / 500.0)) < 1e-12
    assert abs(stats["interruption_s"] - 0.100) <= 0.002


def test_contiguous_stream_has_no_hole_and_small_p99():
    records = [{"flow": "x", "seq": i, "send_time": i / 500.0, "recv_time": i / 500.0}
               for i in range(100)]
    stats = stream_stats(records)
    assert stats["missing"] == 0
    assert abs(stats["interruption_s"] - 0.002) < 1e-12
    assert abs(stats["gap_p99_s"] - 0.002) < 1e-12


def test_jsonl_roundtrip(tmp_path):
    path = str(tmp_path / "udp_seq.jsonl")
    records = [{"flow": "h11-h21", "seq": 1, "send_time": 1.0, "recv_time": 1.01}]
    write_jsonl(records, path)
    loaded = read_jsonl(path)
    assert loaded == records
    assert tuple(loaded[0]) == JSONL_FIELDS


def _free_udp_port():
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


def test_loopback_stream_has_no_holes():
    port = _free_udp_port()
    got = {}

    def receive():
        got["records"] = recv_stream(0.8, port=port, bind="127.0.0.1", flow="h11-h21")

    thread = threading.Thread(target=receive)
    thread.start()
    time.sleep(0.05)
    n = send_stream("127.0.0.1", pps=500, nbytes=200, duration_s=0.4, sport=None, port=port)
    thread.join(2)
    assert not thread.is_alive()
    records = got["records"]
    stats = stream_stats(records)
    assert n == 200
    assert stats["packets"] == 200
    assert stats["missing"] == 0
    assert [r["seq"] for r in records] == list(range(200))
    assert all(tuple(r) == JSONL_FIELDS for r in records)


def test_single_pattern_and_e4_config():
    t = Topology.load(TOPO)
    flows = PATTERNS["single"](t, 1000, src="h11", dst="h31")
    assert len(flows) == 1 and flows[0]["src"] == "h11" and flows[0]["dst"] == "h31"
    built = build_flows(t, "single", 1000, chunks=4, chunk_gap_ms=100, seed=1,
                        src="h11", dst="h31")
    assert len(built) == 4
    assert len({f["sport"] for f in built}) == 1
    with open(CFG) as fh:
        cfg = json.load(fh)
    assert cfg["workload"]["pattern"] == "single"
    assert cfg["workload"]["chunks"] == 4
    udp = cfg["udp_seq"]
    assert len(udp["flows"]) == 8
    assert udp["pps"] == 100 and udp["bytes"] == 200
    assert udp["duration_s"] == 20 and udp["port"] == 5002
    assert all(set(flow) == {"src", "dst", "sport"} for flow in udp["flows"])
    assert cfg["failure"]["at_s"] == 5.0 and cfg["failure"]["restore_at_s"] == 15.0
