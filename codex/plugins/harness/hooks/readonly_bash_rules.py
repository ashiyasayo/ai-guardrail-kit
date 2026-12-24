"""平台無關的唯讀終端檢索指令判定規則（唯一核心來源，Python 3.9+ stdlib-only）。"""
import os
import re
import shlex
from pathlib import Path
from typing import List, Optional

MAX_PIPELINE_STAGES = 12

ENV_ASSIGNMENT_PATTERN = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*=")
FIND_WRITE_FLAG_PATTERN = re.compile(
    r"^-(?:delete|exec|execdir|ok|okdir|fprint|fprint0|fprintf|fls)$"
)
SED_PRINT_EXPR_PATTERN = re.compile(r"^\s*(?:\d+|\$)(?:,(?:\d+|\$))?p\s*$")

SIMPLE_READ_ONLY_COMMANDS = {
    "ls", "cat", "head", "tail", "grep", "rg", "pwd", "which",
    "wc", "diff", "stat", "du", "ps", "printenv", "nl", "cut", "tr",
    "basename", "dirname", "realpath", "readlink", "shasum", "sha256sum", "md5sum",
}

DISALLOWED_READ_FLAGS = {
    "--output",
    "--ext-diff",
    "--textconv",
    "--pre",
    "--pre-glob",
    "--hostname-bin",
    "--compress-program",
    "--in-place",
}

GIT_ALLOWED_GLOBAL_FLAGS_NO_ARG = {
    "--no-pager",
    "-P",
    "--literal-pathspecs",
    "--glob-pathspecs",
    "--noglob-pathspecs",
    "--icase-pathspecs",
}

READ_ONLY_GIT_SUBCOMMANDS = {
    "status", "log", "diff", "show", "rev-parse",
    "ls-files", "ls-tree", "grep", "describe",
}

GIT_BRANCH_ALLOWED_FLAGS = {
    "--list", "--show-current", "-a", "-r", "-v", "-vv", "--all", "--remotes",
}

GIT_TAG_DISALLOWED_FLAGS = {
    "-d", "--delete", "-f", "--force", "-a", "--annotate",
    "-s", "--sign", "-m", "--message", "-u", "--local-user",
}

UNIQ_VALUE_FLAGS = {
    "-f", "-s", "-w", "--skip-fields", "--skip-chars", "--check-chars",
}

UNQUOTED_FORBIDDEN_CHARS = set(";><`(){}*?[]&")


def _split_safe_pipeline(command: str) -> Optional[List[str]]:
    """以引號感知方式切分純管線；拒絕命令串接、重導向、替換與未閉合引號。"""
    if not isinstance(command, str) or not command.strip():
        return None
    if "\n" in command or "\r" in command or "\0" in command:
        return None

    stages: List[str] = []
    buf: List[str] = []
    in_single = False
    in_double = False
    i = 0
    n = len(command)

    while i < n:
        ch = command[i]
        if in_single:
            if ch == "'":
                in_single = False
            buf.append(ch)
            i += 1
            continue

        if in_double:
            if ch == "\\":
                if i + 1 >= n:
                    return None
                buf.append(ch)
                buf.append(command[i + 1])
                i += 2
                continue
            if ch == "`":
                return None
            if ch == "$" and i + 1 < n and command[i + 1] == "(":
                return None
            if ch == '"':
                in_double = False
            buf.append(ch)
            i += 1
            continue

        if ch == "'":
            in_single = True
            buf.append(ch)
            i += 1
        elif ch == '"':
            in_double = True
            buf.append(ch)
            i += 1
        elif ch == "\\" and i + 1 < n:
            buf.append(ch)
            buf.append(command[i + 1])
            i += 2
        elif ch == "\\":
            return None
        elif ch == "$" and i + 1 < n and command[i + 1] in ("'", '"', "(", "{"):
            return None
        elif ch in UNQUOTED_FORBIDDEN_CHARS:
            return None
        elif ch == "|":
            if i + 1 < n and command[i + 1] in ("|", "&"):
                return None
            stage = "".join(buf).strip()
            if not stage:
                return None
            stages.append(stage)
            if len(stages) > MAX_PIPELINE_STAGES:
                return None
            buf = []
            i += 1
        else:
            buf.append(ch)
            i += 1

    if in_single or in_double:
        return None

    final_stage = "".join(buf).strip()
    if not final_stage:
        return None
    stages.append(final_stage)
    if len(stages) > MAX_PIPELINE_STAGES:
        return None
    return stages


