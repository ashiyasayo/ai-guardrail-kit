#!/usr/bin/env python3
"""SessionStart hook：注入風險分級思考協定（主代理／子代理分流）。"""
import os
import sys
from typing import Optional

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from hook_protocol import HookInputError, emit_session_inject, is_subagent, read_hook_input


def find_protocol(filename: str) -> Optional[str]:
    plugin_root = os.environ.get("PLUGIN_ROOT")
    candidates = []
    if plugin_root:
        candidates.append(os.path.join(plugin_root, filename))
    here = os.path.dirname(os.path.abspath(__file__))
    candidates.append(os.path.join(os.path.dirname(here), filename))
    for candidate in candidates:
        if os.path.isfile(candidate):
            return candidate
    return None


def build_context(subagent: bool) -> str:
    if subagent:
        header = "【護欄提醒 · decomposition-gate（子代理）】\n請依循下方子代理精簡協定執行委派範圍。\n"
        protocol_path = find_protocol("reasoning-protocol-subagent.md")
    else:
        header = (
            "【護欄提醒 · decomposition-gate】\n"
            "修改檔案前先建立 .antigravity/guardrail/plan/decomposition.md，並包含"
            "「## 已知資訊」、「## 缺少的資訊」與「【假設】」標記。分析、播報、委派與驗證深度依任務風險調整。\n"
        )
        protocol_path = find_protocol("reasoning-protocol.md")
    if not protocol_path:
        return header
    try:
        with open(protocol_path, encoding="utf-8") as handle:
            return header + "\n---\n" + handle.read()
    except (OSError, UnicodeError):
        return header


def main() -> None:
    try:
        data = read_hook_input()
    except HookInputError:
        data = {}
    emit_session_inject(build_context(is_subagent(data)))


if __name__ == "__main__":
    main()
