# Integrated Harness

整合 `decomposition-gate` 的結構化拆解、`harness` 的人類核准與安全防線，以及三種
（`strict`／`standard`／`light`）核准模式。`ORCHESTRATOR.md` 現為精簡治理政策，
只規範授權、外部副作用、驗收、成本與失敗揭露；一般分解、模型選擇及代理調度交由
平台與模型自行決定。

## 功能與用途分析

`integrated-harness` 是 `decomposition-gate` 與 `harness` 的整合版，也是三個 Claude copy-in 目錄中唯一同時
具備「治理政策、推理協定、計畫品質檢查、人類授權及安全 hooks」的完整方案。

`.claude/skills/` 另提供五個不依賴完整 Superpowers plugin 的工作流技能：
`brainstorming`、`systematic-debugging`、`subagent-driven-development`、
`requesting-code-review` 與 `test-driven-development`。`brainstorming` 與
`systematic-debugging` 避免過度規劃與猜測式修復；`subagent-driven-development` 與
`requesting-code-review` 只在明確採用委派模式時，以 fresh-context 子代理依序執行規格
符合性與程式碼品質審查；`test-driven-development` 要求新功能與修錯先寫失敗測試。技能不會自動
建立 worktree，一般小型工作也不會自動派發子代理。

| 層次 | 解決的問題 | 實作來源 |
| --- | --- | --- |
| 治理層 | 人類授權、外部副作用、驗收、成本與失敗揭露 | `ORCHESTRATOR.md`、政策檔 |
| 思考層 | orchestrator 與 subagent 在行動前應如何分析及自我審查 | `reasoning-protocol*.md` |
| 流程層 | 是否已建立最低合格的拆解文件，是否取得有效人工核准 | `plan_gate.py` |
| 安全層 | 是否疑似寫入憑證，或執行不可交給模型的紅線命令 | `block_secrets.py`、`block_dangerous_commands.py` |
| 個資層 | 使用者提交是否疑似含個資（阻擋）、寫入內容是否疑似含個資（去識別化後放行） | `block_pii_prompt.py`（UserPromptSubmit）、`redact_sensitive_info.py`（PreToolUse） |
| 維護層 | 為何採用各項規則、何時可修改、目前有哪些限制 | `MAINTENANCE.md`、tests |

主要用途是把 AI 開發工作從單純的 prompt 約定，提升為「軟性決策規則＋硬性工具
關卡」：治理文件定義不得跨越的邊界，hooks 決定尚未滿足條件時不能做什麼。適合多人
協作、高風險資料、正式系統與需要稽核軌跡的專案；若只需要簡單的先拆解後修改，
`decomposition-gate` 會更輕量。

## 三個 Claude copy-in 目錄的定位

| 目錄 | 拆解檢查 | 人類核准 | 安全 Hook | 治理政策 | 建議用途 |
| --- | --- | --- | --- | --- | --- |
| `decomposition-gate` | 有 | 無 | 無 | 無 | 輕量流程紀律 |
| `harness` | 無 | 有 | 有 | 無；歷史提示稿已淘汰 | 為既有流程補硬性防線 |
| `integrated-harness` | 有 | strict 模式有 | 有 | 精簡治理政策 | 高風險治理與後續維護 |

## 組成

- `ORCHESTRATOR.md`：精簡治理政策；規範授權、外部副作用、驗收、成本與失敗揭露。
- `MAINTENANCE.md`：各章理由、被否決方案、修改時機與已知限制。
- `.claude/reasoning-protocol*.md`：orchestrator 與 subagent 的推理／驗證協定。
  協定依風險調整進度播報、對抗式審查、信心標示與驗證深度；只在具一定規模且可
  真正獨立並行時委派 subagent，不以代理重做或複核主要代理的工作。
