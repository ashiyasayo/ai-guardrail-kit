# CLI Reference

本專案提供四種互斥模式：`decomposition-gate`、`sensitive-data-guard`、
`harness`、`integrated-harness`。同一平台、同一專案只能啟用一種。

`install-loader` 與 `verify` 成功後會以中英雙語列出設定狀態、下一步指令與新對話的 `/hooks` 信任提醒。`verify --no-managed-mode` 僅確認指定範圍已移除，不會要求重新啟用。Windows 指令使用 PowerShell 語法；未指定發布 commit 的選擇指令明確標示為範本。

提示會區分指定 scope 與目前有效模式；移除驗證不建議重新啟用，診斷成功不重複要求診斷。模式選擇成功會列出驗證步驟；驗證失敗保留非零結束碼並列出修復方向與重試指令。輸出標示指令使用 PowerShell 或 POSIX shell。

`select` 成功後以繁體中文與英文顯示已儲存的模式、版本及範圍，再說明目前專案是否套用這組設定。若有其他設定優先，驗證指令會指向實際套用的範圍。請在新對話用 `/hooks` 確認信任狀態。末尾保留 commit、封包 SHA-256 前 12 碼與快取資訊。

`verify --diagnose` 通過本機檢查後，會列出目前模式登記的 Hook 及未涵蓋項目。
`INFO` 說明防護邊界，`UNVERIFIED` 表示尚需在宿主確認。兩者都不代表診斷失敗。
直接 MCP 呼叫的授權請參閱 [MCP 權限指引](MCP_SECURITY.md)。

## 互動命令模式

在 Codex 或 Claude Code 的互動輸入列開頭加上 `!`，可直接執行 shell 命令，不必離開
目前的 thread／session 或另外開終端機：

```text
!git status
!python --version
```

命令會在目前工作目錄執行，結束後回到原本的互動對話；實際 shell 語法依作業系統與
平台 CLI 的行為為準。

## Claude Code

```bash
claude plugin marketplace add "$(pwd)" --scope project
./scripts/select-claude-mode sensitive-data-guard --scope project .
./scripts/verify-claude-mode sensitive-data-guard .
```

可將 `project` 改為 `local` 或 `user`。Codex／Claude 的 `user` selector 流程都需要
先在對應 scope 註冊本機 marketplace；Claude user scope 會套用到所有 Claude Code
專案。移除所有目前找到的受管模式：

```bash
./scripts/select-claude-mode --remove --scope project .
```

Claude user scope 的 repository selector 流程：

```bash
claude plugin marketplace add "$(pwd)" --scope user
./scripts/select-claude-mode integrated-harness --scope user .
./scripts/verify-claude-mode integrated-harness .
```

若沒有本機 checkout，也可使用 Claude 原生 CLI；這條替代流程不使用本專案的
selector／verifier：

```bash
claude plugin marketplace add https://github.com/ashiyasayo/ai-guardrail-kit.git --scope user --sparse .claude-plugin claude/plugins
claude plugin install integrated-harness@ai-guardrail-kit --scope user
claude plugin list --json
```

確認 plugin 清單中的 `scope` 為 `user` 且 `enabled` 為 `true`。全域 user scope
不要與 `project`／`local` managed mode 混用；安裝、更新或移除後請開新的 Claude
Code session。

## Codex

Codex 只由 installer 管理全域 `ai-guardrail-loader@ai-guardrail-kit`；mode plugin
不再由 selector add/remove。remote marketplace plugin 自帶 manager、loader、selector
與 verifier，可部署到 `$CODEX_HOME/guardrail/{loader,bin}`，不依賴 checkout。

```bash
codex plugin marketplace add https://github.com/ashiyasayo/ai-guardrail-kit.git --ref main --sparse .agents --sparse codex/plugins
codex plugin add ai-guardrail-loader@ai-guardrail-kit
# <plugin-directory> 由 codex plugin list --json 查得；marketplace 快取內容位於 local/
plugin_directory=<plugin-directory>
if [[ -f "$plugin_directory/local/hooks/manager.py" ]]; then plugin_root="$plugin_directory/local"; else plugin_root="$plugin_directory"; fi
"$plugin_root/hooks/install-codex-guardrail-loader" --plugin-root "$plugin_root"
guardrail_bin="${CODEX_HOME:-$HOME/.codex}/guardrail/bin"
"$guardrail_bin/select-codex-mode" harness --scope project --ref <40-hex-commit> /path/to/project
"$guardrail_bin/verify-codex-mode" harness --scope project /path/to/project
```

