#!/usr/bin/env bash
# redact_sensitive_info.py 行為測試：個資去識別化（改寫後放行，非阻擋）。
set -euo pipefail
if ! python3 -V >/dev/null 2>&1 && python -V >/dev/null 2>&1; then
  python3() { python "$@"; }
fi
export PYTHONUTF8=${PYTHONUTF8:-1}

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
ROOT="$ROOT" python3 - <<'PY'
import json
import os
import subprocess
import sys
from pathlib import Path

root = Path(os.environ["ROOT"])
fixtures = root / "tests/fixtures/claude"


def fixture(name):
    return json.loads((fixtures / name).read_text())


def run(hook, data, env=None):
    run_env = os.environ.copy()
    if env:
        run_env.update(env)
    proc = subprocess.run(
        [sys.executable, str(hook)], input=json.dumps(data), text=True,
        capture_output=True, env=run_env,
    )
    output = json.loads(proc.stdout) if proc.stdout.strip() else None
    specific = output["hookSpecificOutput"] if output else None
    return proc, specific


for base in (
    root / "harness/.claude/hooks",
    root / "claude/plugins/harness/hooks",
    root / "integrated-harness/.claude/hooks",
    root / "claude/plugins/integrated-harness/hooks",
):
    hook = base / "redact_sensitive_info.py"

    # 命中個資：allow + updatedInput 改寫內容，原文不得外流到 stdout/stderr
    data = fixture("pii-write.json")
    proc, specific = run(hook, data)
    assert proc.returncode == 0, (hook, proc.stdout, proc.stderr)
    assert specific is not None, (hook, proc.stdout)
    assert specific["permissionDecision"] == "allow", specific
    updated = specific.get("updatedInput")
    assert updated is not None, specific
    content = updated["content"]
    assert "A123456789" not in content, content
    assert "0912345678" not in content, content
    assert "test.user@example.com" not in content, content
    assert "台北市大安區羅斯福路四段1號" not in content, content
    assert "4111-1111-1111-1111" not in content, content
    # 連續 16 碼且 Luhn 通過的卡號也要遮罩
    assert "4111111111111111" not in content, content
    # 標籤錨定的學號、護照號碼要遮罩（保留標籤、遮罩編號）
    assert "學號 B01201001" not in content, content
    assert "護照號碼 310123456" not in content, content
    # Luhn 不通過的長數字（如訂單編號）不得被誤遮罩，原值須保留
    assert "1234567890123456" in content, content
    assert "A123456789" not in proc.stdout, proc.stdout
    assert "0912345678" not in proc.stdout, proc.stdout
    assert "4111-1111-1111-1111" not in proc.stdout, proc.stdout
    assert "4111111111111111" not in proc.stdout, proc.stdout

    # 未命中個資：不輸出任何 hookSpecificOutput（放行、不改寫）
    clean = fixture("allow.json")
    proc, specific = run(hook, clean)
    assert proc.returncode == 0, (hook, proc.stdout, proc.stderr)
    assert specific is None, specific

    # guard.py 統一進入點也要能觸發改寫（同一輸入經 guard 仍得到 updatedInput）；
    # 以排程任務環境變數豁免 plan_gate，聚焦驗證本 hook 的改寫行為有掛載到 guard。
    guard = base / "guard.py"
    proc, specific = run(guard, data, env={"CLAUDE_SCHEDULED_TASK": "1"})
    assert proc.returncode == 0, (guard, proc.stdout, proc.stderr)
    assert specific is not None and specific.get("updatedInput") is not None, (guard, proc.stdout)

    # MultiEdit 含 NUL 位元組 (\x00) 時不得因分隔符衝突而破壞陣列長度或還原錯誤
    nul_event = {
        "hook_event_name": "PreToolUse",
        "tool_name": "MultiEdit",
        "tool_input": {
            "file_path": "a.txt",
            "edits": [
                {"old_string": "a", "new_string": "before\x00A123456789"},
                {"old_string": "b", "new_string": "second\x00test@example.com"},
            ],
        },
    }
    proc, specific = run(hook, nul_event)
    assert proc.returncode == 0 and specific is not None, (hook, proc.stdout, proc.stderr)
    edits_out = specific["updatedInput"]["edits"]
    assert len(edits_out) == 2 and "\x00" in edits_out[0]["new_string"] and "\x00" in edits_out[1]["new_string"], edits_out
    assert "A123456789" not in edits_out[0]["new_string"] and "test@example.com" not in edits_out[1]["new_string"], edits_out

    # 非法 JSON 輸入須回傳 exit 2 且 stderr 明確標示「保守攔截」
    bad_proc = subprocess.run(
        [sys.executable, str(hook)], input="{bad", text=True, capture_output=True,
    )
    assert bad_proc.returncode == 2 and "保守攔截" in bad_proc.stderr and "保守放行" not in bad_proc.stderr, bad_proc

print("PASS: redact_sensitive_info 行為符合預期")
PY
