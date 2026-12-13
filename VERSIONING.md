# 版本與發布策略

本檔是 ai-guardrail-kit 版本語意的**單一事實來源**。README、CHANGELOG 與各平台
文件若與本檔敘述衝突，以本檔為準。

## 一句話

**Git tag `vX.Y.Z` 是本專案唯一的發布座標**，涵蓋 Claude、Codex、GitHub Copilot 與
Antigravity CLI 四個平台。Claude 與 Antigravity plugin 的 `plugin.json` 版號是
平台介面欄位，**不是** repo 版本。

---

## 為什麼發布座標是 tag，不是各 plugin 版號

1. **消費單位就是整個 repo 的一個 ref。** Codex 以
   `codex plugin marketplace add ... --ref <ref> --sparse` 註冊、Claude marketplace
   走預設分支、Copilot 可透過 marketplace 或直接複製 `copilot/plugins/` 下的檔案，
   Antigravity 免 clone 遠端安裝則透過 GitHub repo ref（branch／tag）子路徑消費對應模式目錄。這些安裝機制都**無法**
   只取用某個 plugin 的某個版本，因此獨立的 per-plugin 版本線在消費端不可解析。Codex
   runtime manifest 的 `ref`、archive path 與 SHA-256 描述內容；正式 runtime 的 commit
   identity 由官方 Release 另行發布，不是新的 per-plugin 版號。
2. **這些 plugin 不是可自由組合的套件，而是同一產品的互斥變體。** 它們共用
   `shared/codex/`、`shared/claude/` 單一來源，並由逐位元組同步測試守護。
   「harness 搭配哪一版 shared」這種問題只有「同一個 commit 快照」答得出來。
3. 承 1、2，multi-tag monorepo（`claude-harness/v0.6.0` 之類）在此專案是假精度：
   維護成本乘上單位數，而使用者拿不到對應的收益。

---

## 各平台的版號載體差異（重要）

四個平台的 plugin 格式不同，能承載版號的欄位也不同：

| 平台 | 版號載體 | 說明 |
| --- | --- | --- |
| Claude Code | `claude/plugins/<mode>/.claude-plugin/plugin.json` 的 `version` | Claude plugin 介面欄位，會被平台讀取顯示，**必須維護** |
| Antigravity CLI | `antigravity/plugins/<mode>/plugin.json` 的 `version` | Antigravity plugin 介面與 marketplace 必要欄位（`agy plugin validate --strict` 檢查），**必須維護** |
| Codex | **無** | Codex plugin 目錄僅含 `hooks/`、`skills/` 等內容，格式中沒有版號欄位 |
| GitHub Copilot | 選填，未使用 | marketplace plugin 的 `plugin.json` 可承載 `version`，本專案仍以 repo tag 為發布座標；copy-in hook 設定無版號 |

**本專案不為 Codex／Copilot 另外發明版號檔案。** 憑空加一個 `VERSION` 純文字檔
會製造第二套沒有任何平台會讀取、也沒有任何機制強制同步的「真相來源」，只會漂移。
這兩個平台的版本一律以 repo tag 指稱。

### 誠實聲明：早期 CHANGELOG 中的 Codex／Copilot 版號不具查證性

`0.1.0` 之前的 CHANGELOG 條目曾為 Codex 與 Copilot 的 plugin 敘述過版號
（例如「Copilot `decomposition-gate` 初始版號 `0.1.0`」）。這些數字**沒有任何檔案
承載**，使用者安裝後無從查證。既有條目作為歷史記錄予以保留、不回頭改寫，但自
`0.1.0` 起 CHANGELOG **不再為 Codex／Copilot plugin 宣稱版號**。

---

## repo tag 的 SemVer 語意

tag 格式為 `vX.Y.Z`（annotated tag），版號遞增的判準是**消費者可感知的相容性**：

