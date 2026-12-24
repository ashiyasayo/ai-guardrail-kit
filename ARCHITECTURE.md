# Architecture

## 模式邊界

| 模式 | 流程拆解 | 敏感資料 | 危險命令 | 人類核准 | 治理政策 |
| --- | --- | --- | --- | --- | --- |
| `decomposition-gate` | 有 | 無 | 無 | 無 | 無 |
| `sensitive-data-guard` | 無 | 有 | 無 | 無 | 無 |
| `harness` | 無 | 有 | 有 | 有 | 無 |
| `integrated-harness` | 有 | 有 | 有 | 有 | 精簡治理政策 |

四種模式是互斥的產品邊界，不是可任意疊加的 feature flags。Claude selector 會管理
其平台的模式安裝；Codex selector 只釘住每專案 runtime，不 add/remove mode plugin。
Copilot 提供 copy-in 與 marketplace，但無 selector，互斥性由安裝者負責：兩個模式都
註冊 `PreToolUse`；copy-in 共用檔名，同時複製進 `.github/hooks/` 會衝突，marketplace
也不可與另一模式或 copy-in 副本同時啟用。

Claude `decomposition-gate` 的 copy-in 與 marketplace 發佈皆由 SessionStart 載入
同一份風險分級協定；同步測試守護主協定、subagent 協定及注入 hook。Codex
`integrated-harness` 則由 plugin skill 提供對等的執行行為校準。

Claude selector／verifier 支援 `project`、`local`、`user` 三種 scope；其中
`user` 會讓 plugin 對該使用者的所有 Claude Code 專案生效。若改用 Claude
原生 CLI 從遠端 marketplace 安裝 user scope，則不經本專案的 package
validation、互斥及 rollback 邊界。

Codex CLI 的 plugin 安裝狀態是使用者層級，但本專案只安裝
`ai-guardrail-loader@ai-guardrail-kit`。selector 檔分別是
`<project>/.codex/guardrail/runtime.json`、`runtime.local.json` 與
`$CODEX_HOME/guardrail/default-runtime.json`，precedence 為
local > project > user。loader 從 event cwd 找 root，離線解析完整 cache identity，
再以固定 Python argv 執行 verified entrypoint。遠端 loader bootstrap 完成後，模式切換
實際使用 `$CODEX_HOME/guardrail/bin/select-codex-mode` 與
`$CODEX_HOME/guardrail/bin/verify-codex-mode`；`./scripts/...` 僅是 checkout 的等效
development 入口。CLI 的 `[project-dir]` 是可選 positional 參數，預設為目前目錄；`user`
selector 將設定寫入全域 fallback，因此不需要專案路徑，`project`／`local` 才以該參數
指定 selector 的目標專案。global integrated-harness installer 只是 user fallback 相容
wrapper。

## Codex runtime manager data flow

`codex-runtime-manager` 將 `resolve`、`prepare`、`commit`、`verify` 與 `dispatch` 收在
單一深 module。正式 HTTPS runtime 只接受由使用者從官方 Release 取得並明確提供的 40 位
immutable commit。manifest v2 只保存官方 repository 與固定相對 archive path；manager
以外部 commit 推導 canonical archive URL，避免 manifest 自報其所在 commit 的自我參照；
branch、tag 與可變 ref 不屬於遠端信任根。HTTPS adapter 另限制 redirect hop、timeout 與下載大小；
archive 先驗 SHA-256，再拒絕 traversal、drive/UNC、symlink、hardlink、device、FIFO、
duplicate normalized path 與解壓炸彈。cache metadata 同時保存 selector identity 與
每個 payload file digest，hook 每次重新驗證 metadata、完整 payload、entrypoint regular
file 及 containment。

