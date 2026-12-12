#!/usr/bin/env python3
"""
PreToolUse hook: Decomposition Gate for the Deep-and-Broad Reasoning Protocol.

封鎖寫入類工具、具寫入意圖的 Bash 指令與所有 PowerShell 工具呼叫，
直到「第一階段拆解」產出物存在且包含必要標記。
搭配 CLAUDE.md 的拆解閘門（decomposition gate）流程使用。

設計原則：最小可稽核規則集（minimal auditable rules）。
WRITE_INTENT_PATTERNS 刻意保持精簡，只涵蓋明確的檔案變更指令，
不試圖窮舉所有可能的寫入路徑；未匹配者交回正常權限流程裁決。
"""
import json
import os
import re
import shlex
import sys
from typing import Optional

# 拆解產出物的相對路徑（相對於專案根目錄）
GATE_FILE_RELATIVE_PATH = ".claude/plan/decomposition.md"

# 逃生口：此檔案存在時停用關卡（緊急修復用）
GATE_BYPASS_RELATIVE_PATH = ".claude/plan/.gate_disabled"

# 逃生口檔名（供保護檢查用）：只能由人類在自己的終端機建立，
# 模型不得透過寫入工具或 Bash 自建以自我停用關卡。
GATE_BYPASS_BASENAME = ".gate_disabled"

# 拆解檔案所在目錄（寫入此目錄的操作一律放行，避免雞生蛋問題）
PLAN_DIR_RELATIVE_PATH = ".claude/plan/"

# 拆解檔案中必須出現的標記（對應思考協定第一階段的三項產出）
REQUIRED_MARKERS = [
    "## 已知資訊",
    "## 缺少的資訊",
    "【假設】",
]

# 受關卡管制的檔案編輯工具（讀取類工具一律放行）
GATED_TOOLS = {"Write", "Edit", "MultiEdit", "NotebookEdit"}

# Bash 寫入意圖偵測：最小可稽核規則集（3 條）。
# 每項為 (規則名稱, 已編譯的 regex)，規則名稱會出現在 deny 訊息中，便於稽核與除錯。
# 比對前會先以 REDIRECT_NOISE_PATTERN 移除無害的重導向（/dev/null、fd 複製），
# 豁免機制只有這一處。
WRITE_INTENT_PATTERNS = [
    ("redirection", re.compile(r">{1,2}")),                        # > 與 >> 重導向寫檔
    ("file-mutation", re.compile(
        r"(?:^|[|;&]\s*)(?:sudo\s+)?(rm|mv|cp|mkdir|touch)\b")),   # 常見檔案變更指令
    ("sed-in-place", re.compile(r"\bsed\b[^|;&]*\s-[a-zA-Z]*i")),  # sed -i 就地修改
    # 會把內容寫入任意檔案的長選項：git/其他工具的 --output=<path>、
    # sed/GNU 工具的 --in-place。這些不含上列短旗標或重導向，需獨立偵測。
    ("write-flag", re.compile(r"(?:^|\s)--(?:output|in-place)(?:[=\s]|$)")),
]

# 無害重導向的正規化：比對前先移除 >/dev/null、2>/dev/null、2>&1 等
REDIRECT_NOISE_PATTERN = re.compile(r"\d?>{1,2}\s*(?:/dev/null|/dev/stderr)|\d?>&\d")


def emit_decision(decision: str, reason: str) -> None:
    """輸出 PreToolUse 專用的 JSON 決策並結束。"""
    print(json.dumps({
        "hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "permissionDecision": decision,
            "permissionDecisionReason": reason,
        }
    }, ensure_ascii=False))
    sys.exit(0)


def extract_tool_target_path(tool_input: dict) -> str:
    """從 Write/Edit/MultiEdit/NotebookEdit 工具輸入取得目標檔案路徑。"""
    if not isinstance(tool_input, dict):
        return ""
    for key in ("file_path", "notebook_path"):
        value = tool_input.get(key)
        if isinstance(value, str):
            return value
    return ""


def resolve_under_project(project_dir: str, raw_path: str) -> str:
    """將專案相對路徑或絕對路徑正規化為真實絕對路徑。"""
    root_real = os.path.realpath(project_dir)
    candidate = raw_path if os.path.isabs(raw_path) else os.path.join(root_real, raw_path)
    return os.path.realpath(candidate)


