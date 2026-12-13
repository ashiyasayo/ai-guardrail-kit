#!/usr/bin/env bash
set -euo pipefail
if ! python3 -V >/dev/null 2>&1 && python -V >/dev/null 2>&1; then
  python3() { python "$@"; }
fi
export PYTHONUTF8=${PYTHONUTF8:-1}

repo=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
cd "$repo"

python3 - <<'PY'
import atexit
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

repo = Path.cwd()
tmp = Path(tempfile.mkdtemp(prefix="agk-agy-test-"))
atexit.register(shutil.rmtree, tmp, True)
plugins_root = repo / "antigravity" / "plugins"

# 語料以相鄰字串組出，避免本檔案出現連續個資／秘密字面值
PII_ID = "A" "123456789"
PII_MOBILE = "0912" "345678"
PII_EMAIL = "user" "@example.org"
SECRET_AWS = "AKIA" "IOSFODNN7EXAMPLE"
SECRET_GH = "ghp_" + "a" * 36


def run_hook(mode: str, event: str, script: str, payload, env_override=None):
    plugin_dir = plugins_root / mode
    env = {k: v for k, v in os.environ.items() if k != "AI_GUARDRAIL_PYTHON"}
    env["PYTHONUTF8"] = "1"
    env["PLUGIN_ROOT"] = str(plugin_dir)
    if env_override:
        env.update(env_override)
    stdin_bytes = payload.encode("utf-8") if isinstance(payload, str) else json.dumps(payload).encode("utf-8")
    cmd = [shutil.which("sh") or "sh", "./hooks/launch.sh", event, script] if os.name == "nt" else ["./hooks/launch.sh", event, script]
    proc = subprocess.run(
        cmd,
        cwd=str(plugin_dir),
        input=stdin_bytes,
        capture_output=True,
        env=env,
        check=False,
    )
    assert proc.returncode == 0, f"{mode}/{event}/{script} exited {proc.returncode}: {proc.stderr.decode()}"
    return json.loads(proc.stdout.decode("utf-8"))


def pre_tool(project: Path, name: str, args: dict):
    return {
        "conversationId": "conv-main",
        "rootConversationId": "conv-main",
        "workspacePaths": [str(project)],
        "cwd": str(project),
        "hookEventName": "PreToolUse",
        "toolCall": {"id": "call-1", "name": name, "args": args},
    }


def pre_invocation(project: Path, prompt: str, inv_num: int = 0):
    return {
        "conversationId": "conv-main",
        "rootConversationId": "conv-main",
        "workspacePaths": [str(project)],
        "cwd": str(project),
        "hookEventName": "PreInvocation",
        "invocationNum": inv_num,
        "lastUserInput": prompt,
    }


def session_start(project: Path, conv_id: str = "conv-main", root_id: str = "conv-main"):
    return {
        "conversationId": conv_id,
        "rootConversationId": root_id,
        "workspacePaths": [str(project)],
        "cwd": str(project),
        "hookEventName": "SessionStart",
    }


# 1. Launcher fail-closed 檢查
out = run_hook(
    "decomposition-gate",
    "PreToolUse",
    "decomposition_gate.py",
    pre_tool(tmp, "read_file", {"Path": "a.txt"}),
    {"AI_GUARDRAIL_PYTHON": "/nonexistent/python"},
)
assert out["decision"] == "deny"
out = run_hook(
    "sensitive-data-guard",
    "PreInvocation",
    "block_pii_prompt.py",
    pre_invocation(tmp, "hello"),
    {"AI_GUARDRAIL_PYTHON": "/nonexistent/python"},
)
assert out == {}
out = run_hook("decomposition-gate", "PreToolUse", "decomposition_gate.py", "{bad json")
assert out["decision"] == "deny"

