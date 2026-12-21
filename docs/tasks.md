# 分工與進度

這份是**分工和進度的單一來源**：
- 任務編號沿用 William 的 [plans/tasks.md](plans/tasks.md)（T00–T39），骨架另外新增的任務從 T40 開始。
- 每個任務的詳細內容、設計理由和原始完成定義，以 plans/tasks.md 和 [plans/project-plan.md](plans/project-plan.md) 為準。
- 這裡只寫三件事：分給誰、目前狀態，以及骨架落地之後完成定義要怎麼調整。
- 共 5 人：A、B、C、D 寫程式和跑實驗，E 負責報告、簡報和 demo。
- 誰可以改哪些檔案、角色之間怎麼交接、agent 的開工指令，見 [collaboration.md](collaboration.md)。
- **進行中的狀態以 GitHub issue 為準。** 這份的狀態欄由 D 每週同步一次，其他人的 PR 不要改它，避免衝突。
- 驗收標準「驗收 A1–A8」指 project-plan.md 第 1.4 節。

狀態：✅ 骨架已完成並實測 ／ 🟡 部分完成 ／ ⬜ 待做。程式碼裡用 `TODO(P4)`、`TODO(CTRL)`、`TODO(WORKLOAD)`、`TODO(EVAL)` 標出要寫的位置：

```bash
grep -rn "TODO(P4)" p4src/
```

**每個人第一件事**：照 [docker/README.md](../docker/README.md) 建好環境，跑過 `make build && make test && make smoke`。

## 讀 plans/ 文件時要換算的名稱

plans/ 是骨架完成之前寫的草案。融合之後介面以 [interfaces.md](interfaces.md) 為準，常見的對應如下：

| plans/ 裡寫的 | 骨架實際用的 | 為什麼 |
|---|---|---|
| `s1–s4`、`s11/s12`、`h1–h8` | `leaf1–4`、`spine1/2`、`h11…h42` | 骨架用自己的 `topology/network.py` 建網路，沒有 `run_exercise.py` 對名稱開頭字母的限制 |
| `lb_mode` 0/1/2 = ECMP/FLOWLET/HULA | `ecmp` / `flowlet` / `ca`（0/1/2） | 一樣，只是名稱不同 |
| Probe 由 host 的 raw socket 送 | controller PacketOut（CPU port 255） | 已實測可行（D8 選項 c） |
| `TCLink` 限速（Mbps） | bmv2 `set_queue_rate`（pps） | queue 確定堆在 bmv2 裡，`deq_qdepth` 量得到（I1） |
| Mininet API 斷 link | `tc netem loss 100%` | **實測 ifdown 會讓 bmv2 整台卡住**（I8），見 architecture.md 第 6 節 |
| `path_metric_reg` / `path_time_reg` / `port_util_reg` | `path_util` / `path_ts` / `port_util` | register 名稱見 interfaces.md 第 5 節 |
| `meta.json` / `flows.jsonl` / `counters.json` | `config.json`+`summary.json` / `flows.csv` / `port_stats.csv`+`lb_events.csv` | 輸出格式見 interfaces.md 第 6 節 |

## 2026-12-21 整合狀態

`feature/lzydaphne-integration` 把 #16（T22）、#24（T24）、#25（T16 修正）、#27、#31 併在一起，補上 T26、T27、T28，
跑完 E1–E4。結果、參數和理由見 [results.md](results.md)，圖和數字在 [figures/](figures/)。和上表原本完成定義不同的地方：

- **T12**：在 32 執行緒的機器上校準，fabric 用 500 pps、queue 64（[results.md](results.md) 第 3 節）。`configs/topologies/leafspine_4x2.json`（1000 pps）沒改，實驗用 `exp_4x2*.json`。
- **T24**：DRE 每個封包算 1500 B（容量以 pps 計）。
- **T26 / T27 / T28**：HULA-lite（每條 uplink 比較 `max(probe 成本, 本地 DRE)`），新 flowlet 才完整評估，選定時預扣 DRE；釘住的路徑 probe 過期就立刻重選。
- **T43**：E1–E4 不限制 TCP 視窗（`rcv_pkts: 0`），理由見 results.md。
- **T32 / T33**：`experiments/batch.py`（可接續）和 `analysis/report.py`。issue #29 的 shell 版 runner 沒有併入。
- **T34–T37 / T47**：E1–E4 加上 E4 的 path timeout 掃描，共 300 個 run，摘要表 `docs/figures/metrics_summary.csv`。
- **還沒做**：T00（AGENTS.md 第 0 節由組員本人填）、T29、E 的 T01 / T45 / T46 / T38 / T39（數據已經齊了，T38 可以直接用 results.md）。

---

## 角色 A：Data plane（`p4src/`）

