"""平台無關的危險／破壞性命令偵測規則核心（唯一事實來源）。

僅使用 Python 3.9+ 標準函式庫，不含任何 I/O 或平台 hook 協定。
"""

from __future__ import annotations

import re
import shlex
from typing import List, Optional, Tuple

SHELL_OPERATORS = {";", "&", "&&", "|", "||"}
PROTECTED_BRANCHES = {"main", "master", "prod", "production", "trunk", "release"}
ENV_ASSIGNMENT_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*=")
CHMOD_WORLD_WRITABLE_RE = re.compile(r"^(?:0?[0-7]?777|(?:a|ugo)[+=]rwx)$")
XARGS_VALUE_FLAGS = {
    "-I", "-L", "-n", "-P", "-s", "-d", "-E", "-e", "-a",
    "--max-args", "--max-lines", "--max-procs", "--max-chars",
    "--replace", "--delimiter", "--eof", "--arg-file",
}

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


_ANSIC_SIMPLE_ESCAPES = {
    "\\": "\\", "'": "'", '"': '"', "a": "\a", "b": "\b",
    "e": "\x1b", "E": "\x1b", "f": "\f", "n": "\n", "r": "\r", "t": "\t", "v": "\v",
}


def _decode_ansic_body(command: str, start: int) -> Optional[Tuple[str, int]]:
    """解碼 $'...' 內部跳脫序列，回傳 (decoded_text, next_index)；未閉合回傳 None。"""
    out: List[str] = []
    index = start
    length = len(command)
    while index < length:
        ch = command[index]
        if ch == "'":
            return "".join(out), index + 1
        if ch != "\\":
            out.append(ch)
            index += 1
            continue
        index += 1
        if index >= length:
            return None
        esc = command[index]
        if esc in _ANSIC_SIMPLE_ESCAPES:
            out.append(_ANSIC_SIMPLE_ESCAPES[esc])
            index += 1
        elif esc == "x":
            hex_end = index + 1
            while hex_end < length and hex_end < index + 3 and command[hex_end] in "0123456789abcdefABCDEF":
                hex_end += 1
            if hex_end == index + 1:
                out.append("\\x")
                index += 1
            else:
                out.append(chr(int(command[index + 1:hex_end], 16)))
                index = hex_end
        elif esc in "01234567":
            oct_end = index
            while oct_end < length and oct_end < index + 3 and command[oct_end] in "01234567":
                oct_end += 1
            out.append(chr(int(command[index:oct_end], 8) & 0xFF))
            index = oct_end
        elif esc in ("u", "U"):
            max_digits = 4 if esc == "u" else 8
            hex_end = index + 1
            while hex_end < length and hex_end < index + 1 + max_digits and command[hex_end] in "0123456789abcdefABCDEF":
                hex_end += 1
            if hex_end == index + 1:
                out.append("\\" + esc)
                index += 1
            else:
                code = int(command[index + 1:hex_end], 16)
                if code <= 0x10FFFF:
                    out.append(chr(code))
                index = hex_end
        elif esc == "c" and index + 1 < length:
            ctrl = command[index + 1]
            out.append(chr(ord(ctrl.upper()) ^ 0x40))
            index += 2
        else:
            out.append("\\" + esc)
            index += 1
    return None


def _preprocess_shell_command(command: str) -> Optional[str]:
    """正規化 $'...'、未加引號 # 註解與換行命令分隔符，避免與 shlex 產生解析落差。"""
    out: List[str] = []
    quote = ""
    escaped = False
    at_word_start = True
    index = 0
    length = len(command)
    while index < length:
        ch = command[index]
        if escaped:
            out.append(ch)
            escaped = False
            at_word_start = False
            index += 1
            continue
        if quote == "'":
            out.append(ch)
            if ch == "'":
                quote = ""
                at_word_start = False
            index += 1
            continue
        if quote == '"':
            if ch == "\\":
                escaped = True
            elif ch == '"':
                quote = ""
                at_word_start = False
            out.append(ch)
            index += 1
            continue
        if ch == "\\":
            out.append(ch)
            escaped = True
            at_word_start = False
            index += 1
            continue
        if ch == "$" and index + 1 < length and command[index + 1] == "'":
            decoded = _decode_ansic_body(command, index + 2)
            if decoded is None:
                return None
            text, next_index = decoded
            out.append(shlex.quote(text))
            at_word_start = False
            index = next_index
            continue
        if ch == "#" and at_word_start:
            while index < length and command[index] not in ("\n", "\r"):
                index += 1
            continue
        if ch in ("\n", "\r"):
            out.append(" ; ")
            at_word_start = True
            index += 1
            continue
        if ch in ("'", '"'):
            quote = ch
            out.append(ch)
            at_word_start = False
            index += 1
            continue
        out.append(ch)
        at_word_start = ch in (" ", "\t", ";", "&", "|", "(", ")")
        index += 1
    return "".join(out)


