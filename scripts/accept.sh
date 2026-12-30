#!/usr/bin/env bash
# Run the acceptance suite (SRS section 13; web/accept/) against the real artefact, on a copy of the fixture home.
#
# Usage: scripts/accept.sh wheel [WHEEL]      the wheel through uvx (default: the one dist/tether_hub-*.whl; needs uv)
#        scripts/accept.sh image [IMAGE]      the image with docker run (default: tether-ai:dev)
#        scripts/accept.sh compose [IMAGE]    the sample docker/compose.yaml (default image: tether-ai:dev); runs AC-12
#        ... -- ARGS                          ARGS go to playwright, e.g. `-- ac1` to run one spec
#
# It starts three servers: the main one on the fixture home with an admin created unattended, a fresh one on an empty
# data folder with no admin (AC-15), and another person's, on a copy of that home (AC-13). It exports, for the suite:
#   TETHER_E2E_URL, TETHER_E2E_FRESH_URL, TETHER_E2E_B_URL   the three servers
#   TETHER_E2E_USERNAME, TETHER_E2E_PASSWORD   the main server's admin (generated per run, never printed)
#   TETHER_E2E_HOME, TETHER_E2E_DATA       the fixture home copy and the main server's data folder
#   TETHER_E2E_B_HOME                      the other person's home
#   TETHER_E2E_CRASH_CLI                   like TETHER_E2E_CLI, but `tether` dies after the first file it changes (AC-10)
#   TETHER_E2E_RECOVER                     starts a server on the main data folder for a moment, as after a crash
#   TETHER_E2E_CLI, TETHER_E2E_FRESH_CLI   a command prefix that runs `tether` against each server's data folder
#   TETHER_E2E_MODE                        wheel, image or compose
#   TETHER_E2E_SECRET                      the secret written into the fixture copy's MCP server
# Whatever happens, it stops only what it started and removes its temporary folder.
set -euo pipefail

root="$(cd "$(dirname "$0")/.." && pwd)"
fixture="$root/tests/fixtures/home/claude/2.1.339"
codex_fixture="$root/tests/fixtures/home/codex/0.177.4"
opencode_fixture="$root/tests/fixtures/home/opencode/2.5.1"
cursor_fixture="$root/tests/fixtures/home/cursor/3.35.11"
cursor_cli_fixture="$root/tests/fixtures/home/cursor-cli/2.0.21"
antigravity_fixture="$root/tests/fixtures/home/antigravity/2.39.0"
antigravity_cli_fixture="$root/tests/fixtures/home/antigravity-cli/1.5.30"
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

free_port() { python3 -c 'import socket; s = socket.socket(); s.bind(("127.0.0.1", 0)); print(s.getsockname()[1])'; }

case "$mode" in
  wheel | image | compose) ;;
  *) fail "usage: scripts/accept.sh <wheel|image|compose> [WHEEL_OR_IMAGE] [-- PLAYWRIGHT_ARGS]" ;;
esac

