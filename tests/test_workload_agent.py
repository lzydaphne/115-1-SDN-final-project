"""T43: TCP_NODELAY and socket-buffer cap. No Mininet."""
import os
import socket
import sys

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, REPO)

from common.topo import Topology  # noqa: E402
from workload.agent import DEFAULT_RCV_PKTS, MSS_BYTES, flow_rcv_pkts, tune_tcp  # noqa: E402
from workload.collectives import build_flows  # noqa: E402

TOPO = os.path.join(REPO, "configs", "topologies", "leafspine_4x2.json")


def test_tune_tcp_sets_nodelay_and_optional_cap():
    sock = socket.socket()
    try:
        before = sock.getsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF)
        tune_tcp(sock, 0)
        assert sock.getsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY) == 1
        assert sock.getsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF) == before
        tune_tcp(sock, 64)
        assert sock.getsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF) >= 64 * MSS_BYTES
        assert sock.getsockopt(socket.SOL_SOCKET, socket.SO_SNDBUF) >= 64 * MSS_BYTES
    finally:
        sock.close()


def test_rcv_pkts_field_and_default():
    assert flow_rcv_pkts({}) == DEFAULT_RCV_PKTS == 64
    assert flow_rcv_pkts({"rcv_pkts": 0}) == 0
    assert flow_rcv_pkts({"rcv_pkts": 32}) == 32
    t = Topology.load(TOPO)
    plain = build_flows(t, "perm2", 1000, seed=1)
    assert all("rcv_pkts" not in f for f in plain)
    capped = build_flows(t, "perm2", 1000, seed=1, rcv_pkts=0)
    assert all(f["rcv_pkts"] == 0 for f in capped)
    assert [f["sport"] for f in plain] == [f["sport"] for f in capped]
