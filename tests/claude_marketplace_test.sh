#!/usr/bin/env bash
set -euo pipefail
# Windows（Git Bash）環境通常只有 python 而沒有可用的 python3，實際探測後回退
if ! python3 -V >/dev/null 2>&1 && python -V >/dev/null 2>&1; then
  python3() { python "$@"; }
fi
# Windows 預設編碼為 cp950，強制 Python 使用 UTF-8 避免中文讀寫失敗
export PYTHONUTF8=${PYTHONUTF8:-1}

ROOT=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
export ROOT

python3 - <<'PY'
import json
import os
import re
from pathlib import Path

root = Path(os.environ["ROOT"])
marketplace_path = root / ".claude-plugin/marketplace.json"
assert marketplace_path.is_file(), f"missing {marketplace_path.relative_to(root)}"

marketplace = json.loads(marketplace_path.read_text())
assert marketplace["name"] == "ai-guardrail-kit"

modes = ("decomposition-gate", "sensitive-data-guard", "harness", "integrated-harness")
SEMVER_PATTERN = re.compile(r"^\d+\.\d+\.\d+$")
plugins = marketplace["plugins"]
assert len(plugins) == len(modes)
assert {entry["name"] for entry in plugins} == set(modes)

for mode in modes:
    entry = next(item for item in plugins if item["name"] == mode)
    assert entry["source"] == f"./claude/plugins/{mode}"

    plugin_root = root / "claude/plugins" / mode
    manifest_path = plugin_root / ".claude-plugin/plugin.json"
    hooks_path = plugin_root / "hooks/hooks.json"
    assert manifest_path.is_file(), f"missing {manifest_path.relative_to(root)}"
    assert hooks_path.is_file(), f"missing {hooks_path.relative_to(root)}"

    manifest = json.loads(manifest_path.read_text())
    assert manifest["name"] == mode
    # 版號本身由各 plugin.json 維護、隨每次功能變更調整；此測試只驗證格式與註冊
    # 契約，不寫死特定版號，避免每次版號升級都要同步改測試。
    assert SEMVER_PATTERN.match(manifest["version"]), (mode, manifest["version"])
    if mode == "integrated-harness":
        assert {
            path.parent.name for path in (plugin_root / "skills").glob("*/SKILL.md")
        } == {
            "brainstorming",
            "systematic-debugging",
            "subagent-driven-development",
            "requesting-code-review",
            "test-driven-development",
        }

    registration = json.loads(hooks_path.read_text())
    commands = [
        hook["command"]
        for groups in registration["hooks"].values()
        for group in groups
        for hook in group["hooks"]
    ]
    assert commands, f"no hook commands registered for {mode}"
    # 跨平台命令：依序探測 python3 / python / py，取第一個可執行者
    prefix = (
        'for interpreter in python3 python py; do "$interpreter" -V >/dev/null 2>&1 '
        '&& exec env PYTHONUTF8=1 "$interpreter" "${CLAUDE_PLUGIN_ROOT}/hooks/'
    )
    # 找不到任一直譯器時的清楚錯誤訊息（純附加、不影響 exit code 語意）
    suffix = (
        "\"; done; echo 'ai-guardrail-kit: 找不到可用的 "
        "python3/python/py 直譯器，請安裝 Python 3.9+ "
        "並確認已加入 PATH，安裝完成後"
        "開新的終端機／session 再試一次。"
        "' >&2; exit 127"
    )
    for command in commands:
        assert command.startswith(prefix), f"non-plugin-root command: {command}"
        match = re.fullmatch(
            re.escape(prefix) + r'([^"/]+\.py)' + re.escape(suffix), command
        )
        assert match, f"unexpected hook command: {command}"
        executable = plugin_root / "hooks" / match.group(1)
        assert executable.is_file(), f"missing executable {executable.relative_to(root)}"

    for runtime_file in plugin_root.rglob("*"):
        if runtime_file.is_file():
            contents = runtime_file.read_bytes()
            for legacy_path in (b"$CLAUDE_PROJECT_DIR/.claude/hooks/", b"python3 .claude/hooks/"):
                assert legacy_path not in contents, (
                    f"checkout-dependent hook path in {runtime_file.relative_to(root)}"
                )

