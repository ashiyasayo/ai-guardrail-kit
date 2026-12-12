#!/usr/bin/env bash
set -euo pipefail

repo=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
bash "$repo/scripts/sync-antigravity-hook-copies" --check

fixture=$(mktemp -d)
trap 'rm -rf "$fixture"' EXIT
mkdir -p "$fixture/shared" "$fixture/antigravity/plugins" "$fixture/outside"
cp -R "$repo/shared/antigravity" "$fixture/shared/antigravity"
for mode in decomposition-gate sensitive-data-guard harness integrated-harness; do
  mkdir -p "$fixture/antigravity/plugins/$mode/hooks"
done

rm -rf "$fixture/antigravity/plugins/harness/hooks"
if ln -s "$fixture/outside" "$fixture/antigravity/plugins/harness/hooks" 2>/dev/null \
  && [[ -L $fixture/antigravity/plugins/harness/hooks ]]; then
  if AI_GUARDRAIL_ROOT="$fixture" bash "$repo/scripts/sync-antigravity-hook-copies" >/dev/null 2>&1; then
    printf 'FAIL: sync-antigravity-hook-copies followed a symlink parent\n' >&2
    exit 1
  fi
fi

rm -rf "$fixture/antigravity/plugins/harness/hooks"
mkdir -p "$fixture/antigravity/plugins/harness/hooks"
if ln -s "$fixture/outside/launch.sh" "$fixture/antigravity/plugins/harness/hooks/launch.sh" 2>/dev/null \
  && [[ -L $fixture/antigravity/plugins/harness/hooks/launch.sh ]]; then
  if AI_GUARDRAIL_ROOT="$fixture" bash "$repo/scripts/sync-antigravity-hook-copies" >/dev/null 2>&1; then
    printf 'FAIL: sync-antigravity-hook-copies followed a symlink target\n' >&2
    exit 1
  fi
else
  printf 'SKIP: symlink target check (ln -s unavailable)\n'
fi

printf 'PASS: Antigravity hook copies are synchronized and symlink-safe\n'
