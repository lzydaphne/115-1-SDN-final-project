"""Thin wrapper around ``simple_switch_CLI`` (bmv2 Thrift).

P4Runtime on bmv2 cannot set queue rates, and register reads are simpler over
Thrift, so the controller and monitor use this for those two things.
"""
import re
import subprocess


def run_cli(thrift_port, commands, timeout=10):
    """Run CLI commands (list of str) on one switch and return stdout."""
    script = "\n".join(commands) + "\n"
    out = subprocess.run(["simple_switch_CLI", "--thrift-port", str(thrift_port)],
                         input=script, capture_output=True, text=True, timeout=timeout)
    return out.stdout


def set_queue_rate(thrift_port, port, rate_pps):
    return run_cli(thrift_port, ["set_queue_rate %d %d" % (rate_pps, port)])


def set_queue_depth(thrift_port, depth_pkts, port=None):
    cmd = "set_queue_depth %d" % depth_pkts if port is None else \
          "set_queue_depth %d %d" % (depth_pkts, port)
    return run_cli(thrift_port, [cmd])


_REG_RE = re.compile(r"=\s*([0-9,\s-]+)$", re.M)


def register_read_all(thrift_port, register):
    """Return the whole register array as a list of ints."""
    out = run_cli(thrift_port, ["register_read %s" % register])
    m = _REG_RE.search(out)
    if not m:
        raise RuntimeError("cannot parse register_read %s output:\n%s" % (register, out))
    return [int(x) for x in m.group(1).replace(" ", "").split(",") if x]
