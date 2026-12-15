#!/usr/bin/env python3
"""Print T12 lab commands, and copy measured fields out of a results directory.

This does not run Mininet and does not decide why a number looks high.
``report`` prints only values that are in summary.json / flows.csv / port_stats.csv.

  python3 -m workload.calibrate commands
  python3 -m workload.calibrate report results/<name>_ecmp/<timestamp>
"""
import argparse
import csv
import json
import os
import sys

RECORDED_KEYS = (
    "name", "mode", "git_commit",
    "flows_finished", "flows_expected",
    "jct_s", "fct_mean_s", "fct_p50_s", "fct_p99_s",
    "iter_times_s", "iter_time_median_s",
)

# rcv_pkts 0 keeps the socket-buffer cap out of these runs so the numbers
# are the fabric, not the T43 clamp. Compare the clamp with the t43 configs.
T12_CONFIGS = (
    "experiments/configs/t12_single_unlimited.json",
    "experiments/configs/t12_perm2_unlimited.json",
    "experiments/configs/t12_perm2_4x2.json",
    "experiments/configs/t12_perm2_q16.json",
    "experiments/configs/t12_perm2_q256.json",
    "experiments/configs/t12_perm2_pps500.json",
    "experiments/configs/t12_perm2_pps2000.json",
)
T43_CONFIGS = (
    "experiments/configs/t43_perm2_ecmp.json",
    "experiments/configs/t43_perm2_ecmp_noclamp.json",
)


def lab_commands():
    """Shell lines the user runs on a machine with root, Mininet and bmv2."""
    lines = ["# T12 sweep. Needs sudo. One Mininet network at a time."]
    for cfg in T12_CONFIGS:
        lines.append("sudo python3 -m experiments.run_experiment %s --mode ecmp" % cfg)
    lines.append("# T43 ECMP tail, same seed, clamp on vs off.")
    for cfg in T43_CONFIGS:
        lines.append("sudo python3 -m experiments.run_experiment %s --mode ecmp" % cfg)
    lines.append("python3 -m workload.calibrate report results/<name>_ecmp/<timestamp>")
    return lines


def _load_json(path):
    if not os.path.isfile(path):
        return None
    with open(path) as fh:
        return json.load(fh)


def _load_csv(path):
    if not os.path.isfile(path):
        return None
    with open(path, newline="") as fh:
        return list(csv.DictReader(fh))


def summary_fields(summary):
    if summary is None:
        return None
    return {k: summary[k] for k in RECORDED_KEYS if k in summary}


def flow_fields(rows):
    if rows is None:
        return None
    fcts = []
    for row in rows:
        if row.get("fct_s") not in (None, ""):
            fcts.append(float(row["fct_s"]))
    fcts.sort()
    out = {"flows_with_fct": len(fcts)}
    if fcts:
        out["fct_min_s"] = fcts[0]
        out["fct_max_s"] = fcts[-1]
    return out


def port_deltas(rows):
    """Packet and byte deltas between the first and last sample of each port."""
    if rows is None:
        return None
    groups = {}
    for row in rows:
        key = (row["switch"], int(row["port"]))
        groups.setdefault(key, []).append(row)
    out = []
    for (switch, port), samples in sorted(groups.items()):
        samples.sort(key=lambda r: float(r["time_s"]))
        if len(samples) < 2:
            continue
        t0 = float(samples[0]["time_s"])
        t1 = float(samples[-1]["time_s"])
        dp = int(samples[-1]["tx_packets"]) - int(samples[0]["tx_packets"])
        db = int(samples[-1]["tx_bytes"]) - int(samples[0]["tx_bytes"])
        item = {"switch": switch, "port": port, "dt_s": t1 - t0,
                "d_packets": dp, "d_bytes": db}
        if item["dt_s"] > 0:
            item["packets_per_s"] = dp / item["dt_s"]
            item["bytes_per_s"] = db / item["dt_s"]
        out.append(item)
    return out


def format_report(summary, flow_rows, port_rows):
    lines = ["# measured"]
    fields = summary_fields(summary)
    if fields is None:
        lines.append("summary.json: not present")
    else:
        for key in RECORDED_KEYS:
            if key in fields:
                lines.append("%s: %s" % (key, json.dumps(fields[key])))
    flows = flow_fields(flow_rows)
    if flows is None:
        lines.append("flows.csv: not present")
    else:
        for key in ("flows_with_fct", "fct_min_s", "fct_max_s"):
            if key in flows:
                lines.append("%s: %s" % (key, json.dumps(flows[key])))
    ports = port_deltas(port_rows)
    if ports is None:
        lines.append("port_stats.csv: not present")
    else:
        lines.append("port_deltas:")
        for item in ports:
            lines.append("  " + json.dumps(item, sort_keys=True))
    return "\n".join(lines) + "\n"


def report_directory(path):
    return format_report(
        _load_json(os.path.join(path, "summary.json")),
        _load_csv(os.path.join(path, "flows.csv")),
        _load_csv(os.path.join(path, "port_stats.csv")),
    )


def main():
    p = argparse.ArgumentParser(description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("commands", help="print the sudo commands for the lab machine")
    r = sub.add_parser("report", help="print measured fields from a results directory")
    r.add_argument("results")
    a = p.parse_args()
    if a.cmd == "commands":
        print("\n".join(lab_commands()))
    else:
        sys.stdout.write(report_directory(a.results))


if __name__ == "__main__":
    main()
