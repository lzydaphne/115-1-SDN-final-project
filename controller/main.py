#!/usr/bin/env python3
"""P4Runtime controller for the leaf-spine fabric.

Startup:  push pipeline -> install routes / ECMP / multicast -> queue rates
          -> print "READY" (experiments/run_experiment.py waits for this line)
Runtime:  probe sender (CA mode), port-stats / event monitor, link failover.

  python3 -m controller.main --topo configs/topologies/leafspine_4x2.json \
      --switches run/switches.json --mode ca
"""
import argparse
import os
import signal
import sys
import threading

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, REPO)

import json  # noqa: E402

from common.topo import Topology  # noqa: E402
from controller import constants as C  # noqa: E402
from controller import routing  # noqa: E402
from controller.failover import LinkFailoverManager  # noqa: E402
from controller.monitor import PortStatsMonitor  # noqa: E402
from controller.p4rt import SwitchClient, load_p4info  # noqa: E402
from controller.probe import ProbeSender  # noqa: E402


def parse_args():
    p = argparse.ArgumentParser()
    p.add_argument("--topo", required=True)
    p.add_argument("--switches", default=os.path.join(REPO, "run", "switches.json"),
                   help="written by topology/network.py")
    p.add_argument("--p4info", default=os.path.join(REPO, "build", "lb.p4info.txtpb"))
    p.add_argument("--bmv2-json", default=os.path.join(REPO, "build", "lb.json"))
    p.add_argument("--mode", choices=sorted(C.LB_MODES), default="ecmp")
    p.add_argument("--probe-interval-ms", type=float, default=None,
                   help="0 disables probes (default: 50 in ca mode, 0 in ecmp mode). "
                        "Probe load per leaf downlink = (leaves-1)/interval pps; "
                        "keep it well below the fabric rate_pps")
    p.add_argument("--monitor-interval-s", type=float, default=0.5)
    p.add_argument("--out-dir", default=os.path.join(REPO, "logs"),
                   help="where port_stats.csv / lb_events.csv / failover.csv are written")
    p.add_argument("--no-failover", action="store_true")
    p.add_argument("--failover-interval-ms", type=float, default=50.0,
                   help="failover detector polling interval in ms (default: 50)")
    p.add_argument("--failover-detector", choices=["counter", "probe", "event"],
                   default="counter",
                   help="link failure detection method (default: counter)")
    p.add_argument("--failover-event-file", default=None,
                   help="JSONL failure event file when --failover-detector=event")
    return p.parse_args()


def main():
    a = parse_args()
    topo = Topology.load(a.topo)
    with open(a.switches) as f:
        sw_info = json.load(f)
    p4info = load_p4info(a.p4info)
    os.makedirs(a.out_dir, exist_ok=True)

    clients = {}
    for sw in topo.switches:
        i = sw_info[sw]
        clients[sw] = SwitchClient(sw, i["grpc_port"], i["device_id"], i["thrift_port"],
                                   p4info, log_dir=a.out_dir)
        clients[sw].install_pipeline(a.p4info, a.bmv2_json)
    routing.install_all(clients, topo, a.mode)

    threads = []
    probe_ms = a.probe_interval_ms if a.probe_interval_ms is not None else \
        (50.0 if a.mode == "ca" else 0.0)
    if probe_ms > 0:
        threads.append(ProbeSender([clients[l] for l in topo.leaves()], probe_ms / 1000.0))
    threads.append(PortStatsMonitor(clients, a.monitor_interval_s,
                                    os.path.join(a.out_dir, "port_stats.csv"),
                                    os.path.join(a.out_dir, "lb_events.csv")))
    if not a.no_failover:
        threads.append(LinkFailoverManager(
            clients, topo,
            interval_s=a.failover_interval_ms / 1000.0,
            csv_path=os.path.join(a.out_dir, "failover.csv"),
            detector=a.failover_detector,
            event_file=a.failover_event_file,
            probes_active=probe_ms > 0,
        ))
    for t in threads:
        t.start()

    print("mode=%s probes=%sms switches=%d" % (a.mode, probe_ms, len(clients)))
    print("READY", flush=True)

    done = threading.Event()
    signal.signal(signal.SIGTERM, lambda *_: done.set())
    signal.signal(signal.SIGINT, lambda *_: done.set())
    done.wait()
    for t in threads:
        t.stop()
    for c in clients.values():
        c.shutdown()


if __name__ == "__main__":
    main()
