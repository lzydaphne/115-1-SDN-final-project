# 實驗結果（E1–E4）

這份是寫報告用的結果整理（T47）。每個數字都來自 [figures/metrics_summary.csv](figures/metrics_summary.csv)，
那張表的每一列都記了用到哪些 run（`source_runs` → `results/batch/<exp>.jsonl` → 每個 run 的 `summary.json`）。
`results/` 不進 git；要查原始資料請在跑實驗的那台機器上看，或照第 1 節重跑。

## 1. 怎麼重現

```bash
docker build -t sdn-p4-env -f docker/Dockerfile .
./docker/run_docker.sh                       # 進 container（root、--privileged）
make build
python3 -m experiments.batch e2 e3 e4 e4b    # 共 300 個 run，約 3.5 小時；中斷後重跑同一行會接著跑
python3 -m analysis.report                   # 圖和摘要表寫到 docs/figures/
```

- 實驗矩陣在 `experiments/matrix.json`，每個實驗設定在 `experiments/configs/e*.json`。
- E1 不另外跑：它用的是 E2 perm2 那組裡的 ECMP run（同一批 seed）。
- 單跑一次：`python3 -m experiments.run_experiment experiments/configs/e1_perm2.json --mode ca --seed 7`。
- batch 依 seed 輪流跑三種模式（seed 1 的 ECMP、Flowlet、CA，接著 seed 2 …），讓每種模式碰到的機器負載差不多（見第 8 節）。

## 2. 實驗環境

| 項目 | 值 |
|---|---|
| 機器 | AMD Ryzen 9 7950X（16 核 32 執行緒）、64 GB RAM、Linux 6.8 |
| 環境 | `docker/Dockerfile`（p4lang/behavioral-model + p4c 官方 image），`--privileged` |
| 交換器 | bmv2 `simple_switch_grpc`，每個 port 2 個 priority queue |
| 機器負載 | 共用機器。實驗期間 1 分鐘 load average 中位數 28.4（18.0–38.8），每個 run 的值記在 `summary.json` 的 `loadavg_start` / `loadavg_end` |
| git commit | 見 `metrics_summary.csv` 的 `git_commit` 欄 |

## 3. 參數與理由

| 參數 | 值 | 理由 |
|---|---|---|
| 拓樸 | 4 leaf × 2 spine，每個 leaf 2 台 host（`configs/topologies/exp_4x2.json`） | |
| Fabric link 容量 | 500 pps（bmv2 `set_queue_rate`），queue 64 個封包 | 見下方校準表：從 1000 pps 往下，iteration time 大致跟 1/速率 成正比，代表瓶頸是模擬的 link，不是 bmv2 的 CPU。500 pps 時 iteration time 是不限速的 3.3 倍，確定由 link 限制；再降只會讓實驗變長 |
| Host link | 不限速 | 壅塞只發生在 fabric |
| perm2 | 每條 flow 0.625 MB，4 個 iteration，iteration 之間 think 0.5 s；第 0 個 iteration 當暖機 | |
| all-to-all | 每台 host 共送 2.5 MB（每個目的地 1/8），4 個 iteration | |
| TCP 接收視窗 | 不限制（`rcv_pkts: 0`） | 64 封包上限會讓單獨一條 flow 只跑到 300–400 pps，填不滿 link，等於把「每條 flow 一條 uplink」的好處抵銷 |
| Probe | 每 50 ms 一次，走 priority 1 的 queue | 見第 7 節 |
| `PATH_TIMEOUT_US` | 200 ms（4 個 probe 週期）；E4 另外比 100、60 ms | 超過就把這條路徑視為失效。E4 的結果建議用 100 ms |
| Flowlet timeout | 200 ms（E2 另外比 50 ms） | 要大於最大排隊延遲 64 / 500 = 128 ms，否則同一個 flow 換路會亂序 |
| DRE | τ = 131 ms，每個封包算 1500 B | 容量是以封包計（pps），64 B 的 ACK 跟資料封包佔一樣的名額，DRE 要用同一個單位 |
| Reservation（T28） | CA 選定 uplink 時預扣 48 000 B（32 個封包） | 見第 7 節 |

校準（ECMP，perm2，seed 1，4 個 iteration，iteration time 中位數）：

| `rate_pps` | 不限速 | 1000 | 500 | 300 | 200 |
|---|---|---|---|---|---|
| iteration time (s) | 0.90 | 1.45 | 3.01 | 5.24 | 8.75 |

## 4. 三種模式在做什麼（給報告「系統設計」一節）