Windows PowerShell 可不經 Git Bash／WSL，直接使用 plugin 附帶的 Python manager 設定全域
`user` fallback。`<plugin-directory>` 由 `codex plugin list --json` 查得：

```powershell
$pluginDirectory = '<plugin-directory>'
$pluginRoot = if (Test-Path (Join-Path $pluginDirectory 'local\hooks\manager.py')) { Join-Path $pluginDirectory 'local' } else { $pluginDirectory }
$codexHome = if ($env:CODEX_HOME) { $env:CODEX_HOME } else { Join-Path $env:USERPROFILE '.codex' }
$manager = Join-Path $codexHome 'guardrail\bin\codex-runtime-manager.py'

py -3 "$pluginRoot\hooks\manager.py" install-loader --plugin-root "$pluginRoot"
py -3 $manager select integrated-harness --scope user --ref <40-hex-commit>
py -3 $manager verify integrated-harness --scope user
```

`integrated-harness` 可替換為任一 mode；沒有 `py` launcher 時改用 Python 3.9+ 的 `python`。
`user` 設定只作全域 fallback，`local > project > user > disabled`；切換後開啟新的 Codex thread。
首次安裝或 plugin hook 更新後，在 Codex 輸入 `/hooks` 審閱並信任 loader hook，否則 Codex
會略過未信任的 plugin hook。

上面的 `$CODEX_HOME/guardrail/bin/select-codex-mode` 才是遠端安裝後的實際模式切換入口；
`/path/to/project` 是 `project`／`local` scope 的目標專案，不需要 checkout
`ai-guardrail-kit`。`user` scope 是全域個人 fallback，可省略專案路徑，省略時預設使用目前
目錄作為命令脈絡。若使用本機 checkout 作為 development source，才改用
`./scripts/select-codex-mode` 與 `./scripts/verify-codex-mode`。
實際語法是 `select-codex-mode [--update] <mode> [--scope ...] [--ref ...] [project-dir]`；
移除時使用 `select-codex-mode --remove [--scope ...] [project-dir]`。

Codex 三種 scope 的 selector 如下：`project` 是
`.codex/guardrail/runtime.json`；`local` 是
`.codex/guardrail/runtime.local.json`；`user` 是
`$CODEX_HOME/guardrail/default-runtime.json`。precedence 為
`local > project > user > disabled`。

```bash
"$guardrail_bin/select-codex-mode" harness --scope local --ref <40-hex-commit> /path/to/project
"$guardrail_bin/select-codex-mode" integrated-harness --scope user --ref <40-hex-commit>
"$guardrail_bin/select-codex-mode" --update harness --scope project --ref <40-hex-commit> /path/to/project
"$guardrail_bin/verify-codex-mode" harness --scope project --offline /path/to/project
"$guardrail_bin/verify-codex-mode" integrated-harness --scope user
"$guardrail_bin/select-codex-mode" --remove --scope project /path/to/project
```

新增 `verify-codex-mode <mode> --scope <scope> --diagnose [project-dir]` 可檢查
有效 selector、loader 與事件接線；不代表宿主已信任或執行 hooks。

需要核准的操作由人類先審閱，再於自己的終端機執行一條核准命令：

AI 要求核准時必須把下列形式展開為完整可複製命令，使用實際 manager、專案、cwd、
操作輸入，不得保留 placeholder 或只顯示摘要；AI 不得代為執行。

```bash
python3 "$guardrail_bin/codex-runtime-manager.py" approve --project /path/to/project --command 'npm test'
```

patch 使用 `--patch-file reviewed.diff`；需要額外 tool input 欄位或子目錄 cwd 時使用
`--event-file reviewed-event.json`（包含 `tool_name`、`tool_input`、`cwd`）。三種輸入擇一。
Codex 可在不取得操作憑證前，自行建立唯一目標為
`.guardrail/approval-requests/<operation SHA-256>.diff` 的待審檔；其他路徑、混合目標或
不符合 64 位小寫 SHA-256 命名的檔案不適用此例外。
執行命令即表示核准；可另加 `--confirm <SHA256>` 比對預期雜湊。憑證 10 分鐘內限一次匹配操作，計畫、政策、專案、cwd 或輸入變更
即不匹配。模型不得執行核准指令或取得核准庫的寫入權限。Windows 可用 `py -3`。
詳見 [Codex 相容性說明](docs/codex-hook-compatibility.md)。

