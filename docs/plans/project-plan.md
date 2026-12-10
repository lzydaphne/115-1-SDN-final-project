# P4 Congestion-Aware Load Balancing for GPU Cluster — 專案規劃

> [!NOTE]
> 狀態：**草稿，待組員 review**。所有數值（頻寬、逾時、驗收門檻）都是還沒實測的初始值，T12 校準之後要回來更新。
> 共用約定在 [interfaces.md](interfaces.md)，任務拆分在 [tasks.md](tasks.md)。
> 文中引用的 tutorials / BMv2 行為都是 2026-12-10 實際讀原始碼和文件得到的（來源列在第 10 節）；沒辦法從原始碼確認的事項標成「假設」或「待驗證」，集中在第 5.2 節。

> [!IMPORTANT]
> **2026-12-10 融合註記**：這份規劃已經和可執行的骨架（lzydaphne）合併。
> - 設計理由、驗收標準（A1–A8）、實驗設計（E1–E4）、風險表仍然以這份為準。
> - 介面（命名、表格、register、檔案格式）改以 [../interfaces.md](../interfaces.md) 為準，草案和骨架的對應見 [interfaces.md](interfaces.md)。
> - 分工和進度改以 [../tasks.md](../tasks.md) 為準（5 人：4 人寫程式和跑實驗、1 人負責報告與 demo；任務編號沿用 T00–T39）。
> - 第 5.2 節有幾個待驗證事項已經實測，結果在第 5.4 節；第 9 節的待決定事項，骨架目前採用的做法列在該節最後。
> - 內文裡的 `s1`/`s11`/`h1`、`lb_mode = 2`、`path_metric_reg` 等名稱沒有逐一改寫，換算方式見 [../tasks.md](../tasks.md) 開頭。

## 1. 目標與驗收標準

### 1.1 問題

GPU cluster 跑 AllReduce / All-to-All 這類集合通訊時，流量是**少量、長時間、同時起跑的 elephant flow**，5-tuple 的 entropy 很低。ECMP 用 hash 選路徑，很容易把多條大流量放到同一條 spine link 上，結果一條 link 壅塞、另一條閒著。集合通訊要等最慢的那條 flow 傳完才能進下一步，所以一次撞流就拖慢整個 iteration。

### 1.2 要做的東西

在 2 spine × 4 leaf × 8 host 的 leaf-spine 拓樸上，用 P4（v1model / BMv2）分四層實作，每一層都能獨立驗證，後一層做不出來時前一層仍然是可以交付的成果：

| 層 | `lb_mode` | 內容 | 基礎 |
|---|---|---|---|
| L1 | 0 | ECMP：hash 5-tuple 選 uplink | tutorials `load_balance` |
| L2 | 1 | Flowlet switching：flow 停頓超過門檻就重新選路 | p4c 範例 `flowlet_switching-bmv2.p4` 的結構 |
| L3 | 2 | HULA-lite：probe 帶回路徑成本，新 flowlet 走成本最低的 uplink | HULA（SOSR 2016）；`link_monitor` 的 probe 和 register 寫法 |
| L4 | 2 | Fast failover：路徑的 probe 過期就不再使用，已釘住的 flowlet 立刻換路 | HULA 的 aging 機制 |

### 1.3 不做的東西

- 不做 RDMA / RoCE、PFC、ECN 標記。流量是 **TCP 模擬**，報告裡要寫清楚。
- 不做三層以上的拓樸，uplink 數固定是 2（選路邏輯是展開寫的）。
- 不追求絕對效能數字。BMv2 是軟體 switch，link 頻寬是實體環境的千分之一以下，只有**同一環境下策略之間的相對比較**有意義。
- 這是把 HULA 的想法在小規模上重做並套到 GPU 流量模型，不是新演算法。

### 1.4 驗收標準（草案）

門檻是依第 3 節的分析推出來的預期值，**不是量測結果**；T12 校準和 E1 跑完之後要重新確認。`T_ideal` 指沒有撞流時的 iteration time（由 E1 量出）。

| 編號 | 項目 | 門檻 | 對應實驗 |
|---|---|---|---|
| A1 | 連通性 | `lb_mode` 0 / 1 / 2 下 `pingall` 都是 0% dropped | — |
| A2 | 重現 ECMP 撞流 | 30 個 seed 的 `perm2` 流量：每個 leaf 的兩條 flow 走同一條 uplink 的比例在 50% ± 15%；有撞流的 run，iteration time ≥ 1.7 × `T_ideal` | E1 |
| A3 | HULA-lite 改善 iteration time | `perm2` 流量：HULA-lite 的 iteration time 中位數 ≤ 1.2 × `T_ideal`，而且比 ECMP 的中位數低 30% 以上；leaf uplink 的 Jain index 平均 ≥ 0.95 | E2 |
| A4 | 不因換路造成嚴重亂序 | 同樣流量下，`lb_mode` 1、2 的 TCP retransmit 數不超過 ECMP 的 2 倍 | E2 |
| A5 | 避開降速的 link | `s11`–`s3` 降到 50% 時，`all2all` 流量下進入 `s3` 的 bytes 經過該 link 的占比：HULA-lite（容量已知）≤ 0.40（ECMP 預期約 0.5，依容量比例的理想值是 1/3）；iteration time ≤ 0.8 × ECMP | E3 |
| A6 | Failover | 斷 link 後，受影響 UDP flow 的中斷時間中位數 ≤ `t_fail_us + 2 × T_p`（預設值下是 140 ms），10 次裡最大值 ≤ 250 ms；本地 link 和遠端 link 都要成立。ECMP 對照組的受影響 flow 在 link 恢復前不會恢復。不斷線的 run 裡 `EV_ALL_STALE` 和 `EV_FAILOVER_REPIN` 都是 0 | E4 |
| A7 | Probe 成本 | probe 流量不超過 link 容量的 1%（`T_p` = 20 ms、B = 10 Mbps 時估計約 0.7%） | E2 |
| A8 | 可重現 | 每個實驗都能用一行指令從乾淨狀態重跑；每個 run 都有 `meta.json` 記錄參數和 git commit | 全部 |

最低可交付範圍（時間不夠時的底線）：A1、A2，加上 L2 在 E2 的結果。

## 2. 拓樸與系統架構

```mermaid
flowchart TB
    subgraph Spine
        S11[s11]
        S12[s12]
    end
    subgraph Leaf
        L1[s1]
        L2[s2]
        L3[s3]
        L4[s4]
    end
    L1 --- S11 & S12
    L2 --- S11 & S12
    L3 --- S11 & S12
    L4 --- S11 & S12
    L1 --- H1[h1] & H2[h2]
    L2 --- H3[h3] & H4[h4]
    L3 --- H5[h5] & H6[h6]
    L4 --- H7[h7] & H8[h8]
```

節點名稱跟原草稿不同（原本是 `leaf1` / `spine1` / `gpu1`）：`utils/run_exercise.py` 靠名稱第一個字元分辨 host 和 switch，所以 host 必須是 `h` 開頭、switch 必須是 `s` 開頭。命名、IP、port 的完整規則在 interfaces.md 第 1–3 節。