- `.claude/orchestration-policy.md`：由人類設定成本門檻與環境授權。
- `.claude/hooks/`：計畫、人類核准、憑證及危險命令硬性關卡。`settings.json` 只掛載
  `guard.py` 統一進入點，於單一直譯器行程內依序執行三道檢查（危險指令 → 憑證 →
  計畫閘門）加上第四道去識別化改寫（`redact_sensitive_info.py`），降低每次工具
  呼叫的啟動開銷；各檢查腳本仍可獨立執行驗證。另掛載 `block_pii_prompt.py` 於
  `UserPromptSubmit`，在使用者提交當下（送進模型前）先行阻擋疑似個資——因
  Claude Code 的 UserPromptSubmit 不支援改寫提示內容，只能整段阻擋並提示使用者
  自行遮蔽後重送，與 PreToolUse 的去識別化形成兩層縱深防禦。兩支 hook 共用
  `pii_patterns.py` 的規則與遮罩邏輯（與 `harness` 逐字元相同），偵測種類、
  判斷方式與遮罩範例見 [`harness/README.md`「個資防護機制」](../harness/README.md#個資防護機制如何攔截如何去識別化)。
- `CLAUDE.md`：載入上述規則的專案入口。

## 關卡順序

1. 唯讀工具與安全的唯讀 Bash 可用於蒐集資訊。
2. Claude 依核准模式建立 `.claude/plan/decomposition.md`；`strict`／`standard` 計畫
   必須列出 `## 允許修改範圍`，`light` 只要求基本拆解。
3. `standard`／`light` 在計畫通過關卡後即可施作；`strict` 必須等待人類審查，
   由人類在自己的終端執行閘門顯示的
   `approve_plan.py --project-dir "<專案根目錄>"` 指令（Windows 環境無 `python3` 時改用 `python`）。
4. `strict` 核准紀錄只在 60 分鐘內有效，且 SHA-256 必須符合目前拆解文件；
   檔案工具在 `strict`／`standard` 下不得修改允許範圍外路徑。
5. 憑證與危險命令 hooks 獨立於計畫與人工核准關卡，三種核准模式都不豁免。

## 分級模式

人類可在 `.claude/orchestration-policy.md` 設定「核准模式」，依專案風險選擇：

| 模式 | 行為 | 適用情境 |
|---|---|---|
| `strict`（預設） | 拆解 ＋ 允許修改範圍 ＋ 綁定 SHA-256 的人類核准（60 分鐘 TTL） | 生產系統、個資、orchestration 調度 |
| `standard` | 拆解 ＋ 允許修改範圍，免人類核准 | 需要檔案邊界的一般開發 |
| `light` | 基本拆解，免人類核准 | 低風險且不需要授權控制的工作 |

`light` 只檢查「拆解文件是否存在且含必要標記」，**不解析也不強制 `## 允許修改範圍`**：
選用 `light` 等同放棄檔案範圍管制，只保留「有拆解才能動」這一層流程紀律，故僅適用於
低風險且不需授權控制的工作。需要檔案邊界請改用 `standard`，需要人類核准請用 `strict`。

`## 允許修改範圍` 的每個路徑可以在反引號外加入同行說明，例如
``- `src/app.py` — 主程式``。有同行說明時必須以反引號包住路徑；未使用
反引號的清單項會將整行視為路徑，以保留既有用法。

三種核准模式下憑證與危險命令 hook 都獨立生效。核准模式只由人類設定，模型不得修改政策檔或
建議降級；欄位缺少或無法辨識時一律視為 `strict`。具體 hook 覆蓋邊界見「安全設計」。
`strict` 模式拒絕一般 Bash；只有唯讀命令與人類 policy allowlist 的測試／建置入口
可進入計畫／核准流程。Allowlist 入口仍可能執行專案程式，permissions 與 sandbox
才是真正邊界。

政策檔的 `## 計畫前可載入技能 Allowlist` 讓人類指定可在拆解前載入的其他技能（範本預設
列入 `claude-security:claude-security`、`claude:security` 與 `codex:security`）。名稱須與 `Skill` 呼叫完全一致，任一項格式不合格
時整份清單失效；區段不存在時視為空清單。列入只解除「載入技能」，技能內的 Bash、寫入、
代理派工與工作流程仍受計畫、核准與 strict allowlist 管制，因此 strict 模式下要完整執行
這類技能，仍需另行撰寫計畫並取得核准。

`## 受信任外掛流程 Allowlist` 預設關閉。人類列入 `claude-security:scan` 後，閘門會放行 Claude
Security 完整掃描的固定命令，逐一檢查腳本位置、參數與報告目錄；計畫、允許修改範圍與 `strict`
人工核准照舊。腳本啟動後的行為不受閘門檢查，只在信任已安裝的外掛版本時開啟。命令清單與
步驟見專案根目錄的 `CLI_REFERENCE.md`。

人類在 allowlist 加入 `git add`／`git commit` 後，strict 模式另套用 git 專屬規則，
且仍須通過拆解與 60 分鐘人工核准：

- `git add` 只接受 `--` 與允許修改範圍內的相對路徑；範圍內位於 `.claude/` 底下的檔案
  可以加入，但 `-A`、`--all`、`-u`、`-f` 等選項、`.`、上層目錄、pathspec magic（`:` 開頭）
  與絕對路徑一律拒絕。
- `git commit` 只接受 `-m <訊息>`、`--message <訊息>` 或 `--message=<訊息>`，且至少一個；
  `--amend`、`--no-verify`、`-a`、指定路徑等其他參數一律拒絕。訊息不得含換行或
  `` ` ``、`>` 等 shell 結構，多段訊息請用多個 `-m`。
- `git push` 與建立 PR 屬對外動作，不建議加入 allowlist。

## 安裝

將本目錄的 `.claude/`、`CLAUDE.md` 與 `ORCHESTRATOR.md` 複製或合併到目標專案。
若目標已有同名檔案，必須手動合併，不要直接覆蓋。執行 hooks 需要 Python 3.9+。

```bash
cp -r integrated-harness/.claude your-project/
cp integrated-harness/CLAUDE.md your-project/     # 若已有，改為合併
chmod +x your-project/.claude/hooks/*.py
cp your-project/.claude/plan/decomposition.template.md \
   your-project/.claude/plan/decomposition.md
```

建議將本機狀態加入 `.gitignore`：

```text
.claude/.plan_approved
.claude/plan/decomposition.md
```

在 Claude Code 使用 `/hooks` 確認三支 PreToolUse hook 已載入。

## 解除安裝

先關閉 Claude Code，從 `.claude/settings.json` 移除本方案加入的 `guard.py`、
`block_pii_prompt.py` 與 `inject_protocol.py` hook command。只刪除確認由本方案複製、且
未自行修改的 `.claude/hooks/` 內 guard、plan、PII、憑證、危險命令、核准與協定 hook，
以及 `.claude/reasoning-protocol*.md`、`.claude/orchestration-policy.md`、
`.claude/plan/decomposition.template.md`、`CLAUDE.md` 與 `ORCHESTRATOR.md`。

不得直接刪除整個 `.claude/`、共用 `settings.json`、`.claude/.plan_approved` 或已填寫的
`.claude/plan/decomposition.md`。若政策、設定或文件已由專案維護者修改／合併，應保留檔案
並只移除本方案段落。重新開啟 Claude Code 後，以 `/hooks` 確認相關 hook 已不再載入。

## 安全設計

- 所有 deny 均使用結構化 `hookSpecificOutput.permissionDecision` 回覆。
- `plan_gate.py` 會比對目前支援檔案工具的核准紀錄與政策檔路徑並拒絕修改；
  Bash 命令直接出現 `.plan_approved`，或非唯讀 Bash 直接出現 `.claude` 時會攔截。
- Claude `PowerShell` 工具一律由 `block_dangerous_commands.py` 拒絕（含已核准與排程任務），
  因為紅線、核准紀錄與 strict allowlist 檢查只涵蓋 Bash；命令須改走 Bash 工具。
- 未知或新增工具不會自動受到同等保護；必須另行檢查 matcher、tool input／path schema、
  permissions 與 hook 支援。
- 唯讀 Bash 以 shell token 與 allowlist 判斷，不使用模糊的字串前綴。
- 修改已核准的拆解文件會使原核准失效。

安全 hooks 會攔截已知高風險命令與明顯硬編碼憑證，屬於縱深防禦。未命中不代表
操作已獲授權，也不能取代 Claude Code permissions、sandbox、Secret Manager、SAST、
CI secret scanner 與人工審查。

## 單位與技術堆疊

單位情境、技術堆疊與版本邊界集中設定於 `.claude/orchestration-policy.md`；
`ORCHESTRATOR.md` 只保留通用的專案與版本邊界。

## 需要你補充的設定

`.claude/orchestration-policy.md` 內標示 `<由人類設定>` 的欄位必須由人類填寫，
安裝後、正式啟用 `strict`／`standard` 模式前請逐一確認：

| 章節 | 欄位 | 用途 |
| --- | --- | --- |
| 核准模式 | 核准模式（`strict`／`standard`／`light`） | 決定是否需要人工核准與拆解嚴謹度 |
| 單位與技術堆疊 | 單位情境、後端、前端、資料庫、基礎設施與交付、安全與品質 | 讓 orchestrator 判斷風險等級與派工邊界；基礎設施與安全欄位刻意避免寫出具體廠商或產品名稱，僅需描述類型 |
| 單位與技術堆疊 | 允許的目標框架版本、升級規則 | 界定「屬於既有計畫」與「需另行核准」的框架異動範圍 |
| 模型與代理限制 | 禁止使用的模型／供應商、資料落地或區域限制 | 一般路由交由平台；只保留人類必須指定的限制 |
| 成本門檻 | 單一任務最高模型成本、最長執行時間、可自主使用的付費外部資源 | 留空視為「一律詢問」；設定門檻可讓 orchestrator 在範圍內自主決定 |
| 環境授權 | 可自主操作的開發／測試環境、永遠必須詢問的正式環境 | 明確劃出施作自主權邊界，避免誤觸生產環境 |

未填寫的欄位一律視為「留空即詢問」的保守預設，不會自動放寬權限。

## 測試

```bash
bash tests/smoke_test.sh
bash tests/orchestration_test.sh
```