def tokenized_commands(command: str) -> Optional[Tuple[List[List[str]], List[str]]]:
    normalized = _preprocess_shell_command(command)
    if normalized is None:
        return None
    try:
        lexer = shlex.shlex(normalized, posix=True, punctuation_chars=";&|")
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
    """回傳從 '$('/'<('/'>(' 之後起算對應的 ')' 索引；未閉合則回傳 -1。"""
    depth = 1
    quote = ""
    escaped = False
    at_word_start = True
    index = start
    while index < len(command):
        ch = command[index]
        if escaped:
            escaped = False
            at_word_start = False
        elif ch == "\\" and quote != "'":
            escaped = True
            at_word_start = False
        elif not quote and ch == "$" and index + 1 < len(command) and command[index + 1] == "'":
            decoded = _decode_ansic_body(command, index + 2)
            if decoded is None:
                return -1
            index = decoded[1]
            at_word_start = False
            continue
        elif not quote and ch == "#" and at_word_start:
            while index < len(command) and command[index] not in ("\n", "\r"):
                index += 1
            at_word_start = True
            continue
        elif ch == "'" and quote != '"':
            quote = "" if quote == "'" else "'"
            at_word_start = False
        elif ch == '"' and quote != "'":
            quote = "" if quote == '"' else '"'
            at_word_start = False
        elif not quote:
            if ch == "(":
                depth += 1
                at_word_start = True
            elif ch == ")":
                depth -= 1
                if depth == 0:
                    return index
                at_word_start = True
            else:
                at_word_start = ch in (" ", "\t", "\n", "\r", ";", "&", "|")
        index += 1
    return -1


