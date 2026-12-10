#!/bin/sh

set -eu

usage() {
    echo "usage: check.sh [--fast | --quick | --integration [pytest args] | --native-extension [pytest args]]" >&2
}

# Fast gate for a writer's handoff and before a freeze: lint plus unit tests.
run_fast() {
    uv run --no-sync ruff check src tests scripts
    uv run --no-sync ruff format --check src tests scripts
    uv run --no-sync pytest -q
}

# Static checks and JavaScript tests; needs no media tools, browser or Docker.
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
    find extensions/chrome -maxdepth 1 -type f -name '*.js' -print | while IFS= read -r javascript_file; do
        node --check "$javascript_file"
    done
    # Node 24 treats a directory argument as a module path, so pass a glob.
    node --test 'tests/web/*.test.mjs' 'extensions/chrome/tests/*.test.mjs'
}

# Runtime probes, the full pytest suite and the Compose file check.
run_integration() {
    uv run --no-sync python scripts/check-environment.py
    uv run --no-sync pytest "$@"
    docker compose config --quiet
}

# One disposable Xvfb run of the native extension tests; pass the pytest selection.
run_native_extension() {
    timeout --kill-after=10s 720s xvfb-run -a -s '-screen 0 1280x1024x24' \
        uv run --no-sync pytest -q "$@"
}

no_extra_args() {
    if [ "$#" -gt 0 ]; then
        echo "check.sh: $mode takes no arguments" >&2
        usage
        exit 2
    fi
}

mode="${1:-}"
if [ "$#" -gt 0 ]; then
    shift
fi

case "$mode" in
--fast) no_extra_args "$@"; run_fast ;;
--quick) no_extra_args "$@"; run_quick ;;
--integration) run_integration "$@" ;;
--native-extension) run_native_extension "$@" ;;
'')
    run_quick
    run_integration
    ;;
*)
    echo "check.sh: unknown mode: $mode" >&2
    usage
    exit 2
    ;;
esac