| ID | 任務 | 狀態 | 完成定義（骨架版） |
|---|---|---|---|
| T20 | Leaf-spine 轉送 + ECMP | ✅ | `make smoke` 0% loss（ECMP / FLOWLET / CA 三種模式都測過） |
| T21 | Counter | ✅ | `egress_port_counter`、`uplink_choice_counter`、`lb_event_counter` 都有了；`probe_rx`、`probe_origin`、`no_route` 已接上，其餘三個事件跟 T22/T26/T27 一起接 |
| T23 | Probe 處理 | ✅ | 已完成並實測：multicast、`path_util`/`path_ts`、probe 不送到 host。spine 目前併進 probe 的是 qdepth，T24 之後改成真正的 link cost |
| T25 | egress/ingress 共用 register | ✅ | top-level register 由 egress 寫、ingress 讀，編得過，跑起來也正常（I2 的答案是可行） |
| T22 | Flowlet switching（`UplinkSelect`，FLOWLET 模式） | ✅ | 照 plans/tasks.md T22：有停頓的 TCP 會讓 `new_flowlet` 事件增加，而且兩條 uplink 都有流量；bulk TCP 只走一條 |
| T24 | DRE 利用率（建議在 ingress 更新） | ✅ | 照 plans/tasks.md T24；port 閒置後 `port_util` 掉回接近 0 |
| T26 | CA 選路（`UplinkSelect`，CA 模式） | ✅ | 本地避讓和遠端避讓測試（plans/tasks.md T26）；`perm2_4x2` 在 CA 模式的 `iter_time_median_s` 明顯低於 ECMP（同一組 seed） |
| T27 | Data-plane failover（probe 過期 → 重新選路） | ✅ | `a2a_4x2_linkfail` 在 CA 模式下 56/56 flow 完成；不斷線時 `all_stale`、`failover_repin` 都是 0 |
| T28 | （選做）Reservation / tie-break | ✅ | 只有 E2 顯示同步起跑時仍常撞流才做 |
| T29 | （選做）P4 封包級測試 | ⬜ | |

順序：先做 T24 和 T22，兩個可以平行；接著 T26，再來 T27。T26 是整個專題最大的風險（plans/project-plan.md R4），卡住時照 R9 的順序縮減範圍。

## 角色 B：Control plane / Fast failover（`controller/`）

| ID | 任務 | 狀態 | 完成定義（骨架版） |
|---|---|---|---|
| T13 | 執行期控制工具 | ✅ | 已有：`routing.set_mode`、`SwitchClient.read_counter`、`common.bmv2_cli.register_read_all`。還缺一個可以在 runtime 切換模式、讀寫 register 的 CLI |
| T14 | Link 事件工具 | ✅ | `experiments/run_experiment.py` 的 `failure` 設定（預設 netem）。interface 仍是 up，所以 plans/ 裡「`tx_bytes` 不再增加」那條完成定義不適用 |
| T15 | Probe sender | ✅ | `controller/probe.py`（PacketOut），預設 50 ms |
| T16 | **Control-plane failover**（plans/ 列為選做，這裡改成必做，因為要跟 data-plane failover 比較） | ✅ | `a2a_4x2_linkfail` 的 ECMP 模式在斷線後 56/56 flow 完成（目前只有 40/56）。偵測方式見 `controller/failover.py` 的 docstring |
| T40 | `failover.csv`：故障時間、偵測時間、表格更新完成時間 | ✅ | 格式寫進 interfaces.md |
| T41 | Register 監控：`port_util`、`path_util`、`best_hop` 隨時間變化 → CSV | ✅ | D 可以畫出「壅塞值 / 選路隨時間變化」 |
| T42 | （選做）demo 用的即時 dashboard 或現場切換模式 | ✅ | |

## 角色 C：Workload、拓樸、校準（`workload/`、`topology/`、`configs/`）

| ID | 任務 | 狀態 | 完成定義（骨架版） |
|---|---|---|---|
| T10 | 拓樸產生器 | ✅ | `topology/gen_leaf_spine.py`，有 `--slow-link` |
| T30 | 集合通訊流量產生器 | ✅ | 已有：`ring_allreduce`、`all_to_all`、`perm2`、iteration + `think_s`、seed 固定 source port。還缺 plans/ 裡的 `start_jitter_ms` 和 `chunks`/`chunk_gap_ms` |
| T12 | **校準**：bmv2 上限、`rate_pps`、queue depth、`size_mb` | ✅ | 越早越好，全組要用同一組參數。目前觀察：`perm2_4x2` 每個 iteration 約 7 秒，理論值是 1.7–3.4 秒，要找出原因（CPU？TCP RTO？queue 太深？）。結果寫進 `docs/calibration.md` |
| T31 | UDP 序號流（量斷線造成的中斷時間） | ✅ | 照 plans/tasks.md T31；E4 要用 |
| T43 | FCT p99 偏高（部分 flow 遇到 TCP RTO） | ✅ | ECMP baseline 的 p99 / mean 合理且穩定 |
| T44 | 更多 pattern 和拓樸：incast、pipeline、多 job + mice flow；4×4、oversubscription | ✅ | `make test` 通過，每個都附一個 experiment config |

