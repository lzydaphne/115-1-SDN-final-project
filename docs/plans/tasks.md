# 任務清單（GitHub issue 等級）

> [!NOTE]
> 狀態：**草稿，待組員 review**。名稱、編號、數值都依 [interfaces.md](interfaces.md) 的草案；設計理由在 [project-plan.md](project-plan.md)。
> 工時是沒有實測依據的估計，T12 校準之後應該重估一次。

> [!IMPORTANT]
> **2026-12-10 融合註記**：
> - 骨架完成後，**分工（5 人：A/B/C/D 寫程式和跑實驗，E 負責報告與 demo）、每個任務的狀態、骨架版的完成定義，改以 [../tasks.md](../tasks.md) 為準**。任務編號沿用這份的 T00–T39，新增的從 T40 開始。
> - 這份的任務內容和原始完成定義仍然有參考價值，但名稱要照 [../tasks.md](../tasks.md) 開頭的對照表換算（例如 `s1` → `leaf1`、`lb_mode=2` → `--mode ca`）。
> - 已由骨架完成：T03、T10、T11、T14、T15、T20、T25。部分完成：T13、T21、T23、T30。

閱讀前先知道：

- **模組**：`共同`、`Data plane`（`p4src/`）、`Topology & control`（`topology/`、`controller/`、`utils/`、`Makefile`）、`Traffic & eval`（`traffic/`、`experiments/`、`docs/`）。
- **難度**：易 / 中 / 高。
- **驗證指令**：`mininet>` 開頭的是在 Mininet CLI 裡下的；`$` 開頭的是在 repo root 的 shell 下的。`make run`、`make stop` 和實驗 runner 都需要 `sudo`，依 AGENTS.md 第 6 節由組員本人執行或先同意。
- AGENTS.md 第 0 節填好之前，這裡的指令都只是提案，不是正式的建置 / 測試方式。
- 標 **（選做）** 的不在關鍵路徑上，時間不夠先砍。

## 總表

| ID | 標題 | 模組 | 相依 | 工時 | 難度 |
|---|---|---|---|---|---|
| T00 | 決定待決定事項並填 AGENTS.md 第 0 節 | 共同 | — | 2 h | 易 |
| T01 | 每人建好環境並跑過三個 tutorials exercise | 共同 | T00 | 3 h × 3 人 | 易 |
| T02 | Review 並確認 interfaces.md | 共同 | T00 | 2 h | 易 |
| T03 | Repo 骨架、`utils/`、Makefile | Topology & control | T00, T02 | 4 h | 中 |
| T10 | 拓樸與 runtime JSON 產生器 | Topology & control | T02, T03 | 6 h | 中 |
| T11 | 非互動式實驗 runner | Topology & control | T10, T20 | 8 h | 中 |
| T12 | 校準 spike：頻寬、queue、BMv2 吞吐量 | Topology & control | T10, T20 | 6 h | 中 |
| T13 | 執行期控制工具（切模式、讀 counter / register） | Topology & control | T20, T21 | 6 h | 中 |
| T14 | Link 事件工具（斷線、恢復） | Topology & control | T11 | 3 h | 易 |
| T15 | Probe sender | Topology & control | T02 | 4 h | 中 |
| T16 | （選做）Controller 驅動的 failover 對照組 | Topology & control | T13, T14 | 8 h | 高 |
| T20 | Leaf-spine L3 轉送 + ECMP | Data plane | T02, T03 | 8 h | 中 |
| T21 | Counter | Data plane | T20 | 3 h | 易 |
| T22 | Flowlet switching | Data plane | T20, T21 | 6 h | 中 |
| T23 | Probe 處理：parse、multicast、路徑 register | Data plane | T15, T20 | 8 h | 高 |
| T24 | DRE 利用率估計 | Data plane | T20 | 6 h | 高 |
| T25 | Spike：egress / ingress 共用 qdepth register | Data plane | T20 | 3 h | 中 |
| T26 | HULA-lite 選路 | Data plane | T22, T23, T24 | 10 h | 高 |
| T27 | Failover：路徑過期與重新選路 | Data plane | T26 | 6 h | 高 |
| T28 | （選做）Reservation 與 tie-break 調校 | Data plane | T26 | 4 h | 中 |
| T29 | （選做）P4 自動化測試 | Data plane | T20 | 6 h | 中 |
| T30 | 集合通訊流量產生器 | Traffic & eval | T02 | 10 h | 高 |
| T31 | UDP 序號流工具 | Traffic & eval | T02 | 3 h | 易 |
| T32 | 實驗編排（矩陣 → 多個 run → 結果目錄） | Traffic & eval | T11, T13, T30 | 6 h | 中 |
| T33 | 分析與畫圖 | Traffic & eval | T30 | 6 h | 中 |
| T34 | 跑 E1：ECMP hash collision | Traffic & eval | T12, T32, T33 | 3 h | 易 |
| T35 | 跑 E2：三種策略比較 | Traffic & eval | T26, T34 | 5 h | 中 |
| T36 | 跑 E3：非對稱（link 降速） | Traffic & eval | T26, T34 | 5 h | 中 |
| T37 | 跑 E4：link failure | Traffic & eval | T14, T27, T31, T34 | 5 h | 中 |
| T38 | 報告與簡報 | 共同 | T35, T36, T37 | 12 h | 中 |
| T39 | Demo 腳本與演練 | 共同 | T38 | 4 h | 易 |

