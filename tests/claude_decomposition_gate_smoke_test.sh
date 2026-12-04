#!/usr/bin/env bash
#
# 根層回歸入口：執行 Claude decomposition-gate 的模式內 smoke test。
set -euo pipefail

repo="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
bash "$repo/decomposition-gate/tests/smoke_test.sh"
