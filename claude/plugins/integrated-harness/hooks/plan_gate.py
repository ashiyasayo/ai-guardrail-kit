#!/usr/bin/env python3
"""PreToolUse hook：拆解文件 + 人類限時核准的雙重計畫關卡。"""
import json
import hashlib
import os
import re
import shlex
import sys
import time
from typing import Optional

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from readonly_bash_rules import is_read_only_bash

PLAN_PATH = ".claude/plan/decomposition.md"
APPROVAL_PATH = ".claude/.plan_approved"
POLICY_PATH = ".claude/orchestration-policy.md"
APPROVAL_TTL_SECONDS = 3600
# 核准模式由人類在政策檔設定：strict＝須人類核准；standard＝依範圍施作；light＝完成拆解即可施作。
# 缺檔、讀取失敗或無法辨識時一律視為 strict（保守預設）。
APPROVAL_MODES = {"strict", "standard", "light"}
APPROVAL_MODE_PATTERN = re.compile(
    r"(?m)^[ \t]*-[ \t]+Approval Mode[：:][ \t]*(strict|standard|light)[ \t]*$"
)
STRICT_BASH_ALLOWLIST_HEADER = "## Strict Bash 測試與建置 Allowlist"
PRE_PLAN_SKILL_ALLOWLIST_HEADER = "## 計畫前可載入技能 Allowlist"
PRE_PLAN_MCP_ALLOWLIST_HEADER = "## 計畫前可用唯讀 MCP 工具 Allowlist"
TRUSTED_WORKFLOW_ALLOWLIST_HEADER = "## 受信任外掛流程 Allowlist"
# 每個流程的命令格式都寫在程式內逐項驗證，因此只接受已支援的名稱，不開放自訂。
CLAUDE_SECURITY_SCAN = "claude-security:scan"
SUPPORTED_TRUSTED_WORKFLOWS = {CLAUDE_SECURITY_SCAN}
SCAN_PLUGIN_PARTS = (".claude", "plugins", "cache", "claude-plugins-official", "claude-security")
SCAN_DATE_COMMAND = "date -u +%Y%m%d-%H%M%S"
SCAN_REPORT_DIR_PATTERN = re.compile(r"CLAUDE-SECURITY-[0-9]{8}-[0-9]{6}")
SCAN_RUN_DIR_NAME = ".claude-security-run"
SCAN_WAIT_SECONDS_PATTERN = re.compile(r"[1-9][0-9]{0,2}")
PLUGIN_VERSION_PATTERN = re.compile(r"[0-9]+\.[0-9]+\.[0-9]+")
# 引號內外一律拒絕，寧可誤擋含這些字元的路徑，也不自行重做 shell 的引號判斷。
SCAN_FORBIDDEN_CHARS_PATTERN = re.compile(r"[;&|<>`$\n\r\0*?\[\]{}]")
SKILL_NAME_PATTERN = re.compile(r"[A-Za-z0-9_.:-]+")
# MCP 工具名稱由伺服器自訂，`get_`／`search_` 前綴不保證唯讀，因此只接受人類逐項列出的
# 完整名稱（mcp__<server>__<tool>），不支援萬用字元。
MCP_TOOL_NAME_PATTERN = re.compile(r"mcp__[A-Za-z0-9_-]+__[A-Za-z0-9_-]+")
# 允許修改範圍段落遇到任何 Markdown 標題即結束；只認 `## ` 時，`### ` 子標題會被當成
# 不合格清單項目而讓整份範圍失效。提前結束只會讓範圍更小（fail closed）。
MARKDOWN_HEADING_PATTERN = re.compile(r"^#{1,6}(?:[ \t]|$)")
POLICY_LIST_ITEM_PATTERN = re.compile(r"^[ \t]*-[ \t]+`([^`]+)`[ \t]*$")
ENV_ASSIGNMENT_PATTERN = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*=")
# 只攔截完整路徑段 `.claude`：後接英數、底線或連字號視為不同名稱而放行（例如
# Claude Security 固定使用的 `.claude-security-run`）；後接分隔符、`.`、引號、空白、
# glob／展開字元或字串結尾仍攔截，因此 `.claude.json`、`.claude*` 維持保守。
CLAUDE_DIR_SEGMENT_PATTERN = re.compile(r"\.claude(?![A-Za-z0-9_-])")
REQUIRED_MARKERS = ("## 已知資訊", "## 缺少的資訊", "【假設】")
SCOPE_HEADER = "## 允許修改範圍"
FILE_TOOL_PATH_KEYS = {
    "Write": "file_path",
    "Edit": "file_path",
    "MultiEdit": "file_path",
    "NotebookEdit": "notebook_path",
}
PRE_PLAN_SAFE_TOOLS = {
    "Read", "Glob", "Grep", "WebFetch", "WebSearch", "AskUserQuestion",
    "EnterPlanMode", "LSP", "TaskGet", "TaskList", "TaskOutput", "CronList",
    "ListMcpResourcesTool", "ReadMcpResourceTool", "ToolSearch", "WaitForMcpServers",
}
# 本套件隨附的工作流技能。載入技能只會把指引放進脈絡，而 brainstorming 等技能正是
# 用來產出拆解，所以必須能在計畫建立前載入；技能內提到的寫入與派工仍各自受閘門管制。
# 採固定名單而非掃描技能目錄，避免使用者自行放入的其他技能一併被放行。
# 名單須與 shared/skills/ 一致（由 tests/claude_guardrail_test.sh 守護）。
BUNDLED_SKILL_PLUGIN = "integrated-harness"
BUNDLED_SKILLS = {
    "brainstorming", "systematic-debugging", "subagent-driven-development",
    "requesting-code-review", "test-driven-development",
}
UNSAFE_SHELL_PATTERN = re.compile(
    r"[;&|><`\n\r*?\[\]]|\$\(|\btee\b|\bxargs\b|-(?:delete|exec|execdir|ok|okdir|fprint|fprintf|fls)\b"
)