必做合計約 159 小時（T01 以三人份計），選做另外 18 小時。

---

## 共同

### T00 — 決定待決定事項並填 AGENTS.md 第 0 節

- **模組**：共同　**相依**：無　**工時**：2 h（一次會議）　**難度**：易
- **內容**：逐項決定 project-plan.md 第 9 節的 D1–D10；由組員本人把組員、GitHub ID、技術棧、指令、功能凍結日填進 AGENTS.md 第 0 節（agent 不能代填）。
- **完成定義**：
  - AGENTS.md 第 0 節沒有 `<...>` placeholder。
  - project-plan.md 第 9 節每一項都寫上決定和日期。
  - 里程碑表的 W1–W5 換成實際日期。

### T01 — 每人建好環境並跑過三個 tutorials exercise

- **模組**：共同　**相依**：T00（D4 決定用哪個環境）　**工時**：每人 3 h　**難度**：易
- **內容**：照 `p4lang/tutorials` 的 README 準備好環境，把 `load_balance`、`ecn`、`mri` 的 solution 各跑一次。
- **完成定義**（每人各自回報）：
  - `ecn`：照 README 用 `iperf` 打流量，在 `h2` 看到封包的 `tos` 從 `0x1` 變成 `0x3`。
  - `mri`：照 README 送封包，在接收端看到每一跳的 `swid` 和 `qdepth`。
  - `load_balance`：照 README 送封包，`h2` 和 `h3` 都收得到。
  - 在 issue 裡貼上：VM 或 OS 版本、`p4c --version` 的輸出、`iperf3` 有沒有安裝、CPU 核心數和記憶體。
  - 結束後執行 `sudo mn -c` 清乾淨。

### T02 — Review 並確認 interfaces.md

- **模組**：共同　**相依**：T00　**工時**：2 h　**難度**：易
- **內容**：三人一起逐節看 interfaces.md，特別是命名（第 1 節）、IP（第 2 節）、port（第 3 節）、table / register 名稱（第 9、10 節）。
- **完成定義**：interfaces.md 各節標題的「草案，需組員確認」換成確認日期，或改成大家同意的版本；對應的 PR 由組員 merge。

### T38 — 報告與簡報

- **模組**：共同（由 Traffic & eval 負責人統籌）　**相依**：T35, T36, T37　**工時**：12 h（三人各約 4 h）　**難度**：中
- **內容**：問題與動機、設計、BMv2 與模擬上的限制、E1–E4 結果、跟 HULA 原版的差異、沒做到的部分。
- **完成定義**：
  - 每張圖都能由 `results/` 裡的資料加上 T33 的指令重新產生。
  - 「限制」一節至少寫到：TCP 模擬而非 RDMA / RoCE、頻寬是實體環境的千分之一以下、probe 由 host 送出、時間尺度是毫秒級。
  - 每個數字都對得到某個 run 的 `meta.json`。

### T39 — Demo 腳本與演練

- **模組**：共同　**相依**：T38　**工時**：4 h　**難度**：易
- **內容**：寫一份逐步的 demo 流程（指令和預期畫面），涵蓋 ECMP 撞流、HULA-lite 分散、斷線後恢復三段。
- **完成定義**：從 `sudo mn -c` 之後的乾淨狀態開始，照腳本完整演練一次並計時；準備好事先錄好的結果圖，現場跑不起來時備用。

---

## Topology & control

### T03 — Repo 骨架、`utils/`、Makefile

