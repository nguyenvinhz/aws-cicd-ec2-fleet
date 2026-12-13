#!/usr/bin/env bash
set -euo pipefail
trap 'rc=$?; echo "[start] FAIL line=$LINENO exit=$rc" >&2; exit "$rc"' ERR
echo "[start] restart cc-r2-demo"
systemctl enable cc-r2-demo.service
systemctl restart cc-r2-demo.service
systemctl is-active --quiet cc-r2-demo.service
