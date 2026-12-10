# 協作指南：5 個角色、5 個 agent，怎麼不打架

這份給組員和組員的 AI agent 一起看。
- [AGENTS.md](../AGENTS.md) 是所有 agent 都要遵守的通用規則。
- 這份補上本專題的分工細節：誰可以改哪些檔案、共用介面怎麼改、角色之間怎麼交接、參數歸誰管、執行環境怎麼隔開。
- 任務內容見 [tasks.md](tasks.md)，介面見 [interfaces.md](interfaces.md)。

## 0. 一分鐘版

1. **每個檔案只有一個 owner 角色**，只能改自己角色的檔案。不確定時查：`python3 tools/check_scope.py --who <path>`。
2. **要改別人的檔案**：不要自己動手，寫一份「修改請求」（第 7 節的範本）交給 owner。
3. **共用介面（contract）先改、單獨一個 PR**，標 `⚠️ 介面變更`，受影響的角色 review 後才 merge。實作的 PR 等它 merge 之後才開。
4. **commit 前**跑 `make test` 和 `make scope ROLE=<你的角色>`，有 `STOP` 就不能 commit。
5. **一個任務 = 一個 issue = 一個 branch = 一個 PR**。至少每天把 `origin/main` merge 進自己的 branch 一次。
6. **共用機器上不要跑 `sudo mn -c`、`pkill`**，每個人在自己的 Docker container 或 VM 裡跑 Mininet。
7. **進度寫在 GitHub issue**，不要在 PR 裡改 `docs/tasks.md` 的狀態欄（D 每週統一更新）。

---

## 1. 角色與檔案所有權

完整規則在 [tools/ownership.json](../tools/ownership.json)，`make test` 會檢查 repo 裡每個檔案都有 owner。下表是摘要：

| 角色 | 擁有（可以自由修改） | 只能讀 |
|---|---|---|
| **A** Data plane | `p4src/`、`tests/test_p4_*.py` | 其他全部 |
| **B** Control plane | `controller/`、`common/bmv2_cli.py`、`tests/test_ctrl_*.py` | 其他全部 |
| **C** Workload / 校準 | `workload/`、`topology/`、`configs/topologies/`、`common/topo.py`、`docs/calibration.md`、`tests/test_workload_*.py` | 其他全部 |
| **D** 實驗 / 整合 | `experiments/`、`analysis/`、`docs/`（除了 `docs/report/`）、`tests/test_contracts.py`、`Makefile`、`README.md`、`docker/`、`requirements.txt`、`tools/` | 其他全部 |
| **E** 報告 / demo | `docs/report/` | 其他全部 |
| 任何人 | 新增 `experiments/configs/t<NN>_*.json`（用自己的任務編號開頭，例如 `t26_ca_asym.json`） | 別人的 `t<NN>_*.json` 不要改 |
| **只有人可以改** | `AGENTS.md`、`CLAUDE.md`、`.gitignore` | agent 發現要改時，提醒使用者 |
| **不可以改或 commit** | `third_party/`、`results/`（`results/README.md` 除外）、`run/`、`build/` | |

**新增檔案放哪裡**：放在自己擁有的目錄。需要新目錄時，先在 issue 提出，由 D 更新 `tools/ownership.json`（不然預設歸 D，`check_scope` 會擋）。

**同一個角色有兩個以上的 agent 同時工作時**（例如 A 同時做 T22 和 T24）：每個任務用自己的 branch 和 `git worktree`，不要讓兩個 agent 共用同一個工作目錄。兩個任務都會改 `p4src/lb.p4`，所以先 merge 的那個任務的人，要通知另一個人把 main merge 進來。

## 2. 共用介面（contract）與修改流程

### 哪些算 contract

`tools/ownership.json` 裡標 `"contract": true` 的檔案，以及 [interfaces.md](interfaces.md) 列的所有東西：

| Contract | 兩端 | 誰要 review |
|---|---|---|
| P4 常數 `defines.p4` ⇄ `controller/constants.py` | A ⇄ B | 對方 + D |
| Probe header `headers.p4` 的 `probe_t` ⇄ `controller/probe.py` | A ⇄ B | 對方 |
| P4 table、action、register、counter 的名稱和參數 | A ⇄ B（controller 下表、monitor 讀取） | B、D |
| 拓樸 JSON 格式 ⇄ `common/topo.py` | C ⇄ 所有人 | B、D |
| `flows.json` 格式、agent 的 wire format | C ⇄ D | D |
| 實驗設定格式、輸出檔案（`flows.csv`、`summary.json`、`failover.csv`…） | 產生的人 ⇄ D、E | D |
| `make` 指令、`requirements.txt`、Docker 環境 | D ⇄ 所有人 | 所有人 |

