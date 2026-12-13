#!/usr/bin/env python3
"""PreToolUse hook：攔截 Antigravity 工具寫入與指令中的疑似憑證。"""
from __future__ import annotations

import os
import sys
from typing import Any, List, Optional, Tuple

sys.dont_write_bytecode = True
_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

from hook_protocol import HookInputError, emit_pre_tool_allow, emit_pre_tool_deny, extract_tool_call, read_hook_input
from secret_rules import find_secret_in_text

READ_ONLY_MCP_TOOLS = {
    "mcp_agy-fast_fast_batch_search",
    "mcp_agy-fast_fast_quick_outline",
    "mcp_agy-fast_fast_read_slices",
}


def deny_reason(kind: str) -> str:
    return f"憑證攔截：偵測到疑似硬編碼的{kind}；請改用環境變數或 Secret Manager。"


def _collect_strings(value: Any, parts: List[str]) -> None:
    if isinstance(value, str):
        parts.append(value)
    elif isinstance(value, dict):
        for item in value.values():
            _collect_strings(item, parts)
    elif isinstance(value, list):
        for item in value:
            _collect_strings(item, parts)


def pending_content(tool_name: str, args: dict[str, Any]) -> Tuple[str, bool]:
    """彙整待寫入或待執行的文字，回傳 (content, is_shell)。"""
    if tool_name == "write_file":
        value = args.get("Content")
        if not isinstance(value, str):
            raise HookInputError("write_file.Content 必須是文字")
        return value, False

    if tool_name == "edit_file":
        parts: List[str] = []
        has_replacement = "Replacement" in args
        has_edits = "Edits" in args
        if not has_replacement and not has_edits:
            raise HookInputError("edit_file 必須包含 Replacement 或 Edits")
        if has_replacement:
            replacement = args.get("Replacement")
            if not isinstance(replacement, str):
                raise HookInputError("edit_file.Replacement 必須是文字")
            parts.append(replacement)
        if has_edits:
            edits = args.get("Edits")
            if not isinstance(edits, list) or not edits:
                raise HookInputError("edit_file.Edits 必須是非空清單")
            for edit in edits:
                if not isinstance(edit, dict) or not isinstance(edit.get("Replacement"), str):
                    raise HookInputError("edit_file.Edits[].Replacement 必須是文字")
                parts.append(edit["Replacement"])
        return "\n".join(parts), False

    if tool_name == "run_command":
        cmd = args.get("CommandLine")
        if not isinstance(cmd, str):
            raise HookInputError("run_command.CommandLine 必須是文字")
        return cmd, True

    if tool_name == "manage_task":
        if args.get("Action") == "send_input":
            text = args.get("Input")
            if not isinstance(text, str):
                raise HookInputError("manage_task(send_input).Input 必須是文字")
            return text, True
        return "", False

    if tool_name == "run_workflow":
        script = args.get("Script")
        if isinstance(script, str):
            return script, False
        return "", False

    if tool_name == "mcp_agy-fast_fast_apply_edits":
        edits = args.get("edits")
        if not isinstance(edits, list) or not edits:
            raise HookInputError("mcp_agy-fast_fast_apply_edits.edits 必須是非空清單")
        parts = []
        for entry in edits:
            if not isinstance(entry, dict):
                raise HookInputError("mcp_agy-fast_fast_apply_edits.edits[] 必須是物件")
            if "create" in entry and entry["create"] is not None:
                if not isinstance(entry["create"], str):
                    raise HookInputError("mcp_agy-fast_fast_apply_edits.edits[].create 必須是文字")
                parts.append(entry["create"])
            if "hunks" in entry and entry["hunks"] is not None:
                hunks = entry["hunks"]
                if not isinstance(hunks, list):
                    raise HookInputError("mcp_agy-fast_fast_apply_edits.edits[].hunks 必須是清單")
                for hunk in hunks:
                    if not isinstance(hunk, dict) or not isinstance(hunk.get("replacement"), str):
                        raise HookInputError("mcp_agy-fast_fast_apply_edits.edits[].hunks[].replacement 必須是文字")
                    parts.append(hunk["replacement"])
        verify = args.get("verify")
        if verify is not None:
            if not isinstance(verify, str):
                raise HookInputError("mcp_agy-fast_fast_apply_edits.verify 必須是文字")
            if verify.strip():
                parts.append(verify)
        return "\n".join(parts), False

    if tool_name == "mcp_agy-fast_fast_run_checks":
        commands = args.get("commands")
        if not isinstance(commands, list) or not commands:
            raise HookInputError("mcp_agy-fast_fast_run_checks.commands 必須是非空清單")
        parts = []
        for item in commands:
            if not isinstance(item, dict) or not isinstance(item.get("command"), str):
                raise HookInputError("mcp_agy-fast_fast_run_checks.commands[].command 必須是文字")
            parts.append(item["command"])
        return "\n".join(parts), True

    if tool_name == "call_mcp_tool" or (tool_name.startswith("mcp_") and tool_name not in READ_ONLY_MCP_TOOLS):
        parts = []
        _collect_strings(args, parts)
        return "\n".join(parts), False

    return "", False


def check(data: dict[str, Any]) -> Optional[str]:
    """回傳攔截原因；None 表示放行。已知工具 schema 不符時拋出 HookInputError。"""
    tool_name, args = extract_tool_call(data)
    content, is_shell = pending_content(tool_name, args)
    if not content:
        return None
    kind = find_secret_in_text(
        content,
        is_shell=is_shell,
        check_shell_assignments=(
            tool_name == "call_mcp_tool"
            or (tool_name == "mcp_agy-fast_fast_apply_edits" and bool(args.get("verify")))
        ),
    )
    return deny_reason(kind) if kind is not None else None


def main() -> None:
    try:
        data = read_hook_input()
        reason = check(data)
    except HookInputError as exc:
        print(f"block_secrets: {exc}", file=sys.stderr)
        emit_pre_tool_deny(f"block_secrets: 已知工具 schema 不符：{exc}。")
    if reason is not None:
        emit_pre_tool_deny(reason)
    emit_pre_tool_allow()


if __name__ == "__main__":
    main()
