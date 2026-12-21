#!/usr/bin/env python3
"""Figures and summary table for E1-E4 (T33 / T47).

  python3 -m analysis.report                    # all experiments found in results/batch/
  python3 -m analysis.report --out docs/figures

Inputs: results/batch/<exp>.jsonl (written by experiments.batch) and the run
directories they point to. Outputs in --out:
  e1_collisions.png, e2_iter_time.png, e2_fct_cdf.png, e2_jain.png,
  e3_degraded_share.png, e3_iter_time.png, e3_timeseries.png, e4_interruption.png
  metrics_summary.csv   one row per (exp, config, mode, metric), median / IQR
  metrics_summary.md    the same table, for docs/results.md
Every number in the table comes from the runs listed in results/batch/<exp>.jsonl.
"""
import argparse
import collections
import csv
import json
import os
import statistics
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BATCH = os.path.join(REPO, "results", "batch")
MODES = ["ecmp", "flowlet", "ca"]
MODE_LABEL = {"ecmp": "ECMP", "flowlet": "Flowlet", "ca": "CA (HULA-lite)",
              "ca_nocap": "CA, capacity unknown"}
COLORS = {"ecmp": "#7f7f7f", "flowlet": "#1f77b4", "ca": "#d62728", "ca_nocap": "#ff7f0e"}
COLLIDED = 0.8           # a leaf "collided" when one uplink carried > 80% of its uplink bytes
GAP_AFFECTED_S = 0.1     # UDP flows with a larger max gap were hit by the failure
PROBE_FRAME_B = 64       # probe on the wire (eth 14 + probe 10, padded to the 64 B minimum)


# ---------------------------------------------------------------- loading

def load_runs(exp):
    path = os.path.join(BATCH, "%s.jsonl" % exp)
    if not os.path.exists(path):
        return []
    best = {}
    with open(path) as f:
        for line in f:
            if line.strip():
                r = json.loads(line)
                if r["ok"]:
                    best[(r["config"], r["mode"], r["seed"])] = r
    runs = []
    for r in best.values():
        d = os.path.join(REPO, r["out_dir"])
        with open(os.path.join(d, "summary.json")) as f:
            r = dict(r, dir=d, summary=json.load(f))
        r["variant"] = variant(r)
        runs.append(r)
    return sorted(runs, key=lambda r: (r["config"], r["mode"], r["seed"]))


def variant(r):
    return "ca_nocap" if r["config"].endswith("_nocap.json") else r["mode"]


def read_csv(d, name):
    path = os.path.join(d, name)
    if not os.path.exists(path):
        return []
    with open(path) as f:
        return list(csv.DictReader(f))


def port_deltas(d):
    """{(switch, port): tx_bytes over the run}."""
    first, last = {}, {}
    for r in read_csv(d, "port_stats.csv"):
        k = (r["switch"], int(r["port"]))
        first.setdefault(k, int(r["tx_bytes"]))
        last[k] = int(r["tx_bytes"])
    return {k: last[k] - first[k] for k in last}


def events(d):
    last = {}
    for r in read_csv(d, "lb_events.csv"):
        last[(r["switch"], r["event"])] = int(r["packets"])
    tot = collections.Counter()
    for (_sw, ev), v in last.items():
        tot[ev] += v
    return tot


def topo_of(r):
    with open(os.path.join(REPO, r["summary"]["topology"])) as f:
        return json.load(f)


def uplinks(topo):
    """{leaf: [uplink ports]}."""
    out = {}
    for sw, info in topo["switches"].items():
        if info["role"] == "leaf":
            out[sw] = [info["first_uplink_port"] + i for i in range(topo["num_spines"])]
    return out


def leaf_balance(r):
    """[(leaf, max share of one uplink)] from port_stats."""
    pd = port_deltas(r["dir"])
    res = []
    for leaf, ports in sorted(uplinks(topo_of(r)).items()):
        b = [pd.get((leaf, p), 0) for p in ports]
        if sum(b) > 0:
            res.append((leaf, b))
    return res


