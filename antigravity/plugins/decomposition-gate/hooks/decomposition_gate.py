#!/usr/bin/env python3
"""
PreToolUse hook: Antigravity CLI Decomposition Gate.

在 .antigravity/guardrail/plan/decomposition.md 完成必要拆解標記前，
封鎖寫入工具、具寫入意圖的 run_command 及高風險執行／MCP 工具。
"""
import os
import re
import shlex
import sys
from typing import Any, Optional

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from hook_protocol import (
    HookInputError,
    emit_pre_tool_allow,
    emit_pre_tool_deny,
    extract_tool_call,
    read_hook_input,
    resolve_project_dir,
)

GATE_FILE_RELATIVE_PATH = os.path.join(".antigravity", "guardrail", "plan", "decomposition.md")
GATE_BYPASS_RELATIVE_PATH = os.path.join(".antigravity", "guardrail", "plan", ".gate_disabled")
GATE_BYPASS_BASENAME = ".gate_disabled"
REQUIRED_MARKERS = ("## 已知資訊", "## 缺少的資訊", "【假設】")

FILE_EDIT_TOOLS = {"write_file", "edit_file"}
SAFE_READ_TOOLS = {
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

WRITE_INTENT_PATTERNS = (
    ("redirection", re.compile(r">{1,2}")),
    ("file-mutation", re.compile(r"(?:^|[|;&]\s*)(?:sudo\s+)?(rm|mv|cp|mkdir|touch)\b")),
    ("sed-in-place", re.compile(r"\bsed\b[^|;&]*\s-[a-zA-Z]*i")),
    ("write-flag", re.compile(r"(?:^|\s)--(?:output|in-place)(?:[=\s]|$)")),
)
REDIRECT_NOISE_PATTERN = re.compile(r"\d?>{1,2}\s*(?:/dev/null|/dev/stderr)|\d?>&\d")


def resolve_under_project(project_dir: str, raw_path: str) -> str:
    root_real = os.path.realpath(project_dir)
    candidate = raw_path if os.path.isabs(raw_path) else os.path.join(root_real, raw_path)
    return os.path.realpath(candidate)


def is_within_dir(target_real: str, base_real: str) -> bool:
    try:
        return os.path.commonpath([base_real, target_real]) == base_real
    except ValueError:
        return False


def _contains_bypass_name(value: Any) -> bool:
    if isinstance(value, str):
        return GATE_BYPASS_BASENAME in value.replace("\\", "/")
    if isinstance(value, dict):
        return any(_contains_bypass_name(v) for v in value.values())
    if isinstance(value, list):
        return any(_contains_bypass_name(v) for v in value)
    return False


def targets_bypass_file(tool_name: str, args: dict[str, Any]) -> bool:
    if tool_name in FILE_EDIT_TOOLS:
        path = args.get("Path", "")
        return isinstance(path, str) and GATE_BYPASS_BASENAME in path.replace("\\", "/")
    if tool_name == "mcp_agy-fast_fast_apply_edits":
        edits = args.get("edits")
        if isinstance(edits, list):
            return any(
                isinstance(e, dict)
                and isinstance(e.get("path"), str)
                and GATE_BYPASS_BASENAME in e["path"].replace("\\", "/")
                for e in edits
            )
        return False
    if tool_name == "run_command":
        cmd = args.get("CommandLine", "")
        return isinstance(cmd, str) and GATE_BYPASS_BASENAME in cmd
    if tool_name in {"manage_task", "run_workflow", "mcp_agy-fast_fast_run_checks", "call_mcp_tool"}:
        return _contains_bypass_name(args)
    return False


def check_gate(project_dir: str) -> tuple[bool, str]:
    bypass_path = os.path.join(project_dir, GATE_BYPASS_RELATIVE_PATH)
    if os.path.isfile(bypass_path):
        return True, "Gate bypass file present"

    gate_path = os.path.join(project_dir, GATE_FILE_RELATIVE_PATH)
    if not os.path.isfile(gate_path):
        return False, (
            f"Plan gate: 找不到拆解產出物 .antigravity/guardrail/plan/decomposition.md。"
            "請先完成思考協定第一階段（拆解），將結果寫入該檔案後再進行修改。"
            "檔案須包含：## 已知資訊、## 缺少的資訊、以及至少一個【假設】標記。"
        )

    try:
        with open(gate_path, "r", encoding="utf-8") as handle:
            content = handle.read()
    except (OSError, UnicodeDecodeError) as exc:
        return False, f"Plan gate: 無法讀取拆解檔案（{exc}）。"

    missing_markers = [marker for marker in REQUIRED_MARKERS if marker not in content]
    if missing_markers:
        return False, (
            "Plan gate: 拆解產出物不完整，缺少必要標記："
            f"{'、'.join(missing_markers)}。請補齊後再進行修改。"
        )
    return True, "Decomposition artifact verified"


def is_plan_dir_only_bash(command: str, project_dir: str) -> bool:
    if not isinstance(command, str) or re.search(r"[;&|`\n\r]|\$\(", command):
        return False
    normalized = REDIRECT_NOISE_PATTERN.sub(" ", command).strip()
    if not normalized:
        return False
    plan_dir_real = os.path.realpath(
        os.path.join(os.path.realpath(project_dir), ".antigravity", "guardrail", "plan")
    )

    cmd_for_tokens = normalized
    if ">" in normalized:
        redirect_targets = re.findall(r">{1,2}\s*([^\s;&|<>]+)", normalized)
        if not redirect_targets:
            return False
        if not all(
            is_within_dir(resolve_under_project(project_dir, target.strip("'\"")), plan_dir_real)
            for target in redirect_targets
        ):
            return False
        cmd_for_tokens = re.sub(r"\d?>{1,2}\s*[^\s;&|<>]+", " ", normalized).strip()
        if not any(
            pattern.search(cmd_for_tokens)
            for rule_name, pattern in WRITE_INTENT_PATTERNS
            if rule_name != "redirection"
        ):
            return True

    try:
        tokens = shlex.split(cmd_for_tokens, posix=True)
    except ValueError:
        return False
    if not tokens:
        return False
    cmd_name = os.path.basename(tokens[0])
    positional = [arg for arg in tokens[1:] if not arg.startswith("-")]
    flags = [arg for arg in tokens[1:] if arg.startswith("-")]
    if cmd_name == "cp":
        if any(f.startswith("-t") or f.startswith("--target-directory") for f in flags):
            return False
        return len(positional) >= 2 and is_within_dir(
            resolve_under_project(project_dir, positional[-1]), plan_dir_real
        )
    if cmd_name == "mv":
        if any(f.startswith("-t") or f.startswith("--target-directory") for f in flags):
            return False
        return len(positional) >= 2 and all(
            is_within_dir(resolve_under_project(project_dir, arg), plan_dir_real)
            for arg in positional
        )
    if cmd_name in {"mkdir", "touch"}:
        return len(positional) >= 1 and all(
            is_within_dir(resolve_under_project(project_dir, arg), plan_dir_real)
            for arg in positional
        )
    return False


def detect_bash_write_intent(command: str, project_dir: str) -> Optional[str]:
    if is_plan_dir_only_bash(command, project_dir):
        return None
    normalized_command = REDIRECT_NOISE_PATTERN.sub(" ", command)
    for rule_name, pattern in WRITE_INTENT_PATTERNS:
        if pattern.search(normalized_command):
            return rule_name
    return None


def _is_decomposition_self_edit(tool_name: str, args: dict[str, Any], project_dir: str) -> bool:
    gate_raw = os.path.join(os.path.realpath(project_dir), GATE_FILE_RELATIVE_PATH)
    if os.path.islink(gate_raw):
        return False
    gate_real = os.path.realpath(gate_raw)

    if tool_name in FILE_EDIT_TOOLS:
        target = args.get("Path")
        if not isinstance(target, str) or not target:
            return False
        return resolve_under_project(project_dir, target) == gate_real

    if tool_name == "mcp_agy-fast_fast_apply_edits":
        edits = args.get("edits")
        if not isinstance(edits, list) or not edits:
            return False
        base_dir = args.get("cwd") if isinstance(args.get("cwd"), str) and args.get("cwd") else project_dir
        for entry in edits:
            if not isinstance(entry, dict) or not isinstance(entry.get("path"), str) or not entry["path"]:
                return False
            if resolve_under_project(base_dir, entry["path"]) != gate_real:
                return False
        return True
    return False


def check(data: dict[str, Any]) -> Optional[str]:
    """回傳 deny 原因；None 表示放行。"""
    tool_name, args = extract_tool_call(data)

    if targets_bypass_file(tool_name, args):
        return (
            "逃生口 .antigravity/guardrail/plan/.gate_disabled 只能由人類在自己的終端機建立；"
            "模型不得透過寫入工具或終端指令自建以停用拆解閘門。"
        )

    project_dir = resolve_project_dir(data)

    if tool_name in SAFE_READ_TOOLS:
        return None
    if tool_name == "manage_task" and args.get("Action") in {"list", "status"}:
        return None
    if tool_name == "manage_subagents" and args.get("Action") == "list":
        return None

    if tool_name in FILE_EDIT_TOOLS or tool_name == "mcp_agy-fast_fast_apply_edits":
        if _is_decomposition_self_edit(tool_name, args, project_dir):
            return None
        matched_rule = "file-editing-tool"
    elif tool_name == "run_command":
        command = args.get("CommandLine")
        if not isinstance(command, str):
            raise HookInputError("run_command.CommandLine 必須是文字")
        matched_rule = detect_bash_write_intent(command, project_dir)
        if matched_rule is None:
            return None
    elif tool_name in {"manage_task", "run_workflow", "mcp_agy-fast_fast_run_checks", "call_mcp_tool"}:
        matched_rule = tool_name
    else:
        return None

    passed, reason = check_gate(project_dir)
    if passed:
        return None
    return f"{reason}（觸發規則：{matched_rule}）"


def main() -> None:
    try:
        data = read_hook_input()
        reason = check(data)
    except HookInputError as exc:
        print(f"decomposition_gate: {exc}", file=sys.stderr)
        emit_pre_tool_deny(f"Plan gate: hook 輸入異常，保守攔截（{exc}）。")
    if reason is not None:
        emit_pre_tool_deny(reason)
    emit_pre_tool_allow()


if __name__ == "__main__":
    main()
