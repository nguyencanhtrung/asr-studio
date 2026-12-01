# Shortcuts for the documented project commands. The scripts and
# docs/agents/development.md stay the source of truth; pass extra pytest
# arguments with ARGS, for example: make test ARGS="tests/test_cli.py -x".

.DEFAULT_GOAL := help

UV_RUN := uv run --no-sync
NODE_TESTS := 'tests/web/*.test.mjs' 'extensions/chrome/tests/*.test.mjs'
XVFB := xvfb-run -a -s '-screen 0 1280x1024x24'
ARGS ?=
AUTH_DIR ?=
URL ?=

.PHONY: help venv browsers env start key fast check lint format test test-browser test-ci \
	test-web test-extension workflows wait-ci finish-pr

help: ## List targets
	@grep -E '^[a-z-]+:.*## ' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*## "} {printf "  %-15s %s\n", $$1, $$2}'

venv: ## Create or update .venv from uv.lock, dev groups included
	uv sync --all-groups --locked

browsers: ## Install the Playwright Chromium used by browser tests
	$(UV_RUN) playwright install chromium

env: ## Preflight: uv cache, loopback sockets, async file I/O
	$(UV_RUN) python scripts/check-environment.py

start: ## Start the app with Docker (ARGS="--source", "--pull" or "--offline")
	./scripts/start.sh $(ARGS)

key: ## Print the access link (Docker app; local: AUTH_DIR=<auth dir> URL=http://127.0.0.1:PORT)
	@if [ -n "$(AUTH_DIR)" ]; then \
		ASR_AUTH_DIR="$(AUTH_DIR)" $(if $(URL),ASR_PUBLIC_URL="$(URL)") \
			$(UV_RUN) python -m asr_studio.cli access show; \
	else \
		docker compose exec -T app python -m asr_studio.cli access show; \
	fi

fast: ## Writer gate: ruff plus pytest without browser tests
	./scripts/check.sh --fast

check: ## Full local gate, as the CI quality job runs it
	./scripts/check.sh

lint: ## Ruff lint and format check
	$(UV_RUN) ruff check src tests scripts
	$(UV_RUN) ruff format --check src tests scripts

format: ## Apply ruff fixes and formatting
	$(UV_RUN) ruff check --fix src tests scripts
	$(UV_RUN) ruff format src tests scripts

test: ## Pytest without real-browser tests
	$(UV_RUN) pytest -q $(ARGS)

test-browser: ## Pytest with real-browser tests enabled
	ASR_RUN_BROWSER_TESTS=1 $(UV_RUN) pytest -q $(ARGS)

test-ci: ## CI-equivalent full pytest suite
	ASR_RUN_BROWSER_TESTS=1 ASR_REQUIRE_MEDIA_TOOLS=1 $(UV_RUN) pytest -q $(ARGS)

test-web: ## Node tests for the web app and the Chrome extension
	node --test $(NODE_TESTS)

test-extension: ## Native Chrome extension tests under Xvfb
	ASR_RUN_EXTENSION_TESTS=1 ASR_EXTENSION_DISPOSABLE_XVFB=1 $(XVFB) \
		$(UV_RUN) pytest -q tests/test_browser_extension_capture.py \
		tests/test_browser_extension_pairing_refresh.py $(ARGS)

workflows: ## Lint GitHub workflows (actionlint + shellcheck)
	./scripts/check-workflows.sh

wait-ci: ## Wait for PR checks: make wait-ci PR=123
	@test -n "$(PR)" || { echo "PR is required: make wait-ci PR=123" >&2; exit 2; }
	./scripts/wait-ci.sh $(PR)

finish-pr: ## Post-merge cleanup: make finish-pr PR=123
	@test -n "$(PR)" || { echo "PR is required: make finish-pr PR=123" >&2; exit 2; }
	./scripts/finish-pr.sh $(PR)
