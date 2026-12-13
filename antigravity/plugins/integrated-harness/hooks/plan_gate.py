#!/usr/bin/env python3
"""PreToolUse hook：拆解文件＋修改範圍＋人類 SHA-256 核准＋政策防竄改關卡。"""
import hashlib
import json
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
from readonly_bash_rules import is_read_only_bash

PLAN_PATH = os.path.join(".antigravity", "guardrail", "plan", "decomposition.md")
APPROVAL_PATH = os.path.join(".antigravity", "guardrail", ".plan_approved")
POLICY_PATH = os.path.join(".antigravity", "guardrail", "orchestration-policy.md")
APPROVAL_TTL_SECONDS = 3600

APPROVAL_MODES = {"strict", "standard", "light"}
APPROVAL_MODE_PATTERN = re.compile(
    r"(?m)^[ \t]*-[ \t]+Approval Mode[：:][ \t]*(strict|standard|light)[ \t]*$"
)
STRICT_BASH_ALLOWLIST_HEADER = "## Strict Bash 測試與建置 Allowlist"
POLICY_LIST_ITEM_PATTERN = re.compile(r"^[ \t]*-[ \t]+`([^`]+)`[ \t]*$")
ENV_ASSIGNMENT_PATTERN = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*=")
PROTECTED_DIR_SEGMENT_PATTERN = re.compile(
    r"\.(?:antigravity|agents)(?![A-Za-z0-9_-])"
)
REQUIRED_MARKERS = ("## 已知資訊", "## 缺少的資訊", "【假設】")
SCOPE_HEADER = "## 允許修改範圍"
# 允許修改範圍段落遇到任何 Markdown 標題即結束；只認 `## ` 時，`### ` 子標題會被當成
# 不合格清單項目而讓整份範圍失效。提前結束只會讓範圍更小（fail closed）。
MARKDOWN_HEADING_PATTERN = re.compile(r"^#{1,6}(?:[ \t]|$)")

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
UNSAFE_SHELL_PATTERN = re.compile(
    r"[;&|><`\n\r*?\[\]]|\$\(|\btee\b|\bxargs\b|-(?:delete|exec|execdir|ok|okdir|fprint|fprintf|fls)\b"
)


def normalized_target(raw_path: str, base_dir: str) -> str:
    if not raw_path:
        return ""
    return os.path.normpath(raw_path if os.path.isabs(raw_path) else os.path.join(base_dir, raw_path))


def exact_path(root: str, relative: str) -> str:
    return os.path.normpath(os.path.join(root, relative))


def personal_policy_path() -> str:
    home = os.environ.get("HOME") or os.path.expanduser("~")
    return os.path.join(home, ".gemini", "guardrail", "orchestration-policy.md")


def bundled_policy_path() -> str:
    return os.path.join(
        os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
        "orchestration-policy.md",
    )


def resolve_policy_path(root: str) -> str:
    """專案政策檔優先；不存在時依序 fallback 至個人層級與 plugin 內附範本。"""
    project_policy = exact_path(root, POLICY_PATH)
    if os.path.exists(project_policy):
        return project_policy
    personal = personal_policy_path()
    if os.path.isfile(personal):
        return personal
    bundled = bundled_policy_path()
    if os.path.isfile(bundled):
        return bundled
    return project_policy


def approval_mode(root: str) -> str:
    try:
        with open(resolve_policy_path(root), encoding="utf-8") as handle:
            content = handle.read()
    except (OSError, UnicodeDecodeError):
        return "strict"
    match = APPROVAL_MODE_PATTERN.search(content)
    mode = match.group(1) if match else "strict"
    return mode if mode in APPROVAL_MODES else "strict"


def parse_strict_bash_allowlist(root: str) -> tuple[list[list[str]], str]:
    try:
        with open(resolve_policy_path(root), encoding="utf-8") as handle:
            lines = handle.read().splitlines()
    except (OSError, UnicodeDecodeError) as exc:
        return [], f"無法讀取 strict Bash allowlist：{exc}。"
    try:
        start = lines.index(STRICT_BASH_ALLOWLIST_HEADER) + 1
    except ValueError:
        return [], "政策檔缺少 strict Bash 測試與建置 allowlist。"
    prefixes: list[list[str]] = []
    for line in lines[start:]:
        if line.startswith("## "):
            break
        if not line.strip():
            continue
        match = POLICY_LIST_ITEM_PATTERN.fullmatch(line)
        if not match:
            return [], "strict Bash allowlist 必須使用反引號 Markdown 清單。"
        if UNSAFE_SHELL_PATTERN.search(match.group(1)):
            return [], "strict Bash allowlist 不得包含 shell operator 或 redirect。"
        try:
            tokens = shlex.split(match.group(1))
        except ValueError:
            return [], "strict Bash allowlist 包含無法解析的命令。"
        if not tokens or ENV_ASSIGNMENT_PATTERN.match(tokens[0]):
            return [], "strict Bash allowlist 只能列出單一命令前綴。"
        prefixes.append(tokens)
    if not prefixes:
        return [], "strict Bash allowlist 至少需要一個測試或建置命令。"
    return prefixes, ""


