#!/usr/bin/env bash
set -euo pipefail
export PYTHONUTF8=${PYTHONUTF8:-1}
root=$(cd "$(dirname "$0")/.." && pwd -P)
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
# 隔離工作目錄，避免解除安裝測試讀取執行者專案的 selector。
cd "$tmp"
mkdir -p "$tmp/bin" "$tmp/home" "$tmp/project/.codex"
bash "$root/tests/helpers/install-fake-codex" "$tmp/bin"
export PATH="$tmp/bin:$PATH" HOME="$tmp/home" CODEX_HOME="$tmp/home/.codex" AI_GUARDRAIL_TEST_STATE="$tmp/state"
export AI_GUARDRAIL_ALLOW_DEVELOPMENT_SOURCE=1 AI_GUARDRAIL_MANIFEST_PATH="$root/codex/runtime-manifest.json" AI_GUARDRAIL_ARCHIVE_DIR="$root/codex/runtime-archives"
runtime_ref=$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["release"]["ref"])' "$AI_GUARDRAIL_MANIFEST_PATH")
mkdir -p "$CODEX_HOME"
printf 'unrelated@elsewhere\n' > "$tmp/state-seed"
mkdir -p "$AI_GUARDRAIL_TEST_STATE"; cp "$tmp/state-seed" "$AI_GUARDRAIL_TEST_STATE/installed"
codex plugin marketplace add https://github.com/ashiyasayo/ai-guardrail-kit.git --ref "$runtime_ref" --sparse .agents --sparse codex/plugins >/dev/null
printf '%s\n' '{"hooks":{"PreToolUse":[{"hooks":[{"type":"command","command":"keep-unrelated-hook"}]}]}}' > "$CODEX_HOME/hooks.json"

# 直接從 marketplace plugin 自帶的 hook bootstrap，模擬沒有 repository checkout 的流程。
"$root/codex/plugins/ai-guardrail-loader/hooks/install-codex-guardrail-loader" --plugin-root "$root/codex/plugins/ai-guardrail-loader" >/dev/null
"$root/scripts/install-codex-global-integrated-harness" "$root" >"$tmp/install-output"
grep -Fq "configured mode=integrated-harness, scope=user" "$tmp/install-output"
grep -Fq "NEXT:" "$tmp/install-output"
grep -Fq "/hooks" "$tmp/install-output"
"$root/scripts/verify-codex-global-integrated-harness" "$root" >/dev/null
python3 "$CODEX_HOME/guardrail/bin/codex-runtime-manager.py" verify --scope user --project "$root" --diagnose >"$tmp/coverage"
grep -Fq '直接 MCP 呼叫' "$tmp/coverage"
grep -Fq 'Plan gate' "$tmp/coverage"
grep -Fq 'UNVERIFIED' "$tmp/coverage"
grep -Fq 'Hook 接線' "$tmp/coverage"
grep -Fxq 'unrelated@elsewhere' "$AI_GUARDRAIL_TEST_STATE/installed"
grep -Fxq 'ai-guardrail-loader@ai-guardrail-kit' "$AI_GUARDRAIL_TEST_STATE/installed"
! grep -Eq '^(decomposition-gate|sensitive-data-guard|harness|integrated-harness)@' "$AI_GUARDRAIL_TEST_STATE/installed"
grep -Fq 'loader.py' "$CODEX_HOME/hooks.json"
# Unix 使用行前環境變數，Windows 使用 PowerShell $env 指派；兩者的 slot 契約相同。
grep -Eq "AI_GUARDRAIL_LOADER_SLOT(=pretool\.security| = 'pretool\.security')" "$CODEX_HOME/hooks.json"
grep -Eq "AI_GUARDRAIL_LOADER_SLOT(=session\.start| = 'session\.start')" "$CODEX_HOME/hooks.json"
[[ -x "$CODEX_HOME/guardrail/bin/prune-codex-runtime-cache" ]]
[[ -f "$CODEX_HOME/guardrail/bin/select-codex-mode.cmd" ]]
[[ -f "$CODEX_HOME/guardrail/bin/codex-runtime-manager.cmd" ]]

