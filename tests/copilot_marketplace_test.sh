#!/usr/bin/env bash
set -euo pipefail
if ! python3 -V >/dev/null 2>&1 && python -V >/dev/null 2>&1; then
  python3() { python "$@"; }
fi
export PYTHONUTF8=1
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
export ROOT

python3 - <<'PY'
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

root = Path(os.environ["ROOT"])
catalog = json.loads((root / ".github/plugin/marketplace.json").read_text(encoding="utf-8"))
assert catalog["name"] == "ai-guardrail-kit-copilot"
entries = {entry["name"]: entry["source"] for entry in catalog["plugins"]}
assert entries == {
    "decomposition-gate": "./copilot/plugins/decomposition-gate",
    "sensitive-data-guard": "./copilot/plugins/sensitive-data-guard",
}

with tempfile.TemporaryDirectory(prefix="copilot marketplace ") as td:
    project = Path(td)
    for mode, source in entries.items():
        plugin = root / source
        manifest = json.loads((plugin / "plugin.json").read_text(encoding="utf-8"))
        assert manifest["name"] == mode
        assert manifest["$schema"] == "https://agent-plugins.org/schemas/1.0.0/plugin.schema.json"
        registration = json.loads(
            (plugin / "com.github.copilot/hooks/hooks.json").read_text(encoding="utf-8")
        )
        assert registration["version"] == 1
        assert set(registration["hooks"]) == {"PreToolUse"}
        entry = registration["hooks"]["PreToolUse"][0]
        script = "decomposition_gate.py" if mode == "decomposition-gate" else "sensitive_data_guard.py"
        assert f'${{PLUGIN_ROOT}}/marketplace_hook.py" {script}' in entry["bash"]
        assert f'${{PLUGIN_ROOT}}/marketplace_hook.py" {script}' in entry["powershell"]

        installed = project / mode
        shutil.copytree(plugin, installed, ignore=shutil.ignore_patterns("__pycache__"))
        event = {
            "hook_event_name": "PreToolUse",
            "session_id": "test",
            "cwd": str(project),
            "tool_name": "Write",
            "tool_input": {"file_path": "example.txt", "content": "ordinary content"},
        }
        if mode == "sensitive-data-guard":
            event["tool_input"]["content"] = "pass" + 'word="' + "ActualSecret123" + '"'
        payload = json.dumps(event).encode()
        core = subprocess.run(
            [sys.executable, str(installed / "hooks" / script)],
            input=payload, capture_output=True, check=True,
        )
        adapter = subprocess.run(
            [sys.executable, str(installed / "marketplace_hook.py"), script],
            input=payload, capture_output=True, check=True,
        )
        if os.name != "nt":
            shell_env = dict(os.environ, PLUGIN_ROOT=str(installed))
            configured = subprocess.run(
                ["bash", "-c", entry["bash"]],
                input=payload, capture_output=True, check=True, env=shell_env,
            )
            assert json.loads(configured.stdout) == json.loads(adapter.stdout)
        original = json.loads(core.stdout)["hookSpecificOutput"]
        translated = json.loads(adapter.stdout)
        assert translated == {
            "permissionDecision": "deny",
            "permissionDecisionReason": original["permissionDecisionReason"],
        }, translated
        expected = "Plan gate:" if mode == "decomposition-gate" else "Secret blocked:"
        assert expected in translated["permissionDecisionReason"], translated

        event["tool_name"] = "Read"
        event["tool_input"] = {"file_path": "ordinary.txt"}
        clean = subprocess.run(
            [sys.executable, str(installed / "marketplace_hook.py"), script],
            input=json.dumps(event).encode(), capture_output=True, check=True,
        )
        assert not clean.stdout, clean.stdout
        invalid = subprocess.run(
            [sys.executable, str(installed / "marketplace_hook.py"), script],
            input=b"not json", capture_output=True, check=True,
        )
        refusal = json.loads(invalid.stdout)
        assert refusal["permissionDecision"] == "deny"
        assert "Invalid Copilot hook input" in refusal["permissionDecisionReason"]
        if mode == "decomposition-gate":
            plan = project / ".github/guardrail/plan/decomposition.md"
            plan.parent.mkdir(parents=True, exist_ok=True)
            plan.write_text("## 已知資訊\n## 缺少的資訊\n【假設】\n", encoding="utf-8")
            event["tool_name"] = "Write"
            event["tool_input"] = {"file_path": "example.txt", "content": "ordinary content"}
            allowed = subprocess.run(
                [sys.executable, str(installed / "marketplace_hook.py"), script],
                input=json.dumps(event).encode(), capture_output=True, check=True,
            )
            assert not allowed.stdout, allowed.stdout
        broken = subprocess.run(
            [sys.executable, str(installed / "marketplace_hook.py"), "unknown.py"],
            input=b"{}", capture_output=True,
        )
        assert broken.returncode != 0
        (installed / "hooks" / script).write_text("print('invalid output')\n", encoding="utf-8")
        malformed = subprocess.run(
            [sys.executable, str(installed / "marketplace_hook.py"), script],
            input=b"{}", capture_output=True,
        )
        assert malformed.returncode != 0 and not malformed.stdout

    copilot = shutil.which("copilot")
    if copilot:
        env = os.environ.copy()
        env["HOME"] = str(project / "home")
        env["COPILOT_HOME"] = str(project / "copilot-home")
        env["COPILOT_CACHE_HOME"] = str(project / "copilot-cache")
        def cli(*args):
            return subprocess.run(
                [copilot, "plugin", *args], cwd=project, env=env,
                text=True, capture_output=True, check=True, timeout=60,
            )
        cli("marketplace", "add", str(root))
        available = json.loads(cli("marketplace", "browse", catalog["name"], "--json").stdout)
        assert {item["name"] for item in available} == set(entries)
        for mode in entries:
            identity = f"{mode}@{catalog['name']}"
            cli("install", identity)
            installed = json.loads(cli("list", "--json").stdout)
            assert any(item["name"] == mode and item["enabled"] for item in installed)
            cli("disable", identity)
        print("PASS: isolated Copilot CLI marketplace registration and installation")
    else:
        print("SKIP: Copilot CLI not available for marketplace installation")

print("PASS: Copilot marketplace structure and adapter parity")
PY
