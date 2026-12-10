# 共用約定（Interfaces）草案

> [!WARNING]
> 狀態：**整份都是草案，需組員確認**。這裡的每一項都屬於 AGENTS.md 第 5 節的「共用約定」，確認之前不要照著寫程式；確認之後要改，請開 PR 並在描述標上 `⚠️ 介面變更`。
> 設計理由和演算法細節在 [project-plan.md](project-plan.md)，任務拆分在 [tasks.md](tasks.md)。

標記說明：

- **【T】**：直接沿用或受限於 `p4lang/tutorials`（master，2026-12-10 讀取）的實際格式，改了會跟 `utils/` 不相容。
- **【提案】**：這份專案自己的選擇，可以自由調整。
- **【待驗證】**：還沒在實機上確認，對應 tasks.md 的 spike 任務。

---

## 1. 節點命名〔草案，需組員確認〕

| 角色 | 名稱 | 說明 |
|---|---|---|
| Leaf switch | `s1`、`s2`、`s3`、`s4` | leaf 編號 L = 1..4，`switch_id = L` |
| Spine switch | `s11`、`s12` | spine 編號 S = 1..2，`switch_id = 10 + S` |
| Host（「GPU」） | `h1` … `h8` | leaf L 的第 k 台（k = 1, 2）是 `h<2(L−1)+k>` |

- 【T】`utils/run_exercise.py` 用名稱第一個字元判斷節點種類（`link['node1'][0] == 'h'` 才當成 host link，host 的對端必須以 `s` 開頭），switch port 寫成 `<name>-p<N>` 且名稱裡只能有一個 `-`。所以 **host 一定要 `h` 開頭、switch 一定要 `s` 開頭、名稱裡不能有 `-`**。原草稿的 `leaf1` / `spine1` / `gpu1` 不改 `run_exercise.py` 就不能用。
- 【提案】文件和圖表裡可以把 `hN` 稱作「GPU N」、`s1–s4` 稱作「leaf1–4」、`s11–s12` 稱作「spine1–2」，但程式、JSON、指令一律用上表的名稱。
- 替代方案：自己改 `run_exercise.py` 的節點判斷以支援 `leaf1` 這類名稱。代價是要維護 vendored 檔案的 patch，不建議。

## 2. IP / MAC 規劃〔草案，需組員確認〕

規則（L = leaf 編號，k = 該 leaf 上第幾台 host）：

| 項目 | 規則 | 例（L=1, k=1 → `h1`） |
|---|---|---|
| Host IP | `10.0.<L>.<10k+1>/31` | `10.0.1.11/31` |
| Host gateway | `10.0.<L>.<10k>` | `10.0.1.10` |
| Host MAC | `08:00:00:00:0<L>:<k>1` | `08:00:00:00:01:11` |
| Leaf MAC（gateway MAC） | `08:00:00:00:0<L>:00` | `08:00:00:00:01:00` |
| Spine MAC | `08:00:00:00:1<S>:00` | `08:00:00:00:11:00` |
| Leaf prefix | `10.0.<L>.0/24` | `10.0.1.0/24` |

完整對照表：

| Host | Leaf | k | IP | Gateway | MAC |
|---|---|---|---|---|---|
| `h1` | `s1` | 1 | `10.0.1.11/31` | `10.0.1.10` | `08:00:00:00:01:11` |
| `h2` | `s1` | 2 | `10.0.1.21/31` | `10.0.1.20` | `08:00:00:00:01:21` |
| `h3` | `s2` | 1 | `10.0.2.11/31` | `10.0.2.10` | `08:00:00:00:02:11` |
| `h4` | `s2` | 2 | `10.0.2.21/31` | `10.0.2.20` | `08:00:00:00:02:21` |
| `h5` | `s3` | 1 | `10.0.3.11/31` | `10.0.3.10` | `08:00:00:00:03:11` |
| `h6` | `s3` | 2 | `10.0.3.21/31` | `10.0.3.20` | `08:00:00:00:03:21` |
| `h7` | `s4` | 1 | `10.0.4.11/31` | `10.0.4.10` | `08:00:00:00:04:11` |
| `h8` | `s4` | 2 | `10.0.4.21/31` | `10.0.4.20` | `08:00:00:00:04:21` |

- 【T】`/31` + 靜態 gateway ARP 的做法來自 `exercises/ecn/topology.json` 和 `exercises/mri/topology.json`（例：`h11` 是 `10.0.1.11/31`、gateway `10.0.1.10`、MAC `08:00:00:00:01:11`）。switch 不處理 ARP，host 靠 `commands` 裡的兩行設定：
  - `route add default gw 10.0.<L>.<10k> dev eth0`
  - `arp -i eth0 -s 10.0.<L>.<10k> 08:00:00:00:0<L>:00`
