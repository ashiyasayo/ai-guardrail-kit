"""平台無關的硬編碼憑證／秘密偵測規則核心（唯一事實來源）。

僅使用 Python 3.9+ 標準函式庫，不含任何 I/O 或平台 hook 協定。
"""

from __future__ import annotations

import re
from typing import List, Optional, Tuple

SECRET_PATTERNS = (
    ("AWS Access Key", re.compile(r"AKIA[0-9A-Z]{16}"), None),
    ("私鑰", re.compile(r"-----BEGIN\s+(?:RSA|EC|OPENSSH|DSA|PGP)?\s*PRIVATE KEY-----"), None),
    ("GitHub Token", re.compile(r"gh[pousr]_[A-Za-z0-9]{36,}"), None),
    ("Slack Token", re.compile(r"xox[baprs]-[A-Za-z0-9-]{10,}"), None),
    ("JWT", re.compile(r"eyJ[A-Za-z0-9_-]{10,}\.eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}"), None),
    (
        "Cloudflare API Token",
        re.compile(
            r"(?i)cloudflare[_-]?(?:api[_-]?)?token['\"]?\s*[:=]\s*['\"]([A-Za-z0-9_-]{30,})['\"]"
        ),
        1,
    ),
    (
        "一般憑證指派",
        re.compile(
            r"(?i)\b(?:[A-Za-z0-9]+[_-])*(?:password|passwd|pwd|secret|api[_-]?key|"
            r"access[_-]?token|auth[_-]?token|client[_-]?secret|connection[_-]?string)"
            r"(?:[_-][A-Za-z0-9]+)*\b\s*[:=]\s*['\"]([^'\"\s]{8,})['\"]"
        ),
        1,
    ),
    # 刻意要求 = 前後無空白（連線字串慣例），避免誤中 `password = os.environ[...]`
    ("連線字串密碼", re.compile(r"(?i)\b(?:Password|Pwd)=([^;'\"\s]{6,})(?=[;'\"\s]|$)"), 1),
)

# 一律以 fullmatch 比對擷取出的憑證值本身，防止真實憑證附帶 EXAMPLE／PLACEHOLDER 後綴繞過（AGK-002）。
PLACEHOLDER_PATTERN = re.compile(
    r"(?i)(?:(?-i:YOUR_[A-Z0-9_]+)|CHANGE_?ME|PLACEHOLDER|EXAMPLE|REPLACE_ME"
    r"|<[^<>]+>|\$\{[A-Za-z_][A-Za-z0-9_]*\}|%\([^()]+\)s|\{\{[^{}]+\}\}|x{3,}|\*{3,})"
)

BASH_ENV_REFERENCE = re.compile(r"\$(?:[A-Za-z_][A-Za-z0-9_]*|\{[A-Za-z_][A-Za-z0-9_]*})\Z")

BASH_PARAMETER_FALLBACK_PATTERN = re.compile(
    r"(?i)\b(?:[A-Za-z0-9]+[_-])*(?:password|passwd|pwd|secret|api[_-]?key|access[_-]?token|"
    r"auth[_-]?token|client[_-]?secret|connection[_-]?string)(?:[_-][A-Za-z0-9]+)*\b"
    r"\s*[:=]\s*['\"]?\$\{[A-Za-z_][A-Za-z0-9_]*:?[-=+]((?:[^{}]|\{[^{}]*\})*)\}['\"]?"
)

BASH_UNQUOTED_ASSIGNMENT_PATTERN = re.compile(
    r"(?i)\b(?:[A-Za-z0-9]+[_-])*(?:password|passwd|pwd|secret|api[_-]?key|access[_-]?token|"
    r"auth[_-]?token|client[_-]?secret|connection[_-]?string)(?:[_-][A-Za-z0-9]+)*\b"
    r"\s*=\s*(?!['\"])([^\s;&|]{8,})"
)