def _has_short_flag(args: List[str], letter: str) -> bool:
    for arg in args:
        if arg == "--":
            break
        if arg.startswith("-") and not arg.startswith("--") and letter in arg[1:]:
            return True
    return False


def _is_valid_sed_readonly(args: List[str]) -> bool:
    saw_end_opts = False
    saw_quiet = False
    exprs: List[str] = []
    positionals: List[str] = []
    i = 0
    while i < len(args):
        arg = args[i]
        if not saw_end_opts and arg == "--":
            saw_end_opts = True
            i += 1
            continue
        if not saw_end_opts and arg.startswith("-") and arg != "-":
            if arg in ("-n", "--quiet", "--silent"):
                saw_quiet = True
                i += 1
                continue
            if arg in ("-E", "-r", "--regexp-extended"):
                i += 1
                continue
            if arg == "-e":
                if i + 1 >= len(args):
                    return False
                exprs.append(args[i + 1])
                i += 2
                continue
            return False
        positionals.append(arg)
        i += 1

    if not saw_quiet:
        return False
    if not exprs:
        if not positionals:
            return False
        exprs.append(positionals[0])
    return all(bool(SED_PRINT_EXPR_PATTERN.fullmatch(expr)) for expr in exprs)


def _is_valid_uniq_readonly(args: List[str]) -> bool:
    saw_end_opts = False
    positional_count = 0
    i = 0
    while i < len(args):
        arg = args[i]
        if not saw_end_opts and arg == "--":
            saw_end_opts = True
            i += 1
            continue
        if not saw_end_opts and arg.startswith("-") and arg != "-":
            if arg in UNIQ_VALUE_FLAGS:
                if i + 1 >= len(args):
                    return False
                i += 2
                continue
            i += 1
            continue
        positional_count += 1
        if positional_count > 1:
            return False
        i += 1
    return True


def _is_valid_git_readonly(args: List[str]) -> bool:
    if args == ["--version"]:
        return True
    i = 0
    sub: Optional[str] = None
    rest: List[str] = []
    while i < len(args):
        arg = args[i]
        if arg in GIT_ALLOWED_GLOBAL_FLAGS_NO_ARG:
            i += 1
            continue
        if arg == "-C":
            if i + 1 >= len(args):
                return False
            i += 2
            continue
        if arg.startswith("-"):
            return False
        sub = arg
        rest = args[i + 1:]
        break

    if sub is None:
        return False
    if sub in READ_ONLY_GIT_SUBCOMMANDS:
        if sub == "grep":
            for arg in rest:
                if arg == "--":
                    break
                if arg.split("=", 1)[0] == "--open-files-in-pager":
                    return False
                if arg.startswith("-") and not arg.startswith("--") and "O" in arg[1:]:
                    return False
        return True
    if sub == "branch":
        return not rest or all(arg in GIT_BRANCH_ALLOWED_FLAGS for arg in rest)
    if sub == "tag":
        if not rest:
            return True
        if rest[0] not in ("-l", "--list"):
            return False
        return not any(arg.split("=", 1)[0] in GIT_TAG_DISALLOWED_FLAGS for arg in rest)
    return False


def _is_readonly_stage(stage: str, *, allow_echo: bool) -> bool:
    try:
        tokens = shlex.split(stage, posix=True)
    except ValueError:
        return False
    if not tokens or ENV_ASSIGNMENT_PATTERN.match(tokens[0]):
        return False

    cmd = tokens[0]
    args = tokens[1:]
    for token in args:
        if token.split("=", 1)[0] in DISALLOWED_READ_FLAGS:
            return False
        if FIND_WRITE_FLAG_PATTERN.fullmatch(token):
            return False

    if cmd in SIMPLE_READ_ONLY_COMMANDS:
        return True
    if cmd == "file":
        return not ("--compile" in args or _has_short_flag(args, "C"))
    if cmd == "echo":
        return bool(allow_echo)
    if cmd == "find":
        return True
    if cmd == "sed":
        return _is_valid_sed_readonly(args)
    if cmd == "sort":
        return not _has_short_flag(args, "o")
    if cmd == "tree":
        return not _has_short_flag(args, "o")
    if cmd == "uniq":
        return _is_valid_uniq_readonly(args)
    if cmd == "git":
        return _is_valid_git_readonly(args)
    return False


def is_read_only_bash(command: object, *, allow_echo: bool = False) -> bool:
    """判斷終端指令（含經檢驗的純唯讀管線）是否安全唯讀。"""
    stages = _split_safe_pipeline(command) if isinstance(command, str) else None
    if not stages:
        return False
    return all(_is_readonly_stage(stage, allow_echo=allow_echo) for stage in stages)


