# syntax=docker/dockerfile:1
# The Tether.ai image: the released wheel, installed with the exact dependency versions of uv.lock.
# Build it from the repository root after `make build` (which writes dist/tether_hub-*.whl):
#   docker build -f docker/Dockerfile -t tether-ai:dev .
# Its build context is only the wheel, pyproject.toml and uv.lock (docker/Dockerfile.dockerignore).

FROM ghcr.io/astral-sh/uv:python3.12-bookworm-slim AS build
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never
WORKDIR /src
RUN --mount=type=bind,target=/ctx <<'SH'
set -eu
set -- /ctx/dist/tether_hub-*.whl
if [ "$#" -ne 1 ] || [ ! -f "$1" ]; then
  echo "docker/Dockerfile needs exactly one dist/tether_hub-*.whl in the build context: run 'make build' first" >&2
  exit 1
fi
cp /ctx/pyproject.toml /ctx/uv.lock .
uv export --frozen --no-dev --no-emit-project --format requirements-txt -o /tmp/requirements.txt
uv venv /opt/venv --python /usr/local/bin/python3.12
uv pip install --python /opt/venv/bin/python --require-hashes -r /tmp/requirements.txt
uv pip install --python /opt/venv/bin/python --no-deps "$1"
SH

FROM python:3.12-slim-bookworm
LABEL org.opencontainers.image.source="https://github.com/tether-org-ai/tether-ai" \
      org.opencontainers.image.title="Tether.ai" \
      org.opencontainers.image.description="One place to see and search your AI coding agents' sessions, skills and MCP servers" \
      org.opencontainers.image.licenses="MIT"
COPY --from=build /opt/venv /opt/venv
# HOME=/tmp: the container runs as the host user's id, which has no entry (and no home) in this image.
ENV PATH=/opt/venv/bin:$PATH \
    TETHER_HOME=/data \
    TETHER_CONTAINER=1 \
    HOME=/tmp \
    PYTHONUNBUFFERED=1
RUN mkdir -p /data && chmod 1777 /data
EXPOSE 8765
HEALTHCHECK --interval=30s --timeout=5s --start-period=60s --start-interval=1s \
    CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8765/api/health', timeout=4)"]
ENTRYPOINT ["tether", "serve", "--host", "0.0.0.0", "--no-browser"]
