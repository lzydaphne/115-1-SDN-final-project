#!/usr/bin/env python3
"""Run one experiment end-to-end (needs root, because of Mininet).

  sudo python3 -m experiments.run_experiment experiments/configs/perm2_4x2.json
  sudo python3 -m experiments.run_experiment experiments/configs/perm2_4x2.json --mode ca --seed 7

Steps: build network -> start controller (wait READY) -> generate flows
-> start one workload agent per host -> (optional) inject link failure
-> collect per-host CSVs -> flows.csv + summary.json under results/<name>/<timestamp>/.

Config schema: docs/interfaces.md, "experiment config".
"""
import argparse
import csv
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
from topology.network import build_network, start_controller  # noqa: E402
from workload.collectives import build_flows  # noqa: E402


def load_config(path, overrides):
    with open(path) as f:
        cfg = json.load(f)
    for k, v in overrides.items():
        if v is not None:
            cfg[k] = v
    cfg.setdefault("timeout_s", 120)
    cfg.setdefault("failure", None)
    cfg.setdefault("controller_args", [])
    return cfg


def set_link_failed(net, topo, a, b, failed, method="netem"):
    """Fail / restore the fabric link a-b.

    method="netem" (default): 100% loss on both interfaces, interfaces stay up.
    method="ifdown": Mininet configLinkStatus. WARNING: under load this stalls
    the whole bmv2 switch on both ends (not just the port), so unrelated
    traffic dies too -- see docs/architecture.md "已知限制".
    """
    if method == "ifdown":
        net.configLinkStatus(a, b, "down" if failed else "up")
        return
    link = topo.find_link(a, b)
    for sw, port in ((link.a, link.a_port), (link.b, link.b_port)):
        intf = topo.intf_name(sw, port)
        if failed:
            net.get(sw).cmd("tc qdisc replace dev %s root netem loss 100%%" % intf)
        elif link.delay and link.delay != "0ms":
            net.get(sw).cmd("tc qdisc replace dev %s root netem delay %s" % (intf, link.delay))
        else:
            net.get(sw).cmd("tc qdisc del dev %s root" % intf)


def schedule_failure(net, topo, failure, t0, events):
    """failure = {"link": ["leaf1", "spine1"], "at_s": 3.0, "restore_at_s": null,
                  "method": "netem"}

    Appends {"event": "down"|"up", "link": "a-b", "time": <epoch s>, "t_rel_s": ...}
    to ``events`` right after the change is applied (same clock as failover.csv).
    """
    a, b = failure["link"]
    method = failure.get("method", "netem")

    def apply(event, failed):
        set_link_failed(net, topo, a, b, failed, method)
        now = time.time()
        events.append({"event": event, "link": "%s-%s" % (a, b), "method": method,
                       "time": now, "t_rel_s": round(now - t0, 6)})
        print("[failure] %s-%s %s (%s) at t=%.2fs" % (a, b, event, method, now - t0))

    def run():
        time.sleep(max(0.0, t0 + failure["at_s"] - time.time()))
        apply("down", True)
        if failure.get("restore_at_s") is not None:
            time.sleep(max(0.0, t0 + failure["restore_at_s"] - time.time()))
            apply("up", False)
    th = threading.Thread(target=run, daemon=True)
    th.start()
    return th


def tcp_retrans(net, hosts):
    """{host: Tcp RetransSegs} from each host's own network namespace."""
    out = {}
    for h in hosts:
        lines = [l.split() for l in net.get(h).cmd("cat /proc/net/snmp").splitlines()
                 if l.startswith("Tcp:")]
        if len(lines) >= 2 and "RetransSegs" in lines[0]:
            out[h] = int(lines[1][lines[0].index("RetransSegs")])
    return out


