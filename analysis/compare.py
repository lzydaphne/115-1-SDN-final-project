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
import os
import pandas as pd
import matplotlib.pyplot as plt
from pathlib import Path

T_IEDAL = 2

def fct_cdf(dir_name):
    ca_file = f"results/{dir_name}_ca/20261218-030501/flows.csv"
    ecmp_file = f"results/{dir_name}_ecmp/20261218-025301/flows.csv"
    # plot 2 file in one figure, #add label for ca/ecmp
    df_ca = pd.read_csv(ca_file)
    df_ecmp = pd.read_csv(ecmp_file)
    fct_values_ca = df_ca["fct_s"] / T_IEDAL
    fct_values_ecmp = df_ecmp["fct_s"] / T_IEDAL
    plt.figure(figsize=(10, 6))
    plt.hist(fct_values_ca, bins=100, cumulative=True, histtype='step', label='CA')
    plt.hist(fct_values_ecmp, bins=100, cumulative=True, histtype='step', label='ECMP')
    plt.xlabel('FCT (Normalized)')
    plt.ylabel('Completed flows')
    plt.title('FCT CDF (ECMP vs CA)')
    plt.legend()
    plt.show()
    # plt.savefig(f'results/{dir_name}/fct_cdf.png')

def jain_index(dir_name):
    ca_file = f"results/{dir_name}_ca/20261218-030501/port_stats.csv"
    ecmp_file = f"results/{dir_name}_ecmp/20261218-025301/port_stats.csv"

    pd_ca = pd.read_csv(ca_file)
    switchs = pd_ca['switch'].unique()
    leafs = [x for x in switchs if 'leaf' in x]
    n_spines = len([x for x in switchs if 'spine' in x])
    # make a 2D array to store the uplink throughput for each leaf and spine
    uplink_throughput = {leaf: [] for leaf in leafs}
    for leaf in leafs:
        for uplink_port in range(3, n_spines + 3):
            # find the last row that 'switch' == leaf and 'port' == uplink_port
            leaf_uplink = pd_ca[(pd_ca['switch'] == leaf) & (pd_ca['port'] == uplink_port)].iloc[-1]['tx_bytes']
            uplink_throughput[leaf].append(leaf_uplink)
    avg_jain_index = 0
    for leaf in leafs:
        x = uplink_throughput[leaf]
        jain_index = (sum(x) ** 2) / (len(x) * sum([i ** 2 for i in x]))
        avg_jain_index += jain_index
    avg_jain_index /= len(leafs)
    return avg_jain_index

def uplink_throughput(dir_name):
    ca_file = f"results/{dir_name}_ca/20261218-030501/port_stats.csv"
    ecmp_file = f"results/{dir_name}_ecmp/20261218-025301/port_stats.csv"

    pd_ca = pd.read_csv(ca_file)
    switchs = pd_ca['switch'].unique()
    leafs = [x for x in switchs if 'leaf' in x]
    n_spines = len([x for x in switchs if 'spine' in x])
    uplink_throughputs = {leaf: [] for leaf in leafs}
    pd_uplink_data = pd_ca[pd_ca['switch'].isin(leafs) & pd_ca['port'].isin(range(3, n_spines + 3))]
    pd_uplink_data['d_tx_bytes'] = pd_uplink_data.groupby(['switch', 'port'])['tx_bytes'].diff().fillna(0)
    pd_throughput = pd_uplink_data.groupby('time_s').sum().reset_index()
    # time_s as x, d_tx_bytes as y, plot line chart, all leafs are combined
    plt.figure(figsize=(10, 6))
    plt.plot(pd_throughput['time_s'], pd_throughput['d_tx_bytes'], label='Uplink Throughput')
    plt.xlabel('Time (s)')
    plt.ylabel('Throughput (bytes)')
    plt.show()

def link_failure():
    """分析 link failure 前後的 throughput 掉落與恢復時間（port_stats.csv + failover.csv），並畫出恢復曲線與標記 UDP 中斷／誤判。"""
    filename = "results/a2a_4x2_linkfail_ecmp/20261218-092035"
    pd_register_states = pd.read_csv(f"{filename}/failover.csv")
    print(pd_register_states)