全域 hooks 只指向 `$CODEX_HOME/guardrail/loader/loader.py`，以 slot 保留
decomposition／plan／security／PII／SessionStart 的順序與獨立決策；子程序固定
`[python, "--", verified_entrypoint]`、`shell=False`，不傳下載憑證且不在 hook 熱路徑連網。
selector commit 同步維護 `$CODEX_HOME/guardrail/selector-index.json`，讓低頻 prune
能在刪除前重建引用集合；prune 預設 dry-run，只有明確 `--apply` 才刪除已重新驗證、
超過 grace period 且未被 selector 引用的 digest cache。

## Codex hook 協定與授權邊界

`shared/codex/hook_protocol.py` 將舊工具別名正規化為官方 Bash／command 格式，
拒絕衝突欄位。PII updatedInput 同樣使用 command。未支援的 ask 不再作為核准機制。
`shared/codex/approval.py` 由人類管理入口建立短效操作憑證，綁定專案、cwd、模式、
輸入、計畫與政策雜湊；hook 原子取得消耗權後一次性刪除憑證。核准庫位於
`$CODEX_HOME/guardrail/approvals/`，須在工作區外，且不得授予模型寫入權限。
若 hook 執行環境無法消耗憑證，一律 deny，不降級成 allow 或未支援的 ask。

計畫草稿、政策、selector 與緊急停用檔統一位於 `.codex/guardrail/`。只有
`.codex/guardrail/plan/decomposition.md` 具有模型可寫的窄化例外；政策、selector、
核准資料與緊急停用檔仍受保護。
三種模式都允許只修改草稿的 patch；strict 的內容變更會使既有核准不匹配，standard
仍強制允許修改範圍但免人工核准，light 則只要求基本拆解、不提供範圍授權控制。loader 傳遞已解析 project root，
讓子目錄 session 仍檢查同一專案計畫。

本機 verify 僅證明 selector/cache；`--diagnose` 另驗接線與有效選擇，明列宿主 trust、
feature 及實際 sandbox 執行仍未驗證。完整影響矩陣見
[Codex hook 相容性](docs/codex-hook-compatibility.md)。

## 多版本一致性架構

每次功能變更都必須以「平台 × 模式 × 發佈型態」盤點影響範圍；根目錄
`AGENTS.md` 定義代理的施作與交付義務，本節記錄各版本的結構關係，CI 測試負責
確定性阻止副本漂移。檔案名稱或實作語言不同不代表行為契約不同。

| 平台 | 模式 | 發佈型態 | 主要來源或入口 | 一致性保障 |
| --- | --- | --- | --- | --- |
| Claude | `decomposition-gate` | copy-in、marketplace | `decomposition-gate/.claude/`、`claude/plugins/decomposition-gate/` | 協定與注入 hook 逐位元組比對、marketplace 結構測試、smoke test |
| Claude | `sensitive-data-guard` | marketplace | `shared/core/`、`shared/claude/`、`claude/plugins/sensitive-data-guard/` | core/shared 同步檢查及 PII/憑證行為測試 |
| Claude | `harness` | copy-in、marketplace | `shared/core/`、`shared/claude/`、`harness/.claude/`、`claude/plugins/harness/` | core/shared 同步、copy-in parity 及 hook 行為測試 |
| Claude | `integrated-harness` | copy-in、marketplace | `shared/core/`、`shared/claude/`、`shared/skills/`、`integrated-harness/`、`claude/plugins/integrated-harness/` | core/shared 與技能同步、copy-in parity、orchestration 與 hook 行為測試 |
| Claude | 四種模式 | marketplace／selector（project、local、user） | `shared/core/`、`shared/claude/`、`claude/plugins/`、`scripts/claude-mode-lib.sh` | core/shared 同步、marketplace、三 scope mode switch 及 guardrail 測試 |
| Claude | 四種模式 | native user fallback | Claude 原生 `plugin install --scope user`；不經 repository selector | marketplace 文件與 CLI 操作契約測試 |
| Codex | 四種模式 | runtime archive／selector（project、local、user） | `shared/core/`、`shared/codex/`、`codex/plugins/`、`scripts/codex-runtime-manager.py` | core/shared 同步、manifest/archive/cache、A/B scope、offline、rollback 測試 |
| Codex | loader | marketplace／global install | `shared/skills/`、`codex/plugins/ai-guardrail-loader/`、`$CODEX_HOME/guardrail/` | 共用技能同步、loader bootstrap、hook slot、plugin-id 與 rollback 測試 |
| Codex | `integrated-harness` | global compatibility wrapper | `scripts/install-codex-global-integrated-harness`、user selector | policy 不覆寫、legacy marker 遷移測試 |
| Copilot | `decomposition-gate` | copy-in、marketplace | `shared/copilot/`、`copilot/plugins/decomposition-gate/` | shared 同步、模式及 marketplace 轉接測試；實機限制另見下文 |
| Copilot | `sensitive-data-guard` | copy-in、marketplace | `shared/core/`、`shared/copilot/`、`copilot/plugins/sensitive-data-guard/` | core/shared 同步、四平台 PII 與憑證行為、模式及 marketplace 轉接測試 |
| Antigravity | 四種模式 | 原生 plugin／selector（project、user） | `shared/core/`、`shared/antigravity/`、`shared/skills/`、`antigravity/plugins/`、`scripts/antigravity-mode-lib.sh` | core/shared 同步、技能同步、四平台 PII 一致性、實機契約對應 guardrail 與兩 scope mode switch 測試、`agy plugin validate --strict` |
| Antigravity | 四種模式 | 免 clone 原生遠端安裝（user） | `agy plugin install https://github.com/ashiyasayo/ai-guardrail-kit/tree/<ref>/antigravity/plugins/<mode>`；不經 repository selector | 套件自包含檢查、Git `100755` 權限位、`agy plugin validate --strict` 與文件契約測試 |