| 元件 | 位置 | 做什麼 | 依據 |
|---|---|---|---|
| P4 程式 | `p4src/calb.p4` | 六台 switch 跑同一支程式；leaf / spine 和模式由 `switch_config` 的 default action 參數區分 | `mri` 用 keyless table 的 default action 帶每台 switch 的 `swid` |
| 拓樸產生器 | `topology/` | 依參數輸出 `topology.json`、各 switch 的 runtime JSON 和 CLI 指令檔 | 格式照 `load_balance` / `ecn` 的 JSON |
| 靜態控制 | `utils/`（從 tutorials 複製） | 開機時經 P4Runtime 下 table entries 和 multicast group | `utils/p4runtime_lib/simple_controller.py` |
| 執行期控制 | `controller/` | 切 `lb_mode`、讀 counter（P4Runtime）；讀寫 register、設 queue（Thrift CLI） | BMv2 沒有實作 P4Runtime 的 register 讀寫 |
| Probe sender | `traffic/` | 每個 leaf 的第一台 host 每 `T_p` 送一個 probe | BMv2 沒有文件記載的封包產生機制；`link_monitor` 也是 host 送 probe |
| 流量產生器 | `traffic/` | 模擬集合通訊的同步突發流量，記錄每條 flow 的完成時間 | 見第 3 節 |
| 實驗 runner | `experiments/` | 不進互動式 CLI，建網路 → 跑流量 → 觸發 link 事件 → 收指標 → 關網路 | `run_exercise.py` 的 `ExerciseRunner` 會進 CLI，而且寫死開啟 pcap 和 console log |

資料流向：

1. Host 的 probe sender 送出 probe → leaf 蓋上自己的 ID、multicast 到兩台 spine → spine 把「往來源 leaf 那條 link」的成本併進 probe、multicast 到其他 leaf → 其他 leaf 更新「經由哪台 spine 到哪個 leaf」的成本和時間，然後丟掉 probe。
2. 資料封包進 leaf → 查 `ipv4_lpm`：本地 host 直接送；其他 leaf 則依 `lb_mode` 選 uplink → spine 查 `ipv4_lpm` 送到目的 leaf → 目的 leaf 送到 host。

## 3. 流量模型與預期行為

這一節決定實驗能不能看到效果，所以放在演算法前面。

### 3.1 流量產生器

- 每對 (src, dst) 一條**持久 TCP 連線**，跨 iteration 重複使用；source port 由 seed 決定，所以同一個 seed 在三種策略下的 5-tuple 完全相同，可以成對比較。
- 一個 iteration：所有 host 同時開始送 M bytes → 全部收完 → 停 `think_ms`（模擬運算）→ 下一輪。**iteration time = 最慢那條 flow 的完成時間**，這是主要指標。
- 選項：`start_jitter_ms`（每條 flow 隨機延後起跑）、`chunks` 和 `chunk_gap_ms`（一筆訊息分段送，段與段之間停頓）。
- 初始值：B = 10 Mbps、M = 2.5 MB（`T_ideal` 約 2 秒）、`think_ms` = 500。

### 3.2 為什麼主要用 `perm2` 而不是相鄰的 ring

| Pattern | 跨 leaf 的 flow | 會不會撞 |
|---|---|---|
| `ring`（`h<i>` → `h<i+1>`） | 每個 leaf 只有 1 條往外的 flow（另一條是同 leaf 內） | **不會**。每個 leaf 一條 flow、兩條 uplink，ECMP 怎麼選都不會壅塞。拿它當實驗看不出任何差異 |
| `perm2`（`h<i>` → `h<i+2>`） | 每個 leaf 有 2 條往外的 flow，目的地是同一個 leaf | 每個 leaf 各自有 1/2 的機率兩條選到同一條 uplink |
| `all2all` | 每個 leaf 有 12 條往外的 flow | 會，但 flow 多、分布比較平均；而且每台 host 的 7 條 flow 共用 host link，瓶頸主要在 host link |

`perm2` 等於「ring AllReduce 的 rank 被排到不同 leaf 上」的情況，是刻意挑的壓力情境；報告裡要同時說明相鄰排列的 ring 是不受影響的情況。

`perm2` 下 ECMP 的預期（假設 hash 結果等同隨機）：

- 四個 leaf 各自獨立，每個撞流機率 1/2，所以**至少一個 leaf 撞流的機率是 1 − (1/2)^4 = 93.75%**。
- 撞流的兩條 flow 各拿到 B/2，完成時間約 2 × `T_ideal`；iteration time 取最慢的，所以大約 94% 的 run 會接近 2 × `T_ideal`。
- A2 和 A3 的門檻就是從這裡來的。

`all2all` 的預期：ECMP 本來就比較平衡，HULA-lite 的改善應該不大。它是對照組，用來確認 HULA-lite 在高 entropy 流量下不會更差，不是用來展示優勢的。

### 3.3 兩個會直接影響結果的特性

1. **Bulk TCP 幾乎沒有 flowlet 間隔。** 一條一直送的 TCP 連線，封包間隔遠小於 flowlet 逾時，所以整個 iteration 都釘在同一條路徑上。換路的機會只出現在 iteration 之間（`think_ms`）和分段之間（`chunk_gap_ms`）。這代表 L2、L3 的效果來自「每個 iteration 重新選一次路」，而不是傳輸中途調整。`think_ms` 和 `chunk_gap_ms` 都必須大於 `flowlet_timeout_us`。
2. **同步起跑時，選路當下所有 link 都是空的。** 每個 iteration 開始時，上一輪的負載已經衰減掉，兩條 uplink 的成本都是 0。如果只看 probe 帶回來的成本，兩條 flow 會看到一樣的數字而平手，結果跟 ECMP 一樣是一半機率撞流。第 4.3 節用「ingress 當下就更新本地成本」來處理這件事；這是整個設計裡最需要實測確認的一點（風險 R4）。

## 4. 演算法設計

以下是 pseudo-code 層級的設計，名稱和寬度以 interfaces.md 為準。P4 沒有迴圈，「對每條 uplink」的地方實作時要展開成兩份。

### 4.1 L1：ECMP

從 `load_balance` 的 solution 改，三個差異：

1. `load_balance` 的 `set_nhop` 會把 `hdr.ipv4.dstAddr` 改成後端 IP（它是 VIP 式的負載平衡）。**這裡是路由，不能改目的 IP**，所以拿掉 `nhop_ipv4` 參數。
2. `load_balance` 只 parse TCP。這裡加上 UDP，把兩者的 port 抄到 `meta.l4_sport` / `meta.l4_dport` 再做 hash。
3. `ecmp_group` 併入 `ipv4_lpm`（同一張表要放直達 route 和多路徑 route），hash 從 action 移到 apply block（因為選路方式要看 `lb_mode`）。

Ingress 的骨架（三種模式共用）：

