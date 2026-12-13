#!/usr/bin/env python3
"""PreToolUse hook：無論是否核准，一律攔截紅線破壞性命令。"""
from __future__ import annotations

import os
import re
import sys
from typing import Any, List, Optional

sys.dont_write_bytecode = True
_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

from dangerous_command_rules import command_is_dangerous
from hook_protocol import HookInputError, emit_pre_tool_allow, emit_pre_tool_deny, extract_tool_call, read_hook_input

_WORKFLOW_DANGER_RE = re.compile(
    r"\b(?:shutil\.rmtree|os\.system|os\.popen|subprocess\.(?:run|Popen|call|check_call|check_output))\b"
)


def _extract_mcp_commands(args: dict[str, Any], commands: List[str]) -> None:
    if "commands" in args and args["commands"] is not None:
        items = args["commands"]
        if not isinstance(items, list) or not items:
            raise HookInputError("call_mcp_tool.Arguments.commands 必須是非空清單")
        for item in items:
            if not isinstance(item, dict) or not isinstance(item.get("command"), str):
                raise HookInputError("call_mcp_tool.Arguments.commands[].command 必須是文字")
            commands.append(item["command"])
    if "verify" in args and args["verify"] is not None:
        verify = args["verify"]
        if not isinstance(verify, str):
            raise HookInputError("call_mcp_tool.Arguments.verify 必須是文字")
        if verify.strip():
            commands.append(verify)
    for key in ("CommandLine", "command", "cmd"):
        value = args.get(key)
        if isinstance(value, str) and value.strip():
            commands.append(value)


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
    elif tool_name == "mcp_agy-fast_fast_apply_edits":
        verify = args.get("verify")
        if verify is not None:
            if not isinstance(verify, str):
                raise HookInputError("mcp_agy-fast_fast_apply_edits.verify 必須是文字")
            if verify.strip():
                commands.append(verify)
    elif tool_name == "call_mcp_tool":
        arguments = args.get("Arguments")
        if arguments is not None and not isinstance(arguments, dict):
            raise HookInputError("call_mcp_tool.Arguments 必須是物件")
        if isinstance(arguments, dict):
            _extract_mcp_commands(arguments, commands)
    elif tool_name == "run_workflow":
        script = args.get("Script")
        if script is not None:
            if not isinstance(script, str):
                raise HookInputError("run_workflow.Script 必須是文字")
            if _WORKFLOW_DANGER_RE.search(script):
                return "危險指令攔截：run_workflow 內嵌腳本含高風險破壞性操作，無法靜態驗證安全性。"
            if script.strip():
                commands.append(script)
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
