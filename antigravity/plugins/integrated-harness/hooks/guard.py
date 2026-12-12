#!/usr/bin/env python3
"""
guard.py — Antigravity integrated-harness PreToolUse 統一進入點。

檢查順序（首個攔截即生效）：
1. block_dangerous_commands — 紅線指令，不因核准而豁免
2. block_secrets — 疑似硬寫憑證
3. plan_gate — 拆解文件 + 允許修改範圍 + 政策模式 + 人類 SHA-256 核准
4. redact_sensitive_info — 疑似個資，不阻擋，以 overwrite 改寫後放行
"""
import os
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import block_dangerous_commands
import block_secrets
import plan_gate
import redact_sensitive_info
from hook_protocol import HookInputError, emit_json, emit_pre_tool_allow, emit_pre_tool_deny, read_hook_input


def main() -> None:
    try:
        data = read_hook_input()
        for module in (block_dangerous_commands, block_secrets, plan_gate):
            reason = module.check(data)
            if reason is not None:
                emit_pre_tool_deny(reason)
    except HookInputError as exc:
        print(f"guard: {exc}", file=sys.stderr)
        emit_pre_tool_deny(f"guard: 已知工具 schema 不符：{exc}。")

    redact_output = redact_sensitive_info.check(data)
    if redact_output is not None:
        emit_json(redact_output)
    emit_pre_tool_allow()


if __name__ == "__main__":
    main()