`--source github` 只使用核准 HTTPS origin；`local`／`test` 只在明確 development
環境變數下可用。`--offline` 僅使用 runtime index 與完整 cache，不連網。`--update`
才重新取得 manifest；普通重跑保留既有 identity。

`--source github`（預設來源）只接受 `--ref <40-hex-commit>`。省略 ref、branch、tag
與舊的 `AI_GUARDRAIL_ALLOW_MUTABLE_REF` 都會被拒絕。完整 SHA 從官方 GitHub Release
的 `Immutable runtime identity` 複製；manager 以它和 manifest v2 的受驗證相對路徑
推導官方 archive URL。`local`／`test`／`offline` 流程不受影響。

Codex 的 shell wrapper 預設依序使用 `python3`、`python`。若 Windows 只有 `py`
launcher 或 Python 不在 PATH，執行命令前設定 `AI_GUARDRAIL_PYTHON`，例如：

```bash
AI_GUARDRAIL_PYTHON=py "$guardrail_bin/select-codex-mode" harness --scope project --ref <40-hex-commit> /path/to/project
```

全域相容 wrapper：

```bash
./scripts/install-codex-global-integrated-harness /path/to/checkout
./scripts/verify-codex-global-integrated-harness /path/to/checkout
./scripts/install-codex-global-integrated-harness --remove /path/to/checkout
```

wrapper 只管理 loader 與 user fallback；不移除 project/local selector、unrelated
plugin、hooks 或個人 orchestration policy。

## 完整解除安裝

### Claude Code marketplace

repository selector 會清除找到的全部受管 mode；完成後驗證並開啟新的 Claude Code
session。若曾以原生 user scope 流程安裝，改以相同 scope 的原生命令移除。

```bash
./scripts/select-claude-mode --remove --scope project /path/to/project
./scripts/verify-claude-mode --no-managed-mode /path/to/project
claude plugin uninstall integrated-harness@ai-guardrail-kit --scope user
claude plugin marketplace remove ai-guardrail-kit
```

### Codex loader 與 runtime

優先使用一鍵指令：預設只列出受管 selector；`--confirm` 才執行解除安裝，
`--prune-cache` 才會刪除未引用 runtime cache。

```bash
guardrail_bin="${CODEX_HOME:-$HOME/.codex}/guardrail/bin"
"$guardrail_bin/uninstall-codex-guardrail"
"$guardrail_bin/uninstall-codex-guardrail" --confirm --prune-cache
```

Windows PowerShell 請直接使用已部署 manager：

```powershell
$codexHome = if ($env:CODEX_HOME) { $env:CODEX_HOME } else { Join-Path $env:USERPROFILE '.codex' }
$manager = Join-Path $codexHome 'guardrail\bin\codex-runtime-manager.py'
py -3 $manager uninstall
py -3 $manager uninstall --confirm --prune-cache
```

下列手動流程適用於需要逐步處理的情境：

先對每個已設定的 project／local 專案移除 selector，並移除 user fallback。只有沒有任何
selector 引用 loader 時，才可執行 loader 卸載；因此必須在移除 marketplace **之前**保留
`<plugin-directory>`。`--remove` 會移除 loader plugin、受管 hooks 與管理工具，保留 cache
及個人 policy。

```bash
guardrail_bin="${CODEX_HOME:-$HOME/.codex}/guardrail/bin"
"$guardrail_bin/select-codex-mode" --remove --scope project /path/to/project
"$guardrail_bin/select-codex-mode" --remove --scope local /path/to/project
"$guardrail_bin/select-codex-mode" --remove --scope user

# 先以 codex plugin list --json 找出 <plugin-directory>
<plugin-directory>/hooks/install-codex-guardrail-loader --plugin-root <plugin-directory> --remove
codex plugin marketplace remove ai-guardrail-kit
```

若 `--remove` 拒絕執行，代表仍有受管理的 selector；請移除該 selector，勿手動刪除
`selector-index.json` 或 `hooks.json`。需要刪除未引用 runtime cache 時，應在卸載
loader 前先執行上方的 `prune-codex-runtime-cache --apply`。

### copy-in

