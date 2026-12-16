# Codex guardrail marketplace

Codex 使用一個全域 `ai-guardrail-loader` plugin；四個 mode 是每個專案的
runtime identity，不是全域 plugin 安裝狀態。Codex 沒有本專案可依賴的 per-project
plugin scope，因此 selector 只寫本專案的 selector 檔。

## Remote/no-checkout bootstrap

若尚未註冊 marketplace，先執行：

```bash
codex plugin marketplace add https://github.com/ashiyasayo/ai-guardrail-kit.git --ref main --sparse .agents --sparse codex/plugins
```

接著在已註冊本 marketplace 的 Codex 使用者環境，安裝唯一 loader：

```bash
codex plugin add ai-guardrail-loader@ai-guardrail-kit
```

`ai-guardrail-loader` plugin 自帶 `hooks/manager.py`、loader、selector 與 verifier
bootstrap。Codex marketplace 快取會將 plugin 內容放在 `plugin list --json` 所示安裝目錄的
`local/` 子目錄；development source 也可能直接指向 plugin 內容。依實際結構執行：

```bash
plugin_directory=<plugin-directory>
if [[ -f "$plugin_directory/local/hooks/manager.py" ]]; then plugin_root="$plugin_directory/local"; else plugin_root="$plugin_directory"; fi
"$plugin_root/hooks/install-codex-guardrail-loader" --plugin-root "$plugin_root"
```

它會把 loader、manager 與 selector/verifier 入口部署到
`$CODEX_HOME/guardrail/{loader,bin}/`；已選專案只執行 cache 內的 verified payload，
不依賴 checkout 絕對路徑。loader installer 是唯一可以管理
`ai-guardrail-loader@ai-guardrail-kit` 的本專案流程；selector 不呼叫任何 mode
plugin add/remove。

有 checkout 時可使用等效入口：

```bash
./scripts/install-codex-guardrail-loader --repo .
```

上述 shell entrypoint 預設依序探測 `python3`、`python`。若環境只有 Windows `py`
launcher 或 Python 不在 PATH，請在執行 bootstrap、selector、verifier 或 prune 前設定
`AI_GUARDRAIL_PYTHON`；這只影響管理命令，不會讓 hook 熱路徑連網。

### Windows PowerShell：設定全域 fallback

PowerShell 不會直接執行無副檔名的 Bash entrypoint。若不使用 Git Bash 或 WSL，可直接呼叫
plugin 內附的 Python manager。以下 `<plugin-directory>` 應替換為 `codex plugin list --json`
顯示的已安裝 plugin 目錄：

```powershell
$pluginDirectory = '<plugin-directory>'
$pluginRoot = if (Test-Path (Join-Path $pluginDirectory 'local\hooks\manager.py')) { Join-Path $pluginDirectory 'local' } else { $pluginDirectory }
$codexHome = if ($env:CODEX_HOME) { $env:CODEX_HOME } else { Join-Path $env:USERPROFILE '.codex' }
$manager = Join-Path $codexHome 'guardrail\bin\codex-runtime-manager.py'

# 只需執行一次：部署穩定 loader 與管理入口
py -3 "$pluginRoot\hooks\manager.py" install-loader --plugin-root "$pluginRoot"

# 為所有未設定 project/local selector 的專案建立全域 fallback
py -3 $manager select integrated-harness --scope user --ref <40-hex-commit>
py -3 $manager verify integrated-harness --scope user
```

若沒有 `py` launcher，改用 Python 3.9+ 的 `python`。`integrated-harness` 可替換成
`decomposition-gate`、`sensitive-data-guard` 或 `harness`。選擇或變更模式後，請開啟新的
Codex thread；`user` 只作 fallback，`local > project > user > disabled` 仍決定實際生效模式。
首次安裝或 plugin hook 更新後，請在 Codex 輸入 `/hooks` 審閱並信任
`ai-guardrail-loader` 的 hook；Codex 會略過未信任的 plugin hook。

在 Windows，installer 會將 hook 寫成 PowerShell 的 `$env:...; & <python>` 形式；其行為與
POSIX／Claude 的「先設定 Loader 環境變數，再啟動 Python」相同，但不混用 Bash 語法。若
`$CODEX_HOME/hooks.json` 記錄的 Python 已移除或變更，先安裝可用的原生 Python 3.9+，再重跑
上述 `install-loader` 指令以重新產生 hook；不要以 WSL 的 Python 路徑安裝 Windows Codex hook。

## Selecting a runtime

四個 mode：`decomposition-gate`、`sensitive-data-guard`、`harness`、
`integrated-harness`。selector 位置如下：

| Scope | Selector |
| --- | --- |
| project | `<project>/.codex/guardrail/runtime.json` |
| local | `<project>/.codex/guardrail/runtime.local.json` |
| user | `$CODEX_HOME/guardrail/default-runtime.json` |

