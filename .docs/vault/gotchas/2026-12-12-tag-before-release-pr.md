# 2026-12-12：定版 PR 合併前就推送 tag，release workflow 不會擋

**一句話摘要：** `release.yml` 只驗證 annotated tag 與 commit 是否在 `origin/main` 上，不比對 CHANGELOG 版號，所以提前打的 tag 會照樣發佈出版本標示不一致的 Release。

## 經過

- v0.19.0 發版時，定版 CHANGELOG 與 Codex manifest 的修改還在工作目錄、尚未 commit／PR，
  就在 `main`（`20f9a4d`，PR #67 合併點）執行了 `git tag -a v0.19.0` 與 `git push origin v0.19.0`。
- release workflow（run `48972594787`）約 1 分鐘內成功建立 Release。
- 結果：tag 指向的 commit 中，`CHANGELOG.md` 條目仍在 `[Unreleased]`，
  `codex/runtime-manifest.json` 的 `release.ref` 仍是 `v0.18.1`。

## 處理

- 保留 tag 與 Release，不刪除、不搬移已發佈的 tag（搬移會讓已抓取的人拿到不同內容，比外觀不一致更糟）。
- 事後以 PR 補上 CHANGELOG 定版與 manifest 標示，合併後不重新打 tag。
- 可接受的理由：tag commit 的程式內容就是 v0.19.0；Codex runtime archives 雜湊與 v0.18.1 相同（`6d0abb77`）。

## 下次怎麼避免

- 順序固定：定版分支 commit → PR → CI 綠燈 → 合併 → `git switch main && git pull --ff-only` → 確認
  `git log -1` 是定版 PR 的合併 commit → 才打 tag。
- 打 tag 前先確認：`grep -n "^## \[" CHANGELOG.md | head -2` 第二行是新版號，
  `codex/runtime-manifest.json` 的 `release.ref` 等於新 tag。
- 可考慮的改善（未實作）：在 `release.yml` 加一步，比對 tag 與 CHANGELOG 最新版號及 manifest `release.ref`，不一致就失敗。