# ${CLAUDE_PLUGIN_ROOT} 只在 Claude Code 內部工具執行環境展開；若字面出現在給人類
# 貼到自己終端機執行的核准指令中，會展開成空字串並讓 approve_plan.py 找不到檔案
# （已回報的實際故障）。hooks.json 裡給 Claude Code 內部呼叫用的 ${CLAUDE_PLUGIN_ROOT}
# 不受影響、不在此檢查範圍。
misleading_literal = 'python3 "${CLAUDE_PLUGIN_ROOT}/hooks/approve_plan.py"'
integrated_root = root / "claude/plugins/integrated-harness"
assert misleading_literal not in (integrated_root / "orchestration-policy.md").read_text()
assert misleading_literal not in (integrated_root / "hooks/plan_gate.py").read_text()
# plan_gate.py 改為在執行當下用 __file__ 動態算出 approve_plan.py 的絕對路徑，
# 確保訊息裡的指令可以讓人類直接複製貼上執行。
plan_gate_source = (integrated_root / "hooks/plan_gate.py").read_text()
assert "os.path.dirname(os.path.abspath(__file__))" in plan_gate_source
assert '"approve_plan.py"' in plan_gate_source
assert "必須完整照錄上述可複製命令" in plan_gate_source
policy_source = (integrated_root / "orchestration-policy.md").read_text()
assert "不得只說「請核准」" in policy_source
assert "placeholder" in policy_source

decomposition_copyin = root / "decomposition-gate"
decomposition_plugin = root / "claude/plugins/decomposition-gate"
for relative in (
    "reasoning-protocol.md",
    "reasoning-protocol-subagent.md",
    "hooks/inject_protocol.py",
    "hooks/decomposition_gate.py",
):
    copyin_path = decomposition_copyin / (".claude/" + relative)
    plugin_path = decomposition_plugin / relative
    assert copyin_path.read_bytes() == plugin_path.read_bytes(), (
        f"decomposition protocol drift: {relative}"
    )
decomposition_hooks = json.loads(
    (decomposition_plugin / "hooks/hooks.json").read_text()
)["hooks"]
assert "SessionStart" in decomposition_hooks
assert any(
    "inject_protocol.py" in hook["command"]
    for group in decomposition_hooks["SessionStart"]
    for hook in group["hooks"]
)

# marketplace 版沒有 CLAUDE.md 可以 @ 匯入治理政策，改由 SessionStart hook 注入；
# copy-in 版已由 @ORCHESTRATOR.md 匯入，hook 不得重複注入（兩份 hook 逐位元組一致，
# 差異只來自 CLAUDE_PLUGIN_ROOT 環境變數）。
import shutil
import subprocess
import sys
import tempfile

policy_marker = "AI 協作治理政策"
integrated_copyin = root / "integrated-harness"

assert (
    (integrated_root / "ORCHESTRATOR.md").read_bytes()
    == (integrated_copyin / "ORCHESTRATOR.md").read_bytes()
), "integrated-harness ORCHESTRATOR.md drift between plugin and copy-in"


def run_inject_hook(hook_path, plugin_root_value):
    """以乾淨環境執行 SessionStart hook，回傳 additionalContext。"""
    environment = {key: value for key, value in os.environ.items() if key != "CLAUDE_PLUGIN_ROOT"}
    environment["PYTHONUTF8"] = "1"
    if plugin_root_value is not None:
        environment["CLAUDE_PLUGIN_ROOT"] = str(plugin_root_value)
    completed = subprocess.run(
        [sys.executable, str(hook_path)],
        capture_output=True,
        env=environment,
        check=False,
    )
    assert completed.returncode == 0, completed.stderr.decode("utf-8", "replace")
    return json.loads(completed.stdout.decode("utf-8"))["hookSpecificOutput"]["additionalContext"]


plugin_context = run_inject_hook(integrated_root / "hooks/inject_protocol.py", integrated_root)
assert policy_marker in plugin_context, "plugin SessionStart does not inject ORCHESTRATOR.md"
assert plugin_context.count(policy_marker) == 1

copyin_context = run_inject_hook(
    integrated_copyin / ".claude/hooks/inject_protocol.py", None
)
assert policy_marker not in copyin_context, "copy-in would inject the policy twice"

with tempfile.TemporaryDirectory() as scratch:
    # 缺少政策檔時，hook 仍須成功並保留基本提醒與協定
    scratch_root = Path(scratch) / "plugin"
    shutil.copytree(integrated_root, scratch_root, ignore=shutil.ignore_patterns("__pycache__"))
    (scratch_root / "ORCHESTRATOR.md").unlink()
    degraded_context = run_inject_hook(scratch_root / "hooks/inject_protocol.py", scratch_root)
    assert policy_marker not in degraded_context
    assert "護欄提醒" in degraded_context

# SessionStart 只注入主代理；子代理協議改由官方 SubagentStart 事件注入 marketplace 版的子代理。
# copy-in 版由 CLAUDE.md 指向協定，不註冊此事件，避免重複載入。
integrated_hooks = json.loads((integrated_root / "hooks/hooks.json").read_text())["hooks"]
assert "SubagentStart" in integrated_hooks, "plugin does not register SubagentStart"
subagent_commands = [
    hook["command"]
    for group in integrated_hooks["SubagentStart"]
    for hook in group["hooks"]
]
assert any("inject_subagent_protocol.py" in command for command in subagent_commands)
copyin_settings = json.loads((integrated_copyin / ".claude/settings.json").read_text())["hooks"]
assert "SubagentStart" not in copyin_settings, "copy-in must not register SubagentStart"

