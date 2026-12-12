"""Protocol-independent dangerous-command and secret checks facade for Codex."""

from __future__ import annotations

import os
import sys
from typing import Any, Dict, Optional

_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

from dangerous_command_rules import command_is_dangerous, substitution_danger
from secret_rules import find_secret_in_text


def _nested_danger(command: str) -> Optional[str]:
    """檢查命令替換（尊重單引號與巢狀括號）中的巢狀命令。"""
    if not isinstance(command, str):
        return None
    return substitution_danger(command, block_find_write=True)


def dangerous_command(command: str) -> Optional[str]:
    """Return the first dangerous-command rule name, without command content."""
    if not isinstance(command, str):
        return None
    return command_is_dangerous(command, block_find_write=True)


def pending_content(tool_input: Dict[str, Any]) -> str:
    """Collect text a supported tool is about to write or execute."""
    if not isinstance(tool_input, dict):
        return ""
    parts = []
    for key in ("patch", "cmd", "content", "new_string", "new_source", "command"):
        value = tool_input.get(key)
        if isinstance(value, str):
            parts.append(value)
    edits = tool_input.get("edits", []) or []
    if isinstance(edits, list):
        for edit in edits:
            if isinstance(edit, dict) and isinstance(edit.get("new_string"), str):
                parts.append(edit["new_string"])
    return "\n".join(parts)


def secret_kind(content: str) -> Optional[str]:
    """Return only the first secret rule name, never the matched value."""
    return find_secret_in_text(content, check_shell_assignments=True)