### 流程

1. **開 issue**：標題 `contract: <要改什麼>`，寫清楚舊的、新的、為什麼、影響到誰。
2. **contract PR**：只做介面本身，不放實作。
   - 兩端的定義一起改（例如 `defines.p4` 和 `constants.py` 都改，兩邊的 owner 在同一個 PR 裡一起 commit，或由一方先改、另一方 review）。
   - 同步更新 `docs/interfaces.md`；`tests/test_contracts.py` 要補檢查時，請 D 加。
   - PR 標題或描述標 `⚠️ 介面變更`，列出受影響的模組。
   - **介面改了之後，原本的系統仍然要能跑**（`make smoke` 通過）。例如新增 table 時一定要有安全的 `default_action`，controller 還沒下表時系統照常運作。
3. **review**：`ownership.json` 裡的 reviewers 都看過，由 D merge。
4. **通知**：merge 後在群組說一聲，所有人把 `origin/main` merge 進自己的 branch。
5. **實作 PR**：之後各自在自己的目錄實作。

同一時間盡量只開一個會碰到同一個檔案的 contract PR，避免兩個 contract PR 互相衝突。

## 3. 角色之間的交接點

每個交接點都寫明誰負責哪一邊，以及交付的形式。

| # | 交接 | 誰做什麼 | 交付形式 |
|---|---|---|---|
| H1 | A 新增需要 controller 下表或寫入的 table/register | A 開 contract PR（P4 宣告 + interfaces.md），B 在自己的 PR 實作 controller 端 | contract PR → B 的實作 PR |
| H2 | B 監控 A 的 register（T41） | B 只用 interfaces.md 第 5 節列出的名稱；A 要改名就走 contract 流程 | interfaces.md |
| H3 | Probe 間隔（B）與 `PATH_TIMEOUT_US`（A） | 必須滿足 `PATH_TIMEOUT_US ≥ 4 × probe 間隔`；任一方要改，另一方要 review | contract PR |
| H4 | 斷線注入（D）與 control-plane failover（B） | 注入器在 D 的 `experiments/run_experiment.py`。B 需要「模擬 PORT_STATUS 事件」時，開 issue 請 D 加，格式走 contract 流程；B 不要直接改 runner | issue → D 的 PR |
| H5 | `failover.csv`（B，T40） | B 定義格式並寫進 interfaces.md（contract PR，D review），D 的分析程式照格式讀 | contract PR |
| H6 | 校準（C，T12）→ 所有人 | C 量測後寫 `docs/calibration.md`，並更新自己的拓樸預設值；D 依結果更新 `experiments/configs/`；A 視需要調逾時。完成後宣布「參數 v1」凍結（第 4 節） | calibration PR → D 的 config PR |
| H7 | UDP 序號流（C，T31）→ 實驗（D） | C 寫 `workload/` 裡的工具和輸出格式（contract PR）；D 把它接進 runner | contract PR → D 的 PR |
| H8 | 新 pattern、新拓樸（C，T44） | C 加進 `PATTERNS`，附 `tests/test_workload_*.py` 和 `experiments/configs/t44_*.json` | C 的 PR |
| H9 | 實驗結果（D，T47）→ 報告（E） | D 用 `analysis/` 產生圖放進 `docs/figures/`，附重現指令和數字摘要表；E 只引用，不改圖 | `docs/figures/` + 摘要表 |
| H10 | 設計說明（A、B、C）→ 報告（E） | 每個完成的任務，PR 描述加一節「給報告的說明」（半頁以內）；E 統一改寫進 `docs/report/` | PR 描述 |
| H11 | 任何人需要 runner、分析程式、Makefile 的新功能 | 開 issue 給 D，不要自己改 | issue |

## 4. 參數所有權與凍結

每個參數只有一個 owner。**不要為了讓自己的結果好看，去改別人的參數**；需要不同的值，就在自己的 `experiments/configs/t<NN>_*.json` 覆寫，或開 issue 討論。

| 參數 | 位置 | Owner |
|---|---|---|
| `FLOWLET_TIMEOUT_US`、`PATH_TIMEOUT_US`、DRE 時間常數 | `p4src/include/defines.p4` | A（contract） |
| probe 間隔預設值、monitor 間隔、failover 輪詢間隔 | `controller/main.py`、`controller/failover.py` | B |
| `rate_pps`、`queue_depth_pkts`、link delay、拓樸形狀 | `topology/gen_leaf_spine.py`、`configs/topologies/` | C |
| `size_mb`、`iterations`、`think_s`、seed 清單 | 由 C 在 `docs/calibration.md` 提出 | C 提出，D 寫進 `experiments/configs/` |
| `timeout_s`、`warmup_s`、重複次數、實驗矩陣 | `experiments/configs/`、批次 runner | D |

