# Sensitive Data Guard — Antigravity CLI (`agy`)（測試版）

針對已有既有流程、僅需敏感資料防護的專案：

- **`PreInvocation`**：於 `invocationNum == 0` 檢查 `lastUserInput`，偵測到台灣身分證字號、手機、Email、地址、信用卡卡號（經 Luhn 驗證）、學號與護照號碼時，以 `terminationBehavior: "terminate"` 在送模前硬阻擋。
- **`PreToolUse`**：先阻擋明文密碼、API Key、私鑰、Token 等疑似憑證（涵蓋 `write_file`、`edit_file`、`run_command`、`manage_task(send_input)`、`run_workflow`、`mcp_agy-fast_*` 與 `call_mcp_tool`）；放行後針對 `write_file`、`edit_file`、`mcp_agy-fast_fast_apply_edits` 中的疑似個資透過 `overwrite` 自動去識別化並放行。

> **測試版與模式邊界**：不包含任務拆解、危險命令紅線或人工核准。目前為測試版，已在 macOS `agy 1.5.29` 完成 Phase 0 實機契約驗證；Windows（`cmd /c`）尚未實機驗證，且 hook timeout 仍屬平台 fail-open。

## 安裝與驗證

從儲存庫根目錄使用 selector（專案範圍或 `--scope user`）：

```bash
./scripts/select-antigravity-mode sensitive-data-guard --scope project /path/to/project
./scripts/verify-antigravity-mode sensitive-data-guard --scope project /path/to/project
```

免 clone 遠端安裝（使用者全域，原生 `agy` CLI；僅限 `user` scope，並會繞過本專案 selector 的互斥檢查與失敗回滾，變更後請開新 `agy` 對話）：

```bash
# 將 main 換成發布 tag（例如 v0.19.1）可固定版本
agy plugin install https://github.com/ashiyasayo/ai-guardrail-kit/tree/main/antigravity/plugins/sensitive-data-guard
agy plugin list --json

# 切換至其他模式前請先移除，避免多個互斥模式同時啟用
agy plugin uninstall sensitive-data-guard
```