Claude Code 與 Copilot 的 copy-in 只可逆轉當初已知的複製：從設定中移除本套件新增的
hook entries，再刪除相應 README 所列的檔案；不要刪除可能也含其他設定的 `.claude/`、
`.github/hooks/` 或 settings 檔。完成後重新載入對應 IDE，並以 `/hooks` 確認。

清理未引用 runtime（預設只預覽；`--apply` 才實際刪除）：

```bash
$CODEX_HOME/guardrail/bin/prune-codex-runtime-cache --dry-run --max-age 30
$CODEX_HOME/guardrail/bin/prune-codex-runtime-cache --apply --max-age 30
```

## 更新已安裝的 Codex marketplace／plugin

已用 `marketplace add` 註冊過來源的環境，若要切到另一個 ref（例如新發布的
tag），`marketplace add` 會直接報錯拒絕（`marketplace 'xxx' is already added
from a different source; remove it before adding this source`）；`codex plugin`
也沒有 `update` 子指令。

若已有本機 checkout（例如維護者自己的開發環境），可用下方封裝好的一行指令
（等同下面手動序列的第 1、3、4、5 步；只是既有 `codex` CLI 呼叫的封裝，不引入
新的信任邊界）：

```bash
./scripts/refresh-codex-guardrail-ref vX.Y.Z
```

Windows PowerShell 或已部署 `$CODEX_HOME/guardrail/bin` 的環境也可直接執行 `codex-runtime-manager.py`（或 Windows `.cmd` shim）的跨平台子命令：

```powershell
py -3 "$env:USERPROFILE\.codex\guardrail\bin\codex-runtime-manager.py" bootstrap
py -3 "$env:USERPROFILE\.codex\guardrail\bin\codex-runtime-manager.py" refresh-ref vX.Y.Z
```

`install-loader` 會同時在 `$CODEX_HOME/guardrail/bin/` 部署 `.cmd` shim（`select-codex-mode.cmd`、`verify-codex-mode.cmd`、`install-codex-guardrail-loader.cmd`、`prune-codex-runtime-cache.cmd`、`uninstall-codex-guardrail.cmd`、`codex-runtime-manager.cmd`）。

從 `$CODEX_HOME/plugins/cache/<marketplace>/<plugin>/local/hooks/manager.py` 執行
`bootstrap` 時，若路徑符合指定或預設的 marketplace 與 plugin，會直接使用該快取。
其他入口（含上方全域指令）仍透過 `codex plugin list --json` 查詢來源。

統一同步所有單一事實來源與 Claude copy-in／plugin 副本（維護者開發用）：

```bash
bash scripts/sync-all          # 寫入同步
bash scripts/sync-all --check  # 只檢查是否漂移
```

沒有本機 checkout 時，或需要理解每一步實際做了什麼，才用下面完整的手動序列：

```bash
# 1. 移除舊來源，改註冊到新 ref
codex plugin marketplace remove ai-guardrail-kit
codex plugin marketplace add https://github.com/ashiyasayo/ai-guardrail-kit.git \
  --ref vX.Y.Z --sparse .agents --sparse codex/plugins

# 2. 確保 marketplace 快照確實刷新
codex plugin marketplace upgrade ai-guardrail-kit

# 3. 重新安裝 loader plugin（無 update 子指令，remove 後重新 add）
codex plugin remove ai-guardrail-loader@ai-guardrail-kit
codex plugin add ai-guardrail-loader@ai-guardrail-kit

# 4. 查出新的 <plugin-directory>（source.path 欄位）
codex plugin list --json

# 5. 用 --update 重新部署 loader 到 $CODEX_HOME/guardrail/bin
<plugin-directory>/hooks/install-codex-guardrail-loader --plugin-root <plugin-directory> --update

# 6. 用 --update 強制重抓 manifest/archive，釘在新 ref
guardrail_bin="${CODEX_HOME:-$HOME/.codex}/guardrail/bin"
"$guardrail_bin/select-codex-mode" --update <mode> --scope project --ref <40-hex-commit> /path/to/project
"$guardrail_bin/verify-codex-mode" <mode> --scope project /path/to/project
```

完成後在 Codex 輸入 `/hooks` 重新信任更新後的 hook，並開新的 Codex thread／session
讓變更生效。

## 釘版本與發版

從 GitHub 註冊 Codex marketplace 時，以 `--ref` 選擇來源快照：

