/* -*- P4_16 -*- */
/*
 * Congestion-Aware Load Balancing for a GPU-cluster leaf-spine fabric.
 *
 * 同一支程式同時跑在 leaf 和 spine，角色由 controller 寫進 switch_cfg 決定。
 *
 *   資料封包：
 *     leaf  : 目的 host 在本 leaf -> 直接送 host port
 *             目的 host 在別的 leaf -> 選一條 uplink（ECMP 或 congestion-aware）
 *     spine : 依目的 leaf 的 /24 往下送（只有一條路）
 *
 *   Probe（HULA-style，見 docs/architecture.md）：
 *     controller PacketOut -> origin leaf -> 所有 uplink -> spine -> 其他所有 leaf
 *     每經過一台交換器，path_util = max(path_util, port_util[ingress_port])
 *     接收端 leaf 記錄「往 src_leaf 走 uplink k 的路徑壅塞度」
 *
 *   lb_mode（docs/plans/project-plan.md 第 1.2 節的 L1–L4）：
 *     ECMP    (0) per-flow hash -> ecmp_bucket_to_port
 *     FLOWLET (1) 新 flowlet 重新 hash（不看壅塞），用來把「flowlet 的效果」和「壅塞感知的效果」分開
 *     CA      (2) 新 flowlet 走 probe 回報最不壅塞的 uplink；路徑 probe 過期就不用（data-plane failover）
 *
 * 標示 TODO(P4) 的地方是 data-plane 負責人要完成的部分。
 * 沒完成前，FLOWLET / CA 模式會自動 fallback 成 ECMP，整個系統仍可跑。
 */
#include <core.p4>
#include <v1model.p4>

#include "include/defines.p4"
#include "include/headers.p4"
#include "include/parser.p4"

/*************************************************************************
 *  Registers（controller / monitor 會用 thrift register_read 讀，名稱是介面）
 *************************************************************************/

/* 每個 egress port 的壅塞值（DRE，bytes），ingress pipeline 更新 */
register<bit<32>>(MAX_PORTS) port_util;
register<bit<48>>(MAX_PORTS) port_util_ts;     // last DRE update (us)
register<bit<8>>(MAX_PORTS)  port_cost_shift;  // 0 = fastest link; written by controller

/* 每條路徑 (dst_leaf, uplink index) 最近一次 probe 的結果
 * index = dst_leaf * MAX_SPINES + uplink_index */
register<bit<32>>(MAX_LEAVES * MAX_SPINES) path_util;
register<bit<48>>(MAX_LEAVES * MAX_SPINES) path_ts;

/* HULA-style：每個 dst_leaf 目前最好的 uplink */
register<bit<9>>(MAX_LEAVES)  best_hop;
register<bit<32>>(MAX_LEAVES) best_util;
register<bit<48>>(MAX_LEAVES) best_ts;

/* Flowlet table，index = hash(5-tuple) */
register<bit<48>>(FLOWLET_TABLE_SIZE) flowlet_ts;
register<bit<9>>(FLOWLET_TABLE_SIZE)  flowlet_port;

/* 每個 egress port 送出的封包/位元組數（controller 用 P4Runtime 讀，算 link utilization） */
counter(MAX_PORTS, CounterType.packets_and_bytes) egress_port_counter;

/* 每條 uplink 被選中的次數（看負載分佈用） */
counter(MAX_PORTS, CounterType.packets_and_bytes) uplink_choice_counter;

/* 事件計數（index = EV_*，見 defines.p4），除錯和驗收用 */
counter(NUM_EVENTS, CounterType.packets) lb_event_counter;


/*************************************************************************
 *  DRE (bytes sent in roughly the last DRE_TAU_US)
 *************************************************************************/
#define DRE_DECAY(u, t, now) \
    if (now - t >= DRE_TAU_US) { u = 0; } \
    else { u = u - (bit<32>)(((bit<64>)u * (bit<64>)(now - t)) >> DRE_TAU_SHIFT); }

