#!/usr/bin/env bash
# Smoke-test a built wheel the way a user runs it: with uvx, in a clean environment.
# Usage: scripts/smoke_test_wheel.sh dist/tether_hub-*.whl
set -euo pipefail
wheel="$1"
port=9876

python3 - "$wheel" <<'PY'
import sys, zipfile
names = zipfile.ZipFile(sys.argv[1]).namelist()
assert "tether/web/dist/index.html" in names, "the wheel has no web app"
print(f"wheel contents ok ({len(names)} files)")
PY

uvx --from "$wheel" tether --version
uvx --from "$wheel" tether doctor

uvx --from "$wheel" tether serve --no-browser --port "$port" >server.log 2>&1 &
server=$!
trap 'kill "$server" 2>/dev/null || true' EXIT
for _ in $(seq 1 60); do
  if curl -sf "http://127.0.0.1:$port/api/health" >/dev/null; then break; fi
  sleep 1
done
curl -sf "http://127.0.0.1:$port/api/health"
echo
curl -sf "http://127.0.0.1:$port/" | grep -q "<title>Tether.ai</title>"
curl -sf "http://127.0.0.1:$port/sessions/any" | grep -q "<title>Tether.ai</title>"
echo "smoke test passed"