def emit_deny(reason: str) -> None:
    print(json.dumps({"hookSpecificOutput": {
        "hookEventName": "PreToolUse",
        "permissionDecision": "deny",
        "permissionDecisionReason": reason,
    }}, ensure_ascii=False))
    sys.exit(0)


def project_dir(data: dict) -> str:
    return os.environ.get("CLAUDE_PROJECT_DIR") or data.get("cwd", ".")


def normalized_target(tool_input: dict, root: str, path_key: str) -> str:
    path = tool_input.get(path_key, "")
    if not path:
        return ""
    return os.path.normpath(path if os.path.isabs(path) else os.path.join(root, path))


def exact_path(root: str, relative: str) -> str:
    return os.path.normpath(os.path.join(root, relative))


def personal_policy_path() -> str:
    # Windows 的 expanduser 不理會 HOME 環境變數，明確優先採用 HOME 以維持跨平台一致
    home = os.environ.get("HOME") or os.path.expanduser("~")
    return os.path.join(home, ".claude", "orchestration-policy.md")


def bundled_policy_path() -> str:
    # hook 上一層目錄的範本：plugin 版是 plugin 內附範本；copy-in 版即專案政策檔本身，
    # 因此同一段程式碼在兩種發佈型態都不會改變 copy-in 的既有行為。
    return os.path.join(
        os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
        "orchestration-policy.md",
    )


def resolve_policy_path(root: str) -> str:
    """專案政策檔永遠優先；專案檔存在但無法讀取時不 fallback，維持 fail closed。

    專案與個人層級都沒有政策檔時，唯讀改用內附範本（不寫入專案），讓 plugin 安裝
    與 copy-in 一樣具備範本預設的 strict allowlist 與技能清單。
    """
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
        # 讀取失敗或非 UTF-8 內容一律 fail closed，退回最嚴格模式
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
    """指令為 git add／git commit 時回傳 tokens；含不安全結構或無法解析時回傳 None。"""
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
    """strict allowlist 只比對前綴，此處以白名單收緊參數；違規回傳原因，合法回傳空字串。"""
    args = tokens[2:]
    if tokens[1] == "commit":
        # 只接受訊息參數：--amend、--no-verify、-a 與路徑都可能提交未經範圍檢查的內容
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
            # 沒有訊息會開啟編輯器，在無人值守的工具呼叫中卡住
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
        # pathspec magic（例如 :/、:(glob)）會改變比對語意，無法以檔案路徑判斷範圍
        if not raw or raw.startswith(":") or os.path.isabs(raw):
            return f"git 規則：git add 只接受專案內的相對路徑：{raw or '<空白>'}。"
        target = os.path.realpath(os.path.join(root_real, raw))
        # 以 realpath 比對範圍：上層目錄或 . 會涵蓋範圍外檔案，因此必須逐一落在範圍內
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