def strict_bash_allowed(command: str, root: str, prefixes: list[list[str]]) -> bool:
    if not command.strip() or UNSAFE_SHELL_PATTERN.search(command):
        return False
    try:
        tokens = shlex.split(command)
    except ValueError:
        return False
    if not tokens or ENV_ASSIGNMENT_PATTERN.match(tokens[0]):
        return False
    for prefix in prefixes:
        if prefix == ["bash", "tests/"]:
            if len(tokens) < 2 or tokens[0] != "bash":
                continue
            tests_root = os.path.realpath(os.path.join(root, "tests"))
            script = tokens[1]
            if os.path.isabs(script):
                continue
            candidate = os.path.realpath(os.path.join(root, script))
            try:
                if os.path.commonpath([tests_root, candidate]) == tests_root:
                    return True
            except ValueError:
                continue
        elif tokens[:len(prefix)] == prefix:
            return True
    return False


def strict_git_write_tokens(command: str) -> Optional[list[str]]:
    if UNSAFE_SHELL_PATTERN.search(command):
        return None
    try:
        tokens = shlex.split(command)
    except ValueError:
        return None
    if len(tokens) >= 2 and tokens[0] == "git" and tokens[1] in {"add", "commit"}:
        return tokens
    return None


def check_git_write(tokens: list[str], root: str, scopes: list[tuple[str, bool]]) -> str:
    args = tokens[2:]
    if tokens[1] == "commit":
        has_message = False
        index = 0
        while index < len(args):
            arg = args[index]
            if arg in {"-m", "--message"}:
                if index + 1 >= len(args):
                    return f"git 規則：{arg} 缺少訊息內容。"
                has_message = True
                index += 2
                continue
            if arg.startswith("--message="):
                has_message = True
                index += 1
                continue
            return f"git 規則：git commit 只允許 -m／--message，不得使用 {arg}。"
        if not has_message:
            return "git 規則：git commit 至少需要一個 -m 訊息。"
        return ""

    paths: list[str] = []
    for index, arg in enumerate(args):
        if arg == "--":
            paths.extend(args[index + 1:])
            break
        if arg.startswith("-"):
            return f"git 規則：git add 不得使用選項 {arg}；只能列出允許修改範圍內的路徑。"
        paths.append(arg)
    if not paths:
        return "git 規則：git add 至少需要一個路徑。"
    root_real = os.path.realpath(root)
    for raw in paths:
        if not raw or raw.startswith(":") or os.path.isabs(raw):
            return f"git 規則：git add 只接受專案內的相對路徑：{raw or '<空白>'}。"
        target = os.path.realpath(os.path.join(root_real, raw))
        if not target_in_scope(target, scopes):
            return f"git 規則：git add 路徑不在計畫允許修改範圍：{raw}。"
    return ""


def parse_scopes(content: str, root: str) -> tuple[list[tuple[str, bool]], str]:
    lines = content.splitlines()
    try:
        start = lines.index(SCOPE_HEADER) + 1
    except ValueError:
        return [], f"拆解文件缺少必要標記：{SCOPE_HEADER}。"

    scopes: list[tuple[str, bool]] = []
    root_real = os.path.realpath(root)
    for line in lines[start:]:
        if MARKDOWN_HEADING_PATTERN.match(line):
            break
        stripped = line.strip()
        if not stripped:
            continue
        if not stripped.startswith("- "):
            return [], "允許修改範圍必須使用 Markdown 清單。"
        item = stripped[2:].strip()
        if item.startswith("`"):
            closing = item.find("`", 1)
            if closing < 0 or "`" in item[closing + 1:]:
                return [], "允許修改範圍的反引號格式無效。"
            raw = item[1:closing].strip()
        else:
            if "`" in item:
                return [], "允許修改範圍的反引號格式無效。"
            raw = item
        is_directory = raw.endswith("/")
        if not raw or os.path.isabs(raw) or any(char in raw for char in "*?[]"):
            return [], f"無效的允許修改範圍：{raw or '<空白>'}。"
        resolved = os.path.realpath(os.path.join(root_real, raw))
        try:
            inside_root = os.path.commonpath([root_real, resolved]) == root_real
        except ValueError:
            inside_root = False
        if not inside_root:
            return [], f"允許修改範圍不得離開專案：{raw}。"
        scopes.append((resolved, is_directory))
    if not scopes:
        return [], "允許修改範圍至少需要一個路徑。"
    return scopes, ""