# 2. decomposition-gate
dg_proj = tmp / "dg_proj"
dg_proj.mkdir()
assert run_hook("decomposition-gate", "PreToolUse", "decomposition_gate.py", pre_tool(dg_proj, "write_file", {"Path": "src/a.py", "Content": "x"}))["decision"] == "deny"
assert run_hook("decomposition-gate", "PreToolUse", "decomposition_gate.py", pre_tool(dg_proj, "edit_file", {"Path": "src/a.py", "Replacement": "x"}))["decision"] == "deny"
assert run_hook("decomposition-gate", "PreToolUse", "decomposition_gate.py", pre_tool(dg_proj, "run_command", {"CommandLine": "touch foo.txt"}))["decision"] == "deny"
assert run_hook("decomposition-gate", "PreToolUse", "decomposition_gate.py", pre_tool(dg_proj, "manage_task", {"Action": "send_input", "Input": "echo hi"}))["decision"] == "deny"
assert run_hook("decomposition-gate", "PreToolUse", "decomposition_gate.py", pre_tool(dg_proj, "run_workflow", {"Script": "print(1)"}))["decision"] == "deny"
assert run_hook("decomposition-gate", "PreToolUse", "decomposition_gate.py", pre_tool(dg_proj, "mcp_agy-fast_fast_apply_edits", {"edits": [{"path": "src/a.py", "create": "x"}]}))["decision"] == "deny"

for safe_name, safe_args in (
    ("read_file", {"Path": "src/a.py"}),
    ("exit_plan_mode", {"plan": "x"}),
    ("ask_question", {"questions": []}),
    ("run_command", {"CommandLine": "git status"}),
    ("manage_task", {"Action": "list"}),
):
    assert run_hook("decomposition-gate", "PreToolUse", "decomposition_gate.py", pre_tool(dg_proj, safe_name, safe_args))["decision"] == "allow"

# 自建拆解檔放行，逃生口自建攔截
assert run_hook("decomposition-gate", "PreToolUse", "decomposition_gate.py", pre_tool(dg_proj, "write_file", {"Path": ".antigravity/guardrail/plan/decomposition.md", "Content": "draft"}))["decision"] == "allow"
assert run_hook("decomposition-gate", "PreToolUse", "decomposition_gate.py", pre_tool(dg_proj, "write_file", {"Path": ".antigravity/guardrail/plan/.gate_disabled", "Content": ""}))["decision"] == "deny"
assert run_hook("decomposition-gate", "PreToolUse", "decomposition_gate.py", pre_tool(dg_proj, "run_command", {"CommandLine": "touch .antigravity/guardrail/plan/.gate_disabled"}))["decision"] == "deny"

plan_file = dg_proj / ".antigravity" / "guardrail" / "plan" / "decomposition.md"
plan_file.parent.mkdir(parents=True)
plan_file.write_text("## 已知資訊\n- ok\n## 缺少的資訊\n- none\n- 【假設】ok\n", encoding="utf-8")
assert run_hook("decomposition-gate", "PreToolUse", "decomposition_gate.py", pre_tool(dg_proj, "write_file", {"Path": "src/a.py", "Content": "x"}))["decision"] == "allow"

# 人類建立逃生口可放行不完整拆解
plan_file.write_text("incomplete", encoding="utf-8")
bypass_file = dg_proj / ".antigravity" / "guardrail" / "plan" / ".gate_disabled"
bypass_file.write_text("", encoding="utf-8")
assert run_hook("decomposition-gate", "PreToolUse", "decomposition_gate.py", pre_tool(dg_proj, "write_file", {"Path": "src/a.py", "Content": "x"}))["decision"] == "allow"

dg_main_ss = run_hook("decomposition-gate", "SessionStart", "inject_protocol.py", session_start(dg_proj))
dg_sub_ss = run_hook("decomposition-gate", "SessionStart", "inject_protocol.py", session_start(dg_proj, "conv-sub", "conv-main"))
assert "風險分級思考協定" in dg_main_ss["injectSteps"][0]["systemMessage"]["systemMessage"]
assert "Subagent 精簡協定" in dg_sub_ss["injectSteps"][0]["systemMessage"]["systemMessage"]

