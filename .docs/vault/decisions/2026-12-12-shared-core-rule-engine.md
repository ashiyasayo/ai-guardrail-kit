# 抽取平台無關規則引擎核心 (`shared/core/`)

日期：2026-12-12

一句話摘要：將跨 Claude、Codex、Copilot、Antigravity 四個平台的純 Python 規則引擎
（PII 偵測與遮罩、硬編碼憑證偵測、危險指令檢查、唯讀終端檢索判定）集中至 `shared/core/` 單一事實來源，
各平台僅保留薄協定轉接層，並以兩階段同步鏈保證所有發佈副本與執行期封存零漂移。

## 背景與問題

新增第四平台 Antigravity CLI 後，四個平台各自維護 `pii_patterns.py`、憑證偵測與危險指令
正則／token 解析邏輯，每次修補繞過手法（如 AGK-001 命令包裝、AGK-002 佔位符後綴）或調整
PII 規則都需手動同步四處，僅靠 parity 測試事後把關仍屬高成本重複勞動。

## 決策與架構

1. **建立 `shared/core/` 四支純 Python 3.9+ 核心模組**（無 I/O、無平台 hook 協定）：
   - `shared/core/pii_patterns.py`：7 類 PII 規則、`RULES` 4-tuple 契約、`find_pii_kinds()`、`redact_text()`。
   - `shared/core/secret_rules.py`：統一憑證規則、`PLACEHOLDER_PATTERN` fullmatch 防護、`find_secret_in_text(content, *, is_shell=False, check_shell_assignments=False)`。
   - `shared/core/dangerous_command_rules.py`：統一命令 token 解析、wrapper 剝除（`sudo`/`env`/`command`/`nohup`/`timeout`）、命令替換、option terminator (`--`) 與管道規則，`command_is_dangerous(command, *, block_find_write=False)` 與 `substitution_danger()`。
   - `shared/core/readonly_bash_rules.py`：引號感知管線切分、各檢索命令危險旗標收緊（`sed` 僅限 `-n` `N[,M]p`、`git` 禁 `-c`/`tag -d/-a`、`sort`/`tree` 禁 `-o`、`uniq` 禁寫檔第二參數、`file` 禁 `-C`）、純唯讀 `|` 管線放行與 `allow_echo` 平台旗標，`is_read_only_bash(command, *, allow_echo=False)`。
2. **保留各平台可攜式同層副本**：
   - Claude/Antigravity copy-in／plugin、Codex runtime archive（`tar.gz`）與 Copilot `.github/hooks/` 皆要求執行期獨立可攜，且封裝驗證（如 `claude-mode-lib.sh`、`antigravity-mode-lib.sh`）以 AST 檢查同層 sibling import。
   - 因此不以執行期跨目錄匯入取代副本，改採兩階段確定性同步：
     `scripts/sync-core-rules`（`shared/core/` → `shared/<platform>/`）接續既有各平台 `sync-*-hook-copies`（並納入 `scripts/sync-all` 首位）。
3. **各平台只保留薄轉接層**：
   - 轉接層於檔頭顯式將 `__file__` 所在目錄插入 `sys.path`（兼容 `importlib.util.spec_from_file_location` 動態載入），再匯入同層 `secret_rules`／`dangerous_command_rules`／`readonly_bash_rules`／`pii_patterns`，僅負責各自 hook I/O、工具欄位萃取、PowerShell 策略及輸出訊息格式。
   - `scripts/build-codex-runtime-archives.py` 納入 `secret_rules.py`、`dangerous_command_rules.py` 與 `readonly_bash_rules.py` 並重新產生四個 runtime archive 與 `codex/runtime-manifest.json`。

## 驗證守護

- `tests/core_rules_sync_test.sh` 驗證 `sync-core-rules --check`、symlink 拒絕、Python 3.9 AST 相容性與核心規則斷言。
- `tests/pii_cross_platform_parity_test.sh` 同時比對 `shared/core` 與四個平台 `pii_patterns.py`。
- `scripts/sync-all --check` 為單一零漂移檢查入口。
