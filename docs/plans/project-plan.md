# P4 Congestion-Aware Load Balancing for GPU Cluster — 專案規劃

> [!NOTE]
> 狀態：**草稿，待組員 review**。第 6 節的待決定事項確定之後，再更新這份文件。

## 1. 目標（Outcome）

**問題**：GPU cluster 跑 AllReduce / All-to-All 時，流量的特性是**少量、長時間的 elephant flow**，5-tuple 的 entropy 很低。傳統 ECMP 用 hash 選路徑，很容易讓多條大流量撞到同一條 spine link（hash collision），結果一條鏈路壅塞、其他鏈路閒著。集合通訊要等最慢的那條 flow 跑完，所以整個訓練 iteration 都會被拖慢。

**做法**：在 leaf-spine 拓樸上，用 P4（BMv2）實作一個能感知壅塞的負載平衡：
1. **Baseline**：ECMP（延伸自 `load_balance`）
2. **Flowlet switching**：以 flowlet 為單位重新選路徑，避免 TCP 亂序
3. **Congestion-aware（HULA-lite）**：用 probe 收集各條路徑的 queue depth 或利用率，把新的 flowlet 導到最不壅塞的路徑
4. **延伸**：Fast failover。路徑失效時，在 data plane 自動避開

**驗收標準（建議，請組員確認數字）**：
- 跑同一組 AllReduce 流量時，Congestion-aware 的**最慢 flow 完成時間（≈ iteration time）**和 **spine link 利用率不均度**，都明顯比 ECMP 好。
- 刻意把某條 spine link 降速（非對稱拓樸）時，Congestion-aware 會自動避開它，ECMP 不會。
- 一條 link 斷掉之後，流量可以在可量測的時間內切到別條路徑，`pingall` 和 iperf 都能恢復。

## 2. 架構

```mermaid
flowchart TB
    subgraph Spine
        S1[spine1]
        S2[spine2]
    end
    subgraph Leaf
        L1[leaf1] 
        L2[leaf2]
        L3[leaf3]
        L4[leaf4]
    end
    L1 --- S1 & S2
    L2 --- S1 & S2
    L3 --- S1 & S2
    L4 --- S1 & S2
    L1 --- G1[gpu1] & G2[gpu2]
    L2 --- G3[gpu3] & G4[gpu4]
    L3 --- G5[gpu5] & G6[gpu6]
    L4 --- G7[gpu7] & G8[gpu8]
```

- **拓樸**：2 spine × 4 leaf，每個 leaf 接 2 台「GPU」host，共 8 台。BMv2 的吞吐量有限，link 頻寬要壓低（例如 10 Mbps，正式數字跑過再定），壅塞才看得出來。
- **Data plane（P4 / v1model / BMv2）**：
  - ECMP：hash 5-tuple，到 `ecmp_group` / `ecmp_nhop` table 查（沿用 `load_balance` 的結構）
  - Flowlet：用 register 存每個 flow hash 的 `last_seen` 和 `chosen_port`。間隔超過 `FLOWLET_TIMEOUT` 就重新選路
  - 壅塞訊號：`standard_metadata.enq_qdepth`（沿用 `ecn` / `mri` 的概念），或用 register 算 EWMA 利用率（參考 `link_monitor`）
  - HULA-lite probe：probe 經過每一跳時，更新路徑上 max qdepth 欄位。leaf 收到後更新 `best_port[dst_leaf]`
  - Failover：每個 port 記下最後一次收到 probe 的時間戳，超過 T 沒收到就把那個 port 標成 dead
- **Control plane（Python + P4Runtime）**：沿用 tutorials 的 `utils/p4runtime_lib`，下 L3 / ECMP table entries 和 multicast group。
- **流量產生器（模擬 GPU 集合通訊）**：
  - Ring AllReduce：每台 host 同時送一大塊資料給下一台
  - All-to-All（MoE 情境）
  - 實作上用 iperf3 或自己寫的 Python socket 腳本。**這是 TCP 流量的模擬，不是真的 RDMA/RoCE**，報告裡要寫清楚
- **量測**：flow 完成時間（每台 host 記錄）、各 port 的計數器和 queue depth（P4 register / counter）、`.pcap`（只留在本地）

> [!IMPORTANT]
> BMv2 沒辦法自己產生封包，所以 probe 要由 host 端的腳本（或 controller 的 packet-out）定期送出。switch 收到後用 multicast 或 clone 往上游擴散。這點跟原版 HULA 不一樣，報告裡要說明。

