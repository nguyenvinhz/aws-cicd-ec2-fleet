#!/usr/bin/env bash
set -euo pipefail
trap 'rc=$?; echo "[predeploy] FAIL line=$LINENO exit=$rc" >&2; exit "$rc"' ERR
ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"
export PYTHONDONTWRITEBYTECODE=1
echo "[predeploy] deployment=${DEPLOYMENT_ID:-local} group=${DEPLOYMENT_GROUP_NAME:-local}"
command -v python3
command -v curl
python3 - <<'PY'
import json
import os
from pathlib import Path

for name in ("app/server.py", "app/config.json", "tests/test_app.py", "systemd/cc-r2-demo.service"):
    if not Path(name).is_file():
        raise SystemExit(f"[predeploy] missing file: {name}")
config = json.loads(Path("app/config.json").read_text(encoding="utf-8"))
if not isinstance(config.get("version"), str) or not config["version"].strip():
    raise SystemExit("[predeploy] version must be a non-empty string")
for key in ("preinstall_fail", "healthy"):
    if type(config.get(key)) is not bool:
        raise SystemExit(f"[predeploy] {key} must be boolean")
if (config["preinstall_fail"] or not config["healthy"]) and os.environ.get("DEPLOYMENT_GROUP_NAME", "local") not in ("local", "staging"):
    raise SystemExit("[predeploy] failure demo is allowed only on staging")
for name in ("app/server.py", "tests/test_app.py"):
    compile(Path(name).read_text(encoding="utf-8"), name, "exec")
print(f"[predeploy] config valid version={config['version']}")
PY
python3 -B -m unittest discover -s tests -v
python3 - <<'PY'
import json
from pathlib import Path

if json.loads(Path("app/config.json").read_text(encoding="utf-8"))["preinstall_fail"]:
    raise SystemExit(42)
PY
echo "[predeploy] PASS"