- **ECMP**：5-tuple 用 crc16 hash 到 16 個 bucket，bucket 平均分給 uplink。同一條 flow 永遠走同一條路。
- **Flowlet**：同一個 flow 的封包間隔超過 flowlet timeout，就重新 hash 一次（不看壅塞）。用來把「flowlet 本身的效果」跟「壅塞感知的效果」分開。
- **CA（HULA-lite）**：
  1. controller 每 50 ms 從每台 leaf 送出 probe，經過 spine 到其他 leaf。每經過一個 port，probe 帶的路徑成本取 `max(路徑成本, 該 port 的 DRE << cost_shift)`。接收端 leaf 記下「往某個 leaf 走某條 uplink 的成本和時間」。
  2. 新 flowlet 選「最近 200 ms 內有 probe、而且 `max(probe 帶回的成本, 本地 uplink 現在的 DRE)` 最小」的 uplink；平手時依 flow hash 決定，不會全部擠到第一條。
  3. 選定之後先在那條 uplink 預扣一筆 DRE（reservation），幾 ms 後開始的下一個 flowlet 才看得到這條已經有人用。
  4. 已經在走的 flowlet 每個封包只檢查自己那條路有沒有過期；過期就立刻重選（data-plane failover，T27）。
  5. 所有路徑都過期時退回 ECMP 表（controller 的 failover 仍然有效）。
- **`cost_shift`**：controller 依 link 容量寫入，慢一半的 link 成本 ×2。E3 的「capacity unknown」組不寫，CA 只看利用率。
- **Control-plane failover（T16）**：controller 每 50 ms 讀 port counter，發現 link 不通就改所有 leaf 的 ECMP bucket。

## 5. 結果

### E1：ECMP 撞流有多常見、多嚴重

![E1](figures/e1_collisions.png)

- 30 個 seed × 4 個 iteration，用 bmv2 的 crc16 算出每條 flow 走哪條 uplink（已對照 port counter 驗證）。
- **每個 leaf 兩條 flow 擠到同一條 uplink 的比例：0.51**（A2：50% ± 15%，通過）。分布跟 Binomial(4, 1/2) 一致。
- 沒有撞流的 iteration（4 個）中位數 **T_ideal = 2.17 s**；有撞流的 iteration 中位數 3.33 s = **1.52 × T_ideal**（A2 預期 ≥ 1.7，未達）。
  - 不到 2 倍的原因：容量以封包計，沒撞流時每條 uplink 也要送「別的 leaf 送進來那條 flow」的 ACK（約資料量的一半），所以撞流時那條 uplink 的負載大約是 (2 + 0.5) / (1 + 0.5) ≈ 1.7 倍，再加上 iteration 內不是每條 flow 都同時在送。

### E2：Flowlet 和壅塞感知各帶來多少改善

![E2 iteration time](figures/e2_iter_time.png)
![E2 FCT](figures/e2_fct_cdf.png)
![E2 Jain](figures/e2_jain.png)

perm2（每種模式 30 個 seed）：

| 模式 | iteration time 中位數 | ÷ T_ideal | 比 ECMP 少 | Jain index | TCP retransmit ÷ ECMP |
|---|---|---|---|---|---|
| ECMP | 3.33 s | 1.53 | — | 0.89 | 1 |
| Flowlet | 3.25 s | 1.50 | 2% | 0.91 | 0.89 |
| **CA** | **2.31 s** | **1.06** | **30.5%** | **0.98** | **0.28** |

all-to-all（每種模式 10 個 seed）：ECMP 6.54 s、Flowlet 5.41 s（−17%）、CA 5.66 s（−13%）；Jain 0.98 / 0.99 / 1.00。

- **A3 通過**：CA 中位數 ≤ 1.2 × T_ideal、比 ECMP 低 30% 以上、Jain ≥ 0.95。
- **A4 通過**：Flowlet 和 CA 的 retransmit 都沒有超過 ECMP 的 2 倍（CA 反而少很多，因為 flow 不再擠在同一個 queue）。
- **A6 的「不誤判」部分通過**：40 個 CA run（perm2 30 + all-to-all 10）沒有任何 `all_stale` 或 `failover_repin` 事件。
- perm2 是這個專題要解決的情境（每個 leaf 只有兩條大 flow，撞一次就慢一半），CA 的效果最明顯。all-to-all 每個 leaf 同時有 12 條 flow，ECMP 本來就比較平均，三者差距小，符合 project-plan 的預期。
- Flowlet timeout（seed 1–10）：

  | 模式 | timeout 200 ms | timeout 50 ms |
  |---|---|---|
  | Flowlet | 3.47 s | 2.60 s |
  | CA | 2.31 s | 2.19 s |

  timeout 短時，TCP 的小停頓也會變成新 flowlet，Flowlet 模式等於多擲幾次骰子，所以明顯變好；CA 也略好。代價是 timeout 小於最大排隊延遲（128 ms）時可能亂序。兩欄都是 seed 1–10 的中位數。

