"""Unit tests for controller/dashboard.py (T42).  No root / Mininet / bmv2 needed."""
import http.client
import json
import os
import socket
import sys
import threading
import time
import urllib.error
import urllib.request

import pytest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, REPO)

from common.topo import Topology  # noqa: E402
from controller import dashboard as D  # noqa: E402

TOPO_PATH = os.path.join(REPO, "configs", "topologies", "leafspine_4x2.json")


@pytest.fixture(scope="module")
def topo():
    return Topology.load(TOPO_PATH)


def write(path, text, mode="a"):
    with open(path, mode, newline="") as f:
        f.write(text)


# ------------------------------------------------------------------- CsvTail
def test_csv_tail_incremental_and_partial_line(tmp_path):
    p = tmp_path / "port_stats.csv"
    tail = D.CsvTail(str(p))
    assert tail.poll() == ([], False)            # missing file is fine
    write(p, "time_s,switch,port,tx_packets,tx_bytes\n0.5,leaf1,3,10,1000\n0.5,leaf1,4,")
    rows, reset = tail.poll()
    assert not reset
    assert rows == [{"time_s": "0.5", "switch": "leaf1", "port": "3",
                     "tx_packets": "10", "tx_bytes": "1000"}]
    write(p, "5,500\n")                          # finish the partial line
    rows, _ = tail.poll()
    assert [r["port"] for r in rows] == ["4"]
    assert tail.poll() == ([], False)


def test_csv_tail_detects_truncation(tmp_path):
    p = tmp_path / "lb_events.csv"
    write(p, "time_s,switch,event,packets\n0.5,leaf1,probe_rx,1\n1.0,leaf1,probe_rx,2\n", "w")
    tail = D.CsvTail(str(p))
    assert len(tail.poll()[0]) == 2
    write(p, "time_s,switch,event,packets\n", "w")   # new controller run truncates
    rows, reset = tail.poll()
    assert reset and rows == []
    write(p, "0.5,leaf2,probe_rx,7\n")
    rows, reset = tail.poll()
    assert not reset and rows[0]["switch"] == "leaf2"


# -------------------------------------------------------------------- state
def port_row(t, sw, port, pkts, nbytes):
    return {"time_s": str(t), "switch": sw, "port": str(port),
            "tx_packets": str(pkts), "tx_bytes": str(nbytes)}


def test_port_rates_and_uplink_labels(topo):
    st = D.DashboardState(D.Labels(topo))
    st.ingest_ports([port_row(0.5, "leaf1", 3, 100, 10000), port_row(0.5, "leaf1", 1, 5, 500)])
    st.ingest_ports([port_row(1.0, "leaf1", 3, 150, 15000)])
    snap = st.snapshot()
    ports = {p["port"]: p for p in snap["switches"]["leaf1"]["ports"]}
    assert ports[3]["pps"] == pytest.approx(100.0)
    assert ports[3]["kbps"] == pytest.approx(80.0)      # 5000 B / 0.5 s * 8 / 1000
    assert ports[3]["uplink"] and ports[3]["peer"] == "spine1"
    assert not ports[1]["uplink"] and ports[1]["peer"] == "h11"
    assert ports[1]["pps"] is None                     # only one sample so far
    assert ports[3]["history"] == [100.0]


def test_counter_reset_and_monitor_restart(topo):
    st = D.DashboardState(D.Labels(topo))
    st.ingest_ports([port_row(5.0, "leaf1", 3, 100, 1000), port_row(5.5, "leaf1", 3, 50, 500)])
    assert st.ports[("leaf1", 3)]["pps"] is None        # counter went down: no negative rate
    st.ingest_ports([port_row(0.5, "leaf2", 4, 1, 10)])  # time_s jumped back: new run
    assert ("leaf1", 3) not in st.ports and ("leaf2", 4) in st.ports


