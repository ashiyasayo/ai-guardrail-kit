# Changelog

All notable changes to this project are documented in this file.

版本語意、各平台版號載體差異與發版流程見 [`VERSIONING.md`](VERSIONING.md)。
發布座標是 Git tag `vX.Y.Z`；Claude plugin 的 `plugin.json` 版號是該模式自身的
行為版本，不等於 repo 版本。

## [Unreleased]

## [0.23.0] - 2026-12-24

### Added

- Codex `verify --diagnose` 列出目前模式已設定的防護項目，並標明直接 MCP 呼叫、外部權限及宿主驗證的界線。新增跨平台 MCP 權限指引。

### Changed

- Codex 的兩種 harness 模式支援更多 PowerShell 唯讀參數，包含 `Get-Content -Tail`、`-Raw`、`-Encoding`、`Select-String -Context` 及專案內的檔案與路徑查詢。參數名稱須直接書寫，不接受以引號包住的旗標。
- Codex 安裝、驗證、移除、核准與快取管理的主要提示改為中英雙語，驗證失敗時提供對應的檢查步驟。
- Codex `select` 成功訊息改用繁體中文與英文，分開顯示已儲存的設定、專案套用狀態與 Hook 驗證步驟。版本雜湊與快取資訊移至末尾。

## [0.22.1] - 2026-12-24

### Fixed

- 修正 Codex harness 與 integrated-harness 誤攔截 PowerShell `Select-String`（含 `sls`）搭配 `-SimpleMatch` 搜尋引號內的括號、`C++`、`*` 或 `?` 等文字的問題。

## [0.22.0] - 2026-12-24

### Added

- Claude `integrated-harness`（plugin `0.11.0`）政策檔新增 `## 受信任外掛流程 Allowlist`，預設關閉。
  人類列入 `claude-security:scan` 後，只放行 Claude Security 完整掃描的固定命令，仍須通過計畫、
  允許修改範圍與 `strict` 人工核准。既有政策檔不受影響。尚未在護欄下實機跑完一次掃描。

### Fixed

- Codex harness 與 integrated-harness 的 PowerShell 唯讀判定支援檔案類型、檔名篩選、文字搜尋選項與依指令查詢別名，維持專案路徑限制。
- Codex integrated-harness 的 strict 攔截訊息區分指令、參數、路徑、串接、管線及重新導向，並修正 `pwd; pwd` 顯示為 `unknown` 的問題。

## [0.21.0] - 2026-12-23

### Changed

- **相容性變更**：Codex 在 Windows 未指定 shell 時預設使用 PowerShell 規則。過去以 Bash 唯讀指令放行的 `ls`、`cat`、`pwd`，若參數或路徑不符合規則，將回到原模式的計畫與核准流程。
- Codex harness 與 integrated-harness 對 PowerShell 常用唯讀指令及別名套用相同參數與路徑檢查。strict 白名單拒絕訊息新增指令名稱與規則代碼。
- Claude、Codex 與 Antigravity 的共用唯讀判定支援單獨的 git --version。

## [0.20.2] - 2026-12-23

### Fixed

- 修正 Codex 外掛從相符的本機快取執行 `bootstrap` 時，因 `codex plugin list --json` 逾時而無法安裝 loader 的問題。

## [0.20.1] - 2026-12-16

### Fixed

- 修正 Codex marketplace 安裝指引：`plugin list --json` 回報的快取目錄下，實際 plugin
  內容位於 `local/`；Windows PowerShell 與 Bash 範例現在會同時相容 marketplace 快取與
  直接指向 plugin 內容的 development source，避免找不到 `hooks/manager.py`。

## [0.20.0] - 2026-12-13

### Added

- Copilot 的 `decomposition-gate` 與 `sensitive-data-guard` 新增獨立 marketplace
  與 Agent Plugins 1.0 套件；共用轉接器將既有 PreToolUse 決策轉為新版 Copilot 格式。
  兩種模式仍互斥，copy-in 保留。Marketplace 不提供提示詞阻擋，VS Code 端到端與
  Windows／Linux 實機行為仍待驗證，不宜作為正式防護。

### Changed

- 補齊 Antigravity CLI（`agy`）四種模式的**免 clone 遠端安裝**文件與同步說明（透過原生
  `agy plugin install https://github.com/ashiyasayo/ai-guardrail-kit/tree/<ref>/antigravity/plugins/<mode>`
  支援 branch 或發布 tag 釘版，並誠實揭露平台不支援自建第三方遠端 marketplace、僅限
  `user` scope 及繞過 selector 互斥／回滾的邊界），同步更新 `README.md`、`CLI_REFERENCE.md`、
  `ARCHITECTURE.md`、`VERSIONING.md` 與四個 `antigravity/plugins/*/README.md`。
- 擴充 `tests/antigravity_plugins_test.sh`，納入套件自包含與 Git `100755` 權限位檢查、
  跨文件遠端安裝契約驗證、隔離 `HOME` 原生 `agy plugin` 安裝／查詢／移除驗證，以及
  `AGK_LIVE_REMOTE_TEST=1` 真遠端 GitHub 連網驗證路徑。

## [0.19.1] - 2026-12-13

### Changed

- 補齊 [README.md](README.md) 的 Antigravity CLI（`agy`）完整說明（含快速開始、scope 與原生
  CLI 範例、四模式能力／生命週期／共同限制對照表及維護注意事項），並於
  `README.md`、`CLI_REFERENCE.md`、`ARCHITECTURE.md`、`VERSIONING.md` 及四個
  `antigravity/plugins/*/README.md` 統一將 Antigravity CLI 版標示為**測試版**。

### Security

- **AGK-005（Critical）修正 shell ANSI-C quoting（`$'...'`）解析落差**：`shared/core/readonly_bash_rules.py`
  與 `shared/core/dangerous_command_rules.py` 先前未處理 bash／zsh `$'...'` 跳脫序列及 `# ...'`
  註解單引號，可藉由 `ls $'\''; rm -rf / #'` 同時繞過唯讀白名單與紅線攔截。現已在
  `_split_safe_pipeline` 拒絕 `$'`／`$"`／`$(`／`${` 展開，並在 `dangerous_command_rules.py`
  加入 `_preprocess_shell_command()` 解碼 `$'...'`、忽略註解單引號並將換行視為命令分隔符。
- **AGK-006（Critical）補齊 Antigravity 平台工具涵蓋與 `cwd` 政策切換防護**：
  - `shared/antigravity/block_dangerous_commands.py` 與 `block_secrets.py` 現納入
    `mcp_agy-fast_fast_apply_edits.verify`、`call_mcp_tool` 內層命令參數及 `run_workflow.Script`；
  - `antigravity/plugins/decomposition-gate/hooks/decomposition_gate.py` 禁止挾帶 `verify`
    自建 `.gate_disabled` 或跳過拆解檢查；
  - `antigravity/plugins/{harness,integrated-harness}/hooks/plan_gate.py` 補齊 `verify`、
    `call_mcp_tool`、`run_workflow` 檢查，並強制 `fast_run_checks` 一律以專案根目錄讀取
    政策檔且限制 `cwd` 不得逸出專案。
- **AGK-007（High）擴充 `shared/core/dangerous_command_rules.py` 等價語法覆蓋**：補齊換行命令
  分隔、`VAR=1` 前置環境變數、修正 `command -p` 吞參數錯誤，以及 `git push -d/--delete`、
  `eval`、`xargs`、`<<<` here-string、`<(...)` 程序替換、多段管線（含 `perl`/`ruby`/`node`/`php`）
  與 `chmod 0777`／`a+rwx` 檢查。
- **AGK-008（High）消除 `TAIWAN_ADDRESS_PATTERN` 指數級 ReDoS**：`shared/core/pii_patterns.py`
  移除 `村|里` 後與 `[一-龥]` 重疊的無界重複，避免長重複字元觸發逾時（防範 Antigravity／Copilot
  逾時 fail-open）。
- **AGK-009（Medium）收緊 `shared/core/secret_rules.py` 佔位符豁免**：`YOUR_` 改為僅大寫豁免、
  `${...}` 僅限純變數名稱，且不分 `is_shell` 一律檢查 POSIX 參數展開（`:-`/`-`/`:=`/`=`/`:+`/`+`）
  的預設值。
- **AGK-010（Medium）保護各平台護欄設定與 selector 目錄**：`light` 與 `harness` 模式下檔案工具
  亦不得改寫 `.claude/settings*.json`／`.claude/hooks/`（Claude）、`.codex/guardrail/`
  （Codex，含 `runtime.json`）與 `.antigravity/guardrail/`（除拆解檔外）／`~/.gemini/`
  （Antigravity）。
- **AGK-011（Low）修正 Codex `strict_command` 空白 allowlist 項目放行缺陷**：
  `codex/plugins/integrated-harness/hooks/plan_gate.py` 拒絕空白或含環境變數指派的 allowlist 前綴。
- **AGK-012（Low）強化 CI／Release workflow 與 Antigravity launcher**：`.github/workflows/ci.yml`
  加上 `permissions: contents: read`，`ci.yml` 與 `release.yml` 的 `actions/checkout`／`setup-python`
  皆釘選完整 40-hex commit SHA；`shared/antigravity/launch.sh` 拒絕路徑穿越腳本參數。
- 更新受影響發佈版本：Claude plugin `sensitive-data-guard`（`0.2.3` → `0.2.4`）、`harness`
  （`0.7.6` → `0.7.7`，含 copy-in）與 `integrated-harness`（`0.10.0` → `0.10.1`，含 copy-in）；
  Antigravity plugin `decomposition-gate`／`sensitive-data-guard`／`harness`（`0.1.0` → `0.1.1`）與
  `integrated-harness`（`0.1.1` → `0.1.2`）；並透過 `scripts/sync-all` 同步四平台與重建 Codex
  runtime archives。