- 【提案】選 `/31` 的理由：同一個 leaf 下的兩台 host 不會把對方當成同網段去發 ARP（switch 不回 ARP），而且整個 leaf 可以用一條 `10.0.<L>.0/24` 彙總，spine 每個 leaf 只要一條 route。
- 替代方案：照 `exercises/basic/pod-topo/topology.json` 每台 host 一個 `/24`（`10.0.1.1/24`、`10.0.2.2/24`…）。缺點是 leaf prefix 無法彙總，spine 和遠端 leaf 要逐台 host 下 route。
- 【T】host 的介面名稱是 `eth0`（`utils/p4_mininet.py` 的 `P4Host` 會改名，並關掉 rx/tx/sg offload 和 IPv6）。

## 3. Port 編號〔草案，需組員確認〕

| Switch | Port | 接到 |
|---|---|---|
| Leaf `s<L>` | `p1` | `s11` 的 `p<L>`（uplink index 0） |
| Leaf `s<L>` | `p2` | `s12` 的 `p<L>`（uplink index 1） |
| Leaf `s<L>` | `p3` | 該 leaf 的第 1 台 host（k=1） |
| Leaf `s<L>` | `p4` | 該 leaf 的第 2 台 host（k=2） |
| Spine `s1<S>` | `p<L>` | Leaf `s<L>` 的 `p<S>` |

- 【提案】記法：leaf 的 uplink port 號 = spine 編號 S，`uplink_idx = S − 1`；spine 的 port 號 = leaf 編號 L；host 在 leaf 的 `p<2+k>`。
- 【提案】**P4 程式裡不寫死任何 port 號**。port 的角色由 `port_info` table 和 `switch_config` 的參數（第 9 節）給定，上表只是產生器的預設值。
- 替代方案：host 接 `p1`、`p2`，uplink 接 `p3`、`p4`（比較像 tutorials 的 pod-topo）。兩種都可以，重點是全組只用一種。
- 【待驗證】Mininet 裡 switch 的介面名稱預期是 `s1-eth1`（port 1）這種格式，量測腳本可以直接讀 `/sys/class/net/s1-eth1/statistics/tx_bytes` 當作 P4 counter 以外的交叉驗證。命名規則到 T12 確認。

## 4. Link 參數與 `topology.json` 格式〔草案，需組員確認〕

【T】格式照 `utils/run_exercise.py`：

- `hosts`：`{"h1": {"ip": "10.0.1.11/31", "mac": "08:00:00:00:01:11", "commands": [...]}}`
- `switches`：`{"s1": {"runtime_json": "<路徑>"}}`，可選的 key 還有 `cli_input`（開機時餵給 `simple_switch_CLI` 的指令檔）、`program`、`cpu_port`、`priority_queues`。
- `links`：`[node1, node2, latency, bandwidth]`，後兩個可省略。`utils/README.md` 寫 latency 是毫秒、bandwidth 是 Mb/s（float）。tutorials 的實例是 `["s1-p3", "s2-p3", "0", 0.5]`（`ecn`、`mri`）。底層是 Mininet `TCLink`（HTB，上限 1000 Mbit，link 兩端都會整形）。
- `runtime_json`，以及 runtime JSON 裡的 `p4info`、`bmv2_json` 路徑，都是**相對於執行時的工作目錄**解析。

【提案】本專案的值：

| 項目 | 預設值 | 備註 |
|---|---|---|
| Host–leaf link | `["h1", "s1-p3", "0", B]` | B 預設 10（Mbps） |
| Leaf–spine link | `["s1-p1", "s11-p1", "0", B]` | 跟 host link 同頻寬，leaf 的 oversubscription 是 1:1 |
| B 的候選值 | 2 / 5 / 10 / 20 Mbps | T12 校準後定案 |
| Latency | `"0"` | 不加人工延遲 |
| Queue depth | 每個 port 64 packets，用 `cli_input` 裡的 `set_queue_depth 64` 設定 | BMv2 預設值沒有查到文件，所以明確設定。數字到 T12 再調 |
| 工作目錄 | 一律從 repo root 執行 | JSON 裡的路徑都寫成相對 repo root |
| 降速（E3） | 只改指定 link 的 bandwidth 欄位 | 由產生器參數控制，不手改 JSON |

完整 link 清單（16 條）：

