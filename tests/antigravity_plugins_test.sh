#!/usr/bin/env bash
set -euo pipefail
if ! python3 -V >/dev/null 2>&1 && python -V >/dev/null 2>&1; then
  python3() { python "$@"; }
fi
export PYTHONUTF8=${PYTHONUTF8:-1}

repo=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
# shellcheck source=../scripts/antigravity-mode-lib.sh
source "$repo/scripts/antigravity-mode-lib.sh"

for mode in decomposition-gate sensitive-data-guard harness integrated-harness; do
  agk_antigravity_validate_package "$repo" "$mode"
done

(
  cd "$repo"
  python3 - <<'PY'
import json
import os
import re
import sys
from pathlib import Path

root = Path.cwd()
modes = ("decomposition-gate", "sensitive-data-guard", "harness", "integrated-harness")
semver = re.compile(r"^\d+\.\d+\.\d+$")

for mode in modes:
    plugin_dir = root / "antigravity" / "plugins" / mode
    manifest = json.loads((plugin_dir / "plugin.json").read_text(encoding="utf-8"))
    assert manifest["name"] == mode
    assert semver.match(manifest["version"]), (mode, manifest["version"])
    assert (plugin_dir / "hooks.json").is_file()
    assert (plugin_dir / "README.md").is_file()
    if os.name != "nt":
        assert os.access(plugin_dir / "hooks" / "launch.sh", os.X_OK), f"not executable: {mode}/hooks/launch.sh"

integrated_root = root / "antigravity" / "plugins" / "integrated-harness"
assert {
    path.parent.name for path in (integrated_root / "skills").glob("*/SKILL.md")
} == {
    "brainstorming",
    "systematic-debugging",
    "subagent-driven-development",
    "requesting-code-review",
    "test-driven-development",
}
assert (integrated_root / "ORCHESTRATOR.md").is_file()
assert (integrated_root / "orchestration-policy.md").is_file()
assert (integrated_root / "hooks" / "approve_plan.py").is_file()
assert "os.path.dirname(os.path.abspath(__file__))" in (integrated_root / "hooks" / "plan_gate.py").read_text(encoding="utf-8")
PY
)

if command -v agy >/dev/null 2>&1; then
  for mode in decomposition-gate sensitive-data-guard harness integrated-harness; do
    agy plugin validate "$repo/antigravity/plugins/$mode" --strict --json >/dev/null
  done
  printf 'PASS: Antigravity plugin packages validated (including agy plugin validate --strict)\n'
else
  printf 'PASS: Antigravity plugin packages validated (agy CLI not on PATH; skipped live agy validate)\n'
fi
