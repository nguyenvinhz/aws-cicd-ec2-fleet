#!/usr/bin/env bash
set -euo pipefail
trap 'rc=$?; echo "[validate] FAIL line=$LINENO exit=$rc" >&2; exit "$rc"' ERR
ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
expected="$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["version"])' "$ROOT/app/config.json")"
echo "[validate] expected version=$expected"
for attempt in {1..15}; do
  if response="$(curl -fsS --max-time 2 http://127.0.0.1:8080/health)"; then
    if python3 -c 'import json,sys; d=json.loads(sys.argv[2]); sys.exit(0 if d.get("status")=="ok" and d.get("version")==sys.argv[1] else 1)' "$expected" "$response"; then
      printf '[validate] PASS %s\n' "$response"
      exit 0
    fi
  fi
  echo "[validate] attempt=$attempt health/version not ready"
  sleep 2
done
echo "[validate] FAIL health/version mismatch exit=1" >&2
exit 1
