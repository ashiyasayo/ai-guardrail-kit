#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
python3 - <<'PY'
import json
import pathlib
import re

root = pathlib.Path('.')
manifest = json.loads((root / 'codex/runtime-manifest.json').read_text(encoding='utf-8'))
assert manifest['schema_version'] == 2
assert 'commit' not in manifest['release']
for mode, item in manifest['modes'].items():
    assert item['archive_path'] == f'codex/runtime-archives/codex-runtime-{mode}.tar.gz'
    assert 'archive_url' not in item

workflow = (root / '.github/workflows/release.yml').read_text(encoding='utf-8')
for required in (
    'environment: release',
    'workflow_dispatch:',
    'RELEASE_TAG: ${{ github.event_name == \'workflow_dispatch\' && inputs.tag || github.ref_name }}',
    'AGK_TEST_PROFILE: full',
    'git rev-parse "${tag}^{commit}"',
    'git merge-base --is-ancestor "$commit" origin/main',
    'release-commit-sha.txt',
    'gh release create "$RELEASE_TAG"',
    '--verify-tag',
):
    assert required in workflow, required
assert re.search(r'\[0-9a-f\]\{40\}', workflow)

versioning = (root / 'VERSIONING.md').read_text(encoding='utf-8')
assert 'release-commit-sha.txt' in versioning
assert 'GitHub Environment `release`' in versioning

# CI / Release workflows 安全性：最小權限與 40-hex commit SHA 釘選
ci_workflow = (root / '.github/workflows/ci.yml').read_text(encoding='utf-8')
assert 'permissions:\n  contents: read' in ci_workflow
for wf_name, wf_text in (('ci.yml', ci_workflow), ('release.yml', workflow)):
    for action in ('actions/checkout', 'actions/setup-python'):
        matches = re.findall(rf'uses:\s*{re.escape(action)}@([^\s#]+)', wf_text)
        assert matches, f'{wf_name} missing {action}'
        for ref in matches:
            assert re.fullmatch(r'[0-9a-f]{40}', ref), f'{wf_name} {action} not pinned to 40-hex SHA: {ref}'

print('PASS: release workflow publishes an external 40-hex runtime trust anchor')
PY

# 行為測試：擷取「Publish trusted commit SHA」步驟的腳本，以假 gh 驗證重跑時的三種情境。
# 只做靜態字串比對無法證明分支邏輯正確，因此實際執行步驟腳本。
tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT
python3 - "$tmp/publish.sh" <<'PY'
import pathlib
import sys
import textwrap

lines = pathlib.Path('.github/workflows/release.yml').read_text(encoding='utf-8').splitlines()
start = next(i for i, line in enumerate(lines) if line.strip() == '- name: Publish trusted commit SHA')
run_index = next(i for i in range(start + 1, len(lines)) if lines[i].strip() == 'run: |')
key_indent = len(lines[run_index]) - len(lines[run_index].lstrip())
body = []
for line in lines[run_index + 1:]:
    # 區塊純量在第一個縮排不超過 run: 鍵的非空白行結束
    if line.strip() and len(line) - len(line.lstrip()) <= key_indent:
        break
    body.append(line)
pathlib.Path(sys.argv[1]).write_text(textwrap.dedent('\n'.join(body)) + '\n', encoding='utf-8')
PY

mkdir -p "$tmp/bin"
cat > "$tmp/bin/gh" <<'SH'
#!/usr/bin/env bash
# 假 gh：記錄參數，依 FAKE_RELEASE_STATE 模擬 release view 的結果
printf '%s\n' "$*" >> "$FAKE_GH_LOG"
if [[ "$1 $2" == "release view" ]]; then
  case "$FAKE_RELEASE_STATE" in
    absent) echo 'release not found' >&2; exit 1 ;;
    with_sha) printf 'Trusted Codex runtime commit SHA (40 hex):\n\n`%s`\n' "$FAKE_SHA" ;;
    without_sha) printf 'Hand-written notes without the runtime identity.\n' ;;
  esac
fi
SH
chmod +x "$tmp/bin/gh"

sha="0123456789abcdef0123456789abcdef01234567"

run_publish() {
  local state="$1" work="$tmp/$1"
  mkdir -p "$work"
  printf '%s\n' "$sha" > "$work/release-commit-sha.txt"
  : > "$work/gh.log"
  (
    cd "$work"
    PATH="$tmp/bin:$PATH" RELEASE_TAG=v9.9.9 GITHUB_REPOSITORY=example/repo \
      FAKE_GH_LOG="$work/gh.log" FAKE_RELEASE_STATE="$state" FAKE_SHA="$sha" \
      bash "$tmp/publish.sh"
  ) || { echo "FAIL: publish step exited non-zero (state: $state)"; cat "$work/gh.log"; exit 1; }
}

expect_log() {
  local state="$1" pattern="$2" want="$3" has
  if grep -qF -- "$pattern" "$tmp/$state/gh.log"; then has=yes; else has=no; fi
  if [[ "$has" != "$want" ]]; then
    echo "FAIL: state $state expected '$pattern' present=$want"
    cat "$tmp/$state/gh.log"
    exit 1
  fi
}

run_publish absent
expect_log absent 'release create v9.9.9' yes
expect_log absent '--verify-tag' yes
expect_log absent 'release edit' no

run_publish with_sha
expect_log with_sha 'release create' no
expect_log with_sha 'release edit' no

run_publish without_sha
expect_log without_sha 'release create' no
expect_log without_sha 'release edit v9.9.9' yes
expect_log without_sha '--notes-file release-notes.md' yes
grep -qF "$sha" "$tmp/without_sha/release-notes.md" \
  || { echo 'FAIL: rewritten notes must carry the trusted commit SHA'; exit 1; }

echo 'PASS: release publish step is safe to re-run (create / skip / rewrite)'
