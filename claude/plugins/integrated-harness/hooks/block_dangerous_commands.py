#!/usr/bin/env python3
"""PreToolUse hook：無論是否核准，一律攔截紅線 Bash 指令與 PowerShell 工具（規則核心來自 shared/core/dangerous_command_rules.py）。"""
from __future__ import annotations

import json
import os
import sys
from typing import Optional

_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

from dangerous_command_rules import command_is_dangerous

POWERSHELL_DENY_REASON = (
    "PowerShell 工具攔截：本模式不開放 PowerShell 工具，因為紅線、核准旗標與 allowlist "
    "檢查只涵蓋 Bash。請改用 Bash 工具執行（例如 `pwsh -File <script>.ps1`、`dotnet test`），"
    "讓命令經過完整檢查。"
)


def emit_deny(reason: str) -> None:
    print(json.dumps({"hookSpecificOutput": {
        "hookEventName": "PreToolUse",
        "permissionDecision": "deny",
        "permissionDecisionReason": reason,
    }}, ensure_ascii=False))
    sys.exit(0)


def matched_rule(data: dict) -> Optional[str]:
    if data.get("tool_name") != "Bash":
        return None
    command = data.get("tool_input", {}).get("command", "")
    return command_is_dangerous(command)


def check(data: dict) -> Optional[str]:
    """回傳攔截原因；None 表示放行。供 guard.py 匯入，不做任何 I/O。"""
    if data.get("tool_name") == "PowerShell":
        return POWERSHELL_DENY_REASON
    name = matched_rule(data)
    if name is None:
        return None
    return f"危險指令攔截：命中「{name}」；此規則只涵蓋已知形式，操作仍須遵守平台權限。"


def main() -> None:
    try:
        data = json.load(sys.stdin)
    except (json.JSONDecodeError, ValueError):
        print("block_dangerous_commands: 無法解析 hook 輸入，保守攔截。", file=sys.stderr)
        sys.exit(2)
    reason = check(data)
    if reason is not None:
        emit_deny(reason)


if __name__ == "__main__":
    main()