### E3：遠端 link 變慢時，probe 帶回的成本有沒有用

![E3 share](figures/e3_degraded_share.png)
![E3 time series](figures/e3_timeseries.png)

spine2–leaf4 降速，all-to-all，每組 10 個 seed：

| 降到 | 模式 | 經過慢 link 進入 leaf4 的 bytes 占比 | 理想值（依容量） | iteration time ÷ ECMP |
|---|---|---|---|---|
| 50% | ECMP | 0.47 | 0.33 | 1 |
| 50% | CA | **0.35** | 0.33 | **0.57** |
| 50% | CA，capacity unknown | 0.36 | 0.33 | 0.62 |
| 25% | ECMP | 0.47 | 0.20 | 1 |
| 25% | CA | **0.22** | 0.20 | **0.38** |
| 25% | CA，capacity unknown | 0.27 | 0.20 | 0.60 |

- **A5 通過**（50%：占比 ≤ 0.40、iteration time ≤ 0.8 × ECMP）。
- ECMP 不管 link 多慢都大約對半分，慢 link 被塞滿時快的 link 還閒著（時間序列圖左）。
- 「capacity unknown」原本預期會比 ECMP 更差（慢 link 的利用率看起來比較低，反而吸引流量）。實測沒有。可能的原因：慢 link 一塞住就有封包排在 queue 裡、DRE 一直維持在高檔，而快的 link 有空檔時 DRE 會往下掉，CA 選路時看到的仍是「慢 link 比較忙」（這是推測，沒有另外驗證）。少了容量資訊的代價是避得比較不徹底（25% 時占比 0.27 vs 0.22，iteration time 0.60 vs 0.38）。

### E4：斷線後多久恢復

![E4](figures/e4_interruption.png)

兩台 host 之間各一條 UDP 序號流（共 8 條，每條 50 pps，所以中斷時間的解析度是 20 ms），加一條分段送的 TCP；
第 5 秒把 link 設成 100% 掉包，第 15 秒恢復。中斷時間 = 受影響的 UDP flow 相鄰兩個收到的封包之間最大的時間差
（大於 100 ms 才算受影響）。每組 10 次，每次換一組 source port，讓 ECMP 每次把不同的 flow hash 到斷掉的 link。

| 斷的 link | 恢復方式 | 中斷時間中位數 [Q1, Q3] | 最大 | 每條受影響 flow 掉的封包 |
|---|---|---|---|---|
| 本地 leaf1–spine1 | ECMP + controller failover（T16） | 185 ms [179, 207] | 255 ms | 8 |
| 本地 | CA data-plane failover，path timeout 200 ms | 220 ms [219, 222] | 243 ms | 10 |
| 本地 | CA data-plane failover，path timeout **100 ms** | **121 ms** [118, 124] | 156 ms | 5 |
| 本地 | CA data-plane failover，path timeout 60 ms | 116 ms [111, 119] | 147 ms | 3 |
| 遠端 leaf3–spine1 | ECMP + controller failover | 183 ms [166, 201] | 219 ms | 8 |
| 遠端 | CA data-plane failover，200 ms | 221 ms [219, 241] | 244 ms | 10 |
| 遠端 | CA data-plane failover，**100 ms** | **120 ms** [118, 125] | 150 ms | 5 |
| 遠端 | CA data-plane failover，60 ms | 107 ms [106, 108] | 108 ms | 3 |

不斷線時的誤判（perm2，CA）：

| path timeout | run 數 | 有誤判的 run | `failover_repin` 事件數中位數 | `all_stale` 事件數中位數 |
|---|---|---|---|---|
| 200 ms | 30 | 0 | 0 | 0 |
| 100 ms | 10 | 1（共 1 個事件） | 0 | 0 |
| 60 ms | 10 | 10 | 85 | 52 |

- Controller 從斷線到所有 leaf 的表格更新完成：中位數 166 ms（每 50 ms 讀一次 counter）。
- Data-plane failover 的中斷時間 ≈ path timeout + 一個 probe 週期內的等待，跟斷在本地還是遠端無關：遠端斷線時，probe 過不來，本地 leaf 一樣會發現。Controller 那邊本地和遠端也差不多（偵測到更新完成的中位數都是 166 ms）。
- **path timeout = 100 ms（2 個 probe 週期）時，A6 的延遲門檻通過**（中位數 ≤ 140 ms、最大 ≤ 250 ms），而且 10 次 run 只有 1 次誤判。60 ms 會一直誤判：probe 在壅塞的 queue 裡多等一下就被當成斷線。
- E2、E3 用的是 200 ms（設計時的預設值），所以 E2 的「不誤判」結果對應的是 200 ms。要改成 100 ms，用 controller 的 `--path-timeout-ms 100` 就可以，不用重新編譯。
- 沒有任何 failover 時：骨架階段的 `a2a_4x2_linkfail`（link 斷了不恢復）在 ECMP 下只完成 40/56 條 flow；有 T16 之後是 56/56。

