# 由政策檔開啟 Claude Security 完整掃描，命令格式寫在閘門內

日期：2026-12-23

## 背景

Claude Security 的腳本位於 `~/.claude/plugins/` 底下，會被 `plan_gate.py` 的 `.claude` 路徑段檢查
攔截。這項檢查適用所有核准模式，改用 `standard` 或 `light` 也無法掃描。

## 決策

- 政策檔新增 `## 受信任外掛流程 Allowlist`，只接受 `claude-security:scan`，範本預設關閉。
- 人類只決定是否開啟；命令格式由 `plan_gate.py` 逐項驗證。`render_report.py` 會覆寫報告並刪除
  執行目錄，只比對前綴不足以限制它的寫入位置。
- 通過後只略過 `.claude` 路徑段與 strict allowlist，計畫、報告目錄範圍與人工核准照舊。
- 固定格式的 `date` 可在計畫前執行：報告目錄以時間命名，先取得名稱才能寫進計畫，讓 `strict`
  只需核准一次。

## 取捨與限制

- 信任官方 marketplace 快取路徑與任何 `x.y.z` 版本，不綁定雜湊；安裝與升級由人類把關。
- 只涵蓋完整掃描，不含掃描變更、漏洞分級、修補檔與攻擊面分析。
- `strict` 核准仍是 60 分鐘，長時間掃描中途可能需要重新核准。
- 外掛改變命令參數時會重新被攔截，需更新閘門。
- 尚未驗證：`StructuredOutput` 是否觸發 PreToolUse hook，以及護欄下能否跑完一次掃描。
