# ai-guardrail-kit

替 AI 協作開發加上工具關卡：先完成任務拆解、檢查敏感資料，或在寫入前取得人類核准。
你可以依需求選擇其中一種模式，不必一次採用全部流程。

支援 Claude Code、Codex、測試版的 Antigravity CLI（`agy`），以及實驗性的 GitHub Copilot（VS Code／CLI）。**同一平台、同一專案只啟用一種模式**；
`integrated-harness` 已整合其他模式的能力，不需疊加安裝。各平台的核准與生命週期不同，不能混用安裝步驟。

## 從這裡開始

1. 先看下方的模式表，選擇需要的防護。
2. 依平台安裝：[Codex](#codex)、[Claude Code](#claude-code)、[Antigravity CLI（測試版）](#antigravity-cli-agy測試版)、[GitHub Copilot](#github-copilot-vs-code實驗性preview)。
3. 安裝後完成模式設定、驗證與重新開啟對話；**已安裝不代表已啟用**。

常用說明：[移除](#移除-plugin) · [完整功能對照](#claude-codecodexantigravity-完整功能對照) ·
[CLI 指令](CLI_REFERENCE.md) · [架構](ARCHITECTURE.md) · [版本紀錄](CHANGELOG.md)。

## 四種模式總覽

| 你的需求 | 選擇模式 | 注意事項 |
| --- | --- | --- |
| 寫入前先完成任務拆解 | [`decomposition-gate`](decomposition-gate/) | 不提供人工核准或敏感資料防護 |
| 只檢查憑證與個資，保留原有流程 | `sensitive-data-guard` | 不包含拆解、人工核准或危險命令檢查 |
| 已有自己的計畫流程，需要人工核准與安全檢查 | [`harness`](harness/) | 不要求任務拆解 |
| 同時需要拆解、修改範圍、核准與安全檢查 | [`integrated-harness`](integrated-harness/) | 人工核准需求依 strict／standard／light 政策而異 |

| 平台 | 可選模式 | 安裝方式 |
| --- | --- | --- |
| Claude Code | 四種皆支援 | marketplace；其中三種另有 copy-in |
| Codex | 四種皆支援 | 安裝一個 Loader，再選擇模式 |
| Antigravity CLI (`agy`)（測試版） | 四種皆支援 | 免 clone 遠端安裝（user）；或本機 selector（project／user） |
| GitHub Copilot（Preview） | decomposition-gate、sensitive-data-guard | marketplace、copy-in |

Copilot 的 Windows 接線僅有 2026 年舊環境的實機紀錄；Windows `launch.ps1`
編碼已修正為 UTF-8 with BOM 並通過 PowerShell 5.1 隔離測試，但新版 Copilot
harness 仍有契約相容性風險，且 VS Code 端對端與 macOS／Linux 均未實機驗證，詳見其安裝章節。

## 需求環境

- 你要使用的平台：Claude Code CLI、Codex、Antigravity CLI（`agy`），或支援 Agent plugins／hooks 的 VS Code／Copilot CLI。
- Python 3.9+（四種模式統一版本需求）——**唯一**執行期依賴，僅需直譯器本身，
  hooks 只用標準函式庫，不需 `pip install` 任何套件。Claude Code 與 Codex 的管理腳本
  及 hook 入口皆依序探測 `python3`、`python`、`py -3`（需 Python 3.9+）；Antigravity CLI 的
  模式管理腳本亦依序探測 `python3`、`python`、`py -3`，`hooks/launch.sh` 則依序探測
  `python3`、`python`。若有自訂路徑或需固定直譯器，設定 `AI_GUARDRAIL_PYTHON` 即可
  （指定後不靜默回退，不可用時直接失敗）。已安裝 loader 在 runtime 不可用時則會直接失敗
  （fail closed，不會誤放行）。
- 使用本機 checkout 或 Git 操作時需安裝 git；以下 Bash 範例需在 Bash 執行，Windows 可選 PowerShell 專用範例。

## 快速開始

### Codex

Codex 安裝依序完成：**安裝 Loader → 取得發布 SHA → 部署工具並選模式 → 驗證並信任 hooks**。
Loader 是共用入口；模式設定（selector）決定各專案使用哪一種防護。不需要先 clone 儲存庫。

#### 1. 安裝 Loader

在終端機執行：

```text
codex plugin marketplace add https://github.com/ashiyasayo/ai-guardrail-kit.git --ref main --sparse .agents --sparse codex/plugins
codex plugin add ai-guardrail-loader@ai-guardrail-kit
codex plugin list --json
```

從最後一個指令的結果找到 `ai-guardrail-loader` 的安裝目錄，以下稱為 `<plugin-directory>`。
marketplace 快取會將 plugin 內容放在該目錄的 `local/` 子目錄；下列指令也相容直接指向
plugin 內容的 development source。
`--ref main` 取得最新主幹；固定版本時可改為發布 tag。**marketplace 的 tag 與下方 runtime 的 commit SHA 是不同用途**。

#### 2. 準備安裝目錄與發布 commit

到[官方 Releases](https://github.com/ashiyasayo/ai-guardrail-kit/releases)，選擇要使用的版本，
複製 `Immutable runtime identity` 中的完整 40 位 commit SHA。下一步請填入：

- `<plugin-directory>`：剛查到的 Loader 安裝目錄。
- `<40-hex-commit>`：從 Release 複製的 SHA，不能填 `main` 或 `vX.Y.Z`。

#### 3. 部署工具並選擇模式

以下以 `integrated-harness` 為例，設為目前使用者所有專案的預設模式。
只執行符合你終端機的那一組指令；其他模式請替換模式名稱。

**Windows PowerShell**（不需要 Git Bash／WSL）：

```powershell
$pluginDirectory = '<plugin-directory>'
$pluginRoot = if (Test-Path (Join-Path $pluginDirectory 'local\hooks\manager.py')) { Join-Path $pluginDirectory 'local' } else { $pluginDirectory }
$runtimeCommit = '<40-hex-commit>'
$codexHome = if ($env:CODEX_HOME) { $env:CODEX_HOME } else { Join-Path $env:USERPROFILE '.codex' }
$manager = Join-Path $codexHome 'guardrail\bin\codex-runtime-manager.py'

py -3 "$pluginRoot\hooks\manager.py" install-loader --plugin-root "$pluginRoot"
py -3 $manager select integrated-harness --scope user --ref $runtimeCommit
py -3 $manager verify integrated-harness --scope user --diagnose
```

若沒有 `py` launcher，將 `py -3` 改為 Python 3.9+ 的 `python`。

**Bash**（Linux／macOS／Git Bash／WSL）：

```bash
plugin_directory='<plugin-directory>'
if [[ -f "$plugin_directory/local/hooks/manager.py" ]]; then plugin_root="$plugin_directory/local"; else plugin_root="$plugin_directory"; fi
runtime_commit='<40-hex-commit>'
guardrail_bin="${CODEX_HOME:-$HOME/.codex}/guardrail/bin"

"$plugin_root/hooks/install-codex-guardrail-loader" --plugin-root "$plugin_root"
"$guardrail_bin/select-codex-mode" integrated-harness --scope user --ref "$runtime_commit"
"$guardrail_bin/verify-codex-mode" integrated-harness --scope user --diagnose
```

#### 4. 確認實際生效

- 看驗證結果的 `EFFECTIVE`：確認模式與 scope 符合預期。`user` 只是全域預設，既有專案設定可以覆蓋它。
- 開啟新的 Codex thread；首次安裝或 hook 更新後，用 `/hooks` 審閱並信任 `ai-guardrail-loader`。
- 本機驗證只證明設定、快取與接線；宿主是否信任並實際執行 hooks，仍需在目標 client 確認。

安裝或驗證指令會列出下一步；若失敗，依錯誤訊息修復後重試。
Loader 也提供 `$brainstorming`、`$systematic-debugging`、`$subagent-driven-development`、
`$requesting-code-review` 與 `$test-driven-development` 五個技能。

#### 只想套用到單一專案？

將 `--scope user` 改為 `--scope project` 並指定目標專案。PowerShell manager 使用
`--project '你的專案絕對路徑'`；Bash wrapper 則將專案路徑放在命令最後。
這個路徑是你要保護的專案，不是本套件的原始碼目錄。

| scope | 用途 | 設定位置 |
| --- | --- | --- |
| `user` | 個人全域預設 | `$CODEX_HOME/guardrail/default-runtime.json` |
| `project` | 可提交的專案設定 | `<project>/.codex/guardrail/runtime.json` |
| `local` | 僅本機的專案覆寫 | `<project>/.codex/guardrail/runtime.local.json` |

優先序為 **local > project > user > disabled**。未設定 `CODEX_HOME` 時，預設為 `~/.codex`。
更新 Loader、切換模式或更新 runtime 後，都請重新開啟 thread；更新與離線操作見
[Codex 完整指南](docs/codex-marketplace.md)、[相容性與遷移](docs/codex-hook-compatibility.md)。

#### Codex marketplace、git clone 與 selector 的關係

marketplace 提供 Loader 來源；selector 選擇模式與版本；`git clone` 只在需要本機 checkout
管理入口或開發來源時使用。四個模式不需各自 `plugin add/remove`。
runtime 下載後先驗證 SHA-256；hook 熱路徑只使用已驗證的本機快取，不連網。
本機開發來源與相容性 global installer 的操作請見 [Codex 完整指南](docs/codex-marketplace.md)。

### Claude Code

Claude Code 可透過 marketplace 安裝；也可選擇下方的 copy-in 方式。兩種方式擇一，避免重複載入 hooks。
模式切換、更新與設定範圍詳見 [Claude 完整指南](docs/claude-marketplace.md)。

從 GitHub 註冊 Claude Code marketplace 並以 Claude 原生 CLI 安裝（不需 clone，不經本儲存庫 selector）：

```bash
claude plugin marketplace add https://github.com/ashiyasayo/ai-guardrail-kit.git --scope project --sparse .claude-plugin claude/plugins
claude plugin install integrated-harness@ai-guardrail-kit --scope project
```

`--sparse .claude-plugin claude/plugins` 下載 marketplace manifest 與 plugin 套件。
如需僅供本機使用，將 `--scope project` 改為 `--scope local`（或下方 `user` scope）。

若要使用本儲存庫的 selector／verifier（提供本地套件驗證、跨 scope 互斥與失敗回滾），須先在本套件
checkout 根目錄以本地目錄來源註冊 marketplace，詳細步驟見 [`docs/claude-marketplace.md`](docs/claude-marketplace.md)：

若要讓 selector 管理單一模式在所有 Claude Code 專案全域執行，請在本套件 checkout 根目錄操作。先以本機 checkout
註冊 `user` scope，再使用 selector／verifier：

```bash
claude plugin marketplace add "$(pwd)" --scope user
./scripts/select-claude-mode integrated-harness --scope user .
./scripts/verify-claude-mode integrated-harness .
```

若沒有本機 checkout，也可直接使用 Claude 原生 CLI 從 GitHub 安裝；這條替代流程
不由本專案 selector／verifier 驗證：

```bash
claude plugin marketplace add https://github.com/ashiyasayo/ai-guardrail-kit.git --scope user --sparse .claude-plugin claude/plugins
claude plugin install integrated-harness@ai-guardrail-kit --scope user
claude plugin list --json
```

確認原生清單中的 plugin `scope` 為 `user` 且 `enabled` 為 `true`。安裝、更新或移除後，
請重新開啟 Claude Code session；原生流程移除全域模式可執行：

```bash
claude plugin uninstall integrated-harness@ai-guardrail-kit --scope user
```

#### 替代方式：copy-in

先 clone 本儲存庫，並在 checkout 根目錄執行下方指令；`your-project` 請替換成目標專案路徑。

`decomposition-gate`、`harness` 與 `integrated-harness` 也可「複製即用」（仍需 Python），依需求擇一複製
對應目錄下的 `.claude/` 到你的專案（若專案已有 `.claude/settings.json`，
請手動合併 hooks 區塊，勿直接覆蓋）：

```bash
# 範例：只需要拆解品質閘門
cp -r decomposition-gate/.claude your-project/

# 範例：只需要人類核准與安全 hook
cp -r harness/.claude your-project/

# 範例：完整方案
cp -r integrated-harness/.claude your-project/

chmod +x your-project/.claude/hooks/*.py
```

詳細設定與核准流程請見各目錄的 `README.md`。

### Antigravity CLI (`agy`)（測試版）

Antigravity CLI 支援（測試版）涵蓋全部四種互斥模式（`antigravity/plugins/<mode>/`）。專案產物（拆解檔、
核准紀錄與專案政策）統一存放於 `.antigravity/guardrail/`，個人政策 fallback 位於
`~/.gemini/guardrail/orchestration-policy.md`。

> **測試版與已知邊界**：macOS（`agy 1.5.29`）已完成 Phase 0 實機契約驗證；Windows（`cmd /c`）
> 尚未實機驗證。Antigravity 對 user／workspace `hooks.json` 採 fail-open，本套件透過
> `./hooks/launch.sh` 將錯誤與直譯器缺失轉為 `PreToolUse` `deny`（`exit 0`），但 **hook timeout
> 仍屬宿主級 fail-open**。

**免 clone 遠端安裝（使用者全域，原生 `agy` CLI）**：

Antigravity 目前**不支援自建第三方遠端 marketplace**（`agy plugin` 無 `marketplace add` 指令，內建 `@<marketplace>` 僅認得 Google 官方市集命名空間），但原生 `agy plugin install` 可直接透過 GitHub 子路徑 URL 安裝到 `~/.gemini/config/plugins/<mode>`，不需先手動 `git clone`（底層仍需本機有 `git` 與 Python 3.9+）。以 `integrated-harness` 為例（其他模式請將最後一段目錄名換為 `decomposition-gate`、`sensitive-data-guard` 或 `harness`；固定版本可將 `main` 換為發布 tag，例如 `v0.19.1`）：

```bash
agy plugin install https://github.com/ashiyasayo/ai-guardrail-kit/tree/main/antigravity/plugins/integrated-harness
agy plugin list --json
```

> **遠端安裝邊界**：此方式**僅限使用者全域（`user` scope）**，並會繞過本專案 selector 的互斥檢查與失敗回滾。同一時間請只啟用一種模式；切換或升級模式前，請先執行 `agy plugin uninstall <舊模式>`，完成後開啟新的 `agy` 對話才會生效。

**本機 checkout＋selector（支援 `project`／`user` 互斥切換與回滾）**：先 clone 本儲存庫，於 checkout 根目錄依需求擇一安裝（以 `integrated-harness` 為例）：

**專案範圍**（安裝到目標專案 `<your-project>/.agents/plugins/<mode>/`，保留既有的非受管 plugin 與 Codex `.agents/plugins/marketplace.json`）：

```bash
./scripts/select-antigravity-mode integrated-harness --scope project /path/to/your-project
./scripts/verify-antigravity-mode integrated-harness --scope project /path/to/your-project
```

**使用者全域範圍**（透過 `agy plugin` 安裝到本機全域設定）：

```bash
./scripts/select-antigravity-mode integrated-harness --scope user
./scripts/verify-antigravity-mode integrated-harness --scope user
```

| scope | 安裝位置與結構 | 備註 |
| --- | --- | --- |
| `project` | `<your-project>/.agents/plugins/<mode>/` | 附帶 `.ai-guardrail-managed` 標記；切換模式會自動移除同 scope 舊受管模式，並保留非受管 plugin |
| `user` | 本機 Antigravity 全域 plugin 設定 | 可由本機 selector（透過 `agy plugin install`／`uninstall`／`enable` 管理）或免 clone GitHub URL 安裝，適用所有未另行覆蓋的專案 |

也可直接使用原生 `agy` CLI 驗證或安裝單一模式目錄（`agy plugin validate` 亦接受遠端 GitHub 子路徑 URL；注意：直接以 `agy plugin install` 安裝會繞過本專案 selector 的互斥檢查與失敗回滾）：

```bash
agy plugin validate antigravity/plugins/integrated-harness --strict --json
agy plugin install "$(pwd)/antigravity/plugins/integrated-harness"
```

#### Antigravity 專案產物與核准速覽

- **拆解文件**：`.antigravity/guardrail/plan/decomposition.md`（`decomposition-gate` 與 `integrated-harness` 使用；`decomposition-gate` 緊急停用逃生口為人類在終端機建立的 `.antigravity/guardrail/plan/.gate_disabled`）。
- **人工核准旗標**：`.antigravity/guardrail/.plan_approved`（60 分鐘有效）。`harness` 由人類在終端機執行閘門提示的 `mkdir -p ... && touch ...`；`integrated-harness` 的 `strict` 模式則執行閘門顯示的 `python3 <approve_plan.py> --project-dir "<專案根目錄>"` 綁定拆解文件 SHA-256。
- **政策與工作流技能**：`integrated-harness` 讀取 `.antigravity/guardrail/orchestration-policy.md` → `~/.gemini/guardrail/orchestration-policy.md` → plugin 內附範本（預設 `strict`），並隨附由 `shared/skills/` 同步的五個工作流技能。

安裝、切換或移除後，請啟動新的 `agy` 對話才會生效。完整指令見 [`CLI_REFERENCE.md`](CLI_REFERENCE.md#antigravity-cli-agy測試版)，各模式行為與工具涵蓋範圍見：
[`decomposition-gate`](antigravity/plugins/decomposition-gate/README.md)、
[`sensitive-data-guard`](antigravity/plugins/sensitive-data-guard/README.md)、
[`harness`](antigravity/plugins/harness/README.md)、
[`integrated-harness`](antigravity/plugins/integrated-harness/README.md)。

### GitHub Copilot (VS Code)（實驗性，Preview）

兩種模式可透過 marketplace 或 copy-in 安裝，無 selector；**同一專案只能啟用其中一種**，
也不要同時啟用 marketplace 與 copy-in 副本，避免 hook 重複執行。

> **目前仍不宜依賴這些 hook 作為正式防護。** 兩模式的 Windows `launch.ps1` 已修正為
> UTF-8 with BOM 並通過 Windows PowerShell 5.1（CP950）隔離測試；但新版 Copilot
> harness 的 hook 契約與現有實作仍有落差、命令式提示 hook 輸出不被採用，且尚未完成
> VS Code 端對端實機驗證。2026 年的舊環境驗證不代表現行版本可用。

**Marketplace（Copilot harness）**：

1. 在 VS Code 開啟 **Chat: Open Customizations**，選擇 **Browse** → **Configure Marketplaces**，
   新增 `ashiyasayo/ai-guardrail-kit`。
2. 從 marketplace 選擇並安裝 `decomposition-gate` 或 `sensitive-data-guard`。
3. 確認選擇的 plugin 已啟用，開啟新的 Copilot 對話，再於測試專案驗證。

也可使用 Copilot CLI（請使用安裝時的介面管理 plugin）：

```bash
copilot plugin marketplace add ashiyasayo/ai-guardrail-kit
copilot plugin marketplace browse ai-guardrail-kit-copilot

# 擇一安裝，勿同時啟用
copilot plugin install decomposition-gate@ai-guardrail-kit-copilot
# 或：copilot plugin install sensitive-data-guard@ai-guardrail-kit-copilot
copilot plugin list
```

切換前先停用或移除已啟用的模式；例如從拆解模式改用敏感資料模式：

```bash
copilot plugin disable decomposition-gate@ai-guardrail-kit-copilot
copilot plugin install sensitive-data-guard@ai-guardrail-kit-copilot
# 若敏感資料模式已安裝，改用 copilot plugin enable sensitive-data-guard@ai-guardrail-kit-copilot
copilot plugin list
```

切換後開啟新對話。Marketplace 版需要 Python 3.9+（Unix 使用 `python3`、
Windows 使用 `python`）。`decomposition-gate` 使用
`.github/guardrail/plan/decomposition.md`，檔案須包含 `## 已知資訊`、
`## 缺少的資訊` 及至少一個 `【假設】`；可參考
[拆解範本](copilot/plugins/decomposition-gate/plan/decomposition.template.md)，
必要時由人類建立。

安裝不等於護欄生效：請在測試專案以合成資料驗證應阻擋與應放行的工具操作。
除 hook 邏輯測試外，目前僅在 Copilot CLI 隔離環境驗證 marketplace 註冊與安裝，
尚未完成實際 hook 端到端驗證。Marketplace 版只註冊 `PreToolUse`，不提供提示詞阻擋；host timeout
仍可能放行，不可用真實敏感資料測試。

**舊版 Local harness copy-in**：先 clone 本儲存庫，在 checkout 根目錄執行下方指令，
將 `your-project` 換成目標專案路徑。

**`decomposition-gate`**——透過 `PreToolUse` 封鎖寫入向量
（`create_file`／`multi_replace_string_in_file`／`run_in_terminal`）直到完成拆解：

```bash
mkdir -p your-project/.github/hooks your-project/.github/guardrail/plan
cp copilot/plugins/decomposition-gate/hooks/* your-project/.github/hooks/
cp copilot/plugins/decomposition-gate/plan/decomposition.template.md your-project/.github/guardrail/plan/
```

**`sensitive-data-guard`**——設計上以 `PreToolUse` 檢查明文憑證與個資；提示詞
個資阻擋尚未驗證，新版 Copilot harness 的命令式提示 hook 不採用輸出：

```bash
mkdir -p your-project/.github/hooks
cp copilot/plugins/sensitive-data-guard/hooks/* your-project/.github/hooks/
```

接著在 VS Code 使用者設定加入 `"chat.useCustomAgentHooks": true` 與
`"chat.hookFilesLocations": { ".github/hooks": true }`，Reload Window。上述為舊版
Local harness 安裝方式；新版 Copilot harness 的設定及相容性尚待驗證。macOS／Linux
未經 Copilot 實機驗證。

`sensitive-data-guard` 與 Claude／Codex 版有三項**刻意的行為差異**：個資採 deny 而非
遮罩改寫（`updatedInput` 在 VS Code 未驗，失效會無聲放行未遮罩內容）、個資與憑證都
掃描 `run_in_terminal`（Claude 版不掃 Bash）、遞迴掃描整個 `tool_input` 而不依賴工具名
白名單。另有未驗項：`UserPromptSubmit` 的阻擋輸出形狀尚未實機驗證，該道防線在驗證前
不可宣稱有效。完整說明與限制見各模式 README：
[`decomposition-gate`](copilot/plugins/decomposition-gate/README.md)、
[`sensitive-data-guard`](copilot/plugins/sensitive-data-guard/README.md)。

## 日常使用與核准

**MCP 防護範圍**　Codex 直接呼叫 MCP 工具不會經過本套件的 Shell 或檔案修改閘門。
可用 `verify --diagnose` 查看目前模式的 Hook 設定，另依
[MCP 權限指引](MCP_SECURITY.md)確認宿主與服務端的權限。

Codex 的 harness 與 integrated-harness 可在計畫前執行 PowerShell 唯讀探索，例如
Get-ChildItem -Name、Get-Content README.md -TotalCount 1、Test-Path README.md、
Select-String -Pattern TODO -Path README.md。路徑限專案內的字面路徑，另允許
Get-Content 讀取 Codex 預設快取內本套件 loader 的 SKILL.md。常見敏感路徑、
複合語法及重新導向不享有此豁免。Claude、Codex 與 Antigravity 亦接受 git --version。

PowerShell 可用 `Test-Path -LiteralPath README.md -PathType Leaf` 判斷檔案類型，
也可指定 `Container` 或 `Any`。`Get-ChildItem -File -Filter '*.md'` 可篩選檔案，
查詢目錄則改用 `-Directory`。只有 `-Filter` 的檔名可包含 `*` 或 `?`，不能帶路徑。
`Select-String` 須指定檔案及搜尋字串，可搭配 `-Quiet`、`-List`、`-CaseSensitive`。
使用 `-SimpleMatch` 時，單引號或雙引號內的搜尋文字可包含不成對的括號及字面上的
`*`、`?` 等符號，例如 `Select-String -LiteralPath README.md -Pattern '[' -SimpleMatch -List`。
此規則僅適用於搜尋文字，路徑限制維持不變。
`Get-Alias -Definition Get-ChildItem` 可依單一指令名稱查詢別名。

專案內的字面路徑也支援 `Get-Item`、`Resolve-Path -Relative` 和 `Test-Path -IsValid`。
`Get-Content` 可選用 `-Raw`、`-Tail`、`-TotalCount` 其中一種，並可搭配
`-Encoding UTF8`。`Select-String` 支援 `-AllMatches`、`-NoEmphasis` 和單一行數的
`-Context`（0 至 999）。實際可用參數仍取決於 PowerShell 版本。


任何模式若要求人工核准，AI 必須顯示可直接複製的完整核准命令，填入實際直譯器、
核准程式絕對路徑、專案絕對路徑及本次操作參數；不得只顯示「請核准」、相對路徑、
placeholder 或 SHA-256。命令仍只能由人類在自己的終端機執行，AI 不得代跑。

### 在 Codex 或 Claude Code 內執行命令

不必離開 Codex 或 Claude Code，也不必另外開終端機；在互動輸入列的開頭加上 `!`，即可
直接執行 shell 命令並在目前 session 看到結果：

```text
!git status
!python --version
```

`!` 會讓目前輸入直接進入命令模式；命令結束後仍留在原本的 Codex thread 或 Claude
Code session，接著可以繼續對話。命令會在目前工作目錄執行，實際 shell 語法依作業系統
與平台 CLI 的行為為準。

### 遠端控制器與手機的核准限制

若 Claude Code 或 Codex 的 remote controller 用戶端（例如手機）無法執行 `!` 命令或
顯示平台原生的核准 UI，便**不能**完成需要本機終端機核准的授權流程。因此
`harness` 與 `integrated-harness` 的 strict 核准路徑不是可直接在該用戶端執行開發的路徑。
不得以提示詞中的「允許」、讓模型建立核准旗標，或修改政策檔來繞過此限制。

需要暫時從手機處理低風險修改時，請先在可信任桌機為**個別專案**設定好模式與政策，並
使用無正式憑證的 branch：Claude 與 Codex 都可使用 `integrated-harness` 的 `standard`
模式（拆解＋範圍，免人工核准）；只有不需要範圍授權控制的低風險工作才使用 `light`
（僅基本拆解）。部署與外部副作用仍交由桌機或 CI 處理。所有修改應透過 PR，由 GitHub Actions 驗證後再用手機
審查／合併。這是低權限作業流程，不是 strict 核准的替代品；未來若需手機核准 strict，
必須實作可驗證身分、範圍與短期效期的外部簽章核准機制。

## 版本與發布

**Git tag `vX.Y.Z` 是本專案唯一的發布座標**，涵蓋四個平台。完整規則見
[`VERSIONING.md`](VERSIONING.md)，重點如下：

- 目前為 `0.x`（Preview），不承諾相容性：Copilot 依賴的 VS Code Agent hooks 仍是
  Preview，且 macOS／Linux 路徑未實機驗證；Antigravity CLI 目前為**測試版**（macOS 已完成
  實機契約驗證，Windows 路徑未實機驗證）。
- **Claude 與 Antigravity 的 plugin 有版號欄位**（`.claude-plugin/plugin.json` 與
  `antigravity/plugins/<mode>/plugin.json`），代表該模式自身的行為版本，**不等於**
  repo 版本；Codex 不提供版本欄位，Copilot marketplace 的選填欄位未使用；均以 repo tag 指稱版本。
- 釘版本：Codex marketplace 可指定發布 tag；選擇 runtime 時則必須使用 Release 提供的完整 commit SHA。Antigravity CLI 免 clone 遠端安裝可直接在 GitHub 子路徑 URL 指定發布 tag（`/tree/vX.Y.Z/antigravity/plugins/<mode>`）；Claude／Copilot 或 Antigravity 專案範圍 selector 則可 clone 指定 tag 後再以 copy-in 或 `select-antigravity-mode` 安裝。

## 移除 Plugin

### Claude Code

若使用本機 checkout 的 selector，請在 checkout 根目錄先移除模式，再移除 marketplace 註冊（`.` 可換成目標專案路徑，
`--scope` 需與安裝時一致）：

```bash
./scripts/select-claude-mode --remove --scope project .
./scripts/verify-claude-mode --no-managed-mode .
claude plugin marketplace remove ai-guardrail-kit
```

`select-claude-mode --remove` 會清除找到的所有 managed mode（跨 `project`／`local`／
`user` 三種 scope），移除後請開新的 Claude Code session 讓 hooks 確實卸載。
完整行為見 [`docs/claude-marketplace.md`](docs/claude-marketplace.md)。

### Codex

**只移除某個專案的模式**：使用 `select-codex-mode --remove --scope project <project-dir>`；
PowerShell manager 則使用 `remove --scope project --project '<project-dir>'`。
移除後可能回落到 `user` 預設，因此請檢查驗證輸出的有效模式。

**完整解除安裝必須先移除每個仍在使用的 selector**；以下全域解除安裝工具會替你處理。
先執行預覽，確認列出的範圍後，再執行有 `--confirm` 的命令。
`--prune-cache` 為選用項，會清理未引用的 runtime 快取；個人政策與其他 hooks 會保留。

**Windows PowerShell**：

```powershell
$codexHome = if ($env:CODEX_HOME) { $env:CODEX_HOME } else { Join-Path $env:USERPROFILE '.codex' }
$manager = Join-Path $codexHome 'guardrail\bin\codex-runtime-manager.py'
py -3 $manager uninstall
py -3 $manager uninstall --confirm --prune-cache
```

**Bash**：

```bash
guardrail_bin="${CODEX_HOME:-$HOME/.codex}/guardrail/bin"
"$guardrail_bin/uninstall-codex-guardrail"
"$guardrail_bin/uninstall-codex-guardrail" --confirm --prune-cache
```

解除安裝後請開啟新的 Codex thread。若 Loader 遺失、需要手動移除或只想解除全域預設，
請見 [Codex 完整解除安裝指南](docs/codex-marketplace.md#complete-uninstall)。
不要手動刪除 `selector-index.json` 或 `hooks.json` 來繞過引用檢查。

### Antigravity CLI (`agy`)（測試版）

依安裝時使用的 scope 移除受管模式，並開新 `agy` 對話：

```bash
# 移除專案範圍
./scripts/select-antigravity-mode --remove --scope project /path/to/your-project
./scripts/verify-antigravity-mode --no-managed-mode --scope project /path/to/your-project

# 移除使用者全域範圍（selector）
./scripts/select-antigravity-mode --remove --scope user
./scripts/verify-antigravity-mode --no-managed-mode --scope user

# 免 clone 原生遠端安裝（user scope）
agy plugin uninstall integrated-harness
agy plugin list --json
```

### Copilot marketplace

在 VS Code Customizations 的 Plugins 頁移除，或透過安裝時使用的 Copilot CLI 執行：

```bash
copilot plugin uninstall decomposition-gate@ai-guardrail-kit-copilot
# sensitive-data-guard 請替換為該模式的 plugin 名稱
```

移除後開啟新對話；拆解文件不會自動刪除。

### copy-in（Claude Code／GitHub Copilot）

copy-in 沒有可安全推測來源的全域 installer：目標專案可能已在相同目錄放入自己的
hooks 或設定。因此解除安裝時，先關閉 Claude Code／VS Code，從設定檔移除**本套件加入的
hook command／hook JSON entry**，再只刪除你當初複製的檔案；不要直接刪除整個
`.claude/`、`.github/hooks/` 或共用設定檔。若曾修改複製後的檔案，先備份或比對再刪除。

Claude copy-in 的各模式 README 列出其精確檔案清單與保留項目；Copilot 則請依所選模式的
plugin README 移除對應 `.github/hooks/` 檔案。若 `.github/hooks` 已沒有任何其他自訂
hook，才可選擇在 VS Code 設定移除 `chat.hookFilesLocations[".github/hooks"]` 或停用
`chat.useCustomAgentHooks`，然後 Reload Window 並以 `/hooks` 確認不再載入。

## Claude Code／Codex／Antigravity 完整功能對照

下表以目前儲存庫中的實作為準。`—` 表示該模式不提供該能力；「平台原生差異」
不代表缺陷，而是各平台 hook 輸入格式、寫入工具及核准流程不同。四種模式在同一平台內
必須互斥、擇一啟用。

縮寫：`DG`＝`decomposition-gate`、`SDG`＝`sensitive-data-guard`、`H`＝`harness`、`IH`＝`integrated-harness`、`AGY`＝Antigravity CLI（`agy`，測試版）。

`sensitive-data-guard` 是第四種獨立安裝模式：阻擋明文密碼、API Key、Token、憑證及
提示中的疑似個資，並將受支援寫入內容中的個資去識別化；刻意不包含危險命令、拆解、
人工核准與編排。Claude、Codex 與 Antigravity 均以 selector 支援獨立安裝此模式。

| `sensitive-data-guard` 功能 | Claude | Codex | Antigravity (`agy`，測試版) |
| --- | --- | --- | --- |
| 明文秘密／憑證阻擋 | `Write`／`Edit`／`MultiEdit`／`NotebookEdit`／`Bash`／`PowerShell` | `exec_command`／`apply_patch` | `write_file`／`edit_file`／`run_command`／`manage_task(send_input)`／`run_workflow`／`mcp_agy-fast_*`（含 `apply_edits.verify`）／`call_mcp_tool` |
| 提示文字個資阻擋 | `UserPromptSubmit` | `UserPromptSubmit` | `PreInvocation`（`invocationNum == 0` 檢查 `lastUserInput`，`terminationBehavior: "terminate"`） |
| 寫入內容個資去識別化 | 四種寫入工具的文字欄位 | `apply_patch` 的受支援文字欄位 | `write_file`／`edit_file`／`mcp_agy-fast_fast_apply_edits`（透過 `PreToolUse` `overwrite`） |
| 個資種類 | 身分證、手機、Email、地址、信用卡、學號、護照 | 同 Claude | 同 Claude（四平台共用 `shared/core/pii_patterns.py`） |
| 不包含 | 危險命令、拆解、人工核准、編排 | 同 Claude | 同 Claude |

上表兩支個資 hook 的**攔截時機不同**：Claude／Codex 的 `UserPromptSubmit`（及 Antigravity 的 `PreInvocation`）在使用者提示**進入模型
處理前**攔截，命中即整段阻擋，個資不會進入模型上下文；`PreToolUse` 則是在**模型
已生成寫入內容之後**、實際執行寫入前才攔截並遮罩改寫（Claude／Codex 使用 `updatedInput`，Antigravity 使用 `overwrite`）。這也說明了為何寫入內容仍可能
含個資：個資可能經由更早輪次的對話、檔案讀取或工具回傳結果進入模型的處理過程，而非
僅來自當次提示，因此當次送模前檢查不到，需靠寫入端的第二層防線補上。

下方大表只比較 `decomposition-gate`、`harness` 與 `integrated-harness`；
SDG 的完整能力已獨立列於上表。

### 各模式執行期能力

| 功能 | Claude DG | Claude H | Claude IH | Codex DG | Codex H | Codex IH | AGY DG | AGY H | AGY IH |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 主要定位 | 先拆解再寫入 | 人工核准＋安全防線 | 拆解、政策、核准、安全與編排 | 先拆解再寫入 | 終端機一次性核准＋安全防線 | 拆解、政策、一次性核准、安全與編排 | 先拆解再寫入 | 人類終端機核准＋安全防線 | 拆解、政策、核准、安全與編排 |
| `PreToolUse` 確定性關卡 | 有 | 有 | 有 | 有 | 有 | 有 | 有 | 有 | 有 |
| 拆解文件 | `.claude/plan/decomposition.md` | — | `.claude/plan/decomposition.md` | `.codex/guardrail/plan/decomposition.md` | — | `.codex/guardrail/plan/decomposition.md` | `.antigravity/guardrail/plan/decomposition.md` | — | `.antigravity/guardrail/plan/decomposition.md` |
| 拆解必要標記 | `已知資訊`、`缺少的資訊`、至少一個 `【假設】` | — | 同 DG | 同 Claude DG | — | 同 DG，另需允許修改範圍 | 同 Claude DG | — | 同 DG，另需允許修改範圍 |
| 未完成拆解時封鎖寫入 | 有 | — | 有 | 有 | — | 有 | 有 | — | 有 |
| 唯讀操作可在關卡前執行 | 有 | 有 | 有 | 有 | 有 | 由註冊 hook 與 Codex 原生唯讀流程處理 | 有（唯讀查詢／無寫入意圖 `run_command`） | 有（`PRE_PLAN_SAFE_TOOLS`＋唯讀查詢＋`is_read_only_bash`） | 同 AGY H |
| 緊急停用拆解關卡 | 人類建立 `.claude/plan/.gate_disabled` | — | — | 人類建立 `.codex/guardrail/plan/.gate_disabled` | — | — | 人類建立 `.antigravity/guardrail/plan/.gate_disabled` | — | — |
| 防止模型自建／修改逃生口 | 有，檔案工具與 Bash 都攔截 | — | — | 有，`apply_patch` 與 `exec_command` 都攔截 | — | — | 有，檔案工具、`run_command` 與 MCP 工具都攔截 | — | — |
| 人類核准方式 | — | 人類建立 `.claude/.plan_approved` | `strict` 下執行 `approve_plan.py` | — | 人類終端機建立短效操作憑證 | `strict` 使用短效操作憑證 | — | 人類終端機建立 `.antigravity/guardrail/.plan_approved` | `strict` 下執行 `approve_plan.py` |
| 核准有效範圍 | — | 旗標建立後 60 分鐘 | 綁定拆解文件 SHA-256，60 分鐘 | — | 10 分鐘內一次匹配操作 | 10 分鐘內一次操作；綁定計畫／政策 SHA-256 | — | 旗標建立後 60 分鐘 | 綁定拆解文件 SHA-256，60 分鐘 |
| 防止模型自我核准 | — | 有，禁止工具操作核准旗標、設定與 hooks | 有，禁止修改核准紀錄、政策、設定與 hooks | — | 受保護的 CODEX_HOME 核准庫與平台沙箱 | 受保護核准庫與 `.codex/guardrail/` 管理檔保護 | — | 有，禁止修改 `.antigravity/guardrail/`、`.agents/` 與 `~/.gemini/` | 同 AGY H（僅拆解檔可單獨修訂） |
| 政策模式 | — | — | `strict`／`standard`／`light` | — | — | `strict`／`standard`／`light` | — | — | `strict`／`standard`／`light` |
| 專案政策檔 | — | — | `.claude/orchestration-policy.md` | — | — | `.codex/guardrail/orchestration-policy.md` | — | — | `.antigravity/guardrail/orchestration-policy.md` |
| 個人政策 fallback | — | — | `~/.claude/orchestration-policy.md` | — | — | `~/.codex/guardrail/orchestration-policy.md` | — | — | `~/.gemini/guardrail/orchestration-policy.md` |
| 無政策或政策無效 | — | — | fail closed 為 `strict` | — | — | fail closed 為 `strict`，空 Bash allowlist | — | — | 唯讀改用內附範本或 fail closed 為 `strict` |
| 允許修改範圍 | — | — | `strict`／`standard` 強制；`light` 不解析、不強制 | — | — | `strict`／`standard` 強制；`light` 不解析、不強制 | — | — | `strict`／`standard` 強制；`light` 不解析、不強制 |
| `strict` Bash allowlist | — | — | 有；不在清單的一般 Bash 直接拒絕 | — | — | 有；符合清單後仍須終端機核准 | — | — | 有；涵蓋 `run_command`、`fast_run_checks`、`apply_edits.verify` 與 `call_mcp_tool`，另禁 `run_workflow` 與 `manage_task(send_input)` |
| `strict` git 專屬規則 | — | — | allowlist 列入 `git add`／`git commit` 時：`git add` 只接受允許修改範圍內的相對路徑（含範圍內 `.claude/` 底下的檔案），不得帶選項；`git commit` 只接受 `-m`／`--message` | — | — | 無；每個指令都須以完整指令 SHA-256 的終端機收據核准 | — | — | 同 Claude IH（`git add` 只接受範圍內相對路徑且不得帶選項；`git commit` 只接受 `-m`／`--message`） |
| `standard` 行為 | — | — | 拆解＋範圍，免人工核准 | — | — | 拆解＋範圍，免人工核准 | — | — | 拆解＋範圍，免人工核准 |
| `light` 行為 | — | — | 只要求基本拆解；免範圍與人工核准 | — | — | 只要求基本拆解；免範圍與人工核准 | — | — | 只要求基本拆解；免範圍與人工核准 |
| 子代理委派（`Agent`／`Task` 等非 Bash、非檔案寫入類工具） | — | — | `plan_gate.py` 依 `tool_name` 攔截，不區分呼叫來源（含 slash command 間接觸發）：不在 `PRE_PLAN_SAFE_TOOLS` 白名單者，`strict` 需拆解文件＋60 分鐘內人工核准才放行；`standard`／`light` 只需拆解文件存在即可放行。例外：`Skill` 載入本套件隨附的五個工作流技能（固定名單，不帶前綴或 `integrated-harness:` 前綴）可在拆解前放行，其他技能不適用；不帶前綴的同名技能若來自其他來源也會被放行，載入後的寫入與派工仍受閘門管制 | — | — | 同一機制是否涵蓋 Codex 端子代理／委派工具尚未查證，暫缺 | — | `PRE_PLAN_SAFE_TOOLS` 僅放行唯讀查詢、`swarm(status/models)`、`manage_task(list/status)` 與 `manage_subagents(list)`；`invoke_subagent`、`run_workflow`、`swarm(add/kill/model/title)` 等須有效核准 | 同 AGY H；依 `strict`／`standard`／`light` 受拆解與核准管制 |
| Claude `PowerShell` 工具 | 一律視為寫入，須先完成拆解；不得提及 `.gate_disabled` | 一律拒絕（含已核准、排程任務），改用 Bash 工具 | 同 H | — | — | — | — | — | — |
| 永久危險命令阻擋 | — | 有 | 有 | — | 有 | 有 | — | 有 | 有 |
| 危險命令涵蓋 | — | 毀滅性刪除、force push、下載即執行、`find -exec`、命令替換等 | 同 H | — | 與 Claude 對齊的 token 化判定＋regex fallback | 同 H | — | 共用 `shared/core/dangerous_command_rules.py`，涵蓋 `run_command`、`manage_task(send_input)`、`fast_run_checks`、`apply_edits.verify`、`call_mcp_tool` 與 `run_workflow` | 同 AGY H |
| 明文秘密／憑證阻擋 | — | 有 | 有 | — | 有 | 有 | — | 有 | 有 |
| 秘密判定特殊處理 | — | 區分環境變數引用與硬編碼值 | 同 H | — | 另支援 Bash `${VAR:-fallback}` 與未加引號指派 | 同 H | — | 共用 `shared/core/secret_rules.py`，區分環境變數參照與 `${VAR:-fallback}` | 同 AGY H |
| 提示文字個資阻擋 | — | 有，`UserPromptSubmit` 命中即整段阻擋 | 有 | — | 有，`UserPromptSubmit` 命中即整段阻擋 | 有 | — | 有，`PreInvocation`（`invocationNum == 0`）命中即以 `terminate` 中止 | 有 |
| 寫入內容個資去識別化 | — | `Write`／`Edit`／`MultiEdit`／`NotebookEdit` 的文字欄位 | 同 H | — | `apply_patch` 等 hook 輸入中的受支援文字欄位 | 同 H | — | `write_file`、`edit_file`、`mcp_agy-fast_fast_apply_edits` 透過 `PreToolUse` `overwrite` 改寫 | 同 AGY H |
| 個資種類 | — | 身分證、手機、Email、地址、信用卡、學號、護照 | 同 H | — | 同 Claude H | 同 H | — | 同 Claude H | 同 AGY H |
| 信用卡二次驗證 | — | 13–19 碼候選值通過 Luhn 才命中 | 同 H | — | 同 Claude H | 同 H | — | 同 Claude H | 同 AGY H |
| 學號／護照判定 | — | 需鄰近標籤文字，降低裸編號誤判 | 同 H | — | 同 Claude H | 同 H | — | 同 Claude H | 同 AGY H |
| `SessionStart` 協定提醒 | — | — | 有，注入基本提醒與可讀取的推理協定 | — | — | 有，自動建立最小拆解草稿、注入基本提醒並在可用時讀取推理協定 | 依 `conversationId != rootConversationId` 分流注入主／子代理推理協定 | — | 依 `conversationId != rootConversationId` 分流注入 `ORCHESTRATOR.md`＋主協定或子代理精簡協定 |
| 深廣思考／工作流程指引 | 推理協定文件 | 無；歷史提示稿已淘汰 | 推理協定＋精簡治理政策 | plugin skill | plugin skill | plugin skill＋thread 開場提醒 | 推理協定文件 | 無 | 推理協定＋精簡治理政策＋5 個工作流技能 |
| 治理政策 | — | — | 有：授權、外部副作用、驗收、成本與失敗揭露 | — | — | 有：以 Codex skill 與政策呈現 | — | — | 有：授權、外部副作用、驗收、成本與失敗揭露 |
| 異常 hook 輸入 | 保守拒絕寫入 | 關卡採 fail closed | 關卡採 fail closed | 結構驗證失敗即 deny | 結構驗證失敗即 deny | 結構驗證失敗即 deny | 由 `launch.sh` 轉為 `PreToolUse` `deny`（`exit 0`）；timeout 仍為宿主級 fail-open | 同 AGY DG | 同 AGY DG |

### 安裝、生命週期與維護能力

| 項目 | Claude Code | Codex | Antigravity CLI (`agy`，測試版) |
| --- | --- | --- | --- |
| Repository marketplace / 原生套件 | 有，manifest 位於 `.claude-plugin/marketplace.json` | 有，manifest 位於 `.agents/plugins/marketplace.json` | 原生 plugin 位於 `antigravity/plugins/<mode>/`（`plugin.json`＋`hooks.json`）；平台不支援自建第三方遠端 marketplace，支援以 GitHub 子路徑 URL 免 clone 直接安裝 |
| 可選模式 | `decomposition-gate`、`sensitive-data-guard`、`harness`、`integrated-harness` | 同 Claude | 同 Claude |
| 模式互斥 selector | `scripts/select-claude-mode` | `scripts/select-codex-mode` | `scripts/select-antigravity-mode` |
| 安裝狀態驗證 | `scripts/verify-claude-mode` | `scripts/verify-codex-mode` | `scripts/verify-antigravity-mode`（含套件驗證與 `agy plugin validate --strict` 測試） |
| 支援 scope | selector 管理 `project`／`local`／`user`；原生 CLI 也可直接 user 安裝 | runtime selector 管理 `project`／`local`／`user`；路徑分別為 `.codex/guardrail/runtime.json`、`runtime.local.json`、`$CODEX_HOME/guardrail/default-runtime.json` | selector 管理 `project`（`<project>/.agents/plugins/<mode>/`）與 `user`（`agy plugin` 全域安裝）；原生 GitHub 子路徑 URL 亦支援免 clone `user` scope 安裝（不經 selector 互斥／回滾） |
| copy-in 發佈 | 有；`decomposition-gate`、`harness`、`integrated-harness` 的根目錄 `.claude/` 可直接複製 | 無；不可沿用 Claude copy-in | 無獨立 copy-in 目錄；`--scope project` 即將套件複製至專案 `.agents/plugins/` |
| 全域預設 | 原生 CLI 以 `user` scope 安裝；無專用 repository global installer | 全域只安裝 loader；IH wrapper 設定 user fallback，不安裝 mode plugin | `select-antigravity-mode <mode> --scope user` 或 `agy plugin install https://github.com/ashiyasayo/ai-guardrail-kit/tree/<ref>/antigravity/plugins/<mode>` |
| 保留其他既有 hooks / plugin | selector 管理自己的 plugin 狀態 | loader/global wrapper 只管理自身 marker，保留其他 hooks | `project` 僅管理帶 `.ai-guardrail-managed` 標記的目錄，保留非受管 plugin 與 Codex `marketplace.json` |
| 政策範本安裝 | IH 由使用者建立專案或個人政策 | selector 選 IH 時，個人政策不存在才建立；不覆寫既有檔 | IH 唯讀 fallback 至 plugin 內附範本；專案／個人政策由使用者建立 |
| 生效時機 | 選擇、更新或移除後開新 Claude Code session | 選擇、更新或移除後開新 Codex thread | 選擇、更新或移除後啟動新 `agy` 對話 |
| Python | 3.9+；依序探測 `python3`／`python`／`py` | 3.9+；selector／installer 預設探測 `python3`／`python`，可用 `AI_GUARDRAIL_PYTHON` 覆寫 | 3.9+；mode script 探測 `python3`／`python`／`py -3`，`hooks/launch.sh` 探測 `python3`／`python`，支援 `AI_GUARDRAIL_PYTHON` 嚴格覆寫 |
| 額外 Python 套件 | 無，現有 hooks 僅用標準函式庫 | 無，現有 hooks 僅用標準函式庫 | 無，現有 hooks 僅用標準函式庫 |
| 共用程式來源 | PII 三件組以 `shared/claude/` 為唯一審核來源，同步腳本產生 plugin 與 copy-in 副本；`block_secrets`／`block_dangerous` 為分歧分支，由 parity 行為測試守護 | `shared/codex/` 為唯一審核來源，透過同步腳本產生 plugin 副本 | `shared/antigravity/` 為 hook 與協定唯一審核來源，透過同步腳本產生四個 plugin 副本 |
| 統一回歸入口 | `tests/run_all.sh` | `tests/run_all.sh` | `tests/run_all.sh` |

### 已知共同限制

| 限制 | Claude Code | Codex | Antigravity CLI (`agy`，測試版) |
| --- | --- | --- | --- |
| 附件送模前個資掃描 | 不支援；目前只掃描 `prompt` 純文字 | 不支援；目前只掃描 `prompt` 純文字 | 不支援；目前只掃描 `lastUserInput` 純文字 |
| PDF／Office 文件解析 | 不支援 | 不支援 | 不支援 |
| 圖片 OCR／證件／人臉／車牌辨識 | 不支援 | 不支援 | 不支援 |
| 混淆或間接執行的完整偵測 | regex／token 規則只能降低風險，不能保證全攔截 | 同 Claude | 同 Claude |
| 學號／護照裸資料 | 無鄰近標籤時可能漏判 | 同 Claude | 同 Claude |
| Hook 是否等同沙箱 | 否，仍須搭配 Claude 權限、沙箱與人工審查 | 否，仍須搭配 Codex 權限、沙箱與人工審查 | 否，仍須搭配權限與人工審查；Windows `cmd /c` 未實機驗證，且 hook timeout 屬宿主級 fail-open |

四個平台的個資、憑證與危險指令核心規則現已集中於 `shared/core/`，但各平台 hook I/O 與協定轉接層仍為獨立實作；修改任一平台時仍須透過 `scripts/sync-all` 與各平台專屬測試驗證一致。附件掃描的評估提案記錄於
`.docs/vault/decisions/2026-07-23-local-attachment-pii-scanner-proposal.md`，目前尚未實作。

## 為何分成四種模式

四種模式不是由弱到強後全部疊加安裝，而是四個互斥的產品邊界。拆分的主要價值是讓
使用者依實際治理需求採用最小必要能力，避免只需要一道簡單關卡時，被迫承擔政策、
核准、個資與編排的全部操作成本。

| 模式 | 優點 | 缺點／代價 | 何時必要 | 保留必要性 |
| --- | --- | --- | --- | --- |
| `decomposition-gate` | 最小、容易理解；只約束「先拆解、後修改」；不引入人工核准、政策與安全規則的額外摩擦；適合個人、教學與 PoC | 不是授權控制；模型能自行完成拆解後繼續；不阻擋危險命令、秘密或個資；不能取代沙箱與人工審查 | 只想改善思考與工作紀律，不希望每次修改都要求人工核准時 | **有條件必要**：提供最低摩擦的獨立入口；若只剩完整版，這類使用者會被迫承擔不需要的治理成本 |
| `sensitive-data-guard` | 將資料外洩防線獨立安裝；阻擋明文秘密與提示詞個資，並遮罩寫入內容的個資；不改變團隊工作流程 | 不阻擋危險命令、不要求拆解或人工核准；規則式辨識仍可能誤判或漏判，不能取代完整 DLP | 已有自己的流程與權限控制，只想加裝敏感資料檢查時 | **必要**：讓資料保護成為可獨立採用的最小能力，不必連帶安裝核准與編排 |
| `harness` | 不要求採用本專案的拆解／編排方法；可直接補上人工核准、危險命令、秘密與個資防線；容易接到既有 SDLC、規格或外部編排流程 | 本身不驗證拆解品質與修改範圍；Claude 與 Codex 的人工核准生命週期不同；安全規則仍有 regex／token 判定盲點 | 團隊已有自己的計畫、工單、編排或審批流程，只缺確定性施作授權與安全底線時 | **有條件必要**：避免強迫成熟團隊改用本專案的拆解格式與編排規範 |
| `integrated-harness` | 一次提供拆解、範圍、政策模式、人工核准、安全防線、個資保護、SessionStart 提醒及精簡治理政策；治理邊界最完整 | 設定與學習成本最高；strict 模式摩擦最大；政策錯誤可能導致 fail closed | 新專案、多人協作、高風險資料、正式系統，或需要明確授權與稽核邊界時 | **必要**：作為完整治理方案，避免使用者自行拼裝 DG 與 H 後產生 hook 順序、政策或核准語意衝突 |

### 拆成四種模式的整體優缺點

| 面向 | 拆成四種模式的優點 | 拆成四種模式的缺點 |
| --- | --- | --- |
| 最小權限與最小摩擦 | 每個專案只啟用真正需要的關卡 | 使用者安裝前必須先理解並選擇模式 |
| 邊界清楚 | 流程紀律、資料保護、授權安全、完整治理四種需求不混在同一組開關 | 功能說明、安裝流程與版本需要分別維護 |
| 相容既有流程 | H 不強迫採用本專案拆解格式；DG 不強迫人工核准 | 共用安全與 PII 修補必須同步到多個發佈副本 |
| 風險隔離 | 簡單模式不會因複雜政策解析錯誤而被影響 | Claude／Codex／Antigravity × 四模式形成較大的回歸測試矩陣 |
| 完整方案 | IH 提供經過設計的整合順序，不需使用者自行疊加 | IH 與獨立模式之間可能發生功能漂移，需 parity／sync 測試守護 |

### 是否技術上一定要拆成四個模式

**不是。** 技術上可以改成單一 plugin，再用設定切換 `decomposition`、`sensitive-data`、
`security`、`integrated` profile；但這會把互斥選擇從安裝階段移到執行期分支，增加錯誤設定、
未知組合、政策解析與測試複雜度。尤其安全 hook 若被個別開關誤關閉，失敗模式會比
「明確選錯 plugin」更不容易察覺。

目前保留四個的必要性主要是**產品與治理邊界**，不是程式執行上的硬性限制：

1. `decomposition-gate` 服務只需要流程紀律的低摩擦使用者。
2. `sensitive-data-guard` 服務只需要秘密與個資防線、但不想改變流程的團隊。
3. `harness` 服務已有既有規劃／編排，只需要授權與安全防線的團隊。
4. `integrated-harness` 服務需要完整預設治理、且不應自行拼裝 hooks 的專案。

若未來觀察到獨立 DG 或 H 幾乎沒有實際使用者，或多副本同步成本持續造成安全漂移，
才適合評估合併為單一 plugin；合併前應先具備設定 schema、非法組合拒絕、升級遷移、
fail-closed 預設與四種模式的跨平台相容測試。

## 各目錄說明

### decomposition-gate — 先想清楚、再動手

以 PreToolUse hook 封鎖寫入類工具，直到 Claude 完成任務拆解並寫入
`.claude/plan/decomposition.md`（須含「已知資訊」「缺少的資訊」與至少一個
`【假設】` 標記）。Claude copy-in 與 marketplace 版本皆在 SessionStart 載入
風險分級協定：依任務風險調整分析、播報、subagent 委派與驗證深度，避免小型工作
被固定多方案、反方審查或重複驗證放大。

Codex 唯一全域安裝的 loader skill 會引導建立 `.codex/guardrail/plan/decomposition.md`，列出目標、已知資訊、
待確認資訊、明確假設、做法、驗證方式及修改範圍。Codex `decomposition-gate` 是流程閘門，
不提供人工核准命令；需要操作收據時請選 `integrated-harness`。

Antigravity `decomposition-gate` 則對應 `.antigravity/guardrail/plan/decomposition.md`
與人類終端機建立的逃生口 `.antigravity/guardrail/plan/.gate_disabled`，並於
`SessionStart` 依 `conversationId != rootConversationId` 分流注入主／子代理思考協定。

- 屬「流程紀律」而非「授權控制」：拆解文件可由模型自行完成，不能視為
  人工審批或安全沙箱。
- 逃生口 `.claude/plan/.gate_disabled` 存在時停用關卡（緊急修復用）；此檔
  **只能由人類在自己的終端機建立**，模型透過寫入工具或 Bash 自建一律被 deny，
  避免模型自我停用關卡。
- 適用：個人開發、教學、PoC，或只想強制留下任務拆解的專案。

### harness — 人類核准與安全底線

一組可獨立複製到專案（或透過 Antigravity／Codex selector 啟用）的 hooks：未取得人類核准（Claude 為 `touch .claude/.plan_approved`、Antigravity 為 `touch .antigravity/guardrail/.plan_approved`，皆 60 分鐘有效；Codex 為終端機一次性操作憑證）時攔截一切寫入；另有兩道獨立防線——攔截疑似硬寫的憑證，以及
永久攔截毀滅性 Bash 指令（不因核准而豁免）。使用者提交提示時另偵測疑似個資
（身分證字號、手機、Email、地址、信用卡卡號、學號、護照號碼）即整段阻擋；寫入類工具偵測到疑似個資時則自動
去識別化改寫後放行（`guard.py` 以 `hookSpecificOutput` JSON 傳遞 deny／allow
決策）。歷史 `fable-orchestrator-prompt.md` 已標示 deprecated，只為既有連結與使用者
保留；產生編排提示稿不再是 `harness` 的功能賣點，新專案不應使用。

- 屬「授權控制」：核准旗標只能由人類在自己的終端機操作，模型無法自我核准。
- 適用：已有計畫／編排規範、需要補上確定性施作授權與安全底線的專案。

### integrated-harness — 完整部署方案

整合 `decomposition-gate` 的拆解品質檢查與 `harness` 的人類核准及安全 hooks，再加上
精簡治理政策：`ORCHESTRATOR.md` 不再教導一般任務分解、模型路由或代理調度，只保留
人類授權、外部副作用、修改範圍、驗收證據、成本與失敗揭露，並附維護說明
（`MAINTENANCE.md`）。核准時複製閘門顯示的
`python3 <approve_plan.py> --project-dir "<專案根目錄>"`（Windows 環境無
`python3` 時改用 `python`），綁定拆解文件的 SHA-256，並提供
`strict`／`standard`／`light` 三種核准模式（由人類在政策檔設定，模型不得修改）。政策檔以
專案 `.claude/orchestration-policy.md` 優先，專案檔不存在時讀取個人層級
`~/.claude/orchestration-policy.md`；plugin 安裝時兩處皆無則唯讀改用 plugin 內附範本
（預設 `strict`，不寫入專案），仍無法讀取時一律回落 `strict`。政策檔的
`## 計畫前可載入技能 Allowlist` 可讓人類指定的技能在拆解前載入（範本預設列入
`claude-security:claude-security`、`claude:security`、`codex:security`），但不構成授權，技能內的操作仍受閘門管制。
`## 計畫前可用唯讀 MCP 工具 Allowlist` 可讓人類逐項指定的唯讀 MCP 工具（完整
`mcp__<server>__<tool>` 名稱，例如 `mcp__codebase-memory-mcp__search_graph`）在拆解前呼叫，
範本預設為空、不支援萬用字元，同樣不構成授權。
`## 受信任外掛流程 Allowlist` 可由人類開啟 `claude-security:scan`，讓 Claude Security 完整掃描的
固定命令通過 `.claude` 路徑與 strict allowlist 檢查；預設關閉，計畫、範圍與核准照舊，設定步驟見
[`CLI_REFERENCE.md`](CLI_REFERENCE.md)。
`允許修改範圍` 段落遇到任何 Markdown 標題（含 `### ` 子標題）即結束，子標題之後的項目不計入範圍。
`允許修改範圍` 的反引號路徑後可加同行說明，例如
``- `src/app.py` — 主程式``。

Claude 的 SessionStart 推理協定另採風險分級校準：進度只在重要發現、阻礙或方向改變
時更新；一般與機械性工作不強制對抗式審查或信心標示；小型工作與單純複核不啟動
subagent；驗證深度依風險調整，避免沒有新證據的重複檢查。這些是執行行為提示，
不改變 `ORCHESTRATOR.md`、政策檔及 hooks 的授權與安全邊界。

Claude `integrated-harness`、Codex loader 與 Antigravity `integrated-harness` 另提供五個從
[obra/superpowers](https://github.com/obra/superpowers) 思路精簡改編的獨立技能，沒有安裝
完整 Superpowers plugin，也沒有掛載 `using-superpowers`：

- `brainstorming`：只在需求模糊、公開契約／schema 變更或跨三個以上模組時使用；
  藍圖只列路徑、簽章與十行內虛擬碼，不先寫完整實作，也不自動建文件、worktree
  或派發 subagent。
- `systematic-debugging`：複雜錯誤或首次修復失敗時，以四階段流程先定位根因，再做
  單一假設驗證、最小修復及回歸保護；三次假設失敗即停損。
- `subagent-driven-development`：常規任務不套用本流程；僅限三個以上外部依賴、核心金流、
  權限架構或相當風險的資料庫遷移／跨模組重構，完成時自動接續隔離 code review，
  且子代理不得再派發孫代理。
- `requesting-code-review`：由兩個不繼承實作對話的 reviewer 依序檢查 Spec Compliance
  與資安、併發、回滾、測試四類紅線；Critical／Major 在技能工作流中阻塞完成，
  Minor 記錄處理，每階段最多兩輪，finding 附最小修正 diff。此關卡不是由 hook
  強制執行的確定性安全控制。
- `test-driven-development`：新功能、bug 修復或可由測試觀察的行為變更，在寫產品程式碼
  前先寫失敗測試並確認 RED，再做最小實作與重構；純設定、文件、產生的程式碼不適用。
  只撤回自己未受測試保護的草稿，不刪除他人既有修改；測試資料不得含憑證或真實個資；
  既有 Classic ASP／VB.NET／Laravel 先補特徵測試並維持最小變動。

五個技能以 `shared/skills/` 為單一事實來源，發佈至 Claude copy-in／marketplace、
Codex loader 與 Antigravity `integrated-harness`；Codex mode runtime 不重複攜帶技能。修改後執行
`scripts/sync-shared-skills`，並以
`scripts/sync-shared-skills --check` 驗證副本一致。

- 適用：多人協作、高風險資料、正式系統，以及需要稽核軌跡的專案。
- 除本目錄自帶的 `tests/` 外，儲存庫根層 `tests/` 的回歸測試涵蓋
  全部四種模式與四個平台（`decomposition-gate` 另有
  `tests/smoke_test.sh`）。

## 與 Superpowers plugin 的差異及安裝建議

本專案的五個工作流技能是從 [obra/superpowers](https://github.com/obra/superpowers)
精簡改編，並非完整移植；只隨 Claude `integrated-harness`、Codex loader 與 Antigravity `integrated-harness` 發佈，
`decomposition-gate`、`sensitive-data-guard`、`harness` 三種模式不附帶這些技能。

### 主要差異

| 面向 | Superpowers plugin | 本專案改編版 |
| --- | --- | --- |
| 觸發方式 | SessionStart 注入 `using-superpowers`，要求「只要有 1% 可能適用就必須載入技能」 | 不掛載 `using-superpowers`；依技能 description 與 `reasoning-protocol.md` 的風險分級路由 |
| 規劃產物 | `brainstorming`／`writing-plans` 產出 spec 與 plan 文件 | 只在對話中提供路徑、簽章與十行內虛擬碼；不自動建立中間文件，拆解改由計畫閘門處理 |
| Git worktree | 部分流程搭配 `using-git-worktrees` | 任何技能都不自動建立 worktree 或切換分支 |
| 子代理 | 子代理驅動開發可作為一般實作流程 | 常規任務不套用此流程（一般委派依協定的規模與獨立性準則）；僅限高風險且責任範圍可隔離的工作，子代理不得再派發下一層 |
| Code review | 獨立審查流程 | 兩階段 fresh-context 審查，每階段最多兩輪，Critical／Major 阻塞完成 |
| TDD | 先寫碼就刪除重來；每次執行整套測試 | 只撤回自己未受測試保護的草稿；驗證依影響面調整，完成前仍須跑標準測試入口；加入憑證、個資與既有系統最小變動規則 |
| 授權邊界 | 無 | 技能路由不構成擴張授權的理由；人類核准、敏感資料與破壞性指令仍由 hooks 控制 |

### 涵蓋範圍

| Superpowers 技能 | 本專案狀態 |
| --- | --- |
| `brainstorming`、`systematic-debugging`、`subagent-driven-development`、`requesting-code-review`、`test-driven-development` | 已精簡改編 |
| `writing-plans`、`executing-plans` | 部分替代：計畫閘門（拆解文件＋人類核准） |
| `verification-before-completion` | 部分替代：推理協定「輸出前驗證」 |
| `using-superpowers`、`using-git-worktrees` | 刻意不收錄 |
| `receiving-code-review`、`finishing-a-development-branch`、`dispatching-parallel-agents`、`writing-skills` | 未收錄 |

### 同時安裝的衝突

在同一專案同時啟用 `integrated-harness` 與完整 Superpowers plugin 時：

- 兩套技能同名（例如 `superpowers:brainstorming` 與 `integrated-harness:brainstorming`），
  實際載入哪一個無法保證；載入 Superpowers 版本會帶回本專案刻意移除的行為。
- `using-superpowers` 的「1% 強制載入」與本專案「不採極低機率強制觸發」的路由原則
  互相矛盾，且每個 session 都會額外注入其內容。
- Superpowers 的 spec／plan 文件產出與 worktree 流程，和本專案「不建立中間文件、不自動
  建立 worktree」的規則衝突。

### 安裝建議

| 情境 | 建議 |
| --- | --- |
| 專案使用 `integrated-harness` | 不需安裝 Superpowers；若已全域安裝，建議在該專案停用 |
| 專案使用其他三種模式，且需要上述工作流技能 | 可安裝 Superpowers；這些模式不附帶技能，也不會同名衝突 |
| 需要本專案未收錄的技能（例如 `writing-skills`） | 全域保留 Superpowers，並在使用 `integrated-harness` 的專案個別停用 |

Claude Code 可在專案的 `.claude/settings.json` 以 `enabledPlugins` 停用 Superpowers；
plugin 識別名稱以 `/plugin` 介面顯示的 `名稱@marketplace` 為準，例如從官方 marketplace
安裝時：

```json
{
  "enabledPlugins": {
    "superpowers@claude-plugins-official": false
  }
}
```

修改後須重新啟動 Claude Code session 才會生效。

## 維護注意事項

- 三個 Claude copy-in 目錄的閘門 hook **不得互相覆蓋**：`decomposition-gate` 的
  `decomposition_gate.py` 檢查「拆解是否完成」；`harness` 的 `plan_gate.py`
  檢查「人類是否核准」；`integrated-harness` 的 `plan_gate.py` 兩者皆查。
- `harness` 與 `integrated-harness` 的 `block_secrets.py`、
  `block_dangerous_commands.py` 為同源分支：修補任一邊的繞過手法時，
  須檢查另一邊是否需同步移植（詳見
  [`integrated-harness/MAINTENANCE.md`](integrated-harness/MAINTENANCE.md)），
  並把攻擊樣本加入 `tests/claude_hook_parity_test.sh` 的共同行為語料，
  由該測試守護兩邊判定一致。
- 回歸測試統一入口為 `tests/run_all.sh`：預設執行快速 `smoke` profile，略過耗時的
  `claude_mode_switch_test.sh` 與 `codex_mode_switch_test.sh`；需要完整模式切換回歸時，
  執行 `AGK_TEST_PROFILE=full bash tests/run_all.sh`，或從 CI workflow 手動選擇 `full`；
  CI 每週排程也會固定執行 `full`。
  也可單獨執行個別 `tests/*_test.sh`。
- `harness` 與 `integrated-harness` 的 `settings.json` 只掛載 `guard.py` 統一進入點，
  由它在單一直譯器行程內依序執行三道檢查；hook 檔案須整組複製，
  修改任一檢查腳本後應執行 `tests/claude_guard_test.sh` 回歸。
- 跨四平台的純 Python 規則引擎核心（`pii_patterns.py`、`secret_rules.py`、
  `dangerous_command_rules.py`、`readonly_bash_rules.py`）以 `shared/core/` 為唯一審核來源；修改規則邏輯時
  先改 `shared/core/`，再執行 `scripts/sync-all`（包含 `scripts/sync-core-rules` 與
  各平台同步腳本）並以 `scripts/sync-all --check`、`tests/core_rules_sync_test.sh`
  驗證無漂移（若修改影響 Codex `codex/plugins/`，須一併執行
  `scripts/build-codex-runtime-archives.py` 更新封存與 manifest）。
- Claude plugin 與 copy-in 的 PII 三件組（`pii_patterns.py`／`block_pii_prompt.py`／
  `redact_sensitive_info.py`）以及協定轉接層以 `shared/claude/` 及各模式同源檔案為來源；
  執行 `scripts/sync-claude-hook-copies`（或 `scripts/sync-all`）更新發佈副本，並以
  `tests/claude_shared_sync_test.sh`、`tests/claude_copyin_parity_test.sh` 與
  `tests/claude_hook_parity_test.sh` 守護一致。
- 跨 Claude／Codex／Antigravity 的五個工作流技能以
  `shared/skills/` 為唯一審核來源；使用 `scripts/sync-shared-skills` 產生發佈副本，
  `tests/shared_skills_sync_test.sh` 會阻止內容漂移。
- copy-in（`harness/.claude/hooks`、`integrated-harness/.claude/hooks`）與 marketplace
  plugin 的**非 PII** hook（`guard.py`／`plan_gate.py`／`block_secrets.py`／
  `block_dangerous_commands.py`／`approve_plan.py`／`inject_protocol.py`）為兩份平行副本，
  由 `tests/claude_copyin_parity_test.sh` 守護逐字節一致；`integrated-harness/plan_gate.py`
  的核准命令路徑差異（copy-in 用 `.claude/hooks/`、plugin 用 `${CLAUDE_PLUGIN_ROOT}`）為
  已知刻意例外。修改上述任一份後，兩份都要一起改。
- Codex plugin 的共用 hook 以 `shared/codex/` 為唯一審核來源；修改該目錄後執行
  `scripts/sync-codex-hook-copies` 更新可攜式 plugin 副本，再以
  `scripts/sync-codex-hook-copies --check` 與 `bash tests/run_all.sh`（預設 smoke）確認
  沒有漂移；若同時涉及模式切換，再以 `AGK_TEST_PROFILE=full` 執行完整回歸。
- Codex loader 的 manager、selector、verifier、installer 與 prune 入口由
  `scripts/sync-codex-loader-copies` 同步到 `codex/plugins/ai-guardrail-loader/hooks/`；
  修改後執行該腳本的 `--check` 與 `tests/codex_loader_sync_test.sh`。
- Codex `harness` 與 `integrated-harness` 以 `security_guard.py` 在單一 Python
  程序內依序執行危險命令與秘密寫入檢查；計畫閘門與個資改寫因決策語意不同，
  仍維持獨立 hook。
- 四平台共用的個資規則（`shared/core/pii_patterns.py`）皆以 Luhn 驗證 13–19 碼信用卡候選值；學號與護照
  號碼採標籤錨定，需鄰近 `學號`／`student id`／`護照`／`passport` 等文字才命中。
- Antigravity plugin 的共用 hook 與協定以 `shared/antigravity/` 為唯一審核來源；修改後執行
  `scripts/sync-antigravity-hook-copies`（或 `scripts/sync-all`），並以
  `tests/antigravity_shared_sync_test.sh`、`tests/antigravity_plugins_test.sh`、
  `tests/antigravity_guardrail_test.sh` 與 `tests/antigravity_mode_switch_test.sh` 驗證。
- Regex hooks 是防線不是保證，無法涵蓋混淆、間接執行等所有變形；須搭配
  各平台權限設定、沙箱、SAST、Secret Manager 與人工審查。