def start_udp_seq(net, topo, udp, t0, out_dir, seed=None):
    """Launch workload.udp_seq receivers now and senders at t0. -> (procs, sender thread).

    ``sport_seed_offset`` (optional): sport += offset * (seed - 1), so repeated runs with
    different seeds hash the UDP flows onto different ECMP paths.
    """
    procs = []
    sport_off = int(udp.get("sport_seed_offset", 0)) * ((seed or 1) - 1)
    dur = float(udp.get("duration_s", 10.0))
    base_port = int(udp.get("port", 5002))
    for i, fl in enumerate(udp["flows"]):
        name = "%s-%s" % (fl["src"], fl["dst"])
        port = base_port + i
        path = os.path.join(out_dir, "udp_%s.jsonl" % name)
        rcmd = [sys.executable, "-m", "workload.udp_seq", "recv", "--port", str(port),
                "--duration-s", str(t0 - time.time() + dur + 2.0), "--flow", name, "-o", path]
        procs.append((net.get(fl["dst"]).popen(rcmd, cwd=REPO), name, path))

    def senders():
        time.sleep(max(0.0, t0 - time.time()))
        for i, fl in enumerate(udp["flows"]):
            scmd = [sys.executable, "-m", "workload.udp_seq", "send",
                    "--dst", topo.hosts[fl["dst"]]["ip"], "--port", str(base_port + i),
                    "--pps", str(udp.get("pps", 500)), "--bytes", str(udp.get("bytes", 200)),
                    "--duration-s", str(dur)]
            if fl.get("sport"):
                scmd += ["--sport", str(int(fl["sport"]) + sport_off)]
            procs.append((net.get(fl["src"]).popen(scmd, cwd=REPO), None, None))
    th = threading.Thread(target=senders, daemon=True)
    th.start()
    return procs, th


def collect_udp_seq(procs, out_dir):
    from workload.udp_seq import read_jsonl, stream_stats
    stats, merged = {}, []
    for proc, name, path in procs:
        proc.communicate()
        if name is None:
            continue
        recs = read_jsonl(path) if os.path.exists(path) else []
        merged += recs
        stats[name] = stream_stats(recs)
    with open(os.path.join(out_dir, "udp_seq.jsonl"), "w") as f:
        for r in sorted(merged, key=lambda r: (r["flow"], r["seq"])):
            f.write(json.dumps(r) + "\n")
    return stats