- **模組**：Topology & control　**相依**：T00（D5：同意把 `utils/` 放進 repo）、T02　**工時**：4 h　**難度**：中
- **內容**：建立 interfaces.md 第 15 節的目錄；從 `p4lang/tutorials` 複製需要的 `utils/` 檔案（保留 Apache-2.0 標頭，在 `utils/README` 記下來源 commit hash）；寫 Makefile 的 `build` / `run` / `stop` / `clean` / `test`；放一支只有空 pipeline 的 `p4src/calb.p4` 讓 build 能過。
- **完成定義**：
  - `$ make build` 成功，產生 `build/calb.json` 和 `build/calb.p4.p4info.txtpb`。
  - `$ git status --short` 看不到 `build/`、`logs/`、`pcaps/` 底下的檔案（有漏就提醒組員更新 `.gitignore`，不要把產物 commit 進去）。
  - 複製進來的每個檔案都確認過授權標頭是 Apache-2.0。沒有複製任何 `exercises/*/send.py`、`receive.py`、`probe_hdrs.py`（GPL-2.0-only）。

### T10 — 拓樸與 runtime JSON 產生器

- **模組**：Topology & control　**相依**：T02, T03　**工時**：6 h　**難度**：中
- **內容**：`topology/gen_topology.py`，依參數（頻寬 B、`lb_mode`、`metric_mode`、`flowlet_timeout_us`、`t_fail_us`、`reserve_bytes`、要降速的 link、queue depth）輸出 `topology.json`、六份 `sX-runtime.json`、六份 `sX-cli.txt`（`cli_input` 用）、以及 switch 對照檔（名稱 → `device_id` / gRPC / Thrift port）。
- **完成定義**：
  - `$ make test` 裡有單元測試（不需要 sudo），檢查輸出跟 interfaces.md 第 2、3、4、9 節的表格一致：8 台 host 的 IP / MAC / gateway、16 條 link、leaf 有 5 筆 `ipv4_lpm`、spine 有 4 筆。
  - 搭配 T20：`mininet> pingall` 是 0% dropped。
  - 對照 `logs/` 裡各 switch 的啟動參數，確認 interfaces.md 第 5 節的 `device_id` / port 對照表，結果回寫到該節。

### T11 — 非互動式實驗 runner

- **模組**：Topology & control　**相依**：T10, T20　**工時**：8 h　**難度**：中
- **內容**：在 `experiments/` 寫一個 runner，重用 `utils/run_exercise.py` 的 `ExerciseRunner` 建網路和下規則，但不進 Mininet CLI、關掉 pcap 和 console log，並提供掛勾：啟動 probe sender、啟動流量、在指定時間觸發 link 事件、收尾時讀 counter、最後乾淨地停掉網路。
- **完成定義**：
  - 一行指令（由組員以 sudo 執行）完成「建網路 → `h1` 對 `h3` 跑 10 秒 TCP → 輸出結果目錄 → 結束」，全程不需要人輸入。
  - 結束後 `$ ip link | grep -c s1-eth` 輸出 0（沒有殘留介面）。
  - 連續跑 5 次都成功。記下單次啟動加關閉花的秒數，T32 要用。
  - run 中途用 Ctrl-C 中斷也會清掉網路；清不掉就在訊息裡提醒執行 `sudo mn -c`。

### T12 — 校準 spike：頻寬、queue、BMv2 吞吐量

- **模組**：Topology & control　**相依**：T10, T20　**工時**：6 h　**難度**：中
- **內容**：回答 project-plan.md 第 5.2 節的 I1、I3、I4、I5，決定 B 和 queue 設定。
  1. 不限速時，`h1` → `h3` 單條 TCP 能跑多快（BMv2 在這個環境的上限）；8 條同時跑時 CPU 是否打滿。
  2. `TCLink` 限速 B ∈ {2, 5, 10, 20} Mbps 時，實測 goodput 跟 B 差多少。
  3. 兩條 flow 擠同一條 uplink 時，`enq_qdepth` 有沒有反應（需要 T25 的 register，或暫時照 `mri` 的做法把 qdepth 帶在封包裡）。分別測 `TCLink` 限速和 `set_queue_rate` 限速。
  4. `set_queue_rate` 下，TCP ACK 和 probe 占掉多少 pps 額度。
- **完成定義**：
  - 新增 `docs/plans/calibration.md`，內容是實測數字的表格（不是推論），並寫明量測環境。
  - 定出 B、queue depth、用 `TCLink` 還是 `set_queue_rate`，回寫 interfaces.md 第 4 節和 project-plan.md 第 5.2 節。
  - 判斷標準：選定的 B 不超過 BMv2 單流上限的 1/4，而且 8 條 flow 同時跑時實測 goodput 跟 B 的誤差在 10% 以內。達不到就降 B。