def jain(xs):
    s, s2 = sum(xs), sum(x * x for x in xs)
    return s * s / (len(xs) * s2) if s2 else None


def flows(r):
    return read_csv(r["dir"], "flows.csv")


# ---------------------------------------------------------------- stats / table

def q(xs):
    xs = sorted(xs)
    if len(xs) == 1:
        return xs[0], xs[0], xs[0]
    qs = statistics.quantiles(xs, n=4, method="inclusive")
    return statistics.median(xs), qs[0], qs[2]


ROWS = []


def add(exp, runs, metric, unit, values, accept=None, threshold=None, passed=None,
        figure=None, mode=None):
    values = [v for v in values if v is not None]
    if not values:
        return None
    med, q1, q3 = q(values)
    seeds = sorted(r["seed"] for r in runs)
    commits = sorted({r["summary"].get("git_commit") or "?" for r in runs})
    ROWS.append({
        "exp_id": exp, "mode": mode or runs[0]["variant"],
        "pattern": runs[0]["summary"]["workload"]["pattern"],
        "config": runs[0]["config"], "metric": metric, "unit": unit,
        "median": round(med, 4), "q1": round(q1, 4), "q3": round(q3, 4),
        "iqr": round(q3 - q1, 4), "n_runs": len(values),
        "seeds": "%d-%d" % (seeds[0], seeds[-1]),
        "git_commit": commits[0] if len(commits) == 1 else "mixed",
        "accept_id": accept or "", "threshold": threshold or "",
        "pass": "" if passed is None else ("yes" if passed else "no"),
        "figure": figure or "", "source_runs": "results/batch/%s.jsonl" % exp})
    return med


def group(runs, *keys):
    g = collections.OrderedDict()
    for r in runs:
        g.setdefault(tuple(r[k] for k in keys), []).append(r)
    return g


def box(ax, data, labels, colors):
    bp = ax.boxplot(data, patch_artist=True, widths=0.55, medianprops={"color": "black"})
    ax.set_xticks(range(1, len(labels) + 1), labels)
    for patch, c in zip(bp["boxes"], colors):
        patch.set_facecolor(c)
        patch.set_alpha(0.55)
    for i, ys in enumerate(data, 1):
        ax.scatter([i] * len(ys), ys, s=9, color="black", alpha=0.5, zorder=3)


# ---------------------------------------------------------------- E1

def crc16_arc(data):
    """bmv2 HashAlgorithm.crc16 (CRC-16/ARC); checked against port_stats of E1 runs."""
    crc = 0
    for b in data:
        crc ^= b
        for _ in range(8):
            crc = (crc >> 1) ^ 0xA001 if crc & 1 else crc >> 1
    return crc


def ecmp_uplink(topo, f, dport=5001, buckets=16):
    """Uplink index ECMP gives flow f (same hash and bucket map as p4src / routing.py)."""
    import ipaddress
    src = topo["hosts"][f["src"]]["ip"]
    key = (ipaddress.ip_address(src).packed + ipaddress.ip_address(f["dst_ip"]).packed +
           bytes([6]) + int(f["sport"]).to_bytes(2, "big") + int(dport).to_bytes(2, "big"))
    return crc16_arc(key) % buckets % topo["num_spines"]


def ecmp_collisions(r):
    """{iter: number of leaves where two of its flows hash onto the same uplink}."""
    topo = topo_of(r)
    with open(os.path.join(r["dir"], "flows.json")) as fh:
        fl = json.load(fh)["flows"]
    per = collections.defaultdict(lambda: collections.defaultdict(list))
    for f in fl:
        per[f.get("iter", 0)][topo["hosts"][f["src"]]["leaf"]].append(ecmp_uplink(topo, f))
    return {k: sum(1 for ups in leaves.values() if len(ups) != len(set(ups)))
            for k, leaves in per.items()}, \
        {k: len(leaves) for k, leaves in per.items()}