def target_in_scope(target: str, scopes: list[tuple[str, bool]]) -> bool:
    for allowed, is_directory in scopes:
        if not is_directory and target == allowed:
            return True
        if is_directory:
            try:
                if os.path.commonpath([allowed, target]) == allowed:
                    return True
            except ValueError:
                continue
    return False


def _is_within(target_real: str, base_real: str) -> bool:
    try:
        return os.path.commonpath([base_real, target_real]) == base_real
    except ValueError:
        return False


def check_plan(root: str, mode: str) -> tuple[bool, str, list[tuple[str, bool]]]:
    path = exact_path(root, PLAN_PATH)
    if os.path.islink(path):
        return False, f"拆解文件不得為符號連結：{PLAN_PATH}。", []
    try:
        with open(path, encoding="utf-8") as handle:
            content = handle.read()
    except FileNotFoundError:
        return False, f"找不到拆解文件 {PLAN_PATH}。", []
    except (OSError, UnicodeDecodeError) as exc:
        return False, f"無法讀取拆解文件：{exc}。", []
    missing = [marker for marker in REQUIRED_MARKERS if marker not in content]
    if missing:
        return False, f"拆解文件缺少必要標記：{'、'.join(missing)}。", []
    if mode == "light":
        return True, "", []
    scopes, reason = parse_scopes(content, root)
    return not reason, reason, scopes


def plan_digest(path: str) -> str:
    with open(path, "rb") as handle:
        return hashlib.sha256(handle.read()).hexdigest()


def check_approval(root: str) -> tuple[bool, str]:
    approval = exact_path(root, APPROVAL_PATH)
    plan = exact_path(root, PLAN_PATH)
    if os.path.islink(approval) or os.path.islink(plan):
        return False, "核准紀錄與拆解文件不得為符號連結。"
    if not os.path.isfile(approval):
        return False, "尚未取得人類核准。"
    try:
        with open(approval, encoding="utf-8") as handle:
            record = json.load(handle)
        approved_at = float(record["approved_at"])
        approved_digest = record["plan_sha256"]
        current_digest = plan_digest(plan)
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError) as exc:
        return False, f"無法驗證核准狀態：{exc}。"
    if approved_digest != current_digest:
        return False, "拆解文件與核准版本不一致，必須重新核准。"
    if approved_at > time.time() + 60:
        return False, "核准時間無效。"
    if time.time() - approved_at > APPROVAL_TTL_SECONDS:
        return False, "人類核准已超過 60 分鐘。"
    return True, ""


def _validate_shell_command(command: str, root: str, mode: str) -> Optional[str]:
    if ".plan_approved" in command:
        return "核准旗標只能由人類在自己的終端機操作，模型不得自我核准或撤銷。"
    if is_read_only_bash(command):
        return None
    git_tokens = strict_git_write_tokens(command) if mode == "strict" else None
    if git_tokens is None and PROTECTED_DIR_SEGMENT_PATTERN.search(command):
        return ".antigravity 與 .agents 管理檔只能由人類或受管制的檔案工具修改；不得透過終端指令變更。"
    if mode == "strict":
        prefixes, reason = parse_strict_bash_allowlist(root)
        if reason or not strict_bash_allowed(command, root, prefixes):
            detail = reason or "命令不在 strict 測試與建置 allowlist。"
            return f"strict 模式禁止一般終端指令：{detail}"
        if git_tokens is not None:
            passed, reason, scopes = check_plan(root, mode)
            if not passed:
                return f"計畫閘門：{reason} 請先完成任務拆解。"
            git_reason = check_git_write(git_tokens, root, scopes)
            if git_reason:
                return git_reason
    return "__NEEDS_GATE__"


def _user_antigravity_dirs() -> tuple[str, ...]:
    home = os.environ.get("HOME") or os.path.expanduser("~")
    return (
        os.path.realpath(os.path.join(home, ".gemini", "antigravity")),
        os.path.realpath(os.path.join(home, ".gemini", "guardrail")),
    )


