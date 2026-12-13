#!/usr/bin/env bash
set -euo pipefail
trap 'rc=$?; echo "[install] FAIL line=$LINENO exit=$rc" >&2; exit "$rc"' ERR
ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
echo "[install] configure cc-r2-demo.service"
install -m 0644 "$ROOT/systemd/cc-r2-demo.service" /etc/systemd/system/cc-r2-demo.service
systemctl daemon-reload
