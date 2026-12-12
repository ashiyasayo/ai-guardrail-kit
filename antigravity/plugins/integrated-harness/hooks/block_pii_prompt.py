#!/usr/bin/env python3
"""
block_pii_prompt.py — 送入模型前的提示詞個資阻擋 hook。

事件：PreInvocation（於 invocationNum == 0 檢查 lastUserInput）
命中時回傳 injectSteps.errorMessage 與 terminationBehavior="terminate"，
在送出模型請求前中止當次執行。
"""
from __future__ import annotations

import os
import sys
from typing import Optional

sys.dont_write_bytecode = True
_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

from hook_protocol import HookInputError, emit_json, emit_noop, read_hook_input
from pii_patterns import find_pii_kinds


def check(data: dict) -> Optional[dict]:
    """回傳 PreInvocation terminate 輸出；None 表示放行。"""
    if not isinstance(data, dict) or data.get("invocationNum") != 0:
        return None
    prompt = data.get("lastUserInput", "")
    if not isinstance(prompt, str) or not prompt:
        return None
    kinds = find_pii_kinds(prompt)
    if not kinds:
        return None
    kinds_text = "、".join(kinds)
    return {
        "injectSteps": [
            {
                "errorMessage": {
                    "userMessage": (
                        f"偵測到疑似個資（{kinds_text}），已於送入模型前阻擋本次提交。"
                        "請先移除或以去識別化方式（如遮罩、假資料）改寫後再重新送出；"
                        "若確有必要處理真實個資，請改用去識別化資料集或另行安全傳輸管道。"
                    )
                }
            }
        ],
        "terminationBehavior": "terminate",
    }


def main() -> None:
    try:
        data = read_hook_input()
    except HookInputError as exc:
        # PreInvocation 維持可恢復邊界，輸入異常不永久鎖死使用者提示。
        print(f"block_pii_prompt: {exc}", file=sys.stderr)
        emit_noop()
    output = check(data)
    if output is not None:
        emit_json(output)
    emit_noop()


if __name__ == "__main__":
    main()