def test_streams_do_not_reset_each_other(topo):
    """One poll reads port_stats.csv up to t=12 and then lb_events.csv from t=0.5."""
    st = D.DashboardState(D.Labels(topo))
    st.ingest_ports([port_row(t, "leaf1", 3, int(t * 100), int(t * 1000))
                     for t in (0.5, 6.0, 12.0)])
    st.ingest_events([{"time_s": "0.5", "switch": "leaf1", "event": "probe_rx", "packets": "1"}])
    assert st.ports[("leaf1", 3)]["pps"] == pytest.approx(100.0)
    assert st.sample_time == 12.0


def test_event_rates(topo):
    st = D.DashboardState(D.Labels(topo))
    ev = {"switch": "leaf1", "event": "new_flowlet"}
    st.ingest_events([dict(ev, time_s="0.5", packets="10"), dict(ev, time_s="1.5", packets="30")])
    snap = st.snapshot()
    assert snap["events"]["leaf1"]["new_flowlet"] == {"packets": 30, "rate": pytest.approx(20.0)}
    assert snap["event_names"][:6] == ["new_flowlet", "all_stale", "failover_repin",
                                       "probe_rx", "probe_origin", "no_route"]


def test_registers_best_hop_changes(topo):
    st = D.DashboardState(D.Labels(topo))
    rows = [{"time_s": "1.0", "switch": "leaf1", "register": "best_hop", "index": "2",
             "key": "dst=leaf2", "value": "3"},
            {"time_s": "1.0", "switch": "leaf1", "register": "best_util", "index": "2",
             "key": "dst=leaf2", "value": "7"},
            {"time_s": "1.0", "switch": "leaf1", "register": "path_util", "index": "17",
             "key": "dst=leaf2,uplink=4", "value": "9"},
            {"time_s": "1.0", "switch": "spine1", "register": "port_util", "index": "1",
             "key": "port=1", "value": "4"}]
    st.ingest_registers([dict(rows[0], time_s="0.5", value="0")])   # not set yet
    st.ingest_registers(rows)                                        # 0 -> 3: convergence
    st.ingest_registers([dict(rows[0], time_s="2.0", value="4")])    # 3 -> 4: a real switch
    snap = st.snapshot()
    regs = snap["registers"]
    assert regs["best_hop"]["leaf1"] == [{"dst": "leaf2", "port": 4, "spine": "spine2", "util": 7}]
    assert regs["path_util"]["leaf1"] == [{"dst": "leaf2", "uplink": 4, "spine": "spine2",
                                          "value": 9}]
    assert regs["port_util"]["spine1"] == [{"port": 1, "peer": "leaf1", "value": 4}]
    chg = snap["best_hop_changes"]
    assert len(chg) == 1 and chg[0]["old_label"] == "spine1" and chg[0]["new_label"] == "spine2"


def test_failover_rows_and_link_state(topo):
    st = D.DashboardState(D.Labels(topo))
    st.ingest_failover([
        {"event": "down", "link": "leaf1-spine1", "detector": "counter", "fault_time_s": "",
         "detect_time_s": "100.0", "update_done_time_s": "100.02", "update_ms": "20.0",
         "affected_switches": "leaf1;leaf2"}])
    snap = st.snapshot()
    assert snap["failover"][0]["fault_time_s"] is None
    assert snap["failover"][0]["affected_switches"] == ["leaf1", "leaf2"]
    assert snap["link_states"] == {"leaf1-spine1": "down"}
    st.ingest_failover([dict(event="up", link="leaf1-spine1", detector="counter",
                             detect_time_s="105", update_ms="9", affected_switches="leaf1")])
    assert st.snapshot()["link_states"] == {"leaf1-spine1": "up"}


