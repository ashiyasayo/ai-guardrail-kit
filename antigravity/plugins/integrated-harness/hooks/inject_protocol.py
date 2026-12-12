#!/usr/bin/env python3
"""SessionStart hook：開場即注入拆解協定與治理政策（主代理／子代理分流）。"""
import os
import sys
from typing import Optional

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from hook_protocol import HookInputError, emit_session_inject, is_subagent, read_hook_input

PROTOCOL_FILENAME = "reasoning-protocol.md"
SUBAGENT_PROTOCOL_FILENAME = "reasoning-protocol-subagent.md"
POLICY_FILENAME = "ORCHESTRATOR.md"


def find_plugin_file(filename: str) -> Optional[str]:
    candidates = []
    plugin_root = os.environ.get("PLUGIN_ROOT")
    if plugin_root:
        candidates.append(os.path.join(plugin_root, filename))
    here = os.path.dirname(os.path.abspath(__file__))
    candidates.append(os.path.join(os.path.dirname(here), filename))
    candidates.append(os.path.join(here, filename))
    for candidate in candidates:
        if os.path.isfile(candidate):
            return candidate
    return None


def build_reminder(subagent: bool) -> str:
    if subagent:
        reminder = (
            "【護欄提醒 · integrated-harness（子代理）】\n"
            "請依循下方子代理精簡協定執行委派範圍；寫入與外部動作仍受計畫、範圍與核准模式約束。\n"
        )
        section_paths = (find_plugin_file(SUBAGENT_PROTOCOL_FILENAME),)
    else:
        reminder = (
            "【護欄提醒 · integrated-harness】\n"
            "動手修改任何檔案前，必須先依 plan/decomposition.template.md 寫入 "
            ".antigravity/guardrail/plan/decomposition.md（須含：## 已知資訊、## 缺少的資訊、【假設】、## 允許修改範圍）；\n"
            "平台可自行決定任務分解、模型選擇與代理調度，但授權、核准命令照錄與邊界見下方政策文件。\n"
        )
        section_paths = (find_plugin_file(PROTOCOL_FILENAME), find_plugin_file(POLICY_FILENAME))

    for section_path in section_paths:
        if not section_path:
            continue
        try:
            with open(section_path, encoding="utf-8") as handle:
                reminder += "\n---\n" + handle.read()
        except (OSError, UnicodeDecodeError):
            pass
    return reminder


def main() -> None:
    try:
        data = read_hook_input()
    except HookInputError:
        data = {}
    emit_session_inject(build_reminder(is_subagent(data)))


if __name__ == "__main__":
    main()
