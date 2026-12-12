#!/usr/bin/env bash
set -euo pipefail
if ! python3 -V >/dev/null 2>&1 && python -V >/dev/null 2>&1; then
  python3() { python "$@"; }
fi
export PYTHONUTF8=${PYTHONUTF8:-1}

repo=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT

mkdir -p "$tmp/bin" "$tmp/state" "$tmp/project"
cp "$repo/tests/helpers/fake-agy" "$tmp/bin/agy"
chmod +x "$tmp/bin/agy"
export PATH="$tmp/bin:$PATH"
export FAKE_AGY_STATE_DIR="$tmp/state"

project="$tmp/project"
fail() { printf 'FAIL: %s\n' "$*" >&2; exit 1; }

# 1. Project scope: 保留非受管 plugin 與 Codex marketplace.json
mkdir -p "$project/.agents/plugins/custom-user-plugin"
printf '{"name":"custom-user-plugin","version":"1.0.0"}\n' > "$project/.agents/plugins/custom-user-plugin/plugin.json"
printf '{"name":"codex-marketplace"}\n' > "$project/.agents/plugins/marketplace.json"

for mode in decomposition-gate sensitive-data-guard harness integrated-harness; do
  out=$("$repo/scripts/select-antigravity-mode" "$mode" --scope project "$project")
  grep -Fq "Selected Antigravity mode $mode" <<<"$out" || fail "missing selection message for $mode"
  "$repo/scripts/verify-antigravity-mode" "$mode" --scope project "$project" >/dev/null
  [[ -d $project/.agents/plugins/$mode ]] || fail "missing installed project plugin $mode"
  [[ -f $project/.agents/plugins/$mode/.ai-guardrail-managed ]] || fail "missing managed marker for $mode"
  [[ -x $project/.agents/plugins/$mode/hooks/launch.sh ]] || fail "launch.sh not executable for $mode"
done

# 互斥性：切換模式後不得殘留先前模式
[[ ! -d $project/.agents/plugins/decomposition-gate ]] || fail "old mode decomposition-gate survived"
[[ ! -d $project/.agents/plugins/sensitive-data-guard ]] || fail "old mode sensitive-data-guard survived"
[[ ! -d $project/.agents/plugins/harness ]] || fail "old mode harness survived"
[[ -d $project/.agents/plugins/custom-user-plugin ]] || fail "custom-user-plugin was removed"
[[ -f $project/.agents/plugins/marketplace.json ]] || fail "marketplace.json was removed"

out=$("$repo/scripts/select-antigravity-mode" --remove --scope project "$project")
grep -Fq "Removed Antigravity managed modes (project)" <<<"$out" || fail "missing removal output"
"$repo/scripts/verify-antigravity-mode" --no-managed-mode --scope project "$project" >/dev/null
[[ -d $project/.agents/plugins/custom-user-plugin ]] || fail "custom-user-plugin removed on --remove"
[[ -f $project/.agents/plugins/marketplace.json ]] || fail "marketplace.json removed on --remove"

# 2. User scope: 使用 fake-agy 測試安裝、切換、移除與失敗回滾
"$repo/scripts/select-antigravity-mode" decomposition-gate --scope user >/dev/null
"$repo/scripts/verify-antigravity-mode" decomposition-gate --scope user >/dev/null

# 安裝失敗時應回滾還原既有 decomposition-gate
if FAKE_AGY_FAIL_INSTALL=harness "$repo/scripts/select-antigravity-mode" harness --scope user >/dev/null 2>&1; then
  fail "expected install failure for harness"
fi
"$repo/scripts/verify-antigravity-mode" decomposition-gate --scope user >/dev/null

# 正常切換（含未自動啟用時補 enable）
FAKE_AGY_INSTALL_DISABLED=1 "$repo/scripts/select-antigravity-mode" integrated-harness --scope user >/dev/null
"$repo/scripts/verify-antigravity-mode" integrated-harness --scope user >/dev/null

"$repo/scripts/select-antigravity-mode" --remove --scope user >/dev/null
"$repo/scripts/verify-antigravity-mode" --no-managed-mode --scope user >/dev/null

printf 'PASS: Antigravity project and user mode switching & rollback verified\n'
