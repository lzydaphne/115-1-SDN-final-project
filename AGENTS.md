# AGENTS.md

這是 115-1 SDN 課程 final project 的組員共用 repo。組員可能各自用不同的 AI coding agent（Claude Code、Codex、Cursor、Copilot 等）。
**任何 agent 在這個 repo 裡工作，都必須遵守這份規則。** 如果使用者某次的指示跟規則衝突，先停下來跟使用者確認，不要自己決定違反。

---

## 0. 專案資訊（組員請填寫，agent 不要自行猜測或填寫）

- 組員與負責模組：
  - `<姓名 / GitHub ID>`：`<模組或目錄，例如 controller/>`
  - `<姓名 / GitHub ID>`：`<模組或目錄，例如 topology/>`
  - `<姓名 / GitHub ID>`：`<模組或目錄>`
- 技術棧：`<例如 Ryu (Python 3.x) + Mininet + Open vSwitch / ONOS / P4>`
- 環境建置：
  ```bash
  <例如 pip install -r requirements.txt>
  ```
- 執行方式：
  ```bash
  <例如 ryu-manager controller/app.py>
  <例如 sudo python3 topology/topo.py>
  ```
- 測試方式：
  ```bash
  <例如 pingall、iperf、pytest tests/>
  ```
- 功能凍結日（這天之後只修 bug）：`<YYYY-MM-DD>`

第 0 節還是 placeholder 時，agent 如果需要執行或建置指令，先問使用者，不要自己猜。

---

## 1. Git 規則（硬性規定）

- **不准直接 commit 或 push 到 `main`。** 開始修改之前，先確認自己現在不在 `main` 上：
  ```bash
  git branch --show-current
  ```
- **branch 命名格式：** `<type>/<github-id>-<短描述>`，type 只能用 `feature`、`fix`、`refactor`、`test`、`docs` 其中之一。
  例：`feature/chihyi-load-balancer`、`fix/alex-flow-table-timeout`
- **開 branch 之前先同步 main：**
  ```bash
  git checkout main && git pull
  git checkout -b <branch-name>
  ```
- **禁止使用以下指令。** 唯一例外是使用者當下明確要求，而且你已經跟他說明後果：
  - `git push --force` / `git push -f`。在自己的 branch 上也一樣不行；真的需要的話，先問使用者，再改用 `--force-with-lease`。
  - `git reset --hard`、`git clean -fd`、`git checkout -- .`：這些指令會丟掉還沒存的修改。
  - 對已經 push、別人可能也在用的 branch 做 `git rebase`。
  - 改寫 `main` 的歷史。
- **只 stage 跟這次任務有關的檔案。** 不要用 `git add -A` 或 `git add .`。commit 之前先用 `git status` 和 `git diff --staged` 檢查一次。
- **不要 commit 這些東西：** `__pycache__/`、虛擬環境、`*.pcap`、log、build 產物、IDE 設定、密碼或 token、AI 對話紀錄。發現 `.gitignore` 漏掉某些檔案時，提醒使用者去更新，不要自己把那些檔案 commit 進去。
- **不要修改 git 身分設定**（`git config user.name` / `user.email`）。commit 一定要用使用者本人的帳號送出，組員的貢獻才算得清楚。

## 2. Commit 前檢查（每次都要做）

1. 程式可以跑起來：Python 沒有 syntax error 或 import error；編譯型語言要能編譯成功。
2. 跟這次修改相關的測試都通過（見第 0 節）。
3. 如果改到 controller 或拓樸，至少跑一次基本連通測試（例如 Mininet `pingall`），或者把要跑哪些測試告訴使用者，請他自己跑。
4. 只要有一項失敗，就不要 commit。先修好，或回報給使用者。

## 3. Commit message

- 用英文、祈使句、首字母大寫、句尾不加句號，最好不超過 50 個字元。
- 一個 commit 只做一件事。
- 例：
  - `Add ARP handling to controller`
  - `Fix flow rule priority conflict on s1`
  - `Refactor topology builder into class`