```p4
switch_config.apply();                 // 設定 meta.switch_id / role / lb_mode / 各種參數
port_info.apply();                     // 設定 meta.port_type / uplink_idx

if (hdr.probe.isValid()) {
    // 見 4.3 的 probe 處理
} else if (hdr.ipv4.isValid() && hdr.ipv4.ttl > 0) {
    if (ipv4_lpm.apply().hit) {        // set_direct_nhop 或 set_multipath
        if (meta.multipath == 1) {
            bit<8> u;                  // 選到的 uplink index
            hash(u_ecmp, HashAlgorithm.crc16, (bit<16>)0,
                 { hdr.ipv4.srcAddr, hdr.ipv4.dstAddr, hdr.ipv4.protocol,
                   meta.l4_sport, meta.l4_dport },
                 meta.ecmp_count);
            if (meta.lb_mode == LB_ECMP) { u = u_ecmp; }
            else                         { /* 4.2、4.3、4.4 */ }
            meta.ecmp_select = (bit<14>)(meta.ecmp_base + (bit<16>)u);
            ecmp_nhop.apply();         // set_nhop(port, dmac)
        }
        dre_update(standard_metadata.egress_spec, standard_metadata.packet_length);   // 4.3
    } else {
        lb_event_counter.count(EV_NO_ROUTE);
    }
}
```

Egress：

```p4
if (hdr.probe.isValid() && standard_metadata.egress_port == standard_metadata.ingress_port) {
    mark_to_drop(standard_metadata);   // multicast 回到來源 port 的那份，做法同 tutorials 的 multicast exercise
} else {
    port_qdepth_reg.write(egress_port, enq_qdepth);   // 只有 T25 驗證可行才保留
    port_tx_counter.count(egress_port);
    send_frame.apply();                // rewrite_mac(smac)，同 load_balance
}
```

Spine 沒有多路徑：往每個 leaf 只有一條 link，`ipv4_lpm` 全部是 `set_direct_nhop`。

### 4.2 L2：Flowlet switching

Register：`flowlet_time_reg`（`bit<48>` × 65536）、`flowlet_uplink_reg`（`bit<8>` × 65536）。

```p4
hash(meta.flow_hash, HashAlgorithm.crc16, (bit<16>)0, { 5-tuple }, 32w65536);
flowlet_time_reg.read(last, meta.flow_hash);
flowlet_uplink_reg.read(u_old, meta.flow_hash);
now = standard_metadata.ingress_global_timestamp;
new_flowlet = (now - last > meta.flowlet_timeout_us);
flowlet_time_reg.write(meta.flow_hash, now);

if (new_flowlet) {
    lb_event_counter.count(EV_NEW_FLOWLET);
    // lb_mode == LB_FLOWLET：把時間戳加進 hash，等同每個 flowlet 隨機選一次
    hash(u, HashAlgorithm.crc32, (bit<16>)0, { 5-tuple, now }, meta.ecmp_count);
    // lb_mode == LB_HULA：改用 4.3 的選路
    flowlet_uplink_reg.write(meta.flow_hash, u);
} else {
    u = u_old;
}
```

設計上要注意的事：

- 寫法照 `link_monitor`：register 的讀寫和 `if` 直接放在 apply block。p4c 的 flowlet 範例把它包在 `@atomic` 裡，但 BMv2 文件說 simple_switch 會忽略 `@atomic`。
- `flowlet_timeout_us` 初始值 50 ms（p4c 範例也是 50 ms；HULA 論文用 100 µs，但那是資料中心的時間尺度）。它必須大於兩條路徑的延遲差，否則換路會造成亂序。這裡延遲差的上限大約是一個 queue 排滿的時間：64 個封包、10 Mbps 約 77 ms，**比 50 ms 大**。主要流量的停頓（`think_ms` = 500）遠大於這兩個數字所以沒問題，但 `chunk_gap_ms` 要設在 100 ms 以上，或者把 queue depth 調小。E2 會掃 10 / 50 / 200 ms。
- 兩條 flow 的 hash 撞到同一格時會共用同一個選路結果，也會互相讓對方的 flowlet 不結束。flow 數最多約 112（56 對 × 兩個方向），65536 格裡至少有一對相撞的機率約 9%。影響是偶爾有兩條 flow 被綁在一起；不處理，但報告要提。
- L2 的 `lb_mode = 1` 不看任何壅塞資訊，只是「每個 flowlet 重新擲一次骰子」。在 `perm2` 下預期每個 iteration 仍有一半機率撞流，只是不會整個 run 都卡在同一個壞結果。它的角色是把「flowlet 的效果」和「壅塞感知的效果」分開。

### 4.3 L3：HULA-lite

#### Link cost

每個 port 一個 0–255 的成本，代表「從這個 port 送出去」有多擠。

**利用率（主要訊號）** 用 HULA 的 DRE 估計式 `U = D + U × (1 − Δt/τ)`，τ 取 2 的次方來避免除法：

```p4
// 對 port p 先衰減、再加上這個封包的 bytes（probe 讀取時 add = 0）
action dre_update(p, add) {
    port_util_reg.read(U, p);
    port_util_time_reg.read(t0, p);
    dt = now - t0;
    if (dt >= (1 << TAU_SHIFT)) { U = 0; }
    else                        { U = U - ((U * dt) >> TAU_SHIFT); }   // 中間值用 bit<48>
    U = U + add;
    port_util_reg.write(p, U);
    port_util_time_reg.write(p, now);
}
// 8-bit 正規化：util8 = min(255, (U << port_derate_reg[p]) >> meta.util_shift)
```

- 更新放在 **ingress**（決定 egress port 之後），不是 egress。好處有兩個：選路要讀的 register 都在 ingress，不需要跨 pipeline 共用；量到的是「想送出去的量」，link 過載時會超過 100%，比實際送出的量更能反映壅塞。
- `util_shift` 由控制面依 B 算好，讓滿載大約落在 160；`port_derate_reg` 讓控制面宣告某個 port 的容量只有一半或四分之一（E3 的「容量已知」組）。只支援 2 的次方的比例，所以 E3 的降速幅度選 50% 和 25%。
- 讀取時也要先衰減再讀，否則流量停了之後 register 會停在舊的高值。
- 如果 `p4c-bm2-ss` 不接受變數相乘（I7），替代寫法是：距離上次衰減超過一個固定視窗就把 U 右移一位（減半），超過八個視窗直接歸零。

**Queue depth（附加訊號，要 T25 驗證可行才啟用）**：egress 把 `enq_qdepth` 寫進 `port_qdepth_reg[egress_port]`，ingress 讀出來左移 `QDEPTH_SHIFT` 位後飽和加到 util8 上。

- BMv2 的 `enq_qdepth` 只能在 egress 讀，而且單位是**封包數**不是 bytes。
- 只用 qdepth 不夠：一條沒把 link 塞滿的 flow 不會產生 queue，這時「有一條 flow 的 link」和「完全空的 link」看起來一樣。所以利用率是主要訊號。原草稿建議「先用 queue depth」，這裡改掉了（待決定事項 D2）。
- qdepth 的用處在「容量未知的降速」：降速的 link 利用率算出來偏低，但 queue 會一直滿。這一點要等 I1（queue 到底堆在哪裡）確認才知道成不成立。

`link_cost(p) = min(255, util8(p) + q8(p))`；`metric_mode = METRIC_UTIL` 時 `q8 = 0`。

#### Probe

格式在 interfaces.md 第 7 節（8 bytes：`version`、`origin_leaf`、`path_metric`、`hop_cnt`、`seq`）。

