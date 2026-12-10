# 系統架構

## 1. 問題

AI 訓練叢集裡的 collective 通訊（ring all-reduce、MoE all-to-all）有三個特性，剛好打中 ECMP 的弱點：

- **大象流、熵很低**：同時間只有少數幾條大 flow，5-tuple hash 很容易讓兩條 flow 撞到同一條 uplink，另一條 uplink 卻是空的。
- **同步**：ring all-reduce 每一步都要等最慢的那條 flow，一條 flow 被拖慢，整個 job 都被拖慢（JCT 由尾端決定）。
- **不對稱 / 故障**：某條 link 變慢或斷掉時，ECMP 不知道，還是平均分流量過去。

我們的做法是在 P4 data plane 裡做 **congestion-aware load balancing**：交換器自己量測壅塞，用 probe 把整條路徑的壅塞度傳回來源 leaf，以 **flowlet** 為單位選最不壅塞的路徑（參考 HULA / CONGA）。路徑太久沒收到 probe 就視為失效，這樣不需要 controller 介入也能做到 **data-plane fast failover**。

分層交付，後一層做不出來時，前一層仍然是可交付的成果（設計細節、驗收標準、風險見 William 的 [plans/project-plan.md](plans/project-plan.md)）：

| 層 | `--mode` | 內容 |
|---|---|---|
| L1 | `ecmp` | per-flow 5-tuple hash，baseline |
| L2 | `flowlet` | 每個新 flowlet 隨機重選，不看壅塞。消融對照，把「flowlet 的效果」和「壅塞感知的效果」分開 |
| L3 | `ca` | 新 flowlet 走 probe 回報最不壅塞的 uplink |
| L4 | `ca` | probe 過期的路徑不用，已釘住的 flowlet 立刻換路 |

**兩個會直接影響結果的特性**（project-plan.md 3.3）：

- bulk TCP 幾乎沒有 flowlet 間隔，所以換路的機會主要在 iteration 之間（`think_s`）。`think_s` 必須大於 `FLOWLET_TIMEOUT_US`。
- 同步起跑時所有 link 都是空的，只看 probe 會平手，結果跟 ECMP 一樣撞流。解法是 DRE 在 ingress 一選完 port 就更新，讓下一條 flow 看得到差異（TODO(P4)，T24/T26）。

## 2. 拓樸：模擬的 GPU 叢集

```
             spine1            spine2            (port L -> leaf L)
             /  |  \  \       /  |  \  \
            /   |   \  \     /   |   \  \
         leaf1 leaf2 leaf3 leaf4 ...                (port 1..H -> host, port H+s -> spine s)
         /  \   /  \  /  \  /  \
       h11 h12 h21 h22 h31 h32 h41 h42             (每台 host = 一台 GPU server)
```

- 預設 4 leaf × 2 spine × 每台 leaf 2 台 host（`configs/topologies/leafspine_4x2.json`）。
- `leafspine_4x2_asym.json`：spine2–leaf4 那條 link 只有一半頻寬，用來展示「遠端壅塞」：leaf1 看自己的 uplink 都很空，只有 probe 才看得到 spine2→leaf4 這段壅塞。
- **Link 頻寬用 bmv2 的 egress queue rate 模擬**（`set_queue_rate`，單位 packets/s），不用 Mininet 的 `tc`。原因是用 `tc` 的話，queue 會堆在 Linux qdisc 裡，P4 程式看不到；用 bmv2 queue rate 時，queue 堆在交換器裡面，`deq_qdepth` 才量得到壅塞。
- 預設 1000 pps ≈ 12 Mbps。bmv2 是軟體交換器，數字不能設太大，否則瓶頸會變成 CPU 而不是 link。

產生器：`topology/gen_leaf_spine.py`，命名與編號規則見 [interfaces.md](interfaces.md)。

## 3. 元件

```
┌──────────────────────── experiments/run_experiment.py (root) ────────────────────────┐
│ 1. topology/network.py   建 Mininet + bmv2 (--no-p4)，寫 run/switches.json            │
│ 2. controller/main.py    推 pipeline、裝表、設 queue rate，印出 READY                   │
│ 3. workload/agent.py     每台 host 一個，照 flows.json 送 flow、記錄 FCT              │
│ 4. (optional) 在指定時間把某條 link 設成 down                                       │
│ 5. 收 CSV -> results/<name>_<mode>/<time>/{flows.csv, port_stats.csv, summary.json}  │
└───────────────────────────────────────────────────────────────────────────────────────┘

controller/main.py
  ├─ routing.py   靜態狀態：switch_cfg、ipv4_lpm、ECMP bucket、multicast group、queue rate
  ├─ probe.py     每 50 ms 對每台 leaf 做 PacketOut 注入 probe（CA 模式）
  ├─ monitor.py   每 0.5 s 讀 egress_port_counter -> port_stats.csv
  └─ failover.py  TODO：偵測 link down、改 ECMP bucket（control-plane failover）

p4src/lb.p4（leaf 和 spine 跑同一支程式）
  ingress:  switch_cfg -> [probe 處理] 或 [ipv4_lpm -> 選 uplink]
  egress:   更新 port_util[egress_port]、計數
```

## 4. Data plane 細節

### 4.1 資料封包

