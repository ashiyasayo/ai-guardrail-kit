# MCP 工具權限與防護範圍

同一個操作可能走不同入口。例如在 Codex 執行 `gh pr view` 會進入本套件的終端機
檢查，直接呼叫 GitHub MCP 的查詢工具則不會。即使啟用 strict，也要另外確認
宿主與服務端授予的權限。

## 各平台的檢查位置

| 平台 | 本套件處理的範圍 | 使用者還要確認的事項 |
| --- | --- | --- |
| Codex | 工具事件比對 `Bash`、`exec_command`、`apply_patch`，不攔截直接 MCP 呼叫 | 在目標用戶端確認可用工具與核准方式，並查看服務端授權 |
| Claude Code | integrated-harness 可依完整 MCP 工具名稱設定計畫前例外 | 先審查工具行為，再決定是否加入[計畫前白名單](CLI_REFERENCE.md)。此例外只影響計畫要求 |
| Antigravity | integrated-harness 檢查已辨識的 `call_mcp_tool` 編輯、命令與受保護路徑，並列舉部分唯讀工具 | 逐項核對實際派送的工具名稱與參數，不推定其他工具受到相同檢查 |
| Copilot | 現有模式未提供通用 MCP 授權政策 | 分別檢查 VS Code 或 CLI 的工具設定與伺服器信任狀態 |

## Codex CLI 設定範例

先確認使用中的伺服器名稱與實際工具清單。下例僅示意已設定的伺服器，請將欄位合併至
既有設定節，不要覆寫原有連線設定或重複宣告同一節。

```toml
[mcp_servers.example]
enabled_tools = ["read", "search"]
default_tools_approval_mode = "prompt"
```

白名單可限制可用工具。若另設 `disabled_tools`，停用清單會在白名單後套用。
請檢查有無個別工具的核准覆寫。工具名稱與唯讀標記都不足以保證資料不會外傳。
此範例僅針對支援這些欄位的 [Codex MCP 伺服器設定](https://developers.openai.com/codex/mcp)，
不推定其他連接器也讀取這份設定。

Claude Code 的[原生權限規則](https://code.claude.com/docs/en/permissions)與本套件的
計畫前例外分開管理。在 VS Code 啟用伺服器前，依[官方指引](https://code.visualstudio.com/docs/agent-customization/mcp-servers)
核對發行者、啟動命令或連線端點與要求的存取範圍。

## 如何確認權限

1. 優先使用只讀或限定資源的帳號。只授予必要的 OAuth 範圍，金鑰交由宿主的秘密管理機制保存。
2. 使用測試帳號與不含個資的測試資料。開啟新對話，確認允許的查詢可用，未允許的工具不在清單內或遭拒絕。
3. 寄信、發布、合併或刪除等操作應要求人工確認。用隔離環境中的無害操作測試取消核准，確認沒有產生副作用。無法驗證時，先停用該工具或撤銷寫入權限。
4. 更換伺服器版本、工具或授權後重新檢查。確認權限過大時，先在服務端撤銷不必要的授權。

`verify --diagnose` 只報告本套件的本機設定。它不讀取 MCP 憑證、不測試外部服務，
也無法證明特定用戶端已信任或執行 Hook。