def substitution_danger(command: str, *, block_find_write: bool = False) -> Optional[str]:
    """檢查命令替換與程序替換（尊重單引號、$'...' 與巢狀括號）中的巢狀命令。"""
    quote = ""
    escaped = False
    at_word_start = True
    index = 0
    while index < len(command):
        char = command[index]
        if escaped:
            escaped = False
            at_word_start = False
        elif char == "\\" and quote != "'":
            escaped = True
            at_word_start = False
        elif not quote and char == "$" and index + 1 < len(command) and command[index + 1] == "'":
            decoded = _decode_ansic_body(command, index + 2)
            if decoded is None:
                return None
            index = decoded[1]
            at_word_start = False
            continue
        elif not quote and char == "#" and at_word_start:
            while index < len(command) and command[index] not in ("\n", "\r"):
                index += 1
            at_word_start = True
            continue
        elif char == "'" and quote != '"':
            quote = "" if quote == "'" else "'"
            at_word_start = False
        elif char == '"' and quote != "'":
            quote = "" if quote == '"' else '"'
            at_word_start = False
        elif (
            (char == "$" or (not quote and char in ("<", ">")))
            and index + 1 < len(command)
            and command[index + 1] == "("
            and quote != "'"
        ):
            end = _extract_command_substitution_end(command, index + 2)
            if end == -1:
                return None
            body = command[index + 2:end]
            nested = command_is_dangerous(body, block_find_write=block_find_write)
            if nested:
                return nested
            index = end
            at_word_start = False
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
            at_word_start = False
        else:
            at_word_start = (not quote) and (char in (" ", "\t", "\n", "\r", ";", "&", "|", "(", ")"))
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
    has_delete_flag = any(arg in {"-d", "--delete"} for arg in before_option_terminator(args))
    for arg in positional[1:]:
        if has_delete_flag:
            destination = arg[1:] if arg.startswith("+") else arg
            if destination.startswith("refs/heads/"):
                destination = destination[len("refs/heads/"):]
            if destination in PROTECTED_BRANCHES:
                return True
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
    """循環消耗前置環境變數指派與 sudo／env／command／nohup／timeout 等 wrapper 及其選項。"""
    had_sudo = False
    tokens = list(tokens)
    changed = True
    while tokens and changed:
        changed = False
        if ENV_ASSIGNMENT_RE.match(tokens[0]):
            tokens = tokens[1:]
            changed = True
            continue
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
    if name == "chmod" and any(CHMOD_WORLD_WRITABLE_RE.fullmatch(arg) for arg in before_option_terminator(args)):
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
    if name == "eval":
        eval_args = args[1:] if args and args[0] == "--" else args
        if eval_args:
            nested = command_is_dangerous(" ".join(eval_args), block_find_write=block_find_write)
            if nested:
                return nested
    if name == "xargs":
        index = 0
        while index < len(args) and args[index] != "--" and args[index].startswith("-"):
            flag = args[index]
            index += 1
            if flag in XARGS_VALUE_FLAGS and index < len(args):
                index += 1
        if index < len(args) and args[index] == "--":
            index += 1
        if index < len(args):
            nested = dangerous_tokens(args[index:], block_find_write=block_find_write)
            if nested:
                return nested
    if name in SHELL_INTERPRETERS:
        inline = shell_inline_code(args)
        if inline is not None:
            nested = command_is_dangerous(inline, block_find_write=block_find_write)
            if nested:
                return nested
        for index, arg in enumerate(args):
            if arg == "<<<" and index + 1 < len(args):
                nested = command_is_dangerous(args[index + 1], block_find_write=block_find_write)
                if nested:
                    return nested
            elif arg.startswith("<<<"):
                nested = command_is_dangerous(arg[3:], block_find_write=block_find_write)
                if nested:
                    return nested
            elif arg.startswith("<("):
                joined = " ".join(args[index:])[2:]
                depth = 1
                end_pos = -1
                for pos, ch in enumerate(joined):
                    if ch == "(":
                        depth += 1
                    elif ch == ")":
                        depth -= 1
                        if depth == 0:
                            end_pos = pos
                            break
                inner = joined[:end_pos] if end_pos != -1 else joined
                inner_parsed = tokenized_commands(inner)
                if inner_parsed is not None:
                    for inner_seg in inner_parsed[0]:
                        _, inner_stripped = strip_command_wrappers(inner_seg)
                        if inner_stripped:
                            inner_name = command_name(inner_stripped[0])
                            if inner_name in {"curl", "wget"}:
                                return "下載即執行"
                            if inner_name == "base64" and any(a in {"-d", "-D", "--decode"} for a in inner_stripped[1:]):
                                return "解碼即執行"
                            if inner_name in {"echo", "printf"}:
                                return "管線直譯執行"
                nested = command_is_dangerous(inner, block_find_write=block_find_write)
                if nested:
                    return nested
    elif opaque_interpreter_inline_code(name, args) or (
        name in OPAQUE_INTERPRETERS
        and any(arg == "<<<" or arg.startswith(("<<<", "<<", "<(")) for arg in args)
    ):
        return "直譯器內嵌程式碼無法靜態驗證安全性"
    return None


def dangerous_pipeline(segments: List[List[str]], operators: List[str]) -> Optional[str]:
    interpreters = {"bash", "sh", "zsh", "ksh", "dash", "python", "python3", "perl", "ruby", "node", "php"}
    shell_only = {"bash", "sh", "zsh", "ksh", "dash"}
    if not segments:
        return None
    chains: List[List[List[str]]] = [[segments[0]]]
    for index, operator in enumerate(operators):
        if index + 1 >= len(segments):
            break
        if operator == "|":
            chains[-1].append(segments[index + 1])
        else:
            chains.append([segments[index + 1]])
    for chain in chains:
        if len(chain) < 2:
            continue
        saw_download = False
        saw_b64_decode = False
        saw_echo = False
        for seg in chain:
            _, stripped = strip_command_wrappers(seg)
            if not stripped:
                continue
            cmd = command_name(stripped[0])
            if cmd in interpreters:
                if saw_download:
                    return "下載即執行"
                if saw_b64_decode:
                    return "解碼即執行"
                if saw_echo and cmd in shell_only:
                    return "管線直譯執行"
            if cmd in {"curl", "wget"}:
                saw_download = True
            elif cmd == "base64" and any(arg in {"-d", "-D", "--decode"} for arg in stripped[1:]):
                saw_b64_decode = True
            elif cmd in {"echo", "printf"}:
                saw_echo = True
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
