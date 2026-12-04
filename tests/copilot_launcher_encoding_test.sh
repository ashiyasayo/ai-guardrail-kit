#!/usr/bin/env bash
#
# 驗證 Copilot Windows 啟動器（launch.ps1）具備 UTF-8 BOM，且在 Windows PowerShell 5.1 下
# 能正確解析並轉發含中文的 UTF-8 JSON 到 Python hook（不發生 CP950 解析錯誤或 fail-open）。
set -euo pipefail
if ! python3 -V >/dev/null 2>&1 && python -V >/dev/null 2>&1; then
  python3() { python "$@"; }
fi
export PYTHONUTF8=${PYTHONUTF8:-1}

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
ROOT="$ROOT" python3 - <<'PY'
import base64
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

root = Path(os.environ["ROOT"])
launchers = (
    root / "copilot/plugins/decomposition-gate/hooks/launch.ps1",
    root / "copilot/plugins/sensitive-data-guard/hooks/launch.ps1",
)
for launcher in launchers:
    raw = launcher.read_bytes()
    assert raw.startswith(b"\xef\xbb\xbf"), f"missing UTF-8 BOM: {launcher}"
    assert not raw.startswith(b"\xef\xbb\xbf\xef\xbb\xbf"), f"double UTF-8 BOM: {launcher}"

ps = shutil.which("powershell.exe")
if not ps:
    print("SKIP: powershell.exe unavailable; verified UTF-8 BOM only")
    raise SystemExit(0)


def run_ps(command_expr: str, payload: dict, env: dict, codepage: int | None = None) -> dict:
    if codepage is None:
        args = [ps, "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", command_expr]
    else:
        cmd_exe = shutil.which("cmd.exe")
        assert cmd_exe, "cmd.exe unavailable for codepage verification"
        encoded = base64.b64encode(command_expr.encode("utf-16-le")).decode("ascii")
        ps_exec = ps if " " not in ps else Path(ps).name
        args = [
            cmd_exe,
            "/c",
            f"chcp {codepage} >nul && {ps_exec} -NoProfile -ExecutionPolicy Bypass -EncodedCommand {encoded}",
        ]
    proc = subprocess.run(
        args,
        input=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        capture_output=True,
        env=env,
        check=False,
    )
    assert proc.returncode == 0, (command_expr, codepage, proc.returncode, proc.stderr.decode("utf-8", "replace"))
    stdout = proc.stdout.decode("utf-8").strip()
    assert stdout, f"empty stdout (fail-open risk) for {command_expr} (codepage={codepage})"
    return json.loads(stdout)


with tempfile.TemporaryDirectory() as td:
    project = Path(td).resolve()
    (project / ".github/guardrail/plan").mkdir(parents=True)
    env = os.environ.copy()
    env["GUARDRAIL_PYTHON"] = sys.executable

    dg_launcher = str(launchers[0])
    dg_event = {
        "hook_event_name": "PreToolUse",
        "session_id": "s1",
        "transcript_path": "t1",
        "tool_name": "create_file",
        "tool_input": {"filePath": "src/測試.py", "content": "print('中文')"},
        "tool_use_id": "u1",
        "cwd": str(project),
    }
    dg_out = run_ps(f"& '{dg_launcher}'", dg_event, env)["hookSpecificOutput"]
    assert dg_out["permissionDecision"] == "deny", dg_out
    assert "Plan gate:" in dg_out["permissionDecisionReason"], dg_out

    sdg_launcher = str(launchers[1])
    sdg_secret = "pass" + 'word="' + "ActualSecret123" + '"'
    sdg_pre_event = {
        "hook_event_name": "PreToolUse",
        "session_id": "s1",
        "transcript_path": "t1",
        "tool_name": "create_file",
        "tool_input": {"filePath": "src/設定.py", "content": sdg_secret},
        "tool_use_id": "u2",
        "cwd": str(project),
    }
    sdg_pre_out = run_ps(f"& '{sdg_launcher}' sensitive_data_guard.py PreToolUse", sdg_pre_event, env)["hookSpecificOutput"]
    assert sdg_pre_out["hookEventName"] == "PreToolUse", sdg_pre_out
    assert sdg_pre_out["permissionDecision"] == "deny", sdg_pre_out
    assert "Secret blocked:" in sdg_pre_out["permissionDecisionReason"], sdg_pre_out

    sdg_prompt_event = {
        "hook_event_name": "UserPromptSubmit",
        "session_id": "s1",
        "transcript_path": "t1",
        "cwd": str(project),
        "prompt": "測試個資 A123" + "456789",
    }
    sdg_prompt_out = run_ps(f"& '{sdg_launcher}' block_pii_prompt.py UserPromptSubmit", sdg_prompt_event, env)["hookSpecificOutput"]
    assert sdg_prompt_out["hookEventName"] == "UserPromptSubmit", sdg_prompt_out
    assert sdg_prompt_out["permissionDecision"] == "deny", sdg_prompt_out
    assert "Personal data blocked:" in sdg_prompt_out["permissionDecisionReason"], sdg_prompt_out

    if shutil.which("cmd.exe"):
        dg_cp65001 = run_ps(f"& '{dg_launcher}'", dg_event, env, codepage=65001)["hookSpecificOutput"]
        assert dg_cp65001["permissionDecision"] == "deny", dg_cp65001
        assert "Plan gate:" in dg_cp65001["permissionDecisionReason"], dg_cp65001

        sdg_cp65001 = run_ps(f"& '{sdg_launcher}' sensitive_data_guard.py PreToolUse", sdg_pre_event, env, codepage=65001)["hookSpecificOutput"]
        assert sdg_cp65001["hookEventName"] == "PreToolUse", sdg_cp65001
        assert sdg_cp65001["permissionDecision"] == "deny", sdg_cp65001
        assert "Secret blocked:" in sdg_cp65001["permissionDecisionReason"], sdg_cp65001

print("PASS: Copilot launch.ps1 UTF-8 BOM, CP65001, and PowerShell execution checks")
PY