# ---------------------------------------------------------------- registers
def test_expand_registers_matches_t41_layout(topo):
    regs = {"port_util": [0] * 32, "path_util": [0] * 128, "best_hop": [0] * 16,
            "best_util": [0] * 16}
    regs["port_util"][3] = 5
    regs["path_util"][2 * 8 + 1] = 11          # dst leaf2 via uplink index 1 (port 4)
    regs["best_hop"][2] = 4
    rows = D.expand_registers("leaf1", regs, topo)
    by = {(r["register"], r["key"]): r for r in rows}
    assert by[("port_util", "port=3")]["value"] == 5
    assert by[("path_util", "dst=leaf2,uplink=4")]["value"] == 11
    assert by[("path_util", "dst=leaf2,uplink=4")]["index"] == 17
    assert by[("best_hop", "dst=leaf2")]["value"] == 4
    assert not any("dst=leaf1" in k for _, k in by)      # no self destination
    spine_rows = D.expand_registers("spine1", {"port_util": [0, 1, 2, 3, 4, 0]}, topo)
    assert [r["key"] for r in spine_rows] == ["port=1", "port=2", "port=3", "port=4"]


def test_parse_register_dump():
    out = ("Obtaining JSON from switch...\nDone\nControl utility for runtime P4 table "
           "manipulation\nRuntimeCmd: register_read port_util\nport_util= 0, 3, 0\n"
           "RuntimeCmd: register_read best_hop\nbest_hop= 0, 0, 4\nRuntimeCmd: \n")
    assert D.parse_register_dump(out, ["port_util", "best_hop"]) == {
        "port_util": [0, 3, 0], "best_hop": [0, 0, 4]}


def test_thrift_source_isolates_switch_errors(tmp_path, topo):
    sw = tmp_path / "switches.json"
    sw.write_text(json.dumps({"leaf1": {"thrift_port": 9090}, "spine1": {"thrift_port": 9094}}))
    calls = []

    def reader(port, regs):
        calls.append((port, tuple(regs)))
        if port == 9094:
            raise RuntimeError("switch down")
        return {"best_hop": [0, 0, 3] + [0] * 13}

    src = D.ThriftRegisterSource(topo, str(sw), reader=reader)
    rows = src.poll()
    assert (9090, D.LEAF_REGISTERS) in calls and (9094, D.SPINE_REGISTERS) in calls
    assert any(r["key"] == "dst=leaf2" and r["value"] == 3 for r in rows)
    assert "spine1" in src.errors


def test_background_register_source_hands_out_each_batch_once():
    class Src:
        errors = {}
        n = 0

        def poll(self):
            Src.n += 1
            return [{"switch": "leaf1", "register": "best_hop", "index": 2,
                     "key": "dst=leaf2", "value": Src.n}]

    bg = D.BackgroundRegisterSource(Src(), interval_s=0.01)
    assert bg.poll() is None
    bg.start()
    deadline = time.time() + 2
    rows = None
    while rows is None and time.time() < deadline:
        rows = bg.poll()
        time.sleep(0.01)
    bg.active.clear()
    time.sleep(0.05)
    bg.poll()                     # drain anything polled before the pause took effect
    n_paused = Src.n
    time.sleep(0.05)
    bg.stop()
    bg.join(2)
    assert rows and rows[0]["value"] >= 1
    assert Src.n == n_paused      # paused while register_stats.csv is being used


# ------------------------------------------------------------------ control
class FakeController(threading.Thread):
    """Speaks the T13 JSON-line control protocol."""

    def __init__(self):
        super().__init__(daemon=True)
        self.sock = socket.socket()
        self.sock.bind(("127.0.0.1", 0))
        self.sock.listen(4)
        self.sock.settimeout(0.2)
        self.addr = "127.0.0.1:%d" % self.sock.getsockname()[1]
        self.mode = "ecmp"
        self.requests = []
        self.stop_event = threading.Event()

    def handle(self, req):
        self.requests.append(req)
        if req["cmd"] == "status":
            return {"ok": True, "mode": self.mode, "probes_active": self.mode == "ca",
                    "switches": ["leaf1", "spine1"]}
        if req["cmd"] == "set_mode":
            if req["mode"] not in ("ecmp", "flowlet", "ca"):
                return {"ok": False, "error": "invalid mode"}
            self.mode = req["mode"]
            return {"ok": True, "mode": self.mode, "switch": req.get("switch") or "all"}
        return {"ok": False, "error": "unknown cmd"}

    def run(self):
        while not self.stop_event.is_set():
            try:
                conn, _ = self.sock.accept()
            except socket.timeout:
                continue
            except OSError:
                break
            with conn:
                line = conn.makefile("r").readline()
                conn.sendall((json.dumps(self.handle(json.loads(line))) + "\n").encode())

    def stop(self):
        self.stop_event.set()
        self.sock.close()


