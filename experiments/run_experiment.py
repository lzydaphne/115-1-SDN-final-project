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


def schedule_failure(net, topo, failure, t0):
    """failure = {"link": ["leaf1", "spine1"], "at_s": 3.0, "restore_at_s": null,
                  "method": "netem"}"""
    a, b = failure["link"]
    method = failure.get("method", "netem")

    def run():
        time.sleep(max(0.0, t0 + failure["at_s"] - time.time()))
        print("[failure] %s-%s down (%s) at t=%.2fs" % (a, b, method, time.time() - t0))
        set_link_failed(net, topo, a, b, True, method)
        if failure.get("restore_at_s") is not None:
            time.sleep(max(0.0, t0 + failure["restore_at_s"] - time.time()))
            print("[failure] %s-%s up at t=%.2fs" % (a, b, time.time() - t0))
            set_link_failed(net, topo, a, b, False, method)
    threading.Thread(target=run, daemon=True).start()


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

def start_udp_seq(net, topo, udp_cfg, out_dir):
    """Start udp_seq recv on dst hosts and send on src hosts."""
    default_port = int(udp_cfg.get("port", 5002))
    pps = float(udp_cfg.get("pps", 500))
    nbytes = int(udp_cfg.get("bytes", 200))
    dur = float(udp_cfg["duration_s"])
    procs = []
    tmp_files = []

    # 1. 先開 recv（同一個 (dst, port) 只開一次，避免沒有 SO_REUSEPORT 撞 port）
    recv_seen = set()
    for f in udp_cfg["flows"]:
        src, dst = f["src"], f["dst"]
        port = int(f.get("port", default_port))
        key = (dst, port)
        if key in recv_seen:
            continue
        recv_seen.add(key)
        flow_name = f"{src}-{dst}"
        tmp_path = os.path.join(out_dir, "udp_seq_%s_%d.jsonl" % (dst, port))
        tmp_files.append(tmp_path)
        cmd = [sys.executable, "-m", "workload.udp_seq", "recv",
               "--port", str(port),
               "--duration-s", str(dur + 2.0),
               "--flow", flow_name,
               "-o", tmp_path]
        procs.append((f"udp-recv-{dst}-{port}", net.get(dst).popen(cmd, cwd=REPO)))

    time.sleep(0.3)  # 等 recv bind 好 port

    # 2. 再開 send
    for f in udp_cfg["flows"]:
        src, dst = f["src"], f["dst"]
        port = int(f.get("port", default_port))
        dst_ip = net.get(dst).IP()
        cmd = [sys.executable, "-m", "workload.udp_seq", "send",
               "--dst", dst_ip,
               "--port", str(port),
               "--pps", str(pps),
               "--bytes", str(nbytes),
               "--duration-s", str(dur)]
        if f.get("sport") is not None:
            cmd += ["--sport", str(f["sport"])]
        procs.append((f"udp-send-{src}-{dst}", net.get(src).popen(cmd, cwd=REPO)))

    return procs, tmp_files


def merge_udp_seq(out_dir, tmp_files):
    """Merge per-receiver udp_seq jsonl files into udp_seq.jsonl."""
    if not tmp_files:
        return
    merged = os.path.join(out_dir, "udp_seq.jsonl")
    with open(merged, "w") as out_f:
        for tp in tmp_files:
            if os.path.exists(tp):
                with open(tp) as in_f:
                    out_f.write(in_f.read())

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
         "flows_expected": len(flows), "flows_finished": len(rows)}
    if rows:
        fct = sorted(float(r["fct_s"]) for r in rows)
        s["jct_s"] = max(float(r["end_time"]) for r in rows) - \
            min(float(r["start_time"]) for r in rows)
        s["fct_mean_s"] = sum(fct) / len(fct)
        s["fct_p50_s"] = fct[len(fct) // 2]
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
        procs = {}
        for h in topo.host_names():
            cmd = [sys.executable, "-m", "workload.agent", "--host", h, "--flows",
                   flows_path, "--t0", str(t0), "--timeout-s", str(cfg["timeout_s"]),
                   "--out", os.path.join(out_dir, "agent_%s.csv" % h)]
            procs[h] = net.get(h).popen(cmd, cwd=REPO)
        if cfg.get("udp_seq"):
            udp_procs, udp_tmp_files = start_udp_seq(net, topo, cfg["udp_seq"], out_dir)
        if cfg["failure"]:
            schedule_failure(net, topo, cfg["failure"], t0)
        for h, proc in procs.items():
            out, err = proc.communicate()
            if proc.returncode != 0:
                print("[%s] agent rc=%s\n%s%s" % (h, proc.returncode,
                                                  out.decode() if out else "",
                                                  err.decode() if err else ""))
        for label, proc in udp_procs:
            out, err = proc.communicate()
            if proc.returncode != 0:
                print("[%s] rc=%s\n%s%s" % (label, proc.returncode,
                                            out.decode() if out else "",
                                            err.decode() if err else ""))
        merge_udp_seq(out_dir, udp_tmp_files)
        rows = merge_results(out_dir, topo.host_names())
        summary = summarize(rows, flows, cfg)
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
