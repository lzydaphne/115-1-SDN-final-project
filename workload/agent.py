#!/usr/bin/env python3
"""Per-host traffic agent (runs inside a Mininet host namespace).

It (1) serves incoming flows and (2) sends this host's flows from flows.json,
respecting ``start_s`` and ``deps``. One TCP connection per flow, so every flow
gets its own 5-tuple (and its own ECMP hash).

Wire format: 12-byte header (flow_id u32, size u64), then ``size`` bytes;
the receiver answers 1 byte after reading everything, so the sender's FCT
includes delivery.

Each socket sets TCP_NODELAY. Unless the flow sets ``rcv_pkts`` to 0, send
and receive buffers are capped at ``rcv_pkts`` * 1460 bytes (default 64,
the published ``queue_depth_pkts``). An autotuned window is hundreds of
packets and overshoots that queue in one burst; TCP then waits on RTO and
the ECMP FCT tail stretches. This does not change the wire format.

Output CSV (docs/interfaces.md, "flows.csv"):
  flow_id, src, dst, size_bytes, tag, start_time, end_time, fct_s, iter, sport
(start_time/end_time are absolute epoch seconds; all hosts share one clock.)

  python3 -m workload.agent --host h11 --flows run/flows.json --t0 <epoch> \
      --out results/x/h11.csv
"""
import argparse
import csv
import errno
import json
import socket
import struct
import threading
import time

PORT = 5001
HDR = struct.Struct("!IQ")
BUF = 64 * 1024
MSS_BYTES = 1460
DEFAULT_RCV_PKTS = 64  # configs/topologies defaults.queue_depth_pkts


def flow_rcv_pkts(flow):
    """Packets of socket buffer. Missing field -> DEFAULT_RCV_PKTS; 0 -> no cap."""
    if not flow or "rcv_pkts" not in flow:
        return DEFAULT_RCV_PKTS
    return int(flow["rcv_pkts"])


def tune_tcp(sock, rcv_pkts):
    """TCP_NODELAY, and a socket-buffer cap when ``rcv_pkts`` > 0."""
    sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
    if rcv_pkts:
        nbytes = int(rcv_pkts) * MSS_BYTES
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_SNDBUF, nbytes)
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, nbytes)


def recv_exact(sock, n):
    data = b""
    while len(data) < n:
        chunk = sock.recv(n - len(data))
        if not chunk:
            raise ConnectionError("peer closed")
        data += chunk
    return data


def close_socket(sock, linger=False):
    """Close ``sock``. ``linger`` sends RST so a fixed source port can be reused
    before TIME_WAIT ends (chunk pieces share ``sport`` and open one connection
    each; the wire format is still one message per connection)."""
    try:
        if linger:
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, struct.pack("ii", 1, 0))
    except OSError:
        pass
    try:
        sock.close()
    except OSError:
        pass


