#!/usr/bin/env python3
"""
block_dangerous_commands.py — 危險指令攔截 hook（規則核心來自 shared/core/dangerous_command_rules.py）。

事件：PreToolUse
matcher：Bash|PowerShell
"""
from __future__ import annotations

import json
import os
import sys
from typing import Optional

_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

from dangerous_command_rules import command_is_dangerous


def check(hook_input: dict) -> Optional[str]:
    """回傳攔截原因；None 表示放行。供 guard.py 匯入，不做任何 I/O。"""
    if hook_input.get("tool_name") == "PowerShell":
        return (
            "PowerShell 工具攔截：本模式不開放 PowerShell 工具，因為紅線與核准旗標檢查只涵蓋 Bash。"
            "請改用 Bash 工具執行（例如 `pwsh -File <script>.ps1`、`dotnet test`），讓命令經過完整檢查。"
        )
    if hook_input.get("tool_name") != "Bash":
        return None

    command = hook_input.get("tool_input", {}).get("command", "")
    if not command:
        return None

    rule_name = command_is_dangerous(command)
    if rule_name is not None:
        return (
            f"危險指令攔截：命中紅線規則「{rule_name}」，已攔截。"
            "此類操作不在模型授權範圍內（即使計畫已核准亦同），"
            "請將該指令與理由回報給人類，由人類評估後親自執行。"
            "涉及生產環境變更時，須先於測試環境驗證。"
        )
    return None


def main() -> None:
    try:
        hook_input = json.load(sys.stdin)
    except (json.JSONDecodeError, ValueError):
        print("block_dangerous_commands: 無法解析 hook 輸入 JSON，保守攔截。", file=sys.stderr)
        sys.exit(2)

    reason = check(hook_input)
    if reason is not None:
        print(reason, file=sys.stderr)
        sys.exit(2)


if __name__ == "__main__":
    main()
