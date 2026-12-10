# Development checks

`make help` lists shortcuts for the commands below (`make venv`, `make fast`,
`make test-browser`, `make test-extension`, ...); the scripts stay authoritative.

For changes to `.github/workflows/pipeline.yml`, include
`tests/test_delivery_contract.py` in the work scope. Run the contract tests before
handoff so assertions describe the intended workflow behavior:

```sh
uv run --no-sync pytest -q tests/test_delivery_contract.py
./scripts/check-workflows.sh
```

The workflow linter is [actionlint](https://github.com/rhysd/actionlint), pinned to
v1.7.11 in CI. Install that version locally and put it on `PATH`, for example with
a recent Go toolchain:

```sh
go install github.com/rhysd/actionlint/cmd/actionlint@v1.7.11
```

`check-workflows.sh` checks Actions syntax, expressions, matrix references and the
shell in each `run:` block. It uses the shellcheck pinned in the uv dev group
(`.venv/bin/shellcheck`), so run it after `uv sync --all-groups --locked`. The
pyflakes integration stays disabled. The repository's shell syntax gate runs
separately. `./scripts/check.sh` and the quality CI job run this workflow check.

## Check modes

`./scripts/check.sh` takes one mode (POSIX sh; an unknown mode exits 2):

- `--fast`: writer gate, Ruff plus pytest without browser tests (`make fast`).
- `--quick`: shell syntax, cache-only environment check, locked `uv sync`, workflow
  lint, Ruff check and format, `node --check` and `node --test` for web and extension
  JavaScript. Needs no media tools, Chromium or Docker; CI runs it right after the
  tool setup so lint failures stop the job early.
- `--integration [pytest args]`: environment probes, pytest, `docker compose config --quiet`.
- `--native-extension [pytest args]`: one disposable Xvfb run (720 s timeout) of the
  given native extension tests, as the CI native lane runs them.
- no argument: `--quick` then `--integration`, the full local gate (`make check`).

## Environment preflight

Before a full test run, use the existing Python environment:

```sh
.venv/bin/python scripts/check-environment.py
```

The bounded child processes check the effective uv cache, loopback sockets and
async `FileResponse` I/O. JSON output distinguishes a test-environment blocker
from a passing preflight. A deadline failure does not establish a code regression.
Record the failing probe, command and result in the task handoff. Check its cause
before retrying the suite; permission changes require the normal authorization.

If the default uv cache is read-only, select a writable cache explicitly:

```sh
UV_CACHE_DIR=/tmp/asr-uv-cache .venv/bin/python scripts/check-environment.py
```

`check.sh --quick` checks cache access before dependency synchronization and
`--integration` runs the remaining probes before pytest. Probes are isolated from
application state and live models; they do not change sandbox permissions or
application configuration.

## AGY adapter contract

`AgyCliAdapter` in `src/asr_studio/antigravity.py` runs the official `agy` CLI headless.
Run its fake-executable contract tests after changing the adapter, its argv, the settings
override or the login flow:

```sh
.venv/bin/python -m pytest -q tests/test_agy_cli_adapter.py tests/test_antigravity_provider.py
```

They run offline against a fake `agy` and send no prompt to a real account. Keep the fake
to behavior pinned by a source fact or by the qualification evidence in
[AGY qualification](agy-qualification.md); do not invent output texts without marking them
unverified. Bumping `AGY_VERSION` and the checksums in `Dockerfile` needs a new qualification
run, not only these tests.

Source facts the fake cannot test:

- `agy -p <prompt> --output-format json` prints one JSON object with `status`, `response`,
  `usage` and, on failure, `error`/`finished_reason`. Classify failures only from the
  error fields, never from `response` (model text).
- Model IDs encode the thinking effort (`-low`..`-xhigh`), so the adapter passes no
  `--effort` and `thinking_level` does not reach `agy`.
- `agy logout` is not used. Disconnect removes only local state and never claims remote
  revocation.

The CI-equivalent full suite is
`ASR_RUN_BROWSER_TESTS=1 ASR_REQUIRE_MEDIA_TOOLS=1 .venv/bin/python -m pytest -q`;
read-only review runs add `PYTHONDONTWRITEBYTECODE=1` and `-p no:cacheprovider`.

## Notes browser checks

When changing Notes sharing, saved-history navigation or meeting-list loading,
run the existing browser scenarios for those paths before starting the full suite.
Use the candidate worktree and run the environment preflight first.

```sh
PYTHONPATH="$PWD/src" ASR_RUN_BROWSER_TESTS=1 .venv/bin/python -m pytest -q \
  tests/test_browser_notes.py::test_fixed_share_survives_the_delayed_meeting_list \
  tests/test_browser_notes.py::test_fixed_history_reconciles_latest_on_navigation
```

## Frozen full pytest run

Prepare the candidate environment with the locked dependencies. Run the full
pytest lane from its clean worktree, passing the full commit SHA and a fresh
output directory under an existing external directory.

```sh
run_dir=$(mktemp -d /tmp/asr-frozen.XXXXXX)
.venv/bin/python scripts/run-frozen-full-pytest.py "$(git rev-parse HEAD)" \
  "$run_dir/candidate"
```

The runner verifies the candidate import and clean checkout, runs preflight,
and verifies the checkout again after pytest returns. It writes logs and
atomically publishes `result.json`. Only `status: pass` with `pytest_exit: 0`
and `after_state_verified: true` confirms a passing run. Keep the checkout
unchanged during the run. If the result is absent, inspect the run and its logs
before deciding whether to retry.

## Generated evidence

The quality workflow checks additions and modifications under `docs/evidence/`
on PRs and pushes to main. Put generated logs, screenshots and rehearsal
artifacts outside Git. Keep maintained fixtures and test baselines in their
dedicated source directories. Deleting old evidence remains allowed.

## Delegated checks

- A Codex worker runs pytest and browser tests with escalation from the start, under a
  hard `timeout`. A silent hang in the sandbox is an environment blocker, not a test
  result.
- A coder makes each new guard or branch fail once (revert it, rerun its test) before
  handoff, so a test that passes with the bug present is caught before review.
- Frontend parity scenarios assert `document.activeElement` and the status line after
  each failed request as well as after success.
- A writer ends on `./scripts/check.sh --fast` (ruff and pytest without browser
  tests). The tester runs the CI-equivalent full suite once, on the candidate to
  freeze; reviewers reuse its result.
- In a worktree, confirm `.venv/bin/python -c 'import asr_studio; print(asr_studio.__file__)'`
  prints a path inside that worktree before trusting a test run.
- Numbers in any changed document (counts, measurements, WER, memory) come from a
  command or a result file on the final candidate, never retyped from a summary;
  name the source next to the figure.

## Git hooks

Enable the repository hooks once per clone with `git config core.hooksPath .githooks`.
`pre-push` runs the ruff gates.

## CI and merge

Wait for PR checks with `./scripts/wait-ci.sh <PR_NUMBER> [MINUTES]` (exit 0 pass,
1 fail, 124 still pending), not a hand-written polling loop. Resolve acceptance
criteria with `./scripts/tick-criteria.py <ISSUE> --list`, then name every open
criterion in `--tick N...` or `--not-done N "reason"`.

## Pull request cleanup

After GitHub reports a PR as merged, run `./scripts/finish-pr.sh <PR_NUMBER>`.
The script verifies remote merge and head-branch cleanup, updates the local base,
and deletes the local source branch only when safe. It does not merge a PR. It warns
about recent failed runs on the base branch; report them before claiming completion.