@pytest.fixture
def fake_ctrl():
    srv = FakeController()
    srv.start()
    yield srv
    srv.stop()


def free_addr():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    addr = "127.0.0.1:%d" % s.getsockname()[1]
    s.close()
    return addr


def test_control_client_status_and_set_mode(fake_ctrl):
    cli = D.ControlClient(fake_ctrl.addr)
    st = cli.status()
    assert st["available"] and st["mode"] == "ecmp"
    assert cli.set_mode("ca")["mode"] == "ca"
    assert cli.status()["probes_active"] is True
    with pytest.raises(RuntimeError):
        cli.set_mode("bogus")


def test_control_client_unavailable_never_raises():
    st = D.ControlClient(free_addr(), timeout=0.3).status()
    assert st["available"] is False and "error" in st


# ---------------------------------------------------------------- dashboard
def make_run_dir(path):
    write(path / "port_stats.csv", "time_s,switch,port,tx_packets,tx_bytes\n"
          "0.5,leaf1,3,10,1000\n1.0,leaf1,3,60,6000\n0.5,spine1,1,4,400\n", "w")
    write(path / "lb_events.csv", "time_s,switch,event,packets\n0.5,leaf1,probe_rx,3\n", "w")
    write(path / "failover.csv", ",".join(
        ["event", "link", "detector", "fault_time_s", "detect_time_s", "update_done_time_s",
         "update_ms", "affected_switches"]) + "\ndown,leaf1-spine1,counter,,1.0,1.01,10.0,leaf1\n",
        "w")


def test_dashboard_snapshot_read_only(tmp_path, topo):
    make_run_dir(tmp_path)
    dash = D.Dashboard(str(tmp_path), topo=topo,
                       control=D.ControlClient(free_addr(), timeout=0.3))
    dash.poll()
    snap = dash.snapshot()
    json.dumps(snap)                                       # must be JSON serialisable
    assert snap["control"]["available"] is False
    assert "read-only" in snap["control"]["hint"]
    assert snap["files"]["port_stats.csv"] and not snap["files"]["register_stats.csv"]
    assert snap["register_source"] is None
    assert snap["switch_order"][:1] == ["leaf1"]
    assert snap["link_states"] == {"leaf1-spine1": "down"}
    with pytest.raises(PermissionError):
        dash.set_mode("ca")
    text = D.render_text(snap)
    assert "leaf1" in text and "->spine1" in text and "read-only" in text


def test_dashboard_no_control_flag(tmp_path, topo):
    dash = D.Dashboard(str(tmp_path), topo=topo, control=None)
    dash.poll()
    snap = dash.snapshot()
    assert "--no-control" in snap["control"]["hint"]


def test_render_text_shows_dre_bytes_unit(tmp_path, topo):
    make_run_dir(tmp_path)
    write(
        tmp_path / "register_stats.csv",
        "time_s,switch,register,index,key,value\n"
        "1.0,leaf1,port_util,3,port=3,98292\n"
        "1.0,leaf1,path_util,17,\"dst=leaf2,uplink=4\",156180\n",
        "w",
    )
    dash = D.Dashboard(str(tmp_path), topo=topo, control=None)
    dash.poll()
    text = D.render_text(dash.snapshot())
    assert "DRE bytes" in text
    assert "port_util p3=98292" in text
    assert "path_util leaf2/spine2=156180" in text
    with pytest.raises(PermissionError):
        dash.set_mode("ca")
    with pytest.raises(ValueError):
        dash.set_mode("nope")


