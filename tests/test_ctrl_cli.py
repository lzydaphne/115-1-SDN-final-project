"""Unit tests for Role B runtime control CLI and bmv2_cli register helpers (T13).

Needs no root, Mininet, or bmv2: ``python3 -m pytest tests/test_ctrl_cli.py -q``.
"""
import json
import os
import sys
import time

import pytest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, REPO)

from common import bmv2_cli  # noqa: E402
from controller import cli, constants as C  # noqa: E402


def test_bmv2_cli_register_helpers(monkeypatch):
    calls = []

    def fake_run_cli(thrift_port, commands, timeout=10):
        calls.append((thrift_port, list(commands)))
        cmd = commands[0]
        if len(commands) > 1:
            return (
                "RuntimeCmd: port_util= 0, 1, 2, 3\n"
                "RuntimeCmd: best_hop= 0, 4, 3\n"
            )
        if cmd == "register_read path_ts 8":
            return "RuntimeCmd: path_ts[8]= 123456\n"
        if cmd == "register_read port_util":
            return "RuntimeCmd: port_util= 0, 10, 20\n"
        if cmd.startswith("register_write ") or cmd.startswith("register_reset "):
            return "RuntimeCmd: \n"
        raise AssertionError("unexpected command: %s" % cmd)

    monkeypatch.setattr(bmv2_cli, "run_cli", fake_run_cli)

    assert bmv2_cli.register_read(9090, "path_ts", 8) == 123456
    assert bmv2_cli.register_read_all(9090, "port_util") == [0, 10, 20]
    many = bmv2_cli.register_read_many(9090, ["port_util", "best_hop"])
    assert many == {"port_util": [0, 1, 2, 3], "best_hop": [0, 4, 3]}
    bmv2_cli.register_write(9090, "port_util", 3, 99)
    bmv2_cli.register_reset(9090, "port_util")
    assert calls[-2] == (9090, ["register_write port_util 3 99"])
    assert calls[-1] == (9090, ["register_reset port_util"])


def test_bmv2_cli_error_handling(monkeypatch):
    monkeypatch.setattr(bmv2_cli, "run_cli", lambda tp, cmds, timeout=10: "Invalid register name\n")
    with pytest.raises(RuntimeError):
        bmv2_cli.register_read(9090, "bad_reg", 0)
    with pytest.raises(RuntimeError):
        bmv2_cli.register_write(9090, "bad_reg", 0, 1)
    with pytest.raises(RuntimeError):
        bmv2_cli.register_reset(9090, "bad_reg")


def test_read_counters_snapshot():
    class DummyClient:
        def __init__(self, data):
            self._data = data

        def read_counter(self, name):
            return self._data.get(name, {})

    clients = {
        "leaf1": DummyClient({
            C.CTR_EGRESS: {1: (0, 0), 3: (10, 12000)},
            C.CTR_UPLINK_CHOICE: {3: (10, 12000)},
            C.CTR_EVENTS: {3: (5, 0), 4: (2, 0), 5: (0, 0)},
        }),
    }
    snap = cli.read_counters_snapshot(clients, switch="leaf1", counter="all")
    assert snap["leaf1"][C.CTR_EGRESS] == {"3": {"packets": 10, "bytes": 12000}}
    assert snap["leaf1"][C.CTR_EVENTS] == {"probe_rx": 5, "probe_origin": 2}


def test_control_server_and_cli_commands(tmp_path, capsys, monkeypatch):
    switches_path = str(tmp_path / "switches.json")
    with open(switches_path, "w") as f:
        json.dump({"leaf1": {"grpc_port": 50051, "thrift_port": 9090, "device_id": 0}}, f)

    state = {"mode": "ecmp", "probes_active": False}

    def handler(req):
        if req["cmd"] == "status":
            return {"ok": True, "mode": state["mode"],
                    "probes_active": state["probes_active"], "switches": ["leaf1"]}
        if req["cmd"] == "set_mode":
            state["mode"] = req["mode"]
            state["probes_active"] = (req["mode"] == "ca")
            return {"ok": True, "mode": state["mode"], "switch": req.get("switch") or "all"}
        if req["cmd"] == "counters":
            return {"ok": True, "counters": {"leaf1": {C.CTR_EVENTS: {"probe_rx": 7}}}}
        return {"ok": False, "error": "unknown"}

    srv = cli.ControlServer("127.0.0.1:0", handler)
    srv.start()
    try:
        cli.main(["--ctrl-addr", srv.addr, "--json", "status"])
        st = json.loads(capsys.readouterr().out)
        assert st["mode"] == "ecmp" and st["probes_active"] is False

        cli.main(["--ctrl-addr", srv.addr, "--json", "set-mode", "ca"])
        res = json.loads(capsys.readouterr().out)
        assert res["mode"] == "ca" and state["probes_active"] is True

        cli.main(["--ctrl-addr", srv.addr, "--json", "counters", "--counter", "events"])
        ctrs = json.loads(capsys.readouterr().out)
        assert ctrs["leaf1"][C.CTR_EVENTS]["probe_rx"] == 7
    finally:
        srv.stop()
        srv.join(timeout=2)

    # Register CLI subcommands (mocked bmv2_cli)
    monkeypatch.setattr(bmv2_cli, "register_read", lambda tp, r, idx: 42 if (tp, r, idx) == (9090, "port_util", 3) else 0)
    monkeypatch.setattr(bmv2_cli, "register_write", lambda tp, r, idx, val: "")
    monkeypatch.setattr(bmv2_cli, "register_reset", lambda tp, r: "")

    cli.main(["--switches", switches_path, "--json", "reg-read", "leaf1", "port_util", "--index", "3"])
    assert json.loads(capsys.readouterr().out)["value"] == 42

    cli.main(["--switches", switches_path, "--json", "reg-write", "leaf1", "port_util", "3", "77"])
    assert json.loads(capsys.readouterr().out)["value"] == 77

    cli.main(["--switches", switches_path, "--json", "reg-reset", "leaf1", "port_util"])
    assert json.loads(capsys.readouterr().out)["ok"] is True