## [0.19.0] - 2026-12-12

### Added

- Claude `integrated-harness`（plugin `0.10.0` 與 copy-in）政策檔新增
  `## 計畫前可用唯讀 MCP 工具 Allowlist`：人類逐項列出的 MCP 工具
  （完整 `mcp__<server>__<tool>` 名稱、精確比對、不支援萬用字元）可在拆解文件建立前
  呼叫，解決 SessionStart 建議使用 codebase-memory 等唯讀查詢、計畫閘門卻一律攔截的矛盾。
  範本預設為空；任一項格式不合格（萬用字元、內建工具名稱如 `Write`／`Bash`）時整份
  清單失效（fail closed）。列入只解除計畫前呼叫，不構成授權。

### Fixed

- 修復 Claude `integrated-harness`（plugin 與 copy-in）與 Antigravity
  `integrated-harness`（`0.1.1`）的 `plan_gate.py`：`## 允許修改範圍` 段落內出現
  `### ` 子標題時，子標題被當成不合格清單項目，使整份範圍失效，所有受閘門管制的工具都
  收到「允許修改範圍必須使用 Markdown 清單」這個難以理解的拒絕訊息。現在段落遇到任何
  Markdown 標題即結束：子標題之前的路徑照常有效，之後的路徑不計入範圍。Codex 的
  `scope_section()` 本來就略過非清單行，不受影響。

## [0.18.1] - 2026-12-12

### Fixed

- 修復 `shared/core/dangerous_command_rules.py` 的危險指令偵測迴歸：
  `DROP/TRUNCATE` 與 `/etc/shadow`／`/etc/passwd` 讀取規則先前只在
  tokenize 失敗時才有原始字串 regex 保底，改用白名單外指令
  （如 `mongosh`、`scp`）即可繞過；現已針對這兩條規則恢復與指令名稱
  無關的保底比對，且不影響既有結構化規則（如強制推送主幹判斷）的精確度。
- 修復 `decomposition_gate.py`（copy-in 與 plugin）在 Python 3.9 的
  `TypeError`：`detect_bash_write_intent` 的回傳型別標註由 PEP 604
  `str | None` 改為 `typing.Optional[str]`。

## [0.18.0] - 2026-12-12

### Added

- 新增 **Antigravity CLI (`agy`)** 完整四模式支援（`decomposition-gate` `0.1.0`、`sensitive-data-guard` `0.1.0`、
  `harness` `0.1.0`、`integrated-harness` `0.1.0`，位於 `antigravity/plugins/`）：
  - 以 `shared/antigravity/` 為 hook 與思考協定單一來源（`launch.sh`、`hook_protocol.py`、`pii_patterns.py`、
    `block_pii_prompt.py`、`redact_sensitive_info.py`、`block_secrets.py`、`block_dangerous_commands.py`、
    `reasoning-protocol.md`、`reasoning-protocol-subagent.md`），並透過 `PreToolUse` fail-closed 啟動器包裝
    克服宿主 fail-open 預設。
  - `PreInvocation`（`invocationNum == 0`）於送模前阻擋提示詞個資；`PreToolUse` 支援 `overwrite` 寫入端個資去識別化，
    並涵蓋 `write_file`、`edit_file`、`run_command`、`manage_task(send_input)`、`run_workflow`、`mcp_agy-fast_*` 與
    `call_mcp_tool`（`harness`／`integrated-harness` 另豁免唯讀 `swarm(status/models)` 查詢，並管制 `add`/`kill`/`model`/`title`）。
  - 專案產物統一置於 `.antigravity/guardrail/`（個人政策位於 `~/.gemini/guardrail/orchestration-policy.md`），
    並以 `SessionStart` `conversationId != rootConversationId` 分流注入主代理／子代理協定。
  - `integrated-harness` 同步納入 `shared/skills/` 五個工作流技能。
  - 新增 `scripts/sync-antigravity-hook-copies`、`scripts/antigravity-mode-lib.sh`、`scripts/select-antigravity-mode`、
    `scripts/verify-antigravity-mode` 與完整測試套件（`antigravity_shared_sync_test.sh`、`antigravity_plugins_test.sh`、
    `antigravity_guardrail_test.sh`、`antigravity_mode_switch_test.sh`），並將 Antigravity 納入四平台 PII parity 測試。
  - 記錄 macOS `agy 1.5.29` Phase 0 實機 Spike 決策（`.docs/vault/decisions/2026-12-12-antigravity-cli-support.md`）；
    Windows（`cmd /c`）啟動器尚未實機驗證，hook timeout 仍屬宿主級 fail-open。

### Changed

- 抽取跨平台規則引擎核心至 `shared/core/`（`pii_patterns.py`、`secret_rules.py`、
  `dangerous_command_rules.py`、`readonly_bash_rules.py`），統一 Claude、Codex、Copilot 與
  Antigravity 四個平台的個資偵測／遮罩、硬編碼憑證偵測、危險指令規則，以及跨 Claude／
  Codex／Antigravity `harness`／`integrated-harness` 的引號感知唯讀終端檢索與純唯讀管線判定
  （放行引號內正則 `rg`/`grep`、`nl`、`sed -n '<range>p'`、唯讀 `find`、`git ls-files`/`ls-tree`/
  `grep`/`describe` 與經檢驗之純唯讀 `|` 管線，解除 `codex:security`／`claude:security`
  掃描誤攔，同時嚴格維持寫入／執行旗標與 `tee`/`xargs`/重導向/`$(...)` 攔截）：
  - 新增 `scripts/sync-core-rules` 並納入 `scripts/sync-all` 首位，自動將 `shared/core/`
    同步至 `shared/{claude,codex,copilot,antigravity}/` 及全部發佈 plugin／copy-in 副本。
  - 更新 `scripts/build-codex-runtime-archives.py` 納入 `secret_rules.py`、
    `dangerous_command_rules.py` 與 `readonly_bash_rules.py` 並重建 Codex runtime archives
    與 manifest。
  - Claude `integrated-harness` 預設政策範本的 `## 計畫前可載入技能 Allowlist` 另增列
    `claude:security` 與 `codex:security`（與既有 `claude-security:claude-security` 並列）。
  - Claude plugin 因攜帶統一核心模組與轉接層重構，遞增 PATCH 版號：`sensitive-data-guard`
    （`0.2.2` → `0.2.3`）、`harness`（`0.7.5` → `0.7.6`，含 copy-in）與 `integrated-harness`
    （`0.9.6` → `0.9.7`，含 copy-in）。
  - 新增 `tests/core_rules_sync_test.sh` 並擴展 `tests/pii_cross_platform_parity_test.sh` 共同守護
    `shared/core/` 與四平台規則一致。

## [0.17.0] - 2026-12-12

### Changed

- Codex harness 與 integrated-harness 的人類終端機核准改為單一命令；自動計算並
  比對操作雜湊，保留受保護核准庫、短效一次性與操作內容綁定。

### Security

- Claude 四個模式補上 `PowerShell` 工具缺口。原本只有 `Bash` 受命令檢查，PowerShell 可繞過：
  - `harness`（plugin `0.7.4` → `0.7.5`，含 copy-in）與 `integrated-harness`（plugin `0.9.5` →
    `0.9.6`，含 copy-in）：`block_dangerous_commands.py` 一律拒絕 PowerShell，已核准與排程任務
    皆不豁免。原本 integrated-harness 在核准生效後，PowerShell 不受紅線、核准紀錄與 strict
    allowlist 限制；harness 的 matcher 則完全沒有 PowerShell。**行為變更**：這兩個模式下的
    PowerShell 命令須改用 Bash 工具（例如 `pwsh -File <script>.ps1`）。
  - `decomposition-gate`（plugin `0.3.2` → `0.3.3`，含 copy-in）：PowerShell 一律視為寫入，
    拆解完成前攔截；命令提及 `.gate_disabled` 時一律攔截。
  - `sensitive-data-guard`（plugin `0.2.1` → `0.2.2`）：matcher 加入 PowerShell，PowerShell
    命令中的明文憑證同樣攔截。
  - Codex 不受影響：hook 只會收到 `Bash`／`exec_command`／`apply_patch`，沒有獨立的
    PowerShell 工具名。Copilot（Preview）未納入本次範圍。

## [0.16.0] - 2026-12-03

### Added

- Claude `integrated-harness`（plugin `0.9.4` → `0.9.5`，含 copy-in）政策檔新增
  `## 計畫前可載入技能 Allowlist`：人類列出的技能可在拆解文件建立前載入，範本預設列入
  `claude-security:claude-security`。修正啟用 integrated-harness 後無法載入 Claude Security
  技能的問題。清單只解除載入，技能內的操作仍受計畫、核准與 strict allowlist 管制；區段
  不存在時行為不變。
- 根層回歸測試納入原本孤立的模式內測試（`tests/claude_decomposition_gate_smoke_test.sh`、
  `tests/claude_integrated_orchestration_test.sh`、`tests/claude_integrated_smoke_test.sh`）
  與 Windows PowerShell 5.1 啟動器驗證（`tests/copilot_launcher_encoding_test.sh`），
  並在 `.github/workflows/ci.yml` 新增 `windows-smoke` job（同時移除重複的 Copilot
  smoke 步驟）。

### Changed

- Claude `integrated-harness` plugin 版在專案與個人層級都沒有政策檔時，改為唯讀讀取
  plugin 內附範本（仍為 `strict`），因此範本 allowlist 內的測試與建置入口可進入計畫流程；
  原本會封鎖所有一般 Bash。不會在專案寫入政策檔。內附範本同樣只能由人類修改。