def test_dashboard_prefers_register_csv_over_thrift(tmp_path, topo):
    make_run_dir(tmp_path)

    class Src:
        errors = {}
        polled = 0

        def poll(self):
            Src.polled += 1
            return [{"switch": "leaf1", "register": "best_hop", "index": 2,
                     "key": "dst=leaf2", "value": 3}]

    dash = D.Dashboard(str(tmp_path), topo=topo, register_source=Src())
    dash.poll()
    assert Src.polled == 1 and dash.snapshot()["register_source"] == "thrift"
    write(tmp_path / "register_stats.csv", "time_s,switch,register,index,key,value\n"
          "1.0,leaf1,best_hop,2,dst=leaf2,4\n", "w")
    dash.poll()
    snap = dash.snapshot()
    assert Src.polled == 1 and snap["register_source"] == "csv"
    assert snap["registers"]["best_hop"]["leaf1"][0]["spine"] == "spine2"


# --------------------------------------------------------------------- HTTP
@pytest.fixture
def http_dash(tmp_path, topo, fake_ctrl):
    make_run_dir(tmp_path)
    dash = D.Dashboard(str(tmp_path), topo=topo, control=D.ControlClient(fake_ctrl.addr))
    dash.poll()
    srv = D.make_server(dash, "127.0.0.1", 0)
    th = threading.Thread(target=srv.serve_forever, daemon=True)
    th.start()
    yield "http://127.0.0.1:%d" % srv.server_address[1], fake_ctrl
    srv.shutdown()
    srv.server_close()


def post(url, body, ctype="application/json"):
    req = urllib.request.Request(url, data=json.dumps(body).encode(), method="POST",
                                 headers={"Content-Type": ctype})
    try:
        with urllib.request.urlopen(req, timeout=5) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read())


def test_http_index_and_state(http_dash):
    base, _ = http_dash
    with urllib.request.urlopen(base + "/", timeout=5) as r:
        html = r.read().decode()
        assert r.headers["Content-Type"].startswith("text/html")
    assert "/api/state" in html and "/api/mode" in html
    assert "port_util (DRE bytes)" in html
    assert "DRE cost bytes" in html
    assert "queue depth" not in html
    with urllib.request.urlopen(base + "/api/state", timeout=5) as r:
        snap = json.loads(r.read())
    assert snap["control"]["available"] and snap["control"]["mode"] == "ecmp"
    assert snap["modes"] == ["ecmp", "flowlet", "ca"]
    with pytest.raises(urllib.error.HTTPError) as ei:
        urllib.request.urlopen(base + "/nope", timeout=5)
    assert ei.value.code == 404


def test_http_set_mode(http_dash):
    base, ctrl = http_dash
    code, body = post(base + "/api/mode", {"mode": "flowlet"})
    assert code == 200 and body == {"ok": True, "mode": "flowlet", "switch": "all"}
    assert ctrl.mode == "flowlet"
    assert {"cmd": "set_mode", "mode": "flowlet", "switch": None} in ctrl.requests
    with urllib.request.urlopen(base + "/api/state", timeout=5) as r:
        snap = json.loads(r.read())
    assert snap["control"]["mode"] == "flowlet" and "flowlet" in snap["message"]


def test_http_set_mode_rejections(http_dash):
    base, ctrl = http_dash
    assert post(base + "/api/mode", {"mode": "warp"})[0] == 400
    code, _ = post(base + "/api/mode", {"mode": "ca"}, ctype="text/plain")
    assert code == 415
    assert ctrl.mode == "ecmp"


