#!/usr/bin/env python3
"""Fixed-rate UDP sequence stream (T31).

Measures how long a link failure interrupts delivery. The receiver records
every datagram; interruption time is the longest gap between arrivals
(docs/plans/project-plan.md section 7).

Packet (network order), padded with zeros to ``bytes`` (default 200):
  seq u32, send_time f64     # send_time is epoch seconds

jsonl, one object per received packet. This is the producer-side contract
for ``udp_seq.jsonl`` (``docs/interfaces.md`` is owned by role D and does
not list it yet):
  {"flow": "h11-h21", "seq": 0, "send_time": <epoch s>, "recv_time": <epoch s>}

Experiment config key ``udp_seq`` (see
``experiments/configs/t31_udp_seq_linkfail.json``). Role D's runner is
expected to start this module when the key is present:
  {"pps": 100, "bytes": 200, "duration_s": 20, "port": 5002,
   "flows": [{"src": "h11", "dst": "h21", "sport": 41001}, ...]}
Until the runner launches ``python3 -m workload.udp_seq``, a config with
``udp_seq`` still runs only the TCP workload.

Defaults: 500 pps, 200 bytes, UDP port 5002 (TCP agents use 5001).

  python3 -m workload.udp_seq recv --port 5002 --duration-s 10 --flow h11-h21 -o udp_seq.jsonl
  python3 -m workload.udp_seq send --dst 10.0.2.1 --pps 500 --bytes 200 --duration-s 10 --sport 41001
  python3 -m workload.udp_seq report -i udp_seq.jsonl
"""
import argparse
import json
import math
import socket
import struct
import time

PORT = 5002
DEFAULT_PPS = 500
DEFAULT_BYTES = 200
JSONL_FIELDS = ("flow", "seq", "send_time", "recv_time")
HDR = struct.Struct("!Id")


def pack_packet(seq, send_time, nbytes):
    if nbytes < HDR.size:
        raise ValueError("bytes must be >= %d" % HDR.size)
    return HDR.pack(int(seq), float(send_time)) + b"\x00" * (nbytes - HDR.size)


def unpack_packet(data):
    if len(data) < HDR.size:
        raise ValueError("short packet")
    seq, send_time = HDR.unpack(data[:HDR.size])
    return seq, send_time


def send_stream(dst, pps=DEFAULT_PPS, nbytes=DEFAULT_BYTES, duration_s=10.0,
                sport=None, port=PORT):
    """Send ``round(duration_s * pps)`` packets on a fixed schedule. Returns the count."""
    if pps <= 0:
        raise ValueError("pps must be > 0")
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        if sport:
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            sock.bind(("0.0.0.0", int(sport)))
        n = int(round(float(duration_s) * float(pps)))
        start = time.time()
        interval = 1.0 / float(pps)
        for seq in range(n):
            target = start + seq * interval
            delay = target - time.time()
            if delay > 0:
                time.sleep(delay)
            sock.sendto(pack_packet(seq, time.time(), int(nbytes)), (dst, int(port)))
        return n
    finally:
        sock.close()


def recv_stream(duration_s, port=PORT, bind="0.0.0.0", flow=""):
    """Collect packets for ``duration_s`` seconds. Returns a list of records."""
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        sock.bind((bind, int(port)))
        sock.settimeout(0.2)
        end = time.time() + float(duration_s)
        records = []
        while time.time() < end:
            try:
                data, _addr = sock.recvfrom(65535)
            except socket.timeout:
                continue
            try:
                seq, send_time = unpack_packet(data)
            except (struct.error, ValueError):
                continue
            records.append({"flow": flow, "seq": seq, "send_time": send_time,
                            "recv_time": time.time()})
        return records
    finally:
        sock.close()


def write_jsonl(records, path):
    with open(path, "w") as fh:
        for rec in records:
            fh.write(json.dumps(rec) + "\n")


def read_jsonl(path):
    records = []
    with open(path) as fh:
        for line in fh:
            line = line.strip()
            if line:
                records.append(json.loads(line))
    return records


def _percentile(sorted_xs, pct):
    if not sorted_xs:
        return None
    idx = min(len(sorted_xs) - 1, max(0, math.ceil(pct / 100.0 * len(sorted_xs)) - 1))
    return sorted_xs[idx]


def stream_stats(records):
    """Measured delivery stats. No guess about why a gap happened.

    ``interruption_s`` is the max gap between consecutive recv_time values
    (0 when fewer than 2 packets arrived). ``missing`` counts sequence numbers
    absent between the smallest and largest seq that did arrive.
    """
    stats = {"packets": len(records), "missing": 0, "interruption_s": 0.0,
             "gap_p99_s": None}
    if not records:
        return stats
    by_recv = sorted(records, key=lambda r: (r["recv_time"], r["seq"]))
    gaps = [by_recv[i]["recv_time"] - by_recv[i - 1]["recv_time"]
            for i in range(1, len(by_recv))]
    if gaps:
        gaps.sort()
        stats["interruption_s"] = gaps[-1]
        stats["gap_p99_s"] = _percentile(gaps, 99)
    seqs = sorted(r["seq"] for r in records)
    got = set(seqs)
    stats["missing"] = sum(1 for s in range(seqs[0], seqs[-1] + 1) if s not in got)
    stats["seq_min"] = seqs[0]
    stats["seq_max"] = seqs[-1]
    return stats


def main():
    p = argparse.ArgumentParser(description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)

    s = sub.add_parser("send", help="send a paced sequence stream")
    s.add_argument("--dst", required=True)
    s.add_argument("--port", type=int, default=PORT)
    s.add_argument("--pps", type=float, default=DEFAULT_PPS)
    s.add_argument("--bytes", type=int, default=DEFAULT_BYTES)
    s.add_argument("--duration-s", type=float, default=10.0)
    s.add_argument("--sport", type=int, default=None)

    r = sub.add_parser("recv", help="record arrivals as jsonl")
    r.add_argument("--bind", default="0.0.0.0")
    r.add_argument("--port", type=int, default=PORT)
    r.add_argument("--duration-s", type=float, default=10.0)
    r.add_argument("--flow", default="")
    r.add_argument("-o", "--output", required=True)

    rep = sub.add_parser("report", help="print measured stats for a jsonl file")
    rep.add_argument("-i", "--input", required=True)

    a = p.parse_args()
    if a.cmd == "send":
        n = send_stream(a.dst, a.pps, a.bytes, a.duration_s, a.sport, a.port)
        print("sent %d packets" % n)
    elif a.cmd == "recv":
        records = recv_stream(a.duration_s, a.port, a.bind, a.flow)
        write_jsonl(records, a.output)
        print("wrote %d packets to %s" % (len(records), a.output))
        print(json.dumps(stream_stats(records)))
    else:
        print(json.dumps(stream_stats(read_jsonl(a.input))))


if __name__ == "__main__":
    main()
