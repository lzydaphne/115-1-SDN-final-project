"""Periodic congestion probes (HULA-style), injected into every leaf via PacketOut.

bmv2 cannot generate packets by itself, so the controller plays the role of
HULA's per-ToR probe generator. The data plane fills in src_leaf / path_util.
"""
import struct
import threading
import time

from controller import constants as C

BROADCAST = b"\xff" * 6
ZERO_MAC = b"\x00" * 6


def build_probe(seq):
    eth = BROADCAST + ZERO_MAC + struct.pack("!H", C.TYPE_PROBE)
    # probe_t: src_leaf(8) hop_count(8) path_util(32) seq(32); the leaf overwrites the first three
    probe = struct.pack("!BBII", 0, 0, 0, seq & 0xFFFFFFFF)
    return eth + probe


class ProbeSender(threading.Thread):
    def __init__(self, leaf_clients, interval_s):
        super().__init__(daemon=True, name="probe-sender")
        self.leaf_clients = leaf_clients
        self.interval_s = interval_s
        self.stop_event = threading.Event()
        self.seq = 0

    def run(self):
        next_t = time.monotonic()
        while not self.stop_event.is_set():
            pkt = build_probe(self.seq)
            for client in self.leaf_clients:
                client.packet_out(pkt)
            self.seq += 1
            now = time.monotonic()
            next_t += self.interval_s
            if next_t <= now:
                next_t = now + self.interval_s
            self.stop_event.wait(next_t - now)

    def stop(self):
        self.stop_event.set()