### T13 — 執行期控制工具

- **模組**：Topology & control　**相依**：T20, T21　**工時**：6 h　**難度**：中
- **內容**：`controller/` 下的工具：(1) 用 P4Runtime 對所有 leaf 的 `switch_config` default action 做 MODIFY 來切 `lb_mode` 和其他參數；(2) 用 `ReadCounters` 讀 `port_tx_counter`、`lb_event_counter` 並輸出 JSON；(3) 包裝 Thrift CLI 的 `register_read` / `register_write` / `register_reset`。
- **完成定義**：
  - 切到 `lb_mode=1` 之後，`h1` 對 `h3` 送一段有停頓的流量，`lb_event_counter[0]`（`EV_NEW_FLOWLET`）會增加；切回 `lb_mode=0` 之後不再增加。
  - 讀回的 `port_tx_counter` bytes 跟 `/sys/class/net/s1-eth1/statistics/tx_bytes` 在同一段時間的增量誤差在 2% 以內。
  - `$ simple_switch_CLI --thrift-port 9090 <<< "register_read MyIngress.path_time_reg 4"` 和工具讀到的值一致。

### T14 — Link 事件工具

- **模組**：Topology & control　**相依**：T11　**工時**：3 h　**難度**：易
- **內容**：runner 的掛勾：在指定時間把指定 link 斷掉或恢復，並把事件時間寫進 `events.jsonl`。
- **完成定義**：
  - 斷掉 `s1`–`s11` 之後，`s1-eth1` 的 `tx_bytes` 不再增加；恢復之後繼續增加。
  - `events.jsonl` 的時間戳跟流量產生器用同一個時鐘（`CLOCK_MONOTONIC`）。
  - 確認 Mininet 斷 link 的 API 行為（目前只是假設），寫進 interfaces.md 第 12 節。

### T15 — Probe sender

- **模組**：Topology & control　**相依**：T02　**工時**：4 h　**難度**：中
- **內容**：`traffic/probe_sender.py`（目錄屬於 Traffic & eval，動工前先跟負責人講好）：用 raw socket 每 `T_p` 送一個 interfaces.md 第 7 節格式的 probe，`seq` 遞增。不使用 scapy，不複製 tutorials 的 `send.py`。
- **完成定義**：
  - 在 `s1` 的 host port 抓 2 秒封包，看到 EtherType `0x88b5`、長度 60 bytes、`seq` 連續。
  - `T_p = 20 ms` 時，量 1000 個 probe 的送出間隔：p99 不超過 30 ms。**8 條 TCP flow 同時跑的時候再量一次**，把兩組數字都記到 `calibration.md`。p99 超過 `t_fail_us` 的 1/3 就要調大 `T_p` 和 `t_fail_us`。

### T16 — （選做）Controller 驅動的 failover 對照組

- **模組**：Topology & control　**相依**：T13, T14　**工時**：8 h　**難度**：高
- **內容**：controller 定期檢查 port 狀態，發現 uplink 斷掉就改寫 `ipv4_lpm` / `ecmp_nhop`，讓 ECMP 只用活著的 uplink。因為 `p4runtime_lib/switch.py` 沒有一般 entry 的 MODIFY，要先刪再加。作為 E4 裡「control plane 修復」的對照。
- **完成定義**：`lb_mode=0` 下斷掉 `s1`–`s11`，UDP 序號流在 controller 輪詢週期加 1 秒內恢復；恢復時間記進 E4 的結果。

---

## Data plane

### T20 — Leaf-spine L3 轉送 + ECMP

- **模組**：Data plane　**相依**：T02, T03　**工時**：8 h　**難度**：中
- **內容**：照 interfaces.md 第 6–9 節實作 parser（Ethernet / IPv4 / TCP / UDP）、`switch_config`、`port_info`、`ipv4_lpm`、`ecmp_nhop`、`send_frame`、checksum。`lb_mode=0` 時用 crc16 hash 5-tuple 選 uplink。從 `load_balance` 的 solution 改，注意不要保留改寫目的 IP 的那一行。
- **完成定義**：
  - `$ make build` 沒有 error。
  - `mininet> pingall` 是 0% dropped（8 台 host，56 個方向）。
  - `mininet> h1 ping -c 3 10.0.1.21`（同一個 leaf）和 `mininet> h1 ping -c 3 10.0.4.21`（跨 leaf）都通，跨 leaf 的 TTL 比同 leaf 的少 2。
  - `h1` 對 `h3` 用 16 個不同 source port 各送一條短 TCP flow，`s1-eth1` 和 `s1-eth2` 的 `tx_bytes` 都有增加（兩條 uplink 都用到）。
  - 同一條 flow 的封包只走一條 uplink。