```bash
# 最新主幹
codex plugin marketplace add https://github.com/ashiyasayo/ai-guardrail-kit.git --ref main --sparse .agents --sparse codex/plugins

# 固定在某個發布版本
codex plugin marketplace add https://github.com/ashiyasayo/ai-guardrail-kit.git --ref v0.1.0 --sparse .agents --sparse codex/plugins
```

Claude／Copilot 需固定版本時，clone 指定 tag 後 copy-in：

```bash
git clone --depth 1 --branch v0.1.0 https://github.com/ashiyasayo/ai-guardrail-kit.git
```

維護者發版（`main` 受保護，CHANGELOG 定版須走 PR，合併後才打 tag）：

```bash
git switch main && git pull --ff-only
git tag -a vX.Y.Z -m "vX.Y.Z"
git push origin vX.Y.Z
```

推送 tag 後由受保護的 `release` environment workflow 執行 full regression、建立 GitHub
Release，並發布完整 40 位 runtime commit SHA；不得手動從 manifest 取得或填寫該值。

版本語意與各平台版號載體差異見 [`VERSIONING.md`](VERSIONING.md)。

## sensitive-data-guard 行為

- 阻擋寫入內容或命令中的明文密碼、API Key、Token 與憑證。
- 阻擋使用者提示詞中的受支援個資。
- 在送出寫入工具前遮罩受支援個資。
- 不提供危險命令封鎖、拆解閘門、人類核准或編排。

## integrated-harness 治理邊界

`integrated-harness` 的治理政策不指定任務分解、模型路由或代理調度方式；平台可自行
決定工作策略，但仍須遵守計畫與核准、外部副作用、敏感資料、成本、驗收及失敗揭露
規則。`harness` 不提供編排功能；其歷史編排提示稿已 deprecated。

Codex `integrated-harness` 會在計畫建立前放行經窄化解析的唯讀探索命令（例如 `rg`、
`cat`、`git status`），不要求一次性操作收據；含 shell operator、輸出寫入旗標或可執行
helper 的命令仍依模式進入計畫、allowlist 與人工核准流程。

Codex 的核准模式與 Claude 對齊：`strict` 強制拆解、允許修改範圍、strict Bash allowlist
及人工核准；`standard` 強制拆解與允許修改範圍但免人工核准；`light` 只要求基本拆解，
不解析允許修改範圍且免人工核准。危險命令、明文憑證與個資防線不受模式影響。

Claude 版會在 SessionStart 載入風險分級的執行協定：精簡進度更新、避免無新證據的
重複驗證，並將 subagent 限制於具一定規模且可真正獨立並行的工作。這不會放寬任何
計畫、核准或安全 hook。

Claude `integrated-harness` 與 Codex loader 提供 `$brainstorming` 與
`$systematic-debugging`。前者只路由需求模糊、公開契約／schema 或跨三個以上模組的
工作；後者路由複雜錯誤與首次修復失敗。兩者都不會自動建立 worktree、派發 subagent
或安裝完整 Superpowers plugin。`orchestration-policy.md` 不需新增對應欄位，因為技能
路由不是授權政策。

Claude `integrated-harness` 的其他技能（例如 `claude-security:claude-security`、`claude:security`）預設要先
完成拆解才能載入；人類可在政策檔 `## 計畫前可載入技能 Allowlist` 以反引號清單列出完整
技能名稱，讓它們在拆解前載入。範本預設列入 `claude-security:claude-security`、`claude:security` 與 `codex:security`。這只解除
載入這一步，技能內的 Bash、寫入、代理派工與工作流程仍受計畫、核准與 strict allowlist
管制。專案與個人層級都沒有政策檔時，plugin 版唯讀改用內附範本（預設 `strict`），不寫入
專案。

Claude Code 的 integrated-harness 預設要求先完成拆解才能呼叫 MCP 工具（例如 codebase-memory 的 `search_graph`）。人類可在
政策檔 `## 計畫前可用唯讀 MCP 工具 Allowlist` 逐項列出完整工具名稱，讓它們在拆解前呼叫：

```markdown
## 計畫前可用唯讀 MCP 工具 Allowlist

- `mcp__codebase-memory-mcp__search_graph`
- `mcp__codebase-memory-mcp__trace_path`
- `mcp__codebase-memory-mcp__get_code_snippet`
```

