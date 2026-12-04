# 計畫前可載入技能改由政策檔維護；缺政策檔時唯讀改用內附範本

日期：2026-11-27

## 背景

啟用 Claude `integrated-harness` 後，`claude-security:claude-security` 在拆解文件建立前被
`plan_gate.py` 攔截：`settings.json` matcher 為 `"*"`，而 `is_bundled_skill()` 只放行
本套件的五個隨附技能。

## 決策

- 政策檔新增 `## 計畫前可載入技能 Allowlist`，由人類維護，範本預設列入
  `claude-security:claude-security`。不把第三方技能寫死進 `BUNDLED_SKILLS`：那份名單
  守護的是 `shared/skills/` 一致性，且放行第三方技能屬授權邊界，應由人類決定。
- 比對採完整名稱精確比對；任一項不合格整份失效；區段不存在視為空清單（向後相容）。
- 清單只解除 `Skill` 載入，不放寬技能內的 Bash／寫入／派工。strict 模式下要完整執行
  claude-security 仍需另寫計畫並核准，或由人類調整模式與 allowlist。
- 專案與個人層級都沒有政策檔時，**唯讀**改用 hook 上一層目錄的內附範本，不自動複製進
  專案。理由：自動複製等於 hook 代替人類建立「人類擁有」的政策檔，且會出現在使用者
  repo 的 git status；唯讀 fallback 效果相同而無寫入副作用。
- 內附範本加入政策檔保護集合：light 模式沒有範圍管制，否則模型可改寫 plugin 快取內的
  範本來放寬模式。

## 取捨與限制

- 行為變更：plugin 版兩處皆無政策檔時，原本封鎖所有一般 Bash，現在套用範本的測試與建置
  allowlist（仍為 strict，仍需計畫與核准）。
- 本 repo 自己的 `.claude/orchestration-policy.md` 不會自動取得新區段，需人類手動加入。
- 未實機驗證 claude-security 載入後完整掃描流程所需的工具與寫檔路徑。
