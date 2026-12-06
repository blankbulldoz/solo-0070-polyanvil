#!/usr/bin/env bash
# PolyAnvil 独立正确性验证套件的可重复执行入口。
# 用法：./run_verification.sh [all|exhaustive|boundary|mutations|http|matrix|locate ...]
# 默认运行全量 all；所有参数原样转给 python3 -m verification.runner。
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

if [ "$#" -eq 0 ]; then
    exec python3 -m verification.runner all
else
    exec python3 -m verification.runner "$@"
fi