def merge_results(out_dir, hosts):
    rows = []
    for h in hosts:
        path = os.path.join(out_dir, "agent_%s.csv" % h)
        if os.path.exists(path):
            with open(path) as f:
                rows += list(csv.DictReader(f))
    rows.sort(key=lambda r: int(r["flow_id"]))
    if rows:
        with open(os.path.join(out_dir, "flows.csv"), "w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
            w.writeheader()
            w.writerows(rows)
    return rows


def git_commit():
    try:
        out = subprocess.run(["git", "-c", "safe.directory=*", "rev-parse", "--short", "HEAD"],
                             cwd=REPO, capture_output=True, text=True, timeout=5)
        dirty = subprocess.run(["git", "-c", "safe.directory=*", "status", "--porcelain",
                                "--untracked-files=no"],
                               cwd=REPO, capture_output=True, text=True, timeout=5)
        return out.stdout.strip() + ("-dirty" if dirty.stdout.strip() else "") or None
    except (OSError, subprocess.SubprocessError):
        return None


def iteration_times(rows):
    """{iter: slowest-flow finish - first-flow start} for every *complete* iteration."""
    by_iter = {}
    for r in rows:
        by_iter.setdefault(int(r.get("iter") or 0), []).append(r)
    return {k: max(float(r["end_time"]) for r in v) - min(float(r["start_time"]) for r in v)
            for k, v in sorted(by_iter.items())}


def summarize(rows, flows, cfg):
    s = {"name": cfg["name"], "mode": cfg["mode"], "topology": cfg["topology"],
         "workload": cfg["workload"], "failure": cfg["failure"], "git_commit": git_commit(),
         "seed": cfg["workload"].get("seed"),
         "flows_expected": len(flows), "flows_finished": len(rows)}
    if rows:
        fct = sorted(float(r["fct_s"]) for r in rows)
        s["jct_s"] = max(float(r["end_time"]) for r in rows) - \
            min(float(r["start_time"]) for r in rows)
        s["fct_mean_s"] = sum(fct) / len(fct)
        s["fct_p50_s"] = fct[len(fct) // 2]
        s["fct_p95_s"] = fct[min(len(fct) - 1, int(0.95 * len(fct)))]
        s["fct_p99_s"] = fct[min(len(fct) - 1, int(0.99 * len(fct)))]
        it = iteration_times(rows)
        s["iter_times_s"] = [round(it[k], 6) for k in sorted(it)]
        # 第 0 個 iteration 當暖機（project-plan.md 第 7 節），有多個 iteration 時不列入中位數
        measured = [it[k] for k in sorted(it) if k > 0] or list(it.values())
        s["iter_time_median_s"] = statistics.median(measured)
    return s


def main():
    p = argparse.ArgumentParser()
    p.add_argument("config")
    p.add_argument("--mode", choices=["ecmp", "flowlet", "ca"], help="override config mode")
    p.add_argument("--name", help="override config name")
    p.add_argument("--seed", type=int, help="override workload.seed (fixes TCP source ports)")
    p.add_argument("--debug", action="store_true", help="bmv2 --log-console (slow)")
    a = p.parse_args()

    cfg = load_config(a.config, {"mode": a.mode, "name": a.name})
    if a.seed is not None:
        cfg["workload"]["seed"] = a.seed
    topo_path = os.path.join(REPO, cfg["topology"])
    topo = Topology.load(topo_path)
    stamp = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
    out_dir = os.path.join(REPO, "results", "%s_%s" % (cfg["name"], cfg["mode"]), stamp)
    os.makedirs(out_dir)
    with open(os.path.join(out_dir, "config.json"), "w") as f:
        json.dump(cfg, f, indent=2)

    load_start = list(os.getloadavg())     # 共用機器：記下負載，結果可能受 CPU 競爭影響
    setLogLevel("warning")
    net = build_network(topo, debug=a.debug, log_dir=os.path.join(out_dir, "logs"))
    ctrl = None
    try:
        ctrl = start_controller(topo_path, cfg["mode"], os.path.join(REPO, "run"), out_dir,
                                ["--out-dir", out_dir] + list(cfg["controller_args"]))
        warmup = float(cfg.get("warmup_s", 1.0))   # 讓 probe 先跑一下
        time.sleep(warmup)

        w = cfg["workload"]
        params = {k: v for k, v in w.items() if k not in ("pattern", "size_mb")}
        flows = build_flows(topo, w["pattern"], int(w["size_mb"] * 1e6), **params)
        flows_path = os.path.join(out_dir, "flows.json")
        with open(flows_path, "w") as f:
            json.dump({"pattern": w["pattern"], "flows": flows}, f)

        t0 = time.time() + 2.0
        retrans0 = tcp_retrans(net, topo.host_names())
        udp_procs, udp_th = [], None
        if cfg.get("udp_seq"):
            udp_procs, udp_th = start_udp_seq(net, topo, cfg["udp_seq"], t0, out_dir,
                                             cfg["workload"].get("seed"))
        procs = {}
        for h in topo.host_names():
            cmd = [sys.executable, "-m", "workload.agent", "--host", h, "--flows",
                   flows_path, "--t0", str(t0), "--timeout-s", str(cfg["timeout_s"]),
                   "--out", os.path.join(out_dir, "agent_%s.csv" % h)]
            procs[h] = net.get(h).popen(cmd, cwd=REPO)
        failure_events, fail_th = [], None
        if cfg["failure"]:
            fail_th = schedule_failure(net, topo, cfg["failure"], t0, failure_events)
        for h, proc in procs.items():
            out, err = proc.communicate()
            if proc.returncode != 0:
                print("[%s] agent rc=%s\n%s%s" % (h, proc.returncode,
                                                  out.decode() if out else "",
                                                  err.decode() if err else ""))

        udp_stats = None
        if udp_th is not None:
            udp_th.join()
            udp_stats = collect_udp_seq(udp_procs, out_dir)
        if fail_th is not None:          # restore 要在網路關掉之前發生，失敗時間才記得到
            fail_th.join(timeout=max(0.0, t0 + float(cfg["failure"].get("restore_at_s") or 0)
                                     - time.time() + 1.0))
        retrans1 = tcp_retrans(net, topo.host_names())

        rows = merge_results(out_dir, topo.host_names())
        summary = summarize(rows, flows, cfg)
        summary["t0"] = t0
        summary["loadavg_start"] = load_start
        summary["loadavg_end"] = list(os.getloadavg())
        summary["failure_events"] = failure_events
        summary["tcp_retrans_segs"] = sum(retrans1.get(h, 0) - retrans0.get(h, 0)
                                          for h in retrans1)
        if udp_stats is not None:
            summary["udp_seq"] = udp_stats
            ints = [st["interruption_s"] for st in udp_stats.values()]
            summary["udp_interruption_max_s"] = max(ints) if ints else None
        with open(os.path.join(out_dir, "summary.json"), "w") as f:
            json.dump(summary, f, indent=2)
        print(json.dumps(summary, indent=2))
        print("results in %s" % os.path.relpath(out_dir, REPO))
    finally:
        if ctrl:
            ctrl.terminate()
            ctrl.wait(timeout=10)
        net.stop()


if __name__ == "__main__":
    main()