| 位置 | 目的地 | 動作 |
|---|---|---|
| leaf | 同一台 leaf 的 host（/32） | `forward_to_host`：改 MAC、送 host port |
| leaf | 別台 leaf 的 /24 | `forward_to_leaf(dst_leaf)`，接著選 uplink |
| spine | leaf L 的 /24 | `forward_to_port(L)`（往下只有一條路） |

選 uplink：

1. 一律先算 `ecmp_bucket = crc16(5-tuple) % ECMP_BUCKETS`。
2. `lb_mode` 是 FLOWLET 或 CA 時跑 `UplinkSelect`（**TODO(P4)**）：
   - flowlet table 查到同一個 flowlet，就沿用舊 port；
   - 新 flowlet 在 FLOWLET 模式下重新 hash，在 CA 模式下選 probe 回報最不壅塞、而且沒過期的 uplink；
   - CA 模式下，flowlet 釘住的路徑過期就立刻重選。
   
   選完的 port 由 ingress 寫回 `flowlet_port`。
3. 如果 2 沒選（`path_chosen == 0`），用 `ecmp_bucket_to_port` 表。controller 在 link 斷掉時改這張表，就是 control-plane failover。

所以就算 `UplinkSelect` 還沒寫完，FLOWLET 和 CA 模式也會退回 ECMP，系統一直可以跑。`lb_event_counter` 記錄新 flowlet、全部過期、failover 重選、probe 收送、沒有路由這幾種事件，monitor 會把它寫進 `lb_events.csv`。

### 4.2 Probe（HULA-style）

```
controller --PacketOut--> leaf_o --(mcast: 所有 uplink)--> spine_k --(mcast: 其他 leaf)--> leaf_r
                           src_leaf=o, util=0               util=max(util, port_util[往 leaf_o 的 port])
                                                                                         util=max(util, port_util[往 spine_k 的 uplink])
                                                                                         記錄 path_util[o][k]、更新 best_hop[o]
```

重點：probe 從 leaf_o 走到 leaf_r，但它量的是**反方向**（leaf_r → spine_k → leaf_o）的壅塞。每台交換器取的是「probe 進來的那個 port」的 egress 壅塞值，因為資料要往 leaf_o 走時就是從那個 port 出去。

- 壅塞度量 `port_util`：目前用瞬時 `deq_qdepth`，**TODO(P4)** 改成 DRE。
- Probe 負載：每條 spine→leaf link 每秒要多收 `(leaves-1) / interval` 個 probe。4 台 leaf、50 ms 時是 60 pps，約占 1000 pps link 的 6%。實測 10 ms（300 pps）就會把 500 pps 的慢 link 塞滿、ping 開始掉包，所以 probe 間隔和開銷本身就值得在報告裡討論。

### 4.3 Failover：兩種做法互相比較

| | Control-plane（`controller/failover.py`） | Data-plane（probe 逾時） |
|---|---|---|
| 偵測 | 見 `failover.py`（讀 register / counter，或模擬 PORT_STATUS 事件） | `now - best_ts > PATH_TIMEOUT_US` |
| 反應 | 改 `ecmp_bucket_to_port` | 下一個 probe 到達時改 `best_hop` |
| 看得到遠端故障嗎 | 看不到（leaf 只看得到自己的 port） | 看得到 |
| 預期恢復時間 | poll 週期 + gRPC 寫入 | 約 PATH_TIMEOUT（200 ms） |

## 5. 評估指標

- **JCT**（job completion time）：一個 collective 從第一條 flow 開始到最後一條結束的時間，最主要的指標。
- **FCT** 平均值與 p99：來自 `flows.csv`。
- **Link utilization 平衡程度**：來自 `port_stats.csv`，看各 uplink 的 throughput 時間序列。
- **Failover 恢復時間**：link 斷掉之後，throughput 恢復需要多久。
- **Probe 開銷**：probe 占用的頻寬比例，跟 probe 間隔之間的取捨。

## 6. 已知限制

- bmv2 是軟體交換器，絕對數字（Mbps）沒有意義，只能比較不同方法之間的相對差異。所有比較都要在同一台機器、同一種環境下跑。
- `ingress_global_timestamp` 是 bmv2 的 wall-clock（us），可以拿來比較時間差，但精度受 CPU 負載影響。
- **不要用 `ifconfig down`（Mininet `link s1 s2 down`）製造 link 故障。** M0 實測：bmv2 在有流量時對已經 down 的 interface 送封包，兩端的整台 switch 都會卡住，連不相關的流量也一起斷掉（leaf2→leaf3 的 iperf 直接連不上）。`experiments/run_experiment.py` 預設改用 `tc netem loss 100%`，效果是乾淨的斷線，不相關的流量完全不受影響（21.7 → 21.6 Mbps）。
- 目前 8 MB ring all-reduce 在 asym 拓樸跑一次約 43 秒，FCT p99 偏高（部分 flow 遇到 TCP timeout）。`perm2_4x2`（2.5 MB，4 個 iteration）每個 iteration 約 7 秒，理論值是 1.7–3.4 秒。workload 和 queue 參數還要校準（T12、T43）。
- TCP 不是 RDMA/RoCE，頻寬和時間尺度也跟真實環境差好幾個數量級。其他模擬上的限制見 project-plan.md 第 5.3 節。
