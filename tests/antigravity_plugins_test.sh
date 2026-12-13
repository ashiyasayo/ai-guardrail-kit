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
    assert manifest.get("repository") == "https://github.com/ashiyasayo/ai-guardrail-kit", (mode, manifest)

    # 套件自包含檢查：無 symlink，且 hook 設定與腳本不含外部或本機寫死路徑
    hooks_cfg = json.loads((plugin_dir / "hooks.json").read_text(encoding="utf-8"))
    registered_scripts = {"launch.sh"}
    for hook_obj in hooks_cfg.values():
        assert isinstance(hook_obj, dict), (mode, hook_obj)
        for event_name, entries in hook_obj.items():
            if event_name == "enabled":
                continue
            groups = entries if event_name in ("SessionStart", "PreInvocation", "PostInvocation", "Stop") else [
                handler for group in entries for handler in group["hooks"]
            ]
            for handler in groups:
                cmd = handler["command"]
                assert cmd.startswith("./hooks/launch.sh "), (mode, cmd)
                assert ".." not in cmd, (mode, cmd)
                parts = cmd.split()
                assert len(parts) >= 3 and parts[2].endswith(".py"), (mode, cmd)
                registered_scripts.add(parts[2])

    for path in plugin_dir.rglob("*"):
        assert not path.is_symlink(), f"symlink not allowed in self-contained plugin: {path.relative_to(root)}"
        if path.is_file() and (path.name == "hooks.json" or path.parent.name == "hooks"):
            content = path.read_text(encoding="utf-8")
            for forbidden in ("/Users/", "/home/", "C:\\\\", "$CLAUDE_PROJECT_DIR"):
                assert forbidden not in content, f"forbidden host path {forbidden!r} in {path.relative_to(root)}"

    if (root / ".git").exists():
        import subprocess
        git_modes = subprocess.run(
            ["git", "-C", str(root), "ls-files", "-s", "--", f"antigravity/plugins/{mode}/hooks/"],
            capture_output=True, text=True, check=True,
        )
        indexed = {}
        for line in git_modes.stdout.splitlines():
            meta, rel_path = line.split("\t", 1)
            file_mode = meta.split()[0]
            indexed[Path(rel_path).name] = file_mode
        for script_name in sorted(registered_scripts):
            assert indexed.get(script_name) == "100755", (
                f"git index mode must be 100755 for remote install: {mode}/hooks/{script_name} -> {indexed.get(script_name)}"
            )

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

# 跨文件同步契約檢查：免 clone 遠端安裝文件與平台邊界不得漂移
readme = (root / "README.md").read_text(encoding="utf-8")
for required in (
    "agy plugin install https://github.com/ashiyasayo/ai-guardrail-kit/tree/main/antigravity/plugins/integrated-harness",
    "agy plugin list --json",
    "agy plugin uninstall integrated-harness",
    "/tree/vX.Y.Z/antigravity/plugins/<mode>",
    "繞過本專案 selector 的互斥檢查與失敗回滾",
):
    assert required in readme, f"README.md missing remote install doc: {required}"
assert re.search(r"不支援自建第三方遠端\s*marketplace", readme), "README.md missing third-party marketplace limitation"
assert re.search(r"僅限使用者全域（`user` scope）", readme), "README.md missing user-scope limitation"

cli_ref = (root / "CLI_REFERENCE.md").read_text(encoding="utf-8")
for required in (
    "agy plugin validate https://github.com/ashiyasayo/ai-guardrail-kit/tree/main/antigravity/plugins/integrated-harness --strict --json",
    "agy plugin install https://github.com/ashiyasayo/ai-guardrail-kit/tree/main/antigravity/plugins/integrated-harness",
    "agy plugin list --json",
    "agy plugin uninstall integrated-harness",
):
    assert required in cli_ref, f"CLI_REFERENCE.md missing remote install doc: {required}"

arch = (root / "ARCHITECTURE.md").read_text(encoding="utf-8")
for required in (
    "免 clone 原生遠端安裝（user）",
    "antigravity-plugins-official",
    "antigravity-plugins-partners",
    ".docs/vault/decisions/2026-12-13-antigravity-remote-install.md",
):
    assert required in arch, f"ARCHITECTURE.md missing remote install architecture note: {required}"

versioning = (root / "VERSIONING.md").read_text(encoding="utf-8")
assert "https://github.com/ashiyasayo/ai-guardrail-kit/tree/v" in versioning, "VERSIONING.md missing Antigravity tag URL example"