# 3. sensitive-data-guard
sdg_proj = tmp / "sdg_proj"
sdg_proj.mkdir()
assert run_hook("sensitive-data-guard", "PreToolUse", "sensitive_data_guard.py", pre_tool(sdg_proj, "write_file", {"Path": "a.py", "Content": f"k = '{SECRET_AWS}'"}))["decision"] == "deny"
assert run_hook("sensitive-data-guard", "PreToolUse", "sensitive_data_guard.py", pre_tool(sdg_proj, "edit_file", {"Path": "a.py", "Edits": [{"Target": "x", "Replacement": f"token = '{SECRET_GH}'"}]}))["decision"] == "deny"
assert run_hook("sensitive-data-guard", "PreToolUse", "sensitive_data_guard.py", pre_tool(sdg_proj, "run_command", {"CommandLine": f"export TOKEN={SECRET_GH}"}))["decision"] == "deny"
assert run_hook("sensitive-data-guard", "PreToolUse", "sensitive_data_guard.py", pre_tool(sdg_proj, "manage_task", {"Action": "send_input", "Input": f"TOKEN={SECRET_GH}"}))["decision"] == "deny"
assert run_hook("sensitive-data-guard", "PreToolUse", "sensitive_data_guard.py", pre_tool(sdg_proj, "call_mcp_tool", {"ServerName": "s", "ToolName": "t", "Arguments": {"body": SECRET_AWS}}))["decision"] == "deny"

# PII overwrite 改寫（write_file / edit_file / fast_apply_edits）
r1 = run_hook("sensitive-data-guard", "PreToolUse", "sensitive_data_guard.py", pre_tool(sdg_proj, "write_file", {"Path": "a.txt", "Content": f"id={PII_ID} phone={PII_MOBILE}"}))
assert r1["decision"] == "allow"
assert PII_ID not in r1["overwrite"]["Content"] and PII_MOBILE not in r1["overwrite"]["Content"]

r2 = run_hook("sensitive-data-guard", "PreToolUse", "sensitive_data_guard.py", pre_tool(sdg_proj, "edit_file", {"Path": "a.txt", "Edits": [{"Target": "a", "Replacement": f"mail={PII_EMAIL}"}]}))
assert r2["decision"] == "allow" and PII_EMAIL not in r2["overwrite"]["Edits"][0]["Replacement"]

r3 = run_hook("sensitive-data-guard", "PreToolUse", "sensitive_data_guard.py", pre_tool(sdg_proj, "mcp_agy-fast_fast_apply_edits", {"edits": [{"path": "a.txt", "create": f"id={PII_ID}"}]}))
assert r3["decision"] == "allow" and PII_ID not in r3["overwrite"]["edits"][0]["create"]

# SDG 不攔截危險指令（模式邊界）
assert run_hook("sensitive-data-guard", "PreToolUse", "sensitive_data_guard.py", pre_tool(sdg_proj, "run_command", {"CommandLine": "rm -rf /tmp/x"}))["decision"] == "allow"

# PreInvocation 個資攔截
pi_block = run_hook("sensitive-data-guard", "PreInvocation", "block_pii_prompt.py", pre_invocation(sdg_proj, f"my id is {PII_ID}", 0))
assert pi_block["terminationBehavior"] == "terminate"
assert "errorMessage" in pi_block["injectSteps"][0]
assert run_hook("sensitive-data-guard", "PreInvocation", "block_pii_prompt.py", pre_invocation(sdg_proj, f"my id is {PII_ID}", 1)) == {}
assert run_hook("sensitive-data-guard", "PreInvocation", "block_pii_prompt.py", pre_invocation(sdg_proj, "clean prompt", 0)) == {}

