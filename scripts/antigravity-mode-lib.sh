#!/usr/bin/env bash
# Scope-aware Antigravity CLI plugin state helpers.

if [[ -n ${AI_GUARDRAIL_PYTHON:-} ]]; then
  if "$AI_GUARDRAIL_PYTHON" -c 'import sys; raise SystemExit(sys.version_info < (3, 9))' >/dev/null 2>&1; then
    python3() { "$AI_GUARDRAIL_PYTHON" "$@"; }
  else
    printf 'antigravity mode: Python 3.9+ is required (AI_GUARDRAIL_PYTHON=%s)\n' "$AI_GUARDRAIL_PYTHON" >&2
    return 1 2>/dev/null || exit 1
  fi
elif ! python3 -c 'import sys; raise SystemExit(sys.version_info < (3, 9))' >/dev/null 2>&1; then
  if python -c 'import sys; raise SystemExit(sys.version_info < (3, 9))' >/dev/null 2>&1; then
    python3() { python "$@"; }
  elif py -3 -c 'import sys; raise SystemExit(sys.version_info < (3, 9))' >/dev/null 2>&1; then
    python3() { py -3 "$@"; }
  else
    printf 'antigravity mode: Python 3.9+ is required\n' >&2
    return 1 2>/dev/null || exit 1
  fi
fi
export PYTHONUTF8=${PYTHONUTF8:-1}

AGK_ANTIGRAVITY_MODES=(decomposition-gate sensitive-data-guard harness integrated-harness)
AGK_ANTIGRAVITY_MANAGED_MARKER=".ai-guardrail-managed"

agk_antigravity_modes() { printf '%s\n' "${AGK_ANTIGRAVITY_MODES[@]}"; }

agk_antigravity_native_path() {
  local p=${1:-}
  if [[ -n $p ]] && command -v cygpath >/dev/null 2>&1; then
    cygpath -m "$p"
  else
    printf '%s\n' "$p"
  fi
}

agk_antigravity_validate_scope() {
  case ${1:-} in
    project|user) return 0 ;;
    *) printf 'antigravity mode: unsupported scope: %s\n' "${1:-}" >&2; return 1 ;;
  esac
}

agk_antigravity_validate_package() {
  local repo=${1:-} target=${2:-}
  python3 - "$(agk_antigravity_native_path "$repo/antigravity/plugins")" "$target" "${AGK_ANTIGRAVITY_MODES[@]}" <<'PY'
import ast
import importlib.util
import json
import pathlib
import shlex
import sys

plugins_root = pathlib.Path(sys.argv[1])
target = sys.argv[2]
all_modes = sys.argv[3:]
sys.path = [p for p in sys.path if p not in ("", str(pathlib.Path.cwd()))]

FLAT_EVENTS = {"SessionStart", "PreInvocation", "PostInvocation", "Stop"}
GROUPED_EVENTS = {"PreToolUse", "PostToolUse"}


def imports_resolvable(entry: pathlib.Path) -> bool:
    pending, seen = [entry], set()
    while pending:
        path = pending.pop()
        if path in seen:
            continue
        seen.add(path)
        try:
            tree = ast.parse(path.read_text(encoding="utf-8"))
        except (OSError, UnicodeError, SyntaxError, ValueError):
            return False
        names = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                names.update(alias.name.split(".")[0] for alias in node.names)
            elif isinstance(node, ast.ImportFrom):
                if node.level:
                    return False
                if node.module:
                    names.add(node.module.split(".")[0])
        for name in names:
            sibling = path.parent / f"{name}.py"
            if sibling.is_file():
                pending.append(sibling)
            else:
                try:
                    spec = importlib.util.find_spec(name)
                except (ImportError, ValueError):
                    return False
                if spec is None:
                    return False
    return True


def validate_handler(handler: object, root: pathlib.Path, expected_event: str) -> None:
    if not isinstance(handler, dict):
        raise SystemExit(1)
    htype = handler.get("type", "command")
    command = handler.get("command")
    if htype != "command" or not isinstance(command, str) or not command.strip():
        raise SystemExit(1)
    try:
        tokens = shlex.split(command)
    except ValueError:
        raise SystemExit(1)
    if len(tokens) < 3 or tokens[0] != "./hooks/launch.sh" or tokens[1] != expected_event:
        raise SystemExit(1)
    launcher = root / "hooks" / "launch.sh"
    script = root / "hooks" / tokens[2]
    if not launcher.is_file() or not script.is_file():
        raise SystemExit(1)
    if not imports_resolvable(script):
        raise SystemExit(1)


wanted = [target] if target else list(all_modes)
for mode in wanted:
    if mode not in all_modes:
        raise SystemExit(1)
    root = plugins_root / mode
    try:
        manifest = json.loads((root / "plugin.json").read_text(encoding="utf-8"))
        hooks_cfg = json.loads((root / "hooks.json").read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError):
        raise SystemExit(1)
    if not isinstance(manifest, dict) or manifest.get("name") != mode:
        raise SystemExit(1)
    version = manifest.get("version")
    if not isinstance(version, str) or not version.strip():
        raise SystemExit(1)
    if not isinstance(hooks_cfg, dict) or not hooks_cfg:
        raise SystemExit(1)

    registered = 0
    for hook_obj in hooks_cfg.values():
        if not isinstance(hook_obj, dict):
            raise SystemExit(1)
        for event_name, entries in hook_obj.items():
            if event_name == "enabled":
                continue
            if event_name in FLAT_EVENTS:
                if not isinstance(entries, list):
                    raise SystemExit(1)
                for handler in entries:
                    validate_handler(handler, root, event_name)
                    registered += 1
            elif event_name in GROUPED_EVENTS:
                if not isinstance(entries, list):
                    raise SystemExit(1)
                for group in entries:
                    if not isinstance(group, dict) or not isinstance(group.get("hooks"), list):
                        raise SystemExit(1)
                    for handler in group["hooks"]:
                        validate_handler(handler, root, event_name)
                        registered += 1
            else:
                raise SystemExit(1)
    if registered == 0:
        raise SystemExit(1)
PY
}