def is_within_dir(target_real: str, base_real: str) -> bool:
    """檢查 target_real 是否位於 base_real 目錄之內（含自身）。"""
    try:
        return os.path.commonpath([base_real, target_real]) == base_real
    except ValueError:
        return False


def targets_bypass_file(tool_name: str, tool_input: dict) -> bool:
    """偵測工具是否試圖建立或寫入逃生口檔案 .gate_disabled。

    比照 harness／integrated-harness 的 plan_gate.py 對 .plan_approved 的保護：
    只要寫入工具目標路徑或 Bash 指令字串涉及該檔名，一律視為試圖自建逃生口。
    """
    if tool_name in GATED_TOOLS:
        path = extract_tool_target_path(tool_input)
        return bool(path) and GATE_BYPASS_BASENAME in path.replace("\\", "/")
    if tool_name in ("Bash", "PowerShell"):
        command = tool_input.get("command", "")
        return isinstance(command, str) and GATE_BYPASS_BASENAME in command
    return False


def resolve_project_dir(hook_input: dict) -> str:
    """優先使用 CLAUDE_PROJECT_DIR，退而使用 hook 輸入中的 cwd。"""
    return os.environ.get("CLAUDE_PROJECT_DIR") or hook_input.get("cwd", ".")


def check_gate(project_dir: str) -> tuple[bool, str]:
    """
    檢查關卡是否滿足。
    回傳 (是否放行, 原因說明)。
    """
    bypass_path = os.path.join(project_dir, GATE_BYPASS_RELATIVE_PATH)
    if os.path.isfile(bypass_path):
        return True, "Gate bypass file present"

    gate_path = os.path.join(project_dir, GATE_FILE_RELATIVE_PATH)
    if not os.path.isfile(gate_path):
        return False, (
            f"Plan gate: 找不到拆解產出物 {GATE_FILE_RELATIVE_PATH}。"
            "請先完成思考協定第一階段（拆解），將結果寫入該檔案後再進行修改。"
            "檔案須包含：## 已知資訊、## 缺少的資訊、以及至少一個【假設】標記。"
        )

    try:
        with open(gate_path, "r", encoding="utf-8") as f:
            content = f.read()
    except (OSError, UnicodeDecodeError) as e:
        # 讀取失敗或非 UTF-8 內容一律 fail closed（deny）
        return False, f"Plan gate: 無法讀取拆解檔案（{e}）。"

    missing_markers = [m for m in REQUIRED_MARKERS if m not in content]
    if missing_markers:
        return False, (
            "Plan gate: 拆解產出物不完整，缺少必要標記："
            f"{'、'.join(missing_markers)}。請補齊後再進行修改。"
        )

    return True, "Decomposition artifact verified"


def is_plan_dir_only_bash(command: str, project_dir: str) -> bool:
    """僅當單一 Bash 指令的所有寫入目標皆嚴格位於 .claude/plan/ 目錄內時回傳 True。"""
    if not isinstance(command, str) or re.search(r"[;&|`\n\r]|\$\(", command):
        return False
    normalized = REDIRECT_NOISE_PATTERN.sub(" ", command).strip()
    if not normalized:
        return False
    plan_dir_real = os.path.realpath(os.path.join(os.path.realpath(project_dir), ".claude", "plan"))

    cmd_for_tokens = normalized
    if ">" in normalized:
        redirect_targets = re.findall(r">{1,2}\s*([^\s;&|<>]+)", normalized)
        if not redirect_targets:
            return False
        if not all(
            is_within_dir(resolve_under_project(project_dir, target.strip("'\"")), plan_dir_real)
            for target in redirect_targets
        ):
            return False
        cmd_for_tokens = re.sub(r"\d?>{1,2}\s*[^\s;&|<>]+", " ", normalized).strip()
        if not any(
            pattern.search(cmd_for_tokens)
            for rule_name, pattern in WRITE_INTENT_PATTERNS
            if rule_name != "redirection"
        ):
            return True

    try:
        tokens = shlex.split(cmd_for_tokens, posix=True)
    except ValueError:
        return False
    if not tokens:
        return False
    cmd_name = os.path.basename(tokens[0])
    positional = [arg for arg in tokens[1:] if not arg.startswith("-")]
    flags = [arg for arg in tokens[1:] if arg.startswith("-")]
    if cmd_name == "cp":
        if any(f.startswith("-t") or f.startswith("--target-directory") for f in flags):
            return False
        return len(positional) >= 2 and is_within_dir(resolve_under_project(project_dir, positional[-1]), plan_dir_real)
    if cmd_name == "mv":
        if any(f.startswith("-t") or f.startswith("--target-directory") for f in flags):
            return False
        return len(positional) >= 2 and all(
            is_within_dir(resolve_under_project(project_dir, arg), plan_dir_real) for arg in positional
        )
    if cmd_name in {"mkdir", "touch"}:
        return len(positional) >= 1 and all(
            is_within_dir(resolve_under_project(project_dir, arg), plan_dir_real) for arg in positional
        )
    return False


