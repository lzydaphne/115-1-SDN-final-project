#!/usr/bin/env python3
"""Live demo (T39): long-running perm2 traffic you steer from the keyboard.

  sudo python3 -m experiments.demo                 # or: make demo
  then open http://127.0.0.1:8099/ for the dashboard

Starts the network (configs/topologies/exp_4x2.json), the controller (probes on
in every mode, so switching to CA takes effect at once), the dashboard on
--dashboard-port, and a perm2 workload with many iterations. Every finished
iteration is printed with the mode it ran in. Commands (type + Enter):

  ecmp | flowlet | ca          switch every switch's lb_mode now
  fail <switch> <switch>       100% loss on that fabric link (e.g. fail leaf1 spine1)
  restore                      bring every failed link back
  status                       mode, failed links, iteration-time median per mode
  quit                         stop everything (also Ctrl-D / Ctrl-C)

See docs/demo.md for the three-part script (ECMP collisions, CA, link failure).
"""
import argparse
import collections
import datetime
import json
import os
import statistics
import subprocess
import sys
import threading
import time

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, REPO)

from mininet.log import setLogLevel  # noqa: E402

from common.topo import Topology  # noqa: E402
from controller.cli import DEFAULT_CTRL_ADDR, send_control_request  # noqa: E402
from experiments.run_experiment import set_link_failed  # noqa: E402
from topology.network import build_network, start_controller  # noqa: E402
from workload.collectives import build_flows  # noqa: E402

MODES = ("ecmp", "flowlet", "ca")


class IterationWatcher(threading.Thread):
    """Tail the agents' live CSVs; print each iteration once all its flows are done."""

    def __init__(self, paths, flows, state):
        super().__init__(daemon=True)
        self.paths = paths
        self.expected = collections.Counter(f["iter"] for f in flows)
        self.state = state
        self.rows = collections.defaultdict(list)     # iter -> [(start, end)]
        self.offsets = {p: 0 for p in paths}
        self.mode_at_start = {}                       # iter -> mode when its first flow ended
        self.times = collections.defaultdict(list)    # mode -> [iteration time]
        self.stop = threading.Event()

    def run(self):
        reported = set()
        last_end = None
        while not self.stop.is_set():
            for p in self.paths:
                if not os.path.exists(p):
                    continue
                with open(p) as fh:
                    fh.seek(self.offsets[p])
                    data = fh.read()
                    self.offsets[p] = fh.tell()
                for line in data.splitlines():
                    f = line.split(",")
                    if len(f) >= 9:
                        k = int(f[8])
                        self.mode_at_start.setdefault(k, self.state["mode"])
                        self.rows[k].append((float(f[5]), float(f[6])))
            for k in sorted(self.rows):
                if k in reported or len(self.rows[k]) < self.expected[k]:
                    continue
                reported.add(k)
                # Time between consecutive iteration completions. In a long run the hosts
                # drift apart (local barriers), so "first start to last end" keeps growing
                # even when every iteration still takes the same time.
                end = max(e for _s, e in self.rows[k])
                t = end - (last_end if last_end is not None
                           else min(s for s, _e in self.rows[k]))
                last_end = end
                mode = self.mode_at_start[k]
                if mode == self.state["mode"]:     # skip iterations that straddle a switch
                    self.times[mode].append(t)
                fails = ",".join(self.state["failed"]) or "-"
                bar = "#" * int(round(t / 0.25))
                print("\r[iter %3d] %5.2f s/iter  mode=%-7s failed=%-14s %s"
                      % (k, t, mode, fails, bar), flush=True)
                print("demo> ", end="", flush=True)
            time.sleep(0.2)