def test_http_rejects_bad_bodies_and_foreign_hosts(http_dash):
    base, ctrl = http_dash
    assert post(base + "/api/mode", {"mode": ["ca"]})[0] == 400       # unhashable mode
    assert post(base + "/api/mode", {"mode": "ca", "switch": 3})[0] == 400
    host = base.split("//", 1)[1]
    conn = http.client.HTTPConnection(host, timeout=5)
    conn.putrequest("POST", "/api/mode")
    conn.putheader("Content-Type", "application/json")
    conn.putheader("Content-Length", "-1")
    conn.endheaders()
    assert conn.getresponse().status == 400                            # no read-to-EOF hang
    conn.close()
    for hdrs in ({"Host": "evil.example:8099"}, {"Origin": "http://evil.example"}):
        conn = http.client.HTTPConnection(host, timeout=5)
        conn.request("POST", "/api/mode", body=json.dumps({"mode": "ca"}),
                     headers=dict({"Content-Type": "application/json"}, **hdrs))
        assert conn.getresponse().status == 403                        # DNS rebinding guard
        conn.close()
    assert ctrl.mode == "ecmp"


def test_status_timeout_keeps_last_good_status(tmp_path, topo):
    class Ctrl:
        addr = "127.0.0.1:1"
        replies = [{"available": True, "mode": "ca", "addr": addr}] + \
            [{"available": False, "busy": True, "addr": addr}] * 4

        def status(self):
            return self.replies.pop(0)

    dash = D.Dashboard(str(tmp_path), topo=topo, control=Ctrl())
    dash.poll()
    for _ in range(3):
        dash.poll()
        snap = dash.snapshot()
        assert snap["control"]["available"] and snap["control"]["busy"]
    dash.poll()                       # 4th consecutive timeout: give up
    snap = dash.snapshot()
    assert not snap["control"]["available"] and "not answering" in snap["control"]["hint"]


def test_set_mode_timeout_is_not_reported_as_missing_api(tmp_path, topo):
    class Ctrl:
        addr = "127.0.0.1:1"

        def set_mode(self, mode, switch=None):
            raise socket.timeout("timed out")

    dash = D.Dashboard(str(tmp_path), topo=topo, control=Ctrl())
    with pytest.raises(TimeoutError):
        dash.set_mode("ca")
    assert not dash.switching.is_set()


def test_http_set_mode_without_controller(tmp_path, topo):
    dash = D.Dashboard(str(tmp_path), topo=topo,
                       control=D.ControlClient(free_addr(), timeout=0.3))
    srv = D.make_server(dash, "127.0.0.1", 0)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        code, body = post("http://127.0.0.1:%d/api/mode" % srv.server_address[1], {"mode": "ca"})
    finally:
        srv.shutdown()
        srv.server_close()
    assert code == 503 and "read-only" in body["error"]


# ---------------------------------------------------------------------- CLI
def test_latest_results_dir_and_topo_from_config(tmp_path):
    old = tmp_path / "ring_4x2_ecmp" / "20260101-000000"
    new = tmp_path / "ring_4x2_ca" / "20260102-000000"
    for d in (old, new):
        d.mkdir(parents=True)
        (d / "port_stats.csv").write_text("time_s,switch,port,tx_packets,tx_bytes\n")
    os.utime(old / "port_stats.csv", (time.time() - 100, time.time() - 100))
    assert D.latest_results_dir(str(tmp_path)) == str(new)
    assert D.latest_results_dir(str(tmp_path / "empty")) is None
    (new / "config.json").write_text(json.dumps(
        {"topology": "configs/topologies/leafspine_4x2.json"}))
    assert D.resolve_topo(None, str(new)).name == Topology.load(TOPO_PATH).name


def test_once_json_cli(tmp_path, capsys):
    make_run_dir(tmp_path)
    D.main(["--data-dir", str(tmp_path), "--once", "--json", "--no-control",
            "--registers", "csv", "--topo", TOPO_PATH])
    snap = json.loads(capsys.readouterr().out)
    assert snap["control"]["available"] is False
    assert snap["switches"]["leaf1"]["ports"][0]["pps"] == pytest.approx(100.0)