def e1(out):
    runs = [r for r in load_runs("e2") + load_runs("e1")
            if r["mode"] == "ecmp" and r["summary"]["workload"]["pattern"] == "perm2"]
    if not runs:
        return None
    samples, n_coll, n_leaf = [], 0, 0          # (collided leaves, iteration time), iter >= 1
    for r in runs:
        coll, leaves = ecmp_collisions(r)
        n_coll += sum(coll.values())
        n_leaf += sum(leaves.values())
        its = r["summary"]["iter_times_s"]
        for k, t in enumerate(its):
            if k > 0:
                samples.append((coll.get(k, 0), t))
    frac = n_coll / n_leaf
    clean = [t for n, t in samples if n == 0]
    t_ideal = statistics.median(clean) if clean else min(t for _n, t in samples)
    hit = [t for n, t in samples if n > 0]
    ratio = statistics.median(hit) / t_ideal if hit else None

    from math import comb
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(10, 3.8))
    xs = list(range(0, 5))
    cnt = collections.Counter(n for n, _t in samples)
    a1.bar(xs, [cnt.get(x, 0) for x in xs], color=COLORS["ecmp"], alpha=0.7, label="measured")
    a1.plot(xs, [len(samples) * comb(4, x) / 16 for x in xs], "o--", color="black",
            label="Binomial(4, 1/2)")
    a1.set_xlabel("leaves whose two flows hash onto one uplink")
    a1.set_ylabel("iterations")
    a1.set_title("E1: ECMP collisions (%d seeds x %d iterations)"
                 % (len(runs), len(samples) // max(1, len(runs))))
    a1.legend()
    data = [[t for n, t in samples if n == x] for x in xs]
    keep = [i for i, d in enumerate(data) if d]
    box(a2, [data[i] for i in keep], [str(xs[i]) for i in keep], [COLORS["ecmp"]] * len(keep))
    a2.axhline(t_ideal, ls=":", color="black")
    a2.text(0.55, t_ideal, " T_ideal", va="bottom", fontsize=8)
    a2.set_xlabel("collided leaves in the iteration")
    a2.set_ylabel("iteration time (s)")
    a2.set_title("E1: iteration time vs collisions")
    fig.tight_layout()
    fig.savefig(os.path.join(out, "e1_collisions.png"), dpi=150)
    plt.close(fig)

    add("E1", runs, "leaf_collision_fraction", "fraction", [frac], "A2", "0.35-0.65",
        0.35 <= frac <= 0.65, "e1_collisions.png")
    add("E1", runs, "iter_time_no_collision_s", "s", clean, figure="e1_collisions.png")
    add("E1", runs, "iter_time_with_collision_s", "s", hit, figure="e1_collisions.png")
    add("E1", runs, "t_ideal_s", "s", [t_ideal], figure="e1_collisions.png")
    if ratio:
        add("E1", runs, "collided_iter_time_over_t_ideal", "x", [ratio], "A2", ">=1.7",
            ratio >= 1.7, "e1_collisions.png")
    add("E1", runs, "jain_index", "index",
        [statistics.mean(jain(b) for _l, b in leaf_balance(r)) for r in runs])
    return {"t_ideal": t_ideal, "frac": frac, "n_clean": len(clean), "ratio": ratio}


# ---------------------------------------------------------------- E2

def e2(out, t_ideal):
    runs = [r for r in load_runs("e2") + load_runs("e1")
            if r["summary"]["topology"].endswith("exp_4x2.json") and "_ft50" not in r["config"]]
    if not runs:
        return
    pats = [("perm2", "perm2"), ("all_to_all", "all-to-all")]
    by = group(runs, "variant")
    norm = {}
    for pat, _lab in pats:
        ecmp = [r["summary"]["iter_time_median_s"] for r in runs
                if r["mode"] == "ecmp" and r["summary"]["workload"]["pattern"] == pat]
        norm[pat] = t_ideal if (pat == "perm2" and t_ideal) else \
            (statistics.median(ecmp) if ecmp else None)

    # iteration time
    fig, axes = plt.subplots(1, 2, figsize=(10, 3.8))
    for ax, (pat, lab) in zip(axes, pats):
        data, labels, colors = [], [], []
        for m in MODES:
            ys = [r["summary"]["iter_time_median_s"] / norm[pat] for r in by.get((m,), [])
                  if r["summary"]["workload"]["pattern"] == pat and norm[pat]]
            if ys:
                data.append(ys)
                labels.append(MODE_LABEL[m])
                colors.append(COLORS[m])
        if not data:
            continue
        box(ax, data, labels, colors)
        if pat == "perm2" and t_ideal:
            ax.axhline(1.2, ls="--", color="black", lw=0.8)
            ax.text(0.55, 1.2, " A3: 1.2 x T_ideal", va="bottom", fontsize=8)
            ax.set_ylabel("iteration time / T_ideal")
        else:
            ax.axhline(1.0, ls=":", color="black", lw=0.8)
            ax.set_ylabel("iteration time / ECMP median")
        ax.set_title("E2 %s" % lab)
    fig.tight_layout()
    fig.savefig(os.path.join(out, "e2_iter_time.png"), dpi=150)
    plt.close(fig)

    # FCT CDF
    fig, axes = plt.subplots(1, 2, figsize=(10, 3.8))
    for ax, (pat, lab) in zip(axes, pats):
        for m in MODES:
            fct = sorted(float(f["fct_s"]) for r in by.get((m,), [])
                         if r["summary"]["workload"]["pattern"] == pat
                         for f in flows(r) if int(f.get("iter") or 0) > 0)
            if fct:
                ax.plot(fct, [(i + 1) / len(fct) for i in range(len(fct))],
                        color=COLORS[m], label=MODE_LABEL[m])
        ax.set_xlabel("flow completion time (s)")
        ax.set_ylabel("CDF")
        ax.set_title("E2 %s: FCT (iterations 1-3)" % lab)
        ax.grid(alpha=0.3)
        ax.legend(fontsize=8)
    fig.tight_layout()
    fig.savefig(os.path.join(out, "e2_fct_cdf.png"), dpi=150)
    plt.close(fig)

    # Jain
    fig, axes = plt.subplots(1, 2, figsize=(10, 3.6))
    for ax, (pat, lab) in zip(axes, pats):
        data, labels, colors = [], [], []
        for m in MODES:
            ys = [statistics.mean(jain(b) for _l, b in leaf_balance(r)) for r in by.get((m,), [])
                  if r["summary"]["workload"]["pattern"] == pat]
            if ys:
                data.append(ys)
                labels.append(MODE_LABEL[m])
                colors.append(COLORS[m])
        if data:
            box(ax, data, labels, colors)
            ax.axhline(0.95, ls="--", color="black", lw=0.8)
            ax.set_ylabel("Jain index of leaf uplink bytes")
            ax.set_title("E2 %s: uplink balance" % lab)
    fig.tight_layout()
    fig.savefig(os.path.join(out, "e2_jain.png"), dpi=150)
    plt.close(fig)

    # table
    for pat, _lab in pats:
        med = {}
        for m in MODES:
            rs = [r for r in by.get((m,), []) if r["summary"]["workload"]["pattern"] == pat]
            if not rs:
                continue
            it = [r["summary"]["iter_time_median_s"] for r in rs]
            med[m] = add("E2", rs, "iter_time_s", "s", it, figure="e2_iter_time.png")
            if norm[pat]:
                add("E2", rs, "iter_time_norm", "x", [x / norm[pat] for x in it],
                    "A3" if (pat == "perm2" and m == "ca") else None,
                    "<=1.2" if (pat == "perm2" and m == "ca") else None,
                    (statistics.median(it) / norm[pat] <= 1.2) if (pat == "perm2" and m == "ca")
                    else None, "e2_iter_time.png")
            fct = [float(f["fct_s"]) for r in rs for f in flows(r) if int(f.get("iter") or 0) > 0]
            fct.sort()
            add("E2", rs, "fct_p50_s", "s", [fct[len(fct) // 2]], figure="e2_fct_cdf.png")
            add("E2", rs, "fct_p95_s", "s", [fct[int(0.95 * (len(fct) - 1))]],
                figure="e2_fct_cdf.png")
            add("E2", rs, "jain_index", "index",
                [statistics.mean(jain(b) for _l, b in leaf_balance(r)) for r in rs],
                "A3" if m == "ca" else None, ">=0.95" if m == "ca" else None, None,
                "e2_jain.png")
            add("E2", rs, "tcp_retrans_segs", "segments",
                [r["summary"].get("tcp_retrans_segs") for r in rs])
            if m == "ca":
                ev = [events(r["dir"]) for r in rs]
                add("E2", rs, "all_stale_events", "events", [e["all_stale"] for e in ev],
                    "A6", "0", all(e["all_stale"] == 0 for e in ev))
                add("E2", rs, "failover_repin_events", "events",
                    [e["failover_repin"] for e in ev], "A6", "0",
                    all(e["failover_repin"] == 0 for e in ev))
                rate = topo_of(rs[0])["defaults"]["fabric_rate_pps"]
                pps, share = [], []
                for r, e in zip(rs, ev):
                    ts = [float(x["time_s"]) for x in read_csv(r["dir"], "lb_events.csv")]
                    if len(ts) > 1 and max(ts) > min(ts):
                        topo = topo_of(r)
                        per_uplink = e["probe_rx"] / (len(uplinks(topo)) * topo["num_spines"])
                        pps.append(per_uplink / (max(ts) - min(ts)))
                        # probes ride their own bmv2 queue, so the cost is computed in bytes:
                        # a minimum 64 B Ethernet frame against rate_pps * 1500 B of capacity
                        share.append(pps[-1] * PROBE_FRAME_B / (rate * 1500.0))
                add("E2", rs, "probe_pps_per_link", "pps", pps)
                add("E2", rs, "probe_byte_share_of_link", "fraction", share, "A7", "<=0.01",
                    statistics.median(share) <= 0.01 if share else None)
        if "ecmp" in med:
            for m in ("flowlet", "ca"):
                if m in med:
                    rs = [r for r in by[(m,)] if r["summary"]["workload"]["pattern"] == pat]
                    add("E2", rs, "iter_time_reduction_vs_ecmp", "fraction",
                        [1 - med[m] / med["ecmp"]],
                        "A3" if (m == "ca" and pat == "perm2") else None,
                        ">=0.30" if (m == "ca" and pat == "perm2") else None,
                        (1 - med[m] / med["ecmp"] >= 0.30) if (m == "ca" and pat == "perm2")
                        else None, "e2_iter_time.png")
            ecmp_rt = statistics.median([r["summary"]["tcp_retrans_segs"]
                                         for r in by[("ecmp",)]
                                         if r["summary"]["workload"]["pattern"] == pat])
            for m in ("flowlet", "ca"):
                rs = [r for r in by.get((m,), []) if r["summary"]["workload"]["pattern"] == pat]
                if rs and ecmp_rt:
                    v = statistics.median([r["summary"]["tcp_retrans_segs"] for r in rs]) / ecmp_rt
                    add("E2", rs, "retrans_over_ecmp", "x", [v], "A4", "<=2", v <= 2)


def e2_flowlet_timeout():
    runs = load_runs("e2")
    for m in ("flowlet", "ca"):
        ft50 = [r for r in runs if r["mode"] == m and "_ft50" in r["config"]]
        seeds = {r["seed"] for r in ft50}
        ft200 = [r for r in runs if r["mode"] == m and r["config"].endswith("e1_perm2.json")
                 and r["seed"] in seeds]
        for tag, rs in (("200ms", ft200), ("50ms", ft50)):
            if rs:
                add("E2", rs, "iter_time_s_flowlet_timeout_%s" % tag, "s",
                    [r["summary"]["iter_time_median_s"] for r in rs], mode=m)


# ---------------------------------------------------------------- E3

def slow_link(topo):
    rate = topo["defaults"]["fabric_rate_pps"]
    for l in topo["links"]:
        if l.get("rate_pps") and l["rate_pps"] != rate and "b_port" in l and "a_port" in l:
            return l, rate
    return None, rate


def degraded_share(r):
    topo = topo_of(r)
    sl, _rate = slow_link(topo)
    leaf = sl["a"] if sl["a"].startswith("leaf") else sl["b"]
    lid = topo["switches"][leaf]["leaf_id"]
    pd = port_deltas(r["dir"])
    into = {sp: pd.get((sp, lid), 0) for sp, i in topo["switches"].items() if i["role"] == "spine"}
    slow_sp = sl["b"] if sl["b"].startswith("spine") else sl["a"]
    tot = sum(into.values())
    return into[slow_sp] / tot if tot else None


def e3(out):
    runs = load_runs("e3")
    if not runs:
        return
    order = ["ecmp", "ca", "ca_nocap"]
    by = group(runs, "variant")
    slows = sorted({r["summary"]["topology"] for r in runs}, reverse=True)   # slow50, slow25
    fig, axes = plt.subplots(1, 2, figsize=(10, 3.8))
    fig2, axes2 = plt.subplots(1, 2, figsize=(10, 3.8))
    for ax, ax2, tp in zip(axes, axes2, slows):
        topo = json.load(open(os.path.join(REPO, tp)))
        sl, rate = slow_link(topo)
        ideal = sl["rate_pps"] / (sl["rate_pps"] + rate)
        pct = int(round(100 * sl["rate_pps"] / rate))
        data, labels, colors, it = [], [], [], []
        ecmp_it = [r["summary"]["iter_time_median_s"] for r in by.get(("ecmp",), [])
                   if r["summary"]["topology"] == tp]
        for v in order:
            rs = [r for r in by.get((v,), []) if r["summary"]["topology"] == tp]
            if not rs:
                continue
            ds = [degraded_share(r) for r in rs]
            data.append(ds)
            labels.append(MODE_LABEL[v].replace(" (HULA-lite)", ""))
            colors.append(COLORS[v])
            its = [r["summary"]["iter_time_median_s"] for r in rs]
            it.append([x / statistics.median(ecmp_it) for x in its] if ecmp_it else its)
            add("E3", rs, "degraded_share_%dpct" % pct, "fraction", ds,
                "A5" if (v == "ca" and pct == 50) else None,
                "<=0.40" if (v == "ca" and pct == 50) else None,
                statistics.median(ds) <= 0.40 if (v == "ca" and pct == 50) else None,
                "e3_degraded_share.png", mode=v)
            add("E3", rs, "iter_time_s_%dpct" % pct, "s", its, figure="e3_degraded_share.png",
                mode=v)
            if ecmp_it:
                rel = statistics.median(its) / statistics.median(ecmp_it)
                add("E3", rs, "iter_time_over_ecmp_%dpct" % pct, "x", [rel],
                    "A5" if (v == "ca" and pct == 50) else None,
                    "<=0.8" if (v == "ca" and pct == 50) else None,
                    rel <= 0.8 if (v == "ca" and pct == 50) else None,
                    "e3_degraded_share.png", mode=v)
        box(ax, data, labels, colors)
        ax.axhline(ideal, ls="--", color="black", lw=0.8)
        ax.text(0.55, ideal, " capacity-proportional %.2f" % ideal, va="bottom", fontsize=8)
        ax.axhline(0.5, ls=":", color="grey", lw=0.8)
        ax.set_ylabel("share of bytes into %s via slow link" % (sl["a"]))
        ax.set_title("E3: slow link at %d%%" % pct)
        box(ax2, it, labels, colors)
        ax2.axhline(1.0, ls=":", color="black", lw=0.8)
        ax2.set_ylabel("iteration time / ECMP median")
        ax2.set_title("E3: iteration time, slow link at %d%%" % pct)
    fig.tight_layout()
    fig.savefig(os.path.join(out, "e3_degraded_share.png"), dpi=150)
    fig2.tight_layout()
    fig2.savefig(os.path.join(out, "e3_iter_time.png"), dpi=150)
    plt.close(fig)
    plt.close(fig2)

    # time series of bytes into the slow leaf, seed 1, 50% topology
    tp = slows[0]
    topo = json.load(open(os.path.join(REPO, tp)))
    sl, _ = slow_link(topo)
    leaf = sl["a"] if sl["a"].startswith("leaf") else sl["b"]
    lid = topo["switches"][leaf]["leaf_id"]
    fig, axes = plt.subplots(1, 3, figsize=(13, 3.4), sharey=True)
    for ax, v in zip(axes, order):
        rs = [r for r in by.get((v,), []) if r["summary"]["topology"] == tp and r["seed"] == 1]
        if not rs:
            continue
        rows = read_csv(rs[0]["dir"], "port_stats.csv")
        for sp, info in sorted(topo["switches"].items()):
            if info["role"] != "spine":
                continue
            pts = [(float(x["time_s"]), int(x["tx_bytes"])) for x in rows
                   if x["switch"] == sp and int(x["port"]) == lid][::2]   # ~1 s windows
            ts = [(pts[i][0] + pts[i - 1][0]) / 2 for i in range(1, len(pts))]
            rate = [(pts[i][1] - pts[i - 1][1]) / (pts[i][0] - pts[i - 1][0]) / 1e3
                    for i in range(1, len(pts))]
            t0 = pts[0][0] if pts else 0
            slow = sp in (sl["a"], sl["b"])
            ax.plot([t - t0 for t in ts], rate, label="%s->%s%s" % (sp, leaf,
                                                                    " (slow)" if slow else ""),
                    color="#d62728" if slow else "#1f77b4")
        ax.set_title(MODE_LABEL[v])
        ax.set_xlabel("time (s)")
        ax.grid(alpha=0.3)
    axes[0].set_ylabel("kB/s into %s" % leaf)
    axes[0].legend(fontsize=8)
    fig.tight_layout()
    fig.savefig(os.path.join(out, "e3_timeseries.png"), dpi=150)
    plt.close(fig)


# ---------------------------------------------------------------- E4

def e4_run(r):
    s = r["summary"]
    down = [e for e in s.get("failure_events", []) if e["event"] == "down"]
    hit = {f: st for f, st in (s.get("udp_seq") or {}).items()
           if st["interruption_s"] > GAP_AFFECTED_S}
    det = None
    fo = [x for x in read_csv(r["dir"], "failover.csv") if x["event"] == "down"]
    if fo and down:
        det = float(fo[0]["update_done_time_s"]) - down[0]["time"]
    return hit, det


E4_VARIANTS = [   # (config suffix, label, mode tag)
    ("cp", "ECMP +\ncontroller", "ecmp+ctrl_failover"),
    ("dp", "CA data-plane\ntimeout 200 ms", "ca+dp_failover_200ms"),
    ("dp_pt100", "CA data-plane\ntimeout 100 ms", "ca+dp_failover_100ms"),
    ("dp_pt60", "CA data-plane\ntimeout 60 ms", "ca+dp_failover_60ms"),
]


def e4(out):
    runs = load_runs("e4") + load_runs("e4b")
    if not runs:
        return
    fig, axes = plt.subplots(1, 2, figsize=(12, 4), sharey=True)
    for ax, loc in zip(axes, ("local", "remote")):
        data, labels, colors = [], [], []
        for suffix, lab, mode in E4_VARIANTS:
            name = "e4_%s_%s" % (loc, suffix)
            rs = [r for r in runs if r["summary"]["name"] == name]
            if not rs:
                continue
            ints, n_hit, dets, missing = [], [], [], []
            for r in rs:
                hit, det = e4_run(r)
                ints += [st["interruption_s"] * 1e3 for st in hit.values()]
                missing += [st["missing"] for st in hit.values()]
                n_hit.append(len(hit))
                if det is not None:
                    dets.append(det * 1e3)
            data.append(ints or [0])
            labels.append(lab)
            colors.append(COLORS["ecmp"] if suffix == "cp" else COLORS["ca"])
            if ints:
                add("E4", rs, "%s_interruption_ms" % loc, "ms", ints, "A6",
                    "median<=140, max<=250",
                    statistics.median(ints) <= 140 and max(ints) <= 250,
                    "e4_interruption.png", mode=mode)
                add("E4", rs, "%s_interruption_max_ms" % loc, "ms", [max(ints)], mode=mode)
                add("E4", rs, "%s_lost_packets_per_hit_flow" % loc, "packets", missing,
                    mode=mode)
            add("E4", rs, "%s_affected_udp_flows_per_run" % loc, "flows", n_hit, mode=mode)
            if dets:
                add("E4", rs, "%s_ctrl_fault_to_update_ms" % loc, "ms", dets, mode=mode)
        box(ax, data, labels, colors)
        ax.axhline(140, ls="--", color="black", lw=0.8)
        ax.text(0.55, 140, " A6 median 140 ms", va="bottom", fontsize=8)
        ax.axhline(250, ls=":", color="black", lw=0.8)
        ax.set_title("E4: %s link fails at t=5 s" % loc)
        ax.tick_params(axis="x", labelsize=8)
    axes[0].set_ylabel("UDP interruption of affected flows (ms)")
    fig.tight_layout()
    fig.savefig(os.path.join(out, "e4_interruption.png"), dpi=150)
    plt.close(fig)

    # false positives without any failure (perm2, CA): 200 ms from E2, shorter from e4b
    base = [r for r in load_runs("e2") if r["mode"] == "ca"
            and r["config"].endswith("e1_perm2.json")]
    for tag, rs in (("200ms", base),
                    ("100ms", [r for r in runs if r["summary"]["name"] == "e4_nofail_perm2_pt100"]),
                    ("60ms", [r for r in runs if r["summary"]["name"] == "e4_nofail_perm2_pt60"])):
        if not rs:
            continue
        ev = [events(r["dir"]) for r in rs]
        mode = "ca_path_timeout_%s" % tag
        add("E4", rs, "nofail_failover_repin_events", "events",
            [e["failover_repin"] for e in ev], "A6", "0",
            all(e["failover_repin"] == 0 for e in ev), mode=mode)
        add("E4", rs, "nofail_all_stale_events", "events", [e["all_stale"] for e in ev],
            "A6", "0", all(e["all_stale"] == 0 for e in ev), mode=mode)
        add("E4", rs, "nofail_runs_with_false_repin", "runs",
            [sum(1 for e in ev if e["failover_repin"] > 0)], mode=mode)
        add("E4", rs, "nofail_iter_time_s", "s",
            [r["summary"]["iter_time_median_s"] for r in rs], mode=mode)


# ---------------------------------------------------------------- main

def write_table(out):
    cols = ["exp_id", "mode", "pattern", "metric", "unit", "median", "q1", "q3", "iqr",
            "n_runs", "seeds", "config", "git_commit", "accept_id", "threshold", "pass",
            "figure", "source_runs"]
    with open(os.path.join(out, "metrics_summary.csv"), "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=cols)
        w.writeheader()
        w.writerows(ROWS)
    short = ["exp_id", "mode", "pattern", "metric", "median", "q1", "q3", "n_runs",
             "accept_id", "threshold", "pass"]
    with open(os.path.join(out, "metrics_summary.md"), "w") as f:
        f.write("| " + " | ".join(short) + " |\n|" + "---|" * len(short) + "\n")
        for r in ROWS:
            f.write("| " + " | ".join(str(r[c]) for c in short) + " |\n")


def main():
    p = argparse.ArgumentParser(description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--out", default=os.path.join(REPO, "docs", "figures"))
    a = p.parse_args()
    os.makedirs(a.out, exist_ok=True)
    info = e1(a.out)
    if info:
        print("E1: T_ideal %.3f s from %d collision-free iterations; leaf collision fraction %.2f"
              % (info["t_ideal"], info["n_clean"], info["frac"]))
    e2(a.out, info["t_ideal"] if info else None)
    e2_flowlet_timeout()
    e3(a.out)
    e4(a.out)
    write_table(a.out)
    print("wrote %d rows to %s" % (len(ROWS), os.path.join(a.out, "metrics_summary.csv")),
          file=sys.stderr)


if __name__ == "__main__":
    main()