```json
[
  ["h1", "s1-p3", "0", 10], ["h2", "s1-p4", "0", 10],
  ["h3", "s2-p3", "0", 10], ["h4", "s2-p4", "0", 10],
  ["h5", "s3-p3", "0", 10], ["h6", "s3-p4", "0", 10],
  ["h7", "s4-p3", "0", 10], ["h8", "s4-p4", "0", 10],
  ["s1-p1", "s11-p1", "0", 10], ["s1-p2", "s12-p1", "0", 10],
  ["s2-p1", "s11-p2", "0", 10], ["s2-p2", "s12-p2", "0", 10],
  ["s3-p1", "s11-p3", "0", 10], ["s3-p2", "s12-p3", "0", 10],
  ["s4-p1", "s11-p4", "0", 10], ["s4-p2", "s12-p4", "0", 10]
]
```

> [!IMPORTANT]
> 【待驗證】頻寬限制有兩種做法，T12 要實測後二選一：
> (a) `TCLink` 的 bandwidth（tutorials 的做法，以 byte 計）；壅塞時 queue 是堆在 Linux qdisc 還是 BMv2 的 egress queue，目前沒查到確定的答案，這會決定 `enq_qdepth` 能不能當訊號。
> (b) `simple_switch_CLI` 的 `set_queue_rate <pps>`（文件有寫，queue 確定在 BMv2 內）；但單位是 **packets per second**，TCP ACK 和 probe 跟 1500-byte 的資料封包占一樣的額度，會讓等效頻寬失真。

## 5. Switch 執行期識別〔草案，需組員確認〕

【T】`utils/p4runtime_switch.py` 的 `device_id` 從 0、gRPC port 從 50051、Thrift port 從 9090 開始，依 switch 建立順序遞增。

【待驗證】假設建立順序是自然排序（`s1, s2, s3, s4, s11, s12`）：

| Switch | `device_id` | gRPC | Thrift |
|---|---|---|---|
| `s1` | 0 | `127.0.0.1:50051` | 9090 |
| `s2` | 1 | `127.0.0.1:50052` | 9091 |
| `s3` | 2 | `127.0.0.1:50053` | 9092 |
| `s4` | 3 | `127.0.0.1:50054` | 9093 |
| `s11` | 4 | `127.0.0.1:50055` | 9094 |
| `s12` | 5 | `127.0.0.1:50056` | 9095 |

- 【提案】工具程式不直接寫死這張表，統一從一個由拓樸產生器輸出的對照檔讀（檔名見第 15 節）。T10 要用 `logs/` 裡各 switch 的啟動參數確認實際順序。

## 6. P4 程式結構與常數〔草案，需組員確認〕

- 【提案】**所有 switch 跑同一支 P4 程式** `p4src/calb.p4`（v1model），leaf / spine 的差異和負載平衡模式由 `switch_config` 的 default action 參數決定（做法來自 `exercises/mri` 用 keyless table `swtrace` 的 default action 帶 `swid`）。
- 【提案】control 名稱沿用 tutorials：`MyParser`、`MyIngress`、`MyEgress`、`MyVerifyChecksum`、`MyComputeChecksum`、`MyDeparser`。runtime JSON 裡的名稱因此是 `MyIngress.<table>` 這種形式。
- 【提案】`p4src/` 最上層只放 `calb.p4`，其餘拆到 `p4src/include/`。（`utils/Makefile` 用 `$(wildcard *.p4)` 編譯最上層所有 `.p4`，放兩支以上要另外設 `DEFAULT_PROG`。）
- 【T】編譯器是 `p4c-bm2-ss`，產物是 `build/calb.json` 和 `build/calb.p4.p4info.txtpb`（`utils/Makefile` 的 `--p4runtime-files` 命名規則）。

常數：

| 名稱 | 值 | 說明 |
|---|---|---|
| `TYPE_IPV4` | `0x0800` | |
| `TYPE_PROBE` | `0x88B5` | 提案用 IEEE 保留給本地實驗的 EtherType（此編號憑一般知識，本次沒有另外查證）。`link_monitor` 用的是 `0x812` |
| `PROBE_VERSION` | 1 | |
| `MAX_PORTS` | 16 | 每 port 的 register / counter 大小 |
| `MAX_LEAVES` | 16 | `dst_leaf` 合法值 1..15，0 保留 |
| `MAX_UPLINKS` | 2 | 選路邏輯是展開寫的（P4 沒有迴圈），要改就得改程式 |
| `FLOWLET_TABLE_SIZE` | 65536 | crc16 的值域 |
| `TAU_SHIFT` | 16 | DRE 時間常數 τ = 2^16 µs ≈ 65.5 ms |
| `QDEPTH_SHIFT` | 2 | qdepth（packets）左移後當 8-bit 成本，64 packets ≈ 滿刻度 |
| `MCAST_PROBE` | 1 | probe 用的 multicast group |
| `ROLE_LEAF` / `ROLE_SPINE` | 1 / 2 | |
| `PORT_HOST` / `PORT_UPLINK` / `PORT_DOWNLINK` | 1 / 2 / 3 | |
| `LB_ECMP` / `LB_FLOWLET` / `LB_HULA` | 0 / 1 / 2 | `lb_mode` |
| `METRIC_UTIL` / `METRIC_UTIL_QDEPTH` | 0 / 1 | `metric_mode` |

