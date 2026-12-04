#!/usr/bin/env bash
#
# 根層回歸入口：執行 Claude integrated-harness 的模式內 orchestration test。
set -euo pipefail

repo="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
bash "$repo/integrated-harness/tests/orchestration_test.sh"
