#!/usr/bin/env bash
set -euo pipefail

repo=$(cd "$(dirname "$0")/.." && pwd -P)
bash "$repo/scripts/sync-all" --check
printf 'PASS: all shared and Claude copy-in/plugin assets are synchronized\n'