## 3. 建議的 repo 結構

```
p4src/          ecmp.p4, flowlet.p4, cala.p4（或用 #define 切換模式）
topology/       topology.json（leaf-spine）、各 switch 的 runtime.json、產生器腳本
controller/     P4Runtime 控制程式
traffic/        allreduce.py, alltoall.py, probe_sender.py
experiments/    跑實驗用的腳本、收集指標、畫圖
utils/          從 p4lang/tutorials 複製（Apache-2.0，保留授權標頭並註明出處）
docs/  results/
```

> [!WARNING]
> 這些目錄名稱、IP 規劃（例如 `10.0.<leaf>.<host>`）、port 編號慣例都屬於 AGENTS.md 第 5 節的**共用約定**，組員要先確認，寫進文件之後再開始寫程式。

## 4. 里程碑（以週為單位，實際日期依繳交期限調整）

| 週 | 里程碑 | 產出 | 怎麼驗證 |
|---|---|---|---|
| W1 | **M0 環境與約定** | 每個人都把 tutorials 的 `load_balance`、`ecn`、`mri` solution 跑過一遍；填好 AGENTS.md 第 0 節；repo 骨架 PR | 每個人截一張 `make run` 和 `pingall` 成功的畫面 |
| W2 | **M1 最小垂直切片**：leaf-spine + ECMP + 流量產生器 + 量測 | 能重現 ECMP 的 hash collision | 4 條 elephant flow 跨 leaf 傳輸，畫出兩條 spine link 利用率不均的圖 |
| W3 | **M2 Flowlet + Congestion-aware** | flowlet.p4、HULA-lite probe | 用同一組流量比較 ECMP、flowlet、CA，iteration time 有改善 |
| W4 | **M3 Failover + 完整實驗** | port dead detection、實驗 E1–E4 | 斷 link 後 iperf 中斷的時間；非對稱拓樸的測試 |
| W5 | **M4 功能凍結、報告、Demo** | 圖表、報告、demo 腳本 | 照 demo 腳本從頭演練一次 |

**實驗設計**：
- **E1** Hash collision：ECMP 下，spine 利用率不均
- **E2** Ring AllReduce / All-to-All：三種策略的 iteration time、p99 FCT
- **E3** 非對稱：spine2 的某條 link 降到一半頻寬
- **E4** Link failure：恢復時間、掉包數

## 5. 分工建議（3 人，依模組切；名字由組員自己填進 AGENTS.md 第 0 節）

| 角色 | 負責目錄 | 主要工作 |
|---|---|---|
| Data plane | `p4src/` | ECMP → flowlet → CA → failover 的 P4 邏輯 |
| Topology & control | `topology/`, `controller/` | leaf-spine 拓樸、P4Runtime 下規則、probe 機制、斷 link 的腳本 |
| Traffic & eval | `traffic/`, `experiments/`, `docs/` | GPU 流量模型、指標收集、畫圖、報告 |

## 6. 待決定事項（目前都還沒決定）

1. **Fast failover 要用哪套技術？**
   - (a) **P4 data plane 原生**（建議）：直接接在 HULA-lite probe 的 timeout 上，跟主軸是同一套系統
   - (b) 另外用 OpenFlow + Ryu + OVS：那些開源專案可以直接參考，但 BMv2 不支援 OpenFlow，等於維護兩套拓樸和 controller，故事也接不起來。建議只拿來做文獻參考或對照
2. **壅塞訊號要用哪個**：queue depth（簡單，tutorials 有現成範例）還是 EWMA 利用率（比較穩，但要自己寫）？建議先用 queue depth。
3. **組員、GitHub ID、繳交 / 功能凍結日期**：要填進 AGENTS.md 第 0 節，agent 不能代填。
4. **開發環境**：BMv2、p4c、Mininet 需要 Linux。Windows 的組員建議用 tutorials 提供的 VM，或自己裝 Ubuntu VM。WSL2 跑 Mininet 常出問題，不建議。

## 7. 本週就能開始的事

1. 開會決定第 6 節的 1、3、4，並填好 AGENTS.md 第 0 節。
2. 每個人建好 P4 VM，跑過 `load_balance`、`ecn`、`mri` 的 solution。
3. 確認共用約定（命名、IP、port、P4Runtime 版本）。
4. 第一個 PR（`docs/WilliamLi0623-project-plan`）先放這份計畫。repo 骨架和 `utils/` 等共用約定確認後，另外開 PR。
5. 開始做 M1：leaf-spine 的 `topology.json` 和 ECMP。
