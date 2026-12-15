# 校準（T12）

這份只放實測數字。原因（CPU、TCP RTO、queue 深度、ACK 占 pps）要等表格有數字之後另寫，不先寫推論。

既有觀察記在 [architecture.md](architecture.md) 第 6 節。這裡不重抄那些數字，也不把它們當成這次的量測。

## 量測環境

此工作環境沒有 root、Mininet、bmv2，下列四格都還沒量。請在要放進報告的那台機器上填（[collaboration.md](collaboration.md) 第 6 節：同一台、上面沒有別人的實驗）。

| 項目 | 值 |
|---|---|
| 機器 | 未量測 |
| Docker image / OS | 未量測 |
| git commit | 未量測 |
| 日期（Asia/Taipei） | 未量測 |

## 結果

`sudo` 跑完下面的設定後，對每個 `results/<name>_ecmp/<timestamp>/` 執行：

```bash
python3 -m workload.calibrate report results/<name>_ecmp/<timestamp>
```

把印出的欄位貼進對應的列。沒跑的列保持「未量測」。不要填工具沒印出來的數字。

這些設定的 `rcv_pkts` 都是 0，socket buffer 不另外夾住，量到的是 bmv2 / `rate_pps` / queue。T43 的夾住與否用另一張表。

| 設定 | flows_finished / flows_expected | iter_times_s | iter_time_median_s | fct_mean_s | fct_p99_s | fct_min_s | fct_max_s |
|---|---|---|---|---|---|---|---|
| t12_single_unlimited | 未量測 | 未量測 | 未量測 | 未量測 | 未量測 | 未量測 | 未量測 |
| t12_perm2_unlimited | 未量測 | 未量測 | 未量測 | 未量測 | 未量測 | 未量測 | 未量測 |
| t12_perm2_4x2 | 未量測 | 未量測 | 未量測 | 未量測 | 未量測 | 未量測 | 未量測 |
| t12_perm2_q16 | 未量測 | 未量測 | 未量測 | 未量測 | 未量測 | 未量測 | 未量測 |
| t12_perm2_q256 | 未量測 | 未量測 | 未量測 | 未量測 | 未量測 | 未量測 | 未量測 |
| t12_perm2_pps500 | 未量測 | 未量測 | 未量測 | 未量測 | 未量測 | 未量測 | 未量測 |
| t12_perm2_pps2000 | 未量測 | 未量測 | 未量測 | 未量測 | 未量測 | 未量測 | 未量測 |

`port_stats.csv` 有的話，同一支 `report` 會印每個 port 的 `d_packets`、`d_bytes`、`packets_per_s`、`bytes_per_s`（第一筆和最後一筆樣本的差）。那是計數器的差，不是對原因的判斷。有需要再把那幾行貼在這張表下面。

### T43（ECMP FCT，同一 seed）

| 設定 | fct_mean_s | fct_p99_s | iter_time_median_s |
|---|---|---|---|
| t43_perm2_ecmp（預設把 socket buffer 夾在 64 * 1460 bytes） | 未量測 | 未量測 | 未量測 |
| t43_perm2_ecmp_noclamp（`rcv_pkts` = 0） | 未量測 | 未量測 | 未量測 |

## 要在實驗機器上跑的指令

一次只跑一個 Mininet。結束後如果網路清不乾淨，自己執行 `sudo mn -c`（這份環境裡的 agent 不會代跑）。

```bash
python3 -m workload.calibrate commands
```

展開後是：

```bash
sudo python3 -m experiments.run_experiment experiments/configs/t12_single_unlimited.json --mode ecmp
sudo python3 -m experiments.run_experiment experiments/configs/t12_perm2_unlimited.json --mode ecmp
sudo python3 -m experiments.run_experiment experiments/configs/t12_perm2_4x2.json --mode ecmp
sudo python3 -m experiments.run_experiment experiments/configs/t12_perm2_q16.json --mode ecmp
sudo python3 -m experiments.run_experiment experiments/configs/t12_perm2_q256.json --mode ecmp
sudo python3 -m experiments.run_experiment experiments/configs/t12_perm2_pps500.json --mode ecmp
sudo python3 -m experiments.run_experiment experiments/configs/t12_perm2_pps2000.json --mode ecmp
sudo python3 -m experiments.run_experiment experiments/configs/t43_perm2_ecmp.json --mode ecmp
sudo python3 -m experiments.run_experiment experiments/configs/t43_perm2_ecmp_noclamp.json --mode ecmp
python3 -m workload.calibrate report results/<name>_ecmp/<timestamp>
```

`rate_pps` 0 的拓樸（`leafspine_4x2_unlimited.json`）不會呼叫 `set_queue_rate`。queue 16 和 256、500 pps 和 2000 pps 是掃描點，不是新的預設值。`configs/topologies/leafspine_4x2.json` 仍是 1000 pps、queue 64。

## 給角色 D 的修改請求

**修改請求**：`experiments/configs/perm2_4x2.json`、`experiments/configs/ring_4x2.json`、`experiments/configs/ring_4x2_asym.json`、`experiments/configs/a2a_4x2_linkfail.json` → owner：角色 D

- 需要的修改：先不要改。等這份文件的表有實測數字之後，再依數字更新 `size_mb`、`think_s`，以及是否改用某一組 `rate_pps` / `queue_depth_pkts`。基準拓樸 `configs/topologies/leafspine_4x2.json` 目前維持 1000 pps、queue depth 64。
- 原因：T12。這次沒有量到 bmv2 上限、goodput 或 FCT，不能定新的 B、queue、`size_mb`。
- 是否為 contract：否。實驗設定是 D 的檔案。若之後要改 `docs/interfaces.md` 裡的預設 `rate_pps` / `queue_depth_pkts`，那是 contract，走 collaboration.md 第 2 節。
- 在 owner 改好之前，我這邊的替代做法：掃描用的設定已經放在 `experiments/configs/t12_*.json` 和 `t43_*.json`，不改 D 既有的 config。
