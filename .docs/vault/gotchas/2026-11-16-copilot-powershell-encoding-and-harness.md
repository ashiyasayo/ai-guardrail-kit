# Copilot 啟動器編碼與新版 harness 契約

日期：2026-11-16

## Windows 隔離測試

Windows PowerShell 5.1.26100.9818、系統預設編碼 CP950；以合成事件透過設定檔同型
`powershell -NoProfile -ExecutionPolicy Bypass -Command` 呼叫儲存庫的兩個啟動器：

- `decomposition-gate` 回傳巢狀 deny，但原因是 `CopyTo` 的 destination 為 null，
  並非預期的 `Plan gate`。PowerShell `Parser.ParseFile` 未辨識 `$memory` 的賦值；
  同一檔案明確以 UTF-8 讀取後交給 `Parser.ParseInput` 則能辨識該賦值。
- `sensitive-data-guard` 發生 PowerShell 解析錯誤、非零結束，沒有 JSON 輸出。
- 以 UTF-8 讀入原始內容並在記憶體中執行的診斷對照，舊格式事件能到達預期的
  計畫檢查與合成提示詞個資檢查。這是診斷對照，不是對實際檔案的修復或 VS Code
  端對端驗證。

兩份啟動器皆為未帶 BOM 的 UTF-8；不得只用 Python smoke test 推論 Windows 啟動器
正常。失敗訊息必須比對原因，避免把啟動器錯誤誤判為正確攔截。

### 補充陷阱：Windows CP65001（`chcp 65001`）下 `.NET Process.StandardInput` 前置 BOM

在 GitHub Actions `windows-latest`（主控台代碼頁 65001 / UTF-8）實測發現，即使 `launch.ps1`
以 `[Console]::OpenStandardInput()` 讀取原始位元組，若未先設定無 BOM 的
`[Console]::InputEncoding`，.NET Framework 4.8 `Process::Start($psi)` 在建立
`StandardInput` StreamWriter 時會繼承帶 BOM 的 `UTF8Encoding`，導致子程序
`stdin.buffer` 開頭多出 `\xef\xbb\xbf`，進而讓 Python `json.loads()` 失敗並回傳
`Invalid Copilot hook input (PreToolUse)`。在 `launch.ps1` 開頭加上
`try { [Console]::InputEncoding = New-Object System.Text.UTF8Encoding($false) } catch {}`
可消除前置 BOM。

## 新版 Copilot harness

[VS Code 文件](https://code.visualstudio.com/docs/agent-customization/hooks)區分舊 Local
與新版 Copilot harness；[GitHub hooks reference](https://docs.github.com/en/copilot/reference/hooks-reference)
的 PascalCase `PreToolUse` 範例不包含現有 `load_event` 要求的 `tool_use_id` 與
`transcript_path`，且工具名稱及決策輸出契約不同。隔離事件測試顯示缺少這兩欄時現有
程式輸出 `Invalid Copilot hook input`；補回舊欄位但工具名為 `Write` 時，拆解
程式沒有決策。這些是直接呼叫程式的結果，不代表新版 VS Code 已載入或採納輸出。

官方文件亦指出命令式 `userPromptSubmitted`／`UserPromptSubmit` hook 的輸出被忽略；
提示詞阻擋不可宣稱在新版 Copilot harness 生效。工具呼叫錯誤、非 JSON 與逾時的實際
行為須依 harness 分開驗證，不得把舊 Local 紀錄套用到新版 Copilot。

本次未操作其他使用者既有的 VS Code 視窗，未完成兩種 harness 的 VS Code 端對端、
逾時及 macOS／Linux 實機測試。
