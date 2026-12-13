# Sensitive Data Guard — Antigravity CLI (`agy`)（測試版）

針對已有既有流程、僅需敏感資料防護的專案：

- **`PreInvocation`**：於 `invocationNum == 0` 檢查 `lastUserInput`，偵測到台灣身分證字號、手機、Email、地址、信用卡卡號（經 Luhn 驗證）、學號與護照號碼時，以 `terminationBehavior: "terminate"` 在送模前硬阻擋。
- **`PreToolUse`**：先阻擋明文密碼、API Key、私鑰、Token 等疑似憑證（涵蓋 `write_file`、`edit_file`、`run_command`、`manage_task(send_input)`、`run_workflow`、`mcp_agy-fast_*` 與 `call_mcp_tool`）；放行後針對 `write_file`、`edit_file`、`mcp_agy-fast_fast_apply_edits` 中的疑似個資透過 `overwrite` 自動去識別化並放行。

> **測試版與模式邊界**：不包含任務拆解、危險命令紅線或人工核准。目前為測試版，已在 macOS `agy 1.5.29` 完成 Phase 0 實機契約驗證；Windows（`cmd /c`）尚未實機驗證，且 hook timeout 仍屬平台 fail-open。

## 安裝與驗證

```bash
./scripts/select-antigravity-mode sensitive-data-guard --scope project /path/to/project
./scripts/verify-antigravity-mode sensitive-data-guard --scope project /path/to/project
```