```p4
if (meta.role == ROLE_LEAF && meta.port_type == PORT_HOST) {            // 起點
    hdr.probe.origin_leaf = meta.switch_id;
    hdr.probe.path_metric = 0;
    hdr.probe.hop_cnt     = 0;
    standard_metadata.mcast_grp = MCAST_PROBE;      // leaf 的 group 1 = 兩條 uplink
    lb_event_counter.count(EV_PROBE_ORIGIN);
} else if (meta.role == ROLE_SPINE) {
    cost = link_cost(standard_metadata.ingress_port);
    hdr.probe.path_metric = max(hdr.probe.path_metric, cost);
    hdr.probe.hop_cnt     = hdr.probe.hop_cnt + 1;
    standard_metadata.mcast_grp = MCAST_PROBE;      // spine 的 group 1 = 四個 downlink，egress 剪掉來源 port
} else if (meta.role == ROLE_LEAF && meta.port_type == PORT_UPLINK) {   // 終點
    idx = hdr.probe.origin_leaf * MAX_UPLINKS + meta.uplink_idx;
    path_metric_reg.write(idx, hdr.probe.path_metric);
    path_time_reg.write(idx, now);
    lb_event_counter.count(EV_PROBE_RX);
    mark_to_drop(standard_metadata);                // probe 不送到 host
}
```

方向要看清楚：probe 從 leaf D 出發往外走，資料是反方向走向 D。Spine 從 port p 收到 D 的 probe，代表資料要去 D 時會**從 port p 送出去**，所以併進 probe 的是 `link_cost(ingress_port)`，也就是 spine → D 那條 link 的成本。Leaf 自己到 spine 的那一段不放進 probe，選路時直接讀本地的最新值。

#### 選路

只在新 flowlet（或 4.4 的重新選路）時執行：

```p4
// 對 u = 0, 1 各做一次（實作時展開）
idx       = meta.dst_leaf * MAX_UPLINKS + u;
path_metric_reg.read(pm[u], idx);
path_time_reg.read(pt[u], idx);
alive[u]  = (pt[u] != 0) && (now - pt[u] <= meta.t_fail_us);
local[u]  = link_cost(uplink_port[u]);              // 先衰減再讀（同時取得衰減後的 32-bit rawU[u]）
eff[u]    = max(pm[u], local[u]);

if      (!alive[0] && !alive[1]) { u = u_ecmp; lb_event_counter.count(EV_ALL_STALE); }
else if (!alive[1])              { u = 0; }
else if (!alive[0])              { u = 1; }
else if (eff[0] < eff[1])        { u = 0; }
else if (eff[1] < eff[0])        { u = 1; }
else if (rawU[0] < rawU[1])      { u = 0; }         // 8-bit 平手時比 32-bit 的原始 DRE 值
else if (rawU[1] < rawU[0])      { u = 1; }
else                             { u = u_ecmp; }

// 選完之後：ecmp_nhop 設定 egress_spec，接著 dre_update(egress_spec, packet_length)
// reserve_bytes > 0 時，新 flowlet 另外在選到的 port 上多加 reserve_bytes（選做，T28）
```

處理 3.3 第 2 點（同步起跑平手）的方式：DRE 在 ingress 更新，所以第一條 flow 的第一個封包一經過，該 uplink 的原始 DRE 值就大於 0。BMv2 一次處理一個封包，第二條 flow 的第一個封包來的時候會看到這個差異，平手判斷就會把它導到另一條。這個推論依賴 BMv2 的封包處理順序（I3），**必須由 T26 的「本地避讓」測試確認**；不成立時用 `reserve_bytes` 或 `start_jitter_ms` 補救。

#### 跟 HULA 原版的差異（報告要列出來）

| 項目 | HULA（SOSR 2016） | HULA-lite（本專案） | 原因 |
|---|---|---|---|
| Probe 來源 | ToR 自己產生（論文也提到可由接在 ToR 的 server 送） | Host 上的腳本送，leaf 蓋寫欄位 | BMv2 沒有文件記載的封包產生機制 |
| Probe 週期 / flowlet 逾時 | 200 µs / 100 µs | 20 ms / 50 ms（初始值） | BMv2 和 Python 計時的精度；頻寬低了幾個數量級 |
| 每個目的地記什麼 | 只記最佳下一跳和它的利用率 | 記每條 uplink 的成本和時間（2 條） | 只有兩條 uplink，全記的成本很低，而且 failover 要逐條判斷 |
| 選路時的本地資訊 | 用 probe 更新時的值 | 另外讀本地 uplink 當下的成本 | 處理同步起跑時的平手 |
| 成本 | Link 利用率（論文提到可以換成 queue occupancy） | 利用率，可選擇加上 qdepth | 見上文 |
| 拓樸 | 多層，每一跳各自決策 | 兩層，只有 leaf 做決策 | 範圍 |
| 評估 | ns-2 模擬 | BMv2 + Mininet | — |

### 4.4 L4：Fast failover

不另外加機制，直接用 `path_time_reg`：超過 `t_fail_us` 沒收到 probe 的路徑視為失效。新 flowlet 不會選它（4.3 的 `alive`）；已經釘在它上面的 flowlet 不等 flowlet 結束，立刻重選：

```p4
if (meta.lb_mode == LB_HULA && !new_flowlet) {
    path_time_reg.read(pt_old, meta.dst_leaf * MAX_UPLINKS + u_old);
    if (pt_old == 0 || now - pt_old > meta.t_fail_us) {
        repin = 1;
        lb_event_counter.count(EV_FAILOVER_REPIN);
    }
}
if (new_flowlet || repin == 1) { /* 4.3 的選路，寫回 flowlet_uplink_reg */ }
```

- **本地 uplink 斷掉**（例如 `s1`–`s11`）：`s1` 從那個 uplink 收不到任何 probe，所有目的地經由 `s11` 的路徑一起過期。同時 `s1` 的 probe 也到不了 `s11`，其他 leaf 上「經由 `s11` 到 `s1`」的路徑也會過期。
- **遠端 link 斷掉**（例如 `s11`–`s3`）：`s3` 的 probe 到不了 `s11`，所以其他 leaf 上只有「經由 `s11` 到 `s3`」這一條過期，經由 `s11` 到其他 leaf 的路徑不受影響。
- 中斷時間的預期：最後一個 probe 在斷線前到達，所以從斷線到判定失效介於 `t_fail_us − T_p` 和 `t_fail_us` 之間。預設值下是 80–100 ms，A6 的門檻另外留了 `2 × T_p` 的餘裕。
- `t_fail_us` 初始值 100 ms（5 × `T_p`）。設太小會把 probe 的抖動誤判成斷線，A6 用不斷線時的事件計數來檢查。
- 兩條路徑都過期時退回 hash 選路並計數，不丟封包。這也涵蓋 probe sender 掛掉的情況：系統會退化成 ECMP，不會斷線。
- 為什麼不用 table 的 idle timeout：BMv2 的逾時掃描是每秒一次，太粗。
- ECMP（`lb_mode = 0`）沒有任何 failover，是 E4 的對照組。選做的 T16 提供「controller 發現後改 table」的第二個對照。

### 4.5 參數總表

