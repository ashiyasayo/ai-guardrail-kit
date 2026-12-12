"""平台無關的危險／破壞性命令偵測規則核心（唯一事實來源）。

僅使用 Python 3.9+ 標準函式庫，不含任何 I/O 或平台 hook 協定。
"""

from __future__ import annotations

import re
import shlex
from typing import List, Optional, Tuple

SHELL_OPERATORS = {";", "&", "&&", "|", "||"}
PROTECTED_BRANCHES = {"main", "master", "prod", "production", "trunk", "release"}

RAW_RM_PATTERN = re.compile(
    r"\brm\s+(?:(?:-[A-Za-z]*r[A-Za-z]*f|-[A-Za-z]*f[A-Za-z]*r)\b|"
    r"(?=[^;&|]*--recursive)(?=[^;&|]*--force))"
)
SUDO_VALUE_FLAGS = {
    "-u", "-g", "-h", "-p", "-C", "-D", "-R", "-T", "-U", "-r",
    "--user", "--group", "--host", "--prompt", "--chdir",
    "--close-from", "--role", "--type", "--other-user",
}
ENV_VALUE_FLAGS = {"-u", "-C", "-S", "--unset", "--chdir", "--split-string"}
TIMEOUT_VALUE_FLAGS = {"-k", "-s", "--kill-after", "--signal"}
GIT_VALUE_FLAGS = {"-C", "-c", "--git-dir", "--work-tree", "--namespace", "--config-env"}
OPAQUE_INTERPRETERS = {"python", "python3", "perl", "ruby", "node", "php", "pwsh", "powershell"}
OPAQUE_INLINE_FLAGS = {"-c", "-e", "-command", "-encodedcommand"}
SHELL_INTERPRETERS = {"bash", "sh", "zsh", "ksh", "dash"}
FIND_WRITE_FLAGS = {"-exec", "-execdir", "-delete", "-fprintf", "-fprint", "-fls"}

PATTERNS = (
    ("sudo 刪除", re.compile(r"\bsudo\s+rm\b")),
    ("資料庫毀滅性操作", re.compile(r"(?i)\b(DROP\s+(TABLE|DATABASE|SCHEMA)|TRUNCATE\s+TABLE)\b")),
    (
        "強制推送主幹",
        re.compile(
            r"\bgit\s+push\s+(?=[^;&|]*\b(?:main|master|prod|production|trunk|release)\b)"
            r"(?=[^;&|]*(?:--force(?:-with-lease)?|-f)\b)"
        ),
    ),
    ("硬重置", re.compile(r"\bgit\s+reset\s+--hard\b")),
    ("清空 Git 歷史", re.compile(r"\bgit\s+filter-branch\b|\bgit\s+push\s+.*--mirror\b")),
    ("全開權限", re.compile(r"\bchmod\s+(-R\s+)?777\b")),
    ("格式化或覆寫磁碟", re.compile(r"\b(mkfs\.\w+|dd\s+.*of=/dev/)")),
    ("關機或重啟", re.compile(r"\b(shutdown|reboot|poweroff|init\s+[06])\b")),
    ("清空防火牆", re.compile(r"\b(iptables\s+(-F|--flush)|nft\s+flush\s+ruleset|pfctl\s+-F)\b")),
    (
        "停用安全服務",
        re.compile(
            r"(?i)\bsystemctl\s+(stop|disable)\s+(falcon-sensor|crowdstrike|auditd|firewalld)\b"
        ),
    ),
    ("讀取系統帳密檔", re.compile(r"/etc/(shadow|passwd)\b")),
    ("下載即執行", re.compile(r"\b(curl|wget)\b[^|;&]*\|\s*(sudo\s+)?(bash|sh|python3?)\b")),
    (
        "直譯器內嵌程式碼",
        re.compile(
            r"\b(?:python3?|perl|ruby|node|php|pwsh|powershell)\b[^|;&]*"
            r"\s(?:-c|-e|-Command|-command|-EncodedCommand|-encodedcommand)\s"
        ),
    ),
)

# 結構化分析把這兩條規則限定在特定指令名稱（DB 用戶端／檔案檢視指令）上，
# 換成未列入白名單的指令即可繞過；在 tokenize 成功時仍對原始字串套用這兩條
# regex 作保底，涵蓋範圍與指令名稱無關。其餘規則（如強制推送主幹）已有精確的
# 結構化判斷，若在此處也套用原始字串比對，會對未命中結構化規則的合法指令
# （例如 `git push --force origin main:refs/heads/main2`）造成誤判，
# 因此不納入此保底清單。
BINARY_AGNOSTIC_PATTERNS = (PATTERNS[1], PATTERNS[10])


