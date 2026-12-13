"""平台無關的個資偵測與遮罩規則核心（唯一事實來源）。

僅使用 Python 3.9+ 標準函式庫，不含任何 I/O 或平台 hook 協定。
"""

from __future__ import annotations

import re
from typing import Callable, List, Match, Optional, Pattern, Tuple

TAIWAN_ID_PATTERN = re.compile(r"\b[A-Za-z][1289]\d{8}\b")
MOBILE_PATTERN = re.compile(
    r"(?:\+886[- ]?9\d{2}[- ]?\d{3}[- ]?\d{3}|\b09\d{2}[- ]?\d{3}[- ]?\d{3})\b"
)
EMAIL_PATTERN = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
# 台灣地址：縣市＋（區／鄉／鎮／市）＋路／街／大道／村里鄰＋巷弄＋門牌號（含之幾號、全形數字）
TAIWAN_ADDRESS_PATTERN = re.compile(
    r"[一-龥]{2,3}(?:縣|市)[一-龥]{0,6}(?:區|鄉|鎮|市)?"
    r"(?:[一-龥0-9０-９]{1,10}(?:路|街|大道)(?:[一二三四五六七八九十]+段)?|"
    r"[一-龥0-9０-９]{1,6}(?:村|里)(?:(?:(?![鄰巷弄號])[一-龥0-9０-９]){0,6}(?:鄰|巷|弄)){0,3})"
    r"(?:[0-9０-９]{1,4}巷)?(?:[0-9０-９]{1,4}弄)?[0-9０-９]{1,4}(?:之[0-9０-９]{1,3})?號"
)
# 信用卡卡號：13–19 碼，允許以單一空白或連字號分隔；實際有效性交由 Luhn 驗證，
# 避免誤判一般長數字（如訂單編號）
CREDIT_CARD_PATTERN = re.compile(r"\b\d(?:[ -]?\d){12,18}\b")
# 學號：標籤錨定（學號／學生證號／student id／student number）＋英數編號。
STUDENT_ID_PATTERN = re.compile(
    r"(?i)(學號|學生證號|student\s*(?:id|number))([\s:：#]*)([A-Za-z]?\d{6,10})(?!\d)"
)
# 護照號碼：標籤錨定（護照／passport）＋8–9 碼數字。
PASSPORT_PATTERN = re.compile(
    r"(?i)(護照(?:號碼|號)?|passport(?:\s*(?:no\.?|number))?)([\s:：#]*)(\d{8,9})(?!\d)"
)


_TW_ID_LETTER_MAP = {
    "A": 10, "B": 11, "C": 12, "D": 13, "E": 14, "F": 15, "G": 16, "H": 17,
    "I": 34, "J": 18, "K": 19, "L": 20, "M": 21, "N": 22, "O": 35, "P": 23,
    "Q": 24, "R": 25, "S": 26, "T": 27, "U": 28, "V": 29, "W": 32, "X": 30,
    "Y": 31, "Z": 33,
}


def _taiwan_id_valid(match: Match[str]) -> bool:
    """台灣身分證與新式外來人口統一證號（8/9）加權檢核碼驗證。"""
    value = match.group(0).upper()
    code = _TW_ID_LETTER_MAP.get(value[0])
    if code is None:
        return False
    d0, d1 = divmod(code, 10)
    digits = [d0, d1] + [int(ch) for ch in value[1:]]
    weights = (1, 9, 8, 7, 6, 5, 4, 3, 2, 1, 1)
    return sum(d * w for d, w in zip(digits, weights)) % 10 == 0


def _mask_id(match: Match[str]) -> str:
    value = match.group(0)
    return value[:2] + "*" * (len(value) - 3) + value[-1]


def _mask_mobile(match: Match[str]) -> str:
    raw = match.group(0)
    digits = re.sub(r"[^0-9]", "", raw)
    if raw.startswith("+886") and len(digits) == 12:
        return "+886-" + digits[3:6] + "-***-" + digits[-3:]
    return digits[:4] + "*" * 3 + digits[-3:]


def _mask_email(match: Match[str]) -> str:
    local, _, domain = match.group(0).partition("@")
    masked_local = local[0] + "*" * max(len(local) - 1, 1)
    return f"{masked_local}@{domain}"


def _mask_address(match: Match[str]) -> str:
    value = match.group(0)
    keep = re.match(r"[一-龥]{2,3}(?:縣|市)[一-龥]{0,6}(?:區|鄉|鎮|市)?", value)
    prefix = keep.group(0) if keep else value[:3]
    return prefix + "＊" * max(len(value) - len(prefix), 1)


def _mask_credit_card(match: Match[str]) -> str:
    digits = re.sub(r"[^0-9]", "", match.group(0))
    return digits[:4] + " **** **** " + digits[-4:]


def _mask_labeled_number(match: Match[str]) -> str:
    """遮罩標籤錨定規則（學號／護照）的編號部分，保留標籤、分隔符與編號首字。"""
    label, separator, number = match.group(1), match.group(2), match.group(3)
    masked = number[:1] + "*" * max(len(number) - 1, 1)
    return f"{label}{separator}{masked}"


def _luhn_valid(match: Match[str]) -> bool:
    """信用卡 Luhn checksum 驗證，過濾非卡號的長數字。"""
    digits = [int(char) for char in re.sub(r"[^0-9]", "", match.group(0))]
    if not 13 <= len(digits) <= 19:
        return False
    checksum = 0
    for index, digit in enumerate(reversed(digits)):
        if index % 2 == 1:
            digit *= 2
            if digit > 9:
                digit -= 9
        checksum += digit
    return checksum % 10 == 0


Validator = Optional[Callable[[Match[str]], bool]]
Rule = Tuple[str, Pattern[str], Callable[[Match[str]], str], Validator]

RULES: Tuple[Rule, ...] = (
    ("台灣身分證字號", TAIWAN_ID_PATTERN, _mask_id, _taiwan_id_valid),
    ("手機號碼", MOBILE_PATTERN, _mask_mobile, None),
    ("Email", EMAIL_PATTERN, _mask_email, None),
    ("地址", TAIWAN_ADDRESS_PATTERN, _mask_address, None),
    ("信用卡卡號", CREDIT_CARD_PATTERN, _mask_credit_card, _luhn_valid),
    ("學號", STUDENT_ID_PATTERN, _mask_labeled_number, None),
    ("護照號碼", PASSPORT_PATTERN, _mask_labeled_number, None),
)


def find_pii_kinds(text: str) -> List[str]:
    """回傳命中的個資種類名稱清單（去重保序）。"""
    kinds: List[str] = []
    for kind, pattern, _mask, validator in RULES:
        if kind in kinds:
            continue
        for match in pattern.finditer(text):
            if validator is None or validator(match):
                kinds.append(kind)
                break
    return kinds


def redact_text(text: str) -> Tuple[str, List[str]]:
    """對文字套用所有 PII 規則遮罩，回傳（去識別化後內容, 命中種類清單）。"""
    hit_kinds: List[str] = []
    for kind, pattern, mask, validator in RULES:
        def _sub(match: Match[str], _kind: str = kind, _mask=mask, _validator=validator) -> str:
            if _validator is not None and not _validator(match):
                return match.group(0)
            if _kind not in hit_kinds:
                hit_kinds.append(_kind)
            return _mask(match)
        text = pattern.sub(_sub, text)
    return text, hit_kinds