for mode in modes:
    mode_readme = (root / "antigravity" / "plugins" / mode / "README.md").read_text(encoding="utf-8")
    assert f"agy plugin install https://github.com/ashiyasayo/ai-guardrail-kit/tree/main/antigravity/plugins/{mode}" in mode_readme, mode
    assert f"agy plugin uninstall {mode}" in mode_readme, mode
    assert "user" in mode_readme and "互斥" in mode_readme and "回滾" in mode_readme, mode
PY
)

if command -v agy >/dev/null 2>&1; then
  for mode in decomposition-gate sensitive-data-guard harness integrated-harness; do
    agy plugin validate "$repo/antigravity/plugins/$mode" --strict --json >/dev/null
  done

  # 隔離 HOME 驗證原生 agy plugin 安裝／查詢／移除（完全離線，不汙染真實 ~/.gemini/config）
  tmp_home=$(mktemp -d)
  trap 'rm -rf "$tmp_home"' EXIT
  isolated_env=(HOME="$tmp_home")
  if command -v cygpath >/dev/null 2>&1; then
    isolated_env+=(USERPROFILE="$(cygpath -w "$tmp_home")")
  fi

  for mode in decomposition-gate sensitive-data-guard harness integrated-harness; do
    env "${isolated_env[@]}" agy plugin install "$repo/antigravity/plugins/$mode" >/dev/null
    listing=$(env "${isolated_env[@]}" agy plugin list --json)
    python3 - "$tmp_home" "$mode" "$listing" <<'PY'
import json
import os
import sys
from pathlib import Path

tmp_home = Path(sys.argv[1]).resolve()
mode = sys.argv[2]
data = json.loads(sys.argv[3])
assert isinstance(data, list) and len(data) == 1, data
entry = data[0]
assert entry["name"] == mode, entry
assert entry["enabled"] is True, entry
installed_path = Path(entry["path"]).resolve()
assert installed_path.is_relative_to(tmp_home), (installed_path, tmp_home)
assert (installed_path / "hooks.json").is_file(), installed_path
if os.name != "nt":
    assert os.access(installed_path / "hooks" / "launch.sh", os.X_OK), installed_path
if mode == "integrated-harness":
    assert len(entry.get("skills", [])) == 5, entry
    assert len(entry.get("hooks", [])) == 1, entry
PY
    env "${isolated_env[@]}" agy plugin uninstall "$mode" >/dev/null
    after_uninstall=$(env "${isolated_env[@]}" agy plugin list --json)
    [[ $after_uninstall == "[]" ]] || {
      printf 'FAIL: expected empty plugin list after uninstall of %s, got: %s\n' "$mode" "$after_uninstall" >&2
      exit 1
    }
  done

  if [[ ${AGK_LIVE_REMOTE_TEST:-0} == 1 ]]; then
    remote_ref=${AGK_LIVE_REMOTE_REF:-main}
    for mode in decomposition-gate sensitive-data-guard harness integrated-harness; do
      agy plugin validate "https://github.com/ashiyasayo/ai-guardrail-kit/tree/${remote_ref}/antigravity/plugins/${mode}" --strict --json >/dev/null
    done
    env "${isolated_env[@]}" agy plugin install "https://github.com/ashiyasayo/ai-guardrail-kit/tree/${remote_ref}/antigravity/plugins/integrated-harness" >/dev/null
    remote_listing=$(env "${isolated_env[@]}" agy plugin list --json)
    python3 - "$tmp_home" "$remote_listing" <<'PY'
import json
import sys
from pathlib import Path

tmp_home = Path(sys.argv[1]).resolve()
data = json.loads(sys.argv[2])
assert isinstance(data, list) and len(data) == 1, data
entry = data[0]
assert entry["name"] == "integrated-harness", entry
assert entry["enabled"] is True, entry
assert Path(entry["path"]).resolve().is_relative_to(tmp_home), entry
assert len(entry.get("skills", [])) == 5, entry
assert len(entry.get("hooks", [])) == 1, entry
PY
    env "${isolated_env[@]}" agy plugin uninstall integrated-harness >/dev/null
    after_remote=$(env "${isolated_env[@]}" agy plugin list --json)
    [[ $after_remote == "[]" ]] || {
      printf 'FAIL: expected empty plugin list after remote uninstall, got: %s\n' "$after_remote" >&2
      exit 1
    }
    printf 'PASS: Antigravity plugin packages validated (including isolated HOME & live remote %s)\n' "$remote_ref"
  else
    printf 'PASS: Antigravity plugin packages validated (including agy plugin validate --strict & isolated HOME install)\n'
  fi
else
  printf 'PASS: Antigravity plugin packages validated (agy CLI not on PATH; skipped live agy validate)\n'
fi
