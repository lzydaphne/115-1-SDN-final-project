# 模組之間的介面約定

這裡列的東西會被兩個以上的模組用到。**改任何一項都是 `⚠️ 介面變更`**：PR 描述要標出來，
同步修改所有用到它的地方，並且讓 `make test` 通過（`tests/test_contracts.py` 會檢查一部分）。

這份是**介面的單一來源**，跟程式碼一致。[plans/interfaces.md](plans/interfaces.md) 是骨架完成前的草案，
它和這份的對應、以及哪些提案被採用，寫在那份文件裡。

## 1. 命名、編號、位址

| 項目 | 規則 | 例子 |
|---|---|---|
| leaf switch | `leaf<L>`，`leaf_id = L`（1..15） | `leaf3` |
| spine switch | `spine<S>`，`spine_id = S`（1..8） | `spine2` |
| host (GPU server) | `h<L><i>` | `h32` = leaf3 底下第 2 台 |
| host IP | `10.0.L.i/32`，gateway `10.0.L.254`（static ARP 到 leaf MAC） | `10.0.3.2` |
| host MAC | `08:00:00:00:LL:ii`（hex） | `08:00:00:00:03:02` |
| leaf MAC | `02:00:00:00:LL:00` | |
| spine MAC | `02:00:00:ff:SS:00` | |
| leaf port | `1..H` 接 host；`H+S` 接 spine S；`first_uplink_port = H+1` | 4x2 拓樸：port 3→spine1、port 4→spine2 |
| spine port | port L 接 leaf L | |
| Mininet 介面 | `<node>-eth<port>` | `leaf1-eth3` |
| gRPC / Thrift port | 由 `topology/network.py` 分配，寫在 `run/switches.json` | `{"leaf1": {"grpc_port": 50051, "thrift_port": 9090, "device_id": 0}}` |

## 2. P4 常數（`p4src/include/defines.p4` ⇄ `controller/constants.py`）

| 名稱 | 值 | 說明 |
|---|---|---|
| `TYPE_PROBE` | `0x0812` | probe 的 etherType |
| `CPU_PORT` | 255 | bmv2 `--cpu-port` |
| `ROLE_LEAF` / `ROLE_SPINE` | 1 / 2 | |
| `LB_MODE_ECMP` / `LB_MODE_FLOWLET` / `LB_MODE_CA` | 0 / 1 / 2 | controller `--mode ecmp|flowlet|ca` |
| `EV_*` / `NUM_EVENTS` | 0..5 / 8 | `lb_event_counter` 的 index，見第 5 節 |
| `MCAST_GRP_UPLINKS` / `MCAST_GRP_LEAVES` | 1 / 2 | |
| `MAX_PORTS` / `MAX_LEAVES` / `MAX_SPINES` | 32 / 16 / 8 | register 大小 |
| `ECMP_BUCKETS` | 16 | |
| `FLOWLET_TIMEOUT_US` / `PATH_TIMEOUT_US` | 50000 / 200000 | P4 內部參數，P4 負責人可以自己調 |
| `DRE_TAU_US` / `DRE_TAU_SHIFT` | 131072 / 17 | DRE 時間常數（`2^17` us），P4 內部參數 |

## 3. P4 header

```
packet_out (controller_header): egress_port bit<9>, _pad bit<7>     # 目前 egress_port 填 0
packet_in  (controller_header): ingress_port bit<9>, _pad bit<7>    # 保留
probe (etherType 0x0812):       src_leaf bit<8>, hop_count bit<8>, path_util bit<32>, seq bit<32>
```

## 4. P4Runtime 表格（controller 會寫）

| Table | Key | Action(params) |
|---|---|---|
| `MyIngress.switch_cfg` | （無，改 default action） | `set_switch_cfg(role, lb_mode, leaf_id, first_uplink_port, my_mac)` |
| `MyIngress.ipv4_lpm` | `hdr.ipv4.dstAddr` lpm | `forward_to_host(port, host_mac)` / `forward_to_leaf(dst_leaf)` / `forward_to_port(port)` / `drop` |
| `MyIngress.ecmp_bucket_to_port` | `meta.ecmp_bucket` exact | `set_uplink(port)` |

Multicast group：leaf 的 group 1 = 所有 uplink；spine 的 group 2 = 所有 leaf port。

## 5. Register / Counter（monitor 會讀，名稱就是介面）

