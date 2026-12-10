# Project instructions

## Code review

When reviewing code, apply `CODING_STANDARDS.md`.

## GitHub issue tracker

This repository uses GitHub Issues for specifications and implementation tickets.

Before a skill publishes or triages an issue, read both of these project files:

- `docs/agents/issue-tracker.md`
- `docs/agents/triage-labels.md`

Treat `needs-triage`, `needs-info`, `ready-for-agent`, `ready-for-human`, and `wontfix` as canonical triage roles. Resolve each role through the project mapping before applying a GitHub label.

These tracker and triage conventions apply only to this repository and override broader defaults for the same workflow.

## Acceptance criteria before merge

Do not merge a pull request until every acceptance-criteria checkbox in each linked issue has been resolved. Resolve them with `./scripts/tick-criteria.py <ISSUE>` before you merge:

- Tick each criterion that the PR satisfies (`- [x]`) and verify it first.
- Leave each criterion that is not met unticked (`- [ ]`). On that line, append `— Not done: <reason>` with the specific blocker, and add the follow-up issue number when one exists.

An issue with any criterion that is neither ticked nor explained blocks the merge. The required check `Check linked issue criteria` (`.github/workflows/acceptance-criteria.yml`) enforces this. Editing a linked issue re-runs the check on each open PR that closes it. The PR body must link the issue with `Closes #N`. Report the unticked criteria to the user when you report the merge.

## Pull request cleanup

After a pull request has merged, run `./scripts/finish-pr.sh <PR_NUMBER>` to verify the merge and remote cleanup, fast-forward the local base, and safely delete the local source branch. The script stops if commits remain unmerged; resolve the reported blocker before reporting cleanup complete.

## Development checks

Before changing a workflow, the AGY adapter, or running tests in a restricted environment, read `docs/agents/development.md` for related contract tests, workflow linting and environment preflight.

## Makefile shortcuts

Prefer `make` targets over invoking scripts directly or searching for commands:

- `make help` — list all targets
- `make venv` — create or update `.venv` from `uv.lock` (including dev groups)
- `make browsers` — install Playwright Chromium for browser tests
- `make env` — run environment preflight (`uv` cache, loopback sockets, async file I/O)
- `make start` — start the Docker Compose app (`ARGS="--source"`, `"--pull"`, or `"--offline"`)
- `make update` — check or apply host updates (`ARGS="--check"`, `"--apply"`, or `"--scheduled"`; defaults to `--apply`)
- `make key` — print the access link and QR (`ARGS="--origin https://<configured GUI origin>"`)
- `make fast` — writer gate (`ruff` + `pytest` without browser tests)
- `make check` — full local CI-equivalent gate
- `make lint` / `make format` — run or apply `ruff` lint and format
- `make test` — `pytest` without real-browser tests (`ARGS="..."`)
- `make test-browser` / `make test-ci` — `pytest` with browser tests (and media tools for `test-ci`)
- `make test-web` / `make test-extension` — Node tests (web + Chrome extension) or native extension tests under Xvfb
- `make workflows` — lint GitHub workflows (`actionlint` + `shellcheck`)
- `make wait-ci PR=<number>` — wait for PR checks
- `make finish-pr PR=<number>` — post-merge cleanup

<!-- studio-hub:start -->
## Studio hub: asr-studio

If `HUB.md` exists in this repository root, read and follow it before project work; otherwise continue with this repository's own instructions.
Keep this repository's applicable instructions above shared hub defaults.
<!-- studio-hub:end -->

<!-- llmyard:start -->
Run `llmyard resume --path .` at session start, after context compaction, and after creating or switching a branch or worktree (if missing, run `git status` and `git log -5` and report that `llmyard` is unavailable). Obey its `## Must` lines, read the full `rule_files` before tasks they govern, and update its `handoff` file after the plan is agreed, after each commit, after each user correction, and before risky or long steps. This repository's own instructions take precedence.
<!-- llmyard:end -->
