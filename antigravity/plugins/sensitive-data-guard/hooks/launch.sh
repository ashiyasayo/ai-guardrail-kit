#!/bin/sh
set -u

EVENT="${1:-PreToolUse}"
SCRIPT="${2:-}"
DIR="$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)"

export PYTHONUTF8=1
export PYTHONDONTWRITEBYTECODE=1

emit_fallback() {
  if [ "$EVENT" = "PreToolUse" ]; then
    printf '{"decision":"deny","reason":"ai-guardrail-kit: Python 3.9+ unavailable or hook execution failed (fail-closed)."}\n'
  else
    printf '{}\n'
  fi
  exit 0
}

case "$SCRIPT" in
  ''|*/*|*\\*|*..*)
    printf 'ai-guardrail-kit: invalid hook script %s for event %s\n' "${SCRIPT:-<empty>}" "$EVENT" >&2
    emit_fallback
    ;;
  *.py) ;;
  *)
    printf 'ai-guardrail-kit: invalid hook script %s for event %s\n' "$SCRIPT" "$EVENT" >&2
    emit_fallback
    ;;
esac

if [ ! -f "$DIR/$SCRIPT" ]; then
  printf 'ai-guardrail-kit: missing hook script %s for event %s\n' "$SCRIPT" "$EVENT" >&2
  emit_fallback
fi

find_python() {
  if [ -n "${AI_GUARDRAIL_PYTHON:-}" ]; then
    if "$AI_GUARDRAIL_PYTHON" -c 'import sys; raise SystemExit(0 if sys.version_info >= (3, 9) else 1)' >/dev/null 2>&1; then
      printf '%s\n' "$AI_GUARDRAIL_PYTHON"
      return 0
    fi
    return 1
  fi

  for candidate in python3 python; do
    if command -v "$candidate" >/dev/null 2>&1; then
      if "$candidate" -c 'import sys; raise SystemExit(0 if sys.version_info >= (3, 9) else 1)' >/dev/null 2>&1; then
        printf '%s\n' "$candidate"
        return 0
      fi
    fi
  done

  return 1
}

PYTHON_BIN="$(find_python)" || {
  printf 'ai-guardrail-kit: Python 3.9+ not found for event %s\n' "$EVENT" >&2
  emit_fallback
}

TMP_OUT="$(mktemp "${TMPDIR:-/tmp}/ai-guardrail-agy-out.XXXXXX")" || {
  printf 'ai-guardrail-kit: mktemp failed for event %s\n' "$EVENT" >&2
  emit_fallback
}
trap 'rm -f "$TMP_OUT"' EXIT HUP INT TERM

PY_SCRIPT="$DIR/$SCRIPT"
if command -v cygpath >/dev/null 2>&1; then
  PY_SCRIPT="$(cygpath -m "$PY_SCRIPT")"
fi

if "$PYTHON_BIN" "$PY_SCRIPT" >"$TMP_OUT"; then
  if [ -s "$TMP_OUT" ]; then
    cat "$TMP_OUT"
    exit 0
  fi
  printf 'ai-guardrail-kit: hook %s produced empty stdout for event %s\n' "$SCRIPT" "$EVENT" >&2
  emit_fallback
else
  rc=$?
  printf 'ai-guardrail-kit: hook %s exited with status %s for event %s\n' "$SCRIPT" "$rc" "$EVENT" >&2
  emit_fallback
fi