def detect_bash_write_intent(command: str, project_dir: str = ".") -> Optional[str]:
    """
    偵測 Bash 指令是否具寫入意圖。
    回傳匹配的規則名稱；無寫入意圖則回傳 None。
    """
    # 僅在整個指令只寫入 .claude/plan/ 目錄（如複製範本）時豁免，嚴禁子字串比對繞過
    if is_plan_dir_only_bash(command, project_dir):
        return None

    # 先移除無害的重導向（/dev/null、fd 複製），再進行比對——唯一的豁免機制
    normalized_command = REDIRECT_NOISE_PATTERN.sub(" ", command)

    for rule_name, pattern in WRITE_INTENT_PATTERNS:
        if pattern.search(normalized_command):
            return rule_name
    return None


def main() -> None:
    try:
        hook_input = json.load(sys.stdin)
    except (json.JSONDecodeError, ValueError):
        print("Plan gate: hook 輸入解析失敗，保守攔截。", file=sys.stderr)
        sys.exit(2)
    if not isinstance(hook_input, dict):
        print("Plan gate: hook 輸入必須是 JSON 物件，保守攔截。", file=sys.stderr)
        sys.exit(2)

    tool_name = hook_input.get("tool_name", "")
    tool_input = hook_input.get("tool_input", {})
    if not isinstance(tool_input, dict):
        print("Plan gate: tool_input 必須是 JSON 物件，保守攔截。", file=sys.stderr)
        sys.exit(2)

    # 逃生口保護：優先於一切關卡判斷。.gate_disabled 只能由人類在終端機建立，
    # 模型不得透過寫入工具或 Bash 自建以停用關卡（否則等同關卡形同虛設）。
    if targets_bypass_file(tool_name, tool_input):
        emit_decision(
            "deny",
            "逃生口 .claude/plan/.gate_disabled 只能由人類在自己的終端機建立；"
            "模型不得透過寫入工具或 Bash 自建以停用拆解閘門。",
        )

    project_dir = resolve_project_dir(hook_input)

    if tool_name in GATED_TOOLS:
        # 檔案編輯工具：僅在目標真實路徑精確對應拆解檔（且非 symlink）時放行，避免雞生蛋問題
        target_path = extract_tool_target_path(tool_input)
        gate_raw = os.path.join(os.path.realpath(project_dir), GATE_FILE_RELATIVE_PATH)
        if (
            target_path
            and not os.path.islink(gate_raw)
            and resolve_under_project(project_dir, target_path) == os.path.realpath(gate_raw)
        ):
            emit_decision("allow", "Writing the decomposition artifact itself is permitted.")
        matched_rule = "file-editing-tool"
    elif tool_name == "Bash":
        # Bash：僅在偵測到寫入意圖時受關卡管制，唯讀指令放行
        command = tool_input.get("command", "")
        matched_rule = detect_bash_write_intent(command, project_dir)
        if matched_rule is None:
            sys.exit(0)
    elif tool_name == "PowerShell":
        # WRITE_INTENT_PATTERNS 依 Bash 語法撰寫，無法可靠辨識 PowerShell 的寫入
        # （Set-Content、Out-File、Copy-Item 等），因此一律視為寫入（fail closed）
        matched_rule = "powershell-tool"
    else:
        # 其他工具直接放行（不做任何決策，走正常權限流程）
        sys.exit(0)

    passed, reason = check_gate(project_dir)

    if passed:
        # 關卡滿足：不強制 allow，交回正常權限流程裁決
        sys.exit(0)

    emit_decision("deny", f"{reason}（觸發規則：{matched_rule}）")


if __name__ == "__main__":
    main()