**凍結**：T12 校準 merge 之後，上面的基準值稱為「參數 v1」。之後要改基準值，必須標 `⚠️ 介面變更`，而且 D 要用新參數重跑 ECMP baseline，否則前後結果不能比較。

## 5. Git 流程

- **branch**：`feature/<github-id>-t<NN>-<短描述>`，例如 `feature/lzydaphne-t32-batch-runner`。從最新的 `origin/main` 開。
- **同步**：每天開工前、以及群組通知 contract PR merge 之後，執行：
  ```bash
  git fetch origin && git merge origin/main
  ```
  不要 rebase 已經 push 的 branch（AGENTS.md 第 1 節）。
- **PR 大小**：一個 PR 只做一個任務，盡量在 400 行以內；contract 和實作分開。
- **Review**：
  - contract PR 要 `ownership.json` 列出的 reviewers 都看過。
  - 一般 PR 至少 D 看過；D 自己的 PR 找任一組員。
  - agent 不可以 approve 或 merge（AGENTS.md 第 4 節）。
- **merge 順序**：contract PR > 修 bug > 功能。由 D merge，每次 merge 後跑 `make smoke`。
- **容易衝突的檔案**（只有 owner 改，其他人開 issue）：`docs/tasks.md`、`docs/interfaces.md`、`README.md`、`Makefile`、`tests/test_contracts.py`、`p4src/lb.p4`。
- **衝突**：發生在自己的檔案就自己解；發生在別人的檔案，停下來問 owner，不要選邊（AGENTS.md 第 9 節）。

## 6. 執行環境隔離

- **工作目錄**：每個人用自己的 clone；同一個人同時開多個 agent 時，每個任務一個 `git worktree`。
- **Mininet / bmv2**：同一個網路 namespace 裡一次只能跑一個 Mininet 網路（gRPC 50051+、Thrift 9090+、介面名稱都會撞）。
  - 自己的 VM：一次只跑一個實驗即可。
  - **共用的主機**：每個人在自己的 Docker container 裡跑（`docker/run_docker.sh`，container 名稱建議 `sdn-<github-id>`）。container 有自己的 network namespace，彼此不會衝突，container 裡的 `make stop` 也只清自己的。
  - **不要在共用主機上直接跑** `sudo mn -c`、`pkill simple_switch`、`killall python3`、`docker rm` 別人的 container，這些會殺掉別人正在跑的實驗。
- **要放進報告的數字**（T12 校準、E1–E4）：只在 D 指定的一台機器上跑，而且跑的時候那台機器上不能有別人的實驗（bmv2 吃 CPU，互相干擾會讓數字失真）。其他人自己跑的結果只用來開發和除錯。
- `build/`、`run/`、`logs/`、`results/` 都只留在本地。

## 7. Agent 守則

### 每次開工

1. 讀 `AGENTS.md`、這份文件、`docs/interfaces.md`、`docs/tasks.md` 裡自己角色的那一節，以及這次的 issue。
2. 確認目前不在 `main` 上，而且已經 merge 過最新的 `origin/main`。
3. 用 `python3 tools/check_scope.py --role <X> --list` 確認自己能改哪些檔案。

### 硬性規則

- 只改自己角色擁有的檔案。要改別人的檔案時，產生下面的「修改請求」交給使用者，不要自己改。
- contract 檔案只能透過第 2 節的流程修改。
- 不改別人的參數（第 4 節），不刪別人的 `TODO(...)` 標記。
- 測試沒過時，修自己的程式，不要改測試去配合；`tests/test_contracts.py` 失敗代表介面不一致，要走 contract 流程。
- 不 commit `results/`、`run/`、`build/`、log、pcap；圖只由 D 產生。
- 不在共用主機上執行第 6 節列出的清理指令；需要 `sudo` 時先問使用者（AGENTS.md 第 6 節）。

### commit 前

```bash
make test                     # 包含 ownership 檢查
make scope ROLE=<X>           # 有 STOP 就不能 commit
make smoke                    # 改到 p4src/、controller/、topology/ 時必跑（需要 root，先問使用者）
```

### 修改請求範本（交給使用者轉給 owner，或貼在 issue）

```markdown
**修改請求**：<目標檔案> → owner：角色 <X>
- 需要的修改：<具體內容，例如新增 register `port_derate`，大小 MAX_PORTS，bit<8>>
- 原因：<哪個任務、為什麼需要>
- 是否為 contract：<是/否；是的話照 collaboration.md 第 2 節>
- 在 owner 改好之前，我這邊的替代做法：<例如先用預設值、先跳過>
```

## 8. 各角色 agent 的開工指令

