#!/usr/bin/env python3
import os
import re
import shlex
import sys
from pathlib import Path
from hook_protocol import deny, load_event, project_root
from approval import is_review_artifact_patch, require_approval
from readonly_bash_rules import codex_read_error

PLAN = ".codex/guardrail/plan/decomposition.md"
POLICY = ".codex/guardrail/orchestration-policy.md"
MARKERS = ("## 已知資訊", "## 缺少的資訊", "【假設】")
MODE = re.compile(r"^\s*-\s+Approval Mode[：:]\s*(strict|standard|light)\s*$", re.MULTILINE)
PATCH_PATH = re.compile(r"^\*\*\* (?:(?:Add|Update|Delete) File|Move to): (.+)$", re.MULTILINE)
UNSAFE = re.compile(
    r"[;&|><`\n\r*?\[\]]|\$\(|\btee\b|\bxargs\b|"
    r"-(?:delete|exec|execdir|ok|okdir|fprint|fprintf|fls)\b"
)
ENV_ASSIGNMENT = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*=")
GUARDRAIL_DIR_PATTERN = re.compile(r"(?:^|[/\\\s'\"=:])\.codex[/\\]guardrail(?![A-Za-z0-9_-])")

def section(text, heading):
    lines = text.splitlines()
    try: start = lines.index(heading) + 1
    except ValueError: return []
    values = []
    for line in lines[start:]:
        if line.startswith("## "): break
        if line.strip().startswith("- "): values.append(line.strip()[2:].strip().strip("`"))
    return values

def scope_section(text):
    lines = text.splitlines()
    try: start = lines.index("## 允許修改範圍") + 1
    except ValueError: return []
    values = []
    for line in lines[start:]:
        if line.startswith("## "): break
        stripped = line.strip()
        if not stripped.startswith("- "): continue
        item = stripped[2:].strip()
        if item.startswith("`"):
            closing = item.find("`", 1)
            if closing < 0 or "`" in item[closing + 1:]:
                deny("計畫閘門：允許修改範圍的反引號格式無效。")
            item = item[1:closing].strip()
        elif "`" in item:
            deny("計畫閘門：允許修改範圍的反引號格式無效。")
        values.append(item)
    return values

def personal_policy_path():
    codex_home = os.environ.get("CODEX_HOME")
    if codex_home:
        return Path(codex_home) / "guardrail/orchestration-policy.md"
    # Windows 的 Path.home() 不理會 HOME 環境變數，明確優先採用 HOME 以維持跨平台一致
    home = os.environ.get("HOME")
    return (Path(home) if home else Path.home()) / ".codex/guardrail/orchestration-policy.md"

def bundled_policy_path():
    """與 plugin／runtime archive 同捆的唯讀預設政策範本。"""
    return Path(__file__).resolve().parents[1] / "orchestration-policy.md"


def resolve_policy_path(root):
    """Project policy wins; an unreadable project policy must not fall back.
    Note: Claude-specific PRE_PLAN_SAFE_TOOLS and pre-plan skill allowlist are
    intentionally omitted here because Codex PreToolUse only dispatches Bash/apply_patch."""
    project_policy = root / POLICY
    if project_policy.exists(): return project_policy
    personal = personal_policy_path()
    if personal.is_file(): return personal
    bundled = bundled_policy_path()
    if bundled.is_file(): return bundled
    return project_policy

def policy(root):
    try: text = resolve_policy_path(root).read_text(encoding="utf-8")
    except (OSError, UnicodeError): return "strict", []
    match = MODE.search(text)
    return (match.group(1) if match else "strict"), section(text, "## Strict Bash 測試與建置 Allowlist")

def plan(root):
    try: text = (root / PLAN).read_text(encoding="utf-8")
    except (OSError, UnicodeError):
        deny(
            "計畫閘門：找不到拆解文件。請先用一個獨立的 apply_patch 建立 "
            ".codex/guardrail/plan/decomposition.md；其他 .docs/ 計畫文件不能取代它。"
        )
    if any(marker not in text for marker in MARKERS): deny("計畫閘門：拆解文件缺少必要標記。")
    return text