control DreUpdate(in bit<32> port, in bit<32> add, in bit<48> now, out bit<32> util) {
    bit<48> last;

    apply {
        port_util.read(util, port);
        port_util_ts.read(last, port);
        DRE_DECAY(util, last, now)
        if (util < 64) { util = 0; }    // drop rounding residue
        util = util + add;
        port_util.write(port, util);
        port_util_ts.write(port, now);
    }
}


/*************************************************************************
 *  Uplink selection for FLOWLET / CA mode  —  TODO(P4)
 *
 *  呼叫前 MyIngress 已經算好 meta.ecmp_bucket（5-tuple hash）和 meta.dst_leaf。
 *  這個 control 的輸出（三種情況擇一）：
 *    a. 同一個 flowlet：egress_spec = 舊 port，path_chosen = 1
 *    b. 新 flowlet、自己選好：egress_spec = 新 port，path_chosen = 1，new_flowlet = 1
 *    c. 新 flowlet、交給 ECMP 表：改寫 meta.ecmp_bucket（FLOWLET 模式）或不動，
 *       path_chosen = 0，new_flowlet = 1
 *  new_flowlet = 1 時，MyIngress 在 port 決定之後會把它寫回 flowlet_port。
 *************************************************************************/
/* CA candidate k: skip if no fresh probe; cost = max(path_util, live local DRE) */
#define TRY_UPLINK(k) \
    idx = (bit<32>)meta.dst_leaf * MAX_SPINES + k; \
    path_ts.read(pts, idx); \
    if (pts != 0 && now - pts <= PATH_TIMEOUT_US) { \
        port = meta.first_uplink_port + k; \
        path_util.read(cost, idx); \
        port_util.read(local, (bit<32>)port); \
        port_util_ts.read(lts, (bit<32>)port); \
        port_cost_shift.read(sh, (bit<32>)port); \
        if (sh > 8) { sh = 8; } \
        DRE_DECAY(local, lts, now) \
        local = local << sh; \
        if (local > cost) { cost = local; } \
        if (found == 0 || cost < best || (cost == best && local < best_local)) { \
            found = 1; tie = 0; best = cost; best_local = local; best_port = port; \
        } else if (cost == best && local == best_local) { \
            tie = 1; \
        } \
    }