class Agent:
    def __init__(self, host, flows, t0, out_path, port=PORT, live_path=None):
        self.host = host
        self.live_path = live_path   # optional: one CSV line per finished flow, written at once
        self.t0 = t0
        self.out_path = out_path
        self.port = port
        self.by_id = {f["id"]: f for f in flows}
        self.my_flows = [f for f in flows if f["src"] == host]
        self.expected_rx = {f["id"] for f in flows if f["dst"] == host}
        self.done = {}               # flow id -> finish time, from this host's point of view
        self.cv = threading.Condition()
        self.records = []

    # ------------------------------------------------------------- receive
    def serve(self, ready):
        srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        srv.bind(("0.0.0.0", self.port))
        srv.listen(128)
        ready.set()
        while True:
            conn, _ = srv.accept()
            threading.Thread(target=self.handle, args=(conn,), daemon=True).start()

    def handle(self, conn):
        fid = None
        try:
            tune_tcp(conn, DEFAULT_RCV_PKTS)
            fid, size = HDR.unpack(recv_exact(conn, HDR.size))
            tune_tcp(conn, flow_rcv_pkts(self.by_id.get(fid)))
            left = size
            while left:
                chunk = conn.recv(min(BUF, left))
                if not chunk:
                    return
                left -= len(chunk)
            conn.sendall(b"\x01")
        except OSError:
            return
        finally:
            close_socket(conn)
        self.mark_done(fid)

    # ---------------------------------------------------------------- send
    def mark_done(self, fid):
        with self.cv:
            self.done[fid] = time.time()
            self.cv.notify_all()

    def _sport_shared(self, sport):
        if not sport:
            return False
        return sum(1 for f in self.my_flows if f.get("sport") == sport) > 1

    @staticmethod
    def connect(ip, sport=None, retries=50, dport=PORT, rcv_pkts=DEFAULT_RCV_PKTS):
        for i in range(retries + 1):  # 對方 agent 可能還沒 listen
            s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            if sport:                  # 固定 source port -> 同一個 seed 的 5-tuple 完全相同
                try:
                    s.bind(("0.0.0.0", sport))
                except OSError as exc:
                    s.close()
                    if exc.errno != errno.EADDRINUSE or i == retries:
                        raise
                    time.sleep(0.05)
                    continue
            try:
                s.connect((ip, dport))
                tune_tcp(s, rcv_pkts)
                return s
            except ConnectionRefusedError:
                s.close()
                if i == retries:
                    raise
                time.sleep(0.1)

    def send_flow(self, f):
        with self.cv:
            self.cv.wait_for(lambda: all(d in self.done for d in f["deps"]))
            deps_done = max([self.done[d] for d in f["deps"]], default=0.0)
        start_at = max(self.t0 + f["start_s"], deps_done + f.get("gap_s", 0.0))
        delay = start_at - time.time()
        if delay > 0:
            time.sleep(delay)
        payload = b"\x00" * BUF
        start = time.time()
        linger = self._sport_shared(f.get("sport"))
        s = self.connect(f["dst_ip"], f.get("sport"), dport=f.get("dport", PORT),
                         rcv_pkts=flow_rcv_pkts(f))
        try:
            s.sendall(HDR.pack(f["id"], f["size_bytes"]))
            left = f["size_bytes"]
            while left:
                n = min(BUF, left)
                s.sendall(payload[:n])
                left -= n
            recv_exact(s, 1)
        finally:
            close_socket(s, linger=linger)
        end = time.time()
        self.mark_done(f["id"])
        rec = [f["id"], f["src"], f["dst"], f["size_bytes"], f["tag"],
               "%.6f" % start, "%.6f" % end, "%.6f" % (end - start),
               f.get("iter", 0), f.get("sport") or ""]
        with self.cv:
            self.records.append(rec)
            if self.live_path:                       # experiments/demo.py tails this
                with open(self.live_path, "a") as fh:
                    fh.write(",".join(str(x) for x in rec) + "\n")

    def run(self, timeout_s):
        ready = threading.Event()
        threading.Thread(target=self.serve, args=(ready,), daemon=True).start()
        ready.wait()
        senders = [threading.Thread(target=self.send_flow, args=(f,), daemon=True)
                   for f in self.my_flows]
        for t in senders:
            t.start()
        deadline = time.time() + timeout_s
        for t in senders:
            t.join(max(0.0, deadline - time.time()))
        # 也等收完別人送來的 flow，避免 sender 先結束、對方還在傳
        with self.cv:
            self.cv.wait_for(lambda: self.expected_rx <= self.done.keys(),
                             timeout=max(0.0, deadline - time.time()))
        with open(self.out_path, "w", newline="") as fh:
            w = csv.writer(fh)
            w.writerow(["flow_id", "src", "dst", "size_bytes", "tag",
                        "start_time", "end_time", "fct_s", "iter", "sport"])
            w.writerows(sorted(self.records))
        missing = len(self.my_flows) - len(self.records)
        print("%s: sent %d flows, %d unfinished" % (self.host, len(self.records), missing))
        return missing == 0


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--host", required=True)
    p.add_argument("--flows", required=True)
    p.add_argument("--t0", type=float, required=True, help="experiment start (epoch s)")
    p.add_argument("--out", required=True)
    p.add_argument("--timeout-s", type=float, default=120)
    p.add_argument("--live-out", help="also append each finished flow to this CSV right away")
    a = p.parse_args()
    with open(a.flows) as f:
        flows = json.load(f)["flows"]
    ok = Agent(a.host, flows, a.t0, a.out, live_path=a.live_out).run(a.timeout_s)
    raise SystemExit(0 if ok else 1)


if __name__ == "__main__":
    main()
