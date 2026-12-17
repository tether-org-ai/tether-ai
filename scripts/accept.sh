#!/usr/bin/env bash
# Run the acceptance suite (SRS section 13; web/accept/) against the real artefact, on a copy of the fixture home.
#
# Usage: scripts/accept.sh wheel [WHEEL]      the wheel through uvx (default: the one dist/tether_hub-*.whl; needs uv)
#        scripts/accept.sh image [IMAGE]      the image with docker run (default: tether-ai:dev)
#        scripts/accept.sh compose [IMAGE]    the sample docker/compose.yaml (default image: tether-ai:dev)
#        ... -- ARGS                          ARGS go to playwright, e.g. `-- ac1` to run one spec
#
# It starts two servers: the main one on the fixture home with an admin created unattended, and a fresh one on an empty
# data folder with no admin (AC-15). It exports, for the suite:
#   TETHER_E2E_URL, TETHER_E2E_FRESH_URL   the two servers
#   TETHER_E2E_SETUP_URL                   the fresh server's setup link, with the code from its log
#   TETHER_E2E_USERNAME, TETHER_E2E_PASSWORD   the main server's admin (generated per run, never printed)
#   TETHER_E2E_HOME, TETHER_E2E_DATA       the fixture home copy and the main server's data folder
#   TETHER_E2E_CLI, TETHER_E2E_FRESH_CLI   a command prefix that runs `tether` against each server's data folder
#   TETHER_E2E_MODE                        wheel, image or compose
#   TETHER_E2E_SECRET                      the secret written into the fixture copy's MCP server
# Whatever happens, it stops only what it started and removes its temporary folder.
set -euo pipefail

root="$(cd "$(dirname "$0")/.." && pwd)"
fixture="$root/tests/fixtures/home/claude/2.1.339"
mode="${1:-}"
[ $# -gt 0 ] && shift
artefact=""
if [ $# -gt 0 ] && [ "$1" != -- ]; then
  artefact="$1"
  shift
fi
[ "${1:-}" = -- ] && shift

fail() {
  echo "accept: $*" >&2
  exit 1
}

case "$mode" in
  wheel | image | compose) ;;
  *) fail "usage: scripts/accept.sh <wheel|image|compose> [WHEEL_OR_IMAGE] [-- PLAYWRIGHT_ARGS]" ;;
esac

work="$(mktemp -d)"
pids=()
containers=()
logs=()
cleanup() {
  local status=$?
  for pid in "${pids[@]}"; do kill "$pid" 2>/dev/null || true; done
  for pid in "${pids[@]}"; do wait "$pid" 2>/dev/null || true; done
  for c in "${containers[@]}"; do docker rm -f "$c" >/dev/null 2>&1 || true; done
  if [ "$status" -ne 0 ]; then
    for log in "${logs[@]}"; do
      [ -f "$log" ] && { echo "--- $(basename "$log")" >&2; tail -n 40 "$log" >&2; }
    done
  fi
  rm -rf "$work"
  exit "$status"
}
trap cleanup EXIT

username=accept
password="$(head -c 32 /dev/urandom | base64 | tr -d '/+=' | head -c 24)"
printf '%s' "$password" >"$work/admin_password"
chmod 0644 "$work/admin_password"

home="$work/home"
data="$work/data"
fresh="$work/fresh"
mkdir -p "$home" "$data" "$fresh"
cp -a "$fixture/." "$home/"
# The fixture has no MCP server: add the ones AC-4 looks for (web/accept/fixture-overlay.json) to the copy.
# The server's secret, made up per run so nothing secret-shaped is committed.
secret="accept-$(head -c 24 /dev/urandom | base64 | tr -d '/+=')"
node - "$home" "$root/web/accept/fixture-overlay.json" "$secret" <<'JS'
const fs = require("node:fs");
const [home, overlayFile, secret] = process.argv.slice(2);
const overlay = JSON.parse(fs.readFileSync(overlayFile, "utf8").replaceAll("__SECRET__", secret));
const merge = (into, from) => {
  for (const [key, value] of Object.entries(from)) {
    if (value && typeof value === "object" && !Array.isArray(value) && into[key] && typeof into[key] === "object") {
      merge(into[key], value);
    } else into[key] = value;
  }
  return into;
};
const update = (file, extra) => {
  const data = fs.existsSync(file) ? JSON.parse(fs.readFileSync(file, "utf8")) : {};
  fs.writeFileSync(file, JSON.stringify(merge(data, extra), null, 2));
};
update(`${home}/.claude.json`, overlay.claudeJson);
update(`${home}/.config/Claude/claude_desktop_config.json`, overlay.desktopConfig);
JS
chmod -R u+rwX,go+rX "$home"

# wait_health URL: until /api/health answers.
wait_health() {
  for _ in $(seq 1 120); do
    curl -sf "$1/api/health" >/dev/null 2>&1 && return
    sleep 1
  done
  fail "$1 did not answer /api/health"
}

