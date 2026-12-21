#!/usr/bin/env python3
"""Build the Mininet + bmv2 network described by a topology JSON.

Switches start with ``--no-p4``; the controller (controller/main.py) pushes the
P4 pipeline, table entries, multicast groups and queue rates afterwards.

Interactive use (needs root):
  sudo python3 -m topology.network --topo configs/topologies/leafspine_4x2.json
  sudo python3 -m topology.network --topo ... --controller --mode ecmp

Programmatic use: see experiments/run_experiment.py.
"""
import argparse
import json
import os
import subprocess
import sys
import time

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "third_party", "p4utils"))
sys.path.insert(0, REPO)

from mininet.cli import CLI  # noqa: E402
from mininet.link import TCLink  # noqa: E402
from mininet.log import setLogLevel  # noqa: E402
from mininet.net import Mininet  # noqa: E402
from mininet.topo import Topo  # noqa: E402
from p4_mininet import P4Host  # noqa: E402
from p4runtime_switch import P4RuntimeSwitch  # noqa: E402

from common.topo import Topology  # noqa: E402

CPU_PORT = 255
DEFAULT_RUN_DIR = os.path.join(REPO, "run")
DEFAULT_LOG_DIR = os.path.join(REPO, "logs")


def switch_class(bmv2_exe, log_dir, debug, pcap_dir):
    class ConfiguredSwitch(P4RuntimeSwitch):
        def __init__(self, name, **kwargs):
            # 2 priority queues per port: probes use priority 1 so they do not consume the
            # data queue's set_queue_rate budget (see p4src/lb.p4, "probe priority")
            kwargs.update(sw_path=bmv2_exe, json_path=None, cpu_port=CPU_PORT, priority_queues=2,
                          log_console=debug, pcap_dump=pcap_dir or False,
                          log_file=os.path.join(log_dir, "%s.log" % name))
            P4RuntimeSwitch.__init__(self, name, **kwargs)
    return ConfiguredSwitch


class LeafSpineTopo(Topo):
    def build(self, topo: Topology):
        for sw in topo.switches:
            self.addSwitch(sw)
        for h in topo.host_names():
            info = topo.hosts[h]
            self.addHost(h, ip=info["ip"] + "/32", mac=info["mac"])
        for link in topo.links:
            opts = {"delay": link.delay} if link.delay and link.delay != "0ms" else {}
            if link.is_fabric():
                self.addLink(link.a, link.b, port1=link.a_port, port2=link.b_port, **opts)
            else:  # host -- leaf
                self.addLink(link.a, link.b, port2=link.b_port, **opts)


def configure_hosts(net, topo: Topology):
    """/32 address + everything routed via the leaf gateway (static ARP)."""
    for h in topo.host_names():
        info = topo.hosts[h]
        gw_mac = topo.switches[info["leaf"]]["mac"]
        node = net.get(h)
        node.cmd("ip route add %s dev eth0" % info["gw_ip"])
        node.cmd("ip route add default via %s dev eth0" % info["gw_ip"])
        node.cmd("arp -i eth0 -s %s %s" % (info["gw_ip"], gw_mac))


def write_switch_info(net, topo: Topology, run_dir):
    os.makedirs(run_dir, exist_ok=True)
    info = {}
    for sw in topo.switches:
        node = net.get(sw)
        info[sw] = {"grpc_port": node.grpc_port, "thrift_port": node.thrift_port,
                    "device_id": node.device_id}
    path = os.path.join(run_dir, "switches.json")
    with open(path, "w") as f:
        json.dump(info, f, indent=2)
    return path


def build_network(topo: Topology, bmv2_exe="simple_switch_grpc", log_dir=DEFAULT_LOG_DIR,
                  run_dir=DEFAULT_RUN_DIR, debug=False, pcap_dir=None):
    os.makedirs(log_dir, exist_ok=True)
    net = Mininet(topo=LeafSpineTopo(topo=topo), link=TCLink, host=P4Host,
                  switch=switch_class(bmv2_exe, log_dir, debug, pcap_dir),
                  controller=None, autoSetMacs=False)
    net.start()
    time.sleep(1)
    configure_hosts(net, topo)
    write_switch_info(net, topo, run_dir)
    return net


def start_controller(topo_path, mode, run_dir, log_dir, extra_args=()):
    """Start controller/main.py and block until it prints READY."""
    log = open(os.path.join(log_dir, "controller.log"), "w")
    cmd = [sys.executable, "-u", "-m", "controller.main", "--topo", topo_path,
           "--switches", os.path.join(run_dir, "switches.json"), "--mode", mode]
    cmd += list(extra_args)
    proc = subprocess.Popen(cmd, cwd=REPO, stdout=subprocess.PIPE,
                            stderr=subprocess.STDOUT, text=True)
    for line in proc.stdout:
        log.write(line)
        log.flush()
        if line.strip() == "READY":
            break
    else:
        raise RuntimeError("controller exited before READY, see %s" % log.name)

    def pump():
        for rest in proc.stdout:
            log.write(rest)
            log.flush()
    import threading
    threading.Thread(target=pump, daemon=True).start()
    return proc


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--topo", default="configs/topologies/leafspine_4x2.json")
    p.add_argument("--bmv2", default="simple_switch_grpc")
    p.add_argument("--controller", action="store_true", help="also start controller/main.py")
    p.add_argument("--mode", default="ecmp", choices=["ecmp", "flowlet", "ca"])
    p.add_argument("--debug", action="store_true", help="bmv2 --log-console (slow!)")
    p.add_argument("--smoke", action="store_true",
                   help="non-interactive: start controller, pingall, exit 1 on loss")
    a = p.parse_args()

    setLogLevel("info")
    topo = Topology.load(a.topo)
    net = build_network(topo, a.bmv2, debug=a.debug)
    ctrl = None
    rc = 0
    try:
        if a.controller or a.smoke:
            ctrl = start_controller(os.path.abspath(a.topo), a.mode, DEFAULT_RUN_DIR,
                                    DEFAULT_LOG_DIR)
            print("controller ready (log: logs/controller.log)")
        if a.smoke:
            loss = net.pingAll(timeout=2)
            rc = 0 if loss == 0 else 1
        else:
            CLI(net)
    finally:
        if ctrl:
            ctrl.terminate()
        net.stop()
    sys.exit(rc)


if __name__ == "__main__":
    main()