若某次變更對矩陣中的版本不適用，交付說明必須列出該版本及原因。已有 `shared/`
單一事實來源的功能一律先改來源再同步；無法共用檔案者以共同測試語料驗證行為，
不得依靠人工記憶維持一致。

根層 `tests/run_all.sh` 預設執行快速 `smoke` profile，保留共享同步、marketplace、
guardrail 及 global install 等日常回歸；Claude 與 Codex 的完整模式切換測試改由
`AGK_TEST_PROFILE=full` 手動執行，或由 CI 的排程／手動 workflow 執行。這是測試執行
策略的分層，不代表矩陣中的模式或發佈型態被移除。

`integrated-harness` 的 `ORCHESTRATOR.md` 不負責教導一般任務分解、模型路由或
代理調度；這些工作交由平台與模型。文件只保留人類授權、外部副作用、修改範圍、
驗收證據、成本與失敗揭露。`harness/fable-orchestrator-prompt.md` 是 deprecated
相容資產，不再是產品功能或建議工作流程。

Claude `integrated-harness` 的執行行為校準位於 `reasoning-protocol.md` 與
`reasoning-protocol-subagent.md`；SessionStart hook 只注入前者，後者在 copy-in 版由
`CLAUDE.md` 指向，marketplace 版由 `SubagentStart` hook（`inject_subagent_protocol.py`）
在子代理啟動時注入，copy-in 版不註冊此事件以免重複載入。`ORCHESTRATOR.md` 在 copy-in 版由 `CLAUDE.md` 以 `@` 匯入，
marketplace 版沒有 `CLAUDE.md`，改由同一個 SessionStart hook 在設定了
`CLAUDE_PLUGIN_ROOT` 時注入，避免 copy-in 重複載入。協定依工作風險控制
播報、對抗式審查、信心標示、驗證深度及 subagent 委派；治理授權仍只由
`ORCHESTRATOR.md`、政策檔與確定性 hooks 決定。copy-in 與 marketplace 版本的兩份
協定必須逐字節一致。