| 參數 | 初始值 | 候選 / 掃描 | 限制 |
|---|---|---|---|
| Link 頻寬 B | 10 Mbps | 2 / 5 / 10 / 20 | T12 定案；Mininet `TCLink` 上限 1000 |
| Queue depth | 64 packets | T12 調整 | — |
| 訊息大小 M | 2.5 MB | 讓 `T_ideal` 約 2 秒 | — |
| `think_ms` | 500 | — | > `flowlet_timeout_us`，而且 ≥ 5τ 讓 DRE 衰減乾淨 |
| `chunk_gap_ms` | 100 | — | > `flowlet_timeout_us`，而且 > queue 排滿的時間 |
| `flowlet_timeout_us` | 50,000 | 10,000 / 50,000 / 200,000 | 見 4.2 |
| Probe 週期 `T_p` | 20 ms | 10 / 20 / 50 / 100 | 受 Python 計時抖動限制（T15） |
| DRE 時間常數 τ | 65.5 ms（`TAU_SHIFT` = 16） | 編譯時常數 | ≥ 2 × `T_p`（HULA 的建議） |
| `t_fail_us` | 100,000 | 60,000 / 100,000 / 200,000 | ≥ 5 × `T_p` |
| `util_shift` | 9（B = 10 時） | 由產生器計算 | 滿載落在 128–255 |
| `reserve_bytes` | 0（關閉） | T28 | — |

## 5. BMv2 與模擬上的限制

### 5.1 已從原始碼或文件確認的事項

| # | 事實 | 來源 | 對設計的影響 |
|---|---|---|---|
| V1 | `enq_qdepth` / `deq_qdepth` 的單位是封包數；queueing metadata 只能在 egress 讀，而且唯讀 | BMv2 `docs/simple_switch.md` | qdepth 要進 ingress 的選路只能透過 register 轉一手（I2）；不能直接換算成 bytes |
| V2 | 時間戳單位是 µs，每台 switch 啟動時各自歸零 | 同上 | 不跨 switch 比較時間；probe 不帶時間戳 |
| V3 | simple_switch 的文件裡沒有封包產生器或計時器機制 | 同上 | Probe 由 host 送 |
| V4 | simple_switch 沒有實作 P4Runtime 的 register 讀寫；Thrift 只能存取 64 bits 以內的元素 | 同上 | Register 走 Thrift CLI；所有 register 元素 ≤ 64 bits |
| V5 | `@atomic` 被忽略；只保證單一 action 內存取的 register 會一起上鎖 | 同上 | Apply block 裡跨多個 register 的讀改寫不是 atomic（影響見 I3） |
| V6 | Table 逾時掃描每秒一次 | 同上 | Failover 不能靠 idle timeout |
| V7 | 同一張 table 在一次 ingress 或 egress 裡不能 apply 兩次 | 同上 | 「對每條 uplink 查一次」要用 register 或 action 參數，不能重複查表 |
| V8 | `set_queue_rate` 單位是 packets per second，`set_queue_depth` 是 packets；只有 Thrift CLI 能設 | BMv2 `docs/runtime_CLI.md` | 用它限速的話，ACK 和 probe 跟資料封包占一樣的額度 |
| V9 | 官方效能數字約 1 Gbps，條件是最佳化編譯、關閉 logging、單台 switch | BMv2 `docs/performance.md` | 我們的環境一定更低，頻寬要壓到 Mbps 等級並實測（I5） |
| V10 | `run_exercise.py` 用名稱第一個字元判斷節點種類；`ExerciseRunner` 寫死 `log_console=True` 和 pcap，最後進互動式 CLI | tutorials `utils/run_exercise.py` | 命名受限；正式量測要自己寫 runner |
| V11 | Link 格式是 `[node1, node2, latency, bandwidth]`，bandwidth 單位 Mb/s；底層 `TCLink` 用 HTB、兩端都整形、上限 1000 Mbit | tutorials `utils/README.md`、`run_exercise.py`；Mininet `mininet/link.py` | 可以對單一 link 降速（E3） |
| V12 | `p4runtime_lib/switch.py` 沒有 register API；一般 entry 只有 INSERT / DELETE，MODIFY 只用在 default action | tutorials `utils/p4runtime_lib/switch.py` | 模式切換放在 default action；一般 entry 開機後不改 |
| V13 | `utils/` 下讀過的檔案是 Apache-2.0；各 exercise 的 `send.py`、`receive.py`、`probe_hdrs.py` 是 GPL-2.0-only | 各檔案的 SPDX 標頭 | `utils/` 可以複製（保留標頭）；host 腳本自己寫，不複製 |
| V14 | `load_balance` 的 `set_nhop` 會改寫目的 IP；`ecmp_nhop` 的 size 是 2；只 parse TCP | tutorials `exercises/load_balance/solution/load_balance.p4` | 見 4.1 的三個差異 |
| V15 | `ecn` 的做法：egress 裡 `enq_qdepth >= ECN_THRESHOLD`（10）就標記；拓樸裡瓶頸 link 是 `["s1-p3", "s2-p3", "0", 0.5]` | tutorials `exercises/ecn/` | 表示 `TCLink` 限速下 `enq_qdepth` 至少在那個設定裡會上升，但原因沒有確認（I1） |

### 5.2 還沒確認的事項（假設 / 待驗證）

| # | 問題 | 目前的假設 | 由誰驗證 | 不成立時 |
|---|---|---|---|---|
| I1 | 用 `TCLink` 限速時，queue 堆在 Linux qdisc 還是 BMv2 的 egress queue？ | 不確定。V15 顯示 `enq_qdepth` 會上升，但機制不明 | T12 | 不用 qdepth 訊號，或改用 `set_queue_rate` 並接受 V8 的失真 |
| I2 | Register 宣告在 control 之外、同時給 ingress 和 egress 用，`p4c-bm2-ss` 接不接受？ | 不確定，沒查到明確的答案 | T25 | `metric_mode` 只留利用率；E3 少一組 |
| I3 | simple_switch 的 ingress 是不是單一 thread、依序處理封包？ | 假設是（4.3 的平手處理依賴這一點） | T12、T26 | 平手處理改靠 `reserve_bytes` 或 `start_jitter_ms`；flowlet register 可能有少量 race，接受並在報告說明 |
| I4 | BMv2 預設的 queue depth 是多少？ | 沒查到文件，所以一律明確設定 | T12 | — |
| I5 | 組員的環境裡 BMv2 實際能跑多快？ | B = 10 Mbps 夠低 | T12 | 降低 B；必要時縮小拓樸（第 8 節 R1） |
| I6 | 六台 switch 的 `device_id` / gRPC / Thrift port 是不是依 `s1, s2, s3, s4, s11, s12` 的順序分配？ | 假設是自然排序 | T10 | 修正 interfaces.md 第 5 節的表；工具本來就從對照檔讀 |
| I7 | `p4c-bm2-ss` 接不接受兩個變數相乘、飽和加法？ | 假設接受 | T24 | 用 4.3 提到的移位式衰減和手動 clamp |
| I8 | Mininet 斷 link 的 API 行為，以及 switch 介面名稱是不是 `s1-eth1` 這種格式？ | 假設是 | T14、T12 | 改用其他方式讓介面失效；量測改用 P4 counter |
| I9 | Host 上 Python 計時的抖動，在 8 條 flow 滿載時有多大？ | 假設 p99 < 30 ms | T15 | 調大 `T_p` 和 `t_fail_us`；或改由 controller 送 probe（D8） |
| I10 | 組員的環境有沒有 `iperf3`，tutorials VM 是哪個版本？ | 未知 | T01 | 用 `iperf`（`ecn` 的 README 用的就是它）或自己的流量產生器 |

