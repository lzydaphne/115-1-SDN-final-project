#!/usr/bin/env python3
"""Run an experiment matrix (T32), resumable.

  sudo python3 -m experiments.batch e1                 # one experiment
  sudo python3 -m experiments.batch e1 e2 e3 e4        # several, in order
  sudo python3 -m experiments.batch e2 --dry-run       # list the runs only
  sudo python3 -m experiments.batch e2 --retry-failed

The matrix is experiments/matrix.json: each entry is config x modes x seeds
("seeds": [first, last], inclusive). Every finished run is appended to
results/batch/<exp>.jsonl as {"exp", "config", "mode", "seed", "ok", "out_dir"}.
Re-running skips runs already recorded as ok (and, unless --retry-failed, also
the failed ones), so the batch can be interrupted and restarted at any time.
`mn -c` runs before every run so a crashed run does not poison the next one.
"""
import argparse
import json
import os
import re
import subprocess
import sys
import time

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MATRIX = os.path.join(REPO, "experiments", "matrix.json")
LOG_DIR = os.path.join(REPO, "results", "batch")


def expand(matrix, exp):
    runs = []
    for entry in matrix[exp]:
        first, last = entry["seeds"]
        for seed in range(first, last + 1):       # modes inner: every mode of a seed runs
            for mode in entry["modes"]:            # back to back, under similar machine load
                runs.append({"exp": exp, "config": entry["config"], "mode": mode, "seed": seed})
    return runs


def key(r):
    return (r["exp"], r["config"], r["mode"], r["seed"])


def load_log(path):
    done = {}
    if os.path.exists(path):
        with open(path) as f:
            for line in f:
                if line.strip():
                    r = json.loads(line)
                    if r["ok"] or key(r) not in done:
                        done[key(r)] = r
    return done


def run_one(r, timeout_s):
    subprocess.run(["mn", "-c"], cwd=REPO, capture_output=True)
    cmd = [sys.executable, "-m", "experiments.run_experiment", r["config"],
           "--mode", r["mode"], "--seed", str(r["seed"])]
    t = time.time()
    try:
        p = subprocess.run(cmd, cwd=REPO, capture_output=True, text=True, timeout=timeout_s)
        out = p.stdout + p.stderr
        rc = p.returncode
    except subprocess.TimeoutExpired as e:
        out, rc = (e.stdout or b"").decode(errors="replace") if isinstance(e.stdout, bytes) \
            else (e.stdout or ""), "timeout"
    m = re.search(r"^results in (\S+)", out, re.M)
    out_dir = m.group(1) if m else None
    ok = rc == 0 and out_dir is not None and \
        os.path.exists(os.path.join(REPO, out_dir, "summary.json"))
    return dict(r, ok=ok, out_dir=out_dir, rc=rc, elapsed_s=round(time.time() - t, 1)), out


def main():
    p = argparse.ArgumentParser(description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("exps", nargs="+")
    p.add_argument("--matrix", default=MATRIX)
    p.add_argument("--dry-run", action="store_true")
    p.add_argument("--retry-failed", action="store_true")
    p.add_argument("--run-timeout-s", type=float, default=600)
    a = p.parse_args()
    with open(a.matrix) as f:
        matrix = json.load(f)
    os.makedirs(LOG_DIR, exist_ok=True)

    for exp in a.exps:
        log_path = os.path.join(LOG_DIR, "%s.jsonl" % exp)
        done = load_log(log_path)
        todo = [r for r in expand(matrix, exp)
                if key(r) not in done or (a.retry_failed and not done[key(r)]["ok"])]
        print("[%s] %d runs, %d to do" % (exp, len(expand(matrix, exp)), len(todo)), flush=True)
        for i, r in enumerate(todo, 1):
            if a.dry_run:
                print("  %s --mode %s --seed %d" % (r["config"], r["mode"], r["seed"]))
                continue
            res, out = run_one(r, a.run_timeout_s)
            with open(log_path, "a") as f:
                f.write(json.dumps(res) + "\n")
            print("[%s %d/%d] %s %s seed=%d -> %s (%.0fs)" % (
                exp, i, len(todo), os.path.basename(r["config"]), r["mode"], r["seed"],
                res["out_dir"] if res["ok"] else "FAILED rc=%s" % res["rc"], res["elapsed_s"]),
                flush=True)
            if not res["ok"]:
                print(out[-2000:], flush=True)
    if not a.dry_run:
        subprocess.run(["mn", "-c"], cwd=REPO, capture_output=True)


if __name__ == "__main__":
    main()