## 7. Header 格式〔草案，需組員確認〕

| Header | 欄位（bit 寬度） | 來源 |
|---|---|---|
| `ethernet_t` | `dstAddr`(48) `srcAddr`(48) `etherType`(16) | 【T】同 tutorials |
| `ipv4_t` | `version`(4) `ihl`(4) `diffserv`(8) `totalLen`(16) `identification`(16) `flags`(3) `fragOffset`(13) `ttl`(8) `protocol`(8) `hdrChecksum`(16) `srcAddr`(32) `dstAddr`(32) | 【T】同 `load_balance`。不做 ECN 標記，所以不照 `ecn` 把 `diffserv` 拆成 6+2 |
| `tcp_t` | `srcPort`(16) `dstPort`(16) `seqNo`(32) `ackNo`(32) `dataOffset`(4) `res`(3) `ecn`(3) `ctrl`(6) `window`(16) `checksum`(16) `urgentPtr`(16) | 【T】同 `load_balance` |
| `udp_t` | `srcPort`(16) `dstPort`(16) `length_`(16) `checksum`(16) | 【提案】新增，UDP 也要進 5-tuple hash |
| `probe_t` | 見下表，共 64 bits | 【提案】 |

`probe_t`（接在 Ethernet 後面，`etherType == TYPE_PROBE`）：

| 欄位 | 寬度 | Host 送出時 | 說明 |
|---|---|---|---|
| `version` | 8 | 1 | 不等於 `PROBE_VERSION` 就丟棄 |
| `origin_leaf` | 8 | 0 | 來源 leaf 的 `switch_id`。**由 leaf 蓋寫**，host 填什麼都會被覆蓋 |
| `path_metric` | 8 | 0 | 這條路徑（資料方向）沿途 link cost 的最大值，0 = 空閒，255 = 飽和 |
| `hop_cnt` | 8 | 0 | 每經過一台 spine 加 1，除錯用 |
| `seq` | 32 | 遞增 | host 端的序號，用來量 probe 遺失和間隔抖動 |

- Parser：`ethernet` →（`TYPE_IPV4`）`ipv4` →（protocol 6）`tcp` /（protocol 17）`udp`；`ethernet` →（`TYPE_PROBE`）`probe`。
- Probe frame：`dstAddr = ff:ff:ff:ff:ff:ff`、`srcAddr` = host MAC，header 後面補 0 到 60 bytes。probe 不帶時間戳，各 switch 的時鐘不需要同步（BMv2 的時間戳在每台 switch 啟動時各自歸零）。
- 跟 HULA 論文的差異：論文的 probe header 是 `dst_tor`(24) + `path_util`(8)；這裡縮成 8-bit leaf ID，另外加了 `version`、`hop_cnt`、`seq`。

## 8. Metadata〔草案，需組員確認〕

| 欄位 | 寬度 | 寫入者 | 說明 |
|---|---|---|---|
| `switch_id` | 8 | `set_config` | |
| `role` | 2 | `set_config` | |
| `lb_mode` | 2 | `set_config` | |
| `metric_mode` | 2 | `set_config` | |
| `flowlet_timeout_us` | 32 | `set_config` | |
| `t_fail_us` | 32 | `set_config` | |
| `util_shift` | 8 | `set_config` | |
| `reserve_bytes` | 32 | `set_config` | |
| `uplink_port_0` / `uplink_port_1` | 9 / 9 | `set_config` | |
| `port_type` | 2 | `set_port_info` | ingress port 的角色 |
| `uplink_idx` | 8 | `set_port_info` | ingress port 是 uplink 時的 index |
| `multipath` | 1 | `set_multipath` | 1 = 要在 uplink 之間選路 |
| `dst_leaf` | 8 | `set_multipath` | |
| `ecmp_base` / `ecmp_count` | 16 / 32 | `set_multipath` | 【T】寬度同 `load_balance` 的 `set_ecmp_select` 參數 |
| `ecmp_select` | 14 | apply block | 【T】名稱和寬度同 `load_balance`，值 = `ecmp_base + uplink_idx` |
| `l4_sport` / `l4_dport` | 16 / 16 | parser | TCP 或 UDP 的 port，其他協定為 0 |
| `flow_hash` | 16 | apply block | flowlet register 的 index |