control UplinkSelect(inout headers hdr,
                     inout metadata meta,
                     inout standard_metadata_t standard_metadata) {
    bit<48> last_ts;
    bit<9>  last_port;
    // CA selection state
    bit<32> idx;
    bit<48> pts;
    bit<48> lts;
    bit<32> cost;
    bit<32> local;
    bit<8>  sh;
    bit<9>  port;
    bit<1>  found = 0;
    bit<1>  tie = 0;
    bit<1>  stale = 0;
    bit<32> best = 0;
    bit<32> best_local = 0;
    bit<9>  best_port = 0;

    apply {
        /*
         * TODO(P4) 建議流程（pseudo-code；設計理由見 docs/plans/project-plan.md 第 4.2–4.4 節）：
         *
         *   now = standard_metadata.ingress_global_timestamp
         *   meta.flowlet_idx = hash(5-tuple) % FLOWLET_TABLE_SIZE
         *   last_ts, last_port = flowlet_ts[idx], flowlet_port[idx]
         *   flowlet_ts[idx] = now
         *   new = (now - last_ts > FLOWLET_TIMEOUT_US) || last_port == 0
         *
         *   // L4 failover：flowlet 還沒結束，但它釘住的路徑 probe 已過期 -> 立刻重選
         *   if (!new && lb_mode == CA && path_ts[dst_leaf][last_port 的 uplink index] 過期):
         *       new = true; lb_event_counter.count(EV_FAILOVER_REPIN)
         *
         *   if (!new): egress_spec = last_port; path_chosen = 1; return          // (a)
         *   new_flowlet = 1; lb_event_counter.count(EV_NEW_FLOWLET)
         *
         *   if (lb_mode == FLOWLET):                                            // (c)
         *       ecmp_bucket = hash(5-tuple, now) % ECMP_BUCKETS   // 每個 flowlet 擲一次骰子
         *       return                                            // 交給 ecmp_bucket_to_port，仍尊重 controller 的 failover
         *
         *   // lb_mode == CA：兩種做法擇一（或比較）
         *   //  (1) HULA 原版：讀 best_hop[dst_leaf] / best_ts（由 ProbeUpdate 維護）
         *   //  (2) William 的 HULA-lite：對每條 uplink u（P4 沒有迴圈，要展開）
         *   //        alive[u] = path_ts[i] != 0 && now - path_ts[i] <= PATH_TIMEOUT_US
         *   //        eff[u]   = max(path_util[i], 本地 uplink 的 port_util)   // 本地那段不在 probe 裡
         *   //      選 alive 且 eff 最小的；平手時比原始 DRE 值，再平手用 ecmp_bucket
         *   //      （平手處理是為了「同步起跑時所有 link 都是空的」，見 project-plan.md 3.3、R4）
         *   if (沒有任何 alive 的路徑):
         *       lb_event_counter.count(EV_ALL_STALE); return                     // (c) 退回 ECMP，不丟封包
         *   egress_spec = 選到的 port; path_chosen = 1                           // (b)
         *
         * 注意：
         *   - register 讀寫：.read(out, index) / .write(index, value)
         *   - simple_switch 會忽略 @atomic，跨 register 的讀改寫不是 atomic（見 project-plan.md V5）
         *   - 同一張 table 一次 pipeline 只能 apply 一次（V7），所以「每條 uplink 查一次」要用 register
         */
        bit<48> now = standard_metadata.ingress_global_timestamp;

        hash(meta.flowlet_idx, HashAlgorithm.crc16, (bit<16>)0,
             { hdr.ipv4.srcAddr, hdr.ipv4.dstAddr, hdr.ipv4.protocol,
               meta.l4_sport, meta.l4_dport },
             (bit<32>)FLOWLET_TABLE_SIZE);
        flowlet_ts.read(last_ts, meta.flowlet_idx);
        flowlet_port.read(last_port, meta.flowlet_idx);
        flowlet_ts.write(meta.flowlet_idx, now);

        // CA: pinned path lost its probes -> repin now
        if (meta.lb_mode == LB_MODE_CA && last_port != 0
                && now - last_ts <= FLOWLET_TIMEOUT_US) {
            idx = (bit<32>)meta.dst_leaf * MAX_SPINES
                  + (bit<32>)(last_port - meta.first_uplink_port);
            path_ts.read(pts, idx);
            if (pts == 0 || now - pts > PATH_TIMEOUT_US) { stale = 1; }
        }

        if (last_port != 0 && now - last_ts <= FLOWLET_TIMEOUT_US && stale == 0) {
            // same flowlet
            standard_metadata.egress_spec = last_port;
            meta.path_chosen = 1;
        } else {
            // new flowlet, empty entry (port 0), or stale pin
            meta.new_flowlet = 1;
            if (stale == 0) { lb_event_counter.count(EV_NEW_FLOWLET); }
            if (meta.lb_mode == LB_MODE_FLOWLET) {
                // rehash per flowlet
                hash(meta.ecmp_bucket, HashAlgorithm.crc32, (bit<16>)0,
                     { hdr.ipv4.srcAddr, hdr.ipv4.dstAddr, hdr.ipv4.protocol,
                       meta.l4_sport, meta.l4_dport, now },
                     (bit<32>)ECMP_BUCKETS);
            }
            if (meta.lb_mode == LB_MODE_CA) {
                // unrolled for up to 4 uplinks; absent ones never get probes
                TRY_UPLINK(0)
                TRY_UPLINK(1)
                TRY_UPLINK(2)
                TRY_UPLINK(3)
                if (found == 0) {
                    lb_event_counter.count(EV_ALL_STALE);   // ECMP fallback
                } else if (tie == 0 || stale == 1) {
                    // repin never falls back to ECMP: it may hash to the dead path
                    if (stale == 1) { lb_event_counter.count(EV_FAILOVER_REPIN); }
                    standard_metadata.egress_spec = best_port;
                    meta.path_chosen = 1;
                    best_hop.write((bit<32>)meta.dst_leaf, best_port);
                    best_util.write((bit<32>)meta.dst_leaf, best);
                    best_ts.write((bit<32>)meta.dst_leaf, now);
                }
                // full tie: ECMP picks among equals
            }
        }
    }
}


