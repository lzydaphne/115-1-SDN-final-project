/* -*- P4_16 -*- */
/*
 * 全專案共用常數。改這裡的任何值都是「介面變更」，
 * controller/constants.py 必須同步修改（見 docs/interfaces.md）。
 */
#ifndef _DEFINES_P4_
#define _DEFINES_P4_

const bit<16> TYPE_IPV4  = 0x0800;
const bit<16> TYPE_PROBE = 0x0812;   // 壅塞探測封包 (HULA-style probe)

const bit<8>  PROTO_TCP = 6;
const bit<8>  PROTO_UDP = 17;

const bit<9>  CPU_PORT  = 255;       // bmv2 --cpu-port，P4Runtime PacketIn/Out 用

/* 交換器角色 (switch_cfg 的 role 參數) */
const bit<2>  ROLE_LEAF  = 1;
const bit<2>  ROLE_SPINE = 2;

/* 負載平衡模式 (switch_cfg 的 lb_mode 參數) */
const bit<2>  LB_MODE_ECMP    = 0;   // baseline：per-flow 5-tuple hash
const bit<2>  LB_MODE_FLOWLET = 1;   // 消融對照：每個新 flowlet 隨機重選（不看壅塞）
const bit<2>  LB_MODE_CA      = 2;   // congestion-aware（HULA-style）：flowlet + probe 回報的路徑壅塞度

/* Multicast group (由 controller 設定 PRE) */
const bit<16> MCAST_GRP_UPLINKS = 1; // leaf：所有 uplink port
const bit<16> MCAST_GRP_LEAVES  = 2; // spine：所有連到 leaf 的 port

/* lb_event_counter 的 index（除錯和驗收用，見 docs/interfaces.md） */
const bit<32> EV_NEW_FLOWLET    = 0; // 判定為新 flowlet（FLOWLET / CA 模式）
const bit<32> EV_ALL_STALE      = 1; // CA 模式下所有路徑的 probe 都過期，退回 ECMP
const bit<32> EV_FAILOVER_REPIN = 2; // flowlet 還沒結束，但釘住的路徑過期而重新選路
const bit<32> EV_PROBE_RX       = 3; // leaf 從 uplink 收到 probe 並更新 register
const bit<32> EV_PROBE_ORIGIN   = 4; // leaf 收到 controller 注入的 probe
const bit<32> EV_NO_ROUTE       = 5; // ipv4_lpm 沒命中而丟棄
#define NUM_EVENTS         8

/* Register / table 大小 */
#define MAX_PORTS          32        // 每台交換器 port 編號必須 < MAX_PORTS（CPU_PORT 除外）
#define MAX_LEAVES         16        // leaf id 範圍 1..MAX_LEAVES-1
#define MAX_SPINES         8         // 每台 leaf 最多 uplink 數
#define ECMP_BUCKETS       16        // ECMP hash bucket 數（controller 把 bucket 對應到活著的 uplink）
#define FLOWLET_TABLE_SIZE 4096

/* 時間常數，單位 microseconds（bmv2 ingress_global_timestamp 單位是 us） */
const bit<48> FLOWLET_TIMEOUT_US = 200000;  // flowlet 間隔門檻：要大於最大排隊延遲（500 pps x 64 pkts = 128 ms）
const bit<48> PATH_TIMEOUT_US    = 200000;  // probe 多久沒更新就視為路徑失效（data-plane failover），約 4 個 probe 週期
const bit<48> DRE_TAU_US         = 131072;  // DRE time constant, 2^17 us
const bit<8>  DRE_TAU_SHIFT      = 17;      // log2(DRE_TAU_US)

/* DRE 每個封包加多少。fabric 的容量是 bmv2 set_queue_rate（packets/s），
 * 64 B 的 ACK 跟 1500 B 的資料封包佔用一樣多的發送機會，所以 DRE 用「封包數 × 1500」
 * 計算，跟瓶頸用同一個單位。真實網路的容量是 bytes/s，那時改回 packet_length。 */
const bit<32> DRE_PKT_COST = 1500;

/* T28 reservation：CA 選定 uplink 時先在那個 port 的 DRE 預扣這麼多，
 * 讓接下來幾十 ms 內開始的 flowlet 看得到「這條已經有人要用」。
 * 32 個封包 ≈ 滿載時 DRE 穩態值（500 pps x 1500 B x tau）的一半，會跟 DRE 一起衰減。 */
const bit<32> RESERVE_BYTES = 48000;

#endif
