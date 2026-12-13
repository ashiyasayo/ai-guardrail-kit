#!/usr/bin/env python3
"""
plan_gate.py — Antigravity harness 計畫閘門 hook（人類終端機限時核准）。

未取得有效 .antigravity/guardrail/.plan_approved（60 分鐘 TTL）前，
攔截一切寫入操作、非唯讀終端指令與高風險工具，並保護核准旗標及設定目錄不被模型竄改。
"""
import os
import re
import shlex
import sys
import time
from typing import Any, Optional

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from hook_protocol import (
    HookInputError,
    emit_pre_tool_allow,
    emit_pre_tool_deny,
    extract_tool_call,
    human_shell_quote,
    read_hook_input,
    resolve_project_dir,
)
from readonly_bash_rules import is_read_only_bash as _is_read_only_bash

APPROVAL_TTL_SECONDS = 3600
APPROVAL_FLAG_RELATIVE_PATH = os.path.join(".antigravity", "guardrail", ".plan_approved")

PROTECTED_SHELL_PATTERN = re.compile(
    r"\.plan_approved|\.antigravity(?![A-Za-z0-9_-])|\.agents(?![A-Za-z0-9_-])"
)

PRE_PLAN_SAFE_TOOLS = {
    "read_file",
    "search_web",
    "ask_question",
    "update_steps",
    "exit_plan_mode",
    "enter_plan_mode",
    "list_resources",
    "read_resource",
    "mcp_agy-fast_fast_batch_search",
    "mcp_agy-fast_fast_quick_outline",
    "mcp_agy-fast_fast_read_slices",
}


def is_approval_valid(flag_path: str) -> bool:
    if os.path.islink(flag_path) or not os.path.isfile(flag_path):
        return False
    age_seconds = time.time() - os.path.getmtime(flag_path)
    return -60 <= age_seconds <= APPROVAL_TTL_SECONDS


def is_read_only_bash(command: str) -> bool:
    return _is_read_only_bash(command, allow_echo=True)


def _resolve_target(raw_path: str, base_dir: str) -> str:
    candidate = raw_path if os.path.isabs(raw_path) else os.path.join(base_dir, raw_path)
    return os.path.realpath(os.path.normpath(candidate))


def _is_within(target_real: str, base_real: str) -> bool:
    try:
        return os.path.commonpath([base_real, target_real]) == base_real
    except ValueError:
        return False


def _user_antigravity_dirs() -> tuple[str, ...]:
    home = os.environ.get("HOME") or os.path.expanduser("~")
    return (
        os.path.realpath(os.path.join(home, ".gemini", "antigravity")),
        os.path.realpath(os.path.join(home, ".gemini", "guardrail")),
    )


def _is_protected_file(target_real: str, root_real: str) -> bool:
    guardrail_real = os.path.realpath(os.path.join(root_real, ".antigravity", "guardrail"))
    agents_hooks_real = os.path.realpath(os.path.join(root_real, ".agents", "hooks.json"))
    agents_plugins_real = os.path.realpath(os.path.join(root_real, ".agents", "plugins"))
    return (
        _is_within(target_real, guardrail_real)
        or target_real == agents_hooks_real
        or _is_within(target_real, agents_plugins_real)
        or any(_is_within(target_real, user_dir) for user_dir in _user_antigravity_dirs())
    )


def _contains_protected_shell(value: Any) -> bool:
    if isinstance(value, str):
        return bool(PROTECTED_SHELL_PATTERN.search(value))
    if isinstance(value, dict):
        return any(_contains_protected_shell(item) for item in value.values())
    if isinstance(value, list):
        return any(_contains_protected_shell(item) for item in value)
    return False


def _validate_apply_edits(apply_args: dict[str, Any], root_real: str) -> Optional[str]:
    edits = apply_args.get("edits")
    if not isinstance(edits, list) or not edits:
        raise HookInputError("mcp_agy-fast_fast_apply_edits.edits 必須是非空清單")
    base_dir = (
        os.path.realpath(apply_args["cwd"])
        if isinstance(apply_args.get("cwd"), str) and apply_args["cwd"]
        else root_real
    )
    for entry in edits:
        if not isinstance(entry, dict) or not isinstance(entry.get("path"), str) or not entry["path"]:
            raise HookInputError("mcp_agy-fast_fast_apply_edits.edits[].path 必須是非空文字")
        if _is_protected_file(_resolve_target(entry["path"], base_dir), root_real):
            return (
                "計畫閘門：核准旗標與 .agents／.antigravity／個人設定只能由人類在自己的終端機操作，"
                "模型不得透過批次編輯工具變更。"
            )
    verify = apply_args.get("verify")
    if verify is not None:
        if not isinstance(verify, str):
            raise HookInputError("mcp_agy-fast_fast_apply_edits.verify 必須是文字")
        if verify.strip():
            if not _is_within(base_dir, root_real):
                return "計畫閘門：verify 命令執行目錄不得離開專案根目錄。"
            if PROTECTED_SHELL_PATTERN.search(verify):
                return "計畫閘門：不得透過 verify 命令操作核准旗標或受保護管理檔。"
    return None