### T21 — Counter

- **模組**：Data plane　**相依**：T20　**工時**：3 h　**難度**：易
- **內容**：`MyEgress.port_tx_counter` 和 `MyIngress.lb_event_counter`（interfaces.md 第 11 節）。這個任務只接上 `EV_NO_ROUTE`，其餘事件由後面各任務接上。
- **完成定義**：
  - `h1` 對 `h3` 送 1 MB 之後，`s1` 兩個 uplink 的 `port_tx_counter` bytes 加起來在 1.0–1.1 MB 之間。
  - 對一個沒有 route 的位址 `mininet> h1 ping -c 3 10.0.9.9`，`lb_event_counter[5]` 增加 3。

### T22 — Flowlet switching

- **模組**：Data plane　**相依**：T20, T21　**工時**：6 h　**難度**：中
- **內容**：`flowlet_time_reg`、`flowlet_uplink_reg`；`lb_mode=1` 時，間隔超過 `flowlet_timeout_us` 就重新選 uplink（hash 輸入加上時間戳），否則沿用。邏輯見 project-plan.md 第 4.2 節。
- **完成定義**：
  - 一條 TCP 連線，每送 100 KB 停 200 ms，重複 40 次（`flowlet_timeout_us = 50000`）：`lb_event_counter[0]` 增加 40 ± 5（另一個方向的 ACK 也會算，用只看 `s1` 的方式排除），而且 `s1` 的兩條 uplink 都有流量。
  - 一條不停頓的 10 秒 bulk TCP：`lb_event_counter[0]` 的增量是個位數，流量只走一條 uplink。
  - 同樣的 bulk TCP，`lb_mode=1` 的 retransmit 數不超過 `lb_mode=0` 的 2 倍（從 `flows.jsonl` 的 `retrans` 或 `iperf3` 的輸出讀）。
  - `lb_mode=0` 的行為跟 T20 完全一樣（重跑 T20 的驗證）。

### T23 — Probe 處理：parse、multicast、路徑 register

- **模組**：Data plane　**相依**：T15, T20　**工時**：8 h　**難度**：高
- **內容**：parse `probe_t`；依 interfaces.md 第 13 節處理三種情況（leaf 從 host 收到、spine 收到、leaf 從 uplink 收到）；egress 丟掉回到 ingress port 的 multicast 副本；`path_metric_reg`、`path_time_reg`。這個任務裡 spine 先把 `link_cost` 當 0，T24 再接上真正的值。
- **完成定義**：
  - 四個 probe sender 都啟動後，在 `s1` 上對 index 4–9（`dst_leaf` 2、3、4 × uplink 0、1）連續兩次 `register_read MyIngress.path_time_reg <idx>`，每個值都不是 0 且第二次比第一次大。index 2、3（自己的 leaf）維持 0。
  - 在 `h2` 和 `h3` 抓封包，收不到 EtherType `0x88b5` 的 frame（probe 不外洩到 host）。
  - `s11` 往每個 leaf 的 port，probe 送出速率是 `3 / T_p`（`T_p = 20 ms` 時是 150 pps，誤差 10% 內），而且不隨時間成長（沒有迴圈）。
  - 停掉 `h3` 的 probe sender 之後，`s1` 上 index 4、5 的 `path_time_reg` 不再變動。
  - `pingall` 仍然是 0% dropped。

### T24 — DRE 利用率估計

- **模組**：Data plane　**相依**：T20　**工時**：6 h　**難度**：高
- **內容**：`port_util_reg`、`port_util_time_reg`、`port_derate_reg`；在 ingress 決定 egress port 之後更新該 port 的 DRE；提供「先衰減再讀」的讀法給 probe 和選路用。公式見 project-plan.md 第 4.3 節。同時確認 `p4c-bm2-ss` 接受變數相乘和飽和加法（I7）；不接受就改用文件裡的替代寫法。
- **完成定義**：
  - `h1` 對 `h3` 用 UDP 固定送 5 Mbps（B = 10 Mbps）：`s1` 上該 uplink 的 `port_util_reg` 換算後是滿載值的 50% ± 15%。
  - 改送 10 Mbps：約為滿載值的 100% ± 15%。
  - 停止送流量 1 秒後（probe 仍在跑），讀到的值小於滿載值的 5%。
  - 對該 port 執行 `register_write MyIngress.port_derate_reg <port> 1` 之後，probe 帶出去的 `path_metric` 約變成兩倍。