## 9. Table 與 Action〔草案，需組員確認〕

| Table | Key | Actions | Size | 說明 |
|---|---|---|---|---|
| `MyIngress.switch_config` | 無（keyless） | `set_config`（只當 default action） | 1 | 每台 switch 的身分和模式 |
| `MyIngress.port_info` | `standard_metadata.ingress_port`: exact | `set_port_info`、`NoAction` | 16 | ingress port 的角色 |
| `MyIngress.ipv4_lpm` | `hdr.ipv4.dstAddr`: lpm | `set_direct_nhop`、`set_multipath`、`drop` | 1024 | 預設 `drop` |
| `MyIngress.ecmp_nhop` | `meta.ecmp_select`: exact | `set_nhop`、`drop` | 16 | 【T】名稱同 `load_balance` |
| `MyEgress.send_frame` | `standard_metadata.egress_port`: exact | `rewrite_mac`、`drop` | 256 | 【T】同 `load_balance` |

Action 參數：

| Action | 參數（寬度） | 行為 |
|---|---|---|
| `set_config` | `switch_id`(8) `role`(2) `lb_mode`(2) `metric_mode`(2) `flowlet_timeout_us`(32) `t_fail_us`(32) `util_shift`(8) `reserve_bytes`(32) `uplink_port_0`(9) `uplink_port_1`(9) | 把參數抄進 metadata。spine 的 `uplink_port_*` 填 0 |
| `set_port_info` | `port_type`(2) `uplink_idx`(8) | |
| `set_direct_nhop` | `port`(9) `dmac`(48) | 單一路徑：leaf → 本地 host（`/32`），spine → leaf（`/24`）。設 `egress_spec`、`dstAddr`，`ttl − 1` |
| `set_multipath` | `dst_leaf`(8) `ecmp_base`(16) `ecmp_count`(32) | leaf → 其他 leaf（`/24`）。只寫 metadata，實際選路在 apply block |
| `set_nhop` | `port`(9) `dmac`(48) | 設 `egress_spec`、`dstAddr`，`ttl − 1` |
| `rewrite_mac` | `smac`(48) | 【T】同 `load_balance` |

跟 `load_balance` 的對應和差異：

- `ecmp_group` → 併入 `ipv4_lpm`（因為同一張表還要放直達 route）；`set_ecmp_select` → `set_multipath`，hash 移到 apply block（選路方式要看 `lb_mode`）。
- `set_nhop` **拿掉 `nhop_ipv4` 參數，不改寫 `hdr.ipv4.dstAddr`**。`load_balance` 是 VIP 式的負載平衡會改目的 IP，這裡是路由，改了封包就到不了。
- `ecmp_nhop` 的 size 從 2 放大到 16。

Leaf `s1` 的 runtime 內容（格式【T】同 `exercises/load_balance/s1-runtime.json`，數值是提案）：

```json
{
  "target": "bmv2",
  "p4info": "build/calb.p4.p4info.txtpb",
  "bmv2_json": "build/calb.json",
  "table_entries": [
    { "table": "MyIngress.switch_config", "default_action": true,
      "action_name": "MyIngress.set_config",
      "action_params": { "switch_id": 1, "role": 1, "lb_mode": 0, "metric_mode": 0,
                         "flowlet_timeout_us": 50000, "t_fail_us": 100000,
                         "util_shift": 9, "reserve_bytes": 0,
                         "uplink_port_0": 1, "uplink_port_1": 2 } },
    { "table": "MyIngress.port_info", "match": { "standard_metadata.ingress_port": 1 },
      "action_name": "MyIngress.set_port_info",
      "action_params": { "port_type": 2, "uplink_idx": 0 } },
    { "table": "MyIngress.port_info", "match": { "standard_metadata.ingress_port": 3 },
      "action_name": "MyIngress.set_port_info",
      "action_params": { "port_type": 1, "uplink_idx": 0 } },
    { "table": "MyIngress.ipv4_lpm", "default_action": true,
      "action_name": "MyIngress.drop", "action_params": {} },
    { "table": "MyIngress.ipv4_lpm", "match": { "hdr.ipv4.dstAddr": ["10.0.1.11", 32] },
      "action_name": "MyIngress.set_direct_nhop",
      "action_params": { "port": 3, "dmac": "08:00:00:00:01:11" } },
    { "table": "MyIngress.ipv4_lpm", "match": { "hdr.ipv4.dstAddr": ["10.0.2.0", 24] },
      "action_name": "MyIngress.set_multipath",
      "action_params": { "dst_leaf": 2, "ecmp_base": 0, "ecmp_count": 2 } },
    { "table": "MyIngress.ecmp_nhop", "match": { "meta.ecmp_select": 0 },
      "action_name": "MyIngress.set_nhop",
      "action_params": { "port": 1, "dmac": "08:00:00:00:11:00" } },
    { "table": "MyEgress.send_frame", "match": { "standard_metadata.egress_port": 1 },
      "action_name": "MyEgress.rewrite_mac",
      "action_params": { "smac": "08:00:00:00:01:00" } }
  ],
  "multicast_group_entries": [
    { "multicast_group_id": 1,
      "replicas": [ { "egress_port": 1, "instance": 1 }, { "egress_port": 2, "instance": 1 } ] }
  ]
}
```