| 名稱 | 大小 | index | 內容 |
|---|---|---|---|
| `port_util` | MAX_PORTS | egress port | 壅塞值：未 shift 的原始 DRE 流量估計（單位 bytes，由 ingress 寫入；T24 實作前暫為 queue depth） |
| `port_util_ts` | MAX_PORTS | egress port | `bit<48>`，該 port 的 DRE 上次更新時間（us），只有 P4 使用 |
| `port_cost_shift` | MAX_PORTS | egress port | `bit<8>`，容量左移位數（`cost = port_util << port_cost_shift`，單位等同等效 bytes；上限 `0–8`），由 controller 對所有 fabric link 兩端依 `round(log2(max_rate_pps / rate_pps))` 寫入（最快 link 與無 `rate_pps` 的不限速 link 為 `0`，如 `1000→0`、`500→1`；host port 維持 `0`） |
| `path_util` / `path_ts` | MAX_LEAVES×MAX_SPINES | `dst_leaf*MAX_SPINES + uplink_index` | 最近一次 probe 的路徑成本（已套用 `<< port_cost_shift`，單位等同等效 bytes） / 時間（us） |
| `best_hop` / `best_util` / `best_ts` | MAX_LEAVES | dst_leaf | 目前最佳 uplink port |
| `flowlet_ts` / `flowlet_port` | FLOWLET_TABLE_SIZE | hash | flowlet 狀態 |
| `egress_port_counter` (counter) | MAX_PORTS | egress port | packets/bytes |
| `uplink_choice_counter` (counter) | MAX_PORTS | 被選中的 uplink port | packets/bytes |
| `lb_event_counter` (counter) | NUM_EVENTS | `EV_*` | packets：0 `new_flowlet`、1 `all_stale`、2 `failover_repin`、3 `probe_rx`、4 `probe_origin`、5 `no_route` |

讀 register：`common.bmv2_cli.register_read_all(thrift_port, "path_util")`；
讀 counter：`SwitchClient.read_counter("egress_port_counter")`。

## 6. 檔案格式

### topology JSON（`configs/topologies/*.json`，由 `topology/gen_leaf_spine.py` 產生）
```json
{"name": "...", "num_leaves": 4, "num_spines": 2, "hosts_per_leaf": 2,
 "defaults": {"fabric_rate_pps": 1000, "queue_depth_pkts": 64},
 "switches": {"leaf1": {"role": "leaf", "leaf_id": 1, "mac": "...", "first_uplink_port": 3},
              "spine1": {"role": "spine", "spine_id": 1, "mac": "..."}},
 "hosts": {"h11": {"leaf": "leaf1", "port": 1, "ip": "10.0.1.1", "mac": "...", "gw_ip": "10.0.1.254"}},
 "links": [{"a": "h11", "b": "leaf1", "b_port": 1},
           {"a": "leaf1", "a_port": 3, "b": "spine1", "b_port": 1, "rate_pps": 1000, "delay": "0.1ms"}]}
```
所有程式都透過 `common.topo.Topology` 讀，不要自己 parse。

### flows.json（`workload/collectives.py` 產生）
```json
{"pattern": "perm2", "flows": [
  {"id": 0, "src": "h11", "dst": "h21", "dst_ip": "10.0.2.1", "size_bytes": 2500000,
   "start_s": 0.0, "deps": [], "tag": "perm2", "iter": 0, "gap_s": 0.0, "sport": 28805}]}
```
- 開始時間 = max(`start_s`，所有 `deps` 完成後再過 `gap_s`)。
- `deps` 裡的 flow 必須是 sender 自己送的或自己收的（sender 本地就能知道它們有沒有完成）。
- `iter`：第幾個 iteration（`build_flows` 產生，後面的 iteration 在本地 barrier 加上 `think_s` 之後才開始）。
- `sport`：固定的 TCP source port（`null` 時由 kernel 選）。同一個 seed 在不同模式下 5-tuple 完全相同，可以成對比較。
- `rcv_pkts`（可選）：接收端 socket buffer 上限（單位為 MSS 個數）。未填時 agent 預設夾 64 個 MSS；`0` 表示不夾 socket buffer。
- 新 pattern 只要寫「一個 iteration」的函式並加進 `PATTERNS`，iteration、think time、seed 都由 `workload.collectives.build_flows` 處理。

### 實驗設定（`experiments/configs/*.json`）
```json
{"name": "ring_4x2_asym", "topology": "configs/topologies/leafspine_4x2_asym.json",
 "mode": "ecmp", "workload": {"pattern": "ring_allreduce", "size_mb": 8, "order": "interleave"},
 "failure": {"link": ["leaf1", "spine1"], "at_s": 2.0, "restore_at_s": null, "method": "netem"},
 "warmup_s": 1.0, "timeout_s": 120, "controller_args": ["--probe-interval-ms", "50"]}
```
`failure.method`：`netem`（預設，100% loss）或 `ifdown`（會讓 bmv2 卡住，只用來重現問題）。`at_s` 是相對於 workload 開始的時間。
`workload` 裡的 `iterations`（預設 1）、`think_s`（預設 0）、`seed`（預設 null）由 `build_flows` 處理；
其他欄位會原封不動當 keyword argument 傳給 pattern 函式。`--seed` 可以在命令列覆寫 seed。
- `workload` 另支援 `start_jitter_ms`（預設 `0`）、`chunks`（預設 `1`）、`chunk_gap_ms`（預設 `0`）。當 `chunks > 1` 時，同一則訊息會拆成多條 flow、共用 `sport`，tag 改為 `<tag>/m<id>/c<i>`。
- 可選頂層鍵 `udp_seq`：用來設定背景 UDP sequence stream（例如 E4 failover 量測），欄位如下：
  ```json
  "udp_seq": {
    "pps": 500,
    "bytes": 200,
    "duration_s": 20,
    "port": 5002,
    "flows": [{"src": "h11", "dst": "h21", "sport": 41001}]
  }
  ```
