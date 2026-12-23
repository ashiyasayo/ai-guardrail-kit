#!/usr/bin/env python3
import sys
from hook_protocol import deny, load_event, project_root
from approval import is_review_artifact_patch, require_approval
from readonly_bash_rules import is_read_only_codex

def main():
    event = load_event(sys.stdin); root = project_root(event)
    tool, data = event["tool_name"], event["tool_input"]
    if tool == "Bash":
        cmd = data.get("command")
        if is_read_only_codex(event, root): return
        if not isinstance(cmd, str): deny("Malformed Bash command payload.")
        require_approval(event, root, "harness")
        return
    if tool == "apply_patch":
        if not isinstance(data.get("command"), str): deny("Malformed apply_patch command payload.")
        if is_review_artifact_patch(event, root): return
        require_approval(event, root, "harness")
        return
    deny("Unknown tool is not proven read-only.")

if __name__ == "__main__": main()