def tokenized_commands(command: str) -> Optional[Tuple[List[List[str]], List[str]]]:
    try:
        lexer = shlex.shlex(command, posix=True, punctuation_chars=";&|")
        lexer.whitespace_split = True
        lexer.commenters = ""
        tokens = list(lexer)
    except ValueError:
        return None
    segments: List[List[str]] = []
    operators: List[str] = []
    current: List[str] = []
    for token in tokens:
        if token in SHELL_OPERATORS:
            if current:
                segments.append(current)
                current = []
                operators.append(token)
            continue
        current.append(token)
    if current:
        segments.append(current)
    if len(operators) >= len(segments):
        operators = operators[:max(0, len(segments) - 1)]
    return segments, operators


def command_name(token: str) -> str:
    base = token.replace("\\", "/").rsplit("/", 1)[-1].lower()
    for ext in (".exe", ".cmd", ".bat"):
        if base.endswith(ext):
            base = base[:-len(ext)]
            break
    return base


def before_option_terminator(args: List[str]) -> List[str]:
    try:
        return args[:args.index("--")]
    except ValueError:
        return args


def rm_is_recursive_force(args: List[str]) -> bool:
    args = before_option_terminator(args)
    short_flags = "".join(
        token[1:] for token in args if token.startswith("-") and not token.startswith("--")
    )
    long_flags = {token for token in args if token.startswith("--")}
    recursive = "r" in short_flags or "R" in short_flags or "--recursive" in long_flags
    force = "f" in short_flags or "--force" in long_flags
    return recursive and force


def raw_rm_is_recursive_force(command: str) -> bool:
    for segment in re.split(r"[;&|]", command):
        for candidate in re.finditer(r"\brm\s+", segment):
            option_region = re.split(
                r"(?<!\S)--(?=\s|$)", segment[candidate.start():], maxsplit=1
            )[0]
            if RAW_RM_PATTERN.search(option_region):
                return True
    return False


def _extract_command_substitution_end(command: str, start: int) -> int:
    """回傳從 '$(' 之後起算對應的 ')' 索引；未閉合則回傳 -1。"""
    depth = 1
    quote = ""
    escaped = False
    index = start
    while index < len(command):
        ch = command[index]
        if escaped:
            escaped = False
        elif ch == "\\" and quote != "'":
            escaped = True
        elif ch == "'" and quote != '"':
            quote = "" if quote == "'" else "'"
        elif ch == '"' and quote != "'":
            quote = "" if quote == '"' else '"'
        elif not quote:
            if ch == "(":
                depth += 1
            elif ch == ")":
                depth -= 1
                if depth == 0:
                    return index
        index += 1
    return -1


def substitution_danger(command: str, *, block_find_write: bool = False) -> Optional[str]:
    """檢查命令替換（尊重單引號與巢狀括號）中的巢狀命令。"""
    quote = ""
    escaped = False
    index = 0
    while index < len(command):
        char = command[index]
        if escaped:
            escaped = False
        elif char == "\\" and quote != "'":
            escaped = True
        elif char == "'" and quote != '"':
            quote = "" if quote == "'" else "'"
        elif char == '"' and quote != "'":
            quote = "" if quote == '"' else '"'
        elif char == "$" and index + 1 < len(command) and command[index + 1] == "(" and quote != "'":
            end = _extract_command_substitution_end(command, index + 2)
            if end == -1:
                return None
            body = command[index + 2:end]
            nested = command_is_dangerous(body, block_find_write=block_find_write)
            if nested:
                return nested
            index = end
        elif char == "`" and quote != "'":
            end = index + 1
            bt_escaped = False
            while end < len(command):
                if bt_escaped:
                    bt_escaped = False
                elif command[end] == "\\":
                    bt_escaped = True
                elif command[end] == "`":
                    break
                end += 1
            if end >= len(command):
                return None
            body = command[index + 1:end]
            nested = command_is_dangerous(body, block_find_write=block_find_write)
            if nested:
                return nested
            index = end
        index += 1
    return None


def git_subcommand(tokens: List[str]) -> Tuple[str, List[str]]:
    index = 1
    while index < len(tokens) and tokens[index].startswith("-"):
        option = tokens[index]
        index += 1
        if option in GIT_VALUE_FLAGS and index < len(tokens):
            index += 1
    if index >= len(tokens):
        return "", []
    return tokens[index], tokens[index + 1:]


def push_is_forced(args: List[str]) -> bool:
    return any(
        arg in {"-f", "--force", "--force-with-lease"}
        or arg.startswith("--force-with-lease=")
        or (arg.startswith("+") and len(arg) > 1)
        for arg in args
    )


def push_targets_protected_branch(args: List[str]) -> bool:
    positional = [arg for arg in args if not arg.startswith("-")]
    for arg in positional[1:]:
        refspec = arg[1:] if arg.startswith("+") else arg
        destination = refspec.rsplit(":", 1)[-1]
        if destination.startswith("refs/heads/"):
            destination = destination[len("refs/heads/"):]
        if destination in PROTECTED_BRANCHES:
            return True
    return False