# setup_code LOG: the one-time code the server printed when it found no admin.
setup_code() {
  local code
  code="$(sed -n 's/.*enter this setup code: \([^[:space:]]*\).*/\1/p' "$1" | tail -n 1)"
  [ -n "$code" ] || fail "no setup code in $(basename "$1")"
  printf '%s' "$code"
}

case "$mode" in
  wheel)
    command -v uv >/dev/null || fail "wheel mode needs uv"
    if [ -z "$artefact" ]; then
      shopt -s nullglob
      wheels=("$root"/dist/tether_hub-*.whl)
      shopt -u nullglob
      [ "${#wheels[@]}" -eq 1 ] || fail "expected one wheel in dist/, found ${#wheels[@]}; pass it as an argument"
      artefact="${wheels[0]}"
    fi
    wheel="$(cd "$(dirname "$artefact")" && pwd)/$(basename "$artefact")"
    # uv keeps its cache and Pythons where it always does, while HOME is the fixture machine.
    uv_env=(UV_CACHE_DIR="$(uv cache dir)" UV_PYTHON_INSTALL_DIR="$(uv python dir)")
    free_port() { python3 -c 'import socket; s = socket.socket(); s.bind(("127.0.0.1", 0)); print(s.getsockname()[1])'; }
    # start_wheel DATA LOG [admin]: serve the wheel with uvx; sets `url`.
    start_wheel() {
      local port admin=()
      port="$(free_port)"
      [ "${3:-}" = admin ] && admin=(TETHER_ADMIN_USERNAME="$username" TETHER_ADMIN_PASSWORD_FILE="$work/admin_password")
      env -u XDG_CONFIG_HOME -u XDG_DATA_HOME -u XDG_STATE_HOME -u XDG_CACHE_HOME \
        HOME="$home" TETHER_HOME="$1" "${uv_env[@]}" "${admin[@]}" \
        uvx --from "$wheel" tether serve --no-browser --port "$port" >"$2" 2>&1 &
      pids+=("$!")
      logs+=("$2")
      url="http://127.0.0.1:$port"
      wait_health "$url"
    }
    start_wheel "$data" "$work/main.log" admin
    main_url="$url"
    start_wheel "$fresh" "$work/fresh.log"
    fresh_url="$url"
    cli() { printf 'env HOME=%q TETHER_HOME=%q %q %q uvx --from %q tether' "$home" "$1" "${uv_env[0]}" "${uv_env[1]}" "$wheel"; }
    main_cli="$(cli "$data")"
    fresh_cli="$(cli "$fresh")"
    ;;
  image)
    image="${artefact:-tether-ai:dev}"
    docker image inspect "$image" >/dev/null 2>&1 || fail "no image $image (build it with: make image)"
    # start_container NAME DATA LOG [admin]: run the image as the host user, like the Compose file; sets `url`.
    start_container() {
      local admin=() state="" port
      [ "${4:-}" = admin ] && admin=(-e TETHER_ADMIN_USERNAME="$username"
        -e TETHER_ADMIN_PASSWORD_FILE=/run/secrets/admin_password
        -v "$work/admin_password:/run/secrets/admin_password:ro")
      docker run -d --name "$1" --user "$(id -u):$(id -g)" -p 127.0.0.1::8765 \
        -e TETHER_HOME_MAP="$home=/host-home" "${admin[@]}" \
        -v "$home:/host-home:ro" -v "$2:/data" "$image" >/dev/null
      containers+=("$1")
      logs+=("$3")
      for _ in $(seq 1 120); do
        state="$(docker inspect -f '{{.State.Health.Status}}' "$1" 2>/dev/null || echo gone)"
        [ "$state" = healthy ] && break
        sleep 1
      done
      docker logs "$1" >"$3" 2>&1 || true
      [ "$state" = healthy ] || fail "$1 did not become healthy (state: $state)"
      port="$(docker port "$1" 8765/tcp | head -n 1 | sed 's/.*://')"
      url="http://127.0.0.1:$port"
    }
    start_container "tether-accept-$$" "$data" "$work/main.log" admin
    main_url="$url"
    start_container "tether-accept-fresh-$$" "$fresh" "$work/fresh.log"
    fresh_url="$url"
    main_cli="docker exec tether-accept-$$ tether"
    fresh_cli="docker exec tether-accept-fresh-$$ tether"
    ;;
  compose)
    fail "compose mode arrives with AC-12 (task 8.4.4)"
    ;;
esac

export TETHER_E2E_MODE="$mode"
export TETHER_E2E_URL="$main_url"
export TETHER_E2E_FRESH_URL="$fresh_url"
export TETHER_E2E_SETUP_URL="$fresh_url/setup#code=$(setup_code "$work/fresh.log")"
export TETHER_E2E_USERNAME="$username"
export TETHER_E2E_PASSWORD="$password"
export TETHER_E2E_HOME="$home"
export TETHER_E2E_SECRET="$secret"
export TETHER_E2E_DATA="$data"
export TETHER_E2E_CLI="$main_cli"
export TETHER_E2E_FRESH_CLI="$fresh_cli"

echo "accept: $mode mode, main server $main_url, fresh server $fresh_url"
pnpm --dir "$root/web" exec playwright test -c playwright.accept.config.ts "$@"