def scopes(text, root):
    result = []
    for raw in scope_section(text):
        directory = raw.endswith("/")
        candidate = Path(raw)
        if candidate.is_absolute(): deny("計畫閘門：允許範圍必須是專案相對路徑。")
        resolved = (root / candidate).resolve()
        try: resolved.relative_to(root)
        except ValueError: deny("計畫閘門：允許範圍逸出專案。")
        result.append((resolved, directory))
    if not result: deny("計畫閘門：缺少有效允許修改範圍。")
    return result

def in_scope(path, allowed):
    for base, directory in allowed:
        if path == base: return True
        if directory:
            try: path.relative_to(base); return True
            except ValueError: pass
    return False

def patch_targets(data, root):
    patch = data.get("command")
    if not isinstance(patch, str) or not patch.startswith("*** Begin Patch\n") or not patch.rstrip("\r\n").endswith("*** End Patch"):
        deny("Malformed apply_patch command payload.")
    raws = PATCH_PATH.findall(patch)
    if not raws: deny("Malformed apply_patch command payload.")
    targets = []
    for raw in raws:
        item = Path(raw)
        if item.is_absolute(): deny("計畫閘門：目標必須是專案相對路徑。")
        target = (root / item).resolve()
        try: target.relative_to(root)
        except ValueError: deny("計畫閘門：目標逸出專案。")
        targets.append(target)
    return targets

def strict_git_write_tokens(cmd):
    if not isinstance(cmd, str) or UNSAFE.search(cmd):
        return None
    try:
        tokens = shlex.split(cmd)
    except ValueError:
        return None
    if len(tokens) >= 2 and tokens[0] == "git" and tokens[1] in {"add", "commit"}:
        return tokens
    return None


def check_git_write(tokens, root, allowed):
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

    paths = []
    for index, arg in enumerate(args):
        if arg == "--":
            paths.extend(args[index + 1:])
            break
        if arg.startswith("-"):
            return f"git 規則：git add 不得使用選項 {arg}；只能列出允許修改範圍內的路徑。"
        paths.append(arg)
    if not paths:
        return "git 規則：git add 至少需要一個路徑。"
    for raw in paths:
        if not raw or raw.startswith(":") or Path(raw).is_absolute():
            return f"git 規則：git add 只接受專案內的相對路徑：{raw or '<空白>'}。"
        target = (root / raw).resolve()
        try:
            target.relative_to(root)
        except ValueError:
            return f"git 規則：git add 路徑逸出專案：{raw}。"
        if GUARDRAIL_DIR_PATTERN.search(raw):
            return f"git 規則：git add 不得觸碰受保護管理路徑：{raw}。"
        if not in_scope(target, allowed):
            return f"git 規則：git add 路徑不在計畫允許修改範圍：{raw}。"
    return ""


def strict_command(cmd, allowlist, root):
    if not isinstance(cmd, str) or UNSAFE.search(cmd): return False
    try: tokens = shlex.split(cmd)
    except ValueError: return False
    if not tokens or ENV_ASSIGNMENT.match(tokens[0]):
        return False
    for entry in allowlist:
        if not isinstance(entry, str) or not entry.strip() or UNSAFE.search(entry):
            continue
        try: allowed = shlex.split(entry)
        except ValueError: continue
        if not allowed or ENV_ASSIGNMENT.match(allowed[0]):
            continue
        if allowed == ["bash", "tests/"]:
            if len(tokens) < 2 or tokens[0] != "bash" or Path(tokens[1]).is_absolute():
                continue
            tests_root = (root / "tests").resolve()
            candidate = (root / tokens[1]).resolve()
            try:
                candidate.relative_to(tests_root)
                return True
            except ValueError:
                continue
        if tokens[:len(allowed)] == allowed:
            return True
    return False