/*************************************************************************
 *  Probe 在接收端 leaf 的處理
 *************************************************************************/
control ProbeUpdate(inout headers hdr,
                    inout metadata meta,
                    inout standard_metadata_t standard_metadata) {
    apply {
        bit<48> now = standard_metadata.ingress_global_timestamp;
        bit<32> uplink_index = (bit<32>)(standard_metadata.ingress_port - meta.first_uplink_port);
        bit<32> idx = (bit<32>)hdr.probe.src_leaf * MAX_SPINES + uplink_index;

        /* 1) 記錄每條路徑的最新狀態（選路和 monitor 都會讀） */
        path_util.write(idx, hdr.probe.path_util);
        path_ts.write(idx, now);
        lb_event_counter.count(EV_PROBE_RX);

        /*
         * 2) TODO(P4) 如果 UplinkSelect 採用 HULA 原版做法 (1)，在這裡更新
         *    best_hop / best_util / best_ts（HULA 規則）；採用做法 (2) 的話不需要：
         *
         *   d = hdr.probe.src_leaf
         *   if (hdr.probe.path_util < best_util[d]              // 找到更好的路
         *       || standard_metadata.ingress_port == best_hop[d] // 目前最佳路徑的新數值（可能變差）
         *       || now - best_ts[d] > PATH_TIMEOUT_US):          // 最佳路徑太久沒 probe（失效）
         *       best_hop[d]  = standard_metadata.ingress_port
         *       best_util[d] = hdr.probe.path_util
         *       best_ts[d]   = now
         */
    }
}


/*************************************************************************
 *  Ingress
 *************************************************************************/