def push_deletes_protected_branch(args: List[str]) -> bool:
    positional = [arg for arg in args if not arg.startswith("-")]
    for arg in positional[1:]:
        if ":" not in arg:
            continue
        source, destination = arg.split(":", 1)
        if source != "":
            continue
        if destination.startswith("refs/heads/"):
            destination = destination[len("refs/heads/"):]
        if destination in PROTECTED_BRANCHES:
            return True
    return False


def push_omits_branch_refspec(args: List[str]) -> bool:
    positional = [arg for arg in args if not arg.startswith("-")]
    return len(positional) <= 1


def strip_command_wrappers(tokens: List[str]) -> Tuple[bool, List[str]]:
    """循環消耗 sudo／env／command／nohup／timeout 等 wrapper 及其選項。"""
    had_sudo = False
    tokens = list(tokens)
    changed = True
    while tokens and changed:
        changed = False
        name = command_name(tokens[0])
        if name == "sudo":
            had_sudo = True
            index = 1
            while index < len(tokens) and tokens[index] != "--" and tokens[index].startswith("-"):
                flag = tokens[index]
                index += 1
                if flag in SUDO_VALUE_FLAGS and index < len(tokens) and not tokens[index].startswith("-"):
                    index += 1
            if index < len(tokens) and tokens[index] == "--":
                index += 1
            tokens = tokens[index:]
            changed = True
        elif name == "env":
            index = 1
            split_tokens: Optional[List[str]] = None
            while index < len(tokens):
                token = tokens[index]
                if token == "--":
                    index += 1
                    break
                if token.startswith("-"):
                    index += 1
                    if token in ENV_VALUE_FLAGS and index < len(tokens):
                        if token in {"-S", "--split-string"}:
                            try:
                                split_tokens = shlex.split(tokens[index], posix=True)
                            except ValueError:
                                split_tokens = None
                        index += 1
                        if split_tokens is not None:
                            break
                    continue
                if "=" in token:
                    index += 1
                    continue
                break
            tokens = (split_tokens + tokens[index:]) if split_tokens is not None else tokens[index:]
            changed = True
        elif name == "command":
            index = 1
            query_only = False
            while index < len(tokens) and tokens[index] != "--" and tokens[index].startswith("-"):
                flag = tokens[index]
                if not flag.startswith("--") and ("v" in flag[1:] or "V" in flag[1:]):
                    query_only = True
                    break
                index += 1
                if flag == "-p" and index < len(tokens):
                    index += 1
            if query_only:
                break
            if index < len(tokens) and tokens[index] == "--":
                index += 1
            tokens = tokens[index:]
            changed = True
        elif name == "nohup":
            index = 1
            if index < len(tokens) and tokens[index] == "--":
                index += 1
            tokens = tokens[index:]
            changed = True
        elif name == "timeout":
            index = 1
            while index < len(tokens) and tokens[index] != "--" and tokens[index].startswith("-"):
                flag = tokens[index]
                index += 1
                if flag in TIMEOUT_VALUE_FLAGS and index < len(tokens):
                    index += 1
            if index < len(tokens) and tokens[index] == "--":
                index += 1
            if index < len(tokens):
                index += 1
            tokens = tokens[index:]
            changed = True
    return had_sudo, tokens


def opaque_interpreter_inline_code(name: str, args: List[str]) -> bool:
    return name in OPAQUE_INTERPRETERS and any(arg.lower() in OPAQUE_INLINE_FLAGS for arg in args)


def shell_inline_code(args: List[str]) -> Optional[str]:
    for index, arg in enumerate(args):
        if arg == "--":
            break
        if arg.startswith("-") and not arg.startswith("--") and "c" in arg[1:]:
            return args[index + 1] if index + 1 < len(args) else None
    return None