- 修正安全檢核回歸與繞過缺口：
  - `AGK-001` 危險命令（Claude `harness` `0.7.3` → `0.7.4`、`integrated-harness` copy-in
    與 plugin、Codex `shared/codex/security_checks.py`）：循環剝除 `sudo`/`env`/`command`
    （保留 `command -v`/`-V` 唯讀查詢）/`nohup`/`timeout` 等 wrapper、支援 `bash -lc`/`-ec`
    等合併內嵌旗標與 `curl | sudo -E bash` 管線，並強化 `integrated-harness` 命令替換
    （`$(...)` 巢狀括號與反引號）檢查。
  - `AGK-002` 憑證檢核（Claude `sensitive-data-guard` `0.2.0` → `0.2.1`、`harness`、
    `integrated-harness`、Codex `security_checks.py`、Copilot `block_secrets.py`）：將
    `pattern.search` 改為 `finditer`，防止同行前方的佔位符掩護後方真實憑證；補齊 Bash
    未加引號指派的前後綴變數名稱（如 `export DB_PASSWORD=...`、`API_KEY_PROD=...`）。
  - `decomposition-gate`（Claude `0.3.1` → `0.3.2`、Copilot）：以真實路徑比對取代子字串
    `in` 豁免繞過，Claude 版另補齊 `NotebookEdit` `notebook_path` 檢查與 `JSONDecodeError`
    `exit 2` fail-closed，並納入 `tests/claude_marketplace_test.sh` 逐位元組守護。
  - `plan_gate.py`：Claude `harness` 補上換行／萬用字元檢查（`\n\r*?[]`）並拒絕未來時間戳
    `.plan_approved`；Codex `integrated-harness` 於 `standard`/`light` 模式補強 `Bash` 寫入
    `.codex/guardrail/` 管理目錄之攔截。
- 修正 Copilot 兩模式 Windows 啟動器 `launch.ps1` 的 UTF-8 BOM 編碼與 CP65001 環境下
  `.NET Process.StandardInput` 前置 BOM 問題（已在 Windows PowerShell 5.1／CP950／
  CP65001 驗證）；同步更新 `README.md` 與 Copilot 模式 README 的相容性警告文字，保留
  新版 Copilot harness 契約與 VS Code 端對端／macOS／Linux 尚未實機驗證之限制。
- 同步 `integrated-harness/.claude/orchestration-policy.md` 與 plugin 副本並加入逐位元組一致性
  檢查；清理 `scripts/codex-runtime-manager.py` 重複函式、移除過時未使用的
  `scripts/codex-mode-lib.sh`，並為 `scripts/build-codex-runtime-archives.py` 加入 `--ref`
  更新 `codex/runtime-manifest.json` 版本座標與新鮮度測試斷言。
- P1 邊界加固與管理入口一致化：
  - `shared/codex/pii_guard.py` 改經 `shared/codex/hook_protocol.py` `validate_event()`
    做完整 PreToolUse schema 驗證（fail-closed）；`codex/plugins/integrated-harness/hooks/plan_gate.py`
    的 `UNSAFE` 樣式補齊 `tee`/`xargs`/`find` 參數以與 `harness` 對齊。
  - `shared/claude/redact_sensitive_info.py` 改以逐項處理 `MultiEdit.edits`（消除 `\x00`
    分隔符碰撞風險），並與 `block_pii_prompt.py` 修正錯誤日誌文字為「保守攔截」；
    `integrated-harness` `approve_plan.py` 改為原子寫入並於 `plan_gate.py`（含 `harness`）
    加入 `.plan_approved` / `decomposition.md` 符號連結檢查。
  - 清理 5 份 `codex/plugins/*/.codex-plugin/plugin.json`：移除不符 `VERSIONING.md` 的過時
    `version` 欄位與過時 `Codex 原生 ask` 描述，並更正 `ai-guardrail-loader` 技能數量描述。
  - 統一 `scripts/claude-mode-lib.sh` 與 7 個 Codex Bash wrapper 的 Python 3.9+ 探測
    （嚴格遵守 `AI_GUARDRAIL_PYTHON`、依序探測 `python3`/`python`/`py -3`）；修正
    `select-claude-mode --remove --scope <scope>` 僅移除指定 scope 並對齊 `README.md` 與
    `docs/claude-marketplace.md` 說明。
