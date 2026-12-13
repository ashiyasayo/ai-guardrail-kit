#!/usr/bin/env python3
"""Adapt the copy-in hook's decision to the Copilot plugin hook protocol."""
import json
import subprocess
import sys
from pathlib import Path


def main():
    if len(sys.argv) != 2 or sys.argv[1] not in (
        "decomposition_gate.py",
        "sensitive_data_guard.py",
    ):
        raise SystemExit("Invalid Copilot marketplace hook")

    script = Path(__file__).resolve().parent / "hooks" / sys.argv[1]
    result = subprocess.run(
        [sys.executable, str(script)],
        input=sys.stdin.buffer.read(),
        stdout=subprocess.PIPE,
        check=False,
    )
    if result.returncode:
        raise SystemExit("Copilot marketplace hook failed")
    if not result.stdout.strip():
        return
    try:
        decision = json.loads(result.stdout)["hookSpecificOutput"]
        if decision["hookEventName"] != "PreToolUse":
            raise ValueError("unexpected event")
        permission = decision["permissionDecision"]
        reason = decision["permissionDecisionReason"]
        if permission not in ("deny", "ask") or not isinstance(reason, str) or not reason:
            raise ValueError("invalid decision")
    except (ValueError, KeyError, TypeError):
        raise SystemExit("Invalid Copilot marketplace hook output")
    print(json.dumps({"permissionDecision": permission, "permissionDecisionReason": reason}))


if __name__ == "__main__":
    main()