`brainstorming`、`systematic-debugging`、`subagent-driven-development`、
`requesting-code-review` 與 `test-driven-development` 的唯一審核來源位於 `shared/skills/`。
Claude copy-in、Claude marketplace 與 Codex loader 保留實體副本，以
`scripts/sync-shared-skills` 產生並由同步測試逐位元組守護。Codex runtime
archive 只承載 mode hooks；技能由唯一可安裝的 loader plugin 提供，因此不重複塞入
runtime archive。Copilot marketplace 雖支援 skills，本專案目前尚未將這五個技能移植至
Copilot，故不隨其兩種模式發佈。

風險分級路由屬執行方法，放在技能 description、Claude reasoning protocol 與 Codex
skill 指引；`orchestration-policy.md` 仍只承載人類設定的授權、成本及環境邊界，避免
把可更新的工作方法誤變成專案治理設定。

例外是「計畫前可載入技能 Allowlist」：放行非隨附技能在拆解前載入，屬於授權邊界，
因此由人類在政策檔維護，而不是寫死在 `plan_gate.py`。閘門以完整名稱精確比對，
任一項不合格時整份失效；清單只影響 `Skill` 工具。政策檔查找順序為專案 → 個人層級 →
hook 上一層目錄的內附範本：plugin 版即 plugin 內附範本，copy-in 版即專案政策檔本身，
因此兩份 `plan_gate.py` 共用同一段程式碼。內附範本也列入政策檔保護集合，避免模型在
缺檔時改寫範本來放寬模式。

「計畫前可用唯讀 MCP 工具 Allowlist」沿用同一設計：MCP 工具名稱由第三方伺服器自訂，
唯讀與否只能由人類判斷，因此不在 `PRE_PLAN_SAFE_TOOLS` 寫死任何伺服器名稱，也不接受
萬用字元（`get_*` 前綴不保證唯讀）。格式限制為完整 `mcp__<server>__<tool>`，使內建工具
（`Write`、`Bash`）無法藉此清單放行。此清單只存在於 Claude。本套件的 Codex PreToolUse
只比對 `Bash`、`exec_command` 與 `apply_patch`。診斷依有效 runtime 的入口列出設定範圍，
不探測外部服務。Antigravity 以 `PRE_PLAN_SAFE_TOOLS` 精確列出隨附的唯讀工具；Copilot
沒有 integrated-harness。

「受信任外掛流程 Allowlist」由人類決定是否開啟，命令格式則寫在 `plan_gate.py`：這些命令會
執行 `~/.claude` 底下的腳本，若讓政策檔自訂前綴，任何附加參數都會一併放行。相符時只略過
`.claude` 路徑段與 strict allowlist 兩項檢查，之後仍進入計畫、範圍與核准流程。此清單只存在於
Claude `integrated-harness`：Claude `harness` 沒有 `.claude` 路徑段規則，Claude Security 也不是
Codex、Copilot 或 Antigravity 的外掛。

`## 允許修改範圍` 解析以任何 Markdown 標題作為段落結束（`MARKDOWN_HEADING_PATTERN`），
而非只認 `## `：範圍是放行清單，遇到子標題提前結束只會讓範圍更小，不會因格式而整份
失效或意外擴大。Claude 兩份與 Antigravity 的 `parse_scopes()` 採相同規則。

`subagent-driven-development` 只有在三個以上外部依賴、核心金流、權限架構或相當風險
的資料庫遷移／跨模組重構符合隔離委派閘門時，才會自動
銜接 `requesting-code-review`。Spec Compliance 與 Code Quality 由兩個 fresh-context
reviewer 依序執行，避免實作者的歷史與結論污染審查；Critical／Major finding 在技能
工作流中阻塞完成，但不宣稱為 hook 強制的確定性安全關卡。每階段最多兩輪以限制 Token
與代理數量，子代理不得再派發孫代理。一般任務不會因
安裝技能而自動派發子代理。

## sensitive-data-guard 資料流

Claude 的 `PreToolUse` dispatcher 先執行秘密檢查，再執行個資遮罩；
`UserPromptSubmit` 負責在提示送模前攔截個資。Codex 將秘密檢查與個資檢查
註冊為 hooks：`exec_command`／`apply_patch` 先做秘密檢查，`apply_patch`
另做個資遮罩，`UserPromptSubmit` 則攔截提示詞個資。