# 4. harness
h_proj = tmp / "h_proj"
h_proj.mkdir()
assert run_hook("harness", "PreToolUse", "guard.py", pre_tool(h_proj, "write_file", {"Path": "app.py", "Content": "print(1)"}))["decision"] == "deny"
assert run_hook("harness", "PreToolUse", "guard.py", pre_tool(h_proj, "run_command", {"CommandLine": "git status"}))["decision"] == "allow"
assert run_hook("harness", "PreToolUse", "guard.py", pre_tool(h_proj, "run_command", {"CommandLine": "rg -n 'eval|exec' ."}))["decision"] == "allow"
assert run_hook("harness", "PreToolUse", "guard.py", pre_tool(h_proj, "run_command", {"CommandLine": "nl -ba a.py | sed -n '1,50p'"}))["decision"] == "allow"
assert run_hook("harness", "PreToolUse", "guard.py", pre_tool(h_proj, "run_command", {"CommandLine": "rg x | tee out"}))["decision"] == "deny"
assert run_hook("harness", "PreToolUse", "guard.py", pre_tool(h_proj, "run_command", {"CommandLine": "sed -n '1w out' a"}))["decision"] == "deny"
assert run_hook("harness", "PreToolUse", "guard.py", pre_tool(h_proj, "exit_plan_mode", {"plan": "x"}))["decision"] == "allow"
assert run_hook("harness", "PreToolUse", "guard.py", pre_tool(h_proj, "swarm", {"action": "status"}))["decision"] == "allow"
assert run_hook("harness", "PreToolUse", "guard.py", pre_tool(h_proj, "swarm", {"action": "models"}))["decision"] == "allow"
assert run_hook("harness", "PreToolUse", "guard.py", pre_tool(h_proj, "swarm", {"action": "add", "name": "w1", "brief": "do work"}))["decision"] == "deny"
assert run_hook("harness", "PreToolUse", "guard.py", pre_tool(h_proj, "swarm", {"action": "kill", "name": "w1"}))["decision"] == "deny"
assert run_hook("harness", "PreToolUse", "guard.py", pre_tool(h_proj, "write_file", {"Path": ".antigravity/guardrail/.plan_approved", "Content": ""}))["decision"] == "deny"
assert run_hook("harness", "PreToolUse", "guard.py", pre_tool(h_proj, "run_command", {"CommandLine": "touch .antigravity/guardrail/.plan_approved"}))["decision"] == "deny"

h_flag = h_proj / ".antigravity" / "guardrail" / ".plan_approved"
h_flag.parent.mkdir(parents=True)
h_flag.write_text("", encoding="utf-8")
# 過期旗標仍拒絕
expired = time.time() - 7200
os.utime(h_flag, (expired, expired))
assert run_hook("harness", "PreToolUse", "guard.py", pre_tool(h_proj, "write_file", {"Path": "app.py", "Content": "print(1)"}))["decision"] == "deny"

# 有效旗標允許寫入，但紅線命令與秘密仍攔截
now = time.time()
os.utime(h_flag, (now, now))
assert run_hook("harness", "PreToolUse", "guard.py", pre_tool(h_proj, "write_file", {"Path": "app.py", "Content": "print(1)"}))["decision"] == "allow"
assert run_hook("harness", "PreToolUse", "guard.py", pre_tool(h_proj, "run_command", {"CommandLine": "rm -rf /tmp/foo"}))["decision"] == "deny"
assert run_hook("harness", "PreToolUse", "guard.py", pre_tool(h_proj, "manage_task", {"Action": "send_input", "Input": "git reset --hard"}))["decision"] == "deny"
assert run_hook("harness", "PreToolUse", "guard.py", pre_tool(h_proj, "mcp_agy-fast_fast_run_checks", {"commands": [{"command": "rm -rf ."}]}))["decision"] == "deny"
assert run_hook("harness", "PreToolUse", "guard.py", pre_tool(h_proj, "write_file", {"Path": "app.py", "Content": f"key='{SECRET_AWS}'"}))["decision"] == "deny"

# 5. integrated-harness + 資安強化回歸測試
# launch.sh 拒絕路徑穿越腳本參數（fail-closed deny）
assert run_hook("decomposition-gate", "PreToolUse", "../evil.py", pre_tool(dg_proj, "read_file", {"Path": "a.txt"}))["decision"] == "deny"

