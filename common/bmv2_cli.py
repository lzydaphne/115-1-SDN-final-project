"""Thin wrapper around ``simple_switch_CLI`` (bmv2 Thrift).

P4Runtime on bmv2 cannot set queue rates, and register reads/writes are simpler
over Thrift, so the controller, monitor, and runtime CLI use this module.
"""
import re
import subprocess


def run_cli(thrift_port, commands, timeout=10):
    """Run CLI commands (list of str) on one switch and return stdout."""
    script = "\n".join(commands) + "\n"
    out = subprocess.run(["simple_switch_CLI", "--thrift-port", str(thrift_port)],
                         input=script, capture_output=True, text=True, timeout=timeout)
    if out.returncode != 0:
        raise RuntimeError("simple_switch_CLI failed (rc=%d): %s"
                           % (out.returncode, out.stderr.strip() or out.stdout.strip()))
    return out.stdout


def set_queue_rate(thrift_port, port, rate_pps):
    return run_cli(thrift_port, ["set_queue_rate %d %d" % (rate_pps, port)])


def set_queue_depth(thrift_port, depth_pkts, port=None):
    cmd = "set_queue_depth %d" % depth_pkts if port is None else \
          "set_queue_depth %d %d" % (depth_pkts, port)
    return run_cli(thrift_port, [cmd])


_REG_RE = re.compile(r"=\s*([0-9,\s-]+)$", re.M)
_REG_SINGLE_RE = re.compile(r"\[\d+\]\s*=\s*(-?\d+)")


def _parse_register_array(output, register):
    pat = re.compile(r"(?:^|[\s.])%s\s*=\s*([0-9,\s-]+)$" % re.escape(register), re.M)
    m = pat.search(output) or _REG_RE.search(output)
    if not m:
        raise RuntimeError("cannot parse register_read %s output:\n%s" % (register, output))
    return [int(x) for x in m.group(1).replace(" ", "").split(",") if x]


def register_read_all(thrift_port, register):
    """Return the whole register array as a list of ints."""
    out = run_cli(thrift_port, ["register_read %s" % register])
    return _parse_register_array(out, register)


def register_read_many(thrift_port, registers):
    """Read multiple register arrays in a single ``simple_switch_CLI`` call."""
    if not registers:
        return {}
    out = run_cli(thrift_port, ["register_read %s" % reg for reg in registers])
    return {reg: _parse_register_array(out, reg) for reg in registers}


def register_read(thrift_port, register, index):
    """Read a single register element at ``index`` and return it as int."""
    out = run_cli(thrift_port, ["register_read %s %d" % (register, int(index))])
    m = _REG_SINGLE_RE.search(out)
    if not m:
        raise RuntimeError("cannot parse register_read %s %s output:\n%s"
                           % (register, index, out))
    return int(m.group(1))


def register_write(thrift_port, register, index, value):
    """Write ``value`` into ``register[index]`` over Thrift CLI."""
    out = run_cli(thrift_port, ["register_write %s %d %d"
                                % (register, int(index), int(value))])
    if "Invalid" in out or "Error" in out:
        raise RuntimeError("register_write %s %s %s failed:\n%s"
                           % (register, index, value, out))
    return out


def register_reset(thrift_port, register):
    """Reset all elements of ``register`` to 0."""
    out = run_cli(thrift_port, ["register_reset %s" % register])
    if "Invalid" in out or "Error" in out:
        raise RuntimeError("register_reset %s failed:\n%s" % (register, out))
    return out
