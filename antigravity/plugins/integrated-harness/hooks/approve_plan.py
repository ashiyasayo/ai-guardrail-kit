#!/usr/bin/env python3
"""由人類在自己的終端機執行，將核准綁定目前拆解文件內容。"""
import argparse
import hashlib
import json
import os
import sys
import tempfile
import time


def main() -> int:
    parser = argparse.ArgumentParser(description="核准目前 Antigravity 專案的拆解文件。")
    parser.add_argument(
        "--project-dir",
        help="目前 Antigravity session 的專案根目錄絕對路徑。",
    )
    args = parser.parse_args()

    if args.project_dir and not os.path.isabs(args.project_dir):
        parser.error("--project-dir 必須是絕對路徑")

    root = args.project_dir or os.environ.get("ANTIGRAVITY_PROJECT_DIR") or os.getcwd()
    root = os.path.realpath(os.path.abspath(root))
    guardrail_dir = os.path.join(root, ".antigravity", "guardrail")
    plan = os.path.join(guardrail_dir, "plan", "decomposition.md")
    approval = os.path.join(guardrail_dir, ".plan_approved")

    if os.path.islink(guardrail_dir) or os.path.islink(os.path.join(guardrail_dir, "plan")):
        print("拆解目錄不得為符號連結。", file=sys.stderr)
        return 1
    if os.path.islink(plan):
        print(f"拆解文件不得為符號連結：{plan}", file=sys.stderr)
        return 1
    try:
        with open(plan, "rb") as handle:
            digest = hashlib.sha256(handle.read()).hexdigest()
    except OSError as exc:
        print(f"無法讀取拆解文件：{plan}（{exc}）", file=sys.stderr)
        return 1

    if os.path.islink(approval):
        print(f"核准紀錄不得為符號連結：{approval}", file=sys.stderr)
        return 1

    os.makedirs(guardrail_dir, exist_ok=True)
    record = {"plan_sha256": digest, "approved_at": time.time()}
    tmp_path = None
    try:
        fd, tmp_path = tempfile.mkstemp(
            dir=guardrail_dir, prefix=".plan_approved.", suffix=".tmp"
        )
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(record, handle)
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp_path, approval)
        tmp_path = None
    except OSError as exc:
        print(f"無法寫入核准紀錄：{approval}（{exc}）", file=sys.stderr)
        return 1
    finally:
        if tmp_path is not None:
            try:
                os.unlink(tmp_path)
            except OSError:
                pass

    print(f"已核准目前拆解文件，有效 60 分鐘：{approval}")
    return 0


if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

if __name__ == "__main__":
    raise SystemExit(main())