### T25 — Spike：egress / ingress 共用 qdepth register

- **模組**：Data plane　**相依**：T20　**工時**：3 h　**難度**：中
- **內容**：確認 I2：把 `port_qdepth_reg` 宣告在 control 之外，egress 寫入 `enq_qdepth`、ingress 讀取，能不能通過 `p4c-bm2-ss` 並正常運作。
- **完成定義**（二擇一，都算完成）：
  - 可行：`$ make build` 通過；兩條 flow 擠同一條 uplink 時 `register_read` 讀到大於 0 的值，流量停止後下一個 probe 經過就回到 0。把 CLI 裡看到的 register 名稱回寫 interfaces.md 第 10 節。
  - 不可行：把編譯器的錯誤訊息貼到 issue，interfaces.md 第 10 節移除 `port_qdepth_reg`，`metric_mode` 只留 `METRIC_UTIL`，E3 的「容量未知 + qdepth」組別取消。

### T26 — HULA-lite 選路

- **模組**：Data plane　**相依**：T22, T23, T24（T25 可行的話一併納入）　**工時**：10 h　**難度**：高
- **內容**：spine 在 probe 上寫入真正的 `link_cost`；`lb_mode=2` 時，新 flowlet 依 project-plan.md 第 4.3 節的規則在兩條 uplink 之間選成本較低的；兩條都過期時退回 hash 並計 `EV_ALL_STALE`。
- **完成定義**：
  - **本地避讓**：`h1` → `h3` 先起一條 bulk TCP 並確認它走哪條 uplink，再起 `h2` → `h4`。重複 20 次（每次換 source port），第二條 flow 至少 18 次走另一條 uplink。同樣的測試在 `lb_mode=0` 下大約各半。
  - **遠端避讓**：`h7` → `h5` 持續送 bulk UDP（占住某一台 spine 往 `s3` 的 link），再從 `h1` 對 `h6` 起 20 條 TCP flow（目的地選同一個 leaf 的另一台 host，避免跟 UDP 搶 `h5` 的 host link），至少 16 條走另一台 spine。
  - probe sender 全部停掉時，流量仍然會通，`lb_event_counter[1]` 持續增加。
  - `pingall` 是 0% dropped；`lb_mode=0`、`1` 的行為不變（重跑 T20、T22 的驗證）。

### T27 — Failover：路徑過期與重新選路

- **模組**：Data plane　**相依**：T26　**工時**：6 h　**難度**：高
- **內容**：`lb_mode=2` 時，超過 `t_fail_us` 沒收到 probe 的路徑視為失效：新 flowlet 不選它；已經釘在它上面的 flowlet 立刻重新選路並計 `EV_FAILOVER_REPIN`。
- **完成定義**：
  - **本地 link**：`h1` → `h3` 跑 8 條固定速率的 UDP flow，斷掉 `s1`–`s11`。原本走 `s11` 的 flow 在 `t_fail_us + 2 × T_p` 內（預設 140 ms）恢復收到封包，`lb_event_counter[2]` 增加。
  - **遠端 link**：`h1` → `h5` 同樣的流量，斷掉 `s11`–`s3`，結果相同。
  - 恢復 link 之後 1 秒內，`s1` 上對應的 `path_time_reg` 又開始更新。
  - 不斷線、8 條 TCP flow 滿載跑 60 秒：`lb_event_counter[1]` 和 `[2]` 都維持 0（沒有誤判）。不是 0 的話，照 T15 量到的抖動調大 `t_fail_us`。

### T28 — （選做）Reservation 與 tie-break 調校

- **模組**：Data plane　**相依**：T26　**工時**：4 h　**難度**：中
- **內容**：`reserve_bytes > 0` 時，新 flowlet 選定 uplink 後立刻在該 port 的 DRE 加上一筆預留量，讓同時起跑的下一條 flow 看得到差異。只有在 E2 發現同步起跑時仍常撞在一起才做。
- **完成定義**：`perm2` 流量、完全同步起跑、10 個 seed：打開 reservation 之後，每個 leaf 的兩條 flow 走不同 uplink 的比例不低於 90%，而且比關掉時高。

### T29 — （選做）P4 自動化測試

- **模組**：Data plane　**相依**：T20　**工時**：6 h　**難度**：中
- **內容**：參考 `exercises/basic/ptf/` 的做法，為 ECMP 選路、flowlet 逾時、probe 更新 register 各寫一個封包級測試。
- **完成定義**：一行指令跑完全部測試並通過；指令寫進 AGENTS.md 第 0 節的「測試方式」（由組員填）。

