"""Static forwarding state derived from the topology (installed once at startup)."""
import math

from common import bmv2_cli
from common.topo import Topology
from controller import constants as C
from controller.p4rt import INSERT, MODIFY, SwitchClient

REG_PORT_COST_SHIFT = "port_cost_shift"
MAX_PORT_COST_SHIFT = 8


def set_switch_cfg(client: SwitchClient, topo: Topology, sw: str, mode: str):
    info = topo.switches[sw]
    if info["role"] == "leaf":
        params = {"role": C.ROLE_LEAF, "leaf_id": info["leaf_id"],
                  "first_uplink_port": info["first_uplink_port"]}
    else:
        params = {"role": C.ROLE_SPINE, "leaf_id": 0, "first_uplink_port": 0}
    params.update(lb_mode=C.LB_MODES[mode], my_mac=info["mac"])
    client.write_table(C.TBL_SWITCH_CFG, action="MyIngress.set_switch_cfg",
                       params=params, default=True)


def install_ecmp_buckets(client: SwitchClient, live_ports, update=INSERT):
    """Spread the ECMP_BUCKETS hash buckets round-robin over ``live_ports``.

    Called with INSERT at startup and with MODIFY by failover when the set of
    live uplinks changes.
    """
    if not live_ports:
        raise ValueError("%s: no live uplink" % client.name)
    entries = [
        (C.TBL_ECMP, {"meta.ecmp_bucket": b}, "MyIngress.set_uplink",
         {"port": live_ports[b % len(live_ports)]}, False, update, None)
        for b in range(C.ECMP_BUCKETS)
    ]
    if hasattr(client, "write_table_batch"):
        client.write_table_batch(entries)
    else:
        for table, match, action, params, default, upd, prio in entries:
            client.write_table(table, match=match, action=action, params=params,
                               default=default, update=upd, priority=prio)


def set_leaf_route_port(client: SwitchClient, topo: Topology, dst_leaf: str,
                        port: int, update=MODIFY):
    """Pin traffic for ``dst_leaf``'s /24 to a single uplink ``port``."""
    net, plen = topo.leaf_subnet(dst_leaf).split("/")
    client.write_table(C.TBL_IPV4, match={"hdr.ipv4.dstAddr": (net, int(plen))},
                       action="MyIngress.forward_to_port",
                       params={"port": port}, update=update)


def set_leaf_route_ecmp(client: SwitchClient, topo: Topology, dst_leaf: str,
                        update=MODIFY):
    """Restore ``dst_leaf``'s /24 route back to ECMP / uplink selection."""
    net, plen = topo.leaf_subnet(dst_leaf).split("/")
    client.write_table(C.TBL_IPV4, match={"hdr.ipv4.dstAddr": (net, int(plen))},
                       action="MyIngress.forward_to_leaf",
                       params={"dst_leaf": topo.leaf_id(dst_leaf)}, update=update)


def install_leaf(client: SwitchClient, topo: Topology, leaf: str):
    # local hosts: /32 -> host port
    for h in topo.hosts_of_leaf(leaf):
        info = topo.hosts[h]
        client.write_table(C.TBL_IPV4, match={"hdr.ipv4.dstAddr": (info["ip"], 32)},
                           action="MyIngress.forward_to_host",
                           params={"port": info["port"], "host_mac": info["mac"]})
    # remote leaves: /24 -> pick an uplink
    for other in topo.leaves():
        if other == leaf:
            continue
        net, plen = topo.leaf_subnet(other).split("/")
        client.write_table(C.TBL_IPV4, match={"hdr.ipv4.dstAddr": (net, int(plen))},
                           action="MyIngress.forward_to_leaf",
                           params={"dst_leaf": topo.leaf_id(other)})
    uplink_ports = [port for _, port in topo.uplinks(leaf)]
    install_ecmp_buckets(client, uplink_ports)
    client.write_multicast_group(C.MCAST_GRP_UPLINKS, uplink_ports)