def dangerous_tokens(tokens: List[str], *, block_find_write: bool = False) -> Optional[str]:
    if not tokens:
        return None
    had_sudo, stripped = strip_command_wrappers(tokens)
    if not stripped:
        return None
    name = command_name(stripped[0])
    args = stripped[1:]
    if had_sudo and name == "rm":
        return "sudo 刪除"
    if name == "rm" and rm_is_recursive_force(args):
        return "遞迴強制刪除"
    if name in {"rd", "rmdir"} and any(arg.lower() == "/s" for arg in args):
        return "遞迴強制刪除"
    if name in {"del", "erase"} and any(arg.lower() == "/s" for arg in args) and any(
        arg.lower() in {"/f", "/q"} for arg in args
    ):
        return "遞迴強制刪除"
    if name in {"remove-item", "ri"} and any(arg.lower() in {"-recurse", "-r"} for arg in args) and any(
        arg.lower() in {"-force", "-fo"} for arg in args
    ):
        return "遞迴強制刪除"
    if name == "cmd":
        for index, arg in enumerate(args):
            if arg.lower() in {"/c", "/k"} and index + 1 < len(args):
                nested = command_is_dangerous(" ".join(args[index + 1:]), block_find_write=block_find_write)
                if nested:
                    return nested
                break
    if name == "git":
        subcommand, sub_args = git_subcommand(stripped)
        if subcommand == "reset" and "--hard" in before_option_terminator(sub_args):
            return "硬重置"
        if subcommand == "filter-branch" or (subcommand == "push" and "--mirror" in sub_args):
            return "清空 Git 歷史"
        if subcommand == "push" and push_deletes_protected_branch(sub_args):
            return "刪除保護分支"
        if subcommand == "push" and push_is_forced(sub_args) and (
            push_omits_branch_refspec(sub_args) or push_targets_protected_branch(sub_args)
        ):
            return "強制推送主幹"
    if name in {"shutdown", "reboot", "poweroff"} or (name == "init" and any(arg in {"0", "6"} for arg in args)):
        return "關機或重啟"
    if name == "chmod" and "777" in args:
        return "全開權限"
    if name.startswith("mkfs.") or (name == "dd" and any(arg.startswith("of=/dev/") for arg in args)):
        return "格式化或覆寫磁碟"
    if name == "iptables" and any(arg in {"-F", "--flush"} for arg in args):
        return "清空防火牆"
    if name == "nft" and args[:2] == ["flush", "ruleset"]:
        return "清空防火牆"
    if name == "pfctl" and "-F" in args:
        return "清空防火牆"
    if name == "systemctl" and len(args) >= 2 and args[0] in {"stop", "disable"} and args[1].lower() in {
        "falcon-sensor", "crowdstrike", "auditd", "firewalld"
    }:
        return "停用安全服務"
    if name in {"cat", "less", "more", "head", "tail"} and any(arg in {"/etc/shadow", "/etc/passwd"} for arg in args):
        return "讀取系統帳密檔"
    if block_find_write and name == "find" and any(arg in FIND_WRITE_FLAGS for arg in args):
        return "find 間接寫入"
    if name in {"mysql", "psql", "sqlcmd", "sqlite3"}:
        sql_pattern = PATTERNS[1][1]
        if any(sql_pattern.search(arg) for arg in args):
            return "資料庫毀滅性操作"
    if name in SHELL_INTERPRETERS:
        inline = shell_inline_code(args)
        if inline is not None:
            nested = command_is_dangerous(inline, block_find_write=block_find_write)
            if nested:
                return nested
    elif opaque_interpreter_inline_code(name, args):
        return "直譯器內嵌程式碼無法靜態驗證安全性"
    return None


def dangerous_pipeline(segments: List[List[str]], operators: List[str]) -> Optional[str]:
    interpreters = {"bash", "sh", "zsh", "ksh", "dash", "python", "python3"}
    shell_only = {"bash", "sh", "zsh", "ksh", "dash"}
    for index, operator in enumerate(operators):
        if operator != "|" or index + 1 >= len(segments):
            continue
        _, left = strip_command_wrappers(segments[index])
        _, right = strip_command_wrappers(segments[index + 1])
        if not left or not right:
            continue
        left_name = command_name(left[0])
        right_name = command_name(right[0])
        if left_name in {"curl", "wget"} and right_name in interpreters:
            return "下載即執行"
        if left_name == "base64" and any(
            arg in {"-d", "-D", "--decode"} for arg in left[1:]
        ) and right_name in interpreters:
            return "解碼即執行"
        if left_name in {"echo", "printf"} and right_name in shell_only:
            return "管線直譯執行"
    return None


def command_is_dangerous(command: str, *, block_find_write: bool = False) -> Optional[str]:
    """回傳命中的危險指令規則名稱（不含指令本身）；未命中回傳 None。"""
    if not isinstance(command, str) or not command:
        return None
    parsed = tokenized_commands(command)
    if parsed is None:
        if raw_rm_is_recursive_force(command):
            return "遞迴強制刪除"
        for name, pattern in PATTERNS:
            if pattern.search(command):
                return name
        return None
    segments, operators = parsed
    sub_danger = substitution_danger(command, block_find_write=block_find_write)
    if sub_danger:
        return sub_danger
    for segment in segments:
        name = dangerous_tokens(segment, block_find_write=block_find_write)
        if name:
            return name
    pipeline_danger = dangerous_pipeline(segments, operators)
    if pipeline_danger:
        return pipeline_danger
    for name, pattern in BINARY_AGNOSTIC_PATTERNS:
        if pattern.search(command):
            return name
    return None
