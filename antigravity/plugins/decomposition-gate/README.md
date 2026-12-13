# Decomposition Gate — Antigravity CLI (`agy`)（測試版）

在 Antigravity 完成任務拆解前，透過 `PreToolUse` hook 封鎖檔案寫入、具寫入意圖的終端命令及編排／執行工具，強制先寫入 `.antigravity/guardrail/plan/decomposition.md`（須含 `## 已知資訊`、`## 缺少的資訊` 與至少一個 `【假設】` 標記）。`SessionStart` 則依 `conversationId != rootConversationId` 分流注入主代理或子代理思考協定。

> **測試版與邊界**：已在 macOS `agy 1.5.29` 完成 Phase 0 實機契約驗證；Windows（`cmd /c`）尚未實機驗證。Antigravity 對 user／workspace `hooks.json` 採 fail-open 語意，因此本套件由 `./hooks/launch.sh` 攔截啟動與執行錯誤並回傳 `deny` + `exit 0`；**hook 執行逾時（timeout）仍屬平台級 fail-open**。

## 安裝與切換

從儲存庫根目錄使用 selector（專案範圍預設複製到 `<project>/.agents/plugins/decomposition-gate/`）：

```bash
./scripts/select-antigravity-mode decomposition-gate --scope project /path/to/project
./scripts/verify-antigravity-mode decomposition-gate --scope project /path/to/project
```

或安裝至使用者全域（`--scope user`）：

```bash
./scripts/select-antigravity-mode decomposition-gate --scope user
./scripts/verify-antigravity-mode decomposition-gate --scope user
```

免 clone 遠端安裝（使用者全域，原生 `agy` CLI；僅限 `user` scope，並會繞過本專案 selector 的互斥檢查與失敗回滾，變更後請開新 `agy` 對話）：

```bash
# 將 main 換成發布 tag（例如 v0.19.1）可固定版本
agy plugin install https://github.com/ashiyasayo/ai-guardrail-kit/tree/main/antigravity/plugins/decomposition-gate
agy plugin list --json

# 切換至其他模式前請先移除，避免多個互斥模式同時啟用
agy plugin uninstall decomposition-gate
```

## 緊急停用關卡

只能由人類在自己的終端機建立逃生口（模型試圖透過寫入工具、終端命令或 MCP 建立 `.gate_disabled` 一律被阻擋）：

```bash
mkdir -p .antigravity/guardrail/plan && touch .antigravity/guardrail/plan/.gate_disabled
rm .antigravity/guardrail/plan/.gate_disabled   # 修復完成後移除
```
