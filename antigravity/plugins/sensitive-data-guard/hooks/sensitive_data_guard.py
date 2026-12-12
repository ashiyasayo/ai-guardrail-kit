#!/usr/bin/env python3
"""敏感資料 PreToolUse 統一入口：秘密阻擋後執行個資去識別化。"""
import os
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import block_secrets
import redact_sensitive_info
from hook_protocol import HookInputError, emit_json, emit_pre_tool_allow, emit_pre_tool_deny, read_hook_input


def main() -> None:
    try:
        data = read_hook_input()
        reason = block_secrets.check(data)
    except HookInputError as exc:
        print(f"sensitive_data_guard: {exc}", file=sys.stderr)
        emit_pre_tool_deny(f"sensitive_data_guard: 已知工具 schema 不符：{exc}。")
    if reason is not None:
        emit_pre_tool_deny(reason)
    output = redact_sensitive_info.check(data)
    if output is not None:
        emit_json(output)
    emit_pre_tool_allow()


if __name__ == "__main__":
    main()
