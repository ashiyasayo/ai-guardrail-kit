# Harness — Antigravity CLI (`agy`)（測試版）

已有自己的任務規劃流程、僅需人類終端機核准與安全防線的專案適用：

1. **永久危險命令攔截**（`block_dangerous_commands.py`）：涵蓋 `run_command`、`manage_task(send_input)` 與 `mcp_agy-fast_fast_run_checks`，不因已核准而豁免。
2. **明文憑證攔截**（`block_secrets.py`）：涵蓋檔案寫入、終端命令與 MCP 工具。
3. **人類核准閘門**（`plan_gate.py`）：寫入、非唯讀終端指令與派工／執行工具須先取得有效 `.antigravity/guardrail/.plan_approved`（60 分鐘有效）。模型不得自建或延長核准旗標，亦不得修改 `.agents/hooks.json` 或 `.agents/plugins/`。
4. **雙層個資防線**：`PreInvocation` 送模前阻擋提示詞個資＋`PreToolUse` `overwrite` 寫入個資去識別化。

> **測試版與模式邊界**：不檢查拆解文件格式與修改範圍。目前為測試版，已在 macOS `agy 1.5.29` 完成 Phase 0 實機契約驗證；Windows（`cmd /c`）未實機驗證，hook timeout 仍屬平台 fail-open。

## 安裝與驗證

從儲存庫根目錄使用 selector（專案範圍或 `--scope user`）：

```bash
./scripts/select-antigravity-mode harness --scope project /path/to/project
./scripts/verify-antigravity-mode harness --scope project /path/to/project
```

免 clone 遠端安裝（使用者全域，原生 `agy` CLI；僅限 `user` scope，並會繞過本專案 selector 的互斥檢查與失敗回滾，變更後請開新 `agy` 對話）：

```bash
# 將 main 換成發布 tag（例如 v0.19.1）可固定版本
agy plugin install https://github.com/ashiyasayo/ai-guardrail-kit/tree/main/antigravity/plugins/harness
agy plugin list --json

# 切換至其他模式前請先移除，避免多個互斥模式同時啟用
agy plugin uninstall harness
```
