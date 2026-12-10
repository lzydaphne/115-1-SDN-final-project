# P4 Congestion-Aware Load Balancing for GPU Clusters

115-1 SDN 期末專題。用 Mininet + bmv2 模擬一個 GPU 叢集的 leaf-spine 網路，在 P4 data plane 裡根據即時壅塞狀況，以 flowlet 為單位動態選路（HULA / CONGA 風格），並跟 ECMP baseline 比較 AI collective 通訊（ring all-reduce、all-to-all）的 job completion time，以及 link 故障時的 fast failover 表現。

基礎參考：p4lang/tutorials 的 [load_balance](https://github.com/p4lang/tutorials/tree/master/exercises/load_balance) 與 [ecn](https://github.com/p4lang/tutorials/tree/master/exercises/ecn) 範例。`third_party/p4utils/` 是從該 repo vendor 進來的 Mininet/P4Runtime 工具。

## 快速開始

```bash
# 1. 環境：P4 tutorials VM 或 Docker，見 docker/README.md
# 2. 編譯 P4 + 不需要 root 的介面檢查
make build
make test
# 3. 連通測試（pingall，需要 root）
make smoke
# 4. 互動模式：Mininet CLI（MODE=ecmp、flowlet 或 ca）
make run MODE=ca TOPO=configs/topologies/leafspine_4x2_asym.json
# 5. 跑一個完整實驗並比較（同一個 seed -> 三種模式的 5-tuple 完全相同）
make exp CFG=experiments/configs/perm2_4x2.json MODE=ecmp
make exp CFG=experiments/configs/perm2_4x2.json MODE=flowlet
make exp CFG=experiments/configs/perm2_4x2.json MODE=ca
python3 -m analysis.compare results/*/*/summary.json
# 6. 清理
make stop
```

## 目錄

| 目錄 | 內容 | 負責角色 |
|---|---|---|
| `p4src/` | P4 程式 `lb.p4`（leaf/spine 共用）+ `include/`（常數、header、parser） | A：Data plane |
| `controller/` | P4Runtime controller：裝表、probe 注入、監控、failover | B：Control plane |
| `workload/` | GPU collective 流量產生器 + 每台 host 跑的 agent | C：Workload |
| `topology/`、`configs/topologies/` | leaf-spine 拓樸產生器、Mininet 網路建置 | C：Workload |
| `experiments/`、`analysis/` | 實驗 runner、實驗設定、結果分析 | D：Evaluation |
| `common/` | 共用：拓樸模型、bmv2 Thrift CLI 包裝 | 共用（改了要通知大家） |
| `docs/` | [架構](docs/architecture.md)、[介面約定](docs/interfaces.md)、[分工與進度](docs/tasks.md)；`docs/plans/` 是設計規劃（驗收標準、實驗設計、風險） | D |
| `docs/report/` | 期末報告、投影片、demo 腳本 | E：Report & demo |
| `tests/` | 不需要 root 的介面檢查（`make test`） | 共用 |
| `docker/` | Docker 開發環境 | 共用 |
| `third_party/p4utils/` | vendored p4lang/tutorials utils，不要直接改 | — |

## 目前進度（M0）

- [x] leaf-spine 拓樸（含不對稱版本）、bmv2 queue rate 模擬 link 頻寬
- [x] ECMP baseline（hash bucket 表，controller 可以改 bucket 做 failover）
- [x] 三種模式 `ecmp` / `flowlet` / `ca` 都能跑（flowlet / ca 的選路還沒寫，會退回 ECMP）
- [x] Probe 管線：controller PacketOut → leaf → spine → leaf，接收端會記錄 `path_util` / `path_ts`
- [x] Workload：ring all-reduce / all-to-all / perm2，iteration + think time，seed 固定 5-tuple
- [x] 端到端實驗 runner：`flows.csv`、`port_stats.csv`、`lb_events.csv`、`summary.json`（JCT、iteration time、FCT）
- [ ] `TODO(P4)` flowlet 選路、DRE、CA 選路、data-plane failover（T22、T24、T26、T27）
- [ ] `TODO(CTRL)` control-plane failover、register 監控（T16、T40、T41）
- [ ] `TODO(WORKLOAD)` 參數校準、UDP 序號流、更多 pattern（T12、T31、T44）
- [ ] `TODO(EVAL)` 批次實驗、畫圖、E1–E4（T32–T37）

詳細分工見 [docs/tasks.md](docs/tasks.md)，誰可以改哪些檔案、agent 怎麼協作見 [docs/collaboration.md](docs/collaboration.md)；設計理由、驗收標準、實驗設計見 [docs/plans/project-plan.md](docs/plans/project-plan.md)。協作規則見 [AGENTS.md](AGENTS.md)。
