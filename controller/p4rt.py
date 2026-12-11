"""P4Runtime client wrapper on top of the vendored p4runtime_lib (p4lang/tutorials)."""
import os
import sys
import threading

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "third_party", "p4utils"))

try:
    from p4.v1 import p4runtime_pb2  # noqa: E402
    from p4runtime_lib.bmv2 import Bmv2SwitchConnection  # noqa: E402
    from p4runtime_lib.helper import P4InfoHelper  # noqa: E402

    INSERT = p4runtime_pb2.Update.INSERT
    MODIFY = p4runtime_pb2.Update.MODIFY
    DELETE = p4runtime_pb2.Update.DELETE
except ImportError:  # allows running pure unit tests without p4runtime installed
    p4runtime_pb2 = None
    Bmv2SwitchConnection = None
    P4InfoHelper = object
    INSERT = 1
    MODIFY = 2
    DELETE = 3


class SwitchClient:
    """One P4Runtime connection to one bmv2 switch."""

    def __init__(self, name, grpc_port, device_id, thrift_port, p4info: P4InfoHelper,
                 log_dir=None):
        self.name = name
        self.thrift_port = thrift_port
        self.p4info = p4info
        dump = os.path.join(log_dir, "%s-p4runtime-requests.txt" % name) if log_dir else None
        self.conn = Bmv2SwitchConnection(name=name, address="127.0.0.1:%d" % grpc_port,
                                         device_id=device_id, proto_dump_file=dump)
        self._lock = threading.Lock()   # probe / failover / monitor threads share this

    # ------------------------------------------------------------- bootstrap
    def install_pipeline(self, p4info_path, bmv2_json_path):
        self.conn.MasterArbitrationUpdate()
        self.conn.SetForwardingPipelineConfig(p4info=self.p4info.p4info,
                                              bmv2_json_file_path=bmv2_json_path)

    # ---------------------------------------------------------------- writes
    def write_table(self, table, match=None, action=None, params=None,
                    default=False, update=INSERT, priority=None):
        self.write_table_batch([(table, match, action, params, default, update, priority)])

    def write_table_batch(self, entries):
        """Send multiple table entry updates in a single P4Runtime WriteRequest."""
        if not entries:
            return
        req = p4runtime_pb2.WriteRequest()
        req.device_id = self.conn.device_id
        req.election_id.low = 1
        for table, match, action, params, default, update, priority in entries:
            entry = self.p4info.buildTableEntry(table_name=table, match_fields=match,
                                                default_action=default, action_name=action,
                                                action_params=params, priority=priority)
            u = req.updates.add()
            u.type = MODIFY if default else update
            u.entity.table_entry.CopyFrom(entry)
        with self._lock:
            self.conn.client_stub.Write(req)

    def write_multicast_group(self, group_id, ports, update=INSERT):
        entry = self.p4info.buildMulticastGroupEntry(
            group_id, [{"egress_port": p, "instance": 1} for p in ports])
        req = p4runtime_pb2.WriteRequest()
        req.device_id = self.conn.device_id
        req.election_id.low = 1
        u = req.updates.add()
        u.type = update
        u.entity.packet_replication_engine_entry.CopyFrom(entry)
        with self._lock:
            self.conn.client_stub.Write(req)

    # -------------------------------------------------------------- packet-out
    def packet_out(self, payload: bytes, egress_port=0):
        """Send ``payload`` into the switch as if it came from CPU_PORT.

        Metadata follows the ``packet_out`` controller header in headers.p4
        (egress_port: bit<9>, _pad: bit<7>).
        """
        pkt = p4runtime_pb2.PacketOut()
        pkt.payload = payload
        md = pkt.metadata.add()
        md.metadata_id = 1
        md.value = egress_port.to_bytes(2, "big")
        md = pkt.metadata.add()
        md.metadata_id = 2
        md.value = b"\x00"
        req = p4runtime_pb2.StreamMessageRequest()
        req.packet.CopyFrom(pkt)
        self.conn.requests_stream.put(req)

    # ---------------------------------------------------------------- reads
    def read_counter(self, counter):
        """Return {index: (packets, bytes)} for a whole counter array."""
        cid = self.p4info.get_counters_id(counter)
        result = {}
        with self._lock:
            for resp in self.conn.ReadCounters(cid):
                for ent in resp.entities:
                    ce = ent.counter_entry
                    result[ce.index.index] = (ce.data.packet_count, ce.data.byte_count)
        return result

    def shutdown(self):
        self.conn.shutdown()


def load_p4info(p4info_path):
    return P4InfoHelper(p4info_path)