### 5.3 模擬本身的限制（報告的「限制」一節要寫）

- **TCP 不是 RDMA / RoCE。** 真實 GPU cluster 的壅塞控制、封包遺失的代價、亂序的影響都不一樣。這裡能說明的是「路徑選擇造成的負載不均」，不是整體訓練效能。
- **頻寬和時間尺度差了幾個數量級。** 10 Mbps 對 100 Gbps 以上；probe 週期 20 ms 對 HULA 的 200 µs。中斷時間這類數字不能直接搬到實體環境。
- **所有東西共用一台機器的 CPU。** 六台 BMv2、八台 host 的流量產生器和 probe sender 互相搶 CPU，結果會有雜訊，所以每組至少 10 次並報告中位數和四分位距。
- **拓樸很小。** 兩條 uplink 時「選比較空的那條」就夠了；規模變大之後 HULA 才有的問題（probe 數量、每一跳各自決策）這裡看不到。
- **流量模型是簡化的。** 同步起跑、固定大小、固定配對；沒有模擬多個 job 混跑。

### 5.4 骨架實測結果（2026-12-10，Docker：p4lang/behavioral-model + p4c 官方 image）

| # | 結果 | 對設計的影響 |
|---|---|---|
| I1 | 用 `set_queue_rate` 限速時，queue 堆在 bmv2 的 egress queue，`deq_qdepth` 在壅塞時會上升。`TCLink` 的情況沒有測 | 骨架採用 `set_queue_rate`（R11 的代價見下面） |
| I2 | **可行。** register 宣告在 control 之外，egress 寫（`port_util`）、ingress 讀（probe 處理），`p4c-bm2-ss` 只有 unused warning，執行結果正常 | T25 完成；qdepth 可以保留當附加訊號 |
| I8 | **不能用 Mininet 的 link down（`configLinkStatus` / ifdown）。** 有流量時，bmv2 對已經 down 的 interface 送封包，兩端整台 switch 都會卡住，不相關的流量也一起斷（另一對 leaf 之間的 iperf 連不上）。改用 `tc netem loss 100%`，不相關的流量完全不受影響（21.7 → 21.6 Mbps）；Mininet switch 的 interface 名稱是 `<node>-eth<port>` | 斷線一律用 netem（`experiments/run_experiment.py`）。interface 仍是 up，T14 那條「`tx_bytes` 不再增加」的完成定義要改，control-plane failover 也不能靠 operstate 偵測 |
| R11 | **pps 額度確實會被 probe 吃掉。** probe 間隔 10 ms、4 個 leaf 時，每條 spine→leaf link 多收 300 pps，把 500 pps 的慢 link 塞滿，pingall 掉 10.7%；改成 50 ms（60 pps）之後是 0% | 骨架預設 probe 間隔 50 ms、`PATH_TIMEOUT_US` = 200 ms；A7 的 probe 成本要用 pps 計算 |
| D8 | controller 用 PacketOut（CPU port 255）注入 probe 可行，四個 leaf 都收得到另外三個 leaf 經兩台 spine 回報的路徑資料 | 不需要 host 上的 probe sender（T15 改由 `controller/probe.py` 完成） |
| — | ECMP 無 failover 時斷掉 leaf1–spine1：all-to-all 56 條 flow 只完成 40 條，剩下 16 條是 hash 到斷掉 link 上的 | E4 的 ECMP 對照組行為符合預期 |
| — | `perm2`（2.5 MB、4 個 iteration、1000 pps fabric）每個 iteration 約 7 秒，比第 3.2 節的估計（1.7–3.4 秒）慢很多 | T12 要找原因，再定 B、M、queue depth |

## 6. 里程碑

以週為單位。**繳交日和功能凍結日還不知道（D3）**，下面的日期只是假設 W1 從 2026-12-14（一）開始的對照，確定之後要改。

| 週 | 假設日期 | 里程碑 | 任務 | 完成的判斷 |
|---|---|---|---|---|
| W1 | 12-14 – 12-20 | **M0 環境與約定** | T00, T01, T02, T03；T30 開始 | 第 9 節全部有決定；AGENTS.md 第 0 節填好；每人回報 T01；`make build` 會過 |
| W2 | 12-21 – 12-27 | **M1 最小垂直切片**：leaf-spine + ECMP + 量測 | T10, T11, T12, T20, T21, T30, T33 | A1 通過；`calibration.md` 有實測數字並定出 B；能自動跑一個 `perm2` 的 run 並產生 `flows.jsonl` |
| W3 | 12-28 – 01-03 | **M2a Flowlet + probe 管線**；E1 | T13, T15, T22, T23, T24, T25, T32, T34 | A2 通過（E1）；T22、T23、T24 各自的完成定義通過；I2 有結論 |
| W4 | 01-04 – 01-10 | **M2b HULA-lite + M3 failover**；E2、E3 | T14, T26, T27, T31, T35, T36 | T26 的本地避讓和遠端避讓測試通過；A3、A4、A5、A7 有結果（通過或寫明原因） |
| W5 | 01-11 – 01-17 | **M4 功能凍結、E4、報告、Demo** | T37, T38, T39 | A6 有結果；報告的每張圖可重新產生；demo 演練過一次 |

檢查點：

- **W2 結束**：T12 的結果如果顯示 B 要大幅調整或 qdepth 不能用，當週就更新第 4.5 節和 interfaces.md，不要拖到 W3。
- **W4 中**：T26 還沒通過的話，啟動第 8 節 R9 的範圍縮減。
- 功能凍結之後只修 bug 和補實驗，不加功能。

## 7. 實驗設計

共通設定：

- 每個 run 都從乾淨狀態開始（重新啟動網路），結束後確認沒有殘留介面。
- 同一個 seed 在不同策略下用同一組 5-tuple（成對比較）。
- 每個 run 的第一個 iteration 當暖機，不列入統計。
- 報告中位數和四分位距，不只報平均。樣本數不夠算 p99（`perm2` 主矩陣每組約 720 條 flow），所以 FCT 報 p50 和 p95。
- 指標定義：
  - **Iteration time**：該 iteration 最慢 flow 的完成時間，除以 `T_ideal` 正規化。
  - **Jain index**：每個 leaf 兩條 uplink 在 run 期間送出的 bytes，`(x1 + x2)² / (2 × (x1² + x2²))`；完全平均是 1，全擠一條是 0.5。
  - **Degraded link 占比**：進入目的 leaf 的 bytes 當中，經過降速 link 的比例（讀兩台 spine 對應 port 的 `port_tx_counter`）。
  - **中斷時間**：UDP 序號流相鄰兩個收到的封包之間最大的時間差。

