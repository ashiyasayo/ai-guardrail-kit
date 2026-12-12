#!/usr/bin/env python3
"""
redact_sensitive_info.py — Antigravity PreToolUse 寫入個資去識別化 hook。

涵蓋 write_file、edit_file 與 mcp_agy-fast_fast_apply_edits 的寫入文字欄位，
命中時輸出 decision="allow" + overwrite（top-level shallow merge）改寫後放行。
"""
from __future__ import annotations

import os
import sys
from typing import Any, List, Optional

sys.dont_write_bytecode = True
_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

from hook_protocol import HookInputError, emit_json, emit_pre_tool_allow, extract_tool_call, read_hook_input
from pii_patterns import redact_text as redact


def _merge_kinds(target: List[str], additions: List[str]) -> None:
    for kind in additions:
        if kind not in target:
            target.append(kind)


def check(data: dict[str, Any]) -> Optional[dict[str, Any]]:
    """回傳 PreToolUse allow + overwrite 物件；None 表示無需改寫。"""
    if not isinstance(data, dict):
        return None
    try:
        tool_name, args = extract_tool_call(data)
    except HookInputError:
        return None

    hit_kinds: List[str] = []
    overwrite: dict[str, Any] = {}

    if tool_name == "write_file":
        value = args.get("Content")
        if not isinstance(value, str):
            return None
        redacted, hit_kinds = redact(value)
        if not hit_kinds:
            return None
        overwrite["Content"] = redacted

    elif tool_name == "edit_file":
        replacement = args.get("Replacement")
        if isinstance(replacement, str):
            redacted, item_kinds = redact(replacement)
            if item_kinds:
                _merge_kinds(hit_kinds, item_kinds)
                overwrite["Replacement"] = redacted
        edits = args.get("Edits")
        if isinstance(edits, list) and edits:
            new_edits = []
            edits_changed = False
            for edit in edits:
                if isinstance(edit, dict) and isinstance(edit.get("Replacement"), str):
                    redacted, item_kinds = redact(edit["Replacement"])
                    if item_kinds:
                        _merge_kinds(hit_kinds, item_kinds)
                        edits_changed = True
                        new_edits.append({**edit, "Replacement": redacted})
                        continue
                new_edits.append(edit)
            if edits_changed:
                overwrite["Edits"] = new_edits
        if not hit_kinds:
            return None

    elif tool_name == "mcp_agy-fast_fast_apply_edits":
        edits = args.get("edits")
        if not isinstance(edits, list) or not edits:
            return None
        new_edits = []
        edits_changed = False
        for entry in edits:
            if not isinstance(entry, dict):
                new_edits.append(entry)
                continue
            updated_entry = dict(entry)
            if isinstance(entry.get("create"), str):
                redacted, item_kinds = redact(entry["create"])
                if item_kinds:
                    _merge_kinds(hit_kinds, item_kinds)
                    updated_entry["create"] = redacted
                    edits_changed = True
            hunks = entry.get("hunks")
            if isinstance(hunks, list):
                new_hunks = []
                hunks_changed = False
                for hunk in hunks:
                    if isinstance(hunk, dict) and isinstance(hunk.get("replacement"), str):
                        redacted, item_kinds = redact(hunk["replacement"])
                        if item_kinds:
                            _merge_kinds(hit_kinds, item_kinds)
                            hunks_changed = True
                            new_hunks.append({**hunk, "replacement": redacted})
                            continue
                    new_hunks.append(hunk)
                if hunks_changed:
                    updated_entry["hunks"] = new_hunks
                    edits_changed = True
            new_edits.append(updated_entry)
        if not edits_changed or not hit_kinds:
            return None
        overwrite["edits"] = new_edits
    else:
        return None

    kinds_text = "、".join(hit_kinds)
    return {
        "decision": "allow",
        "reason": (
            f"偵測到疑似個資（{kinds_text}），已自動去識別化後放行；"
            "請確認遮罩後內容是否仍符合需求，若需保留原始值請改用去識別化資料集或另行安全傳輸。"
        ),
        "overwrite": overwrite,
    }


def main() -> None:
    try:
        data = read_hook_input()
    except HookInputError as exc:
        print(f"redact_sensitive_info: {exc}", file=sys.stderr)
        emit_json({"decision": "deny", "reason": f"redact_sensitive_info: {exc}"})
    output = check(data)
    if output is not None:
        emit_json(output)
    emit_pre_tool_allow()


if __name__ == "__main__":
    main()