- 不要寫 `update`、`fix bug`、`wip` 這種看不出內容的訊息。

## 4. Pull Request

- 功能做完後，把自己的 branch push 上去，開 PR 到 `main`。
- PR 描述一定要寫：
  - **做了什麼**（1 到 3 句）
  - **怎麼測的**：用什麼拓樸、跑了什麼指令、結果是什麼
  - **介面變更**：如果改到其他模組會用到的東西，要明確列出來，並標上 `⚠️ 介面變更`。例如 controller 的 REST API、topology 的 switch/host 命名、port 編號、IP 規劃、共用設定檔
  - 對應的 issue：`Closes #<編號>`（有的話）
- **agent 不可以自己 merge PR，也不可以 approve PR。** merge 要等組員 review 之後由人來做。
- 如果 `main` 在你開 PR 之後有更新，用 `git merge main` 把 `main` 併進自己的 branch，再解衝突。不要 rebase 已經 push 過的 branch。

## 5. 修改範圍

- **只改跟任務有關的檔案。** 不要順手重構、重新排版，也不要「順便改善」別人負責的模組。
- 需要動到別人負責的模組（見第 0 節）時，先停下來告訴使用者，讓他去跟負責的組員確認。
- **共用的約定沒有經過使用者確認，不要改。** 包括 controller IP/port、OpenFlow 版本、switch/host 命名、IP 位址規劃、共用設定檔。
- **不要整個檔案重新格式化。** 只整理自己改過的那幾行。
- **不要新增外部套件或依賴**，除非使用者明確同意。需要新增的話，也要一起更新依賴清單（例如 `requirements.txt`）。
- **不要刪除或重新命名既有檔案**，除非任務本身就是要做這件事。

## 6. SDN 環境注意事項

- Mininet、OVS 相關指令通常需要 `sudo`。**執行任何 `sudo` 指令之前，先告訴使用者要跑什麼，並取得同意。**
- 實驗結束、或者上一次異常中斷之後，提醒使用者執行 `sudo mn -c` 清掉殘留的網路介面和程序。不要自己去 kill 不是你啟動的程序。
- 不要修改主機的網路設定，例如 `/etc/network`、iptables、系統層級的 OVS 設定，除非使用者明確要求。
- 抓封包產生的 `.pcap` 和實驗 log 放在本地端，不要 commit。如果報告需要附上實驗結果，請使用者自己挑選檔案放到 `docs/` 或 `results/`。

## 7. 程式風格

- 新寫的程式碼跟著所在檔案原本的風格走，不要改掉既有的命名風格。
- Python：遵守 PEP 8，函式名稱用 `snake_case`，不要用 wildcard import（`from x import *`）。
- 不要在程式碼裡寫死只有自己電腦才有的路徑或 IP。這類值放到設定檔或常數裡。
- 新功能盡量附上對應的測試或驗證步驟（寫在 PR 描述裡也可以）。

## 8. 本專題的分工與檔案所有權

- 開工前先讀 [docs/collaboration.md](docs/collaboration.md)：裡面寫了每個角色（A–E）可以改哪些檔案、共用介面（contract）怎麼改、角色之間怎麼交接，以及各角色 agent 的開工指令。
- 每個檔案的 owner 定義在 `tools/ownership.json`。commit 前執行 `make scope ROLE=<你的角色>`，出現 `STOP` 就不要 commit。
- 要改別人角色的檔案時，不要自己改，照 docs/collaboration.md 第 7 節寫「修改請求」交給使用者。

## 9. 不確定時

遇到以下情況，**先問使用者，不要猜**：
- 任務需求不清楚
- 要做的事違反這份規則的任何一條
- 需要動到別人負責的模組、共用的介面或設定
- 遇到 merge conflict，而且衝突的內容不是自己寫的
- 修改之前，程式本來就跑不起來或測試本來就沒過
- 需要用到 `sudo`