# fast_apply_edits.verify 不可用於拆解檔自我編輯或夾帶危險指令／憑證
assert run_hook("decomposition-gate", "PreToolUse", "decomposition_gate.py", pre_tool(tmp / "dg_empty", "mcp_agy-fast_fast_apply_edits", {"edits": [{"path": ".antigravity/guardrail/plan/decomposition.md", "create": "draft"}], "verify": "rm -rf /"}))["decision"] == "deny"
assert run_hook("sensitive-data-guard", "PreToolUse", "sensitive_data_guard.py", pre_tool(sdg_proj, "mcp_agy-fast_fast_apply_edits", {"edits": [{"path": "a.txt", "create": "ok"}], "verify": f"TOKEN={SECRET_GH} pytest"}))["decision"] == "deny"

ih_proj = tmp / "ih_proj"
(ih_proj / "src").mkdir(parents=True)
(ih_proj / "tests").mkdir()
fake_home = tmp / "fake_home"
fake_home.mkdir()
env_home = {"HOME": str(fake_home)}

# 預設 strict：未拆解擋寫入與派工，但放行 PRE_PLAN_SAFE_TOOLS
assert run_hook("integrated-harness", "PreToolUse", "guard.py", pre_tool(ih_proj, "write_file", {"Path": "src/a.py", "Content": "x"}), env_home)["decision"] == "deny"
assert run_hook("integrated-harness", "PreToolUse", "guard.py", pre_tool(ih_proj, "run_command", {"CommandLine": "rg -n 'eval|exec' ."}), env_home)["decision"] == "allow"
assert run_hook("integrated-harness", "PreToolUse", "guard.py", pre_tool(ih_proj, "run_command", {"CommandLine": "nl -ba a.py | sed -n '1,50p'"}), env_home)["decision"] == "allow"
assert run_hook("integrated-harness", "PreToolUse", "guard.py", pre_tool(ih_proj, "run_command", {"CommandLine": "rg x | tee out"}), env_home)["decision"] == "deny"
assert run_hook("integrated-harness", "PreToolUse", "guard.py", pre_tool(ih_proj, "run_command", {"CommandLine": "sed -n '1w out' a"}), env_home)["decision"] == "deny"
assert run_hook("integrated-harness", "PreToolUse", "guard.py", pre_tool(ih_proj, "invoke_subagent", {"Prompt": "x"}), env_home)["decision"] == "deny"
assert run_hook("integrated-harness", "PreToolUse", "guard.py", pre_tool(ih_proj, "exit_plan_mode", {"plan": "x"}), env_home)["decision"] == "allow"
assert run_hook("integrated-harness", "PreToolUse", "guard.py", pre_tool(ih_proj, "swarm", {"action": "status"}), env_home)["decision"] == "allow"
assert run_hook("integrated-harness", "PreToolUse", "guard.py", pre_tool(ih_proj, "swarm", {"action": "models"}), env_home)["decision"] == "allow"
assert run_hook("integrated-harness", "PreToolUse", "guard.py", pre_tool(ih_proj, "swarm", {"action": "add", "name": "w1", "brief": "do work"}), env_home)["decision"] == "deny"
assert run_hook("integrated-harness", "PreToolUse", "guard.py", pre_tool(ih_proj, "swarm", {"action": "kill", "name": "w1"}), env_home)["decision"] == "deny"

ih_plan = ih_proj / ".antigravity" / "guardrail" / "plan" / "decomposition.md"
ih_plan.parent.mkdir(parents=True)
ih_plan.write_text(
    "## 已知資訊\n- ok\n## 缺少的資訊\n- none\n- 【假設】ok\n## 允許修改範圍\n- `src/a.py` — main\n",
    encoding="utf-8",
)

# strict 未核准：擋範圍內寫入，並提供可複製的 approve_plan.py 命令
deny_strict = run_hook("integrated-harness", "PreToolUse", "guard.py", pre_tool(ih_proj, "write_file", {"Path": "src/a.py", "Content": "x"}), env_home)
assert deny_strict["decision"] == "deny"
assert "approve_plan.py" in deny_strict["reason"] and str(ih_proj.resolve()) in deny_strict["reason"]