# marketplace upgrade 必須保留已安裝的 Loader 與其他使用者 plugin。
codex plugin marketplace upgrade ai-guardrail-kit
[[ $(<"$AI_GUARDRAIL_TEST_STATE/upgrade.args") == ai-guardrail-kit ]]
[[ $(<"$AI_GUARDRAIL_TEST_STATE/upgrade.count") == 1 ]]
grep -Fxq 'unrelated@elsewhere' "$AI_GUARDRAIL_TEST_STATE/installed"
grep -Fxq 'ai-guardrail-loader@ai-guardrail-kit' "$AI_GUARDRAIL_TEST_STATE/installed"

"$root/scripts/select-codex-mode" harness --scope project --source local --ref "$runtime_ref" "$tmp/project" >/dev/null
project_before=$(sha256sum "$tmp/project/.codex/guardrail/runtime.json" | cut -d' ' -f1)
"$root/scripts/install-codex-global-integrated-harness" --remove "$root" >/dev/null
"$root/scripts/verify-codex-global-integrated-harness" --no-installed "$root" >/dev/null
[[ $project_before == "$(sha256sum "$tmp/project/.codex/guardrail/runtime.json" | cut -d' ' -f1)" ]]
"$root/scripts/select-codex-mode" harness --scope user --source local --ref "$runtime_ref" "$root" >/dev/null
if "$root/scripts/install-codex-global-integrated-harness" --remove "$root" >/dev/null 2>&1; then
  printf 'FAIL: global wrapper removed an unowned user selector\n' >&2
  exit 1
fi
"$root/scripts/verify-codex-mode" harness --scope user "$root" >/dev/null
"$root/scripts/select-codex-mode" --remove --scope user "$root" >/dev/null
if "$root/codex/plugins/ai-guardrail-loader/hooks/install-codex-guardrail-loader" --plugin-root "$root/codex/plugins/ai-guardrail-loader" --remove >/dev/null 2>&1; then
  printf 'FAIL: loader removal ignored project selector\n' >&2
  exit 1
fi
grep -Fxq 'ai-guardrail-loader@ai-guardrail-kit' "$AI_GUARDRAIL_TEST_STATE/installed"
"$root/scripts/select-codex-mode" harness --scope user --source local --ref "$runtime_ref" "$root" >/dev/null
"$root/scripts/uninstall-codex-guardrail" > "$tmp/uninstall-preview"
grep -Fq 'Re-run with --confirm to apply' "$tmp/uninstall-preview"
grep -Fxq 'ai-guardrail-loader@ai-guardrail-kit' "$AI_GUARDRAIL_TEST_STATE/installed"
[[ -f "$tmp/project/.codex/guardrail/runtime.json" ]]
[[ -f "$CODEX_HOME/guardrail/default-runtime.json" ]]
"$root/scripts/uninstall-codex-guardrail" --confirm >/dev/null
! grep -Fxq 'ai-guardrail-loader@ai-guardrail-kit' "$AI_GUARDRAIL_TEST_STATE/installed"
[[ ! -f "$AI_GUARDRAIL_TEST_STATE/marketplace.ai-guardrail-kit.url" ]]
[[ ! -f "$tmp/project/.codex/guardrail/runtime.json" ]]
[[ ! -f "$CODEX_HOME/guardrail/default-runtime.json" ]]
grep -Fq 'keep-unrelated-hook' "$CODEX_HOME/hooks.json"
! grep -Fq 'loader.py' "$CODEX_HOME/hooks.json"
[[ ! -e "$CODEX_HOME/guardrail/bin/select-codex-mode.cmd" ]]
[[ ! -e "$CODEX_HOME/guardrail/bin/codex-runtime-manager.cmd" ]]
printf 'PASS: global wrapper and one-click uninstall manage guardrail state only\n'
