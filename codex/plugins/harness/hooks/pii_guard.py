"""Codex 的提示個資阻擋與寫入內容去識別化 hook。"""

from __future__ import annotations

import json
import sys
from typing import Any, Dict, List, Optional, Tuple

from pii_patterns import RULES
from hook_protocol import deny, emit_json, validate_event


def redact(text: str) -> Tuple[str, List[str]]:
    kinds: List[str] = []
    for kind, pattern, mask, validator in RULES:
        def replace(match, _kind=kind, _mask=mask, _validator=validator):
            if _validator is not None and not _validator(match):
                return match.group(0)
            if _kind not in kinds:
                kinds.append(_kind)
            return _mask(match)
        text = pattern.sub(replace, text)
    return text, kinds


def prompt_result(event: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    prompt = event.get("prompt")
    if not isinstance(prompt, str) or not prompt:
        return None
    _, kinds = redact(prompt)
    if not kinds:
        return None
    reason = (
        f"偵測到疑似個資（{'、'.join(kinds)}），已阻擋本次提交。"
        "請先移除或以遮罩、假資料等方式去識別化後再重新送出。"
    )
    return {"continue": False, "stopReason": reason, "systemMessage": reason}


def pre_tool_result(event: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    event = validate_event(event)
    tool_input = event["tool_input"]
    updated = dict(tool_input)
    kinds: List[str] = []
    fields = ("command",) if event.get("tool_name") == "apply_patch" else ("patch", "content", "new_string", "new_source")
    for field in fields:
        value = tool_input.get(field)
        if not isinstance(value, str):
            continue
        redacted, field_kinds = redact(value)
        if field_kinds:
            updated[field] = redacted
            kinds.extend(kind for kind in field_kinds if kind not in kinds)
    if not kinds:
        return None
    reason = f"偵測到疑似個資（{'、'.join(kinds)}），已自動去識別化後放行。"
    return {"hookSpecificOutput": {
        "hookEventName": "PreToolUse",
        "permissionDecision": "allow",
        "permissionDecisionReason": reason,
        "updatedInput": updated,
    }}


def main() -> None:
    try:
        buf = getattr(sys.stdin, "buffer", None)
        if buf is not None:
            event = json.loads(buf.read().decode("utf-8"))
        else:
            event = json.load(sys.stdin)
    except (OSError, UnicodeError, RecursionError, TypeError, ValueError):
        deny("Invalid Codex PII hook input")
    if not isinstance(event, dict):
        deny("Invalid Codex PII hook input")
    result = prompt_result(event) if event.get("hook_event_name") == "UserPromptSubmit" else pre_tool_result(event)
    if result is not None:
        emit_json(result)


if __name__ == "__main__":
    main()
