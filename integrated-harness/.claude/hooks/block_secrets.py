#!/usr/bin/env python3
"""PreToolUse hook：攔截寫入內容中的疑似憑證。"""
import json
import re
import sys
from typing import Optional

PATTERNS = (
    ("AWS Access Key", re.compile(r"AKIA[0-9A-Z]{16}"), None),
    ("私鑰", re.compile(r"-----BEGIN\s+(?:RSA|EC|OPENSSH|DSA|PGP)?\s*PRIVATE KEY-----"), None),
    ("GitHub Token", re.compile(r"gh[pousr]_[A-Za-z0-9]{36,}"), None),
    ("Slack Token", re.compile(r"xox[baprs]-[A-Za-z0-9-]{10,}"), None),
    ("JWT", re.compile(r"eyJ[A-Za-z0-9_-]{10,}\.eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}"), None),
    ("Cloudflare API Token", re.compile(
        r"(?i)cloudflare[_-]?(?:api[_-]?)?token['\"]?\s*[:=]\s*['\"]([A-Za-z0-9_-]{30,})['\"]"
    ), 1),
    ("一般憑證指派", re.compile(
        r"(?i)\b(?:[A-Za-z0-9]+[_-])*(password|passwd|pwd|secret|api[_-]?key|access[_-]?token|auth[_-]?token|client[_-]?secret|connection[_-]?string)(?:[_-][A-Za-z0-9]+)*\b"
        r"\s*[:=]\s*['\"]([^'\"\s]{8,})['\"]"
    ), 2),
    # 刻意要求 = 前後無空白（連線字串慣例），避免誤中 `password = os.environ[...]`
    ("連線字串密碼", re.compile(r"(?i)\b(?:Password|Pwd)=([^;'\"\s]{6,})(?=[;'\"\s]|$)"), 1),
)
PLACEHOLDER = re.compile(
    r"(?i)(YOUR_[A-Za-z0-9_]*|CHANGE_?ME|PLACEHOLDER|EXAMPLE|<[^>]+>|%\([^)]+\)s|\{\{[^}]+}}|REPLACE_ME|xxx+|\*{3,})"
)
BASH_PARAMETER_FALLBACK_ASSIGNMENT = re.compile(
    r"(?i)\b(?:[A-Za-z0-9]+[_-])*(password|passwd|pwd|secret|api[_-]?key|access[_-]?token|auth[_-]?token|client[_-]?secret|connection[_-]?string)(?:[_-][A-Za-z0-9]+)*\b"
    r"\s*=\s*\"?\$\{[A-Za-z_][A-Za-z0-9_]*:[-=]([^}]*)}"
)
BASH_UNQUOTED_ASSIGNMENT = re.compile(
    r"(?i)\b(?:[A-Za-z0-9]+[_-])*(password|passwd|pwd|secret|api[_-]?key|access[_-]?token|auth[_-]?token|client[_-]?secret|connection[_-]?string)(?:[_-][A-Za-z0-9]+)*\b"
    r"\s*=\s*(?!['\"])([^\s;&|]{8,})"
)
BASH_ENV_REFERENCE = re.compile(r"\$(?:[A-Za-z_][A-Za-z0-9_]*|\{[A-Za-z_][A-Za-z0-9_]*})\Z")

# 未加引號的憑證字面值（.env／YAML／設定檔），涵蓋引號規則與 Bash 專用規則抓不到的
# Write／Edit／NotebookEdit／Bash 內容。鍵名可帶底線／連字號前後綴（DB_PASSWORD、API_KEY_PROD）。
UNQUOTED_ASSIGNMENT = re.compile(
    r"(?i)(?:[A-Za-z0-9]+[_-])*(?:password|passwd|pwd|secret|api[_-]?key|access[_-]?token"
    r"|auth[_-]?token|client[_-]?secret|token)(?:[_-][A-Za-z0-9]+)*\s*[:=]\s*([^\s'\"`;&|#]{8,})"
)
REFERENCE_VALUE_PREFIXES = (
    "os.environ", "process.env", "getenv", "system.getenv",
    "environment.", "config.", "env.", "settings.", "vault.",
)
MULTILINE_YAML_SECRET = re.compile(
    r"(?im)^\s*(?:[A-Za-z0-9]+[_-])*(?:password|passwd|pwd|secret|api[_-]?key|access[_-]?token"
    r"|auth[_-]?token|client[_-]?secret)\s*:\s*[|>][-+]?\s*\r?\n[ \t]+([^\s#]{8,})"
)