def human_shell_quote(value: str) -> str:
    """產生可貼到人類終端的字面參數，避免專案路徑被 shell 解譯。"""
    if os.name == "nt":
        return "'" + value.replace("'", "''") + "'"
    return shlex.quote(value)


def _is_within(target_real: str, base_real: str) -> bool:
    try:
        return os.path.commonpath([base_real, target_real]) == base_real
    except ValueError:
        return False


def _is_protected_claude_config(target_real: str, root: str) -> bool:
    home = os.environ.get("HOME") or os.path.expanduser("~")
    protected_files = {
        os.path.realpath(exact_path(root, os.path.join(".claude", "settings.json"))),
        os.path.realpath(exact_path(root, os.path.join(".claude", "settings.local.json"))),
        os.path.realpath(os.path.join(home, ".claude", "settings.json")),
        os.path.realpath(os.path.join(home, ".claude", "settings.local.json")),
    }
    protected_dirs = (
        os.path.realpath(exact_path(root, os.path.join(".claude", "hooks"))),
        os.path.realpath(os.path.join(home, ".claude", "hooks")),
    )
    return target_real in protected_files or any(_is_within(target_real, d) for d in protected_dirs)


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


def is_bundled_skill(tool_input: object) -> bool:
    """判斷 Skill 呼叫是否為本套件隨附技能；欄位缺漏或型別不符一律視為否。"""
    if not isinstance(tool_input, dict):
        return False
    name = tool_input.get("skill")
    if not isinstance(name, str):
        return False
    prefix, separator, bare = name.rpartition(":")
    # plugin 發佈版的名稱帶 plugin 前綴，copy-in 版不帶；其他前綴屬於別的來源
    if separator and prefix != BUNDLED_SKILL_PLUGIN:
        return False
    return bare in BUNDLED_SKILLS


def parse_pre_plan_skill_allowlist(root: str) -> set[str]:
    """讀取人類在政策檔列出的計畫前可載入技能；任何異常一律回傳空集合（fail closed）。

    區段不存在視為空清單，讓沒有此區段的既有政策檔維持原行為；任一項格式不合格時
    整份清單失效，避免部分解析造成意料外的放行。
    """
    try:
        with open(resolve_policy_path(root), encoding="utf-8") as handle:
            lines = handle.read().splitlines()
    except (OSError, UnicodeDecodeError):
        return set()
    try:
        start = lines.index(PRE_PLAN_SKILL_ALLOWLIST_HEADER) + 1
    except ValueError:
        return set()
    skills: set[str] = set()
    for line in lines[start:]:
        if line.startswith("## "):
            break
        if not line.strip():
            continue
        match = POLICY_LIST_ITEM_PATTERN.fullmatch(line)
        if not match or not SKILL_NAME_PATTERN.fullmatch(match.group(1)):
            return set()
        skills.add(match.group(1))
    return skills


def is_policy_allowed_skill(tool_input: object, root: str) -> bool:
    """判斷 Skill 呼叫是否列在政策檔清單；採完整名稱精確比對。"""
    if not isinstance(tool_input, dict):
        return False
    name = tool_input.get("skill")
    return isinstance(name, str) and name in parse_pre_plan_skill_allowlist(root)


def parse_pre_plan_mcp_allowlist(root: str) -> set[str]:
    """讀取人類在政策檔列出的計畫前可用唯讀 MCP 工具；任何異常一律回傳空集合（fail closed）。

    區段不存在視為空清單；任一項不是完整 mcp__<server>__<tool> 名稱時整份清單失效，
    避免萬用字元、內建工具名稱（如 Write、Bash）或部分解析造成意料外的放行。
    """
    try:
        with open(resolve_policy_path(root), encoding="utf-8") as handle:
            lines = handle.read().splitlines()
    except (OSError, UnicodeDecodeError):
        return set()
    try:
        start = lines.index(PRE_PLAN_MCP_ALLOWLIST_HEADER) + 1
    except ValueError:
        return set()
    tools: set[str] = set()
    for line in lines[start:]:
        if line.startswith("## "):
            break
        if not line.strip():
            continue
        match = POLICY_LIST_ITEM_PATTERN.fullmatch(line)
        if not match or not MCP_TOOL_NAME_PATTERN.fullmatch(match.group(1)):
            return set()
        tools.add(match.group(1))
    return tools


