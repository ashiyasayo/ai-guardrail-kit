#!/usr/bin/env python3
"""
block_secrets.py — 憑證硬寫攔截 hook（規則核心來自 shared/core/secret_rules.py）。

事件：PreToolUse
matcher：Write|Edit|MultiEdit|NotebookEdit|Bash|PowerShell
"""
from __future__ import annotations

import json
import os
import sys
from typing import Optional

_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

from secret_rules import find_secret_in_text


def extract_pending_content(tool_input: dict) -> str:
    """彙整即將寫入或執行的所有文字內容：
    Write 的 content、Edit 的 new_string、NotebookEdit 的 new_source、
    Bash/PowerShell 的 command，以及 MultiEdit 的每個 new_string。"""
    if not isinstance(tool_input, dict):
        return ""
    parts = []
    for key in ("content", "new_string", "new_source", "command"):
        if isinstance(tool_input.get(key), str):
            parts.append(tool_input[key])
    for edit in tool_input.get("edits", []) or []:
        if isinstance(edit, dict) and isinstance(edit.get("new_string"), str):
            parts.append(edit["new_string"])
    return "\n".join(parts)


def check(hook_input: dict) -> Optional[str]:
    """回傳攔截原因；None 表示放行。供 sensitive_data_guard.py 匯入，不做任何 I/O。"""
    content = extract_pending_content(hook_input.get("tool_input", {}))
    if not content:
        return None
    rule_name = find_secret_in_text(
        content, is_shell=(hook_input.get("tool_name") == "Bash")
    )
    if rule_name is None:
        return None
    return (
        f"憑證攔截：偵測到疑似硬寫的憑證（類型：{rule_name}），已攔截本次寫入。"
        "依團隊規範，敏感設定值須透過環境變數或 Secret Manager 管理，"
        "請改以環境變數引用（如 os.environ / IConfiguration / env()）重寫此段。"
        "若該值為已洩漏的真實憑證，請立即通知人類撤銷並重新核發。"
    )


def main() -> None:
    try:
        hook_input = json.load(sys.stdin)
    except (json.JSONDecodeError, ValueError):
        print("block_secrets: 無法解析 hook 輸入 JSON，保守攔截。", file=sys.stderr)
        sys.exit(2)

    reason = check(hook_input)
    if reason is not None:
        print(reason, file=sys.stderr)
        sys.exit(2)


if __name__ == "__main__":
    main()
