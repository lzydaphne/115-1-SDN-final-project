"""Periodic telemetry -> CSV (consumed by analysis/).

CSV schemas (docs/interfaces.md):
  port_stats.csv: time_s, switch, port, tx_packets, tx_bytes      (cumulative)
  lb_events.csv:  time_s, switch, event, packets                   (cumulative)
"""
import csv
import threading
import time

from controller import constants as C


class PortStatsMonitor(threading.Thread):
    def __init__(self, clients, interval_s, csv_path, events_csv_path=None):
        super().__init__(daemon=True, name="monitor")
        self.clients = clients
        self.interval_s = interval_s
        self.csv_path = csv_path
        self.events_csv_path = events_csv_path
        self.stop_event = threading.Event()

    def run(self):
        t0 = time.time()
        ev_f = open(self.events_csv_path, "w", newline="") if self.events_csv_path else None
        ev_w = csv.writer(ev_f) if ev_f else None
        if ev_w:
            ev_w.writerow(["time_s", "switch", "event", "packets"])
        with open(self.csv_path, "w", newline="") as f:
            w = csv.writer(f)
            w.writerow(["time_s", "switch", "port", "tx_packets", "tx_bytes"])
            while not self.stop_event.wait(self.interval_s):
                now = round(time.time() - t0, 3)
                for sw, client in self.clients.items():
                    for port, (pkts, nbytes) in sorted(client.read_counter(C.CTR_EGRESS).items()):
                        if pkts:
                            w.writerow([now, sw, port, pkts, nbytes])
                    if ev_w:
                        for idx, (pkts, _) in sorted(client.read_counter(C.CTR_EVENTS).items()):
                            if pkts:
                                ev_w.writerow([now, sw, C.EVENTS.get(idx, idx), pkts])
                f.flush()
                if ev_f:
                    ev_f.flush()
                # TODO(CTRL): 也記錄 port_util / path_util / best_hop register
                #   （common.bmv2_cli.register_read_all），讓報告能畫出
                #   「壅塞值 vs 時間」和「best_hop 何時切換」。
        if ev_f:
            ev_f.close()

    def stop(self):
        self.stop_event.set()