Copilot 的 `PreToolUse` 設計上依序執行秘密檢查與個資檢查，任一命中即 deny；
`UserPromptSubmit` 程式只檢查個資，但提示阻擋尚未實機驗證，且新版 Copilot harness
不採用命令式提示 hook 的輸出。**Copilot 的個資採 deny 而非遮罩改寫**——遮罩依賴的
`updatedInput` 在 VS Code 上未經實機驗證，失效時會退化成「allow 未遮罩的原始內容」，
屬安全控制無聲失效；deny 沒有這種失敗模式。Copilot 另以遞迴掃描整個 `tool_input`
取代欄位名對應，並將 `run_in_terminal` 納入個資涵蓋範圍（Claude 版的遮罩刻意排除
Bash，因改寫指令字串會破壞語法；deny 無此問題）。這三項為刻意的平台差異，
記錄於 `.docs/vault/decisions/2026-07-31-copilot-sensitive-data-guard.md`。

Codex 計畫閘門依事件的 shell 欄位選擇 PowerShell 規則，Windows 未指定時預設 PowerShell。
別名以固定表對應，hook 無法查證執行階段的別名、函式覆寫或檢查後的路徑變動。
執行環境須使用可信任的 shell 設定，唯讀分類不取代 sandbox 或機密資料檢查。

規則引擎（PII 偵測與遮罩、硬編碼憑證偵測、危險指令檢查、唯讀終端檢索判定）只使用 Python 3.9+ 標準函式庫，
以 **`shared/core/` 為唯一平台無關核心**（`pii_patterns.py`、`secret_rules.py`、
`dangerous_command_rules.py`、`readonly_bash_rules.py`），並透過兩階段同步鏈確保各發佈包獨立可攜：
`scripts/sync-core-rules` 先從 `shared/core/` 同步至 `shared/{claude,codex,copilot,antigravity}/`，
再由各平台的 `scripts/sync-*-hook-copies`（已整合於 `scripts/sync-all`）同步至發佈 plugin
與 copy-in 目錄；各平台只保留薄協定轉接層負責工具欄位萃取與輸出格式。
`tests/core_rules_sync_test.sh` 與 `tests/pii_cross_platform_parity_test.sh` 守護核心與四平台
規則一致性。平台 hook 協定不同，但敏感資料與危險指令規則保持對等；
Copilot 產品邊界另有上述刻意差異，Antigravity 則透過 `PreInvocation`（`terminationBehavior: "terminate"`）
於送模前阻擋提示個資，並透過 `PreToolUse` 的 `overwrite` 欄位對寫入工具去識別化後放行。

## 安全邊界

此模式是送模／寫入前的規則式防線，不是完整 DLP、惡意軟體掃描器或附件
OCR 引擎。二進位附件與影像內容的抽取、OCR、檔案型別驗證及隔離，仍屬後續
`scan-and-redact` 附件掃描層的範圍。

## 版號載體的不對稱

各平台的 plugin 格式不同，能承載版號的欄位也不同：

| 平台 | 版號載體 |
| --- | --- |
| Claude Code | `claude/plugins/<mode>/.claude-plugin/plugin.json` 的 `version`（平台介面欄位） |
| Codex | 無（plugin 目錄僅 `hooks/`、`skills/` 等內容） |
| Antigravity | `antigravity/plugins/<mode>/plugin.json` 的 `version`（平台介面欄位） |
| GitHub Copilot | marketplace plugin 的 `version` 為選填；本專案未使用，copy-in hook 設定無版號 |

因此發布座標統一為 **repo 的 Git tag**，而非 per-plugin 版號；本專案刻意不為
Codex／Copilot 另建版號檔案，以免產生無平台讀取、無機制同步的第二套真相來源。
語意與發版流程見 [`VERSIONING.md`](VERSIONING.md)。

## GitHub Copilot (VS Code) 平台移植（Preview，部分）

