#!/usr/bin/env python3
"""Compare experiment runs: print a table of summary.json files.

  python3 -m analysis.compare results/ring_4x2_*/*/summary.json

TODO(EVAL):
  - FCT CDF (ECMP vs CA)            <- flows.csv
  - 每條 uplink 的 throughput vs 時間  <- port_stats.csv（相鄰兩筆 tx_bytes 相減）
  - link failure 前後的 throughput 掉落與恢復時間 <- port_stats.csv + failover.csv
  - 多次重複實驗取平均 / 信賴區間
"""
import argparse
import json


def main():
    p = argparse.ArgumentParser()
    p.add_argument("summaries", nargs="+")
    a = p.parse_args()
    rows = []
    for path in a.summaries:
        with open(path) as f:
            rows.append((path, json.load(f)))
    print("%-28s %-5s %9s %10s %10s %8s" % ("name", "mode", "JCT(s)", "FCTmean", "FCTp99",
                                           "flows"))
    for path, s in sorted(rows, key=lambda r: (r[1]["name"], r[1]["mode"])):
        print("%-28s %-5s %9.3f %10.3f %10.3f %4d/%-4d" % (
            s["name"], s["mode"], s.get("jct_s", float("nan")),
            s.get("fct_mean_s", float("nan")), s.get("fct_p99_s", float("nan")),
            s["flows_finished"], s["flows_expected"]))


if __name__ == "__main__":
    main()
