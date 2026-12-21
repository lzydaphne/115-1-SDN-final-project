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
 * CA 模式用 HULA-lite（每條 uplink 一個成本，不維護 best_hop）；
 * best_hop / best_util / best_ts 保留給 monitor，目前不寫入。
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

/* flowlet 間隔門檻（us），index 0；controller --flowlet-timeout-ms 寫入，0 = 用 FLOWLET_TIMEOUT_US */
register<bit<48>>(1) flowlet_timeout_us;

/* 路徑多久沒收到 probe 就視為失效（us），index 0；controller --path-timeout-ms 寫入，0 = 用 PATH_TIMEOUT_US */
register<bit<48>>(1) path_timeout_us;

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
 *  CA 模式：評估一條 uplink（P4 沒有迴圈，MyIngress 對 uplink 0..3 各 apply 一次）
 *
 *  alive = 這條路徑在 path_timeout 內收過 probe（從沒收過的 index 代表這條 uplink 不存在）
 *  eff   = max(probe 帶回的路徑成本, 本地 uplink 現在的 DRE << cost_shift)
 *          本地那段每個封包都會更新，比 probe 新，所以同一台 leaf 上幾乎同時開始的
 *          兩個 flowlet 也會分到不同 uplink（project-plan.md 3.3 的同步起跑問題）。
 *************************************************************************/
control EvalUplink(in bit<8> dst_leaf, in bit<9> first_uplink_port, in bit<32> u,
                   in bit<48> now, in bit<48> path_timeout, out bit<1> alive, out bit<32> eff) {
    bit<48> ts;
    bit<48> last;
    bit<8>  shift;
    bit<32> local;

    apply {
        bit<32> idx = (bit<32>)dst_leaf * MAX_SPINES + u;
        bit<32> port = (bit<32>)first_uplink_port + u;
        path_ts.read(ts, idx);
        path_util.read(eff, idx);
        alive = 0;
        if (ts != 0 && now - ts <= path_timeout) { alive = 1; }

        port_util.read(local, port);
        port_util_ts.read(last, port);
        DRE_DECAY(local, last, now)
        port_cost_shift.read(shift, port);
        if (shift > 8) { shift = 8; }
        local = local << shift;
        if (local > eff) { eff = local; }
    }
}


/*************************************************************************
 *  Uplink selection for FLOWLET / CA mode
 *
 *  呼叫前 MyIngress 已經算好 meta.ecmp_bucket（5-tuple hash）和 meta.dst_leaf。
 *  輸出（三種情況擇一）：
 *    a. 同一個 flowlet：egress_spec = 舊 port，path_chosen = 1
 *    b. 新 flowlet、自己選好：egress_spec = 新 port，path_chosen = 1，new_flowlet = 1
 *    c. 新 flowlet、交給 ECMP 表：改寫 meta.ecmp_bucket（FLOWLET 模式）或不動，
 *       path_chosen = 0，new_flowlet = 1
 *  new_flowlet = 1 時，MyIngress 在 port 決定之後會把它寫回 flowlet_port。
 *
 *  CA 模式（T26 + T27）：
 *    - 選 alive 且 eff 最小的 uplink；eff 相同時用 (u + ecmp_bucket) 決定，
 *      不同 flow 的平手會分散到不同 uplink，而不是全部擠到 uplink 0。
 *    - 同一個 flowlet 但釘住的 uplink 已經 stale（probe 過期）：立刻重選（EV_FAILOVER_REPIN）。
 *    - 沒有任何 alive 的 uplink：退回 ECMP 表（EV_ALL_STALE），controller 的 failover 仍然有效。
 *************************************************************************/
