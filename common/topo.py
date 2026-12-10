"""Topology model shared by the network runner, controller, workload and analysis.

The single source of truth is a JSON file under ``configs/topologies/``
(schema in docs/interfaces.md). Every module loads it through this class
instead of hard-coding names, ports or IPs.
"""
import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional


@dataclass
class Link:
    a: str
    b: str
    a_port: Optional[int] = None   # None for the host side (host intf is always eth0)
    b_port: Optional[int] = None
    rate_pps: Optional[int] = None  # bmv2 egress queue rate on both ends (None = unlimited)
    delay: str = "0ms"

    def is_fabric(self):
        return self.a_port is not None and self.b_port is not None


@dataclass
class Topology:
    name: str
    num_leaves: int
    num_spines: int
    hosts_per_leaf: int
    switches: Dict[str, dict]
    hosts: Dict[str, dict]
    links: List[Link]
    defaults: Dict[str, object] = field(default_factory=dict)
    path: Optional[str] = None

    # ------------------------------------------------------------------ load
    @classmethod
    def load(cls, path):
        with open(path) as f:
            raw = json.load(f)
        links = [Link(**link) for link in raw["links"]]
        return cls(name=raw["name"], num_leaves=raw["num_leaves"],
                   num_spines=raw["num_spines"],
                   hosts_per_leaf=raw["hosts_per_leaf"],
                   switches=raw["switches"], hosts=raw["hosts"], links=links,
                   defaults=raw.get("defaults", {}), path=str(Path(path)))

    # --------------------------------------------------------------- queries
    def leaves(self):
        return sorted((n for n, s in self.switches.items() if s["role"] == "leaf"),
                      key=lambda n: self.switches[n]["leaf_id"])

    def spines(self):
        return sorted((n for n, s in self.switches.items() if s["role"] == "spine"),
                      key=lambda n: self.switches[n]["spine_id"])

    def host_names(self):
        return sorted(self.hosts, key=lambda h: (self.hosts[h]["leaf"], self.hosts[h]["port"]))

    def hosts_of_leaf(self, leaf):
        return [h for h in self.host_names() if self.hosts[h]["leaf"] == leaf]

    def leaf_id(self, leaf):
        return self.switches[leaf]["leaf_id"]

    def leaf_by_id(self, leaf_id):
        for n in self.leaves():
            if self.switches[n]["leaf_id"] == leaf_id:
                return n
        raise KeyError(leaf_id)

    def leaf_subnet(self, leaf):
        """/24 of all hosts under ``leaf``, e.g. ``10.0.1.0/24``."""
        return "10.0.%d.0/24" % self.leaf_id(leaf)

    def fabric_links(self):
        return [link for link in self.links if link.is_fabric()]

    def port_towards(self, sw, neighbor):
        """Port on ``sw`` that connects to ``neighbor`` (switch or host)."""
        for link in self.links:
            if link.a == sw and link.b == neighbor:
                return link.a_port
            if link.b == sw and link.a == neighbor:
                return link.b_port
        raise KeyError("%s is not connected to %s" % (sw, neighbor))

    def uplinks(self, leaf):
        """[(spine_name, port_on_leaf)] ordered by spine id."""
        return [(sp, self.port_towards(leaf, sp)) for sp in self.spines()]

    def find_link(self, n1, n2):
        for link in self.links:
            if {link.a, link.b} == {n1, n2}:
                return link
        raise KeyError("no link %s-%s" % (n1, n2))

    @staticmethod
    def intf_name(node, port):
        """Mininet interface name for ``node``'s ``port``."""
        return "%s-eth%d" % (node, port)
