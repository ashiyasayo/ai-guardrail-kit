# Copilot marketplace 與 copy-in 的隔離

日期：2026-12-13

Copilot 的兩種既有模式以 `.github/plugin/marketplace.json` 提供獨立 marketplace，
不改寫 `.claude-plugin/marketplace.json` 或 `.agents/plugins/marketplace.json`。
套件使用 Agent Plugins 1.0 的 `plugin.json` 與
`com.github.copilot/hooks/hooks.json`；版本仍以 repo tag 為準，不另設 plugin 版號。

Marketplace 呼叫 `shared/copilot/marketplace_hook.py` 同步出的副本，執行原本的
模式 hook 並把巢狀 PreToolUse 決策轉為新版 Copilot 的頂層決策。錯誤以非零狀態
回報，不輸出 allow；宿主 timeout 仍可能 fail-open。這維持 copy-in 與 marketplace
共用偵測規則，並以測試比較兩種入口的決策。因新版命令式提示 hook 不提供阻擋，
marketplace 不註冊 UserPromptSubmit；舊版 copy-in 的事件維持不變。

兩個 marketplace plugin 及 copy-in 仍為互斥模式，安裝者須自行避免同時啟用。
本決策不代表新版 Copilot 的 VS Code 端到端、Windows 或 Linux 已實機驗證。
CLI marketplace 註冊與安裝可在隔離家目錄驗證，但不能取代宿主實際 hook 測試。