（上面只列出每種 entry 各一筆當範例；完整內容由拓樸產生器輸出。）

各 switch 要下的 entry：

| | Leaf `s<L>` | Spine `s1<S>` |
|---|---|---|
| `switch_config` | `role=1`，`uplink_port_0=1`，`uplink_port_1=2` | `role=2`，`uplink_port_*=0` |
| `port_info` | `p1`,`p2` → `PORT_UPLINK`（idx 0, 1）；`p3`,`p4` → `PORT_HOST` | `p1..p4` → `PORT_DOWNLINK` |
| `ipv4_lpm` | 2 筆本地 host `/32` → `set_direct_nhop`；3 筆其他 leaf `/24` → `set_multipath` | 4 筆 leaf `/24` → `set_direct_nhop(port=L, dmac=leaf MAC)` |
| `ecmp_nhop` | `0 → (p1, s11 MAC)`、`1 → (p2, s12 MAC)` | 無 |
| `send_frame` | 4 個 port，`smac` = leaf MAC | 4 個 port，`smac` = spine MAC |
| Multicast group 1 | `p1`, `p2`（所有 uplink） | `p1..p4`（所有 downlink；回到 ingress port 的那份在 egress 丟掉） |

- 【待驗證】`util_shift` 的算法：讓「link 滿載時的 DRE 值 `>> util_shift`」落在 128–255。B = 10 Mbps、τ = 65.5 ms 時滿載 DRE ≈ 81,920 bytes，`util_shift = 9` 得到約 160。由產生器依 B 計算。

## 10. Register〔草案，需組員確認〕

| 名稱 | 元素型別 | 大小 | Index | 誰寫 | 誰讀 | 用途 |
|---|---|---|---|---|---|---|
| `flowlet_time_reg` | `bit<48>` | 65536 | `flow_hash` | ingress | ingress | 這個 flow 上一個封包的時間（µs） |
| `flowlet_uplink_reg` | `bit<8>` | 65536 | `flow_hash` | ingress | ingress | 這個 flowlet 釘住的 uplink index |
| `path_metric_reg` | `bit<8>` | 32 | `dst_leaf × 2 + uplink_idx` | ingress（收到 probe） | ingress | 經由該 uplink 到 `dst_leaf` 的路徑成本 |
| `path_time_reg` | `bit<48>` | 32 | 同上 | ingress（收到 probe） | ingress | 上次收到該路徑 probe 的時間；0 = 從沒收過 |
| `port_util_reg` | `bit<32>` | 16 | port 號 | ingress | ingress | DRE 計數（bytes，會衰減） |
| `port_util_time_reg` | `bit<48>` | 16 | port 號 | ingress | ingress | DRE 上次更新時間 |
| `port_derate_reg` | `bit<8>` | 16 | port 號 | **control plane**（Thrift `register_write`） | ingress | 該 port 容量打幾折的 log2：0 = 全速，1 = 一半，2 = 四分之一。預設 0 |
| `port_qdepth_reg` | `bit<32>` | 16 | port 號 | **egress** | ingress | 該 port 最近一次的 `enq_qdepth`（packets） |

- 前七個宣告在 `MyIngress` 裡，Thrift CLI 看到的名稱預期是 `MyIngress.<name>`。
- 【待驗證】`port_qdepth_reg` 要同時被 egress 和 ingress 存取，必須宣告在兩個 control 之外（top-level）。`p4c-bm2-ss` 是否接受、CLI 裡的名稱長什麼樣，由 T25 確認。不行的話 `metric_mode` 只支援 `METRIC_UTIL`，這個 register 拿掉。
- 所有元素都不超過 64 bits（BMv2 文件：Thrift 只能存取 64 bits 以內的 register 元素）。
- 時間一律用 `standard_metadata.ingress_global_timestamp`（`bit<48>`，µs）。

