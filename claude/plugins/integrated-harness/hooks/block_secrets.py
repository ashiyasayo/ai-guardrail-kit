#!/usr/bin/env python3
"""PreToolUse hook：攔截寫入內容中的疑似憑證（規則核心來自 shared/core/secret_rules.py）。"""
from __future__ import annotations

import json
import os
import sys
from typing import Optional

_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

from secret_rules import find_secret_in_text


class HookInputError(ValueError):
    pass


SINGLE_TEXT_FIELDS = {
    "Write": "content",
    "Edit": "new_string",
    "NotebookEdit": "new_source",
    "Bash": "command",
}


def deny_reason(kind: str) -> str:
    return f"憑證攔截：偵測到疑似硬編碼的{kind}；請改用環境變數或 Secret Manager。"


def pending_content(tool_name: str, tool_input: dict) -> str:
    """彙整已知寫入工具與 Bash 可能落盤的文字，不遞迴掃描未知 schema。"""
    if not isinstance(tool_input, dict):
        raise HookInputError("tool_input 必須是物件")
    if tool_name in SINGLE_TEXT_FIELDS:
        key = SINGLE_TEXT_FIELDS[tool_name]
        value = tool_input.get(key)
        if not isinstance(value, str):
            raise HookInputError(f"{tool_name}.{key} 必須是文字")
        return value
    if tool_name == "MultiEdit":
        edits = tool_input.get("edits")
        if not isinstance(edits, list) or not edits:
            raise HookInputError("MultiEdit.edits 必須是非空清單")
        parts: list[str] = []
        for edit in edits:
            if not isinstance(edit, dict) or not isinstance(edit.get("new_string"), str):
                raise HookInputError("MultiEdit.edits[].new_string 必須是文字")
            parts.append(edit["new_string"])
        return "\n".join(parts)
    return ""


def check(data: dict) -> Optional[str]:
    """回傳攔截原因；None 表示放行。已知工具 schema 不符時拋出 HookInputError。
    供 guard.py 匯入，不做任何 I/O。"""
    if not isinstance(data, dict):
        raise HookInputError("hook 輸入必須是物件")
    tool_name = data.get("tool_name", "")
    if not isinstance(tool_name, str):
        raise HookInputError("tool_name 必須是文字")
    content = pending_content(tool_name, data.get("tool_input", {}))
    kind = find_secret_in_text(content, is_shell=(tool_name == "Bash"))
    return deny_reason(kind) if kind is not None else None


def main() -> None:
    try:
        data = json.load(sys.stdin)
    except (json.JSONDecodeError, ValueError):
        print("block_secrets: 無法解析 hook 輸入，保守攔截。", file=sys.stderr)
        sys.exit(2)
    try:
        reason = check(data)
    except HookInputError as exc:
        print(f"block_secrets: 已知工具 schema 不符：{exc}。", file=sys.stderr)
        sys.exit(2)
    if reason is not None:
        print(json.dumps({"hookSpecificOutput": {
            "hookEventName": "PreToolUse", "permissionDecision": "deny",
            "permissionDecisionReason": reason,
        }}, ensure_ascii=False))
        sys.exit(0)


if __name__ == "__main__":
    main()
