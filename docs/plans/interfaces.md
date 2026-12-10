# 共用約定（Interfaces）草案：已併入 docs/interfaces.md

> [!IMPORTANT]
> 這份是 WilliamLi0623 在骨架完成前寫的介面草案（原文見 commit `6eb9dc9`：`git show 6eb9dc9:docs/plans/interfaces.md`）。
> 骨架落地之後，**介面以 [../interfaces.md](../interfaces.md) 為準**，那份跟程式碼一致，也有 `make test` 檢查。
> 下面列出草案各節的處理方式。標「待組員確認」的項目在 T02 review 時一起決定；要改回草案的做法，就開 PR 標 `⚠️ 介面變更`。

## 採用的提案

| 草案 | 骨架中的位置 |
|---|---|
| 所有 switch 跑同一支 P4，角色和模式由 keyless table 的 default action 決定（第 6 節） | `MyIngress.switch_cfg` / `set_switch_cfg` |
| `lb_mode` 分三層：ECMP / FLOWLET / HULA（第 6 節） | `LB_MODE_ECMP/FLOWLET/CA` = 0/1/2，`--mode ecmp|flowlet|ca` |
| `lb_event_counter` 和事件編號（第 11 節） | 同名、同編號，monitor 輸出 `lb_events.csv` |
| 每條路徑記成本和時間，`dst_leaf × 寬度 + uplink_idx`（第 10 節） | `path_util` / `path_ts`，index = `dst_leaf * MAX_SPINES + uplink_index` |
| 每個 egress port 的 tx counter（第 11 節） | `egress_port_counter` |
| probe 帶 `seq`、`hop_cnt`，不帶時間戳；egress 丟掉回到 ingress port 的副本（第 7、13 節） | `probe_t` 的 `seq`、`hop_count`；`MyEgress` |
| UDP 也進 5-tuple hash（第 7 節） | parser 把 TCP/UDP port 填進 `meta.l4_sport/dport` |
| `/24` 彙總 leaf prefix，host 靠 static ARP 到 leaf MAC（第 2 節） | 一樣，只是 host 用 `/32` 加上指向 gateway 的 route，不用 `/31` |
| Source port 由 seed 決定，同一個 seed 在不同策略下 5-tuple 相同（第 14 節） | flow 的 `sport` 欄位，`workload.collectives.build_flows(seed=...)` |
| `perm2` / `all2all` / `ring` pattern（第 14 節） | `perm2`、`all_to_all`、`ring_allreduce` |
| 結果記錄 git commit 和參數（第 14 節 `meta.json`） | `summary.json` 的 `git_commit`，加上 `config.json` |
| Register 走 Thrift CLI，table 走 P4Runtime（第 12 節） | `common/bmv2_cli.py`、`controller/p4rt.py` |

## 改用其他做法的部分（待組員確認）

| 草案 | 骨架的做法 | 理由 |
|---|---|---|
| 節點名稱 `s1`、`s11`、`h1`（第 1 節） | `leaf1`、`spine1`、`h11` | 草案的限制來自 `run_exercise.py`；骨架自己建網路（`topology/network.py`），沒有這個限制，名稱也比較好讀 |
| Host IP `/31`、gateway `.10k`（第 2 節） | `10.0.L.i/32`，gateway `10.0.L.254` | 效果相同（同一個 leaf 的 host 不互相發 ARP），編號比較直觀 |
| uplink 在 p1/p2，host 在 p3/p4（第 3 節） | host 在 `1..H`，uplink 在 `H+S` | 產生器支援任意的 H 和 S；P4 程式不寫死 port（同草案的原則） |
| `TCLink` 限速（第 4 節） | bmv2 `set_queue_rate`（pps） | queue 確定堆在 bmv2 裡，`deq_qdepth` 量得到；pps 會失真（R11），所以 probe 間隔預設 50 ms |
| runtime JSON + `simple_controller`，開機後不改表（第 9、12 節） | 自己寫的 P4Runtime controller（`controller/`） | 要做 control-plane failover（改 `ecmp_bucket_to_port`），也要用 PacketOut 送 probe |
| Probe 由 host 的 raw socket 送，EtherType `0x88B5`（第 7、13 節） | controller PacketOut，EtherType `0x0812` | 不占 host 的 CPU，也不需要 host 腳本；`0x0812` 沿用 `link_monitor` |
| `ipv4_lpm` + `ecmp_nhop`（`ecmp_base`/`ecmp_count`）、`port_info`、`send_frame`（第 9 節） | `ipv4_lpm`（`forward_to_host/leaf/port`）+ `ecmp_bucket_to_port`（16 個 bucket） | bucket 表讓 controller 只要改 bucket 就能做 failover；只有送到 host 的最後一跳要改寫 MAC（`forward_to_host`），fabric 內不需要 |
| 8-bit `path_metric`、`port_derate_reg`、`util_shift`（第 7、9、10 節） | 32-bit `path_util`；derate 和 DRE 正規化留給 T24 | DRE 還沒實作，到時由 P4 負責人決定要不要照草案做 |
| 輸出 `flows.jsonl` / `counters.json` / `udp_seq.jsonl` / `events.jsonl`（第 14 節） | `flows.csv` / `port_stats.csv` / `lb_events.csv` / `summary.json` | 已經能用；UDP 序號流（T31）做的時候再補格式 |
| 目錄 `traffic/`、`utils/`（第 15 節） | `workload/`、`third_party/p4utils/` | — |

## 已經用實測回答的【待驗證】項目

見 [project-plan.md](project-plan.md) 第 5.4 節。
