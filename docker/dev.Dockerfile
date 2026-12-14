# Development image: one image for every service of the dev stack
# (docker/compose.dev.yaml). Node LTS and pnpm for the web app, uv and a
# uv-managed Python 3.12 for the backend. The code is bind-mounted at /app.
FROM node:24-bookworm

COPY --from=ghcr.io/astral-sh/uv:0.13.15 /uv /uvx /bin/

# The container user takes the host user's ids, so files created in the
# mounted repository stay owned by the developer (the Makefile passes them).
ARG UID=1000
ARG GID=1000
RUN groupmod -o -g "${GID}" node \
 && usermod -o -u "${UID}" -g "${GID}" node \
 && mkdir -p /venv /app/web/node_modules /app/site/node_modules /home/node/.cache/uv /home/node/.cache/pre-commit \
 && chown -R node:node /venv /app /home/node \
 && corepack enable

USER node
ENV UV_PYTHON=3.12 \
    UV_PYTHON_PREFERENCE=only-managed \
    UV_PROJECT_ENVIRONMENT=/venv \
    UV_LINK_MODE=copy \
    UV_CACHE_DIR=/home/node/.cache/uv \
    COREPACK_ENABLE_DOWNLOAD_PROMPT=0 \
    PATH=/venv/bin:$PATH
RUN uv python install 3.12

WORKDIR /app
