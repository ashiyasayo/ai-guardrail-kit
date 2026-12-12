# 支援 Antigravity CLI (`agy`) 護欄：Phase 0 實機 Spike 與完整四模式實作

日期：2026-12-12

一句話摘要：經 macOS `agy 1.5.29` Phase 0 實機 Spike 驗證全部核心 Hook 契約後，
新增第四平台 `antigravity/plugins/`，以 `.antigravity/guardrail/` 隔離工作區產物，
並透過 `shared/antigravity/` 與 `scripts/select-antigravity-mode` 完整支援四種互斥模式。

## Phase 0 實機 Spike 實證（macOS `agy 1.5.29`）

| 情境 | 結果 | 實證結論 |
| --- | --- | --- |
| `agy plugin validate --strict --json` | ✅ | 原生 plugin 需將 `hooks.json` 置於根目錄；`plugin.json` 缺 `version` 會產生 marketplace warning 導致 `--strict` 失敗，補上 `version` 後 exit 0 |
| S0.1 `observe` | ✅ | 事件鏈 `SessionStart` → `PreInvocation (0)` → `PreToolUse` → `PostToolUse`（含 `result`）→ `PreInvocation (1)` → `Stop`；`hookCwd == PLUGIN_ROOT`，工具名為小寫 snake_case；payload 含 `conversationId` 與 `rootConversationId` |
| S0.2 `deny_write` | ✅ | 帶 `--dangerously-skip-permissions` 時，`PreToolUse` `decision: "deny"` 仍硬阻擋 `write_file` |
| S0.3 / S0.3b `overwrite` | ✅ | `overwrite.Content` 成功於寫入前改寫磁碟內容；混入未知欄位 `unknownField` 仍套用 `overwrite`，未發生無聲 fail-open 漏寫原文 |
| S0.4 `terminate_pii_prompt` | ✅ | `PreInvocation`（`invocationNum == 0` 查 `lastUserInput`）回傳 `terminationBehavior: "terminate"` + `errorMessage`，在 0 秒內中止（`TERMINAL_CUSTOM_HOOK`，exit 3），不送出模型請求 |
| S0.5 `session_inject` | ✅ | `SessionStart` 透過 `injectSteps[].systemMessage.systemMessage` 注入協定內容並被模型讀取 |
| S0.7 `crash` | ✅ | Python 崩潰時，`launch.sh` 捕捉非零結束碼並對 `PreToolUse` 輸出 `deny` JSON + `exit 0` |

## 四項定案架構決策

1. **一次交付完整四模式（`decomposition-gate`、`sensitive-data-guard`、`harness`、`integrated-harness`）**：
   Hook I/O 能力與 Claude Code 高度對等，且寫入端 `overwrite` 經實測無無聲 fail-open 風險，故比照 Claude／Codex 提供完整四模式及 `shared/skills/` 五個技能。
2. **專案產物統一置於 `.antigravity/guardrail/`**：
   避開根目錄 `.agents/plugins/marketplace.json`（Codex marketplace）命名衝突，拆解檔（`.antigravity/guardrail/plan/decomposition.md`）、核准旗標（`.antigravity/guardrail/.plan_approved`）與專案政策檔（`.antigravity/guardrail/orchestration-policy.md`）集中於獨立目錄，個人政策位於 `~/.gemini/guardrail/orchestration-policy.md`。
3. **四獨立原生 Plugin + `select-antigravity-mode` / `verify-antigravity-mode`**：
   採類似 Claude 的四個原生 plugin（`antigravity/plugins/<mode>/`），支援 `--scope project`（安裝到 `<project>/.agents/plugins/<mode>/` 並附 `.ai-guardrail-managed` 標記，保留使用者非受管 plugin 與 Codex `marketplace.json`）與 `--scope user`（呼叫 `agy plugin install/uninstall/enable`）。
4. **`PRE_PLAN_SAFE_TOOLS` 與 MCP 寫入向量覆蓋**：
   Phase 0 S0.7 實測證明 `exit_plan_mode` 亦經過 `PreToolUse`，因此將 `read_file`、`search_web`、`ask_question`、`update_steps`、`exit_plan_mode`、`enter_plan_mode`、`list_resources`、`read_resource` 及唯讀 `mcp_agy-fast_fast_{batch_search,quick_outline,read_slices}` 列入安全白名單；寫入／執行端則涵蓋 `write_file`、`edit_file`、`run_command`、`manage_task(send_input)`、`run_workflow`、`mcp_agy-fast_fast_apply_edits`、`mcp_agy-fast_fast_run_checks` 與 `call_mcp_tool`。

## 衍生設計細節與已知邊界

- **Python 3.9 相容**：系統內建 Python 3.9.6 不支援 PEP 604 `str | None` 寫法，全體 Antigravity Python 腳本一律使用 `typing.Optional`。
- **子代理協定分流**：無獨立 `SubagentStart` 事件，改於 `SessionStart` 以 `conversationId != rootConversationId` 判斷子代理並注入 `reasoning-protocol-subagent.md`。
- **已知邊界**：
  - `hooks.json` 僅支援單一 `command` 欄位，目前已於 macOS 實測並通過離線／原生 `agy plugin validate --strict`；Windows（`cmd /c`）啟動器尚未實機驗證。
  - Antigravity user/workspace hook 發生 **timeout** 時平台仍採 fail-open，已於各模式 README、ARCHITECTURE 與 README 誠實揭露。