UDP 預設 `port = 5002`、`pps = 500`、`bytes = 200`。

### 實驗輸出（`results/<name>_<mode>/<timestamp>/`）
| 檔案 | 欄位 |
|---|---|
| `config.json` | 這次實際使用的實驗設定（含命令列覆寫） |
| `flows.json` | 這次送的 flow 清單 |
| `flows.csv` | `flow_id, src, dst, size_bytes, tag, start_time, end_time, fct_s, iter, sport`（時間是 epoch 秒） |
| `port_stats.csv` | `time_s, switch, port, tx_packets, tx_bytes`（累計值） |
| `lb_events.csv` | `time_s, switch, event, packets`（`lb_event_counter` 的累計值，event 用名稱） |
| `failover.csv` | `event,link,detector,fault_time_s,detect_time_s,update_done_time_s,update_ms,affected_switches`（無外部注入時間時 `fault_time_s` 為空字串；`affected_switches` 以 `;` 分隔）|
| `summary.json` | `jct_s, iter_times_s, iter_time_median_s, fct_mean_s, fct_p50_s, fct_p99_s, flows_finished, flows_expected, git_commit` + 設定。有多個 iteration 時，第 0 個當暖機，不算進中位數 |
| `register_stats.csv` | `time_s, switch, register, index, key, value` |
| `udp_seq.jsonl` | 每行一個 JSON 物件，欄位為 `flow`, `seq`, `send_time`, `recv_time`（epoch 秒）；僅在設定有 `udp_seq` 時產生 |
| `controller.log`、`*-p4runtime-requests.txt`、`logs/<switch>.log` | debug 用 |

### `failover.csv` 欄位說明

- `event`：`down` 或 `up`
- `link`：標準化後的 link 名稱 `<leaf>-<spine>`（例如 `leaf1-spine1`）
- `detector`：偵測方式（`counter` / `probe` / `event`）
- `fault_time_s`：故障注入時間（epoch 秒，與 `flows.csv` 相同時鐘）；當偵測方式無法直接得知外部注入時間時為空字串（若後續依 H4 由 runner 提供事件通知檔，則自動填入）
- `detect_time_s`：controller 判定斷線／恢復的時間（epoch 秒）
- `update_done_time_s`：所有受影響 switch 完成 P4Runtime 表格更新的時間（epoch 秒）
- `update_ms`：`(update_done_time_s - detect_time_s) * 1000`（表格更新耗時，ms）
- `affected_switches`：本次更新表格的 switch 清單，以 `;` 分隔（例如 `leaf1;leaf2;leaf3;leaf4`）

### `register_stats.csv` 欄位說明：

- `time_s`：相對於 monitor 啟動的秒數（與 `port_stats.csv`、`lb_events.csv` 相同基準時間 `t0`）。
- `switch`：交換器名稱（例如 `leaf1`、`spine2`）。
- `register`：register 名稱，依 `docs/interfaces.md` 第 5 節（`port_util`、`path_util`、`best_hop`、`best_util`）。
- `index`：BMv2 register 原始整數索引（例如 `port`、`dst_leaf * MAX_SPINES + uplink_index`、`dst_leaf`）。
- `key`：依拓樸展開的語意標籤，方便 `analysis/` 直接分組畫圖（含逗號時依 RFC 4180 加引號，例如 `"dst=<dst_leaf>,uplink=<port>"`）：
  - `port_util`：`port=<p>`（僅記錄拓樸中有效 port）
  - `path_util`：`dst=<dst_leaf>,uplink=<port>`（僅記錄 `dst_leaf != switch` 與各 uplink）
  - `best_hop` / `best_util`：`dst=<dst_leaf>`（僅記錄 `dst_leaf != switch`）
- `value`：register 整數值。

### `udp_seq.jsonl` 欄位說明

- `flow`：flow 識別名稱（例如 `h11-h21`）。
- `seq`：封包序號（從 0 開始遞增）。
- `send_time`：發送時間（epoch 秒，與 `flows.csv` 相同時鐘）。
- `recv_time`：接收時間（epoch 秒，用於搭配 `send_time` 與 `seq` 計算斷線中斷時間）。