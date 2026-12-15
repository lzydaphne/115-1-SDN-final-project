#!/usr/bin/env python3
"""Generate a leaf-spine (2-tier Clos) topology JSON for the simulated GPU cluster.

Naming / addressing plan (see docs/interfaces.md, changing it is an interface change):
  leaf<L>   leaf (ToR) switch, leaf_id = L
  spine<S>  spine switch, spine_id = S
  h<L><i>   GPU server i under leaf L, IP 10.0.L.i/32, gateway 10.0.L.254
  leaf port 1..H         -> hosts
  leaf port H+S          -> spine S        (first_uplink_port = H+1)
  spine port L           -> leaf L

Examples:
  python3 topology/gen_leaf_spine.py -o configs/topologies/leafspine_4x2.json
  python3 topology/gen_leaf_spine.py --slow-link spine2:leaf4:500 \
      --name leafspine_4x2_asym -o configs/topologies/leafspine_4x2_asym.json
"""
import argparse
import json


def leaf_mac(leaf_id):
    return "02:00:00:00:%02x:00" % leaf_id


def spine_mac(spine_id):
    return "02:00:00:ff:%02x:00" % spine_id


def build(num_leaves, num_spines, hosts_per_leaf, rate_pps, delay, slow_links, name,
         queue_depth_pkts=64):
    if hosts_per_leaf + num_spines >= 32:
        raise SystemExit("ports must stay < MAX_PORTS (32) in p4src/include/defines.p4")
    switches, hosts, links = {}, {}, []
    first_uplink = hosts_per_leaf + 1

    for leaf_id in range(1, num_leaves + 1):
        leaf = "leaf%d" % leaf_id
        switches[leaf] = {"role": "leaf", "leaf_id": leaf_id, "mac": leaf_mac(leaf_id),
                          "first_uplink_port": first_uplink}
        for i in range(1, hosts_per_leaf + 1):
            host = "h%d%d" % (leaf_id, i)
            hosts[host] = {"leaf": leaf, "port": i,
                           "ip": "10.0.%d.%d" % (leaf_id, i),
                           "mac": "08:00:00:00:%02x:%02x" % (leaf_id, i),
                           "gw_ip": "10.0.%d.254" % leaf_id}
            links.append({"a": host, "b": leaf, "b_port": i})

    for spine_id in range(1, num_spines + 1):
        switches["spine%d" % spine_id] = {"role": "spine", "spine_id": spine_id,
                                          "mac": spine_mac(spine_id)}

    for leaf_id in range(1, num_leaves + 1):
        for spine_id in range(1, num_spines + 1):
            leaf, spine = "leaf%d" % leaf_id, "spine%d" % spine_id
            links.append({"a": leaf, "a_port": hosts_per_leaf + spine_id,
                          "b": spine, "b_port": leaf_id,
                          "rate_pps": slow_links.get((spine, leaf), rate_pps),
                          "delay": delay})

    return {
        "name": name,
        "num_leaves": num_leaves,
        "num_spines": num_spines,
        "hosts_per_leaf": hosts_per_leaf,
        "defaults": {"fabric_rate_pps": rate_pps, "queue_depth_pkts": queue_depth_pkts},
        "switches": switches,
        "hosts": hosts,
        "links": links,
    }


def parse_slow_link(text):
    spine, leaf, rate = text.split(":")
    return (spine, leaf), int(rate)


def main():
    p = argparse.ArgumentParser(description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--leaves", type=int, default=4)
    p.add_argument("--spines", type=int, default=2)
    p.add_argument("--hosts-per-leaf", type=int, default=2)
    p.add_argument("--rate-pps", type=int, default=1000,
                   help="fabric link capacity as bmv2 queue rate (packets/s); "
                        "0 leaves the queue unlimited (controller skips set_queue_rate); "
                        "1000 pps * 1500 B ~= 12 Mbps")
    p.add_argument("--queue-depth", type=int, default=64,
                   help="bmv2 queue depth in packets (defaults.queue_depth_pkts)")
    p.add_argument("--delay", default="0.1ms")
    p.add_argument("--slow-link", action="append", default=[], type=parse_slow_link,
                   metavar="SPINE:LEAF:PPS", help="make one fabric link slower")
    p.add_argument("--name", default=None)
    p.add_argument("-o", "--output", required=True)
    a = p.parse_args()
    if a.rate_pps < 0:
        raise SystemExit("--rate-pps must be >= 0")
    if a.queue_depth < 1:
        raise SystemExit("--queue-depth must be >= 1")
    name = a.name or "leafspine_%dx%d" % (a.leaves, a.spines)
    topo = build(a.leaves, a.spines, a.hosts_per_leaf, a.rate_pps, a.delay,
                 dict(a.slow_link), name, queue_depth_pkts=a.queue_depth)
    with open(a.output, "w") as f:
        json.dump(topo, f, indent=2)
        f.write("\n")
    print("wrote %s (%d switches, %d hosts)" % (a.output, len(topo["switches"]),
                                                len(topo["hosts"])))


if __name__ == "__main__":
    main()