只接受 `mcp__<server>__<tool>` 完整名稱、精確比對，不支援萬用字元；列入內建工具
（`Write`、`Bash` 等）或任一項格式不合格時整份清單失效。工具名稱由伺服器自訂，
`get_`／`search_` 前綴不保證唯讀，只列入確認不會寫入、刪除或對外傳送的工具。範本預設為空。

要在 Claude `integrated-harness` 下執行 Claude Security 完整掃描，由人類在政策檔加入：

```markdown
## 受信任外掛流程 Allowlist

- `claude-security:scan`
```

目前只接受這一項，出現其他項目時整份清單失效；區段不存在或為空即關閉。開啟後放行：

| 命令 | 條件 |
|---|---|
| `date -u +%Y%m%d-%H%M%S` | 完全相符；計畫前即可執行，用來決定報告目錄名稱 |
| `mkdir -p CLAUDE-SECURITY-<日期>-<時間>/.claude-security-run` | 位於專案根目錄 |
| `write_scan_meta.py` | `--mode scan`，`--effort` 為 `low`／`medium`／`high`，`--scope` 限專案內相對路徑 |
| `keep-waiting.sh` | 只接受 1 到 110 秒 |
| `save_result.py` | 只接受輸出檔絕對路徑與報告執行目錄 |
| `render_report.py` | `--products-dir` 必須是該報告目錄，可加 `--stop failed` 或 `--stop stopped` |

腳本必須位於 `~/.claude/plugins/cache/claude-plugins-official/claude-security/<版本>/scripts/`。
命令串接、管線、重新導向、其他參數與其他腳本（掃描變更、分級、修補）仍會被攔截。

除 `date` 外都要有有效計畫，且 `CLAUDE-SECURITY-<日期>-<時間>/` 要列入 `## 允許修改範圍`
（`light` 不檢查範圍）；`strict` 另需人工核准。建議先執行 `date`，將報告目錄寫入計畫後再核准，
掃描期間不要修改計畫。核准有效 60 分鐘，掃描超過時間須重新核准同一份計畫。
`GIT_TERMINAL_PROMPT=0 git …` 在 `strict` 仍會被攔截，請在要求掃描時直接指定範圍與強度。
首次使用請先在測試專案以 `low` 驗證。

`## 允許修改範圍` 段落遇到任何 Markdown 標題（含 `### ` 子標題）即結束；子標題之後的
清單項目不計入範圍。需要補充範圍時，直接在同一段落追加清單項目。

新功能、bug 修復或可由自動化測試觀察的行為變更，會在撰寫產品程式碼前路由至
`$test-driven-development`：先寫失敗測試並確認 RED，再最小實作；純設定、文件或產生的
程式碼不路由。

需要子代理驅動開發時，可明確叫用 `$subagent-driven-development`；只有三個以上外部
依賴、核心金流、權限架構或相當風險的資料庫遷移／跨模組重構才符合委派閘門。
完成階段會自動叫用 `$requesting-code-review`，
以兩個 fresh-context reviewer 依序進行規格符合性與品質審查。一般任務不會自動啟動
此流程；Critical／Major finding 在修復並通過重審前會阻塞完成。這是技能工作流關卡，
不是由 hook 強制執行的確定性安全關卡。

Claude `decomposition-gate` 的 copy-in 與 marketplace 版本同樣會在 SessionStart
載入風險分級協定；安裝或更新後必須開啟新 session 才會套用。

完整 marketplace 生命週期與限制請見
[`docs/claude-marketplace.md`](docs/claude-marketplace.md) 與
[`docs/codex-marketplace.md`](docs/codex-marketplace.md)。

## GitHub Copilot (VS Code)（實驗性，Preview）

兩種模式提供 marketplace 與 copy-in，無 selector；同一專案只啟用一種模式，
不得與 copy-in 重複啟用。Windows 啟動器編碼已修復並通過隔離測試，但 marketplace
hook 尚未完成 VS Code 端對端驗證，目前不宜作為正式防護。新版 Copilot harness
不採用命令式提示 hook 的阻擋輸出。

```bash
copilot plugin marketplace add ashiyasayo/ai-guardrail-kit
copilot plugin marketplace browse ai-guardrail-kit-copilot
copilot plugin install decomposition-gate@ai-guardrail-kit-copilot
# 或安裝 sensitive-data-guard@ai-guardrail-kit-copilot，僅啟用其中一種
copilot plugin disable decomposition-gate@ai-guardrail-kit-copilot
```