def install_spine(client: SwitchClient, topo: Topology, spine: str):
    leaf_ports = []
    for leaf in topo.leaves():
        port = topo.port_towards(spine, leaf)
        leaf_ports.append(port)
        net, plen = topo.leaf_subnet(leaf).split("/")
        client.write_table(C.TBL_IPV4, match={"hdr.ipv4.dstAddr": (net, int(plen))},
                           action="MyIngress.forward_to_port", params={"port": port})
    client.write_multicast_group(C.MCAST_GRP_LEAVES, leaf_ports)


def apply_queue_rates(clients, topo: Topology):
    """Emulate fabric link capacity with bmv2 egress queue rate (both directions).

    We shape in bmv2 (not with Mininet tc) so that the queue builds *inside*
    the switch and the P4 program can observe it (deq_qdepth).
    """
    depth = int(topo.defaults.get("queue_depth_pkts", 64))
    for sw, client in clients.items():
        bmv2_cli.set_queue_depth(client.thrift_port, depth)
    for link in topo.fabric_links():
        if link.rate_pps:
            bmv2_cli.set_queue_rate(clients[link.a].thrift_port, link.a_port, link.rate_pps)
            bmv2_cli.set_queue_rate(clients[link.b].thrift_port, link.b_port, link.rate_pps)


def compute_port_cost_shifts(topo: Topology):
    """Compute per-port ``port_cost_shift`` values for both ends of fabric links.

    Follows docs/interfaces.md section 5:
      - ``shift = round(log2(max_rate_pps / rate_pps))`` clamped to ``0..8``
      - Unshaped links (``rate_pps`` is ``None`` or ``<= 0``) get ``shift = 0``
      - Host ports are omitted (remain ``0`` in the register)
    """
    fabric_links = topo.fabric_links()
    rates = [link.rate_pps for link in fabric_links if link.rate_pps and link.rate_pps > 0]
    max_rate = max(rates) if rates else 0

    shifts = {}
    for link in fabric_links:
        if not link.rate_pps or link.rate_pps <= 0 or max_rate <= 0:
            shift = 0
        else:
            shift = max(0, min(MAX_PORT_COST_SHIFT,
                               int(round(math.log2(max_rate / link.rate_pps)))))
        shifts[(link.a, link.a_port)] = shift
        shifts[(link.b, link.b_port)] = shift
    return shifts


def apply_port_cost_shifts(clients, topo: Topology, reg_writer=None):
    """Write ``port_cost_shift`` register entries for both ends of fabric links."""
    shifts = compute_port_cost_shifts(topo)
    writer = bmv2_cli.register_write if reg_writer is None else reg_writer

    by_switch = {}
    for (sw, port), shift in sorted(shifts.items()):
        by_switch.setdefault(sw, []).append((port, shift))

    for sw, entries in by_switch.items():
        thrift_port = clients[sw].thrift_port
        for port, shift in entries:
            try:
                writer(thrift_port, REG_PORT_COST_SHIFT, port, shift)
            except RuntimeError as exc:
                if "invalid register" in str(exc).lower():
                    print("[routing] WARN: %s has no %s register (skipping)"
                          % (sw, REG_PORT_COST_SHIFT), flush=True)
                    break
                raise
    return shifts


def set_mode(clients, topo: Topology, mode: str):
    """Switch every switch between ECMP and congestion-aware at runtime."""
    for sw, client in clients.items():
        set_switch_cfg(client, topo, sw, mode)


def install_all(clients, topo: Topology, mode: str, cost_shift: bool = True):
    for sw, client in clients.items():
        set_switch_cfg(client, topo, sw, mode)
        if topo.switches[sw]["role"] == "leaf":
            install_leaf(client, topo, sw)
        else:
            install_spine(client, topo, sw)
    apply_queue_rates(clients, topo)
    if cost_shift:      # False = CA 不知道各 link 容量（E3 的「只看利用率」組）
        apply_port_cost_shifts(clients, topo)