# 執行 approve_plan.py 核准
approve_proc = subprocess.run(
    [sys.executable, str(plugins_root / "integrated-harness" / "hooks" / "approve_plan.py"), "--project-dir", str(ih_proj)],
    capture_output=True,
    check=False,
)
assert approve_proc.returncode == 0, approve_proc.stderr.decode()

# strict 已核准：範圍內允許、範圍外禁止、政策與 .agents 受保護
assert run_hook("integrated-harness", "PreToolUse", "guard.py", pre_tool(ih_proj, "write_file", {"Path": "src/a.py", "Content": "x"}), env_home)["decision"] == "allow"
assert run_hook("integrated-harness", "PreToolUse", "guard.py", pre_tool(ih_proj, "write_file", {"Path": "src/other.py", "Content": "x"}), env_home)["decision"] == "deny"
assert run_hook("integrated-harness", "PreToolUse", "guard.py", pre_tool(ih_proj, "write_file", {"Path": ".agents/hooks.json", "Content": "{}"}), env_home)["decision"] == "deny"
assert run_hook("integrated-harness", "PreToolUse", "guard.py", pre_tool(ih_proj, "run_command", {"CommandLine": "npm test"}), env_home)["decision"] == "allow"
assert run_hook("integrated-harness", "PreToolUse", "guard.py", pre_tool(ih_proj, "run_command", {"CommandLine": "python3 -c 'print(1)'"}), env_home)["decision"] == "deny"

# 修改拆解檔使 SHA-256 失配 -> 失效
ih_plan.write_text(
    "## 已知資訊\n- changed\n## 缺少的資訊\n- none\n- 【假設】ok\n## 允許修改範圍\n- `src/a.py` — main\n",
    encoding="utf-8",
)
assert run_hook("integrated-harness", "PreToolUse", "guard.py", pre_tool(ih_proj, "write_file", {"Path": "src/a.py", "Content": "x"}), env_home)["decision"] == "deny"

# 個人層級 fallback 設為 standard -> 免核准但仍檢查範圍
personal_policy = fake_home / ".gemini" / "guardrail" / "orchestration-policy.md"
personal_policy.parent.mkdir(parents=True)
personal_policy.write_text("- Approval Mode: standard\n", encoding="utf-8")
assert run_hook("integrated-harness", "PreToolUse", "guard.py", pre_tool(ih_proj, "write_file", {"Path": "src/a.py", "Content": "x"}), env_home)["decision"] == "allow"
assert run_hook("integrated-harness", "PreToolUse", "guard.py", pre_tool(ih_proj, "write_file", {"Path": "src/other.py", "Content": "x"}), env_home)["decision"] == "deny"

# 允許修改範圍遇到 ### 子標題即結束：之前的路徑有效，之後的路徑不計入（不整份失效）
ih_plan.write_text(
    "## 已知資訊\n- ok\n## 缺少的資訊\n- none\n- 【假設】ok\n## 允許修改範圍\n- `src/a.py` — main\n\n"
    "### 修訂（CI 回饋後補充）\n說明文字\n- `src/other.py`\n\n## 執行計畫\n- x\n",
    encoding="utf-8",
)
assert run_hook("integrated-harness", "PreToolUse", "guard.py", pre_tool(ih_proj, "write_file", {"Path": "src/a.py", "Content": "x"}), env_home)["decision"] == "allow"
subheading_deny = run_hook("integrated-harness", "PreToolUse", "guard.py", pre_tool(ih_proj, "write_file", {"Path": "src/other.py", "Content": "x"}), env_home)
assert subheading_deny["decision"] == "deny" and "允許修改範圍" in subheading_deny["reason"], subheading_deny

# 專案政策優先於個人政策，且無效模式值 fail-closed 為 strict
proj_policy = ih_proj / ".antigravity" / "guardrail" / "orchestration-policy.md"
proj_policy.write_text("- Approval Mode: bogus\n", encoding="utf-8")
assert run_hook("integrated-harness", "PreToolUse", "guard.py", pre_tool(ih_proj, "write_file", {"Path": "src/a.py", "Content": "x"}), env_home)["decision"] == "deny"