def _contains_protected_text(value: Any) -> bool:
    if isinstance(value, str):
        return ".plan_approved" in value or bool(PROTECTED_DIR_SEGMENT_PATTERN.search(value)) or ".gemini" in value
    if isinstance(value, dict):
        return any(_contains_protected_text(item) for item in value.values())
    if isinstance(value, list):
        return any(_contains_protected_text(item) for item in value)
    return False


def _handle_apply_edits(
    apply_args: dict[str, Any], root_real: str, mode: str
) -> tuple[list[str], bool, Optional[str]]:
    edits = apply_args.get("edits")
    if not isinstance(edits, list) or not edits:
        raise HookInputError("mcp_agy-fast_fast_apply_edits.edits 必須是非空清單")
    base_dir = (
        os.path.realpath(apply_args["cwd"])
        if isinstance(apply_args.get("cwd"), str) and apply_args["cwd"]
        else root_real
    )
    targets: list[str] = []
    for entry in edits:
        if not isinstance(entry, dict) or not isinstance(entry.get("path"), str) or not entry["path"]:
            raise HookInputError("mcp_agy-fast_fast_apply_edits.edits[].path 必須是非空文字")
        targets.append(os.path.realpath(normalized_target(entry["path"], base_dir)))
    verify = apply_args.get("verify")
    if verify is not None and not isinstance(verify, str):
        raise HookInputError("mcp_agy-fast_fast_apply_edits.verify 必須是文字")
    has_verify = isinstance(verify, str) and bool(verify.strip())
    if has_verify:
        if isinstance(apply_args.get("cwd"), str) and apply_args["cwd"] and not _is_within(base_dir, root_real):
            return targets, True, "計畫閘門：verify 命令執行目錄不得離開專案根目錄。"
        shell_verdict = _validate_shell_command(verify, root_real, mode)
        if shell_verdict not in (None, "__NEEDS_GATE__"):
            return targets, True, shell_verdict
    return targets, has_verify, None


def _handle_run_checks(checks_args: dict[str, Any], root_real: str, mode: str) -> Optional[str]:
    commands = checks_args.get("commands")
    if not isinstance(commands, list) or not commands:
        raise HookInputError("mcp_agy-fast_fast_run_checks.commands 必須是非空清單")
    top_cwd = checks_args.get("cwd")
    if isinstance(top_cwd, str) and top_cwd and not _is_within(os.path.realpath(top_cwd), root_real):
        return "計畫閘門：命令執行目錄不得離開專案根目錄。"
    for item in commands:
        if not isinstance(item, dict) or not isinstance(item.get("command"), str):
            raise HookInputError("mcp_agy-fast_fast_run_checks.commands[].command 必須是文字")
        item_cwd = item.get("cwd")
        if isinstance(item_cwd, str) and item_cwd and not _is_within(os.path.realpath(item_cwd), root_real):
            return "計畫閘門：命令執行目錄不得離開專案根目錄。"
        shell_verdict = _validate_shell_command(item["command"], root_real, mode)
        if shell_verdict not in (None, "__NEEDS_GATE__"):
            return shell_verdict
    return None