組員把自己的那一段貼給自己的 agent，當作 session 的第一句話。`<…>` 換成實際內容。

**角色 A（Data plane）**
```text
你是這個專題角色 A（P4 data plane）的 coding agent。開工前先讀 AGENTS.md、docs/collaboration.md、docs/interfaces.md、docs/tasks.md 的「角色 A」，以及 docs/plans/project-plan.md 第 4 節的演算法設計。
你只能修改 p4src/ 和 tests/test_p4_*.py；controller/、workload/、experiments/ 只能讀。
這次的任務是 <T24 / T22 / T26 / T27>（issue #<N>）。
新增或修改 table、register、常數、probe header 都是 contract：先照 collaboration.md 第 2 節開 contract PR，controller 端交給角色 B。
FLOWLET 和 CA 選路沒選到時，一定要能退回 ECMP（path_chosen = 0）。
commit 前跑 make test、make scope ROLE=A，並請我跑 make smoke。
```

**角色 B（Control plane / failover）**
```text
你是這個專題角色 B（P4Runtime controller、fast failover）的 coding agent。開工前先讀 AGENTS.md、docs/collaboration.md、docs/interfaces.md、docs/tasks.md 的「角色 B」，以及 controller/failover.py 的 docstring。
你只能修改 controller/、common/bmv2_cli.py、tests/test_ctrl_*.py；p4src/、workload/、experiments/ 只能讀。
這次的任務是 <T16 / T40 / T41 / T13>（issue #<N>）。
斷線是用 tc netem 100% loss 製造的，interface 仍是 up，不能用 operstate 偵測。
需要 runner 配合（例如斷線事件通知）時，寫修改請求給角色 D，不要改 experiments/。failover.csv 的格式要走 contract 流程。
commit 前跑 make test、make scope ROLE=B，並請我跑 make smoke。
```

**角色 C（Workload / 拓樸 / 校準）**
```text
你是這個專題角色 C（流量產生、拓樸、參數校準）的 coding agent。開工前先讀 AGENTS.md、docs/collaboration.md、docs/interfaces.md、docs/tasks.md 的「角色 C」，以及 docs/plans/project-plan.md 第 3 節和第 5 節。
你只能修改 workload/、topology/、configs/topologies/、common/topo.py、docs/calibration.md、tests/test_workload_*.py，以及新增 experiments/configs/t<NN>_*.json。
這次的任務是 <T12 / T31 / T43 / T44>（issue #<N>）。
T12 的量測只寫實測數字，不寫推論；結果寫進 docs/calibration.md，實驗設定的更新交給角色 D。
flows.json、agent 的 wire format、拓樸 JSON 格式都是 contract。
commit 前跑 make test、make scope ROLE=C。
```

**角色 D（實驗 / 分析 / 整合）**
```text
你是這個專題角色 D（實驗 runner、分析、整合）的 coding agent。開工前先讀 AGENTS.md、docs/collaboration.md、docs/interfaces.md、docs/tasks.md 的「角色 D」，以及 docs/plans/project-plan.md 第 7 節的實驗設計。
你可以修改 experiments/、analysis/、docs/（docs/report/ 除外）、tests/test_contracts.py、Makefile、README.md、tools/；p4src/、controller/、workload/、topology/ 只能讀。
這次的任務是 <T32 / T33 / T34–T37 / T47>（issue #<N>）。
其他角色寫給 D 的修改請求，在 issue 裡處理。不要替其他角色改他們的程式，即使看起來只差一行。
圖由 analysis/ 的 script 產生並放進 docs/figures/，每張圖都要附重現指令。
commit 前跑 make test、make scope ROLE=D。
```

**角色 E（報告 / demo）**
```text
你是這個專題角色 E（期末報告、投影片、demo）的助理 agent。開工前先讀 AGENTS.md、docs/collaboration.md、docs/architecture.md、docs/tasks.md 的「角色 E」，以及 docs/plans/project-plan.md。
你只能修改 docs/report/；其他檔案（包括程式、docs/figures/ 的圖）都只能讀。
這次的任務是 <T45 / T46 / T38 / T39>（issue #<N>）。
報告裡的每個數字都要對得到 docs/figures/ 或某個 summary.json，不要自己估算或補數字；缺的數字寫成「待 D 提供」。
文獻要附出處，沒讀過的不要引用。
發現設計或結果描述不清楚，寫成問題交給對應的角色，不要自己改程式或文件。
commit 前跑 make scope ROLE=E。
```

## 9. 卡住或意見不合時

1. 先在 issue 或 PR 上把事實寫清楚：指令、輸出、數字。
2. 牽涉到介面或參數，照第 2、4 節的流程處理。
3. 還是沒有結論，由 D（組長）決定，並把結論寫回這份文件或 interfaces.md。