def _validate_run_checks(checks_args: dict[str, Any], root_real: str) -> Optional[str]:
    commands = checks_args.get("commands")
    if not isinstance(commands, list) or not commands:
        raise HookInputError("mcp_agy-fast_fast_run_checks.commands 必須是非空清單")
    top_cwd = checks_args.get("cwd")
    if isinstance(top_cwd, str) and top_cwd and not _is_within(os.path.realpath(top_cwd), root_real):
        return "計畫閘門：fast_run_checks 執行目錄不得離開專案根目錄。"
    for item in commands:
        if not isinstance(item, dict) or not isinstance(item.get("command"), str):
            raise HookInputError("mcp_agy-fast_fast_run_checks.commands[].command 必須是文字")
        item_cwd = item.get("cwd")
        if isinstance(item_cwd, str) and item_cwd and not _is_within(os.path.realpath(item_cwd), root_real):
            return "計畫閘門：fast_run_checks 執行目錄不得離開專案根目錄。"
        if PROTECTED_SHELL_PATTERN.search(item["command"]):
            return "計畫閘門：不得透過 fast_run_checks 操作核准旗標或受保護管理檔。"
    return None


def check(data: dict[str, Any]) -> Optional[str]:
    """回傳攔截原因；None 表示放行。已知工具 schema 不符時拋出 HookInputError。"""
    tool_name, args = extract_tool_call(data)
    root = resolve_project_dir(data)
    root_real = os.path.realpath(root)
    flag_path = os.path.join(root_real, APPROVAL_FLAG_RELATIVE_PATH)

    if tool_name in PRE_PLAN_SAFE_TOOLS:
        return None
    if tool_name == "manage_task" and args.get("Action") in {"list", "status"}:
        return None
    if tool_name == "manage_subagents" and args.get("Action") == "list":
        return None
    if tool_name == "swarm" and args.get("action") in {"status", "models"}:
        return None

    if tool_name == "run_command":
        command = args.get("CommandLine")
        if not isinstance(command, str):
            raise HookInputError("run_command.CommandLine 必須是文字")
        if ".plan_approved" in command:
            return (
                "計畫閘門：偵測到操作核准旗標檔的指令，已攔截。"
                "核准只能由人類在自己的終端機執行，模型不得自我核准。"
            )
        if is_read_only_bash(command):
            return None
        if PROTECTED_SHELL_PATTERN.search(command):
            return "計畫閘門：不得透過終端指令變更 .antigravity 或 .agents 受保護管理檔。"

    elif tool_name == "manage_task":
        if args.get("Action") == "send_input":
            text = args.get("Input")
            if not isinstance(text, str):
                raise HookInputError("manage_task(send_input).Input 必須是文字")
            if PROTECTED_SHELL_PATTERN.search(text):
                return "計畫閘門：不得透過 manage_task 操作核准旗標或受保護管理檔。"

    elif tool_name == "mcp_agy-fast_fast_run_checks":
        verdict = _validate_run_checks(args, root_real)
        if verdict is not None:
            return verdict

    elif tool_name in {"write_file", "edit_file"}:
        path = args.get("Path")
        if not isinstance(path, str) or not path:
            raise HookInputError(f"{tool_name}.Path 必須是非空文字")
        if _is_protected_file(_resolve_target(path, root_real), root_real):
            return (
                "計畫閘門：核准旗標與 .agents／.antigravity／個人設定只能由人類在自己的終端機操作，"
                "模型不得透過檔案工具建立、改寫或延長核准。"
            )

    elif tool_name == "mcp_agy-fast_fast_apply_edits":
        verdict = _validate_apply_edits(args, root_real)
        if verdict is not None:
            return verdict

    elif tool_name == "call_mcp_tool":
        arguments = args.get("Arguments")
        if arguments is not None and not isinstance(arguments, dict):
            raise HookInputError("call_mcp_tool.Arguments 必須是物件")
        if isinstance(arguments, dict):
            mcp_tool = args.get("ToolName", "")
            if mcp_tool in {"apply_edits", "fast_apply_edits"} or "edits" in arguments:
                verdict = _validate_apply_edits(arguments, root_real)
                if verdict is not None:
                    return verdict
            elif mcp_tool in {"run_checks", "fast_run_checks"} or "commands" in arguments:
                verdict = _validate_run_checks(arguments, root_real)
                if verdict is not None:
                    return verdict
            elif _contains_protected_shell(arguments):
                return "計畫閘門：不得透過 call_mcp_tool 操作核准旗標或受保護管理檔。"

    elif tool_name == "run_workflow":
        if _contains_protected_shell(args):
            return "計畫閘門：不得透過 run_workflow 操作核准旗標或受保護管理檔。"

    if is_approval_valid(flag_path):
        return None

    flag_dir = os.path.dirname(flag_path)
    approval_command = (
        f"mkdir -p {human_shell_quote(flag_dir)} && touch {human_shell_quote(flag_path)}"
    )
    return (
        "計畫閘門：本操作屬寫入性行為，但未偵測到有效的計畫核准。"
        "請先向人類提交執行計畫（任務分解、驗收標準、風險點），"
        f"由人類在其終端機執行 `{approval_command}` 核准後方可施作。"
        "AI 回覆使用者時必須完整照錄上述可複製命令，不得只說需要核准、改用相對路徑或 placeholder。"
        f"核准有效期為 {APPROVAL_TTL_SECONDS // 60} 分鐘。"
    )


def main() -> None:
    try:
        data = read_hook_input()
        reason = check(data)
    except HookInputError as exc:
        print(f"plan_gate: {exc}", file=sys.stderr)
        emit_pre_tool_deny(f"plan_gate: 已知工具 schema 不符：{exc}。")
    if reason is not None:
        emit_pre_tool_deny(reason)
    emit_pre_tool_allow()


if __name__ == "__main__":
    main()