第三平台目前移植兩個模式：`decomposition-gate` 與 `sensitive-data-guard`，
分別位於 `copilot/plugins/` 下同名目錄；與 Claude／Codex 共用同一套思考協定與
偵測規則，平台接線不同，`sensitive-data-guard` 另有三項刻意的產品行為差異
（見上方「sensitive-data-guard 資料流」）。

**目前不宜依賴 Copilot hook 作為防護**：Windows 啟動器編碼已修復並通過隔離測試，
但 marketplace 的新版 Copilot harness 尚未完成 VS Code 端對端與各平台實機驗證；
舊版 Local harness 與新版 Copilot harness 的錯誤處理不可互相推論。

Marketplace 目錄 `.github/plugin/marketplace.json` 與 Claude／Codex 目錄分離，兩個
Agent Plugins 1.0 plugin 使用 `com.github.copilot/hooks/hooks.json`。共用的
`shared/copilot/marketplace_hook.py` 呼叫相同模式邏輯，將舊版巢狀決策轉成新版
`permissionDecision`；錯誤以非零狀態交由新版 command hook 處理。新版 timeout 仍可能
fail-open。Marketplace 僅註冊 `PreToolUse`，不宣稱能阻擋提示詞。

- **執行模型**：copy-in 的 VS Code Agent hooks 經 `launch.ps1`／`launch.sh` 呼叫 Python；
  `sensitive-data-guard` 另註冊未驗證的 `UserPromptSubmit`。Marketplace 經轉接器呼叫相同
  Python 邏輯，僅註冊 `PreToolUse`。copy-in 將 `hooks/` 整包複製到 `.github/hooks/`。
- **共用來源**：`hook_protocol.py` 與 `pii_patterns.py` 以 `shared/copilot/` 為唯一
  審核來源，由 `scripts/sync-copilot-hook-copies` 同步。**啟動器刻意不共用**：
  Windows 啟動器是 Copilot 移植風險最高的產物，且兩模式互斥安裝、永不共存，
  跨模式分歧沒有執行期交互風險；`sensitive-data-guard` 的啟動器為參數化版本
  （兩個進入點、錯誤路徑的 `hookEventName` 依事件而異）。
- **管制向量**：`create_file`、`multi_replace_string_in_file`、`Write`、`Edit`、
  `MultiEdit`（依本質），以及 `run_in_terminal`／`Bash`（**整體 gate**——shell 語法無法證明無寫入，比照 Codex `exec_command`；
  spike 證明對抗性 agent 會用終端機繞過寫入意圖正則）。唯讀與未知工具放行。
- **拆解產出物**：`.github/guardrail/plan/decomposition.md`；逃生口 `.gate_disabled` 同目錄。
- **平台約束（Phase 0 spike 實證）**：設定用 `.github/hooks/*.json` 扁平格式 + 分平台鍵 +
  **工作區相對路徑**（`${workspaceFolder}` 不可用，與 PowerShell `${var}` 語法衝突）；
  入站讀原始位元組解 UTF-8、出站 ASCII-safe JSON；**VS Code 對 hook 錯誤／非 JSON 輸出
  fail-open**，故啟動器對任何錯誤自印 deny。
- **fail-closed 的可恢復性邊界**：`sensitive-data-guard` 的 `UserPromptSubmit` 刻意只
  驗證最小欄位集（`hook_event_name`、`prompt`）。PreToolUse 擋一次工具呼叫是可恢復的；
  UserPromptSubmit 若因欄位驗證過嚴而擋掉所有提示，使用者連排除問題的提示都送不出去，
  屬不可恢復的鎖死。fail-closed 的代價必須可恢復。
- **狀態**：Windows 僅有 2026-07-24 舊環境實機紀錄，macOS／Linux 附帶未驗。
  `sensitive-data-guard` 的 `UserPromptSubmit` 阻擋輸出形狀尚未實機驗證，該道防線在
  驗證前不可宣稱有效；`send_to_terminal` 未納入涵蓋範圍。決策與踩坑見 `.docs/vault/`。