def check(data: dict[str, Any]) -> Optional[str]:
    """回傳攔截原因；None 表示放行。已知工具 schema 不符時拋出 HookInputError。"""
    tool_name, args = extract_tool_call(data)
    root = resolve_project_dir(data)
    root_real = os.path.realpath(root)

    approval = os.path.realpath(exact_path(root_real, APPROVAL_PATH))
    plan = os.path.realpath(exact_path(root_real, PLAN_PATH))
    guardrail_dir = os.path.realpath(exact_path(root_real, os.path.join(".antigravity", "guardrail")))
    policies = {
        os.path.realpath(exact_path(root_real, POLICY_PATH)),
        os.path.realpath(personal_policy_path()),
        os.path.realpath(bundled_policy_path()),
    }
    agents_hooks = os.path.realpath(exact_path(root_real, os.path.join(".agents", "hooks.json")))
    agents_plugins = os.path.realpath(exact_path(root_real, os.path.join(".agents", "plugins")))
    user_dirs = _user_antigravity_dirs()

    if tool_name in PRE_PLAN_SAFE_TOOLS:
        return None
    if tool_name == "manage_task" and args.get("Action") in {"list", "status"}:
        return None
    if tool_name == "manage_subagents" and args.get("Action") == "list":
        return None
    if tool_name == "swarm" and args.get("action") in {"status", "models"}:
        return None

    mode = approval_mode(root_real)
    targets: list[str] = []
    has_verify = False

    if tool_name == "run_command":
        command = args.get("CommandLine")
        if not isinstance(command, str):
            raise HookInputError("run_command.CommandLine 必須是文字")
        shell_verdict = _validate_shell_command(command, root_real, mode)
        if shell_verdict != "__NEEDS_GATE__":
            return shell_verdict

    elif tool_name == "mcp_agy-fast_fast_run_checks":
        verdict = _handle_run_checks(args, root_real, mode)
        if verdict is not None:
            return verdict

    elif tool_name == "manage_task":
        if args.get("Action") == "send_input":
            text = args.get("Input")
            if not isinstance(text, str):
                raise HookInputError("manage_task(send_input).Input 必須是文字")
            if ".plan_approved" in text or PROTECTED_DIR_SEGMENT_PATTERN.search(text):
                return "計畫閘門：不得透過 manage_task 操作核准旗標或受保護管理檔。"
            if mode == "strict":
                return "strict 模式禁止透過 manage_task(send_input) 執行未列於 allowlist 的指令。"

    elif tool_name in {"write_file", "edit_file"}:
        raw_path = args.get("Path")
        if not isinstance(raw_path, str) or not raw_path:
            raise HookInputError(f"{tool_name}.Path 必須是非空文字")
        targets.append(os.path.realpath(normalized_target(raw_path, root_real)))

    elif tool_name == "mcp_agy-fast_fast_apply_edits":
        targets, has_verify, verdict = _handle_apply_edits(args, root_real, mode)
        if verdict is not None:
            return verdict

    elif tool_name == "call_mcp_tool":
        arguments = args.get("Arguments")
        if arguments is not None and not isinstance(arguments, dict):
            raise HookInputError("call_mcp_tool.Arguments 必須是物件")
        if isinstance(arguments, dict):
            mcp_tool = args.get("ToolName", "")
            if mcp_tool in {"apply_edits", "fast_apply_edits"} or "edits" in arguments:
                targets, has_verify, verdict = _handle_apply_edits(arguments, root_real, mode)
                if verdict is not None:
                    return verdict
            elif mcp_tool in {"run_checks", "fast_run_checks"} or "commands" in arguments:
                verdict = _handle_run_checks(arguments, root_real, mode)
                if verdict is not None:
                    return verdict
            elif _contains_protected_text(arguments):
                return "計畫閘門：不得透過 call_mcp_tool 操作核准旗標或受保護管理檔。"

    elif tool_name == "run_workflow":
        if _contains_protected_text(args):
            return "計畫閘門：不得透過 run_workflow 操作核准旗標或受保護管理檔。"
        if mode == "strict":
            return "strict 模式禁止執行任意 Python 的 run_workflow，以免繞過測試／建置 allowlist 與修改範圍。"

    for target in targets:
        if target == approval:
            return "核准旗標只能由人類操作。"
        if target in policies:
            return "編排政策檔只能由人類修改，模型不得變更核准模式或授權門檻。"
        if target == agents_hooks or _is_within(target, agents_plugins):
            return ".agents/hooks.json 與 .agents/plugins/ 只能由人類或安裝腳本修改。"
        if any(_is_within(target, user_dir) for user_dir in user_dirs):
            return "使用者層級 Antigravity 設定與護欄檔只能由人類操作。"
        if _is_within(target, guardrail_dir) and target != plan:
            return ".antigravity/guardrail/ 管理檔只能由人類操作，模型不得修改。"

    if targets and not has_verify and all(target == plan for target in targets):
        return None

    passed, reason, scopes = check_plan(root_real, mode)
    if not passed:
        return f"計畫閘門：{reason} 請先完成任務拆解。"
    if targets and mode != "light":
        for target in targets:
            if not target_in_scope(target, scopes):
                return "計畫閘門：目標不在計畫允許修改範圍。"
    if mode in {"standard", "light"}:
        return None

    passed, reason = check_approval(root_real)
    if not passed:
        approve_script = os.path.join(os.path.dirname(os.path.abspath(__file__)), "approve_plan.py")
        command = (
            f"python3 {human_shell_quote(approve_script)} "
            f"--project-dir {human_shell_quote(root_real)}"
        )
        return (
            f"計畫閘門：{reason} 請由人類審查計畫後執行 "
            f"`{command}`。（Windows 環境無 python3 時改用 python）"
            "AI 回覆使用者時必須完整照錄上述可複製命令，不得只說需要核准、改用相對路徑或 placeholder。"
            "若不需要每次都人工核准，可請人類將 "
            f"`{human_shell_quote(exact_path(root_real, POLICY_PATH))}` 的 "
            "`Approval Mode` 改為 `standard`（仍需拆解與允許修改範圍）或 "
            "`light`（僅需拆解）。"
        )
    return None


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
