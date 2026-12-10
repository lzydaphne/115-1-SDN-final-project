/* -*- P4_16 -*- */
#ifndef _HEADERS_P4_
#define _HEADERS_P4_

#include "defines.p4"

typedef bit<9>  port_t;
typedef bit<48> mac_t;
typedef bit<32> ip4_t;

/* Controller -> switch。egress_port 目前保留（填 0），probe 的去向由 pipeline 決定 */
@controller_header("packet_out")
header packet_out_t {
    bit<9> egress_port;
    bit<7> _pad;
}

/* Switch -> controller（目前沒用到，保留給 failover / debug） */
@controller_header("packet_in")
header packet_in_t {
    bit<9> ingress_port;
    bit<7> _pad;
}

header ethernet_t {
    mac_t     dstAddr;
    mac_t     srcAddr;
    bit<16>   etherType;
}

/*
 * 壅塞探測封包，緊接在 Ethernet (etherType = TYPE_PROBE) 後面。
 * 由 controller 透過 PacketOut 注入 origin leaf，經 spine 擴散到其他 leaf。
 * path_util 記錄「往 origin leaf 方向」路徑上最壅塞那一段的值。
 */
header probe_t {
    bit<8>  src_leaf;    // 發出 probe 的 leaf id（= 資料封包的目的 leaf）
    bit<8>  hop_count;   // 經過幾台交換器（debug 用）
    bit<32> path_util;   // max(link util) along the path
    bit<32> seq;         // controller 填的序號（debug / 量 probe loss 用）
}

header ipv4_t {
    bit<4>    version;
    bit<4>    ihl;
    bit<8>    diffserv;
    bit<16>   totalLen;
    bit<16>   identification;
    bit<3>    flags;
    bit<13>   fragOffset;
    bit<8>    ttl;
    bit<8>    protocol;
    bit<16>   hdrChecksum;
    ip4_t     srcAddr;
    ip4_t     dstAddr;
}

header tcp_t {
    bit<16> srcPort;
    bit<16> dstPort;
    bit<32> seqNo;
    bit<32> ackNo;
    bit<4>  dataOffset;
    bit<4>  res;
    bit<8>  flags;
    bit<16> window;
    bit<16> checksum;
    bit<16> urgentPtr;
}

header udp_t {
    bit<16> srcPort;
    bit<16> dstPort;
    bit<16> length_;
    bit<16> checksum;
}

struct headers {
    packet_out_t packet_out;
    packet_in_t  packet_in;
    ethernet_t   ethernet;
    probe_t      probe;
    ipv4_t       ipv4;
    tcp_t        tcp;
    udp_t        udp;
}

struct metadata {
    /* switch_cfg 填入 */
    bit<2>  role;
    bit<2>  lb_mode;
    bit<8>  my_leaf_id;
    port_t  first_uplink_port;   // leaf：uplink port = first_uplink_port + spine_index
    mac_t   my_mac;

    /* L4 port（parser 填，沒有 L4 header 時為 0） */
    bit<16> l4_sport;
    bit<16> l4_dport;

    /* 路由決策 */
    bit<1>  need_uplink;         // 1 = 目的地在別的 leaf，要選一條 uplink
    bit<8>  dst_leaf;
    bit<16> ecmp_bucket;
    bit<1>  path_chosen;         // UplinkSelect 選好 port 時設 1，否則 fallback 到 ECMP bucket 表
    bit<1>  new_flowlet;         // 1 = 這個封包開始一個新 flowlet，選完 port 後要寫回 flowlet_port
    bit<32> flowlet_idx;         // flowlet register 的 index

    /* probe 處理 */
    bit<32> probe_util;
}

#endif