## Antigravity CLI (`agy`) 平台架構（測試版）

第四平台支援全部四種互斥模式（`decomposition-gate`、`sensitive-data-guard`、`harness`、
`integrated-harness`），位於 `antigravity/plugins/<mode>/`，共用來源集中於
`shared/antigravity/`（hook 與協定）及 `shared/skills/`（五個工作流技能）。
設計決策與 2026-12-12 macOS `agy 1.5.29` Phase 0 實機 Spike 證據記錄於
`.docs/vault/decisions/2026-12-12-antigravity-cli-support.md`。

- **原生 Plugin 佈局與 `.agents/` 隔離**：Antigravity 原生 plugin 須將 `plugin.json`
  （含 `version`）與 `hooks.json` 置於 plugin 根目錄。因本儲存庫根目錄的 `.agents/plugins/`
  已承載 Codex `marketplace.json`，Antigravity 原始套件置於 `antigravity/plugins/`，
  專案內護欄產物置於 `.antigravity/guardrail/`（拆解檔、核准紀錄與專案政策），
  個人政策 fallback 位於 `~/.gemini/guardrail/orchestration-policy.md`。
- **Fail-open 緩解與 ASCII-safe JSON**：Antigravity 對 user／workspace `hooks.json`
  的非零結束碼、找不到直譯器、非法 JSON 或未知欄位採 fail-open。所有事件統一由
  `hooks/launch.sh` 探測 Python 3.9+（支援 `AI_GUARDRAIL_PYTHON` 嚴格覆寫）並緩衝 stdout；
  若執行失敗或輸出為空，對 `PreToolUse` 一律輸出 `{"decision":"deny",...}` + `exit 0`
  （`PreInvocation`／`SessionStart` 則輸出 `{}` 避免無法恢復的提示鎖死）。**hook timeout
  仍屬宿主級 fail-open**。
- **事件與工具涵蓋**：
  - `PreToolUse`：`toolCall.{name, args}` 涵蓋 `write_file`、`edit_file`、`run_command`、
    `manage_task(send_input)`、`run_workflow`、`mcp_agy-fast_fast_apply_edits`、
    `mcp_agy-fast_fast_run_checks` 與 `call_mcp_tool`（及未列為唯讀的 `mcp_*`）。
    `exit_plan_mode` 亦經 `PreToolUse`，故將唯讀與規劃工具納入 `PRE_PLAN_SAFE_TOOLS`。
  - `PreInvocation`：於 `invocationNum == 0` 檢查 `lastUserInput`，命中個資即以
    `terminationBehavior: "terminate"` 與 `injectSteps.errorMessage` 於送模前中止。
  - `SessionStart`：以 `conversationId != rootConversationId` 區分主代理與子代理，分別注入
    主協定（`integrated-harness` 含 `ORCHESTRATOR.md`）或 `reasoning-protocol-subagent.md`。
- **已知平台邊界**：`hooks.json` 僅提供單一 `command` 欄位（Unix `sh -c`／Windows `cmd /c`），
  目前僅於 macOS 完成實機 Spike；Windows 環境尚未實機驗證。
- **遠端安裝與 Marketplace 邊界**：Antigravity 目前不支援自建第三方遠端 marketplace
  （無 `marketplace add` 指令，且 `@<marketplace>` 僅認得官方市集命名空間 `antigravity-plugins-official`
  與 `antigravity-plugins-partners`），故免 clone 遠端安裝採用原生 GitHub 子路徑 URL
  （支援 branch 或發布 tag 釘版，安裝至 `~/.gemini/config/plugins/<mode>`，僅 `user` scope
  且不經 selector 互斥／回滾）。各套件皆自包含且於 Git 保留 `hooks/launch.sh` 與進入點 `.py` 的
  `100755` 權限位；完整實測與決策記錄於
  `.docs/vault/decisions/2026-12-13-antigravity-remote-install.md`。
