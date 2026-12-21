#!/usr/bin/env python3
"""Plot a demo run: iteration time over wall-clock time, mode and link failures shaded.

  python3 -m analysis.demo_timeline results/demo/<stamp>            # -> <stamp>/demo_timeline.png
  python3 -m analysis.demo_timeline results/demo/<stamp> -o docs/figures/demo_timeline.png
"""
import argparse
import collections
import glob
import json
import os

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

COLORS = {"ecmp": "#7f7f7f", "flowlet": "#1f77b4", "ca": "#d62728"}
LABEL = {"ecmp": "ECMP", "flowlet": "Flowlet", "ca": "CA (HULA-lite)"}


def load(d):
    rows = collections.defaultdict(list)
    for p in glob.glob(os.path.join(d, "live_*.csv")):
        with open(p) as fh:
            for line in fh:
                f = line.strip().split(",")
                if len(f) >= 9:
                    rows[int(f[8])].append((float(f[5]), float(f[6])))
    with open(os.path.join(d, "flows.json")) as fh:
        need = collections.Counter(f["iter"] for f in json.load(fh)["flows"])
    done = sorted((min(s for s, _ in v), max(e for _, e in v)) for k, v in rows.items()
                  if len(v) == need[k])
    # (previous completion, this completion): time per iteration as the demo prints it
    its = [(done[0][0], done[0][1])] + [(done[i - 1][1], done[i][1])
                                        for i in range(1, len(done))]
    with open(os.path.join(d, "demo_events.jsonl")) as fh:
        ev = [json.loads(l) for l in fh if l.strip()]
    return its, ev


def main():
    p = argparse.ArgumentParser()
    p.add_argument("dir")
    p.add_argument("-o", "--out")
    a = p.parse_args()
    its, ev = load(a.dir)
    t0 = ev[0]["t"]
    t_end = max(e for _s, e in its)
    # mode intervals
    spans, mode, start = [], ev[0]["mode"], t0
    for e in ev[1:]:
        if e["cmd"] == "mode":
            spans.append((start, e["t"], mode))
            mode, start = e["mode"], e["t"]
    spans.append((start, t_end, mode))
    fails, f_start = [], None
    for e in ev:
        if e["cmd"] == "fail" and f_start is None:
            f_start = e["t"]
        elif e["cmd"] == "restore" and f_start is not None:
            fails.append((f_start, e["t"]))
            f_start = None
    if f_start is not None:
        fails.append((f_start, t_end))

    fig, ax = plt.subplots(figsize=(11, 3.8))
    for s, e, m in spans:
        ax.axvspan(s - t0, e - t0, color=COLORS[m], alpha=0.10)
        ax.text((s + e) / 2 - t0, 0.02, LABEL[m], ha="center", va="bottom",
                transform=ax.get_xaxis_transform(), color=COLORS[m], fontsize=10)
    for s, e in fails:
        ax.axvspan(s - t0, e - t0, ymin=0.9, ymax=1.0, color="black", alpha=0.6)
        ax.text((s + e) / 2 - t0, 0.95, "leaf1-spine1 down", ha="center", va="center",
                transform=ax.get_xaxis_transform(), color="white", fontsize=8)
    xs = [e - t0 for s, e in its]
    ys = [e - s for s, e in its]
    cols = []
    for s, e in its:
        m = next((mm for a0, a1, mm in spans if a0 <= e < a1), spans[-1][2])
        cols.append(COLORS[m])
    ax.plot(xs, ys, color="black", lw=0.8, alpha=0.5)
    ax.scatter(xs, ys, c=cols, s=22, zorder=3)
    ax.set_xlabel("time since demo start (s)")
    ax.set_ylabel("time per perm2 iteration (s)")
    ax.set_ylim(0, max(ys) * 1.25)
    ax.grid(alpha=0.3)
    fig.tight_layout()
    out = a.out or os.path.join(a.dir, "demo_timeline.png")
    fig.savefig(out, dpi=150)
    print("wrote %s" % out)


if __name__ == "__main__":
    main()