- P2 偵測精度、跨平台 DX、統一同步與文件清理：
  - 危險命令（Claude `harness`/`integrated-harness`、Codex `security_checks.py`）：正規化
    Windows `\` 路徑與 `.exe`/`.cmd`/`.bat` 副檔名、新增 `Remove-Item`/`rd /s`/`del /s`/
    `cmd /c` 偵測、補齊 `base64 -d | sh` 與 `echo`/`printf | bash|sh` 管線、新增
    `git push origin :main` 保護分支刪除與省略 refspec 強推攔截、對齊 `--git-dir`/
    `--work-tree` 旗標跳過，並將 Codex 命令替換改為尊重單引號與巢狀括號的掃描器。
  - 憑證與三平台個資（`shared/{claude,codex,copilot}/pii_patterns.py`）：新增多行 YAML
    block scalar 憑證規則；台灣身分證加入官方加權檢核碼驗證並支援小寫與新式外來人口
    統一證號 `[A-Za-z][1289]\d{8}`；手機新增 `+886` 遮罩與識別；台灣地址新增 `之\d號`、
    鄉村 `村/里/鄰` 與全形數字支援。
  - 閘門、Context 與 Copilot 適配：Codex `integrated-harness/hooks/plan_gate.py` 補齊
    `bundled_policy_path()` 回退保護與 `strict` 模式 `git add`/`commit` 細粒度規則；Claude
    marketplace `inject_protocol.py` 在注入 `ORCHESTRATOR.md` 時精簡重複提醒；Copilot
    `shared/copilot/hook_protocol.py` 將 `tool_use_id`/`transcript_path` 改為選填並於
    `decomposition_gate.py` 納入新版 `Write`/`Edit`/`MultiEdit`/`Bash` 工具名。
  - Codex Loader 與維護工具：`LOADER_VERSION` 升至 `1.1.0`、在 `$CODEX_HOME/guardrail/bin/`
    部署 Windows `.cmd` shims、於 `codex-runtime-manager.py` 新增跨平台 `refresh-ref` 與
    `bootstrap` 子命令；將 Codex hooks（`hook_protocol.py`、`pii_guard.py`、`session_start.py`）
    改為明確 UTF-8 stdio 以免英文 Windows（`cp1252`）+ `PYTHONUTF8=0` 時 `UnicodeEncodeError`；
    新增 `scripts/sync-all` 與 `tests/sync_all_test.sh` 統一守護全部
    副本；更新 `harness/README.md`、標記 `harness/fable-orchestrator-prompt.md` EOL，並於
    `integrated-harness/tests/smoke_test.sh` 補上 `v0.16.0` skill allowlist 測試。

## [0.15.1] - 2026-11-13

### Changed

- Codex 提示補上有效模式與 scope、模式切換後驗證、失敗重試、發布 commit 來源與 shell 標示；移除驗證不提示重新啟用，診斷成功不重複診斷。

- Codex Loader 安裝與 selector 驗證成功後顯示設定狀態、下一步指令及宿主信任提醒，涵蓋 checkout、marketplace 與全域安裝入口。

## [0.15.0] - 2026-11-12

### Added

- Claude marketplace 版 `integrated-harness`（plugin `0.9.3` → `0.9.4`）新增 `SubagentStart`
  hook（`hooks/inject_subagent_protocol.py`），在子代理啟動時以 `additionalContext` 注入
  `reasoning-protocol-subagent.md`。先前 marketplace 版的子代理收不到這份協定。依官方 hooks
  文件，`SubagentStart` 不能阻擋子代理建立，只能注入 context；協定檔缺失或無法讀取時 hook
  不輸出並正常結束。copy-in 版不變，仍由 `CLAUDE.md` 指向協定，不註冊此事件。未對所有子代理
  設定 matcher。已在真實 Claude Code 環境人工驗證：子代理自述 context 內有該協定且內容與檔案
  相符，主代理 context 沒有；此驗證為子代理自述，未以 debug log 佐證。該事件的版本需求官方
  文件未載。

## [0.14.0] - 2026-11-12

### Changed

- Claude marketplace 版 `integrated-harness`（plugin `0.9.2` → `0.9.3`）現在會在
  SessionStart 注入 `ORCHESTRATOR.md` 治理政策。先前只有 copy-in 版透過 `CLAUDE.md` 的
  `@ORCHESTRATOR.md` 載入，marketplace 版模型看不到授權、外部副作用、驗收與失敗揭露邊界
  （確定性 hooks 的硬性關卡不受影響）。copy-in 版不變，不會重複注入；plugin 內新增
  `ORCHESTRATOR.md` 副本，由 `tests/claude_marketplace_test.sh` 守護與來源逐位元組一致，
  政策檔缺失或無法讀取時 hook 仍輸出基本提醒與協定。每個 session 多約 75 行 context。
  子代理協議 `reasoning-protocol-subagent.md` 在 marketplace 版仍不載入：SessionStart
  不會對子代理觸發，尚無已驗證的替代入口。

## [0.13.1] - 2026-11-12

### Changed

- Codex runtime manager 呼叫外部 `codex`（loader 安裝／移除、marketplace 移除）失敗時，
  `E_HOOK_FAILED` 現在會帶出結束碼與去敏、截斷後的 stderr，例如
  `Codex plugin operation failed (exit 42: …)`；逾時與啟動失敗則帶逾時秒數或例外類型。
  先前只有固定字串，無法分辨是找不到 Codex、執行失敗還是被 Codex 拒絕。訊息只經由 CLI
  的 stderr 輸出，hook 通道仍只輸出錯誤代碼。去敏為盡力而為：遮蔽家目錄與使用者目錄、
  URL 內嵌帳密、`token`／`secret`／`password`／`api_key`／`authorization` 類賦值、
  `Bearer` 值與常見前綴 token，單行且最多 300 字元。`uninstall` 在最後一步移除
  marketplace 失敗時，重新包裝的訊息同樣保留內層診斷：
  `guardrail removed but marketplace removal failed: Codex marketplace operation failed (exit 42: …)`。

## [0.13.0] - 2026-11-11

### Changed

- Claude `integrated-harness` 推理協定（plugin `0.9.1` → `0.9.2`）消除互相矛盾的子代理
  規則：「三個以上外部依賴、核心金流、權限架構」現在只是載入
  `subagent-driven-development` 流程的條件，其餘工作是否委派依協定的規模與獨立性準則
  判斷。`subagent-driven-development` 技能（Claude 與 Codex loader 共用）的措辭同步由
  「常規任務禁止派發子代理」改為「常規任務不套用本流程」。
- Claude `integrated-harness` 的 `plan_gate.py` 現在會在拆解文件建立前放行 `Skill` 載入
  本套件隨附的五個工作流技能（固定名單，接受不帶前綴或 `integrated-harness:` 前綴的
  名稱）；先前連用來產出拆解的 `brainstorming` 都必須等拆解與核准完成才能載入。其他
  技能維持原本的計畫與核准要求，載入後的寫入與派工仍各自受閘門管制。協定同步說明此
  行為。
- 同一協定的拆解與探索階段改為只列與任務相關的面向、不再要求固定至少兩個方案，
  與 `decomposition-gate` 版協定的校準一致；高風險工作仍須完整執行五個階段。
- 拆解範本：`integrated-harness` 的「允許修改範圍」範例改為佔位符，避免範例路徑被
  原樣留下；`decomposition-gate`（plugin `0.3.0` → `0.3.1`）移除「窮舉所有面向」。
- `integrated-harness/CLAUDE.md` 改以 `@ORCHESTRATOR.md` 匯入治理政策，不再依賴模型
  自行讀取。

## [0.12.0] - 2026-11-04

### Fixed

- Codex 專案拆解文件統一至 `.codex/guardrail/plan/decomposition.md`，與 selector、政策及
  Codex 專案設定共用 `.codex/guardrail/` 命名空間；只有固定計畫檔保留模型可寫的窄化
  例外，其他 `.codex` 控制檔仍受保護。integrated-harness SessionStart 會在新路徑不存在
  時安全搬移舊版 `.guardrail/plan/decomposition.md`，不覆寫既有新檔。
- Codex runtime manager 在 Windows 需要執行 extensionless plugin 測試腳本時，若 `PATH`
  先解析到 WSL 的 `System32\\bash.exe`，現在會從 `git.exe` 安裝位置回退到 Git for
  Windows Bash；global install、mode switch 與 marketplace refresh 不再因錯誤 Bash
  launcher 回報 `E_HOOK_FAILED`。
- Codex `integrated-harness` 現在與 Codex `harness`、Claude 的既有行為一致，會在計畫建立前
  放行經窄化解析的唯讀探索命令（例如 `rg`、`cat`、`git status`）；含 shell operator、
  可執行 helper 或輸出寫入旗標的命令仍須通過原有計畫與操作核准，避免唯讀盤點本身造成鎖死。
- Codex `integrated-harness` 的 plan-only 例外現在接受同一 patch 內重複但全部指向
  `.codex/guardrail/plan/decomposition.md` 的目標，不再誤落入計畫檔保護拒絕；混合其他目標與
  實作目標仍維持拒絕。Codex 預設政策也補齊實際模式語意，並與 Claude 對齊共同的
  strict 測試／建置 allowlist。
- Codex `integrated-harness` 的 `standard`／`light` 核准語意現與 Claude 對齊：standard
  保留拆解與允許修改範圍但免人工核准；light 只要求基本拆解，不強制範圍且免人工核准。
  strict 的 allowlist、一次性操作收據及永久安全防線維持不變。

## [0.11.4] - 2026-11-02

### Fixed

- Codex `integrated-harness`：SessionStart 現在會安全建立缺少的
  `.guardrail/plan/decomposition.md` 最小草稿，避免模型在首次編輯時因尚未主動建立拆解文件而
  立即遭計畫閘門阻擋；既有計畫不會被覆寫，符號連結等不可信路徑則維持 fail-closed。
- Codex `harness`／`integrated-harness`：允許模型在取得操作憑證前建立名稱綁定操作 SHA-256 的
  `.guardrail/approval-requests/*.diff` 審查產物，並補強 decomposition gate、skills 與 CLI 指引，
  避免待審 patch 本身被核准閘門阻擋。

## [0.11.3] - 2026-10-29

### Fixed

- Codex's globally installed loader and `decomposition-gate` skills now explain how to write a useful
  `.guardrail/plan/decomposition.md`; its marketplace description now uses the
  path enforced by the hook.

- Codex `integrated-harness` now gives a fillable plan structure and requires one
  complete, copy-ready operation approval command line when a receipt is needed.
  The command authorizes one operation bound to the plan and policy hashes, not
  the plan in general.

## [0.11.2] - 2026-10-29

### Fixed

- Release workflow now verifies the `origin/main` ref provided by checkout directly, avoiding a
  redundant fetch that failed on the hosted runner.

## [0.11.1] - 2026-10-29

### Fixed

- Release workflow now explicitly fetches `main` before verifying that a release tag points
  to a commit merged into the protected branch.

## [0.11.0] - 2026-10-29

### Security

- Claude `harness`（`0.7.2` → `0.7.3`）、Claude `integrated-harness`（`0.9.0` →
  `0.9.1`）與 Codex loader／兩種核准模式現在明確要求：AI 遇到人工核准時必須顯示含
  實際直譯器、核准程式與專案絕對路徑及操作參數的完整可複製命令，不得只報核准需求、
  相對路徑、placeholder 或 SHA；核准命令仍只允許人類在自己的終端機執行。

- Codex `ai-guardrail-loader` 完成 AGK-003 遠端 runtime 信任邊界修正：GitHub 來源現在只接受
  使用者明確提供的 40 位 immutable commit，不再接受 branch、tag、隱含 `main` 或
  `AI_GUARDRAIL_ALLOW_MUTABLE_REF`；manifest v2 移除無法成立的 self-commit／完整 URL，改由
  官方 GitHub Release 發布外部 40 位 SHA，再以該 SHA、官方 repository 與受驗證相對路徑
  推導 archive URL。local／test／offline 與既有已快取 selector 行為不變。

## [0.10.0] - 2026-10-28

### Added

- Claude `integrated-harness` 的 `plan_gate.py`（copy-in 與 marketplace）新增 strict
  模式 git 專屬規則：人類在 strict allowlist 加入 `git add`／`git commit` 後，
  `git add` 只接受允許修改範圍內的相對路徑（可加入範圍內 `.claude/` 底下的檔案），
  拒絕 `-A`、`--all`、`-u`、`-f` 等選項、`.`、上層目錄、pathspec magic 與絕對路徑；
  `git commit` 只接受 `-m`／`--message`，拒絕 `--amend`、`--no-verify`、`-a`、指定路徑
  與無訊息提交。allowlist 未列 git 指令、standard／light 模式及核准旗標保護的行為不變；
  git 指令仍須通過拆解與人工核准。Codex 因每個指令皆以完整指令 SHA-256 的終端機收據
  核准，未加入此規則。
- 從 obra/superpowers 的 `test-driven-development` 精簡改編同名技能，以
  `shared/skills/` 為單一事實來源，同步發佈至 Claude integrated-harness
  copy-in／marketplace 與 Codex loader。依組織規範調整：只路由可由自動化測試觀察的
  新功能、修錯與行為變更；「先寫碼就刪除」改為只撤回自己未受測試保護的草稿；驗證
  深度依影響面調整，但完成前須執行專案標準測試入口並據實回報失敗；加入測試資料不得含
  憑證或真實個資、識別字使用英文，以及既有 Classic ASP／VB.NET／Laravel 先補特徵測試
  的規則。`writing-good-tests.md` 的測試品質規則濃縮進 `SKILL.md`。
- Claude `reasoning-protocol.md`（copy-in 與 marketplace）與 Codex
  `integrated-harness` 技能指引加入 TDD 路由。
- Claude `integrated-harness` 拆解範本（copy-in 與 marketplace）借鏡 superpowers
  `writing-plans`：「執行計畫」加入「驗證指令 → 預期輸出」格式，並新增選填的
  `## 介面`（跨模組或步驟相依時列出產出／使用的簽章）與 `## Review Focus`（高風險
  工作列出測試未涵蓋的輸入及預期行為）。新區段位於允許修改範圍之後，hook 檢查項目
  不變，既有拆解文件格式仍然相容。

### Changed

- Claude `integrated-harness` plugin 版號由 `0.8.0` 升為 `0.9.0`。
- README 新增「與 Superpowers plugin 的差異及安裝建議」章節：對照觸發方式、規劃
  產物、worktree、子代理、審查與 TDD 的差異，說明同時安裝的衝突，並建議使用
  `integrated-harness` 的專案以 `enabledPlugins` 停用完整 Superpowers plugin。

## [0.9.0] - 2026-10-28

### Added

- 從 obra/superpowers 的核心方法精簡改編 `brainstorming`、
  `systematic-debugging`、`subagent-driven-development` 與 `requesting-code-review`，
  以 `shared/skills/` 為單一事實來源，同步發佈至 Claude
  integrated-harness copy-in／marketplace 與 Codex loader；Codex mode runtime 不重複
  攜帶技能。
  未引入完整 Superpowers plugin 或 `using-superpowers` 入口；移除極低機率強制觸發、
  計畫階段完整寫碼、全域強制 subagent 與 Git worktree 綑綁，並新增跨發佈副本同步
  測試。只有明確採用子代理驅動開發時，才自動執行 fresh-context 的 Spec Compliance
  與 Code Quality 雙重審查；Critical／Major finding 會在技能工作流中阻塞完成，
  review 每階段最多兩輪。此關卡不宣稱為 hook 強制的確定性安全控制。

### Fixed

- `sync-shared-skills` 現拒絕目標檔與父目錄 symlink，避免同步時跟隨連結寫出 repository
  邊界；同時移除無實際載入入口的 Codex integrated-harness 技能副本。
- Codex 全域快速指引補上 Windows PowerShell 的 loader bootstrap 步驟，避免在 manager
  尚未部署前直接執行 selector。

### Changed

- Claude `integrated-harness` plugin 版號由 `0.7.3` 升為 `0.8.0`。風險路由加入
  reasoning protocol，而非 `orchestration-policy.md`；後者繼續只承載授權、成本與
  環境治理邊界。

## [0.8.1] - 2026-10-16

### Changed

- Claude `harness`（`0.7.0` → `0.7.2`）與 `integrated-harness`（`0.7.1` →
  `0.7.2`）的 plugin 版號已對齊 `v0.7.2`，反映兩模式在該次發版中
  一併變更的 `plan_gate.py` 核准提示行為。`decomposition-gate`／
  `sensitive-data-guard` 未變更，版號維持不動。

### Fixed

- Claude `integrated-harness`（`0.7.2` → `0.7.3`）的 `plan_gate.py` 原本以子字串
  比對 Bash 指令中的 `.claude`，連名稱只是前綴相同的目錄（例如 Claude Security
  固定使用的 `CLAUDE-SECURITY-<時間>/.claude-security-run`）也一律攔截，且此規則
  先於核准模式判斷，切換 `strict`／`standard`／`light` 都無法解除。現改為只比對
  完整路徑段 `.claude`；`.claude/…`、`.claude*`、`.claude.json` 等仍維持攔截。
  copy-in 與 plugin 兩份同步修正；`harness` 模式與 Codex 無此規則，不受影響。

## [0.8.0] - 2026-10-04

### Fixed

- Codex 四模式採官方 `Bash`／`tool_input.command` 事件與 `updatedInput.command`，
  修正 shell hook 未觸發、patch 誤拒絕及 PII 未改寫；保留無衝突的舊輸入別名。
- Codex harness／integrated-harness 不再回傳未受支援的 `ask`；改由人類終端機
  審閱並建立 10 分鐘一次性操作核准，綁定專案、cwd、模式、操作、計畫及政策。
- Codex 拆解草稿移至工作區 `.guardrail/plan/decomposition.md`，避免要求模型寫入
  沙箱保護的 `.codex/`。既有計畫須人工遷移；light 模式計畫仍由人類管理。
- Codex verifier 新增 `--diagnose`，檢查有效 selector 與 loader 接線，明確區分
  cache 驗證、hook 信任與宿主執行證據；全域安裝器依 runtime manifest 選擇發布 ref。
  同步更新 loader、runtime archives 與測試。

### Migration

- 更新 loader 與 runtime 後重新 `/hooks` 審閱並開新 thread；既有釘版不會自動更新。
  核准庫不得授予模型寫入權限，hook 若無法消耗憑證會拒絕操作。詳見
  `docs/codex-hook-compatibility.md`。

## [0.7.2] - 2026-09-23

### Changed

- Codex `ai-guardrail-loader` 的 `dispatch()` 在子 hook（實際 entrypoint）以非 0
  exit code 結束時，`_failure_output` 現會附上觸發的 slot 名稱（例如
  `pretool.security`／`pretool.pii`／`pretool.plan`），例如
  `"AI Guardrail unavailable (E_HOOK_FAILED): pretool.security"`；原本這個情境
  只會回傳固定字串 `"AI Guardrail unavailable (E_HOOK_FAILED)"`，使用者無法從
  Codex CLI 的錯誤介面判斷是哪一類 hook 出問題。已同步套用到
  `scripts/codex-runtime-manager.py`（規範來源）與
  `codex/plugins/ai-guardrail-loader/hooks/manager.py`（發佈副本）。事件過大
  或事件本身無法解析等更早期的失敗路徑（此時尚未解析出 slot）不受影響。

- Claude `integrated-harness` 在 `strict` 模式下因缺少或過期人工核准而攔截時，
  攔截訊息現會額外提示可請人類將 `orchestration-policy.md` 的 `Approval Mode`
  改為 `standard`（仍需拆解與允許修改範圍）或 `light`（僅需拆解），不論被攔截
  的工具是 `Write`／`Edit`／`Bash` 或委派子代理（`Agent`／`Task`）皆適用；
  政策檔仍只能由人類編輯，模型無法藉此自行降低核准門檻。

### Fixed

- Claude `harness` 模式（copy-in 與 plugin）的計畫閘門核准提示，現會印出
  `.claude/.plan_approved` 的完整絕對路徑（並依平台加上殼層引號），取代原本
  寫死的相對路徑字串 `touch .claude/.plan_approved`；人類或 AI 都能直接複製
  貼上執行，不需自行在檔案系統中查找核准旗標檔的實際位置。`integrated-harness`
  模式的 `approve_plan.py` 提示原已輸出完整絕對路徑，不受影響。

## [0.7.1] - 2026-09-21

### Fixed

- Claude `integrated-harness` 的核准指令現會附上明確的 `--project-dir`，
  `approve_plan.py` 並保留 `CLAUDE_PROJECT_DIR` 與目前目錄 fallback，避免人類終端
  位於其他目錄時把核准寫到錯誤 workspace。Claude plugin 版號更新為 `0.7.1`。
- Claude 與 Codex `integrated-harness` 的「允許修改範圍」現支援反引號路徑後的
  同行說明，例如 ``- `src/app.py` — 主程式``；未加反引號的項目仍將整行視為
  路徑，維持既有相容性。

## [0.7.0] - 2026-09-09

### Added

- 新增 Codex `uninstall-codex-guardrail` 一鍵解除安裝入口。預設僅列出會受影響的受管
  selector，必須明確指定 `--confirm` 才移除 selector、loader、受管 hooks 與 marketplace；
  `--prune-cache` 才會額外清除未引用 runtime cache，個人 policy 與無關 hooks 一律保留。
- 新增開發者便利腳本 `scripts/refresh-codex-guardrail-ref`，把「切換 Codex
  marketplace／loader plugin 到新 ref」原本要手動執行的 marketplace
  remove/add、plugin remove/add、`install-codex-guardrail-loader --update`
  五個步驟收成一行指令。僅封裝既有 `codex` CLI 呼叫，不引入新的信任邊界；
  僅適用於已有本機 checkout 的情境，不經 checkout 的手動序列仍保留在
  `CLI_REFERENCE.md`。
- 補齊 Claude、Codex 與 copy-in 發佈型態的解除安裝說明。Codex 現明確要求依序移除
  所有 selector、在 marketplace 尚存在時卸載 loader、最後移除 marketplace，避免受管
  hooks 與全域工具殘留；copy-in 說明則明確要求只移除本套件加入的 entries／檔案，保留
  使用者既有設定。

## [0.6.1] - 2026-09-07

### Fixed

- Codex `ai-guardrail-loader` 的 runtime cache 完整性驗證（`verify_cache`）不再
  把執行 hook 時 CPython 自然產生的 `__pycache__`／`.pyc`／`.pyo` 衍生檔誤判為
  payload 遭竄改而回報 `E_CACHE_CORRUPT`；同時 hook 執行環境新增
  `PYTHONDONTWRITEBYTECODE=1`，避免再產生這類衍生檔。影響 Codex 全部模式；
  既有已受影響的 runtime cache 會在下次驗證時自動視為合法，不需要手動
  prune 或重新安裝。
- 修正上述失敗（以及其他任何 runtime 錯誤）觸發 fail-closed 時的輸出格式：
  `manager.py` 的 `_failure_output()` 與 loader 自身更早期的
  `_fail_closed()` 先前對 `UserPromptSubmit` 事件一律回傳 PreToolUse 專用的
  `permissionDecision` 形狀，導致 Codex 回報「hook returned invalid user
  prompt submit JSON output」而掩蓋真正的錯誤代碼；現在 `UserPromptSubmit`
  改回傳 `{"continue": false, "stopReason", "systemMessage"}`，與既有
  `pii_guard.py` 的輸出形狀一致。

## [0.6.0] - 2026-09-07

### Security

- Claude（`harness`、`integrated-harness`）與 Codex（全部模式）的危險命令攔截，
  修正 `git -C <path> reset --hard`／`push ... --force`、`sudo -- rm`／
  `sudo -u <user> rm`，以及可執行任意內嵌程式碼的直譯器（`python3 -c`、
  `pwsh -Command` 等）等等價繞過形式；新增可安全遞迴解析的 `bash -c`／`sh -c`
  巢狀檢查（AGK-001）。Copilot 目前不提供危險命令防護，不受影響。
- Claude（`harness`、`integrated-harness`、`sensitive-data-guard`）、Codex（全部
  模式）與 Copilot（`sensitive-data-guard`）的憑證攔截，修正 placeholder 判斷
  從「命中內容任一處含 EXAMPLE／PLACEHOLDER 等子字串即豁免」改為「擷取出的憑證
  值本身須完整符合明確的佔位符格式」，避免真實憑證只要附帶這類子字串就繞過偵測
  （AGK-002）。
- Codex `ai-guardrail-loader` 的 runtime manifest 驗證新增：manifest 自報的
  `commit` 必須與請求的不可變 commit ref 一致、每個模式的 archive URL 必須以
  路徑區段方式綁定該 commit；`select-codex-mode` 對 github 來源的全新安裝預設
  不再信任可變的 `main` 分支，未指定 `--ref <commit-or-tag>` 時會拒絕並提示，
  可用 `AI_GUARDRAIL_ALLOW_MUTABLE_REF=1` 明確選擇退回舊行為（AGK-003）。已隨附
  修正 `codex/runtime-manifest.json` 的 archive URL，改為指向其宣告的 commit
  而非可變分支。
- Codex `ai-guardrail-loader` 的 `resolve_runtime` 現在會要求 project／local
  selector 已登錄於受保護（`CODEX_HOME` 之下、專案不可寫）的 selector registry
  且 path/scope/digest 完全一致才會採用，避免未受信任專案提交指向已快取合法
  runtime 的 selector 來降級使用者原本期待的防護模式（AGK-004）；`user` scope
  與經由 `select-codex-mode` 本機指令登錄的既有流程不受影響。

### Fixed

- Codex Loader 在 Windows 改以 PowerShell 原生 `$env:...; & <python>` hook command 啟動，
  避免將 POSIX 的環境變數前綴當作 PowerShell 命令而使所有 hook 在 Loader 前失敗。
- Codex marketplace 將四個由 loader 管理的 legacy mode 標示為 `NOT_AVAILABLE`，
  取代目前 schema 不接受的 `DEPRECATED`，使遠端 marketplace 註冊可解析 manifest。
- 移除 Codex loader manifest 中誤指向 hook 資料夾的 `hooks` 欄位，避免 Codex 將資料夾
  當成 hook 設定檔讀取而在 Windows 回報存取被拒。

### Documentation

- 說明 remote controller 用戶端無法執行 `!` 命令或平台原生核准 UI 時，不能繞過 strict
  授權；並記錄手機低風險開發的預先設定、patch-only、PR 與 CI 流程。
- 補上 Windows PowerShell 以 plugin 內附 Python manager bootstrap loader、設定與驗證 Codex
  全域 `user` fallback 的流程，以及 `/hooks` 審閱信任步驟，不再要求 Git Bash 或 WSL。

## [0.5.0] - 2026-09-03

### Fixed

- Codex global `integrated-harness` installer 改以偵測到的 Python 直譯器執行 runtime
  manager，修正 Linux checkout／CI 中 manager 檔案沒有 executable bit 時的安裝失敗。

### Added

- Codex 新增單一 `ai-guardrail-loader` marketplace plugin、SHA-256 驗證的 runtime
  manifest/archive、內容定址 cache、project/local/user selector 與離線 dispatch。
- Codex loader plugin 自帶 manager、selector、verifier bootstrap，可部署到
  `$CODEX_HOME` 而不依賴 checkout；新增 A/B project、archive 安全性、payload integrity、
  rollback、selector registry、prune 與 global wrapper 測試。

### Changed

- Codex mode 切換不再安裝或移除四個 legacy mode plugin；global integrated-harness
  installer 改為 loader + user fallback 相容 wrapper。

### Documentation

- 統一 README 對四種產品模式的說明；明確區分四種互斥模式、三個 Claude copy-in
  目錄及 integrated-harness 的三種核准模式，避免將不同層級的數量混為一談。
- 澄清 Codex 管理 wrapper 的 Python 探測順序，並補充以 `AI_GUARDRAIL_PYTHON` 指定
  Windows `py` launcher 或自訂 Python 路徑的方式。
- 修正 Codex 遠端 marketplace bootstrap 後的實際模式切換指令，改以
  `$CODEX_HOME/guardrail/bin/select-codex-mode` 為主，並明確標示 `./scripts/...` 僅供
  checkout 開發／測試使用。
- 澄清 Codex `user` scope 是全域個人 fallback，`project-dir` 為可選參數；省略時可從目前
  目錄直接切換與驗證全域模式。

## [0.4.0] - 2026-08-21

### Fixed

- Codex `decomposition-gate` 與 `integrated-harness` 明確以 UTF-8 讀取計畫及治理政策檔，
  避免 Windows 未啟用 UTF-8 mode 時，含繁體中文的有效計畫被誤判為不存在或無法讀取。

### Changed

- Claude 與 Codex selector／verifier 現在都支援 `project`、`local`、`user` 三種 scope；
  Claude user scope 使用 plugin scope，Codex local/user 分別使用專案與使用者的
  `hooks.json` 層。README、CLI reference 與兩份 marketplace guide 已同步說明對應路徑。
- README 與 CLI reference 補充 Codex／Claude Code 的互動命令模式：可在輸入列以 `!`
  直接執行 shell 命令，無須離開目前 thread／session 或另開終端機。
- `tests/run_all.sh` 預設改跑快速 `smoke` profile，略過耗時的 Claude／Codex 完整模式切換
  測試；可用 `AGK_TEST_PROFILE=full` 手動執行，CI 也提供手動與每週排程的完整回歸入口。
- Codex 完整模式切換測試在 Windows Git Bash 缺少 `shasum` 時改用 `sha256sum` fallback，
  避免完整回歸在測試初始化階段失敗。
- Codex selector／verify 合併重複的 Python 啟動：一次同一台 Windows 主機的單支專測由
  1,004 秒降至 955 秒，節省約 4.9%；完整回歸時間仍會受主機 I/O 波動影響。
- Codex selector 將驗證改為共用 Bash 流程，並以 `awk` 執行 ASCII 設定分隔符檢查，
  避免另開 verify 子程序及不必要的 Python 啟動；同一台 Windows 主機的專測由
  955 秒降至約 652 秒，節省約 32%。完整模式轉換、rollback 與訊號測試覆蓋維持不變。

## [0.3.0] - 2026-08-11

### Added

- GitHub Copilot (VS Code) 新增第二個模式 `sensitive-data-guard`（實驗性，Preview），
  提供明文憑證阻擋、待寫入內容個資阻擋與提示詞個資阻擋，涵蓋 `PreToolUse` 與
  `UserPromptSubmit` 兩個事件。與 Claude／Codex 版有三項**刻意的產品行為差異**：
  ① 個資採 deny 而非遮罩改寫——Claude／Codex 依賴的 `updatedInput` 改寫機制在
  VS Code 上未經實機驗證，若失效會退化成「allow 未遮罩的原始內容」，屬安全控制
  無聲失效；② 個資與憑證都掃描 `run_in_terminal`（Claude 版刻意不掃 Bash），
  因 spike 實測 agent 會用終端機繞過檔案寫入的 deny；③ 不依賴工具名白名單，
  改為遞迴掃描整個 `tool_input` 的所有字串值，避免猜錯欄位名導致靜默放行。
  **已知限制**：`UserPromptSubmit` 的阻擋輸出形狀尚未實機驗證，該道防線在驗證前
  不可宣稱有效；`send_to_terminal` 未納入涵蓋範圍。兩個 Copilot 模式互斥，
  不得同時安裝。

- 新增 `shared/copilot/` 作為 Copilot 端 hook 的唯一審核來源（`hook_protocol.py`、
  `pii_patterns.py`）與同步腳本 `scripts/sync-copilot-hook-copies`；新增
  `tests/copilot_shared_sync_test.sh` 守護副本無漂移。另新增
  `tests/pii_cross_platform_parity_test.sh`，以共同語料驗證 Claude、Codex、Copilot
  三份 PII 規則的命中種類與遮罩輸出完全一致，避免第三份副本造成規則漂移。
  Copilot 的 hook 測試首次納入根層 `tests/run_all.sh` 回歸範圍。

### Changed

- Copilot `hook_protocol.py` 擴充為支援 `PreToolUse` 與 `UserPromptSubmit` 兩個事件，
  並改由 `shared/copilot/` 同步到兩個模式。擴充為純附加（`load_event` 的
  `expected_event` 預設為 `PreToolUse`），`decomposition-gate` 的行為不變，
  由其既有 16 情境 smoke test 把關。啟動器（`launch.ps1`／`launch.sh`）刻意不納入
  共用：Windows 啟動器是 Copilot 移植風險最高的產物，且兩模式互斥安裝、
  永不共存，跨模式分歧沒有執行期交互風險。
- 重新修正 README「四種模式總覽」的一句話定位，明確區分流程紀律、資料保護、
  授權安全與完整治理四個產品邊界。

## [0.2.1] - 2026-07-29

### Fixed

- Claude `integrated-harness` 的計畫閘門（`plan_gate.py`）在 strict 模式核准失敗時，
  deny 訊息內嵌字面文字 `${CLAUDE_PLUGIN_ROOT}`，要求人類在自己的終端機貼上執行；
  該環境變數只在 Claude Code 內部工具執行環境展開，人類自己開的終端機沒有這個變數，
  貼上執行會展開成空字串，導致 `approve_plan.py` 的路徑退化成無效目錄、無法核准
  計畫。改為以 `__file__` 動態算出 `approve_plan.py` 的絕對路徑，讓訊息中的指令可
  直接複製貼上執行；`orchestration-policy.md` 範本說明與相關 parity 測試同步更新。
  Claude `integrated-harness` plugin 版號由 0.6.0 升為 0.6.1。

## [0.2.0] - 2026-07-29

### Added

- 新增根目錄 `AGENTS.md`，將每次變更必須盤點並同步所有平台、模式與發佈型態
  設為專案級代理規則；`ARCHITECTURE.md` 新增多版本來源、入口與一致性保障矩陣，
  並以 vault 決策記錄規則、架構文件及 CI 測試三層契約。此項只改變專案維護流程，
  不改變 plugin 執行行為或版號。

### Changed

- Claude `decomposition-gate` 的 copy-in 與 marketplace 推理協定同步改為相同的
  風險分級規則，移除每次固定三方案、兩次反駁及信心標示；新增 SessionStart hook，
  修正 marketplace 雖打包協定卻未實際載入的缺口。Claude plugin 版號由 0.2.0
  升為 0.3.0。Codex `integrated-harness` skill 亦加入相同的精簡播報、低委派與
  風險相稱驗證規則；deprecated 的歷史 Fable 提示稿明確標示不會被執行流程載入。

- Claude `integrated-harness` 的 SessionStart 推理協定改為風險分級：進度只在重要
  發現、阻礙或方向改變時更新；一般與機械性工作不再強制對抗式審查或信心標示；
  subagent 僅用於具一定規模且可真正獨立並行的工作，不再用於小型任務或單純複核；
  並避免沒有新證據的重複檢查。copy-in 與 marketplace 協定同步更新，治理授權與
  確定性 hooks 行為不變。Claude `integrated-harness` plugin 版號由 0.5.0 升為 0.6.0。

## [0.1.0] - 2026-07-27

首個標記版本。`0.x` 表示 Preview，不承諾相容性——Copilot 側依賴仍為 Preview 的
VS Code Agent hooks，且 macOS／Linux 路徑尚未實機驗證。以下彙整此標記點之前的
全部變更。

> 本節部分條目為 Codex／Copilot 的 plugin 敘述過版號，但這兩個平台的 plugin
> 格式並無版號欄位，那些數字沒有檔案承載、不具查證性。條目作為歷史記錄保留，
> 自本版起不再為 Codex／Copilot 宣稱版號（見 `VERSIONING.md`）。

### Added

- 新增 **GitHub Copilot (VS Code)** 平台的第一個護欄模式 `decomposition-gate`
  （初始版號 `0.1.0`），發行樹 `copilot/plugins/decomposition-gate/`：以 VS Code
  Agent hooks（Preview）的 `PreToolUse` 封鎖寫入向量 `create_file`、
  `multi_replace_string_in_file`、`run_in_terminal`（後者採 Codex 式「拆解前整體
  gate」，因實機 spike 證明對抗性 agent 會用終端機繞過寫入意圖正則），拆解檔
  `.github/guardrail/plan/decomposition.md` 完成前一律 deny；唯讀與未知工具放行。
  單一 Python 邏輯（`decomposition_gate.py` + `hook_protocol.py`）+ 各平台薄啟動器
  （`launch.ps1` Windows 已實機驗證、`launch.sh` POSIX/Mac 附帶標未驗）；設定用扁平
  格式 + 分平台鍵 + **工作區相對路徑**。關鍵約束（皆有 Phase 0 spike 實證）：入站讀
  原始位元組解 UTF-8、出站 ASCII-safe JSON、啟動器對任何錯誤自印 deny（VS Code 對
  hook 錯誤/非 JSON 輸出預設 fail-open）。`tests/smoke_test.sh` 16 情境全通過。
  屬 Preview、僅 Copilot Agent mode 生效；決策與踩坑記於
  `.docs/vault/decisions/2026-07-23-copilot-vscode-support-plan.md` 與
  `.docs/vault/gotchas/2026-07-23-vscode-copilot-hook-wiring.md`。

- 新增 Claude Code 與 Codex 的第四種互斥模式 `sensitive-data-guard`（初始版號
  `0.1.0`）：可獨立安裝明文秘密／憑證阻擋、提示個資阻擋及寫入個資去識別化，
  不包含危險命令、拆解、人工核准或編排；marketplace、selector、verifier 與 Codex
  共用 hook 同步清單一併納入新模式。

- 新增 `scripts/sync-codex-hook-copies` 與對應回歸測試；`shared/codex/` 成為
  Codex 共用 hook 的唯一審核來源，工具可同步或檢查可攜式 plugin 副本的漂移。

- 新增 `shared/claude/` 作為 Claude 側 PII 三件組（`pii_patterns.py`／
  `block_pii_prompt.py`／`redact_sensitive_info.py`）的唯一審核來源，並新增
  `scripts/sync-claude-hook-copies` 與回歸測試 `tests/claude_shared_sync_test.sh`：
  同步腳本以 `cp -p` 產生、以 `cmp -s`（`--check`）守護 5 份發佈副本（3 plugin ＋
  2 copy-in）逐字節一致；Claude 側自此比照 Codex 由單一來源結構性防止漂移，不再
  手動複製。`block_secrets.py`／`block_dangerous_commands.py` 為刻意分歧分支不納入，
  仍由 `tests/claude_hook_parity_test.sh` 行為守護；後者同步移除已被 `--check` 取代的
  逐字節斷言，避免雙軌。

- `pii_patterns.py`（`harness`／`integrated-harness` 共用）將 `RULES` 契約由三元組
  升級為四元組（名稱、regex、遮罩函式、**驗證函式**）；命中判定改為「regex 命中
  且驗證函式為 `None` 或回傳 `True`」，讓需要額外邏輯的規則也能納入而不放寬 regex。
  兩個 consumer（`redact_sensitive_info.py`、`block_pii_prompt.py`）同步調整驗證邏輯，
  四個位置維持逐字元相同。
  - 信用卡卡號：放寬為 13–19 碼（含連續無分隔），改以 **Luhn checksum** 驗證過濾
    一般長數字（如訂單編號）誤判，取代原本僅限 4-4-4-4 分隔格式的做法。
  - 新增「學號」「護照號碼」規則，採「標籤錨定」（需鄰近出現 `學號`／`護照`／
    `student id`／`passport` 等標籤才觸發），降低與身分證字號、任意編號的誤判；
    屬精確率優先取捨，無法涵蓋無標籤裸資料。
  - `harness` plugin 版號由 0.4.0 升級為 0.5.0，`integrated-harness` 由 0.3.0
    升級為 0.4.0。
  - Codex 平台已於後續移植項目同步相同規則與驗證契約。

- 新增 `tests/claude_copyin_parity_test.sh`：守護 copy-in（`harness/.claude/hooks`、
  `integrated-harness/.claude/hooks`）與 marketplace plugin 的**非 PII** hook
  （`guard.py`／`plan_gate.py`／`block_secrets.py`／`block_dangerous_commands.py`／
  `approve_plan.py`／`inject_protocol.py`）逐字節一致，補上 Layer 1 只覆蓋 PII 三件組
  之外的 copy-in↔plugin 漂移守護缺口。唯一放行 `integrated-harness/plan_gate.py` 的核准
  路徑差異（copy-in 用 `.claude/hooks/`、plugin 用 `${CLAUDE_PLUGIN_ROOT}`），且限定為
  單一連續差異區塊、須涉及 `approve_plan.py`，其餘任何位置差異均判為漂移而失敗。

### Fixed

- 修正 `sensitive-data-guard` plugin 的 PII 三件組各多一個結尾空行、與其餘 4 個位置
  逐字節不一致的漂移（此漂移使 `tests/claude_hook_parity_test.sh` 原為紅燈）；統一對齊
  canonical（106／79／120 行）內容，屬惰性空白差異，偵測與遮罩行為不變。
  `sensitive-data-guard` plugin 版號由 0.1.0 升級為 0.1.1。

- 修正 `sensitive-data-guard`（第四模式）與其他三模式不一致導致的 marketplace 測試紅燈：
  Claude `hooks.json` 兩條命令的 Python 缺失錯誤訊息對齊標準長訊息
  （`tests/claude_marketplace_test.sh`）；Codex `SKILL.md` 補上啟用說明，含
  `scripts/select-codex-mode sensitive-data-guard` selector 指令與新 thread 提示
  （`tests/codex_marketplace_test.sh`）。屬設定一致性修正，hook 攔截行為不變。
  `sensitive-data-guard` plugin 版號再升級：Claude 0.1.1 → 0.1.2、Codex 0.1.0 → 0.1.1。

- 補齊 Codex `decomposition-gate` 遺漏的版號升級：其 `.codex/guardrail/plan/.gate_disabled`
  逃生口功能已具備（manifest 描述亦已載明），但 `.codex-plugin/plugin.json` 版號仍停在
  0.1.2，而 Claude 對應早已為 0.2.0；對齊升級為 0.2.0。

### Security

- Codex 秘密檢查同步補上 Bash `${VAR:-fallback}` 與未加引號憑證指派判定，
  可區分環境變數 fallback 與硬編碼秘密值。

- Codex `integrated-harness` 的 `SessionStart` 提醒同步支援讀取 plugin 內的
  `reasoning-protocol.md`；文件不存在、無法讀取或非 UTF-8 時安全回落基本提醒。

- Codex `harness`／`integrated-harness` 危險命令檢查同步加入 shell token 化判定，
  補強受保護分支 force-push、`curl|shell` 下載即執行、`find -exec` 間接寫入、
  命令替換與多種旗標排列的攔截，並保留原有 regex fallback。

- Codex `decomposition-gate` 同步加入 `.codex/guardrail/plan/.gate_disabled` 緊急逃生口；
  只有人類可預先建立，Codex 工具與 `exec_command` 不得自建或修改，並新增對應回歸案例。

- `decomposition-gate` 補上逃生口保護：`.claude/plan/.gate_disabled` 只能由人類在
  自己的終端機建立，模型透過寫入工具或 Bash 自建一律 deny（比照 `plan_gate.py`
  對 `.plan_approved` 的既有保護），避免模型自我停用拆解閘門。`decomposition-gate`
  plugin 版號由 0.1.2 升級為 0.2.0。

### Changed

- 導入 GitHub Actions CI 與 `main` 分支保護（採 GitHub Flow）：新增
  `.github/workflows/ci.yml`，於 `main` 的 push/PR 執行 `tests/run_all.sh` 與 copilot
  smoke test；`main` 套用 ruleset `main-protection`：禁止直接 push／刪除／force push、
  須經 PR、且 `tests` 狀態檢查通過才能合併。正式版本改以 `git tag` + GitHub Release
  標記（語意化版本）而非獨立分支；Codex marketplace 以 `--ref main` 取得最新穩定、
  或 `--ref <tag>` 釘特定版本，Claude 走預設分支 `main`。決策與演進（含曾短暫評估
  的 release 分支方案）見
  `.docs/vault/decisions/2026-07-27-publishing-and-branch-protection-model.md`。

- 將 `integrated-harness/ORCHESTRATOR.md` 從完整調度教學精簡為治理政策，只保留
  人類授權、外部副作用、修改範圍、驗收證據、成本與失敗揭露；一般任務分解、
  模型選擇及代理調度改由 Claude／Codex 平台自行決定。Claude 的政策範本同步移除
  固定 Opus／Sonnet／Haiku 路由，改為選填禁止模型／供應商與資料區域限制。
- 淘汰 `harness` 產生編排提示稿的主要賣點；`fable-orchestrator-prompt.md` 僅作為
  deprecated 相容資產保留，新專案不再建議使用。Claude／Codex 的 `harness` 版號
  升為 `0.6.0`；Claude `integrated-harness` 升為 `0.5.0`，Codex 升為 `0.6.0`。

- 根目錄 `README.md` 新增 Claude Code／Codex 六種平台模式的完整功能矩陣，涵蓋
  拆解、核准、政策模式、範圍、危險命令、秘密、個資、SessionStart、安裝生命週期、
  維護方式與共同限制；並釐清兩平台核准語意、`light` 範圍行為、附件掃描缺口及
  copy-in 僅適用 Claude。另新增三種模式各自的優點、代價、適用條件、保留必要性，
  以及維持三個 plugin 與合併成單一可設定 plugin 的取捨。同步修正 Claude
  `integrated-harness` 實際支援 `strict`／`standard`／`light` 三種模式的根文件描述。

- Codex 安全判定將巢狀命令、token 化命令、下載管線、regex fallback 與逐行秘密
  判定拆成獨立內部函式；規則優先順序與對外輸出維持不變，降低單一函式複雜度。

- Codex 模式切換的訊號 rollback 回歸測試改為等待 fake CLI 的明確 ready marker，
  取代固定 0.2 秒延遲，避免較慢環境在 trap 安裝前送出訊號造成偶發失敗。

- Codex `harness`／`integrated-harness` 新增 `security_guard.py`，以單一 Python
  程序合併危險命令與秘密寫入兩道純阻擋檢查，減少 `exec_command` 的固定啟動成本；
  兩個 Codex plugin 版號皆升級至 0.4.0。

- 修正 Codex 模式切換快取 Python 直譯器時的命令列參數對應，確保產生的 hook
  指令仍保留實際直譯器與 hook 檔案路徑。

- Codex 驗證腳本沿用共用的 Python 直譯器回退結果，不再在 Windows 只有 `python`
  時錯誤要求 `python3`。

- Codex 模式切換流程只在啟動時探測一次可用的 Python 直譯器，避免每個 hook
  命令產生時重複啟動子程序進行版本探測。

- Codex 模式切換在非互動式背景程序中重設繼承的 `SIGINT` 忽略狀態，確保中斷時能執行
  rollback，並保留原始退出碼。

- 文件釐清：`integrated-harness` README 明確說明 `light` 模式不解析也不強制
  `## 允許修改範圍`（等同放棄檔案範圍管制，只保留「有拆解才能動」）；個資防護
  機制文件同步更新規則種類、Luhn 與標籤錨定的判斷方式與已知限制。

### Changed

- 六份 `settings.json`／`hooks.json`（`decomposition-gate`、`harness`、
  `integrated-harness` 各自的 copy-in 與 marketplace 版）的直譯器探測指令：
  `python3`／`python`／`py` 皆不可用時，改為先在 stderr 印出清楚訊息（提示
  安裝 Python 3.9+ 並加入 PATH）再 `exit 127`，取代原本完全無訊息的失敗；
  exit code 語意未變。根目錄 `README.md`「需求環境」段落同步說明 Python
  是唯一執行期依賴、無任何 `pip` 套件需求。
- `tests/codex_marketplace_test.sh` 的版號比對比照 `claude_marketplace_test.sh`
  的既有修法，改為驗證 semver 格式而非寫死特定版號（原本仍卡在
  `integrated-harness` 舊版號 `0.1.2`，每次版號升級都會過期失敗）。

### Added

- Codex 個資防護同步 Claude 的四元組規則契約、Luhn 信用卡驗證，以及標籤錨定的
  學號與護照號碼規則；`harness`／`integrated-harness` 版號皆升級至 0.5.0。

- `integrated-harness` 最初於 Claude Code 平台新增個資保護兩層防線；Codex 對應
  實作已於本版後續移植項目補齊：
  - `redact_sensitive_info.py`（PreToolUse，掛載於 `guard.py`）：偵測寫入內容中
    疑似台灣身分證字號、手機號碼、Email，去識別化改寫後放行（非阻擋）。
  - `block_pii_prompt.py`（UserPromptSubmit）：使用者提交提示當下偵測疑似個資，
    整段阻擋並提示改以去識別化內容重新送出；因 Claude Code 的 UserPromptSubmit
    不支援改寫提示內容，僅能阻擋，與 PreToolUse 的去識別化互補為縱深防禦。
  - `integrated-harness` plugin 版號隨此變更由 0.1.5 升級為 0.2.0。
- `harness` 補上 `block_pii_prompt.py`（UserPromptSubmit）阻擋型個資防線；
  規則抽成共用的 `pii_patterns.py`，與 `integrated-harness` 逐字元同步，
  避免兩份規則各自維護漂移。plugin 版號由 0.1.3 升級為 0.2.0。
- `harness` 的 `guard.py` 升級為 `hookSpecificOutput` JSON 傳遞協定（deny 語意
  不變，只換傳遞機制，比照 `integrated-harness`；三支既有檢查 hook 的
  `check()` 回傳值未變）；並補上 `redact_sensitive_info.py`（PreToolUse，
  與 `integrated-harness` 逐字元相同），寫入類工具偵測到疑似個資時自動
  去識別化改寫後放行，補齊 `harness/MAINTENANCE.md` 原先記錄的能力落差。
  plugin 版號由 0.2.0 升級為 0.3.0。
- `pii_patterns.py`（`harness`／`integrated-harness` 共用單一事實來源）擴充個資
  規則種類，新增「地址」（台灣縣市＋路街＋門牌格式）與「信用卡卡號」（限
  4-4-4-4 分隔格式，降低誤判）；當時學號、護照號碼因與既有規則格式高度重疊或
  缺乏可辨識結構、易誤判而未納入，後續已改採標籤錨定方式補上。
  `harness` plugin 版號由 0.3.0 升級為 0.4.0，`integrated-harness` 由 0.2.0
  升級為 0.3.0。

### Changed

- 統一 `harness`／`decomposition-gate` 的最低 Python 版本需求為 3.9+（原為
  3.8+），與 `integrated-harness` 及 Codex 三種模式一致，避免版本需求混淆。

### Added

- Codex `integrated-harness` can now be installed once as a global default with
  `scripts/install-codex-global-integrated-harness`.
- Global Codex hooks are merged into `~/.codex/hooks.json` without removing
  unrelated hooks; removal restores the pre-install hooks file.
- The global plan gate defers only while a project has no decomposition plan;
  once a plan exists, normal integrated-harness scope, policy, and approval
  checks apply.

[Unreleased]: https://github.com/ashiyasayo/ai-guardrail-kit/compare/v0.17.0...HEAD
[0.17.0]: https://github.com/ashiyasayo/ai-guardrail-kit/compare/v0.16.0...v0.17.0
[0.11.3]: https://github.com/ashiyasayo/ai-guardrail-kit/compare/v0.11.2...v0.11.3
[0.11.2]: https://github.com/ashiyasayo/ai-guardrail-kit/compare/v0.11.1...v0.11.2
[0.11.1]: https://github.com/ashiyasayo/ai-guardrail-kit/compare/v0.11.0...v0.11.1
[0.11.0]: https://github.com/ashiyasayo/ai-guardrail-kit/compare/v0.10.0...v0.11.0
[0.9.0]: https://github.com/ashiyasayo/ai-guardrail-kit/compare/v0.8.1...v0.9.0
[0.8.1]: https://github.com/ashiyasayo/ai-guardrail-kit/compare/v0.8.0...v0.8.1
[0.8.0]: https://github.com/ashiyasayo/ai-guardrail-kit/compare/v0.7.2...v0.8.0
[0.7.2]: https://github.com/ashiyasayo/ai-guardrail-kit/compare/v0.7.1...v0.7.2
[0.7.1]: https://github.com/ashiyasayo/ai-guardrail-kit/compare/v0.7.0...v0.7.1
[0.7.0]: https://github.com/ashiyasayo/ai-guardrail-kit/compare/v0.6.1...v0.7.0
[0.6.1]: https://github.com/ashiyasayo/ai-guardrail-kit/compare/v0.6.0...v0.6.1
[0.6.0]: https://github.com/ashiyasayo/ai-guardrail-kit/compare/v0.5.0...v0.6.0
[0.5.0]: https://github.com/ashiyasayo/ai-guardrail-kit/compare/v0.4.0...v0.5.0
[0.4.0]: https://github.com/ashiyasayo/ai-guardrail-kit/compare/v0.3.0...v0.4.0
[0.3.0]: https://github.com/ashiyasayo/ai-guardrail-kit/compare/v0.2.1...v0.3.0
[0.2.1]: https://github.com/ashiyasayo/ai-guardrail-kit/compare/v0.2.0...v0.2.1
[0.2.0]: https://github.com/ashiyasayo/ai-guardrail-kit/compare/v0.1.0...v0.2.0
[0.1.0]: https://github.com/ashiyasayo/ai-guardrail-kit/releases/tag/v0.1.0