| 層級 | 觸發條件 | 例子 |
| --- | --- | --- |
| MAJOR | 需要人工遷移才能升級 | 設定檔格式變更、拆解檔路徑改名、指令改名、hook 決策語意反轉（原本放行改為封鎖） |
| MINOR | 向下相容的能力新增 | 新增一種模式、新增一個平台、新增一項檢查規則 |
| PATCH | 不改變介面的修正 | 修 bug、補測試、文件修訂、誤判率調整 |

判準看的是**使用者端**：hook 內部重構若不改變任何對外可觀察行為，屬 PATCH。

### `0.x` 代表 Preview，不承諾相容性

目前處於 `0.x`，明示本專案尚未穩定：

- GitHub Copilot 側依賴 VS Code Agent hooks，該 API 仍為 **Preview**，可能變更。
- Copilot 的 macOS／Linux 啟動器**尚未實機驗證**。
- Antigravity CLI（`agy`）目前為**測試版**（macOS 已完成 Phase 0 實機契約驗證，Windows 路徑**尚未實機驗證**）。
- Claude 與 Codex 的核准、生命週期語意不同，跨平台差異尚未完整文件化。

`0.x` 期間，MINOR 遞增即可含破壞性變更（符合 SemVer 對 `0.y.z` 的規定），
但仍會在 CHANGELOG 明確標示。

### 升上 `1.0.0` 的條件（先寫死，避免永遠停在 0.x）

三項全部成立才發 `1.0.0`：

1. VS Code Agent hooks 脫離 Preview，且本專案已跟進其正式版介面。
2. Copilot 的 macOS／Linux 路徑完成實機驗證（不再帶「未驗」註記）。
3. 三平台的決策語意差異（核准、fail-open／fail-closed、管制工具清單）完成
   對照文件化。

---

## Claude plugin 版號的定位

`claude/plugins/<mode>/.claude-plugin/plugin.json` 的 `version` 表示**該模式自身
的行為版本**——這個模式的邏輯改過幾次。它：

- **會**在該模式的 hook 行為、管制範圍或檢查規則變更時遞增；
- **不會**因為其他模式或其他平台的變更而遞增；
- **不需要**、也**不應該**與 repo tag 對齊。使用者看到 `harness 0.6.0` 時，那不是
  repo 的版本。

四種模式各自獨立遞增，出現不同數字是正常的。

---

## CHANGELOG 慣例

- 單一檔案 `CHANGELOG.md`，格式沿用 Keep a Changelog 風格
  （`### Added` / `### Changed` / `### Fixed` / `### Security`）。
- 開發期間條目寫在 `## [Unreleased]`。
- 發版時把 `## [Unreleased]` 改為 `## [X.Y.Z] - YYYY-MM-DD`，並在上方補一個新的
  空 `## [Unreleased]`。
- 條目繼續依「哪個平台的哪個模式」敘述變更，方便使用者定位；但版號只出現在
  Claude plugin 的情境（見上節）。

---

## 發版流程

`main` 受 ruleset 保護，禁止直接 push，因此發版分兩段：

```bash
# 1. 在 feature 分支定版 CHANGELOG，走 PR 合併進 main
git switch -c docs/release-x-y-z
# 編輯 CHANGELOG.md：[Unreleased] -> [X.Y.Z] - YYYY-MM-DD，補新的空 [Unreleased]
gh pr create --base main
# CI 的 tests 檢查綠燈後合併

# 2. 在合併後的 main 建立 annotated tag；推送後由 release workflow 建立 Release
git switch main && git pull --ff-only
git tag -a vX.Y.Z -m "vX.Y.Z"
git push origin vX.Y.Z
```