---

## Traffic & eval

### T30 — 集合通訊流量產生器

- **模組**：Traffic & eval　**相依**：T02　**工時**：10 h　**難度**：高
- **內容**：`traffic/` 下的產生器，照 interfaces.md 第 14 節：每對 (src, dst) 一條持久 TCP 連線、source port 由 seed 決定；pattern 支援 `ring`、`perm2`、`all2all`；每個 iteration 所有 host 同時開始送 M bytes，全部收完後停 `think_ms` 再開始下一輪；可選的 `start_jitter_ms`（每條 flow 隨機延後起跑）和 `chunks`（一筆訊息分成幾段、段與段之間停 `chunk_gap_ms`）；輸出 `flows.jsonl`。這個任務不需要 P4，可以先在一般的 Mininet 或本機 loopback 上開發。
- **完成定義**：
  - `perm2`、M = 2.5 MB、B = 10 Mbps、3 個 iteration：`flows.jsonl` 有 24 筆，每筆的 `bytes` 等於 M。
  - 同一個 seed 跑兩次，`sport` 完全一樣；不同 seed 不一樣。
  - 同一個 iteration 內各 flow 的 `t_start` 最大差距小於 20 ms（`start_jitter_ms = 0` 時）。
  - 相鄰 iteration 之間，線上至少有 `think_ms` 的空檔（抓封包確認），而且 `think_ms` 預設值大於 `flowlet_timeout_us`。
  - `$ make test` 裡有不需要 sudo 的單元測試，檢查三種 pattern 產生的 (src, dst) 配對。

### T31 — UDP 序號流工具

- **模組**：Traffic & eval　**相依**：T02　**工時**：3 h　**難度**：易
- **內容**：固定速率（預設 500 pps、每個封包 200 bytes）送帶序號的 UDP，接收端記下每個封包的 `seq` 和到達時間，輸出 `udp_seq.jsonl`。
- **完成定義**：正常情況下跑 10 秒，收到的 `seq` 沒有缺號，相鄰封包到達間隔的 p99 小於 10 ms（這是量測解析度的底線，量不到就記下實際值）。

### T32 — 實驗編排

- **模組**：Traffic & eval　**相依**：T11, T13, T30　**工時**：6 h　**難度**：中
- **內容**：讀一份實驗設定（策略 × pattern × seed × 參數的矩陣），逐一呼叫 T11 的 runner，每個 run 產生 interfaces.md 第 14 節的結果目錄。失敗的 run 要標記並可以單獨重跑。
- **完成定義**：
  - 一行指令跑完「2 種策略 × 2 個 seed」的小矩陣，得到 4 個結果目錄，每個都有 `meta.json`、`flows.jsonl`、`counters.json`。
  - `meta.json` 記錄了 git commit 和所有參數。
  - 中途中斷後重跑，已完成的 run 會被跳過。

### T33 — 分析與畫圖

- **模組**：Traffic & eval　**相依**：T30（只需要輸出格式）　**工時**：6 h　**難度**：中
- **內容**：從結果目錄算出 project-plan.md 第 7 節的指標（iteration time、FCT 分位數、Jain index、degraded link 的 byte 占比、中斷時間）並畫圖。畫圖要用的套件屬於新增依賴，要先經組員同意（D6）並寫進 `requirements.txt`。
- **完成定義**：
  - 用手寫的小型假資料做單元測試：兩條 uplink 的 bytes 是 (100, 100) 時 Jain index = 1.0，(200, 0) 時 = 0.5；UDP 序號流缺 50 個連續封包（500 pps）時中斷時間 = 100 ms ± 2 ms。
  - 一行指令從 `results/<experiment>/` 產生該實驗的圖和一張摘要表（中位數和四分位距）。

### T34 — 跑 E1：ECMP hash collision

- **模組**：Traffic & eval　**相依**：T12, T32, T33　**工時**：3 h　**難度**：易
- **內容**：依 project-plan.md 第 7 節 E1。
- **完成定義**：30 個 seed 全部跑完；產出 iteration time 的分布圖和撞流比例；跟驗收標準 A2 對照，寫下通過或不通過。同時定出後面實驗要用的 `T_ideal`。

### T35 — 跑 E2：三種策略比較

