"""平台無關的唯讀終端檢索指令判定規則（唯一核心來源，Python 3.9+ stdlib-only）。"""
import re
import shlex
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