control UplinkSelect(inout headers hdr,
                     inout metadata meta,
                     inout standard_metadata_t standard_metadata) {
    bit<48> last_ts;
    bit<9>  last_port;

    DreUpdate() dre_reserve;
    bit<32> reserved;

    EvalUplink() eval0;
    EvalUplink() eval1;
    EvalUplink() eval2;
    EvalUplink() eval3;

    apply {
        bit<48> now = standard_metadata.ingress_global_timestamp;

        hash(meta.flowlet_idx, HashAlgorithm.crc16, (bit<16>)0,
             { hdr.ipv4.srcAddr, hdr.ipv4.dstAddr, hdr.ipv4.protocol,
               meta.l4_sport, meta.l4_dport },
             (bit<32>)FLOWLET_TABLE_SIZE);
        flowlet_ts.read(last_ts, meta.flowlet_idx);
        flowlet_port.read(last_port, meta.flowlet_idx);
        flowlet_ts.write(meta.flowlet_idx, now);

        bit<48> timeout;
        flowlet_timeout_us.read(timeout, 0);
        if (timeout == 0) { timeout = FLOWLET_TIMEOUT_US; }
        bit<1> is_new = 1;
        if (last_port != 0 && now - last_ts <= timeout) { is_new = 0; }

        if (meta.lb_mode != LB_MODE_CA) {
            if (is_new == 0) {
                standard_metadata.egress_spec = last_port;          // (a)
                meta.path_chosen = 1;
            } else {
                meta.new_flowlet = 1;
                lb_event_counter.count(EV_NEW_FLOWLET);
                // FLOWLET：每個 flowlet 重新 hash，交給 ecmp_bucket_to_port   // (c)
                hash(meta.ecmp_bucket, HashAlgorithm.crc32, (bit<16>)0,
                     { hdr.ipv4.srcAddr, hdr.ipv4.dstAddr, hdr.ipv4.protocol,
                       meta.l4_sport, meta.l4_dport, now },
                     (bit<32>)ECMP_BUCKETS);
            }
        } else {
            bit<48> ptimeout;
            path_timeout_us.read(ptimeout, 0);
            if (ptimeout == 0) { ptimeout = PATH_TIMEOUT_US; }

            if (is_new == 0) {
                // T27：只檢查釘住的那條 uplink 還有沒有收到 probe（每個封包只讀一個 register）
                bit<32> pidx = (bit<32>)meta.dst_leaf * MAX_SPINES +
                               (bit<32>)(last_port - meta.first_uplink_port);
                bit<48> pts;
                path_ts.read(pts, pidx);
                if (pts != 0 && now - pts <= ptimeout) {
                    standard_metadata.egress_spec = last_port;      // (a)
                    meta.path_chosen = 1;
                } else {
                    is_new = 1;
                    lb_event_counter.count(EV_FAILOVER_REPIN);
                }
            }

            if (is_new == 1) {
                meta.new_flowlet = 1;
                lb_event_counter.count(EV_NEW_FLOWLET);

                // 完整評估只在新 flowlet（或重選）時做，bmv2 每個封包的 CPU 成本才不會太高
                bit<1>  a0; bit<1>  a1; bit<1>  a2; bit<1>  a3;
                bit<32> e0; bit<32> e1; bit<32> e2; bit<32> e3;
                eval0.apply(meta.dst_leaf, meta.first_uplink_port, 0, now, ptimeout, a0, e0);
                eval1.apply(meta.dst_leaf, meta.first_uplink_port, 1, now, ptimeout, a1, e1);
                eval2.apply(meta.dst_leaf, meta.first_uplink_port, 2, now, ptimeout, a2, e2);
                eval3.apply(meta.dst_leaf, meta.first_uplink_port, 3, now, ptimeout, a3, e3);

                // key = eff * 4 + ((u + bucket) & 3)：eff 優先，平手時依 flow 的 hash 輪流
                bit<2>  r = (bit<2>)meta.ecmp_bucket;
                bit<40> best_key = 0xFFFFFFFFFF;
                bit<9>  best_u = 0;
                bit<1>  found = 0;
                bit<40> k;
                if (a0 == 1) {
                    k = ((bit<40>)e0 << 2) | (bit<40>)(r + 0);
                    if (k < best_key) { best_key = k; best_u = 0; found = 1; }
                }
                if (a1 == 1) {
                    k = ((bit<40>)e1 << 2) | (bit<40>)(r + 1);
                    if (k < best_key) { best_key = k; best_u = 1; found = 1; }
                }
                if (a2 == 1) {
                    k = ((bit<40>)e2 << 2) | (bit<40>)(r + 2);
                    if (k < best_key) { best_key = k; best_u = 2; found = 1; }
                }
                if (a3 == 1) {
                    k = ((bit<40>)e3 << 2) | (bit<40>)(r + 3);
                    if (k < best_key) { best_key = k; best_u = 3; found = 1; }
                }

                if (found == 1) {
                    standard_metadata.egress_spec = meta.first_uplink_port + best_u;  // (b)
                    meta.path_chosen = 1;
                    dre_reserve.apply((bit<32>)standard_metadata.egress_spec, RESERVE_BYTES,
                                      now, reserved);                             // T28
                } else {
                    lb_event_counter.count(EV_ALL_STALE);           // (c) 退回 ECMP 表
                }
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

        /* probe priority：bmv2 的容量是 set_queue_rate（packets/s），64 B 的 probe 會跟
         * 1500 B 的資料封包佔一樣多的名額（50 ms probe 約吃掉 17% 容量）。真實網路 probe
         * 只占約 0.5% 頻寬，所以 probe 走 priority 1 的 queue，不占資料 queue 的名額。 */
        if (hdr.probe.isValid()) {
            standard_metadata.priority = 1;
        }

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
                               DRE_PKT_COST,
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
