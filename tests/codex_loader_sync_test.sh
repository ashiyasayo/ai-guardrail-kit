#!/usr/bin/env bash
set -euo pipefail
root=$(cd "$(dirname "$0")/.." && pwd -P)
cmp -s "$root/scripts/codex-runtime-manager.py" "$root/codex/plugins/ai-guardrail-loader/hooks/manager.py"
cmp -s "$root/scripts/select-codex-mode" "$root/codex/plugins/ai-guardrail-loader/hooks/select-codex-mode"
cmp -s "$root/scripts/verify-codex-mode" "$root/codex/plugins/ai-guardrail-loader/hooks/verify-codex-mode"
cmp -s "$root/scripts/install-codex-guardrail-loader" "$root/codex/plugins/ai-guardrail-loader/hooks/install-codex-guardrail-loader"
cmp -s "$root/scripts/prune-codex-runtime-cache" "$root/codex/plugins/ai-guardrail-loader/hooks/prune-codex-runtime-cache"
cmp -s "$root/scripts/uninstall-codex-guardrail" "$root/codex/plugins/ai-guardrail-loader/hooks/uninstall-codex-guardrail"
for wrapper in \
  select-codex-mode \
  verify-codex-mode \
  install-codex-guardrail-loader \
  uninstall-codex-guardrail \
  prune-codex-runtime-cache \
  refresh-codex-guardrail-ref \
  install-codex-global-integrated-harness; do
  if AI_GUARDRAIL_PYTHON=/nonexistent-python-for-test bash "$root/scripts/$wrapper" --help >/dev/null 2>&1; then
    printf 'FAIL: %s fell back silently when AI_GUARDRAIL_PYTHON was invalid\n' "$wrapper" >&2
    exit 1
  fi
done
printf 'PASS: Codex loader bootstrap copies\n'