`.github/workflows/release.yml` 只接受 annotated tag，執行 full regression，從 tag target
產生 `release-commit-sha.txt`，並把完整 40 位 SHA 寫進官方 GitHub Release 的
`Immutable runtime identity`。不得手動從 manifest 複製 commit，也不得手動建立同名 Release。
若 tag 已推送但自動 workflow 失敗，修正 workflow 並合併後，可從 `main` 手動重跑既有 tag：
`gh workflow run release.yml --ref main -f tag=vX.Y.Z`；workflow 會再次驗證 annotated tag、
合併狀態與完整回歸，再發布 Release。由 tag push 觸發而失敗的那次執行不要按 Re-run：它會沿用
tag commit 上的舊 workflow。發布步驟可安全重跑：Release 不存在時建立；已存在且內文含同一個 40 位 SHA 時不變更；
已存在但內文缺少或不符時，以 workflow 產生的可信內文覆寫。

repository 管理者必須在 GitHub 建立受保護的 GitHub Environment `release`，限制可部署的
tag pattern 為 `v*.*.*`，並依組織政策要求 reviewer。Release 頁面是 manifest 之外的
散布管道；需要更高保證的部署，應另行驗證組織核准的簽章 tag／commit。

> **tag 是對外不可逆的動作。** 一旦公開，已釘版的使用者會依賴它；刪除 tag 或
> Release 會破壞他們的安裝。發版前務必確認 CHANGELOG 已定稿。

---

## 使用者如何釘版本

| 需求 | 做法 |
| --- | --- |
| 求穩定、可重現 | 指向 tag：`--ref v0.1.0` |
| 求最新 | 指向主幹：`--ref main` |

Codex 範例：

```bash
codex plugin marketplace add https://github.com/ashiyasayo/ai-guardrail-kit.git \
  --ref v0.1.0 --sparse .agents --sparse codex/plugins
```

上表與範例描述 repository／marketplace 的發布座標。Codex loader 後續下載 runtime 時是
另一條安全邊界：`select-codex-mode --source github` 只接受該版本所對應的完整 40 位 commit
SHA，不接受 tag 或 `main`。這讓使用者提供的 immutable commit 成為 manifest 之外的信任錨，
避免 tag／branch 被重新指向後連同 manifest 與 archive 一起替換。該 SHA 必須從官方 GitHub
Release 的 `Immutable runtime identity` 取得，不得從 `runtime-manifest.json` 自行推斷。

Claude Code 側，**已查證**`claude plugin marketplace add`
不提供指定 ref／tag 的能力（`claude plugin marketplace add --help` 未列出對應參數），
只能取得預設分支（`main`）最新內容。2026-07-27 已對 GitHub 遠端來源實機驗證：
註冊、`claude plugin marketplace update` 刷新快取、`claude plugin install
decomposition-gate@ai-guardrail-kit` 安裝，快取版本正確讀出 `0.2.0`、6 個檔案與
執行權限位（`100755`）均與 repo 逐位元組一致，過程未見任何釘版選項。因此
Claude 側需要固定版本時，請 clone 指定 tag 後以 copy-in 方式安裝
（見 README「copy-in 安裝」）：

```bash
git clone --depth 1 --branch v0.1.0 https://github.com/ashiyasayo/ai-guardrail-kit.git
```

Copilot 的 copy-in 同樣可從指定 tag 的原始碼取檔；marketplace 的 ref 支援與更新
方式依使用的 Copilot client 而異，請參考該 client 的文件。

Antigravity CLI 目前不支援自建第三方遠端 marketplace，但原生 `agy plugin validate` 與
`agy plugin install` 支援直接在 GitHub 子路徑 URL 指定發布 tag（僅限 `user` scope，且繞過
本專案 selector 的互斥檢查與失敗回滾）：

```bash
agy plugin install https://github.com/ashiyasayo/ai-guardrail-kit/tree/v0.19.1/antigravity/plugins/integrated-harness
```

若需要 `project` scope 或本專案 selector 互斥管理，請先 `git clone --depth 1 --branch vX.Y.Z ...`
再執行 `./scripts/select-antigravity-mode`。

---

## 相關

- 分支模型與保護設定：`.docs/vault/decisions/2026-07-27-publishing-and-branch-protection-model.md`
- 本策略的決策紀錄：`.docs/vault/decisions/2026-07-27-versioning-and-release-strategy.md`