| | E1：ECMP hash collision | E2：三種策略 | E3：非對稱 | E4：Link failure |
|---|---|---|---|---|
| **要回答的問題** | 問題存不存在、有多嚴重 | Flowlet 和壅塞感知各自帶來多少改善 | 遠端 link 變慢時，probe 帶回的成本有沒有用 | 斷線後多久恢復 |
| **固定** | `lb_mode` = 0、`perm2`、每個 run 3 個 iteration | B、M、`think_ms`、每個 run 10 個 iteration | `all2all`（每條 flow 送 M/7）、降速的 link 是 `s11`–`s3`、每個 run 10 個 iteration | 8 條 UDP 序號流（500 pps）加 1 條分段的 TCP；第 5 秒斷線、第 15 秒恢復、第 20 秒結束 |
| **自變數** | Seed | 策略 {ECMP, flowlet, HULA-lite} × pattern {`perm2`, `all2all`} | 降速幅度 {50%, 25%} × 策略 {ECMP, HULA-lite 容量已知, HULA-lite 容量未知只用利用率, HULA-lite 容量未知加 qdepth} | 位置 {本地 `s1`–`s11`（流量 `h1` → `h3`）, 遠端 `s11`–`s3`（流量 `h1` → `h5`）} × 策略 {ECMP, HULA-lite 且 `t_fail_us` ∈ 60 / 100 / 200 ms} |
| **重複** | 30 個 seed | 每組 10 個 seed，共 60 個 run | 每組 10 個 seed，共 80 個 run；100% 的基準直接用 E2 的 `all2all` | 每組 10 次，共 80 個 run |
| **主要指標** | 每個 leaf 的撞流比例；iteration time 分布 | Iteration time | Degraded link 占比；iteration time | 每條受影響 flow 的中斷時間 |
| **次要指標** | Jain index；定出 `T_ideal` | FCT p50 / p95、Jain index、TCP retransmit、probe 占用的頻寬 | 進入 `s3` 的總 goodput | 遺失封包數；TCP goodput 的時間序列（100 ms 一格）和回到斷線前 90% 的時間；不斷線時的誤判事件數 |
| **驗收** | A2 | A3、A4、A7 | A5 | A6 |
| **估計時間** | 約 20 分鐘 | 約 1.5 小時 | 約 2 小時 | 約 1 小時 |

E2 的次要掃描（主矩陣跑完才做；只跑 `perm2` + HULA-lite，每個設定 5 個 seed）：

- `flowlet_timeout_us` ∈ {10, 50, 200} ms
- `T_p` ∈ {10, 20, 50, 100} ms。τ 是編譯時常數而且要 ≥ 2 × `T_p`，所以 50 和 100 ms 這兩點要把 `TAU_SHIFT` 改成 17、18 重新編譯，`util_shift` 和 `t_fail_us` 也要跟著調；嫌麻煩就只掃 10 和 20
- `start_jitter_ms` ∈ {0, 50}：完全同步起跑和稍微錯開，直接檢驗 3.3 第 2 點
- `reserve_bytes` 開 / 關（做了 T28 才有）

各實驗的預期和要留意的地方（都是假設，跑完要對照）：

- **E1**：撞流比例接近 50%。如果明顯偏離，先檢查 source port 的產生方式和 crc16 取低位元的交互作用，不要直接當成結果。
- **E2**：`perm2` 下 ECMP 的中位數接近 2 × `T_ideal`；flowlet 的每個 iteration 各自有一半機率撞流，所以平均比 ECMP 好不了多少，但分布不同；HULA-lite 接近 1 ×。`all2all` 下三者差距小。**如果 HULA-lite 在完全同步起跑時沒有改善、錯開 50 ms 才有，就代表 4.3 的平手處理沒有生效**，要回頭做 T28。
- **E3**：選 `all2all` 是因為 flow 多、選路時其他 flow 還在傳，probe 帶回的成本才有東西可看；`perm2` 在這裡每個 leaf 只有兩條 flow，而且選路時 link 都是空的，看不出差別。「容量未知只用利用率」這一組預期會**比 ECMP 更差**：降速的 link 算出來的利用率偏低，反而吸引流量。這一組是用來說明為什麼需要 qdepth 或容量資訊，不是失敗。T25 不可行時 qdepth 那一組取消。`TCLink` 的降速是雙向的，「容量已知」組需同時寫入該 link 兩端（`s11` 與 `s3` 對應 port）的 `port_derate_reg`。
- **E4**：UDP 序號流不會停頓，所以測到的是 4.4「已釘住的 flowlet 立刻重選」這條路徑。8 條 UDP 用不同 source port，斷線後只統計原本走那條 link 的 flow（從封包有沒有中斷判斷）。遠端斷線的情況下 ECMP 的 flow 也只有走 `s11` 的會受影響。

## 8. 風險與退路

| # | 風險 | 可能性 / 影響 | 怎麼提早發現 | 退路 |
|---|---|---|---|---|
| R1 | BMv2 在組員的環境裡太慢，8 台 host 同時跑時 CPU 打滿，結果被 CPU 而不是 link 決定 | 中 / 高 | T12 第 1、2 項 | 降低 B（到 2 Mbps）並等比例縮小 M；還不行就縮成 2 spine × 2 leaf × 4 host |
| R2 | `TCLink` 限速時 queue 不在 BMv2 裡，`enq_qdepth` 沒有訊號（I1） | 中 / 中 | T12 第 3 項 | 只用利用率（主設計本來就不依賴 qdepth）；E3 取消 qdepth 那一組 |
| R3 | 跨 ingress / egress 的 register 編不過（I2） | 中 / 低 | T25 | 同 R2 |
| R4 | 同步起跑時 HULA-lite 平手，跟 ECMP 一樣撞流（3.3 第 2 點） | **高 / 高** | T26 的本地避讓測試；E2 的 `start_jitter_ms` 掃描 | 依序嘗試：比原始 DRE 值（已在設計內）→ `reserve_bytes`（T28）→ 流量產生器加幾毫秒的起跑錯開，並在報告說明 |
| R5 | Probe 帶回的成本是舊的，造成流量一窩蜂換到同一條路徑（herding） | 中 / 中 | E2、E3 的 Jain index 隨 iteration 忽高忽低 | 調 `T_p` 和 τ；啟用 `reserve_bytes` |
| R6 | Python probe sender 的抖動太大，誤判路徑失效（I9） | 中 / 中 | T15 的滿載量測；T27 的不斷線測試 | 調大 `T_p` 和 `t_fail_us`（中斷時間會跟著變長，A6 的門檻要一起改）；或改由 controller 送 probe |
| R7 | Probe sender 掛掉，沒人發現 | 低 / 中 | `EV_ALL_STALE` 不是 0 | 系統會退回 hash 選路，不會斷線；runner 在 run 結束時檢查這個 counter，不是 0 就把 run 標成無效 |
| R8 | Flowlet 逾時小於路徑延遲差，換路造成 TCP 亂序 | 中 / 中 | A4 的 retransmit 比較 | 調大 `flowlet_timeout_us` 或調小 queue depth |
| R9 | T26 延遲，E2–E4 來不及 | 中 / 高 | W4 中的檢查點 | 範圍縮減順序：(1) 砍 T16、T28、T29；(2) E3 只留「容量已知」；(3) E4 只做本地 link；(4) HULA-lite 退成「flowlet + 只看本地 uplink 成本」，不用 probe；這樣 E3 和 probe 式的 failover 都做不了，E4 改用 T16 的 controller 方式示範，或直接取消；(5) 只交付 L1、L2 和 E1、部分 E2 |
| R10 | 組員的環境版本不一致，同一份程式行為不同 | 中 / 中 | T01 回報的版本 | 統一用同一個 VM 映像；正式實驗只在一台機器上跑 |
| R11 | `set_queue_rate` 以 pps 計，ACK 和 probe 吃掉額度（V8）。例：10 Mbps 約等於 833 pps 的 1500-byte 封包，`T_p` = 20 ms 時 spine 往每個 leaf 的 probe 就有 150 pps | 高（如果選這個做法）/ 中 | T12 第 4 項 | 優先用 `TCLink`；非用不可時調大 `T_p`，並在報告說明等效頻寬 |
| R12 | 實驗都需要 `sudo`，agent 不能自己跑，驗證要靠組員手動 | 確定 / 低 | — | 每個任務的完成定義都寫成可以照著執行的指令；不需要 sudo 的部分（產生器、分析）用單元測試涵蓋 |
| R13 | 異常中斷後殘留介面或程序，下一個 run 的結果被污染 | 中 / 中 | T11 的殘留檢查 | Runner 每個 run 前後檢查；有殘留就停下來提醒執行 `sudo mn -c` |
| R14 | 繳交日比假設的早 | 未知 / 高 | D3 | 直接套用 R9 的範圍縮減順序 |

