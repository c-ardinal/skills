#!/usr/bin/env bash
# 全テストの一括実行。tests/ 直下の各ディレクトリを独立プロセスで実行する
# （プラグイン間でテストモジュール名が重複しても衝突しない）。
set -euo pipefail
cd "$(dirname "$0")/.."

status=0
for dir in tests/*/; do
  case "$(basename "$dir")" in __pycache__|.*) continue ;; esac
  echo "== ${dir}"
  if ! python3 -m unittest discover -s "$dir" -t "$dir" "$@"; then
    status=1
  fi
done
exit "$status"