def is_policy_allowed_mcp_tool(tool: object, root: str) -> bool:
    """判斷工具是否為政策檔列出的唯讀 MCP 工具；只比對工具名稱本身。"""
    return (
        isinstance(tool, str)
        and tool.startswith("mcp__")
        and tool in parse_pre_plan_mcp_allowlist(root)
    )


def parse_trusted_workflow_allowlist(root: str) -> set[str]:
    """讀取人類開啟的受信任外掛流程；任何異常一律回傳空集合（fail closed）。"""
    try:
        with open(resolve_policy_path(root), encoding="utf-8") as handle:
            lines = handle.read().splitlines()
    except (OSError, UnicodeDecodeError):
        return set()
    try:
        start = lines.index(TRUSTED_WORKFLOW_ALLOWLIST_HEADER) + 1
    except ValueError:
        return set()
    workflows: set[str] = set()
    for line in lines[start:]:
        if line.startswith("## "):
            break
        if not line.strip():
            continue
        match = POLICY_LIST_ITEM_PATTERN.fullmatch(line)
        if not match or match.group(1) not in SUPPORTED_TRUSTED_WORKFLOWS:
            return set()
        workflows.add(match.group(1))
    return workflows


def _same_path(left: str, right: str) -> bool:
    return os.path.normcase(left) == os.path.normcase(right)


def _literal_path(raw: str, base: str) -> str:
    """將命令中的路徑轉為絕對路徑；含 `..`、UNC 或空白值時回傳空字串。"""
    path = raw.replace("\\", "/") if os.name == "nt" else raw
    if not path or path.startswith("//") or ".." in path.split("/"):
        return ""
    if os.name == "nt":
        # Git Bash 的 pwd 會印出 /c/...，傳給 Windows 版 Python 時等同 C:/...
        path = re.sub(r"^/([A-Za-z])(?=/|$)", r"\1:", path)
    return os.path.normpath(os.path.join(base, path))


def _scan_run_dir(raw: str, base: str, root_real: str) -> str:
    """驗證報告執行目錄並回傳真實路徑；不合格時回傳空字串。"""
    path = _literal_path(raw, base)
    report_name = os.path.basename(os.path.dirname(path))
    if not SCAN_REPORT_DIR_PATTERN.fullmatch(report_name):
        return ""
    expected = os.path.join(root_real, report_name, SCAN_RUN_DIR_NAME)
    # 真實路徑必須等於預期位置：報告目錄若是連結，寫入與清除會落在其他地方
    return expected if _same_path(os.path.realpath(path), expected) else ""


def _scan_script_name(raw: str, base: str) -> str:
    """腳本位於官方 marketplace 快取的 Claude Security 版本目錄時回傳檔名，否則回傳空字串。"""
    path = _literal_path(raw, base)
    scripts_dir, name = os.path.split(path)
    version = os.path.basename(os.path.dirname(scripts_dir))
    if not PLUGIN_VERSION_PATTERN.fullmatch(version):
        return ""
    home = os.path.realpath(os.environ.get("HOME") or os.path.expanduser("~"))
    expected = os.path.join(home, *SCAN_PLUGIN_PARTS, version, "scripts", name)
    if not os.path.isfile(expected) or not _same_path(os.path.realpath(path), expected):
        return ""
    return name


def _option_pairs(args: list[str], allowed: set[str]) -> Optional[dict[str, str]]:
    """解析 `--name value` 組合；未知、重複或缺值的選項回傳 None。"""
    if len(args) % 2:
        return None
    options: dict[str, str] = {}
    for name, value in zip(args[::2], args[1::2]):
        if name not in allowed or name in options:
            return None
        options[name] = value
    return options


