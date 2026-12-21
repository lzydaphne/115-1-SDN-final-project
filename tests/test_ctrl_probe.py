"""Unit tests for Role B periodic probe sender (T15 / ``controller/probe.py``).

Needs no root, Mininet, or bmv2: ``python3 -m pytest tests/test_ctrl_probe.py -q``.
"""
import os
import struct
import sys

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, REPO)

from controller import constants as C  # noqa: E402
from controller import probe  # noqa: E402


class FakeClock:
    def __init__(self, start=0.0):
        self.t = start

    def __call__(self):
        return self.t


class FakeStopEvent:
    def __init__(self, clock, max_waits, stall_on=None):
        self.clock = clock
        self.max_waits = max_waits
        self.stall_on = stall_on or {}
        self.waits = []
        self._stopped = False

    def is_set(self):
        return self._stopped

    def wait(self, timeout):
        self.waits.append(timeout)
        idx = len(self.waits) - 1
        self.clock.t += self.stall_on.get(idx, timeout)
        if len(self.waits) >= self.max_waits:
            self._stopped = True
        return self._stopped


class FakeClient:
    def __init__(self, clock, send_cost_s=0.0):
        self.clock = clock
        self.send_cost_s = send_cost_s
        self.sent = []

    def packet_out(self, payload):
        self.sent.append((self.clock.t, payload))
        self.clock.t += self.send_cost_s


def test_build_probe_wire_format():
    pkt = probe.build_probe(0x1_0000_0005)
    assert len(pkt) == 14 + 10
    dst, src, ethertype = struct.unpack("!6s6sH", pkt[:14])
    assert dst == b"\xff" * 6
    assert src == b"\x00" * 6
    assert ethertype == C.TYPE_PROBE
    src_leaf, hop_count, path_util, seq = struct.unpack("!BBII", pkt[14:])
    assert (src_leaf, hop_count, path_util, seq) == (0, 0, 0, 5)


def test_probe_sender_steady_cadence_no_drift(monkeypatch):
    clock = FakeClock(start=10.0)
    monkeypatch.setattr(probe.time, "monotonic", clock)
    client = FakeClient(clock, send_cost_s=0.01)
    sender = probe.ProbeSender([client], interval_s=0.05)
    stop = FakeStopEvent(clock, max_waits=3)
    sender.stop_event = stop

    sender.run()

    assert [round(w, 6) for w in stop.waits] == [0.04, 0.04, 0.04]
    assert [round(t, 6) for t, _ in client.sent] == [10.0, 10.05, 10.10]
    seqs = [struct.unpack("!I", p[20:24])[0] for _, p in client.sent]
    assert seqs == [0, 1, 2]


def test_probe_sender_does_not_burst_after_stall(monkeypatch):
    clock = FakeClock(start=0.0)
    monkeypatch.setattr(probe.time, "monotonic", clock)
    client = FakeClient(clock, send_cost_s=0.0)
    sender = probe.ProbeSender([client], interval_s=0.05)
    # Wait #0 stalls for 0.50s (10 probe intervals).
    stop = FakeStopEvent(clock, max_waits=4, stall_on={0: 0.50})
    sender.stop_event = stop

    sender.run()

    assert [round(w, 6) for w in stop.waits] == [0.05, 0.05, 0.05, 0.05]
    assert [round(t, 6) for t, _ in client.sent] == [0.0, 0.50, 0.55, 0.60]
    assert sender.seq == 4


def test_probe_sender_resets_schedule_when_send_exceeds_interval(monkeypatch):
    clock = FakeClock(start=0.0)
    monkeypatch.setattr(probe.time, "monotonic", clock)
    client = FakeClient(clock, send_cost_s=0.08)
    sender = probe.ProbeSender([client], interval_s=0.05)
    stop = FakeStopEvent(clock, max_waits=3)
    sender.stop_event = stop

    sender.run()

    assert [round(w, 6) for w in stop.waits] == [0.05, 0.05, 0.05]
    assert [round(t, 6) for t, _ in client.sent] == [0.0, 0.13, 0.26]