precedence 固定為 `local > project > user > disabled`。

```bash
guardrail_bin="${CODEX_HOME:-$HOME/.codex}/guardrail/bin"
"$guardrail_bin/select-codex-mode" harness --scope project --ref <40-hex-commit> /path/to/project
"$guardrail_bin/select-codex-mode" integrated-harness --scope local --ref <40-hex-commit> /path/to/project
"$guardrail_bin/select-codex-mode" integrated-harness --scope user --ref <40-hex-commit>
"$guardrail_bin/verify-codex-mode" harness --scope project /path/to/project
"$guardrail_bin/verify-codex-mode" integrated-harness --scope user
"$guardrail_bin/select-codex-mode" --remove --scope local /path/to/project
```

以上是遠端 marketplace bootstrap 完成後的實際切換指令；`/path/to/project` 是
`project`／`local` scope 的目標專案，不需要把 `ai-guardrail-kit` clone 下來。`user` scope
是全域個人 fallback，可省略 `project-dir`，省略時預設使用目前目錄。若使用 checkout 作為
本機 development source，
才使用 `./scripts/select-codex-mode`、`./scripts/verify-codex-mode` 等等效入口。
實際語法是 `select-codex-mode [--update] <mode> [--scope ...] [--ref ...] [project-dir]`；
移除時使用 `select-codex-mode --remove [--scope ...] [project-dir]`。

`--update` 才會重新解析 manifest；普通重跑保留既有 identity。正式 `github` 來源只接受
明確的 40 位 commit SHA；該值從官方 GitHub Release 的 `Immutable runtime identity` 取得。
manager 以此外部信任錨和 manifest v2 的固定相對路徑推導官方 archive URL。
branch、tag 與省略 ref 都會被拒絕。`local`／`test` 必須明確設定
`AI_GUARDRAIL_ALLOW_DEVELOPMENT_SOURCE=1`、manifest path 與 archive directory。
`--offline` 僅使用 `$CODEX_HOME/guardrail/runtime-index.json` 中唯一匹配的 identity，
不呼叫 network adapter。

manifest v2 會固定 `ref`、runtime version、相對 archive path、archive size、SHA-256 及
entrypoints，但不自報其所在 commit。archive 先驗 hash，再檢查 UTF-8 相對 POSIX regular files、拒絕
symlink、hardlink、device、FIFO、duplicate normalized path、path traversal 與解壓大小
上限，最後才 atomic publish 到 `runtime-cache/sha256/<digest>/`。

## Loader hooks and safety

loader 從 Codex event 的 `cwd` 找最近含 selector 的 project root，依 precedence
解析 runtime。它不連網、不更新 cache、不執行 URL 或 selector 提供的 command。
每次執行前重新確認 cache metadata、payload 全檔 digest、entrypoint regular file
與 containment，子程序固定使用 `[python, "--", verified_entrypoint]`、`shell=False`，
原始 event bytes 送入 stdin。

註冊的 event slots 保留既有順序與語意：

- `PreToolUse ^(Bash|exec_command|apply_patch)$`：decomposition、plan、security
- `PreToolUse apply_patch`：獨立 PII updatedInput
- `UserPromptSubmit`：PII prompt deny
- `SessionStart startup|resume|clear|compact`：integrated-harness reminder

安全事件 runtime 缺失或驗證失敗時 fail closed；SessionStart 輸出明確診斷。環境會
移除 token、password、secret、auth、cookie、proxy 等敏感變數，且不記錄 event、prompt
或 tool input。

## Hook compatibility and approval

計畫草稿使用 `.codex/guardrail/plan/decomposition.md`。只有該固定計畫檔可由模型以
獨立 patch 修改；同目錄的政策、selector、核准資料與停用旗標仍受保護。
`harness`／`integrated-harness` 使用人類終端機一次性核准，不回傳未支援的 `ask`。
`verify-codex-mode --diagnose` 可檢查接線，但不替代 `/hooks` 信任或真實宿主測試。
完整指令、遷移與限制見 [相容性說明](codex-hook-compatibility.md)。

## Global integrated-harness compatibility wrapper

```bash
./scripts/install-codex-global-integrated-harness /path/to/checkout
./scripts/verify-codex-global-integrated-harness /path/to/checkout
./scripts/install-codex-global-integrated-harness --remove /path/to/checkout
```

此 wrapper 只確保 loader、`integrated-harness` user fallback 與既有個人政策建立來源；
不安裝或移除 integrated-harness mode plugin。`--remove` 不刪除個人
`orchestration-policy.md`，也不影響 project/local selector 或 unrelated hooks/plugins。

## Complete uninstall

