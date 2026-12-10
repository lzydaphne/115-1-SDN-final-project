"""Control-plane fast failover — TODO(CTRL).

目標：fabric link 斷掉時，把 ECMP bucket 從死掉的 uplink 移走，量測恢復時間，
再跟 data-plane failover（probe 逾時，見 p4src/lb.p4 的 PATH_TIMEOUT_US）比較。

重要（M0 實測）：不要用 `ifconfig down` / `net.configLinkStatus` 製造故障。
bmv2 在有流量時對已 down 的 interface 送封包，整台 switch 會卡住，連不相關的
流量都斷掉。experiments/run_experiment.py 預設改用 `tc netem loss 100%`，
interface 仍是 up，所以「讀 operstate」偵測不到故障。

可選的偵測方式（擇一或比較）：
  a. 讀 data plane 的 path_ts register（common.bmv2_cli.register_read_all）：
     某條 uplink 對所有 dst_leaf 的 probe 都過期 -> 判定故障（需要 CA 模式的 probe）。
  b. 讀 egress_port_counter / 對端 counter：送出有增加、對端卻沒收到 -> 判定故障。
  c. 模擬硬體的 loss-of-signal 中斷：failure injector 同時通知 controller
     （例如寫一個 event 檔或 unix socket），類似 OpenFlow PORT_STATUS。
反應：對受影響的 leaf 呼叫
  routing.install_ecmp_buckets(client, live_ports, update=MODIFY)
紀錄：把 (故障時間, 偵測時間, 表格更新完成時間, link) 寫進 CSV，給 analysis 算 recovery time。
"""
import threading


class LinkFailoverManager(threading.Thread):
    def __init__(self, clients, topo, interval_s=0.01, csv_path=None):
        super().__init__(daemon=True, name="failover")
        self.clients = clients
        self.topo = topo
        self.interval_s = interval_s
        self.csv_path = csv_path
        self.stop_event = threading.Event()

    def run(self):
        # TODO(CTRL): 實作上面的偵測 / 反應 / 紀錄迴圈
        self.stop_event.wait()

    def stop(self):
        self.stop_event.set()