def strict_denial(command, rule):
    # 診斷只顯示指令與已知旗標，不回顯路徑、搜尋內容或任意參數值。
    match = re.match(r"\s*([A-Za-z][A-Za-z0-9_-]{0,63})(?=[\s;|&<>]|$)", command)
    name = match.group(1) if match else "unknown"
    syntax = re.sub(r"'[^']*'|\"[^\"]*\"", "", command)
    if re.search(r"[;\r\n&]|\|\|", syntax):
        rule = "COMPOUND_COMMAND"
    elif re.search(r"[<>]", syntax):
        rule = "REDIRECTION_NOT_ALLOWED"
    elif "|" in syntax:
        rule = "PIPELINE_NOT_ALLOWED"
    reasons = {
        "COMMAND_NOT_ALLOWLISTED": "指令未列入允許清單。",
        "PARAMETER_NOT_ALLOWED": "此指令不允許使用該參數。",
        "INVALID_PARAMETER_VALUE": "參數值、語法或參數組合不符合唯讀規則。",
        "PATH_OUTSIDE_PROJECT": "無法確認路徑位於專案內。",
        "SENSITIVE_PATH": "敏感路徑不適用唯讀豁免。",
        "COMPOUND_COMMAND": "不允許串接指令。",
        "REDIRECTION_NOT_ALLOWED": "不允許重新導向。",
        "PIPELINE_NOT_ALLOWED": "此管線未通過唯讀檢查。",
    }
    parameter = ""
    if rule == "PARAMETER_NOT_ALLOWED":
        flag = re.search(r"(?i)\s(-(?:Recurse|Force|FollowSymlink|OutVariable|ErrorVariable))(?=\s|$)", syntax)
        if flag:
            parameter = f"Parameter : {flag.group(1)}\n"
    return (f"[AI-Guardrail] BLOCKED\nMode    : strict\nCommand : {name}\n"
            f"{parameter}Rule    : {rule}\nReason  : {reasons[rule]}")


def main():
    event = load_event(sys.stdin); root = project_root(event)
    if os.environ.get("AI_GUARDRAIL_GLOBAL_DEFAULT") == "1" and not (root / PLAN).exists(): return
    tool, data = event["tool_name"], event["tool_input"]
    # 唯讀探索必須能在計畫建立前執行，否則模型無法蒐集撰寫安全範圍所需的事實。
    if tool == "Bash":
        rule = codex_read_error(event, root)
        if rule is None: return
    mode, allowlist = policy(root)
    if tool == "apply_patch":
        if is_review_artifact_patch(event, root): return
        targets = patch_targets(data, root)
        plan_path = root / PLAN
        try:
            plan_path.resolve().relative_to(root)
        except ValueError:
            deny("計畫閘門：計畫路徑逸出專案。")
        if plan_path.is_symlink():
            deny("計畫閘門：計畫檔不得是符號連結。")
        # 草稿不代表核准；只修改計畫時可先建立或修訂，後續操作重新驗證內容。
        if targets and all(target == plan_path.resolve() for target in targets):
            return
    text = plan(root)
    # 與 Claude 對齊：light 只要求基本拆解，不解析或強制允許修改範圍。
    allowed = [] if mode == "light" else scopes(text, root)
    if tool == "apply_patch":
        targets = patch_targets(data, root)
        protected = {(root / PLAN).resolve(), (root / POLICY).resolve(), bundled_policy_path().resolve()}
        guardrail_dir = (root / ".codex/guardrail").resolve()
        def is_protected_target(target):
            if target in protected or target == guardrail_dir:
                return True
            try:
                target.relative_to(guardrail_dir)
                return True
            except ValueError:
                return False
        if any(is_protected_target(target) for target in targets):
            deny("計畫、政策與 .codex/guardrail/ 管理檔不得由 integrated harness 修改。")
        if mode != "light" and any(not in_scope(target, allowed) for target in targets):
            deny("計畫閘門：目標不在計畫允許修改範圍。")
    elif tool == "Bash":
        cmd = data.get("command")
        if not isinstance(cmd, str): deny("Malformed Bash command payload.")
        if GUARDRAIL_DIR_PATTERN.search(cmd):
            deny("計畫閘門：禁止透過 Bash 修改 .codex/guardrail/ 下的計畫、政策或設定檔。")
        if mode == "strict":
            if not strict_command(cmd, allowlist, root):
                deny(strict_denial(cmd, rule))
            git_tokens = strict_git_write_tokens(cmd)
            if git_tokens is not None:
                git_err = check_git_write(git_tokens, root, allowed)
                if git_err:
                    deny(git_err)
    else:
        deny("Unknown tool is not proven read-only.")
    # standard 保留拆解與範圍；light 只保留基本拆解。兩者皆免人工操作收據。
    if mode in {"standard", "light"}: return
    require_approval(event, root, "integrated-harness")

if __name__ == "__main__": main()
