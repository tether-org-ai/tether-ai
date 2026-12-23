#!/usr/bin/env bash
# Smoke-test the Docker image the way a user runs it: as a user id that is not in the image's /etc/passwd, with the
# agent folders mounted read-only and the admin created unattended from a password file.
#
# Usage: scripts/smoke_test_image.sh [IMAGE] [WHEEL]
#   IMAGE defaults to tether-ai:dev; WHEEL (default: the one dist/tether_hub-*.whl) gives the expected version.
#
# Checks: the container turns healthy; /api/health answers ok with the wheel's version; sign-in works; the session
# count equals the transcripts on disk; every file the container wrote in the data folder belongs to that user id;
# started again on an empty home, it still answers and reports no profiles and no sessions.
set -euo pipefail

image="${1:-tether-ai:dev}"
wheel="${2:-}"
uid=12345
fixture="$(cd "$(dirname "$0")/.." && pwd)/tests/fixtures/home/claude/2.1.339"

fail() {
  echo "image smoke test FAILED: $*" >&2
  exit 1
}

docker image inspect "$image" >/dev/null 2>&1 || fail "no image $image (build it with: make image)"
if [ -z "$wheel" ]; then
  shopt -s nullglob
  wheels=(dist/tether_hub-*.whl)
  shopt -u nullglob
  [ "${#wheels[@]}" -eq 1 ] || fail "expected one wheel in dist/, found ${#wheels[@]}; pass it as the second argument"
  wheel="${wheels[0]}"
fi
version="$(basename "$wheel" | cut -d- -f2)"

work="$(mktemp -d)"
containers=()
cleanup() {
  for c in "${containers[@]}"; do docker rm -f "$c" >/dev/null 2>&1 || true; done
  # The data folders belong to the container's user: remove their contents from inside a container.
  for d in "$work"/data*; do
    [ -d "$d" ] && docker run --rm --user 0:0 --entrypoint sh -v "$d:/data" "$image" -c 'rm -rf /data/* /data/.[!.]*' \
      >/dev/null 2>&1 || true
  done
  rm -rf "$work"
}
trap cleanup EXIT

password="$(head -c 24 /dev/urandom | base64 | tr -d '/+=' | head -c 24)"
printf '%s' "$password" >"$work/admin_password"
chmod 0644 "$work/admin_password"

# start NAME HOME DATA: run the image detached; once Docker says it is healthy, set `port` to its host port.
start() {
  local name="$1" home="$2" data="$3"
  containers+=("$name")
  docker run -d --name "$name" --user "$uid:$uid" -p 127.0.0.1::8765 \
    -e TETHER_HOME_MAP="/home/smoke=/host-home" \
    -e TETHER_ADMIN_USERNAME=smoke -e TETHER_ADMIN_PASSWORD_FILE=/run/secrets/admin_password \
    -v "$work/admin_password:/run/secrets/admin_password:ro" \
    -v "$home:/host-home:ro" -v "$data:/data" \
    "$image" >/dev/null
  local state=""
  for _ in $(seq 1 90); do
    state="$(docker inspect -f '{{.State.Health.Status}}' "$name" 2>/dev/null || echo gone)"
    [ "$state" = healthy ] && break
    [ "$state" = gone ] || [ "$(docker inspect -f '{{.State.Running}}' "$name")" = true ] || break
    sleep 1
  done
  if [ "$state" != healthy ]; then
    docker logs "$name" >&2 || true
    fail "$name did not become healthy (state: $state)"
  fi
  port="$(docker port "$name" 8765/tcp | head -1 | sed 's/.*://')"
}

# sign_in PORT JAR
sign_in() {
  curl -sf -c "$2" -H 'Content-Type: application/json' \
    -d "{\"username\":\"smoke\",\"password\":\"$password\"}" "http://127.0.0.1:$1/api/auth/login" >/dev/null ||
    fail "sign-in refused on port $1"
}

# json EXPRESSION: evaluate a Python expression over the JSON on stdin, bound to `d`.
json() { python3 -c "import json,sys; d=json.load(sys.stdin); print($1)"; }

# wait_scanned PORT JAR: until the first scan has finished.
wait_scanned() {
  for _ in $(seq 1 60); do
    if [ "$(curl -sf -b "$2" "http://127.0.0.1:$1/api/system/status" |
      json "d['index']['scan'] is not None and not d['index']['scan']['running'] and d['index']['last_full_scan'] is not None")" = True ]; then
      return
    fi
    sleep 1
  done
  fail "the first scan did not finish on port $1"
}

# 1. On the fixture home.
mkdir -p "$work/home" "$work/data"
cp -a "$fixture/." "$work/home/"
chmod -R a+rX "$work/home"
chmod 0777 "$work/data"
start "tether-smoke-$$" "$work/home" "$work/data"

health="$(curl -sf "http://127.0.0.1:$port/api/health")" || fail "/api/health did not answer"
[ "$(echo "$health" | json "d['status']")" = ok ] || fail "health is not ok: $health"
[ "$(echo "$health" | json "d['version']")" = "$version" ] || fail "version is not $version: $health"
curl -sf "http://127.0.0.1:$port/" | grep -q "<title>Tether.ai</title>" || fail "the web app is not served"

sign_in "$port" "$work/jar"
wait_scanned "$port" "$work/jar"
on_disk="$(find "$work/home/.claude/projects" -mindepth 2 -maxdepth 2 -name '*.jsonl' | wc -l)"
listed="$(curl -sf -b "$work/jar" "http://127.0.0.1:$port/api/sessions?archived=true" | json "d['total']")"
[ "$listed" = "$on_disk" ] || fail "listed $listed sessions, $on_disk transcripts on disk"
roots="$(curl -sf -b "$work/jar" "http://127.0.0.1:$port/api/accounts" | json "' '.join(a['root'] for a in d['accounts'])")"
case " $roots" in *" /host-home"*) fail "a profile folder is shown with its container path: $roots" ;; esac

foreign="$(docker run --rm --user 0:0 --entrypoint find -v "$work/data:/data" "$image" /data -mindepth 1 ! -uid "$uid")"
[ -z "$foreign" ] || fail "files in the data folder not owned by $uid: $foreign"
[ -n "$(docker run --rm --user 0:0 --entrypoint find -v "$work/data:/data" "$image" /data -name index.db)" ] ||
  fail "no index.db in the data folder: the test looked in the wrong place"

# 2. On an empty home: no agent folders at all is not an error.
mkdir -p "$work/empty" "$work/data-empty"
chmod 0755 "$work/empty"
chmod 0777 "$work/data-empty"
start "tether-smoke-empty-$$" "$work/empty" "$work/data-empty"
sign_in "$port" "$work/jar-empty"
wait_scanned "$port" "$work/jar-empty"
found="$(curl -sf -b "$work/jar-empty" "http://127.0.0.1:$port/api/system/status" |
  json "(d['index']['profiles'], d['index']['sessions'])")"
[ "$found" = "(0, 0)" ] || fail "an empty home should have no profiles and no sessions, got $found"

echo "listed $listed sessions as user $uid; empty home reports no agents"
echo "image smoke test passed"
