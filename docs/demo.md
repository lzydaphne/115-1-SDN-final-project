# Demo 腳本（T39）

現場 demo 約 3 分 30 秒，分三段：**ECMP 撞流 → 切到 CA → 斷一條 link**。
全部在一個終端機和一個瀏覽器分頁裡完成。現場跑不起來時，改放 `docs/figures/demo_timeline.png`（第 5 節）。

## 1. 事前準備（報告前 10 分鐘）

```bash
# 在 demo 的機器上（Linux / WSL2，已 docker build 過 sdn-p4-env）
cd 115-1-SDN-final-project
git pull
DEMO_PORT=8099 ./docker/run_docker.sh        # 進 container，8099 對外開給 host 的瀏覽器
# container 裡：
mn -c                                       # 清掉上一次殘留的網路
make build && make smoke MODE=ca            # 確認 0% dropped，約 30 秒
```

- 瀏覽器先開好 `http://127.0.0.1:8099/`（demo 開始後才會有內容）。
- 終端機字體調大（投影時要看得到 iteration time）。
- **機器不要同時跑別的東西。** bmv2 是純軟體交換器，CPU 被搶時 CA 的效果會變差。
- 用 VM 時至少 4 vCPU。

## 2. 開始

```bash
make demo          # = python3 -m experiments.demo；約 10 秒後印出 dashboard 網址和 demo> 提示
```

啟動之後會一直跑 perm2 流量：
- 8 台 host，每台每個 iteration 送 0.625 MB 給另一個 leaf 的 host。
- 每個 leaf 的兩條 flow 都送往同一個目的 leaf。
- iteration 之間停 0.5 s。

終端機每完成一個 iteration 印一行，例如：

```
[iter  12]  1.95 s/iter  mode=ca      failed=-              ########
```

`s/iter` 是「這個 iteration 比上一個晚多久完成」，也就是每個 iteration 實際花的時間。這裡不用 results.md 的 iteration time（最早開始到最晚結束），因為 demo 跑久了，各台 host 的進度會錯開，那個數字會一直變大。

可以打的指令：`ecmp`、`flowlet`、`ca`、`fail leaf1 spine1`、`restore`、`status`、`quit`。dashboard 上方也有切換模式的按鈕。

## 3. 三段流程

| 時間 | 動作 | 要指給大家看的 | 預期 |
|---|---|---|---|
| 0:00–0:45 | （預設 ECMP，不用打指令） | dashboard 的 port 表：有些 leaf 的兩條 uplink 一條接近 500 pps、另一條很閒；終端機的 `s/iter` 忽高忽低 | 2.1–3.4 s/iter，每個 iteration 撞的 leaf 不一樣 |
| 0:45 | 打 `ca` | dashboard 上方 mode 變成 ca，`probe_rx` 開始增加 | |
| 0:45–1:45 | 等 | 每台 leaf 兩條 uplink 的 pps 拉平；`s/iter` 穩定 | 約 1.9–2.0 s/iter |
| 1:45 | 打 `fail leaf1 spine1` | dashboard 的 leaf1 port 3（往 spine1）降到 0，流量全部移到 port 4 | `s/iter` 上升，但**不會停**：CA 在 100 ms 內發現這條路收不到 probe，把 flow 換到另一條 uplink |
| 1:45–2:15 | 等 | 終端機 `failed=leaf1-spine1` | 約 3.3–3.6 s/iter（leaf1 只剩一半容量） |
| 2:15 | 打 `restore` | leaf1 port 3 又有流量 | 回到約 1.9–2.0 s/iter |
| 2:45 | 打 `status`，再打 `quit` | `status` 印出各模式的中位數 | |

講稿裡每一段要說的話見 `docs/report/script.md`。

## 4. 出狀況時

| 狀況 | 處理 |
|---|---|
| `make demo` 卡在啟動、或 controller 沒印 READY | `Ctrl-C`，`mn -c`，再 `make demo`（約 15 秒） |
| dashboard 打不開 | 確認是用 `DEMO_PORT=8099 ./docker/run_docker.sh` 進 container；或直接看終端機的 `s/iter` 就好 |
| CA 沒有比 ECMP 快 | 多半是機器很忙（`uptime` 看 load）。改放第 5 節的備案圖，說明這是同一台機器低負載時的結果 |
| 斷線後 `s/iter` 一直沒有新的行 | 等 2 秒；還是沒有就 `restore`，改放備案圖 |

## 5. 備案

`docs/figures/demo_timeline.png` 是照第 3 節的時間表完整演練一次的結果（2026-12-21，AMD 7950X，load average 約 25）：

![demo timeline](figures/demo_timeline.png)

| 階段 | s/iter |
|---|---|
| ECMP | 2.1–3.4 s（中位數約 2.6 s） |
| CA | 1.9–2.0 s（中位數 1.95 s） |
| CA，leaf1–spine1 斷線 | 3.2–4.1 s（中位數 3.4 s），沒有中斷 |
| CA，恢復後 | 1.7–2.2 s（中位數 1.9 s） |

自己重新演練、重畫這張圖：

```bash
make demo                                            # 照第 3 節操作，最後打 quit
python3 -m analysis.demo_timeline results/demo/<時間戳記> -o docs/figures/demo_timeline.png
```

建議正式報告前錄一段螢幕錄影（終端機 + dashboard），現場跑不起來時直接播。