## 9. 待決定事項

都還沒決定。每一項決定之後請寫上結論和日期。

| # | 事項 | 選項 | 建議 |
|---|---|---|---|
| D1 | Fast failover 用哪套技術 | (a) P4 data plane，接在 probe 過期上；(b) 另外用 OpenFlow + Ryu + OVS | (a)。BMv2 不支援 OpenFlow，選 (b) 等於維護兩套拓樸和 controller。組員找到的 OpenFlow 專案可以當文獻對照，或參考它的想法做 T16 |
| D2 | 壅塞訊號 | (a) 利用率為主、qdepth 為輔；(b) 只用 qdepth；(c) 只用利用率 | (a)，T25 不可行時自動變成 (c)。理由見 4.3。**這跟原草稿的建議（先用 queue depth）不同** |
| D3 | 組員、GitHub ID、繳交日、功能凍結日 | — | 由組員填進 AGENTS.md 第 0 節，agent 不能代填。目前只知道 `WilliamLi0623` |
| D4 | 開發環境 | (a) tutorials 提供的 VM；(b) 自己在 Ubuntu 上安裝；(c) WSL2 | (a)，而且三人用同一個版本。tutorials 的 README 列了 Ubuntu 20.04 / 24.04 / 26.04 的 VM 目錄，用哪一個待確認。WSL2 跑 Mininet 的相容性沒有查證，不建議當主要環境 |
| D5 | 把 tutorials 的 `utils/` 複製進 repo | (a) 複製（Apache-2.0，保留標頭、記錄 commit）；(b) 要求每個人另外 clone tutorials 並用環境變數指過去 | (a)。這是新增外部程式碼，依 AGENTS.md 第 5 節需要組員同意 |
| D6 | 新增的 Python 依賴 | 畫圖和統計用的套件、測試框架；流量工具用 `iperf3` 還是只用自己的產生器 | 需要組員同意後寫進 `requirements.txt`。Probe sender 和流量產生器只用標準函式庫 |
| D7 | interfaces.md 的命名、IP、port 規則 | 見該文件各節的替代方案 | 照草案；重點是全組統一 |
| D8 | Probe 由誰送 | (a) 每個 leaf 的第一台 host；(b) 每個 leaf 多接一台專用 host；(c) controller 用 PacketOut | (a)。T15 量到的抖動太大時改 (c)，但要多處理 CPU port |
| D9 | 哪些產生的檔案要 commit | `topology/generated/`、`results/` 裡的原始資料 | 產生器的輸出不 commit（可以重新產生）；`results/` 只放報告用到的、由組員挑選。`.gitignore` 目前沒有列 `pcaps/` 和 `results/`，請組員決定要不要加（agent 不改 `.gitignore`） |
| D10 | 選做項目做不做 | T16（controller failover 對照）、T28（reservation）、T29（P4 自動化測試） | W3 結束時依進度決定；T28 視 E2 結果而定 |

**骨架目前採用的做法**（2026-12-10，都還要在 T00 由組員確認）：

- D1：(a)。data-plane failover（T27）加上 control-plane 改 bucket 表（T16，改成必做）互相比較。
- D2：還沒實作，目前是 qdepth；T24 建議照 (a) 做。
- D3：由組員填，agent 不代填。
- D4：P4 tutorials VM 或 `docker/` 裡的 Docker image（兩種都寫在 `docker/README.md`）。
- D5：已經複製到 `third_party/p4utils/`，保留 Apache-2.0 標頭並記錄來源 commit，**待組員同意**。
- D6：`requirements.txt` 列了 p4runtime、grpcio、protobuf、psutil、scapy、pandas、matplotlib、pytest，**待組員同意**。
- D7：見 [interfaces.md](interfaces.md)。
- D8：(c)，已實測可行。
- D9：`results/` 不 commit，只放 `results/README.md`；`.gitignore` 由組員補上 `results/*`、`run/`、`pcaps/`。
- D10：未定。

## 10. 參考來源

以下都是 2026-12-10 實際讀過的內容；tutorials 和 BMv2 讀的是當時的 master，沒有固定 commit。T03 複製 `utils/` 時要記下 commit hash，之後以那個版本為準。

- **p4lang/tutorials**（<https://github.com/p4lang/tutorials>）
  - `exercises/load_balance/`：`solution/load_balance.p4`、`topology.json`、`s1-runtime.json`、`README.md`
  - `exercises/ecn/`：`solution/ecn.p4`、`topology.json`、`README.md`
  - `exercises/mri/`：`solution/mri.p4`、`topology.json`、`s1-runtime.json`、`README.md`
  - `exercises/link_monitor/`：`solution/link_monitor.p4`、`pod-topo/topology.json`、`send.py`、`probe_hdrs.py`
  - `exercises/multicast/solution/multicast.p4`
  - `exercises/basic/pod-topo/topology.json`
  - `utils/`：`Makefile`、`README.md`、`run_exercise.py`、`p4_mininet.py`、`p4runtime_switch.py`、`p4runtime_lib/simple_controller.py`、`p4runtime_lib/switch.py`、`p4runtime_lib/helper.py`
- **p4lang/behavioral-model**（<https://github.com/p4lang/behavioral-model>）：`docs/simple_switch.md`、`docs/runtime_CLI.md`、`docs/performance.md`
- **p4lang/p4c**（<https://github.com/p4lang/p4c>）：`testdata/p4_16_samples/flowlet_switching-bmv2.p4`
- **Mininet**（<https://github.com/mininet/mininet>）：`mininet/link.py`
- **HULA**：N. Katta, M. Hira, C. Kim, A. Sivaraman, J. Rexford, "HULA: Scalable Load Balancing Using Programmable Data Planes," SOSR 2016. DOI 10.1145/2890955.2890968。全文：<https://www.cs.princeton.edu/~jrex/papers/hula16.pdf>（讀了第 4–8 頁）

沒有讀、只憑一般知識寫的部分：`0x88B5` 是保留給本地實驗的 EtherType；ring AllReduce 的流量形狀；Mininet 斷 link 的 API；v1model 有 `crc32` 這個 hash 演算法。用到之前請先確認。