control MyIngress(inout headers hdr,
                  inout metadata meta,
                  inout standard_metadata_t standard_metadata) {

    action drop() {
        mark_to_drop(standard_metadata);
    }

    /* ---- 交換器層級設定（keyless table，controller 改 default action）---- */
    action set_switch_cfg(bit<2> role, bit<2> lb_mode, bit<8> leaf_id,
                          port_t first_uplink_port, mac_t my_mac) {
        meta.role = role;
        meta.lb_mode = lb_mode;
        meta.my_leaf_id = leaf_id;
        meta.first_uplink_port = first_uplink_port;
        meta.my_mac = my_mac;
    }

    table switch_cfg {
        actions = { set_switch_cfg; NoAction; }
        default_action = NoAction();
    }

    /* ---- L3 路由 ---- */
    action forward_to_host(port_t port, mac_t host_mac) {
        standard_metadata.egress_spec = port;
        hdr.ethernet.srcAddr = meta.my_mac;
        hdr.ethernet.dstAddr = host_mac;
        hdr.ipv4.ttl = hdr.ipv4.ttl - 1;
    }

    action forward_to_leaf(bit<8> dst_leaf) {
        meta.need_uplink = 1;
        meta.dst_leaf = dst_leaf;
        hdr.ipv4.ttl = hdr.ipv4.ttl - 1;
    }

    action forward_to_port(port_t port) {
        standard_metadata.egress_spec = port;
        hdr.ipv4.ttl = hdr.ipv4.ttl - 1;
    }

    table ipv4_lpm {
        key = { hdr.ipv4.dstAddr: lpm; }
        actions = { forward_to_host; forward_to_leaf; forward_to_port; drop; }
        size = 1024;
        default_action = drop();
    }

    /* ---- ECMP：hash -> bucket -> uplink port（controller 依 link 狀態改 bucket 對應）---- */
    action set_uplink(port_t port) {
        standard_metadata.egress_spec = port;
    }

    table ecmp_bucket_to_port {
        key = { meta.ecmp_bucket: exact; }
        actions = { set_uplink; drop; }
        size = ECMP_BUCKETS;
        default_action = drop();
    }

    UplinkSelect() uplink_select;
    ProbeUpdate() probe_update;
    DreUpdate() dre_probe;
    DreUpdate() dre_data;
    bit<8>  cost_shift;
    bit<32> dre_out;

    apply {
        meta.need_uplink = 0;
        meta.path_chosen = 0;
        meta.new_flowlet = 0;
        switch_cfg.apply();

        /* ---------- controller 注入的 probe：origin leaf 往所有 uplink 送 ---------- */
        if (hdr.packet_out.isValid()) {
            hdr.packet_out.setInvalid();
            if (hdr.probe.isValid() && meta.role == ROLE_LEAF) {
                hdr.probe.src_leaf = meta.my_leaf_id;
                hdr.probe.hop_count = 0;
                hdr.probe.path_util = 0;
                standard_metadata.mcast_grp = MCAST_GRP_UPLINKS;
                lb_event_counter.count(EV_PROBE_ORIGIN);
            } else {
                drop();
            }
            return;
        }

        /* ---------- 轉送中的 probe ---------- */
        if (hdr.probe.isValid()) {
            hdr.probe.hop_count = hdr.probe.hop_count + 1;
            /* 資料往 src_leaf 方向走時，會從「probe 進來的這個 port」出去 */
            // decay only, so an idle port returns to 0
            dre_probe.apply((bit<32>)standard_metadata.ingress_port, 0,
                            standard_metadata.ingress_global_timestamp, meta.probe_util);
            port_cost_shift.read(cost_shift, (bit<32>)standard_metadata.ingress_port);
            if (cost_shift > 8) { cost_shift = 8; }   // shift range 0-8
            meta.probe_util = meta.probe_util << cost_shift;
            if (meta.probe_util > hdr.probe.path_util) {
                hdr.probe.path_util = meta.probe_util;
            }

            if (meta.role == ROLE_SPINE) {
                standard_metadata.mcast_grp = MCAST_GRP_LEAVES;   // egress 會把送回原 port 的那份丟掉
            } else {
                if (standard_metadata.ingress_port >= meta.first_uplink_port) {
                    probe_update.apply(hdr, meta, standard_metadata);
                }
                drop();                                           // probe 到 leaf 就結束
            }
            return;
        }

        /* ---------- 資料封包 ---------- */
        if (hdr.ipv4.isValid() && hdr.ipv4.ttl > 1) {
            if (!ipv4_lpm.apply().hit) {
                lb_event_counter.count(EV_NO_ROUTE);       // default action 是 drop
            }

            if (meta.need_uplink == 1) {
                hash(meta.ecmp_bucket, HashAlgorithm.crc16, (bit<16>)0,
                     { hdr.ipv4.srcAddr, hdr.ipv4.dstAddr, hdr.ipv4.protocol,
                       meta.l4_sport, meta.l4_dport },
                     (bit<32>)ECMP_BUCKETS);

                if (meta.lb_mode != LB_MODE_ECMP) {
                    uplink_select.apply(hdr, meta, standard_metadata);
                }
                if (meta.path_chosen == 0) {
                    ecmp_bucket_to_port.apply();
                }
                if (meta.new_flowlet == 1) {               // 記住這個 flowlet 走哪條 uplink
                    flowlet_port.write(meta.flowlet_idx, standard_metadata.egress_spec);
                }
                uplink_choice_counter.count((bit<32>)standard_metadata.egress_spec);
            }

            // skips dropped packets (egress_spec 511)
            if ((bit<32>)standard_metadata.egress_spec < MAX_PORTS) {
                dre_data.apply((bit<32>)standard_metadata.egress_spec,
                               standard_metadata.packet_length,
                               standard_metadata.ingress_global_timestamp, dre_out);
            }
        } else {
            drop();
        }
    }
}


/*************************************************************************
 *  Egress
 *************************************************************************/
control MyEgress(inout headers hdr,
                 inout metadata meta,
                 inout standard_metadata_t standard_metadata) {
    apply {
        /* multicast 的 probe 不要送回它進來的 port */
        if (hdr.probe.isValid() &&
            standard_metadata.egress_port == standard_metadata.ingress_port) {
            mark_to_drop(standard_metadata);
            return;
        }

        if (standard_metadata.egress_port != CPU_PORT) {
            egress_port_counter.count((bit<32>)standard_metadata.egress_port);
        }
    }
}


V1Switch(
    MyParser(),
    MyVerifyChecksum(),
    MyIngress(),
    MyEgress(),
    MyComputeChecksum(),
    MyDeparser()
) main;