agk_antigravity_list_project() {
  local project=${1:-.}
  python3 - "$(agk_antigravity_native_path "$project/.agents/plugins")" "$AGK_ANTIGRAVITY_MANAGED_MARKER" "${AGK_ANTIGRAVITY_MODES[@]}" <<'PY'
import json
import pathlib
import sys

sys.stdout.reconfigure(newline=chr(10))
plugins_dir = pathlib.Path(sys.argv[1])
marker_name = sys.argv[2]
managed = set(sys.argv[3:])
found = []
if plugins_dir.is_dir():
    for entry in sorted(plugins_dir.iterdir(), key=lambda p: p.name):
        if not entry.is_dir() or entry.name not in managed:
            continue
        is_managed = (entry / marker_name).is_file()
        if not is_managed and (entry / "plugin.json").is_file():
            try:
                manifest = json.loads((entry / "plugin.json").read_text(encoding="utf-8"))
                repo_val = manifest.get("repository", "")
                if isinstance(repo_val, dict):
                    repo_val = repo_val.get("url", "")
                if isinstance(repo_val, str) and "ai-guardrail-kit" in repo_val:
                    is_managed = True
            except (OSError, UnicodeError, json.JSONDecodeError):
                pass
        if is_managed:
            found.append(entry.name)
print("\n".join(found))
PY
}

agk_antigravity_list_user() {
  local listing result
  listing=$(mktemp "${TMPDIR:-/tmp}/ai-guardrail-agy-list.XXXXXX") || return 1
  if ! agy plugin list --json >"$listing"; then
    rm -f "$listing"
    return 1
  fi
  python3 - "$(agk_antigravity_native_path "$listing")" "${AGK_ANTIGRAVITY_MODES[@]}" <<'PY'
import json
import pathlib
import sys

sys.stdout.reconfigure(newline=chr(10))
listing_path, *managed_names = sys.argv[1:]
try:
    data = json.loads(pathlib.Path(listing_path).read_text(encoding="utf-8"))
except (OSError, UnicodeError, json.JSONDecodeError):
    raise SystemExit(1)
if not isinstance(data, list):
    raise SystemExit(1)
managed = set(managed_names)
rows = []
for item in data:
    if not isinstance(item, dict):
        raise SystemExit(1)
    name = item.get("name")
    enabled = item.get("enabled")
    if not isinstance(name, str) or not isinstance(enabled, bool):
        raise SystemExit(1)
    if name in managed:
        rows.append((name, "1" if enabled else "0"))
for name, state in sorted(rows):
    print(f"{name}\t{state}")
PY
  result=$?
  rm -f "$listing"
  return "$result"
}