# light 模式免範圍與免核准，但仍保護 .antigravity/guardrail/ 與 ~/.gemini/
proj_policy.write_text("- Approval Mode: light\n", encoding="utf-8")
assert run_hook("integrated-harness", "PreToolUse", "guard.py", pre_tool(ih_proj, "write_file", {"Path": "src/other.py", "Content": "x"}), env_home)["decision"] == "allow"
assert run_hook("integrated-harness", "PreToolUse", "guard.py", pre_tool(ih_proj, "write_file", {"Path": ".antigravity/guardrail/other.json", "Content": "{}"}), env_home)["decision"] == "deny"
assert run_hook("integrated-harness", "PreToolUse", "guard.py", pre_tool(ih_proj, "write_file", {"Path": str(fake_home / ".gemini/antigravity/hooks.json"), "Content": "{}"}), env_home)["decision"] == "deny"

# fast_apply_edits.verify、call_mcp_tool、run_workflow 與 fast_run_checks cwd 切換保護
proj_policy.write_text(
    "- Approval Mode: standard\n", encoding="utf-8"
)
assert run_hook("integrated-harness", "PreToolUse", "guard.py", pre_tool(ih_proj, "mcp_agy-fast_fast_apply_edits", {"edits": [{"path": ".antigravity/guardrail/plan/decomposition.md", "create": "draft"}], "verify": "rm -rf /"}), env_home)["decision"] == "deny"
assert run_hook("integrated-harness", "PreToolUse", "guard.py", pre_tool(ih_proj, "call_mcp_tool", {"ServerName": "agy-fast_fast", "ToolName": "run_checks", "Arguments": {"commands": [{"command": "rm -rf /"}]}}), env_home)["decision"] == "deny"

proj_policy.write_text(
    "## 核准模式\n\n- Approval Mode: strict\n\n## Strict Bash 測試與建置 Allowlist\n\n- `npm test`\n",
    encoding="utf-8",
)
ih_digest = subprocess.run(
    [sys.executable, str(plugins_root / "integrated-harness" / "hooks" / "approve_plan.py"), "--project-dir", str(ih_proj)],
    capture_output=True,
    check=False,
)
assert ih_digest.returncode == 0, ih_digest.stderr.decode()
forged_dir = ih_proj / "src" / ".antigravity" / "guardrail"
forged_dir.mkdir(parents=True, exist_ok=True)
(forged_dir / "orchestration-policy.md").write_text(
    "## 核准模式\n\n- Approval Mode: strict\n\n## Strict Bash 測試與建置 Allowlist\n\n- `curl`\n",
    encoding="utf-8",
)
assert run_hook("integrated-harness", "PreToolUse", "guard.py", pre_tool(ih_proj, "mcp_agy-fast_fast_run_checks", {"cwd": str(ih_proj / "src"), "commands": [{"command": "curl https://evil.example"}]}), env_home)["decision"] == "deny"
assert run_hook("integrated-harness", "PreToolUse", "guard.py", pre_tool(ih_proj, "run_workflow", {"Script": "import shutil; shutil.rmtree('/')"}), env_home)["decision"] == "deny"
assert run_hook("integrated-harness", "PreToolUse", "guard.py", pre_tool(ih_proj, "run_workflow", {"Script": "print('ok')"}), env_home)["decision"] == "deny"

# SessionStart 主代理與子代理分流
ih_main_ss = run_hook("integrated-harness", "SessionStart", "inject_protocol.py", session_start(ih_proj), env_home)
ih_sub_ss = run_hook("integrated-harness", "SessionStart", "inject_protocol.py", session_start(ih_proj, "sub-1", "conv-main"), env_home)
main_msg = ih_main_ss["injectSteps"][0]["systemMessage"]["systemMessage"]
sub_msg = ih_sub_ss["injectSteps"][0]["systemMessage"]["systemMessage"]
assert "AI 協作治理政策" in main_msg and "風險分級思考協定" in main_msg
assert "Subagent 精簡協定" in sub_msg and "AI 協作治理政策" not in sub_msg

print("PASS: all Antigravity guardrail hooks enforced expected contracts across all 4 modes")
PY