work="$(mktemp -d)"
pids=()
containers=()
compose=()
logs=()
cleanup() {
  local status=$?
  for pid in "${pids[@]}"; do kill "$pid" 2>/dev/null || true; done
  for pid in "${pids[@]}"; do wait "$pid" 2>/dev/null || true; done
  for c in "${containers[@]}"; do docker rm -f "$c" >/dev/null 2>&1 || true; done
  if [ "${#compose[@]}" -gt 0 ]; then "${compose[@]}" down -v >/dev/null 2>&1 || true; fi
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
fresh_url=""
password="$(head -c 32 /dev/urandom | base64 | tr -d '/+=' | head -c 24)"
printf '%s' "$password" >"$work/admin_password"
chmod 0644 "$work/admin_password"

home="$work/home"
data="$work/data"
fresh="$work/fresh"
home_b="$work/home-b"
data_b="$work/data-b"
mkdir -p "$home" "$data" "$fresh" "$home_b" "$data_b"
cp -a "$fixture/." "$home/"
cp -a "$codex_fixture/." "$home/"
cp -a "$opencode_fixture/." "$home/"
cp -a "$cursor_fixture/." "$home/"
cp -a "$cursor_cli_fixture/." "$home/"
cp -a "$antigravity_fixture/." "$home/"
cp -a "$antigravity_cli_fixture/." "$home/"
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
# A second person's machine (AC-13), with the same agents.
cp -a "$home/." "$home_b/"

# wait_health URL: until /api/health answers.
wait_health() {
  for _ in $(seq 1 120); do
    curl -sf "$1/api/health" >/dev/null 2>&1 && return
    sleep 1
  done
  fail "$1 did not answer /api/health"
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
    # start_wheel DATA LOG ADMIN HOME: serve the wheel with uvx; sets `url`.
    start_wheel() {
      local port admin=()
      port="$(free_port)"
      [ "${3:-}" = admin ] && admin=(TETHER_ADMIN_USERNAME="$username" TETHER_ADMIN_PASSWORD_FILE="$work/admin_password")
      env -u XDG_CONFIG_HOME -u XDG_DATA_HOME -u XDG_STATE_HOME -u XDG_CACHE_HOME \
        HOME="$4" TETHER_HOME="$1" "${uv_env[@]}" "${admin[@]}" \
        uvx --from "$wheel" tether serve --no-browser --port "$port" >"$2" 2>&1 &
      pids+=("$!")
      logs+=("$2")
      url="http://127.0.0.1:$port"
      wait_health "$url"
    }
    start_wheel "$data" "$work/main.log" admin "$home"
    main_url="$url"
    start_wheel "$fresh" "$work/fresh.log" "" "$home"
    fresh_url="$url"
    start_wheel "$data_b" "$work/b.log" admin "$home_b"
    b_url="$url"
    cli() { printf 'env HOME=%q TETHER_HOME=%q %q %q uvx --from %q tether' "$home" "$1" "${uv_env[0]}" "${uv_env[1]}" "$wheel"; }
    main_cli="$(cli "$data")"
    fresh_cli="$(cli "$fresh")"
    crash_cli="env TETHER_DEV=1 TETHER_FAULT=after_action:1:exit $main_cli"
    recover="timeout 20 $main_cli serve --no-browser --port $(free_port)"
    ;;
  image)
    image="${artefact:-tether-ai:dev}"
    docker image inspect "$image" >/dev/null 2>&1 || fail "no image $image (build it with: make image)"
    # start_container NAME DATA LOG ADMIN HOME: run the image as the host user, with the mounts of the Compose file; sets
    # `url`. ADMIN is `admin` to create one, else empty.
    start_container() {
      local admin=() state="" port
      [ "${4:-}" = admin ] && admin=(-e TETHER_ADMIN_USERNAME="$username"
        -e TETHER_ADMIN_PASSWORD_FILE=/run/secrets/admin_password
        -v "$work/admin_password:/run/secrets/admin_password:ro")
      docker run -d --name "$1" --user "$(id -u):$(id -g)" -p 127.0.0.1::8765 \
        -e TETHER_HOME_MAP="$5=/host-home" "${admin[@]}" \
        -v "$5:/host-home:ro" -v "$5/.claude:/host-home/.claude" -v "$5/.codex:/host-home/.codex" \
        -v "$5/.config/Claude:/host-home/.config/Claude" -v "$5/.config/opencode:/host-home/.config/opencode" \
        -v "$5/.local/share/opencode:/host-home/.local/share/opencode" -v "$5/.grok:/host-home/.grok" \
        -v "$5/.gemini:/host-home/.gemini" -v "$5/.cursor:/host-home/.cursor" -v "$2:/data" "$image" >/dev/null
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
    start_container "tether-accept-$$" "$data" "$work/main.log" admin "$home"
    main_url="$url"
    start_container "tether-accept-fresh-$$" "$fresh" "$work/fresh.log" "" "$home"
    fresh_url="$url"
    start_container "tether-accept-b-$$" "$data_b" "$work/b.log" admin "$home_b"
    b_url="$url"
    crash_cli="docker exec -e TETHER_DEV=1 -e TETHER_FAULT=after_action:1:exit tether-accept-$$ tether"
    recover="docker exec tether-accept-$$ timeout 8 tether serve --no-browser --port 8799"
    main_cli="docker exec tether-accept-$$ tether"
    fresh_cli="docker exec tether-accept-fresh-$$ tether"
    ;;
  compose)
    # The sample docker/compose.yaml as users run it, under its own project name so a running `tether` stack is never
    # touched. HOME is the fixture copy (the file mounts ${HOME}/...), so docker finds its config by DOCKER_CONFIG.
    image="${artefact:-tether-ai:dev}"
    docker image inspect "$image" >/dev/null 2>&1 || fail "no image $image (build it with: make image)"
    port="$(free_port)"
    data="$home/.tether"
    mkdir -p "$data"
    compose=(env HOME="$home" DOCKER_CONFIG="${DOCKER_CONFIG:-$HOME/.docker}" TETHER_IMAGE="$image" TETHER_PORT="$port"
      TETHER_UID="$(id -u)" TETHER_GID="$(id -g)"
      docker compose -p "tether-accept-$$" -f "$root/docker/compose.yaml")
    logs+=("$work/main.log")
    "${compose[@]}" up -d >"$work/main.log" 2>&1 || fail "docker compose up failed"
    url="http://127.0.0.1:$port"
    main_url="$url"
    wait_health "$url"
    "${compose[@]}" logs tether >"$work/main.log" 2>&1
    # The sample has no admin yet: create it as the setup page does.
    printf '{"username":"%s","password":"%s"}' "$username" "$password" >"$work/setup.json"
    curl -sf -H 'Content-Type: application/json' --data-binary "@$work/setup.json" "$url/api/auth/setup" >/dev/null ||
      fail "the admin could not be created"
    main_cli="${compose[*]} exec -T tether tether"
    ;;
esac

export TETHER_E2E_MODE="$mode"
export TETHER_E2E_URL="$main_url"
# Compose mode (AC-12) has one server only; the suite's other specs run in wheel and image mode.
if [ "$mode" != compose ]; then
  export TETHER_E2E_FRESH_URL="$fresh_url"
  export TETHER_E2E_FRESH_CLI="$fresh_cli"
  export TETHER_E2E_B_URL="$b_url"
  export TETHER_E2E_B_HOME="$home_b"
  export TETHER_E2E_CRASH_CLI="$crash_cli"
  export TETHER_E2E_RECOVER="$recover"
fi
export TETHER_E2E_USERNAME="$username"
export TETHER_E2E_PASSWORD="$password"
export TETHER_E2E_HOME="$home"
export TETHER_E2E_SECRET="$secret"
export TETHER_E2E_DATA="$data"
export TETHER_E2E_CLI="$main_cli"
[ "$mode" = compose ] && [ $# -eq 0 ] && set -- ac12

echo "accept: $mode mode, main server $main_url${fresh_url:+, fresh server $fresh_url}"
pnpm --dir "$root/web" exec playwright test -c playwright.accept.config.ts "$@"
