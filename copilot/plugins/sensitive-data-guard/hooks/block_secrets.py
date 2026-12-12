"""憑證硬寫偵測（Copilot 協定轉接層；規則核心來自 shared/core/secret_rules.py）。"""
from __future__ import annotations

import os
import sys
from typing import Optional

_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

from secret_rules import find_secret_in_text


def find_secret(content: str) -> Optional[str]:
    """回傳第一個命中的規則名稱，未命中回傳 None。"""
    return find_secret_in_text(content)


def check_content(content: str) -> Optional[str]:
    """回傳阻擋原因；None 表示放行。不做任何 I/O。

    說明文字以英文撰寫、規則名稱沿用與各平台一致的中文（供 parity 測試比對）。
    出站會以 ensure_ascii 轉義中文，仍是合法 JSON。刻意不輸出命中行內容，
    避免憑證出現在對話紀錄中。
    """
    if not content:
        return None
    rule_name = find_secret(content)
    if rule_name is None:
        return None
    return (
        f"Secret blocked: detected a hardcoded credential (rule: {rule_name}). "
        "Move the value to an environment variable or a secret manager and "
        "reference it instead. If this is a real leaked credential, tell a "
        "human to revoke and reissue it now."
    )
