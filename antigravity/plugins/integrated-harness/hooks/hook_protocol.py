#!/usr/bin/env python3
"""Antigravity CLI hook 線路協定（stdin 解析、路徑解析與 ASCII-safe JSON 輸出）。"""
import json
import os
import shlex
import sys
from typing import Any, Optional


class HookInputError(ValueError):
    """Hook stdin 或已知工具參數 schema 不符時拋出。"""


def read_hook_input() -> dict[str, Any]:
    """讀取原始 stdin UTF-8 位元組並驗證為頂層 JSON 物件。"""
    raw = sys.stdin.buffer.read()
    try:
        text = raw.decode("utf-8")
        data = json.loads(text)
    except (UnicodeDecodeError, json.JSONDecodeError, ValueError) as exc:
        raise HookInputError(f"無法解析 hook 輸入 JSON：{exc}") from exc
    if not isinstance(data, dict):
        raise HookInputError("hook 輸入必須是 JSON 物件")
    return data


def resolve_project_dir(data: dict[str, Any]) -> str:
    """依 ANTIGRAVITY_PROJECT_DIR → workspacePaths[0] → cwd → os.getcwd() 解析專案根目錄。"""
    env_dir = os.environ.get("ANTIGRAVITY_PROJECT_DIR", "").strip()
    if env_dir:
        return env_dir
    if isinstance(data, dict):
        ws_paths = data.get("workspacePaths")
        if isinstance(ws_paths, list) and ws_paths:
            first = ws_paths[0]
            if isinstance(first, str) and first.strip():
                return first
        cwd = data.get("cwd")
        if isinstance(cwd, str) and cwd.strip():
            return cwd
    return os.getcwd()


def extract_tool_call(data: dict[str, Any]) -> tuple[str, dict[str, Any]]:
    """從 PreToolUse payload 取出 (tool_name, args)，結構異常即拋出 HookInputError。"""
    if not isinstance(data, dict):
        raise HookInputError("hook 輸入必須是物件")
    tool_call = data.get("toolCall")
    if not isinstance(tool_call, dict):
        raise HookInputError("toolCall 必須是物件")
    tool_name = tool_call.get("name")
    if not isinstance(tool_name, str) or not tool_name:
        raise HookInputError("toolCall.name 必須是非空字串")
    args = tool_call.get("args")
    if args is None:
        return tool_name, {}
    if not isinstance(args, dict):
        raise HookInputError("toolCall.args 必須是物件")
    return tool_name, args


def is_subagent(data: dict[str, Any]) -> bool:
    """conversationId 與 rootConversationId 皆存在且不相等時，判定為子代理 session。"""
    if not isinstance(data, dict):
        return False
    conv_id = data.get("conversationId")
    root_id = data.get("rootConversationId")
    return (
        isinstance(conv_id, str)
        and isinstance(root_id, str)
        and bool(conv_id)
        and bool(root_id)
        and conv_id != root_id
    )


def human_shell_quote(value: str) -> str:
    """產生可貼到人類終端的字面參數，避免專案路徑被 shell 解譯。"""
    if os.name == "nt":
        return "'" + value.replace("'", "''") + "'"
    return shlex.quote(value)


def emit_json(payload: dict[str, Any]) -> None:
    """輸出 ASCII-safe JSON 至 stdout 並以 0 結束。"""
    sys.stdout.write(json.dumps(payload, ensure_ascii=True) + "\n")
    sys.stdout.flush()
    sys.exit(0)


def emit_pre_tool_allow(
    reason: Optional[str] = None,
    overwrite: Optional[dict[str, Any]] = None,
) -> None:
    payload: dict[str, Any] = {"decision": "allow"}
    if reason:
        payload["reason"] = reason
    if overwrite is not None:
        payload["overwrite"] = overwrite
    emit_json(payload)


def emit_pre_tool_deny(reason: str) -> None:
    emit_json({"decision": "deny", "reason": reason})


def emit_pre_invocation_terminate(user_message: str) -> None:
    emit_json({
        "injectSteps": [{"errorMessage": {"userMessage": user_message}}],
        "terminationBehavior": "terminate",
    })


def emit_session_inject(system_message: str) -> None:
    emit_json({
        "injectSteps": [{"systemMessage": {"systemMessage": system_message}}]
    })


def emit_noop() -> None:
    emit_json({})