def _valid_scan_scope(value: str, root_real: str) -> bool:
    """scope 為逗號分隔的專案內相對路徑；開頭為 `-`、`:`、`~` 者另有語意，不接受。"""
    for entry in value.split(","):
        entry = entry.strip()
        if not entry or entry[0] in "-:~/\\" or os.path.splitdrive(entry)[0]:
            return False
        path = _literal_path(entry, root_real)
        if not path or not _is_within(os.path.realpath(path), root_real):
            return False
    return True


def match_claude_security_scan(command: str, cwd: str, root: str) -> Optional[str]:
    """比對完整掃描的固定命令；不符回傳 None，相符回傳須在計畫範圍內的目錄（無則為空字串）。"""
    if SCAN_FORBIDDEN_CHARS_PATTERN.search(command):
        return None
    try:
        tokens = shlex.split(command)
    except ValueError:
        return None
    root_real = os.path.realpath(root)
    base = os.path.realpath(cwd)
    if tokens[:2] == ["mkdir", "-p"]:
        return (_scan_run_dir(tokens[2], base, root_real) or None) if len(tokens) == 3 else None
    if len(tokens) < 3:
        return None

    interpreter, args = tokens[0], tokens[2:]
    script = _scan_script_name(tokens[1], base)
    if interpreter == "bash":
        valid = (
            script == "keep-waiting.sh" and len(args) == 1
            and SCAN_WAIT_SECONDS_PATTERN.fullmatch(args[0]) and int(args[0]) <= 110
        )
        return "" if valid else None
    if interpreter not in {"python3", "python"}:
        return None

    if script == "save_result.py" and len(args) == 2:
        # 輸出檔只供腳本讀取，位置由 Claude Code 決定，因此只要求字面絕對路徑
        source = _literal_path(args[0], "")
        return (_scan_run_dir(args[1], base, root_real) or None) if os.path.isabs(source) else None
    if script == "write_scan_meta.py" and len(args) >= 2:
        options = _option_pairs(args[2:], {"--mode", "--effort", "--scope"})
        if (
            options is None or options.get("--mode") != "scan"
            or options.get("--effort") not in {"low", "medium", "high"}
            or ("--scope" in options and not _valid_scan_scope(options["--scope"], root_real))
        ):
            return None
        scan_root = _literal_path(args[1], base)
        if not scan_root or not _same_path(os.path.realpath(scan_root), root_real):
            return None
        return _scan_run_dir(args[0], base, root_real) or None
    if script == "render_report.py" and args:
        options = _option_pairs(args[1:], {"--products-dir", "--stop"})
        run_dir = _scan_run_dir(args[0], base, root_real)
        if options is None or not run_dir or options.get("--stop", "failed") not in {"failed", "stopped"}:
            return None
        products = _literal_path(options.get("--products-dir", ""), base)
        if not products or not _same_path(os.path.realpath(products), os.path.dirname(run_dir)):
            return None
        return run_dir
    return None


