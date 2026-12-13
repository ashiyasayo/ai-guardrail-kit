#!/usr/bin/env python3
"""
plan_gate.py — 計畫閘門 hook（對應 ORCHESTRATOR.md H 章節：無例外計畫先行）

事件：PreToolUse
matcher：Write|Edit|MultiEdit|NotebookEdit|Bash

行為：
- 攔截所有寫入性操作（檔案寫入/編輯、具變更性的 Bash 指令），
  除非核准旗標檔存在且在有效期內
- 唯讀 Bash 指令（ls、cat、grep、git status 等）一律放行
- 攔截任何試圖操作旗標檔本身的 Bash 指令（防止模型自我核准）

核准方式（由人類在「自己的終端機」執行，不得透過 Claude 執行）：
    touch .claude/.plan_approved

exit code 語意：0 = 放行；2 = 攔截（stderr 回饋給模型）
"""
import json
import os
import re
import shlex
import sys
import time
from typing import Optional

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from readonly_bash_rules import is_read_only_bash as _is_read_only_bash

# 核准旗標檔的有效期（秒）：預設 60 分鐘，過期即失效，避免一次核准永久有效
APPROVAL_TTL_SECONDS = 3600
APPROVAL_FLAG_RELATIVE_PATH = os.path.join(".claude", ".plan_approved")

# 旗標檔指涉樣式：直接寫出檔名，或以 glob 迂迴指涉 .claude 下的檔案
# （如 touch .claude/.plan*），兩者一律視為操作核准旗標。
APPROVAL_FLAG_REFERENCE_PATTERN = re.compile(r"\.plan_approved|\.claude/\S*[*?\[]")


def get_project_dir() -> str:
    """取得專案根目錄：優先使用 CLAUDE_PROJECT_DIR，否則退回目前工作目錄。"""
    return os.environ.get("CLAUDE_PROJECT_DIR", os.getcwd())


def human_shell_quote(value: str) -> str:
    """產生可貼到人類終端的字面參數，避免專案路徑被 shell 解譯。"""
    if os.name == "nt":
        return "'" + value.replace("'", "''") + "'"
    return shlex.quote(value)


def is_approval_valid(flag_path: str) -> bool:
    """檢查核准旗標檔是否存在、非符號連結且未過期。"""
    if os.path.islink(flag_path) or not os.path.isfile(flag_path):
        return False
    age_seconds = time.time() - os.path.getmtime(flag_path)
    return -60 <= age_seconds <= APPROVAL_TTL_SECONDS


def is_read_only_bash(command: str) -> bool:
    """判斷 Bash 指令是否為唯讀（委派給共用 readonly_bash_rules，harness 維持允許 echo）。"""
    return _is_read_only_bash(command, allow_echo=True)


def _is_within(target_real: str, base_real: str) -> bool:
    try:
        return os.path.commonpath([base_real, target_real]) == base_real
    except ValueError:
        return False


def _is_protected_claude_config(target_real: str, project_root: str) -> bool:
    home = os.environ.get("HOME") or os.path.expanduser("~")
    protected_files = {
        os.path.realpath(os.path.join(project_root, ".claude", "settings.json")),
        os.path.realpath(os.path.join(project_root, ".claude", "settings.local.json")),
        os.path.realpath(os.path.join(home, ".claude", "settings.json")),
        os.path.realpath(os.path.join(home, ".claude", "settings.local.json")),
    }
    protected_dirs = (
        os.path.realpath(os.path.join(project_root, ".claude", "hooks")),
        os.path.realpath(os.path.join(home, ".claude", "hooks")),
    )
    return target_real in protected_files or any(_is_within(target_real, d) for d in protected_dirs)


def touches_approval_flag(command: str) -> bool:
    """偵測 Bash 指令是否試圖操作核准旗標檔（防止模型自我核准或延長 TTL）。"""
    return bool(APPROVAL_FLAG_REFERENCE_PATTERN.search(command))


def check(hook_input: dict) -> Optional[str]:
    """回傳攔截原因；None 表示放行。供 guard.py 匯入，不做任何 I/O。"""
    tool_name = hook_input.get("tool_name", "")
    tool_input = hook_input.get("tool_input", {})
    flag_path = os.path.join(get_project_dir(), APPROVAL_FLAG_RELATIVE_PATH)

    if tool_name == "Bash":
        command = tool_input.get("command", "")

        # 鐵則一：任何試圖操作旗標檔的指令，無論核准與否一律攔截
        if touches_approval_flag(command):
            return (
                "計畫閘門：偵測到操作核准旗標檔的指令，已攔截。"
                "核准只能由人類在自己的終端機執行，模型不得自我核准。"
            )

        # 唯讀指令放行（H 章節：計畫核准前只有讀取與分析權）
        if is_read_only_bash(command):
            return None
    else:
        # 鐵則一（檔案工具版）：即使核准有效，也不得以 Write/Edit 觸碰旗標檔，
        # 否則模型可藉改寫旗標更新 mtime、無限延長核准時間窗
        target = tool_input.get("file_path") or tool_input.get("notebook_path") or ""
        if target:
            project_root = get_project_dir()
            target_real = os.path.realpath(os.path.join(project_root, target))
            if target_real == os.path.realpath(flag_path):
                return (
                    "計畫閘門：核准旗標檔只能由人類在自己的終端機操作，"
                    "模型不得透過檔案工具建立、改寫或延長核准。"
                )
            if _is_protected_claude_config(target_real, project_root):
                return ".claude 設定檔與 hooks 只能由人類修改，模型不得透過檔案工具停用或竄改護欄。"

    # 寫入性操作（Write/Edit/MultiEdit/NotebookEdit 或非唯讀 Bash）：檢查核准
    if is_approval_valid(flag_path):
        return None

    approval_command = f"touch {human_shell_quote(os.path.realpath(flag_path))}"
    return (
        "計畫閘門：本操作屬寫入性行為，但未偵測到有效的計畫核准。"
        "請先向人類提交執行計畫（任務分解、指派模型、驗收標準、風險點），"
        f"由人類在其終端機執行 `{approval_command}` 核准後方可施作。"
        "AI 回覆使用者時必須完整照錄上述可複製命令，不得只說需要核准、改用相對路徑或 placeholder。"
        f"核准有效期為 {APPROVAL_TTL_SECONDS // 60} 分鐘。"
    )


def main() -> None:
    try:
        hook_input = json.load(sys.stdin)
    except (json.JSONDecodeError, ValueError):
        # 輸入異常時保守處理：攔截並要求人工確認
        print("plan_gate: 無法解析 hook 輸入 JSON，保守攔截。", file=sys.stderr)
        sys.exit(2)

    reason = check(hook_input)
    if reason is not None:
        print(reason, file=sys.stderr)
        sys.exit(2)


if __name__ == "__main__":
    main()
