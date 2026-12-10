# 開發環境

需要的工具：`p4c`（`p4c-bm2-ss`）、bmv2 `simple_switch_grpc`、`simple_switch_CLI`、Mininet、Python 3 + `p4runtime` / `grpcio` / `protobuf` / `psutil`。
兩種方式擇一，**全組最好用同一種**，量出來的數字才能比較。

## 方式 A：P4 官方 tutorials VM（推薦給 Windows / macOS）

1. 安裝 VirtualBox。
2. 從 [p4-guide 的 VM 列表](https://github.com/jafingerhut/p4-guide/blob/master/bin/README-install-troubleshooting.md) 下載最新的 Ubuntu 24.04 release VM（`.ova`），File → Import Appliance。帳號密碼都是 `p4`。
3. 在 VM 裡：
   ```bash
   git clone git@github.com:lzydaphne/115-1-SDN-final-project.git
   cd 115-1-SDN-final-project
   pip3 install -r requirements.txt   # VM 已有 p4runtime/grpc，這步主要補 pandas/matplotlib/pytest
   make build && make test
   ```
   建議給 VM 至少 4 vCPU、4 GB RAM。bmv2 很吃 CPU，核心太少會讓吞吐量很不穩定。

## 方式 B：Docker（Linux / WSL2）

```bash
docker build -t sdn-p4-env -f docker/Dockerfile .
./docker/run_docker.sh              # 把 repo 掛到 /work，進入 container 的 shell
# container 裡：
make build && make test
make run                         # Mininet CLI（container 裡已是 root，Makefile 的 sudo 可正常執行）
```

Mininet 需要建立 network namespace 和 veth，所以 container 要用 `--privileged` 啟動（`run_docker.sh` 已處理）。
它只會動到 container 自己的網路環境，不會改 host 的網路設定。

> Apple Silicon Mac：Docker image 是 amd64，用模擬跑 bmv2 會非常慢，請改用方式 A 的 ARM VM，或借用組員的 Linux 機器。

## 驗證環境是否正常

```bash
make build                                  # 產生 build/lb.json、build/lb.p4info.txtpb
make test                                   # 不需要 root 的介面檢查
make run                                    # 進到 mininet> 之後：
mininet> pingall                            # 應該 0% dropped
mininet> h11 ping -c 3 h41
```
結束後一定要跑 `make stop`（= `sudo mn -c`）清掉殘留的 interface。