subagent_hook = integrated_root / "hooks/inject_subagent_protocol.py"
subagent_output = subprocess.run(
    [sys.executable, str(subagent_hook)],
    capture_output=True,
    env={**{k: v for k, v in os.environ.items() if k != "CLAUDE_PLUGIN_ROOT"},
         "PYTHONUTF8": "1", "CLAUDE_PLUGIN_ROOT": str(integrated_root)},
    check=False,
)
assert subagent_output.returncode == 0, subagent_output.stderr.decode("utf-8", "replace")
subagent_payload = json.loads(subagent_output.stdout.decode("utf-8"))["hookSpecificOutput"]
assert subagent_payload["hookEventName"] == "SubagentStart"
assert "Subagent 精簡協定" in subagent_payload["additionalContext"]

with tempfile.TemporaryDirectory() as scratch:
    # 協定檔缺失時不得影響子代理啟動：成功結束且不輸出
    scratch_root = Path(scratch) / "plugin"
    shutil.copytree(integrated_root, scratch_root, ignore=shutil.ignore_patterns("__pycache__"))
    (scratch_root / "reasoning-protocol-subagent.md").unlink()
    degraded = subprocess.run(
        [sys.executable, str(scratch_root / "hooks/inject_subagent_protocol.py")],
        capture_output=True,
        env={**{k: v for k, v in os.environ.items() if k != "CLAUDE_PLUGIN_ROOT"},
             "PYTHONUTF8": "1", "CLAUDE_PLUGIN_ROOT": str(scratch_root)},
        check=False,
    )
    assert degraded.returncode == 0
    assert degraded.stdout.strip() == b""

guide_path = root / "docs/claude-marketplace.md"
assert guide_path.is_file(), f"missing {guide_path.relative_to(root)}"
guide = guide_path.read_text()
readme = (root / "README.md").read_text()
assert "docs/claude-marketplace.md" in readme, "README does not link Claude marketplace guide"
required_documentation = {
    'claude plugin marketplace add https://github.com/ashiyasayo/ai-guardrail-kit.git --scope project --sparse .claude-plugin claude/plugins': "remote marketplace registration",
    'claude plugin marketplace add "$(pwd)" --scope project': "marketplace registration",
    'claude plugin marketplace add https://github.com/ashiyasayo/ai-guardrail-kit.git --scope user --sparse .claude-plugin claude/plugins': "global marketplace registration",
    'claude plugin install integrated-harness@ai-guardrail-kit --scope user': "global plugin installation",
    'claude plugin list --json': "global installation verification",
    "./scripts/select-claude-mode decomposition-gate --scope project .": "decomposition selection",
    "./scripts/select-claude-mode harness --scope project .": "harness selection",
    "./scripts/select-claude-mode integrated-harness --scope project .": "integrated selection",
    "./scripts/select-claude-mode decomposition-gate --scope local .": "local selection",
    "./scripts/select-claude-mode integrated-harness --scope user .": "user selection",
    "./scripts/verify-claude-mode decomposition-gate .": "verification",
    "./scripts/select-claude-mode --remove --scope project .": "removal",
    "claude plugin uninstall integrated-harness@ai-guardrail-kit --scope user": "native user removal",
}
for text, purpose in required_documentation.items():
    assert text in guide, f"missing {purpose}: {text}"
for text in (
    'claude plugin marketplace add https://github.com/ashiyasayo/ai-guardrail-kit.git --scope user --sparse .claude-plugin claude/plugins',
    'claude plugin install integrated-harness@ai-guardrail-kit --scope user',
):
    assert text in readme, f"README missing global user-scope command: {text}"
coupled_requirements = {
    r"Selecting the same mode at the same scope is the update workflow": "same-mode update semantics",
    r"Start a new Claude Code session after every successful selection, update, or\s+removal": "lifecycle session restart",
    r"existing top-level `decomposition-gate/`,\s+`harness/`, and `integrated-harness/` copy-in distributions remain supported": "specific copy-in compatibility",
    r"native commands bypass the selector's package source validation,\s+mutual-exclusion, and rollback boundary": "native user-scope boundary",
    r"direct native commands such as `claude plugin install`,\s+`uninstall`, `enable`, or `disable` bypass selector mutual exclusion": "specific native CLI bypass",
    r"## Uninstall": "uninstall section",
}
for pattern, purpose in coupled_requirements.items():
    assert re.search(pattern, guide), f"missing coupled requirement: {purpose}"

print("PASS: Claude marketplace packages are complete")
PY
