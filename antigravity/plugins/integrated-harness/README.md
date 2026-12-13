# Integrated Harness — Antigravity CLI (`agy`)（測試版）

完整整合四種防線與精簡治理政策：

- **任務拆解與修改範圍**：`.antigravity/guardrail/plan/decomposition.md`（須含 `## 已知資訊`、`## 缺少的資訊`、`【假設】`、`## 允許修改範圍`）。
- **政策模式**：讀取 `.antigravity/guardrail/orchestration-policy.md` → `~/.gemini/guardrail/orchestration-policy.md` → plugin 內附範本（預設 `strict`，缺檔或無法解析時 fail-closed 為 `strict`）。
- **`strict` 人類 SHA-256 核准**：人類於終端機執行閘門顯示的 `python3 <approve_plan.py> --project-dir "<專案根目錄>"`，將核准寫入 `.antigravity/guardrail/.plan_approved`（60 分鐘有效，拆解檔變更即失效），並以 `## Strict Bash 測試與建置 Allowlist` 限制終端命令與 `git add`／`git commit`。
- **安全與個資**：永久危險命令阻擋、明文憑證攔截、`PreInvocation` 提示詞個資阻擋、`PreToolUse` `overwrite` 寫入個資去識別化。
- **協定與工作流技能**：`SessionStart` 依 `conversationId != rootConversationId` 分流注入 `ORCHESTRATOR.md`＋`reasoning-protocol.md`（主代理）或 `reasoning-protocol-subagent.md`（子代理），並隨附由 `shared/skills/` 同步的五個精簡工作流技能。

> **測試版與邊界**：目前為測試版，已在 macOS `agy 1.5.29` 完成 Phase 0 實機契約驗證；Windows（`cmd /c`）未實機驗證，hook timeout 仍屬平台 fail-open。

## 安裝與驗證

從儲存庫根目錄使用 selector（專案範圍或 `--scope user`）：

```bash
./scripts/select-antigravity-mode integrated-harness --scope project /path/to/project
./scripts/verify-antigravity-mode integrated-harness --scope project /path/to/project
```

免 clone 遠端安裝（使用者全域，原生 `agy` CLI；僅限 `user` scope，並會繞過本專案 selector 的互斥檢查與失敗回滾，變更後請開新 `agy` 對話）：

```bash
# 將 main 換成發布 tag（例如 v0.19.1）可固定版本
agy plugin install https://github.com/ashiyasayo/ai-guardrail-kit/tree/main/antigravity/plugins/integrated-harness
agy plugin list --json

# 切換至其他模式前請先移除，避免多個互斥模式同時啟用
agy plugin uninstall integrated-harness
```