def check(data: dict) -> Optional[str]:
    """回傳攔截原因；None 表示放行。供 guard.py 匯入，不做任何 I/O。"""
    tool = data.get("tool_name", "")
    tool_input = data.get("tool_input", {})
    root = project_dir(data)
    approval = os.path.realpath(exact_path(root, APPROVAL_PATH))
    plan = os.path.realpath(exact_path(root, PLAN_PATH))
    policies = {
        os.path.realpath(exact_path(root, POLICY_PATH)),
        os.path.realpath(personal_policy_path()),
        # 內附範本在缺檔時會成為生效政策，同樣只能由人類修改
        os.path.realpath(bundled_policy_path()),
    }

    mode = approval_mode(root)
    target = ""
    if tool == "Bash":
        command = tool_input.get("command", "")
        if ".plan_approved" in command:
            return "核准旗標只能由人類在自己的終端機操作，模型不得自我核准或撤銷。"
        if is_read_only_bash(command):
            return None
        scan_dir = None
        if CLAUDE_SECURITY_SCAN in parse_trusted_workflow_allowlist(root):
            if command == SCAN_DATE_COMMAND:
                # 計畫要先寫入以時間命名的報告目錄，因此取得時間不能反過來要求計畫
                return None
            scan_dir = match_claude_security_scan(command, data.get("cwd") or root, root)
        # strict 下的 git add／commit 改由 check_git_write 逐一比對範圍，
        # 才能提交範圍內位於 .claude/ 底下的檔案；其他模式與指令維持全面攔截。
        git_tokens = strict_git_write_tokens(command) if mode == "strict" else None
        # 管理目錄不得透過 Bash 寫入，避免 glob、別名與路徑變形繞過保護。
        if scan_dir is None and git_tokens is None and CLAUDE_DIR_SEGMENT_PATTERN.search(command):
            return ".claude 管理檔只能由人類或受管制的檔案工具修改；不得透過 Bash 變更。"
        if scan_dir:
            passed, reason, scopes = check_plan(root, mode)
            if not passed:
                return f"計畫閘門：{reason} 請先完成任務拆解。"
            if mode != "light" and not target_in_scope(scan_dir, scopes):
                return (
                    "計畫閘門：Claude Security 報告目錄不在計畫允許修改範圍，"
                    f"請加入 `{os.path.basename(os.path.dirname(scan_dir))}/`。"
                )
        if mode == "strict" and scan_dir is None:
            prefixes, reason = parse_strict_bash_allowlist(root)
            if reason or not strict_bash_allowed(command, root, prefixes):
                detail = reason or "命令不在 strict 測試與建置 allowlist。"
                return f"strict 模式禁止一般 Bash：{detail}"
            if git_tokens is not None:
                passed, reason, scopes = check_plan(root, mode)
                if not passed:
                    return f"計畫閘門：{reason} 請先完成任務拆解。"
                git_reason = check_git_write(git_tokens, root, scopes)
                if git_reason:
                    return git_reason
    elif tool in FILE_TOOL_PATH_KEYS:
        path_key = FILE_TOOL_PATH_KEYS[tool]
        normalized = normalized_target(tool_input, root, path_key)
        if not normalized:
            return f"計畫閘門：{tool} 缺少目標路徑。"
        target = os.path.realpath(normalized)
        if target == approval:
            return "核准旗標只能由人類操作。"
        if target in policies:
            return "編排政策檔只能由人類修改，模型不得變更核准模式或授權門檻。"
        if _is_protected_claude_config(target, root):
            return ".claude 設定檔與 hooks 只能由人類修改，模型不得透過檔案工具停用或竄改護欄。"
        if target == plan:
            return None
    elif tool in PRE_PLAN_SAFE_TOOLS:
        return None
    elif is_policy_allowed_mcp_tool(tool, root):
        # 列入只解除計畫前呼叫這一步；秘密與個資 hooks 仍各自獨立執行
        return None
    elif tool == "Skill" and (
        is_bundled_skill(tool_input) or is_policy_allowed_skill(tool_input, root)
    ):
        return None

    passed, reason, scopes = check_plan(root, mode)
    if not passed:
        return f"計畫閘門：{reason} 請先完成任務拆解。"
    if target and mode != "light" and not target_in_scope(target, scopes):
        return "計畫閘門：目標不在計畫允許修改範圍。"
    if mode in {"standard", "light"}:
        return None
    passed, reason = check_approval(root)
    if not passed:
        approve_script = os.path.join(os.path.dirname(os.path.abspath(__file__)), "approve_plan.py")
        command = (
            f"python3 {human_shell_quote(approve_script)} "
            f"--project-dir {human_shell_quote(os.path.realpath(root))}"
        )
        return (
            f"計畫閘門：{reason} 請由人類審查計畫後執行 "
            f"`{command}`。（Windows 環境無 python3 時改用 python）"
            "AI 回覆使用者時必須完整照錄上述可複製命令，不得只說需要核准、改用相對路徑或 placeholder。"
            "若不需要每次都人工核准，可請人類將 "
            f"`{human_shell_quote(exact_path(root, POLICY_PATH))}` 的 "
            "`Approval Mode` 改為 `standard`（仍需拆解與允許修改範圍）或 "
            "`light`（僅需拆解）。"
        )
    return None


def main() -> None:
    try:
        data = json.load(sys.stdin)
    except (json.JSONDecodeError, ValueError):
        print("plan_gate: 無法解析 hook 輸入，保守攔截。", file=sys.stderr)
        sys.exit(2)

    reason = check(data)
    if reason is not None:
        emit_deny(reason)


if __name__ == "__main__":
    main()