def main():
    p = argparse.ArgumentParser(description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--topo", default="configs/topologies/exp_4x2.json")
    p.add_argument("--mode", choices=MODES, default="ecmp")
    p.add_argument("--iterations", type=int, default=400)
    p.add_argument("--size-mb", type=float, default=0.625)
    p.add_argument("--think-s", type=float, default=0.5)
    p.add_argument("--seed", type=int, default=3)
    p.add_argument("--dashboard-port", type=int, default=8099)
    p.add_argument("--path-timeout-ms", type=float, default=100.0,
                   help="CA data-plane failover threshold (E4: 100 ms passes A6)")
    a = p.parse_args()

    topo_path = os.path.join(REPO, a.topo)
    topo = Topology.load(topo_path)
    stamp = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
    out_dir = os.path.join(REPO, "results", "demo", stamp)
    os.makedirs(out_dir)
    print("output: %s" % os.path.relpath(out_dir, REPO))

    setLogLevel("warning")
    net = build_network(topo, log_dir=os.path.join(out_dir, "logs"))
    ctrl = dash = None
    state = {"mode": a.mode, "failed": []}
    procs = []
    try:
        ctrl = start_controller(topo_path, a.mode, os.path.join(REPO, "run"), out_dir,
                                ["--out-dir", out_dir, "--probe-interval-ms", "50",
                                 "--path-timeout-ms", str(a.path_timeout_ms)])
        dash = subprocess.Popen([sys.executable, "-m", "controller.dashboard",
                                 "--data-dir", out_dir, "--topo", topo_path,
                                 "--host", "0.0.0.0", "--port", str(a.dashboard_port)],
                                cwd=REPO, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        time.sleep(1.0)

        flows = build_flows(topo, "perm2", int(a.size_mb * 1e6), iterations=a.iterations,
                            think_s=a.think_s, seed=a.seed, rcv_pkts=0)
        flows_path = os.path.join(out_dir, "flows.json")
        with open(flows_path, "w") as f:
            json.dump({"pattern": "perm2", "flows": flows}, f)
        t0 = time.time() + 2.0
        live = []
        for h in topo.host_names():
            lp = os.path.join(out_dir, "live_%s.csv" % h)
            live.append(lp)
            cmd = [sys.executable, "-m", "workload.agent", "--host", h, "--flows", flows_path,
                   "--t0", str(t0), "--timeout-s", str(24 * 3600),
                   "--out", os.path.join(out_dir, "agent_%s.csv" % h), "--live-out", lp]
            procs.append(net.get(h).popen(cmd, cwd=REPO))
        watcher = IterationWatcher(live, flows, state)
        watcher.start()

        ev_path = os.path.join(out_dir, "demo_events.jsonl")

        def log_event(**kw):                      # for analysis/demo_timeline.py
            with open(ev_path, "a") as fh:
                fh.write(json.dumps(dict(t=time.time(), **kw)) + "\n")
        log_event(cmd="start", mode=a.mode)

        print("dashboard: http://127.0.0.1:%d/   mode=%s   commands: ecmp flowlet ca, "
              "fail <a> <b>, restore, status, quit" % (a.dashboard_port, a.mode))
        while True:
            print("demo> ", end="", flush=True)
            line = sys.stdin.readline()
            if not line:
                break
            words = line.split()
            if not words:
                continue
            cmd = words[0].lower()
            try:
                if cmd in MODES:
                    send_control_request(DEFAULT_CTRL_ADDR, {"cmd": "set_mode", "mode": cmd})
                    state["mode"] = cmd
                    log_event(cmd="mode", mode=cmd)
                    print("mode -> %s" % cmd)
                elif cmd == "fail" and len(words) == 3:
                    topo.find_link(words[1], words[2])          # raises if no such link
                    set_link_failed(net, topo, words[1], words[2], True)
                    state["failed"].append("%s-%s" % (words[1], words[2]))
                    log_event(cmd="fail", link="%s-%s" % (words[1], words[2]))
                    print("%s-%s: 100%% loss (netem) at %.2f" % (words[1], words[2], time.time()))
                elif cmd == "restore":
                    for name in state["failed"]:
                        x, y = name.split("-")
                        set_link_failed(net, topo, x, y, False)
                    log_event(cmd="restore", links=state["failed"])
                    print("restored: %s" % (", ".join(state["failed"]) or "nothing"))
                    state["failed"] = []
                elif cmd == "status":
                    print("mode=%s failed=%s" % (state["mode"], state["failed"] or "-"))
                    for m, ts in watcher.times.items():
                        print("  %-7s %3d iterations, median %.2f s"
                              % (m, len(ts), statistics.median(ts)))
                elif cmd in ("quit", "exit", "q"):
                    break
                else:
                    print("commands: ecmp | flowlet | ca | fail <a> <b> | restore | status | quit")
            except Exception as exc:  # noqa: BLE001  keep the demo alive
                print("error: %s" % exc)
    except KeyboardInterrupt:
        pass
    finally:
        print("\nstopping ...")
        for pr in procs:
            pr.kill()
        for pr in (dash, ctrl):
            if pr:
                pr.terminate()
                try:
                    pr.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    pr.kill()
        net.stop()


if __name__ == "__main__":
    main()