## 角色 D：實驗、分析、整合（`experiments/`、`analysis/`、`docs/`），組長擔任

| ID | 任務 | 狀態 | 完成定義（骨架版） |
|---|---|---|---|
| T03 | Repo 骨架、vendored utils、Makefile | ✅ | 見 README |
| T11 | 非互動式實驗 runner | ✅ | `make exp CFG=...`，輸出到 `results/<name>_<mode>/<time>/` |
| T00 | 組員填 AGENTS.md 第 0 節、決定 plans/project-plan.md 第 9 節的待決定事項 | ⬜ | 由組員本人填，agent 不代填 |
| T02 | 全組 review interfaces.md | 🟡 | 這個 PR merge 前完成 |
| T32 | 批次 runner：{拓樸 × pattern × mode × seed} | ✅ | 一個指令跑完一個實驗矩陣，中斷後可以接著跑 |
| T33 | 分析與畫圖：iteration time 箱形圖、FCT CDF、Jain index、uplink throughput 時間序列、failover 恢復曲線 | ✅ | `analysis/` 下的 script，圖輸出到 `docs/figures/` |
| T34–T37 | 實驗 E1–E4（plans/project-plan.md 第 7 節） | ✅ | 對照驗收 A2–A7。E4 同時比較 T16（control plane）和 T27（data plane） |
| T47 | 交給 E 的實驗結果：每張圖附重現指令，加上一張數字摘要表（中位數、四分位距、對應的 `summary.json`） | ✅ | E 寫報告時不用自己跑實驗，每個數字都找得到出處 |

## 角色 E：報告、簡報、demo（`docs/report/`）

E 不寫系統程式，但從 W1 就開始寫：每週把已完成的部分寫進報告，不要等到最後一週才一次寫完。

| ID | 任務 | 狀態 | 完成定義 |
|---|---|---|---|
| T01 | 建好環境（`make build && make test && make smoke`） | ⬜ | demo 要自己跑得起來，至少要會跑 `make smoke` 和 `make exp` |
| T45 | 背景與相關研究：ECMP 的問題、CONGA、HULA、flowlet switching、OpenFlow/Ryu 的 fast failover（group table） | ⬜ | 報告的「背景與相關研究」初稿，每篇附出處。可以從 plans/project-plan.md 第 10 節的參考來源開始 |
| T46 | 報告骨架和逐步撰寫：問題與動機、系統設計、模擬環境的限制、跟 HULA 原版的差異 | ⬜ | `docs/report/` 有完整章節架構。每個 milestone 結束時，把 architecture.md 和組員交來的說明改寫進報告 |
| T38 | 結果、結論、投影片 | ⬜ | 圖和數字都來自 D 的 T47，每個數字對得到某一次 run 的 `summary.json`；「限制」一節照 plans/project-plan.md 第 5.3 節 |
| T39 | Demo 腳本與演練 | ⬜ | 逐步寫出指令和預期畫面，分三段：ECMP 撞流、CA 分散流量、斷線後恢復。從 `sudo mn -c` 之後的乾淨狀態完整演練一次並計時；另外準備錄好的影片或截圖，現場跑不起來時用 |

E 和其他人的交接：
- **A、B、C**：各自模組做完時，交一段半頁以內的「設計說明」給 E，內容是做了什麼、為什麼這樣做、遇到什麼問題。可以直接寫在 PR 描述裡，E 再統一改寫進報告。
- **D**：用 T47 交圖和數字。報告要用的參數（頻寬、probe 間隔、逾時）以 C 的 T12 校準結果為準。
- E 發現報告寫不清楚的地方，通常也代表設計沒想清楚，請直接在對應的 issue 或 PR 留言。

---

## 里程碑

週次沿用 plans/project-plan.md 第 6 節（假設 W1 從 2026-12-14 開始）。**繳交日和功能凍結日還沒定**，確定後請組長更新這張表和 AGENTS.md 第 0 節。

| 里程碑 | 週 | 內容 |
|---|---|---|
| M0 | 2026-12-10 | ✅ 骨架：環境、拓樸、ECMP、probe 管線、實驗 runner、三種模式都能跑 |
| M1 | W1–W2 | 全員環境 OK；T00/T02；T12 定出參數；T24、T22 開工；T16；T32、T33 用 ECMP 的結果先寫好；T45 初稿、T46 報告骨架 |
| M2 | W3 | T22、T24 完成；T34（E1）；T31；T41 |
| M3 | W4 | T26、T27 完成；E2、E3；功能凍結 |
| M4 | W5 | E4；E 完成報告、投影片、demo 演練 |

## GitHub 協作方式

- 每個任務開一個 issue，標題用任務編號（例如 `T24: DRE utilization in ingress`），assign 給負責人。
- branch 命名照 AGENTS.md：`feature/<github-id>-t24-dre`。
- PR 的「怎麼測的」至少要附 `make test`、`make smoke` 的結果；改到選路或 failover 時，附上同一組 seed 下 ECMP 和新模式的 `summary.json` 比較。