## 11. Counter〔草案，需組員確認〕

| 名稱 | 型別 | 大小 | Index | 用途 |
|---|---|---|---|---|
| `MyEgress.port_tx_counter` | `packets_and_bytes` | 16 | egress port | 各 port 送出量，算 uplink 不均度 |
| `MyIngress.lb_event_counter` | `packets` | 8 | 事件編號（下表） | 除錯和驗收 |

| Index | 名稱 | 何時加 1 |
|---|---|---|
| 0 | `EV_NEW_FLOWLET` | 判定為新 flowlet（`lb_mode` 1、2） |
| 1 | `EV_ALL_STALE` | HULA-lite 模式下兩條路徑都過期，退回 hash 選路 |
| 2 | `EV_FAILOVER_REPIN` | flowlet 還沒結束，但釘住的路徑過期而重新選路 |
| 3 | `EV_PROBE_RX` | leaf 從 uplink 收到 probe 並更新 register |
| 4 | `EV_PROBE_ORIGIN` | leaf 從 host port 收到 probe 並蓋上 `origin_leaf` |
| 5 | `EV_NO_ROUTE` | `ipv4_lpm` 沒命中而丟棄 |
| 6–7 | 保留 | |

## 12. Controller ↔ data plane 介面〔草案，需組員確認〕

| 動作 | 管道 | 依據 |
|---|---|---|
| 開機時下 table entries、multicast group | `sX-runtime.json` → `utils/p4runtime_lib/simple_controller.py`（P4Runtime） | 【T】支援的 key：`table_entries`、`multicast_group_entries`、`clone_session_entries` |
| 執行中切換 `lb_mode` 等參數 | P4Runtime，對 `switch_config` 的 default action 做 MODIFY（整組參數重送） | 【T】`p4runtime_lib/switch.py` 的 `WriteTableEntry` 對 default action 用 MODIFY |
| 讀 counter | P4Runtime `ReadCounters(counter_id, index)` | 【T】`switch.py` 有這個方法 |
| 讀 / 寫 / 清 register | Thrift：`simple_switch_CLI --thrift-port <port>` 的 `register_read <name> <idx>`、`register_write <name> <idx> <val>`、`register_reset <name>` | 【T】BMv2 文件：simple_switch 沒有實作 P4Runtime 的 register 讀寫 |
| 設 queue | Thrift：`set_queue_depth <pkts> [<port>]`、`set_queue_rate <pps> [<port>]`，開機時用 `cli_input` | 【T】`runtime_CLI.md`、`utils/README.md` |
| 斷 link / 恢復 | 實驗 runner 內呼叫 Mininet API | 【待驗證】T14 |

規則：

- 【提案】一般 table entry 開機後不再修改。`p4runtime_lib/switch.py` 對一般 entry 只有 INSERT 和 DELETE，沒有 MODIFY；需要改的話是先刪再加，中間會有空窗。
- 【提案】Thrift 只用在 register 和 queue，table 一律走 P4Runtime，避免兩邊同時改 table。
- 【提案】不使用 CPU port、PacketIn / PacketOut、digest。（probe 改由 controller 送是退路方案，啟用時要回來更新這一節。）
- 【提案】切換模式時 register 不會自動清空。正式量測的每個 run 都重新啟動整個網路；若啟動太慢，改成 run 之間對上面所有 register 做 `register_reset`。

## 13. Probe sender ↔ data plane〔草案，需組員確認〕

| 項目 | 值 |
|---|---|
| 誰送 | 每個 leaf 的第 1 台 host：`h1`、`h3`、`h5`、`h7` |
| 怎麼送 | host 上的 Python 腳本用 raw socket（`AF_PACKET`）直接送 Ethernet frame，不依賴 scapy |
| 週期 `T_p` | 預設 20 ms；候選 10 / 20 / 50 / 100 ms |
| Frame 內容 | 見第 7 節 |
| Leaf 的處理 | 從 `PORT_HOST` 收到：蓋寫 `origin_leaf = switch_id`、`path_metric = 0`、`hop_cnt = 0`，multicast 到 group 1 |
| Spine 的處理 | `path_metric = max(path_metric, link_cost(ingress_port))`，`hop_cnt + 1`，multicast 到 group 1，egress 丟掉回到 ingress port 的那份 |
| 目的 leaf 的處理 | 從 `PORT_UPLINK` 收到：更新 `path_metric_reg`、`path_time_reg`，然後丟棄。**probe 不會送到 host** |
| 相關參數的關係 | `t_fail_us ≥ 5 × T_p`；τ（65.5 ms）≥ 2 × `T_p`（HULA 論文的建議） |

