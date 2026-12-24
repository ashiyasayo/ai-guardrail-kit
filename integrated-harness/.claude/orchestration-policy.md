# Orchestration 專案政策

本文件由人類擁有者設定。留空代表沒有預先授權，orchestrator 必須先詢問。
`plan_gate.py` 會比對目前支援檔案工具的政策檔路徑並拒絕修改；非唯讀 Bash 命令直接出現
`.claude` 時會攔截。未知或新增工具必須另行檢查 matcher、tool input／path schema、
permissions 與 hook 支援，不會自動受到同等保護。

政策檔查找順序：專案 `.claude/orchestration-policy.md` 永遠優先；僅在專案檔完全
不存在時，才讀取個人層級 `~/.claude/orchestration-policy.md`。注意：個人層級檔
若設為較寬鬆模式（standard／light），會一併放寬「所有沒有專案政策檔的專案」，
高風險專案請務必建立專案層級政策檔。plugin 安裝時兩處皆無則唯讀改用 plugin 內附
範本（預設 strict，不會寫入專案）；仍無法讀取時一律以 strict 運作。

## 核准模式

- Approval Mode: strict

`strict`：拆解、允許修改範圍與 SHA-256 人工核准。
`standard`：拆解與允許修改範圍，免人工核准。
`light`：基本拆解，免人工核准；只提供思考紀律，不提供授權控制。
缺少本欄位或值無法辨識時，一律視為 `strict`。

`strict` 下由人類在自己的終端機執行計畫閘門 deny 訊息顯示的指令；指令會使用
`approve_plan.py --project-dir "<專案根目錄>"` 將核准明確綁定目前 session，不依賴
人類終端的目前目錄。Windows 環境無 `python3` 時改用 `python`。核准紀錄綁定目前拆解文件的
SHA-256，有效期間為 60 分鐘。三種模式均不豁免憑證與危險命令 hooks。

AI 要求核准時必須完整照錄 deny 訊息中的可複製命令，包含實際直譯器、腳本絕對路徑與
已引用的實際 `--project-dir`；不得只說「請核准」、只顯示相對路徑、SHA 或 placeholder，
且不得自行執行該命令。

`## 允許修改範圍` 的路徑可以反引號包住，並在反引號後加入同行說明；
未使用反引號時，整個清單項均視為路徑。

下方 allowlist 只允許啟動列出的測試／建置入口；不得包含 pipe、redirect、多命令串接、
command substitution 或環境變數指派前綴。入口內部仍受 permissions、sandbox 與
程式碼審查約束。清單區段內只能放置反引號清單項目，直到下一個 `## ` 標題為止。

如要讓模型提交，可加入 `git add` 與 `git commit`：`git add` 只接受允許修改範圍內的
相對路徑且不得帶選項，`git commit` 只接受 `-m`／`--message`（拒絕 `--amend`、
`--no-verify`、`-a` 等）。`git push` 屬對外動作，不建議加入。

「計畫前可載入技能 Allowlist」列出可在拆解文件建立前載入的其他技能（本套件隨附的
五個技能不必列入）。名稱須與 `Skill` 呼叫完全一致（含 plugin 前綴，不支援萬用字元），
任一項格式不合格時整份清單失效。列入只解除「載入技能」這一步，不構成授權：技能內的
Bash、寫入、代理派工與工作流程仍各自受計畫、核准與上方 allowlist 管制。

「計畫前可用唯讀 MCP 工具 Allowlist」列出可在拆解文件建立前呼叫的 MCP 工具，預設為空。
只接受完整工具名稱 `mcp__<server>__<tool>`（精確比對，不支援萬用字元；內建工具如
`Write`、`Bash` 不得列入），任一項格式不合格時整份清單失效。MCP 工具名稱由伺服器自訂，
`get_`／`search_` 等前綴不保證唯讀：只列入確認不會寫入、刪除或對外傳送的工具，例如
`mcp__codebase-memory-mcp__search_graph`；不要列入 `index_repository`、`delete_project`、
`manage_adr` 這類會改變狀態的工具。列入只解除「計畫前呼叫」這一步，不構成授權。

「受信任外掛流程 Allowlist」預設為空（關閉），目前只接受 `claude-security:scan`，出現其他
項目時整份清單失效。開啟後只放行 Claude Security 完整掃描的固定命令；計畫、報告目錄的
允許修改範圍與 `strict` 人工核准仍然有效。只在信任已安裝的外掛版本時開啟。

## Strict Bash 測試與建置 Allowlist

- `bash tests/`
- `dotnet test`
- `dotnet build`
- `npm test`
- `npm run build`

## 計畫前可載入技能 Allowlist

- `claude-security:claude-security`
- `claude:security`
- `codex:security`

## 計畫前可用唯讀 MCP 工具 Allowlist

## 受信任外掛流程 Allowlist

## 單位與技術堆疊

- 單位情境：<由人類設定；例如所屬部門與其資料敏感度>
- 後端：<由人類設定；語言與框架版本>
- 前端：<由人類設定>
- 資料庫：<由人類設定>
- 基礎設施與交付：<由人類設定；僅供 orchestrator 判斷風險等級與派工邊界，
  不建議在版控中寫出具體廠商或產品名稱>
- 安全與品質：<由人類設定；同上，避免寫出具體資安產品名稱>
- 架構原則：新系統遵循 Clean Architecture、SOLID、TDD／BDD；既有系統從嚴採用
  最小變動原則，不為套用新架構進行非必要改寫；採用 Spec by Example，需求以
  具體範例表達並可直接轉為可執行測試案例。<如有專案特例，由人類補充調整>

允許的目標框架版本、升級規則等專案特定限制：<由人類設定>。
升級目標框架屬計畫範圍變更，未經人類明確核准不得執行。

## 模型與代理策略

一般任務分解、模型選擇與代理調度交由目前平台自行決定，本政策不綁定模型名稱或
能力層級。若團隊有禁止使用的模型、資料落地區域或供應商限制，請在此逐項列出；
留空代表沒有額外限制，但不會放寬下方成本與環境授權。

- 禁止使用的模型／供應商：<由人類設定；留空即無額外限制>
- 資料落地或區域限制：<由人類設定；留空即無額外限制>

## 成本門檻

- 單一任務最高模型成本：<由人類設定；留空即超出既有計畫時詢問>
- 單一任務最長執行時間：<由人類設定；留空即預期長時間執行時詢問>
- 可自主使用的付費外部資源：<由人類逐項列出；留空即一律詢問>

## 環境授權

- 可自主操作的開發／測試環境：<由人類設定>
- 永遠必須詢問的正式環境：<由人類設定>
