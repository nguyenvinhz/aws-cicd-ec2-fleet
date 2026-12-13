#!/usr/bin/env bash
set -euo pipefail
trap 'rc=$?; echo "[prepare] FAIL line=$LINENO exit=$rc" >&2; exit "$rc"' ERR
echo "[prepare] gate passed; stop only cc-r2-demo"
if systemctl cat cc-r2-demo.service >/dev/null 2>&1; then
  systemctl stop cc-r2-demo.service
fi