def collision_rate():
    """計算 E1 的撞流比例與相對 T_ideal 差距（flows.csv / summary.json），視需要補充 port 分布。"""

    pass


def iter_time_boxplot():
    """畫 E2 / E3 正規化 iteration time 箱形圖（剔除首輪暖機，區分 perm2 與 all2all）。"""
    summary_files = sorted(Path("results").glob("e1_id*_ecmp_s*_ecmp/*/summary.json"))

    seed_medians = []
    for summary_file_name in summary_files:
        with open(summary_file_name, encoding="utf-8") as f:
            summary = json.load(f)

        parsed_time = summary.get("iter_time_median_s")
        if parsed_time is None:
            continue

        seed_medians.append(float(parsed_time))
        print(summary_file_name, parsed_time)

    if not seed_medians:
        print("[WARN] 找不到可用的 summary.json")
        return

    plt.figure(figsize=(5, 4))
    plt.boxplot([seed_medians], tick_labels=[f"ecmp (n={len(seed_medians)})"])
    plt.ylabel("Iteration Time (s)")
    plt.grid(axis="y", linestyle="--", alpha=0.4)
    plt.tight_layout()
    plt.show()


def probe_overhead():
    """統計 E2 次要指標probe 頻寬。"""
    lb_file = "results/perm2_4x2_ca/20261218-030501/lb_events.csv"
    port_file = "results/perm2_4x2_ca/20261218-030501/port_stats.csv"
    df_lb = pd.read_csv(lb_file)
    df_port = pd.read_csv(port_file)

    diff_packets = df_lb.groupby(["switch", "event"])["packets"].diff()
    df_lb["d_packets"] = diff_packets.fillna(df_lb["packets"])

    df_lb["time_bin"] = (df_lb["time_s"] // 1.0) * 1.0

    agg_lb = (
        df_lb[df_lb["event"] == "probe_rx"]
        .groupby("time_bin", as_index=False)["d_packets"]
        .sum()
    )
    for col in ["tx_packets", "tx_bytes"]:
        diff_col = df_port.groupby(["switch", "port"])[col].diff()
        df_port[f"d_{col}"] = diff_col.fillna(df_port[col])

    # 依時間間隔分群（例：每 1.0 秒一桶；若 monitor 採樣時間已對齊可直接用 time_s）
    df_port["time_bin"] = (df_port["time_s"] // 1.0) * 1.0

    # 每群取合（若只要全網總量可直接 sum；若要留 switch 維度就加 "switch"）
    agg_port = df_port.groupby("time_bin", as_index=False)[["d_tx_packets", "d_tx_bytes"]].sum()

    merged = pd.merge(agg_port, agg_lb, on="time_bin", how="inner").sort_values("time_bin")

    # 避免分母為 0 或 NaN；若某個 time_bin 沒有 probe 事件可改用 how="left" + fillna(0)
    denom = merged["d_tx_packets"].replace(0, pd.NA)
    merged["probe_pkt_ratio"] = merged["d_packets"] / denom
    merged["probe_pkt_pct"] = merged["probe_pkt_ratio"] * 100.0

    fig, ax = plt.subplots(figsize=(7, 4))
    ax.plot(merged["time_bin"], merged["probe_pkt_pct"], marker="o", linewidth=1.8)
    ax.set_xlabel("Time Bin (s)")
    ax.set_ylabel("Probe Packet Ratio (%)")
    ax.set_title("E2 Probe Packet Overhead over Time")
    ax.grid(True, linestyle="--", alpha=0.4)
    fig.tight_layout()
    plt.plot()
    plt.show()
    pass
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
    # main()
    # fct_cdf("perm2_4x2")
    # print(jain_index("perm2_4x2"))
    # print(uplink_throughput("perm2_4x2"))
    # link_failure()
    # iter_time_boxplot()
    probe_overhead()
