# v0.4.2 — ASR Studio

Evidence: [evidence-v0.4.2.md](evidence-v0.4.2.md)

## Changes

- **Three-layer meeting processing UI ([#352](https://github.com/nguyencanhtrung/asr-studio/pull/352)):**
  - The meeting processing UI is split into three layers: status chips, an attention callout, and a details region.
  - The chip bar is the single status source, using shared vocabulary for automatic and manual runs. The "N đoạn transcript" pill is removed.
  - An attention callout appears only when the user must decide, processing is blocked, or an error needs action.
  - The "Chi tiết xử lý" toggle controls one region with a one-line status summary. Details are closed by default and never open or close on their own, and tabs no longer jump when Notes finish.
  - A closed stage-policy admission gate shows "Tạm giữ" with an explanation and a "Cách bật" link. Settings shows the gate state and the operator enable command with a copy button; there is no Enable button in the GUI.
  - The interrupted-capture callout has one primary action; "Dùng cài đặt mới nhất" appears only when settings differ.
  - "Thử lại notes" is available inside details for completed automatic Notes with a frozen source.
  - User-facing "Workflow" and "recipe" copy is replaced.

## Upgrade

- No storage schema change from `v0.4.1` (remains schema 26).
- Pull/pin `v0.4.2` or run `make update` / `./scripts/update.sh --apply`.
- Chrome extension manifest version is `0.4.2`.
- Automatic processing stays paused on upgraded installs until the operator runs the documented `stage-policy enable` command (see [Enable automatic processing](../user-guide.md#enable-automatic-processing)). Behavior of the gate itself is unchanged.

## Measurements

- Full CI suite passed on PR [#352](https://github.com/nguyencanhtrung/asr-studio/pull/352) head `f4d7392` (Pipeline run `49691507378`), including `Build container` for `linux/amd64` and `linux/arm64`.
- UI changes are covered by new reducer tests and browser tests with synthetic fixtures at 1280 and 390 px. A rendered before/after comparison was done on synthetic data.
- Local gate before merge: `make fast` 2881 passed, 1088 skipped; `make test-web` 1099 passed; 14 browser test files 385 passed (`ASR_RUN_BROWSER_TESTS=1`).
- No GPU ASR/diarization benchmarks were changed or re-run (`NOT_RUN`).

## Known follow-up

- Revalidating cached preferences while "apply current settings" is available is not included; it needs one serialized read path (see [architecture changes](../architecture-changes.md)).
- CI step "Check pinned AGY binary offline" still downloads agy 1.5.21 while the image ships 1.5.24.
- `tests/test_extension_media.py::test_bounded_media_child_dies_with_disposable_parent` can read its pid file between create and write (`int('')`). It failed once in [run 48796010136, attempt 1](https://github.com/nguyencanhtrung/asr-studio/actions/runs/48796010136/attempts/1) on PR #349 in `Repository and browser tests`. It is a rare race in the test; no issue exists yet.