- **模組**：Traffic & eval　**相依**：T26, T34　**工時**：5 h　**難度**：中
- **內容**：依 project-plan.md 第 7 節 E2，主矩陣跑完再跑次要掃描。
- **完成定義**：主矩陣 60 個 run 全部完成；產出三種策略的 iteration time 箱形圖和 Jain index 圖；跟驗收標準 A3、A4、A7 對照。HULA-lite 沒達標的話，在 issue 裡附上 `lb_event_counter` 和各 uplink 的 bytes，判斷是同步起跑撞流（→ T28）還是別的原因。

### T36 — 跑 E3：非對稱

- **模組**：Traffic & eval　**相依**：T26, T34　**工時**：5 h　**難度**：中
- **內容**：依 project-plan.md 第 7 節 E3。
- **完成定義**：矩陣全部完成（T25 不可行時扣掉 qdepth 那一組）；產出 degraded link byte 占比和 iteration time 的圖；跟驗收標準 A5 對照。

### T37 — 跑 E4：link failure

- **模組**：Traffic & eval　**相依**：T14, T27, T31, T34　**工時**：5 h　**難度**：中
- **內容**：依 project-plan.md 第 7 節 E4。
- **完成定義**：矩陣全部完成；產出各組中斷時間的分布圖和一張 TCP goodput 的時間序列圖；跟驗收標準 A6 對照；每個 run 結束後確認網路已清乾淨。

---

## 關鍵路徑

```
T00 → T02 → T03 → T20 → T22 ─┐
                   │          ├→ T26 → T27 → T37 → T38 → T39
                   ├→ T24 ────┤
            T15 → T23 ────────┘
```

- 最長的一條是 `T00 → T02 → T03 → T20 → T23 → T26 → T27 → T37 → T38 → T39`，純工時約 61 小時，主要落在 data plane 和最後的實驗、報告上。**T26 是最大的單點風險**：它同時依賴 T22、T23、T24，本身難度也最高。
- 量測這條線（`T10 → T11 → T32 → T34`，加上 `T12` 和 `T30`）跟 data plane 的 `T22–T24` 可以平行做，但 **T34（E1）必須在 T35–T37 之前完成**，因為後面的實驗要用它定出來的 `T_ideal` 和校準過的參數。
- T12（校準）不在最長路徑上，但它的結果可能推翻預設的頻寬和 queue 設定，所以要在 W2 結束前做完。
- T30 只依賴 T02，第一週就可以開始，不要等 P4。
- T15 和 T23 是跨模組的交接點（host 送的 frame 格式要跟 parser 一致），建議兩個負責人一起做第一次整合測試。

## 三人分工建議

名字由組員自己填進 AGENTS.md 第 0 節；這裡只用 A、B、C 代稱。

| 人 | 主要模組 | 任務 | 必做工時 |
|---|---|---|---|
| A | Data plane（`p4src/`） | T20, T21, T22, T24, T26, T27（選做：T28, T29） | 39 h |
| B | Topology & control（`topology/`、`controller/`、`utils/`、`Makefile`） | T03, T10, T11, T12, T13, T14, T15，另外支援 T23、T25（選做：T16） | 48 h |
| C | Traffic & eval（`traffic/`、`experiments/`、`docs/`） | T30, T31, T32, T33, T34, T35, T36, T37 | 43 h |
| 三人 | 共同 | T00, T01, T02, T38, T39 | 每人約 12 h |

說明：

- 依模組切的話，A 的任務最難、也都在關鍵路徑上。所以把 T23（probe 的 P4 部分）和 T25（qdepth spike）交給 B 主做、A review。這兩項會改到 `p4src/`，依 AGENTS.md 第 5 節要先跟 A 講好。
- T15 的檔案放在 `traffic/`（C 的目錄），但由 B 寫，因為它跟 T23 是一組。同樣要先跟 C 講好。
- 每一週各自的重點：
  - W1：三人一起做 T00–T02；B 做 T03；C 開始 T30。
  - W2：A 做 T20、T21；B 做 T10、T11、T12；C 做完 T30，做 T33。
  - W3：A 做 T22、T24；B 做 T13、T15、T23、T25；C 做 T32、T34。
  - W4：A 做 T26、T27；B 做 T14，支援整合；C 做 T31、T35、T36。
  - W5：C 做 T37；三人做 T38、T39。功能凍結之後只修 bug。
- W4 是最緊的一週：T26 一延遲，E2–E4 全部跟著延。如果 W4 中間 T26 還沒過完成定義，就啟動 project-plan.md 第 8 節的退路（先用 flowlet 加本地成本的簡化版交付 E2，E3 和 E4 縮小範圍）。