_PS_NAMES = {
    name: group[0]
    for group in (
        ("get-location", "pwd"), ("get-childitem", "ls", "dir", "gci"),
        ("get-content", "cat", "type", "gc"), ("select-string", "sls"),
        ("test-path",), ("get-alias",), ("write-output",),
        ("get-item", "gi"), ("resolve-path", "rvpa"),
    )
    for name in group
}


def _sensitive_part(part):
    return (part.endswith((" ", ".")) or part.lower().startswith((".env", "id_rsa", "id_ed25519"))
            or part.lower() in {".git", ".ssh", ".aws", ".gnupg", ".npmrc", "credentials", "auth.json"}
            or part.lower().endswith((".pem", ".key", ".pfx"))
            or re.fullmatch(r"(?i)(con|prn|aux|nul|com\d|lpt\d)(\..*)?", part))


def _path_error(value, cwd, root, *, skill=False):
    # 僅接受字面路徑，排除 provider、UNC、萬用字元及 Windows 裝置名稱。
    if not re.fullmatch(r"(?:[A-Za-z]:[\\/])?[\w. /\\-]+", value):
        return "INVALID_PARAMETER_VALUE"
    path = Path(value)
    if value.startswith(("\\", "//", "-")) or (":" in value and not path.is_absolute()):
        return "INVALID_PARAMETER_VALUE"
    try:
        target = (cwd / path).resolve()
        if skill and path.is_absolute() and path == target and path.name == "SKILL.md":
            cache = Path.home() / ".codex/plugins/cache/ai-guardrail-kit/ai-guardrail-loader"
            if target.match("*/skills/*/SKILL.md") and target.parent.parent.parent.parent == cache:
                return None if target.is_file() else "INVALID_PARAMETER_VALUE"
        for candidate in (cwd / path, target):
            for part in candidate.relative_to(root).parts:
                if part == "..":
                    return "PATH_OUTSIDE_PROJECT"
                if _sensitive_part(part):
                    return "SENSITIVE_PATH"
    except (ValueError, OSError, RuntimeError):
        return "PATH_OUTSIDE_PROJECT"
    return None


_PS_SWITCHES = {
    "get-childitem": {"-name", "-file", "-directory"},
    "get-content": {"-raw"},
    "test-path": {"-isvalid"},
    "resolve-path": {"-relative"},
    "select-string": {"-simplematch", "-quiet", "-list", "-casesensitive", "-allmatches", "-noemphasis"},
}
_PS_VALUES = {
    "get-childitem": {"-filter"}, "test-path": {"-pathtype"},
    "get-content": {"-totalcount", "-tail", "-encoding"}, "select-string": {"-pattern", "-context"},
}


