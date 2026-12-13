# Antigravity CLI (`agy`) 免 clone 遠端安裝與 Marketplace 邊界決策

日期：2026-12-13

一句話摘要：Antigravity CLI 目前不支援自建第三方遠端 marketplace，但原生支援以 GitHub 子路徑 URL（含 branch 與 release tag）免手動 `git clone` 直接安裝至使用者全域（`user` scope）；本專案因此文件化並驗證該路徑，同時不另造無平台支援的 Antigravity `marketplace.json`。

## 實機驗證證據（2026-12-13 macOS `agy 1.5.30`）

| 指令／情境 | 結果 | 結論 |
| --- | --- | --- |
| `agy plugin --help` / `agy help plugin` | ✅ | 無 `marketplace add` 子指令；僅有 `list`、`import`、`install`、`uninstall`、`enable`、`disable`、`validate`、`link` |
| `agy plugin install integrated-harness@ai-guardrail-kit` | ❌ `Error: unknown marketplace: ai-guardrail-kit` | `@<marketplace>` 僅接受 Google 官方託管命名空間（`antigravity-plugins-official`、`antigravity-plugins-partners`） |
| `agy plugin link ai-guardrail-kit integrated-harness` | ❌ `Error: unknown marketplace: ai-guardrail-kit` | 無法連結未登錄的自訂遠端 marketplace |
| `agy plugin validate .agents/plugins/marketplace.json --json` | ❌ 5 errors（`source has no url`） | 根目錄 `.agents/plugins/marketplace.json` 為 Codex 專屬格式，與 Antigravity marketplace schema 不同 |
| `agy plugin install https://github.com/ashiyasayo/ai-guardrail-kit/tree/main/antigravity/plugins/integrated-harness` | ✅ | 自動暫存抓取子目錄並安裝至 `~/.gemini/config/plugins/integrated-harness`（5 skills、1 hook）；測試後已清理 |
| `agy plugin validate https://github.com/ashiyasayo/ai-guardrail-kit/tree/v0.19.1/antigravity/plugins/integrated-harness --strict --json` | ✅ | 原生支援以 release tag 作為 GitHub 子路徑 ref 進行遠端驗證與釘版 |
| `HOME="$tmp" agy plugin install/list/uninstall` | ✅ | `agy plugin` 嚴格遵守 `$HOME`，可在隔離家目錄離線測試而不汙染使用者真實 `~/.gemini/config/` |

## 架構決策

1. **不另建無平台承載的自訂 Antigravity `marketplace.json`**：
   Antigravity 沒有像 Claude Code（`.claude-plugin/marketplace.json`）或 Codex（`.agents/plugins/marketplace.json`）的第三方遠端 marketplace 註冊機制；若要進入官方 `antigravity-plugins-partners`，須透過 Google 官方審核流程且面對四模式互斥包裝議題。現階段不為 Antigravity 虛構無效的本地 marketplace manifest。
2. **以 GitHub 子路徑 URL 作為官方支援的免 clone 遠端安裝入口**：
   文件全面補齊 `agy plugin install https://github.com/ashiyasayo/ai-guardrail-kit/tree/<ref>/antigravity/plugins/<mode>`（`main` 或發布 tag `vX.Y.Z`），與本機 checkout＋`select-antigravity-mode` 並存。
3. **誠實揭露平台邊界**：
   - 免 clone 遠端安裝**僅限 `user` scope**（`~/.gemini/config/plugins/<mode>`），不支援單一專案 `.agents/plugins/`。
   - 原生 `agy plugin install` **繞過本專案 selector 的互斥檢查與失敗回滾**，切換或升級前須先手動執行 `agy plugin uninstall <舊模式>`。
   - 底層仍需本機具備 `git` 與 Python 3.9+。
4. **可重複驗證的測試防線**：
   在 `tests/antigravity_plugins_test.sh` 加入套件自包含檢查（無 symlink、無外部路徑依賴）、Git 索引 `100755` 權限位檢查、跨文件契約檢查、離線隔離 `HOME` 原生安裝驗證，以及可選的 `AGK_LIVE_REMOTE_TEST=1` 真遠端驗證。
