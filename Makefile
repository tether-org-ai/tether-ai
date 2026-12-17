# Every target runs in the dev containers; the host needs only git, Docker and make.
# Run `make help` for the list.

SHELL := /bin/bash
export TETHER_UID := $(shell id -u)
export TETHER_GID := $(shell id -g)

# Docker would create these mount points as root inside the checkout; make them ours first.
MOUNTS  := $(shell mkdir -p web/node_modules site/node_modules)
COMPOSE := docker compose -f docker/compose.dev.yaml
RUN     := $(COMPOSE) run --rm --no-deps tools

.DEFAULT_GOAL := help
.PHONY: help setup hooks dev dev-real stop logs shell lint test bench openapi check build image image-test accept accept-compose docs clean

help: ## Show this list
	@grep -hE '^[a-z-]+:.*## ' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*## "} {printf "  \033[36m%-10s\033[0m %s\n", $$1, $$2}'

setup: ## Build the dev image, install dependencies, enable the git hooks
	$(COMPOSE) build tools
	$(RUN) bash -c 'if [ -f pyproject.toml ]; then uv sync --frozen; fi; if [ -f web/package.json ]; then pnpm --dir web install --frozen-lockfile; fi'
	@$(MAKE) --no-print-directory hooks

hooks: ## Point git at the repository's hooks (.githooks/)
	git config core.hooksPath .githooks
	@echo "git hooks enabled (.githooks/)"

dev: ## Start the API (:8765) and the web app (:5173) with live reload, on fixtures
	$(COMPOSE) up -d

dev-real: ## Same as dev, but read your real agent folders (mounted read-only)
	TETHER_DEV_HOME=/host-home $(COMPOSE) up

stop: ## Stop the dev stack
	$(COMPOSE) down

logs: ## Follow the dev stack's logs
	$(COMPOSE) logs -f

shell: ## Open a shell in the tools container
	$(RUN) bash

lint: ## Lint everything (pre-commit hooks; ruff, mypy and eslint once the code exists)
	$(RUN) bash -c 'uvx pre-commit run --all-files --show-diff-on-failure \
	  && if [ -f pyproject.toml ]; then uv run --frozen ruff check && uv run --frozen ruff format --check && uv run --frozen mypy && uv run --frozen lint-imports; fi \
	  && if [ -f web/package.json ]; then pnpm --dir web lint && pnpm --dir web typecheck; fi'

test: ## Run the test suites
	$(RUN) bash -c 'if [ -f pyproject.toml ]; then uv run --frozen pytest; fi \
	  && if [ -f web/package.json ]; then pnpm --dir web test; fi'

bench: ## Run the performance benchmarks (search over 10,000 synthetic sessions)
	$(RUN) uv run --frozen pytest -m benchmark --no-cov -s -q

openapi: ## Export the API's OpenAPI document (web/openapi.json) and regenerate the web app's typed client
	$(RUN) bash -c 'uv run --frozen tether dev export-openapi && pnpm --dir web api'

check: lint test ## Lint and test: what runs before every commit

build: ## Build the wheel (web app included) into dist/
	$(RUN) bash -c 'pnpm --dir web install --frozen-lockfile && pnpm --dir web build && uv build'

image: build ## Build the Docker image tether-ai:dev from the wheel in dist/
	docker build -f docker/Dockerfile -t tether-ai:dev .

image-test: ## Smoke-test the image tether-ai:dev (run as an unknown user, on the fixtures)
	scripts/smoke_test_image.sh tether-ai:dev

accept: image ## Run the acceptance suite (web/accept/) against the image tether-ai:dev, in the installed Chrome
	scripts/accept.sh image tether-ai:dev

accept-compose: image ## Run AC-12: the sample docker/compose.yaml with the image tether-ai:dev
	scripts/accept.sh compose tether-ai:dev

docs: ## Start the docs site at http://localhost:4321/tether-ai/
	$(COMPOSE) --profile docs up docs

clean: ## Remove the dev stack and its volumes (fresh install next time)
	$(COMPOSE) --profile tools --profile docs down -v