`select-codex-mode --remove` 只移除指定 scope 的 selector；全域 loader、其 hooks 與
runtime manager 仍會存在。要完整移除本產品的執行路徑，請依序完成下列步驟：

全域 loader 已安裝時，優先使用一鍵命令。未帶 `--confirm` 僅輸出受管 selector 與預計
動作，不會變更任何檔案；`--prune-cache` 是顯式選用的 cache 清理。

```bash
guardrail_bin="${CODEX_HOME:-$HOME/.codex}/guardrail/bin"
"$guardrail_bin/uninstall-codex-guardrail"
"$guardrail_bin/uninstall-codex-guardrail" --confirm --prune-cache
```

On Windows PowerShell, run the deployed manager directly instead of a Bash wrapper:

```powershell
$codexHome = if ($env:CODEX_HOME) { $env:CODEX_HOME } else { Join-Path $env:USERPROFILE '.codex' }
$manager = Join-Path $codexHome 'guardrail\bin\codex-runtime-manager.py'
py -3 $manager uninstall
py -3 $manager uninstall --confirm --prune-cache
```

它會移除 registry 中的 project／local selector、固定位置的 user fallback、loader plugin、
受管 hooks 與 marketplace registration，但保留個人 policy 及 unrelated hooks。需要逐步
處理或 loader 尚未部署時，再使用下列手動程序：

1. 對每一個曾設定的專案移除 `project` 與 `local` selector，並移除 `user` fallback。
2. 在 marketplace 尚未移除、`<plugin-directory>` 仍可取得時卸載 loader。
3. 最後移除 marketplace registration。

```bash
guardrail_bin="${CODEX_HOME:-$HOME/.codex}/guardrail/bin"
"$guardrail_bin/select-codex-mode" --remove --scope project /path/to/project
"$guardrail_bin/select-codex-mode" --remove --scope local /path/to/project
"$guardrail_bin/select-codex-mode" --remove --scope user

# 以 codex plugin list --json 找出 <plugin-directory>
<plugin-directory>/hooks/install-codex-guardrail-loader --plugin-root <plugin-directory> --remove
codex plugin marketplace remove ai-guardrail-kit
```

loader 會拒絕在任何已登錄 selector 仍引用 runtime 時卸載。遇到此錯誤時，請從對應專案
用 selector 指令移除設定；不要直接刪除 selector registry 或 hooks 設定來規避保護。
`--remove` 只移除本專案管理的 loader plugin、hooks 和 `$CODEX_HOME/guardrail/bin` 工具，
不會刪除 runtime cache 或個人 `orchestration-policy.md`。如需清除未引用的 cache，請在
loader 仍可使用時先執行下列命令；policy 則應由使用者依自身內容決定是否保留。

```bash
"$guardrail_bin/prune-codex-runtime-cache" --apply --max-age 0
```

## Migration and rollback

selector 會辨識舊 TOML marker、local/user hook marker 與 legacy global marker。只有
完整且一致的舊 hook 集合才會遷移；混合、缺漏或無法判定 mode 回報
`E_LEGACY_AMBIGUOUS` 並保持 bytes 不變。selector、runtime index 與 loader pointer
使用同目錄 temporary file、flush/fsync（平台可行時）及 `os.replace`；manifest、download、
archive、cache publish 或 post-verify 失敗會保留舊 selector 可用。非受管 hooks、plugins
與個人 policy 永遠保留。

## Runtime cache cleanup

selector 會在 `$CODEX_HOME/guardrail/selector-index.json` 登記受管 selector 路徑，供
低頻清理流程建立引用集合。清理預設為 dry-run；只有明確 `--apply` 才會刪除超過
保留天數、未被任何已登記 selector 引用且重新驗證完整的 digest cache：

```bash
$CODEX_HOME/guardrail/bin/prune-codex-runtime-cache --dry-run --max-age 30
$CODEX_HOME/guardrail/bin/prune-codex-runtime-cache --apply --max-age 30
```

selector registry 損壞、cache 正在被 lock、候選內容不完整或是 symlink 時，清理會
停止或跳過該項，不會遞迴刪除來源不明的路徑。hook 熱路徑不執行 prune。

## Troubleshooting and tests

穩定錯誤碼包括 `E_NETWORK`、`E_SOURCE_DENIED`、`E_MANIFEST_INVALID`、
`E_DIGEST_MISMATCH`、`E_ARCHIVE_UNSAFE`、`E_CACHE_CORRUPT`、`E_RUNTIME_MISSING`、
`E_HOOK_FAILED` 與 `E_ROLLBACK_FAILED`。完整測試需 Python 3.9+、Bash、fake Codex；
測試使用 in-memory／temporary filesystem／fake process，不依賴真實網路。