def looks_like_secret_literal(value: str) -> bool:
    """判斷未加引號的指派值是否像硬寫憑證字面值（而非變數／函式／佔位符參照）。

    修正：先前以 PLACEHOLDER.search 比對整個值，只要值任意處含
    EXAMPLE／PLACEHOLDER 等子字串就整條規則豁免，導致真實憑證附帶這類
    後綴即可繞過（AGK-002）；改為 fullmatch，要求整個值本身就是明確的
    佔位符格式。
    """
    if PLACEHOLDER.fullmatch(value) or value.startswith("$"):
        return False
    if any(ch in value for ch in "()[]"):
        return False
    if value.lower().startswith(REFERENCE_VALUE_PREFIXES):
        return False
    return any(c.isdigit() for c in value) and any(c.isalpha() for c in value)


class HookInputError(ValueError):
    pass


SINGLE_TEXT_FIELDS = {
    "Write": "content",
    "Edit": "new_string",
    "NotebookEdit": "new_source",
    "Bash": "command",
}


def safe_assignment_value(value: str) -> bool:
    return bool(PLACEHOLDER.fullmatch(value) or BASH_ENV_REFERENCE.fullmatch(value))


def deny_reason(kind: str) -> str:
    return f"憑證攔截：偵測到疑似硬編碼的{kind}；請改用環境變數或 Secret Manager。"


def pending_content(tool_name: str, tool_input: dict) -> str:
    """彙整已知寫入工具與 Bash 可能落盤的文字，不遞迴掃描未知 schema。"""
    if not isinstance(tool_input, dict):
        raise HookInputError("tool_input 必須是物件")
    if tool_name in SINGLE_TEXT_FIELDS:
        key = SINGLE_TEXT_FIELDS[tool_name]
        value = tool_input.get(key)
        if not isinstance(value, str):
            raise HookInputError(f"{tool_name}.{key} 必須是文字")
        return value
    if tool_name == "MultiEdit":
        edits = tool_input.get("edits")
        if not isinstance(edits, list) or not edits:
            raise HookInputError("MultiEdit.edits 必須是非空清單")
        parts: list[str] = []
        for edit in edits:
            if not isinstance(edit, dict) or not isinstance(edit.get("new_string"), str):
                raise HookInputError("MultiEdit.edits[].new_string 必須是文字")
            parts.append(edit["new_string"])
        return "\n".join(parts)
    return ""


def check(data: dict) -> Optional[str]:
    """回傳攔截原因；None 表示放行。已知工具 schema 不符時拋出 HookInputError。
    供 guard.py 匯入，不做任何 I/O。"""
    if not isinstance(data, dict):
        raise HookInputError("hook 輸入必須是物件")
    tool_name = data.get("tool_name", "")
    if not isinstance(tool_name, str):
        raise HookInputError("tool_name 必須是文字")
    content = pending_content(tool_name, data.get("tool_input", {}))
    for line in content.splitlines():
        safe_fallback_spans: list[tuple[int, int]] = []
        if tool_name == "Bash":
            for fallback in BASH_PARAMETER_FALLBACK_ASSIGNMENT.finditer(line):
                if not safe_assignment_value(fallback.group(2)):
                    return deny_reason("一般憑證指派")
                safe_fallback_spans.append(fallback.span())
        for kind, pattern, value_group in PATTERNS:
            for hit in pattern.finditer(line):
                if value_group is not None and any(
                    hit.start(value_group) >= start and hit.end(value_group) <= end
                    for start, end in safe_fallback_spans
                ):
                    continue
                if value_group is None or not safe_assignment_value(hit.group(value_group)):
                    return deny_reason(kind)
        for hit in UNQUOTED_ASSIGNMENT.finditer(line):
            if any(
                hit.start() >= start and hit.end() <= end
                for start, end in safe_fallback_spans
            ):
                continue
            if looks_like_secret_literal(hit.group(1)):
                return deny_reason("未加引號的憑證指派")
        if tool_name == "Bash":
            for hit in BASH_UNQUOTED_ASSIGNMENT.finditer(line):
                if any(
                    hit.start() >= start and hit.end() <= end
                    for start, end in safe_fallback_spans
                ):
                    continue
                if not safe_assignment_value(hit.group(2)):
                    return deny_reason("一般憑證指派")
    for hit in MULTILINE_YAML_SECRET.finditer(content):
        if looks_like_secret_literal(hit.group(1)):
            return deny_reason("多行 YAML 憑證指派")
    return None


def main() -> None:
    try:
        data = json.load(sys.stdin)
    except (json.JSONDecodeError, ValueError):
        print("block_secrets: 無法解析 hook 輸入，保守攔截。", file=sys.stderr)
        sys.exit(2)
    try:
        reason = check(data)
    except HookInputError as exc:
        print(f"block_secrets: 已知工具 schema 不符：{exc}。", file=sys.stderr)
        sys.exit(2)
    if reason is not None:
        print(json.dumps({"hookSpecificOutput": {
            "hookEventName": "PreToolUse", "permissionDecision": "deny",
            "permissionDecisionReason": reason,
        }}, ensure_ascii=False))
        sys.exit(0)


if __name__ == "__main__":
    main()
