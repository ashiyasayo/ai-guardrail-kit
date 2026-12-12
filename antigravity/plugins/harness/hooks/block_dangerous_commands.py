#!/usr/bin/env python3
"""PreToolUse hook：無論是否核准，一律攔截紅線破壞性命令。"""
from __future__ import annotations

import os
import sys
from typing import Any, List, Optional

sys.dont_write_bytecode = True
_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

from dangerous_command_rules import command_is_dangerous
from hook_protocol import HookInputError, emit_pre_tool_allow, emit_pre_tool_deny, extract_tool_call, read_hook_input


def check(data: dict[str, Any]) -> Optional[str]:
    """回傳攔截原因；None 表示放行。已知工具 schema 不符時拋出 HookInputError。"""
    tool_name, args = extract_tool_call(data)
    commands: List[str] = []
    if tool_name == "run_command":
        cmd = args.get("CommandLine")
        if not isinstance(cmd, str):
            raise HookInputError("run_command.CommandLine 必須是文字")
        commands.append(cmd)
    elif tool_name == "manage_task":
        if args.get("Action") == "send_input":
            text = args.get("Input")
            if not isinstance(text, str):
                raise HookInputError("manage_task(send_input).Input 必須是文字")
            commands.append(text)
    elif tool_name == "mcp_agy-fast_fast_run_checks":
        items = args.get("commands")
        if not isinstance(items, list) or not items:
            raise HookInputError("mcp_agy-fast_fast_run_checks.commands 必須是非空清單")
        for item in items:
            if not isinstance(item, dict) or not isinstance(item.get("command"), str):
                raise HookInputError("mcp_agy-fast_fast_run_checks.commands[].command 必須是文字")
            commands.append(item["command"])
    else:
        return None

    for command in commands:
        name = command_is_dangerous(command)
        if name is not None:
            return f"危險指令攔截：命中「{name}」；此規則只涵蓋已知形式，操作仍須遵守平台權限。"
    return None


def main() -> None:
    try:
        data = read_hook_input()
        reason = check(data)
    except HookInputError as exc:
        print(f"block_dangerous_commands: {exc}", file=sys.stderr)
        emit_pre_tool_deny(f"block_dangerous_commands: 已知工具 schema 不符：{exc}。")
    if reason is not None:
        emit_pre_tool_deny(reason)
    emit_pre_tool_allow()


if __name__ == "__main__":
    main()