def _powershell_error(command, name, cwd, root):
    # 搜尋文字可含不成對的括號，但只能放在完整引號內。路徑仍由 _path_error 驗證。
    quoted = r"[\w./:\\ *?-]+"
    if name == "select-string":
        quoted = r"[\w./:\\ *?\[\](){}#@=+-]+"
    if not re.fullmatch(rf"""[\w.-]+(?:[ \t]+(?:[\w./:\\*?-]+|'{quoted}'|"{quoted}"))*[ \t]*""", command):
        return "INVALID_PARAMETER_VALUE"
    raw_args = shlex.split(command, posix=False)[1:]
    args = [token.strip("'\"") for token in raw_args]
    if name == "get-location":
        return "PARAMETER_NOT_ALLOWED" if args else None
    if name == "get-alias":
        if not args:
            return None
        if args[0].startswith("-"):
            if args[0].lower() not in ("-name", "-definition"):
                return "PARAMETER_NOT_ALLOWED"
            args.pop(0)
        return None if len(args) == 1 and re.fullmatch(r"[\w][\w.-]*", args[0]) else "INVALID_PARAMETER_VALUE"
    if name == "write-output":
        return None if len(args) == 1 and re.fullmatch(r"[\w][\w .-]*", args[0]) else "INVALID_PARAMETER_VALUE"

    switches = _PS_SWITCHES.get(name, set())
    values = _PS_VALUES.get(name, set()) | {"-path", "-literalpath"}
    seen = set()
    path = pattern = None
    pattern_quoted = False
    tokens = iter(zip(raw_args, args))
    for raw, token in tokens:
        flag = token.lower()
        if flag.startswith("-"):
            if raw != token:
                return "INVALID_PARAMETER_VALUE"
            if flag not in switches and flag not in values:
                return "PARAMETER_NOT_ALLOWED"
            if flag in seen:
                return "INVALID_PARAMETER_VALUE"
            seen.add(flag)
            if flag in switches:
                continue
            raw, token = next(tokens, (None, None))
            if not token or token.startswith("-"):
                return "INVALID_PARAMETER_VALUE"
            if flag == "-filter":
                if not re.fullmatch(r"[\w.*? -]+", token) or token in (".", ".."):
                    return "INVALID_PARAMETER_VALUE"
                if _sensitive_part(token):
                    return "SENSITIVE_PATH"
                continue
            if flag == "-pathtype":
                if token.lower() not in ("any", "leaf", "container"):
                    return "INVALID_PARAMETER_VALUE"
                continue
            if flag == "-encoding":
                if token.lower() not in ("utf8", "utf8bom", "utf8nobom", "ascii", "unicode", "bigendianunicode", "utf32"):
                    return "INVALID_PARAMETER_VALUE"
                continue
            if flag == "-context":
                # 只接受單一行數，不解析 PowerShell 陣列或運算式。
                if not re.fullmatch(r"[0-9]{1,3}", token):
                    return "INVALID_PARAMETER_VALUE"
                continue
            if flag in ("-totalcount", "-tail"):
                if not re.fullmatch(r"[0-9]{1,7}", token):
                    return "INVALID_PARAMETER_VALUE"
                continue
        if flag == "-pattern" or (name == "select-string" and pattern is None and not flag.startswith("-")):
            if pattern is not None:
                return "INVALID_PARAMETER_VALUE"
            pattern = token
            pattern_quoted = raw != token
        elif path is None:
            path = token
        else:
            return "INVALID_PARAMETER_VALUE"
    if ({"-file", "-directory"} <= seen or len(seen & {"-raw", "-tail", "-totalcount"}) > 1
            or {"-isvalid", "-pathtype"} <= seen):
        return "INVALID_PARAMETER_VALUE"
    if (name == "select-string" and not pattern) or (path is None and name != "get-childitem"):
        return "INVALID_PARAMETER_VALUE"
    # -SimpleMatch 可以排在 -Pattern 後方，取得完整參數後才能決定搜尋模式。
    if pattern and not (pattern_quoted and "-simplematch" in seen):
        if not re.fullmatch(r"[\w./:\\ -]+", pattern):
            return "INVALID_PARAMETER_VALUE"
    return _path_error(path or ".", cwd, root, skill=name == "get-content")


def codex_read_error(event, root):
    """回傳唯讀豁免失敗原因，讓計畫閘門沿用同一份判定。"""
    data = event["tool_input"]
    command = data["command"].lstrip(" \t")
    first = command.split(maxsplit=1)[0].lower() if command.strip() else ""
    # gc 等名稱在 POSIX 可能指向其他程式，不能用 PowerShell 別名放行。
    shell = str(data.get("shell") or "").replace("\\", "/").split("/")[-1].lower()
    powershell = shell in ("powershell", "pwsh", "powershell.exe", "pwsh.exe") or (
        not shell and os.name == "nt")
    if powershell and first in _PS_NAMES:
        try:
            cwd = Path(event["cwd"]).resolve(strict=True)
            cwd.relative_to(root)
        except (OSError, RuntimeError, ValueError):
            return "PATH_OUTSIDE_PROJECT"
        workdir = data.get("workdir")
        if workdir is not None:
            if not isinstance(workdir, str):
                return "INVALID_PARAMETER_VALUE"
            error = _path_error(workdir, cwd, root)
            if error:
                return error
            cwd = cwd / workdir
        return _powershell_error(command, _PS_NAMES[first], cwd, root)
    if powershell:
        # 保留既有純管線末端的裸 cat，但不可讓路徑參數退回寬鬆的 Bash 規則。
        stages = _split_safe_pipeline(command)
        if not stages:
            return "COMMAND_NOT_ALLOWLISTED"
        for index, stage in enumerate(stages):
            try:
                tokens = shlex.split(stage)
            except ValueError:
                return "COMMAND_NOT_ALLOWLISTED"
            if tokens and tokens[0].lower() in _PS_NAMES and not (index and tokens == ["cat"]):
                return "COMMAND_NOT_ALLOWLISTED"
        if all(_is_readonly_stage(stage, allow_echo=False) for stage in stages):
            return None
    elif is_read_only_bash(command):
        return None
    return "COMMAND_NOT_ALLOWLISTED"


def is_read_only_codex(event, root):
    return codex_read_error(event, root) is None