- 【T】`link_monitor` 的 probe 也是 host 用腳本每秒送一次；但它的 `send.py` 和 `probe_hdrs.py` 是 GPL-2.0-only，**不要複製**，自己重寫。
- 【待驗證】Python 計時在 VM 負載高時的抖動有多大（T15 要量）。抖動接近 `t_fail_us` 就會誤判路徑失效。

## 14. 流量產生器與實驗輸出格式〔草案，需組員確認〕

| 項目 | 值 |
|---|---|
| 集合通訊流量的 TCP server port | 7000 |
| UDP 序號流（量中斷時間）的 dst port | 7100 |
| Source port | 由 `seed` 決定的固定值，範圍 20000–59999。同一個 seed 在不同策略下用同一組 5-tuple，才能成對比較 |
| 連線 | 每對 (src, dst) 一條持久 TCP 連線，跨 iteration 重複使用 |
| 時間 | `CLOCK_MONOTONIC`。Mininet 的 host 共用同一個 kernel，時間可以直接互相比較 |
| Pattern 名稱 | `ring`（`h<i>` → `h<i+1>`）、`perm2`（stride-2 permutation，`h<i>` → `h<i+2>`，編號繞回）、`all2all` |

每個 run 一個目錄 `results/<experiment>/<run_id>/`（只留在本地，要放進 repo 的由組員自己挑）：

- `meta.json`：`run_id`、`experiment`、`policy`、`pattern`、`seed`、頻寬、`T_p`、`flowlet_timeout_us`、`t_fail_us`、`metric_mode`、git commit、工具版本。
- `flows.jsonl`：每筆一個 (flow, iteration)：`iter`、`src`、`dst`、`sport`、`dport`、`bytes`、`t_start`、`t_end`、`retrans`。
- `counters.json`：run 前後各 switch 的 `port_tx_counter` 和 `lb_event_counter`。
- `udp_seq.jsonl`（只有 E4）：每筆一個收到的封包：`flow`、`seq`、`t_rx`。
- `events.jsonl`（只有 E3、E4）：link 事件的時間：`t`、`link`、`action`。

## 15. 目錄結構〔草案，需組員確認〕

```
Makefile                  build / run / stop / clean / test（自己寫，參考 utils/Makefile，不直接 include）
p4src/
  calb.p4                 唯一的 top-level 程式
  include/                headers、parser、各層邏輯
topology/
  gen_topology.py         產生 topology.json、sX-runtime.json、sX-cli.txt、switch 對照檔
  generated/              產生器的輸出（要不要 commit：待確認）
controller/               執行中的控制工具：切模式、讀 counter / register
traffic/                  集合通訊流量產生器、probe sender、UDP 序號流
experiments/              非互動式 runner、E1–E4 的設定、分析與畫圖
tests/                    不需要 sudo 的單元測試（產生器、分析程式）
utils/                    從 p4lang/tutorials 複製（Apache-2.0），保留授權標頭並記錄來源 commit
docs/plans/               這三份規劃文件
results/                  實驗輸出（本地）；報告要用的由組員挑選後放進來
```

- 【T】`utils/Makefile` 的 `RUN_SCRIPT` 寫死成 `../../utils/run_exercise.py`，目錄層級跟 tutorials 不同就不能直接 include，所以自己寫一份 Makefile。
- 【T】`make run` 和 `make stop` 都會用到 `sudo`（`sudo python3 run_exercise.py …`、`sudo mn -c`）。依 AGENTS.md 第 6 節，agent 執行前要先取得使用者同意。
- 【提案】正式量測不用 `make run`（它會進互動式 Mininet CLI，而且 `run_exercise.py` 寫死 `log_console=True` 和 pcap），改用 `experiments/` 的 runner。
- `utils/` 放進 repo 等於新增外部程式碼，依 AGENTS.md 第 5 節要先經組員同意（project-plan.md 待決定事項 D5）。

## 16. 變更流程〔草案，需組員確認〕

1. 這份文件經組員 review 合併之後，各節標題的「草案，需組員確認」改成確認日期。
2. 之後任何修改都要開 PR，描述裡標 `⚠️ 介面變更` 並列出受影響的模組。
3. 【待驗證】的項目由對應的 spike 任務驗證，結果直接回寫到這份文件。