UNQUOTED_ASSIGNMENT_PATTERN = re.compile(
    r"(?i)(?:[A-Za-z0-9]+[_-])*(?:password|passwd|pwd|secret|api[_-]?key|access[_-]?token"
    r"|auth[_-]?token|client[_-]?secret|token)(?:[_-][A-Za-z0-9]+)*\s*[:=]\s*([^\s'\"`;&|#]{8,})"
)

REFERENCE_VALUE_PREFIXES = (
    "os.environ", "process.env", "getenv", "system.getenv",
    "environment.", "config.", "env.", "settings.", "vault.",
)

MULTILINE_YAML_SECRET_PATTERN = re.compile(
    r"(?im)^\s*(?:[A-Za-z0-9]+[_-])*(?:password|passwd|pwd|secret|api[_-]?key|access[_-]?token"
    r"|auth[_-]?token|client[_-]?secret)\s*:\s*[|>][-+]?\s*\r?\n[ \t]+([^\s#]{8,})"
)


def looks_like_secret_literal(value: str) -> bool:
    """判斷未加引號的指派值是否像硬寫憑證字面值（而非變數／函式／佔位符參照）。"""
    if PLACEHOLDER_PATTERN.fullmatch(value) or value.startswith("$"):
        return False
    if any(ch in value for ch in "()[]"):
        return False
    if value.lower().startswith(REFERENCE_VALUE_PREFIXES):
        return False
    return any(c.isdigit() for c in value) and any(c.isalpha() for c in value)


def safe_assignment_value(value: str) -> bool:
    """判斷指派值是否為明確佔位符或環境變數參照。"""
    return bool(PLACEHOLDER_PATTERN.fullmatch(value) or BASH_ENV_REFERENCE.fullmatch(value))


def _inside_spans(start: int, end: int, spans: List[Tuple[int, int]]) -> bool:
    return any(start >= span_start and end <= span_end for span_start, span_end in spans)


def find_secret_in_text(
    content: str,
    *,
    is_shell: bool = False,
    check_shell_assignments: bool = False,
) -> Optional[str]:
    """掃描純文字中的疑似硬寫憑證；回傳命中的規則名稱（不含憑證值本身），未命中回傳 None。"""
    if not isinstance(content, str) or not content:
        return None

    for line in content.splitlines():
        safe_fallback_spans: List[Tuple[int, int]] = []
        for fallback in BASH_PARAMETER_FALLBACK_PATTERN.finditer(line):
            fallback_val = fallback.group(1)
            if fallback_val and not safe_assignment_value(fallback_val):
                return "一般憑證指派"
            safe_fallback_spans.append(fallback.span())

        for kind, pattern, value_group in SECRET_PATTERNS:
            for hit in pattern.finditer(line):
                if value_group is not None and _inside_spans(
                    hit.start(value_group), hit.end(value_group), safe_fallback_spans
                ):
                    continue
                if value_group is None or not safe_assignment_value(hit.group(value_group)):
                    return kind

        for hit in UNQUOTED_ASSIGNMENT_PATTERN.finditer(line):
            if _inside_spans(hit.start(), hit.end(), safe_fallback_spans):
                continue
            if looks_like_secret_literal(hit.group(1)):
                return "未加引號的憑證指派"

        if is_shell:
            for hit in BASH_UNQUOTED_ASSIGNMENT_PATTERN.finditer(line):
                if _inside_spans(hit.start(), hit.end(), safe_fallback_spans):
                    continue
                if not safe_assignment_value(hit.group(1)):
                    return "一般憑證指派"
        elif check_shell_assignments:
            for hit in BASH_UNQUOTED_ASSIGNMENT_PATTERN.finditer(line):
                if _inside_spans(hit.start(), hit.end(), safe_fallback_spans):
                    continue
                if looks_like_secret_literal(hit.group(1)):
                    return "一般憑證指派"

    for hit in MULTILINE_YAML_SECRET_PATTERN.finditer(content):
        if looks_like_secret_literal(hit.group(1)):
            return "多行 YAML 憑證指派"

    return None