VS Code 可在 **Chat: Open Customizations** 新增相同 marketplace 並安裝其中一種模式。
Marketplace 使用 Python 3.9+，只註冊 PreToolUse；拆解檔路徑仍為
`.github/guardrail/plan/decomposition.md`。安裝後開新對話並在測試專案驗證；
Windows、Linux 與 VS Code hook 端到端尚未驗證。以下 copy-in 為舊版 Local harness：

`decomposition-gate`：

```bash
mkdir -p your-project/.github/hooks your-project/.github/guardrail/plan
cp copilot/plugins/decomposition-gate/hooks/* your-project/.github/hooks/
cp copilot/plugins/decomposition-gate/plan/decomposition.template.md your-project/.github/guardrail/plan/
```

`sensitive-data-guard`（無拆解產出物，故不需要 guardrail/plan 目錄）：

```bash
mkdir -p your-project/.github/hooks
cp copilot/plugins/sensitive-data-guard/hooks/* your-project/.github/hooks/
```

維護者同步 Copilot 的共用 hook 來源（`shared/copilot/`）：

```bash
scripts/sync-copilot-hook-copies            # 套用
scripts/sync-copilot-hook-copies --check    # 驗證無漂移
```

舊版 Local harness 的 VS Code 使用者設定需含 `"chat.useCustomAgentHooks": true` 與
`"chat.hookFilesLocations": { ".github/hooks": true }`，改後 Reload Window。
若 Windows 探測不到 python，設定環境變數 `GUARDRAIL_PYTHON` 指向直譯器完整路徑。
新版 Copilot harness 尚未完成實機驗證；行為與限制見
[`copilot/plugins/decomposition-gate/README.md`](copilot/plugins/decomposition-gate/README.md)。

## Antigravity CLI (`agy`)（測試版）

Antigravity CLI 支援目前為**測試版**（macOS 已完成實機契約驗證，Windows 尚未實機驗證），
提供四種互斥模式（`decomposition-gate`、`sensitive-data-guard`、`harness`、
`integrated-harness`），專案範圍會安裝至 `<project>/.agents/plugins/<mode>/`，使用者範圍則透過
`agy plugin` 管理。

```bash
# 專案範圍安裝與切換（預設 scope 為 project）
./scripts/select-antigravity-mode integrated-harness --scope project /path/to/project
./scripts/verify-antigravity-mode integrated-harness --scope project /path/to/project

# 使用者全域範圍安裝與切換
./scripts/select-antigravity-mode integrated-harness --scope user
./scripts/verify-antigravity-mode integrated-harness --scope user

# 移除目前受管模式
./scripts/select-antigravity-mode --remove --scope project /path/to/project
./scripts/verify-antigravity-mode --no-managed-mode --scope project /path/to/project
```

也可直接以原生 `agy` 驗證或安裝任一模式目錄：

```bash
agy plugin validate antigravity/plugins/integrated-harness --strict --json
agy plugin install "$(pwd)/antigravity/plugins/integrated-harness"
```

免 clone 遠端驗證、安裝與移除（`user` scope，原生 `agy` CLI；繞過 selector 互斥與回滾）：

```bash
# 免 clone 遠端驗證與安裝（將 main 換成發布 tag 如 v0.19.1 可固定版本）
agy plugin validate https://github.com/ashiyasayo/ai-guardrail-kit/tree/main/antigravity/plugins/integrated-harness --strict --json
agy plugin install https://github.com/ashiyasayo/ai-guardrail-kit/tree/main/antigravity/plugins/integrated-harness
agy plugin list --json

# 切換模式前先移除舊模式，避免多個互斥模式同時啟用
agy plugin uninstall integrated-harness
```

`integrated-harness` 的 `strict` 模式人類核准命令由閘門於 deny 訊息動態顯示，形式為：

```bash
python3 /path/to/plugin/hooks/approve_plan.py --project-dir "/path/to/project"
```

`harness` 的核准旗標由人類於終端機建立（有效 60 分鐘）：

```bash
mkdir -p /path/to/project/.antigravity/guardrail && touch /path/to/project/.antigravity/guardrail/.plan_approved
```

維護者同步 Antigravity 共用 hook、協定與技能副本：

```bash
./scripts/sync-antigravity-hook-copies --check
./scripts/sync-all --check
```
