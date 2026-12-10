#!/bin/sh

set -eu

# Modes (#339): fail fast on lint/JS before installing media+browsers.
#   --fast             writer gate: ruff + unit tests (unchanged)
#   --quick            shell syntax, cache-only env check, uv sync, workflow
#                      lint, ruff check/format, node --check + node --test
#                      (stops on first failure; no media/Chromium needed)
#   --integration [pytest args...]
#                      environment probes, pytest, docker compose config
#   --native-extension [pytest args...]
#                      the Xvfb Chrome-extension capture run (single source)
#   (no argument)      --quick then --integration (same coverage as before)
#   unknown mode       usage message, exit 2

run_quick() {
    ./scripts/check-shell-syntax.sh
    python3 scripts/check-environment.py --cache-only

    uv sync --all-groups --locked
    ./scripts/check-workflows.sh
    uv run --no-sync ruff check src tests scripts
    uv run --no-sync ruff format --check src tests scripts

    find src/asr_studio/web -type f -name '*.js' -print | while IFS= read -r javascript_file; do
        node --check "$javascript_file"
    done
    # Node 24 treats a directory argument as a module path, so pass a glob.
    node --test 'tests/web/*.test.mjs' 'extensions/chrome/tests/*.test.mjs'
    find extensions/chrome -maxdepth 1 -type f -name '*.js' -exec node --check {} \;
}

run_integration() {
    uv run --no-sync python scripts/check-environment.py
    if [ "$#" -gt 0 ]; then
        uv run --no-sync pytest "$@"
    else
        uv run --no-sync pytest
    fi

    docker compose config --quiet
}

run_native_extension() {
    # Single source for the Xvfb capture command (was copied 3x in pipeline.yml).
    # Usage: --native-extension [test_file] [pytest args...]
    # Default test file is the browser-extension capture suite.
    _file="tests/test_browser_extension_capture.py"
    case "${1:-}" in
        *.py) _file="$1"; shift ;;
    esac
    timeout --kill-after=10s 720s xvfb-run -a -s '-screen 0 1280x1024x24' \
        uv run --no-sync pytest -q "$_file" "$@"
}

case "${1:-}" in
    --fast)
        # Fast gate for a writer's handoff and before a freeze: lint plus unit tests.
        uv run --no-sync ruff check src tests scripts
        uv run --no-sync ruff format --check src tests scripts
        uv run --no-sync pytest -q
        ;;
    --quick)
        run_quick
        ;;
    --integration)
        shift
        run_integration "$@"
        ;;
    --native-extension)
        shift
        run_native_extension "$@"
        ;;
    "")
        run_quick
        run_integration
        ;;
    *)
        echo "usage: scripts/check.sh [--fast|--quick|--integration [pytest args...]|--native-extension [pytest args...]]" >&2
        exit 2
        ;;
esac