## 6. 驗收對照（project-plan.md 第 1.4 節）

| 編號 | 項目 | 結果 | 通過？ |
|---|---|---|---|
| A1 | 連通性 | 三種模式的 `make smoke` 都是 0% dropped（56/56） | ✅ |
| A2 | 重現 ECMP 撞流 | 撞流比例 0.51（門檻 0.35–0.65）；有撞流的 iteration = 1.52 × T_ideal（門檻 ≥ 1.7） | 一半：比例通過，倍數未達 |
| A3 | CA 改善 iteration time | perm2：1.06 × T_ideal（≤ 1.2）、比 ECMP 低 30.5%（≥ 30%）、Jain 0.98（≥ 0.95） | ✅ |
| A4 | 不因換路造成嚴重亂序 | retransmit ÷ ECMP：Flowlet 0.89、CA 0.28（≤ 2） | ✅ |
| A5 | 避開降速的 link | 50%：占比 0.35（≤ 0.40）、iteration time 0.57 × ECMP（≤ 0.8） | ✅ |
| A6 | Failover | path timeout 100 ms：中位數 121 / 120 ms、最大 156 / 150 ms（本地 / 遠端），不斷線 10 次只有 1 個誤判事件；200 ms 時延遲未達（220 ms）但 30 次 0 誤判 | 100 ms 時延遲通過，誤判幾乎為 0 |
| A7 | Probe 成本 | 每條 link 每秒約 64 個 probe × 64 B = 0.54% 的容量（≤ 1%） | ✅（推算，見第 8 節） |
| A8 | 可重現 | 一行指令（`python3 -m experiments.batch …`）從乾淨狀態重跑；每個 run 有 `config.json` 和含 git commit 的 `summary.json` | ✅ |

## 7. 為了讓 bmv2 模擬合理而做的修改

這幾點都是報告「模擬環境的限制」一節的材料。

1. **容量以封包計。** bmv2 的 `set_queue_rate` 是 packets/s，不管封包大小。所以：
   - DRE 每個封包都算 1500 B，跟瓶頸同單位。
   - Probe 走另一個 priority queue，不占資料 queue 的名額。不這樣做的話，50 ms 一次的 probe 會讓單一條 flow 的 FCT 從 1.74 s 變成 2.06 s（+18%），只有 CA 模式要付這個代價，比較就不公平。真實網路裡 64 B 的 probe 大約只占 0.5% 的頻寬（見 A7）。
2. **bmv2 每台交換器的 ingress 是單執行緒。** CA 原本每個封包都評估 4 條 uplink，機器忙時每個 port 只能處理約 300 pps。改成只有新 flowlet 才完整評估後，CA 的 FCT 從約 2.4 s 降到 1.4–1.6 s。
3. **同時開始的 flow 看不到彼此。** 新 flow 的第一個封包只是 SYN，DRE 幾乎是 0，兩條 uplink 看起來一樣空。加上 reservation（T28）之後，同一個 leaf 上幾 ms 內開始的 flow 會分到不同 uplink。這正是 project-plan R4 預期的風險。
4. **斷線用 `tc netem loss 100%`**，不用 ifdown（ifdown 在有流量時會讓 bmv2 整台卡住，見 architecture.md）。

## 8. 限制

- **共用機器、CPU 有競爭。** 同一個設定在不同負載下，CA 的結果可以差很多（低負載時 perm2 iteration time 約 1.5 s，高負載時約 2.9 s）；ECMP 和 Flowlet 受影響較小。所以 batch 依 seed 輪流跑三種模式，比較的是同一段時間的結果，而且報中位數和四分位距。
- **Iteration time 包含起跑時間差。** 每個 host 在自己的 flow 完成後才開始下一個 iteration，所以一個 iteration 慢會讓下一個 iteration 的起跑錯開。這是集合通訊本來就有的效果，但也讓 iteration time 不只反映單一 iteration 有沒有撞流。
- **E1 的 T_ideal 只有 4 個樣本**（4 個 leaf 全都沒撞的機率是 1/16）。
- **Probe 成本（A7）用推算的。** 模擬裡 probe 不占資料 queue，所以頻寬占比是用實測的 probe 數乘上 64 B 算的。
- **規模很小**（4×2、8 台 host、500 pps）。結論是「機制有效」，不是實際資料中心的數字。
- 沒做的：QDepth 版的 capacity unknown（E3 第四組）、probe 週期掃描、E2 的 `start_jitter_ms` 掃描。
