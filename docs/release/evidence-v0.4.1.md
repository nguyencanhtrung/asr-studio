# v0.4.1 release evidence

The [GitHub Release](https://github.com/nguyencanhtrung/asr-studio/releases/tag/v0.4.1) and the tag pipeline record verification for the immutable tag: source commit, registry and configuration digests, inventories and source archives.

## Candidate

| Field | Value |
| --- | --- |
| Version and tag | `0.4.1 / v0.4.1` |
| Source commit | The commit tagged `v0.4.1` |
| Preparation base | `2bb514a` (`main` after [#349](https://github.com/nguyencanhtrung/asr-studio/pull/349)) |
| Previous release | `v0.4.0` |
| Changed areas | UI and text (workspace details, transcript model label, Notes version label, stable meeting status row), image and dependency runtime (`system-runtime` stage upgrades Ubuntu packages), release scripts and CI (`check.sh` modes, source download retries, source probe), documentation (llmyard replaces the Studio hub bridge) |
| Storage schema | 26 (unchanged from `v0.4.0`) |
| Version bump | `pyproject.toml`, `src/asr_studio/__init__.py`, `uv.lock` (`asr-studio` entry), `extensions/chrome/manifest.json`, pinned versions in release tests |
| Decision date | 2026-12-11 |
| CI (last PR head) | [Pipeline run 48812671566 on PR #349: success](https://github.com/nguyencanhtrung/asr-studio/actions/runs/48812671566) |

## Artifacts

| Platform | Registry digest | Configuration digest | Inventory | Source archive and SHA-256 | Publication checks |
| --- | --- | --- | --- | --- | --- |
| amd64 | See the tag pipeline | See the tag pipeline | See the tag pipeline | See the tag pipeline | See the tag pipeline |
| arm64 | See the tag pipeline | See the tag pipeline | See the tag pipeline | See the tag pipeline | See the tag pipeline |

Combined manifest digest: See the tag pipeline

## Checks and measurements

| Check | Evidence | Original result | Report or run | Scope or omission reason |
| --- | --- | --- | --- | --- |
| CI per merged PR (`Repository and browser tests`, `Native Chrome extension tests`, `Quality and browser tests`, `Build container` amd64 and arm64, `Check linked issue criteria`) | NEW | PASS | [#334](https://github.com/nguyencanhtrung/asr-studio/pull/334): [run 48439513243](https://github.com/nguyencanhtrung/asr-studio/actions/runs/48439513243); [#336](https://github.com/nguyencanhtrung/asr-studio/pull/336): [run 48456584159](https://github.com/nguyencanhtrung/asr-studio/actions/runs/48456584159); [#338](https://github.com/nguyencanhtrung/asr-studio/pull/338): [run 48563189465](https://github.com/nguyencanhtrung/asr-studio/actions/runs/48563189465); [#342](https://github.com/nguyencanhtrung/asr-studio/pull/342): [run 48600418750](https://github.com/nguyencanhtrung/asr-studio/actions/runs/48600418750); [#345](https://github.com/nguyencanhtrung/asr-studio/pull/345): [run 48639144212](https://github.com/nguyencanhtrung/asr-studio/actions/runs/48639144212); [#341](https://github.com/nguyencanhtrung/asr-studio/pull/341): [run 48596560370 on `78ac2dc`](https://github.com/nguyencanhtrung/asr-studio/actions/runs/48596560370); [#349](https://github.com/nguyencanhtrung/asr-studio/pull/349): [run 48812671566](https://github.com/nguyencanhtrung/asr-studio/actions/runs/48812671566) | Publication jobs skipped on pull requests by design. |
| UI: workspace details, transcript model label, compact Notes versions | NEW | PASS | [PR #345](https://github.com/nguyencanhtrung/asr-studio/pull/345) | New browser tests (`tests/test_browser_workspace_detail_layout.py`) and unit tests ran in the PR CI. They cover 1366 and 390 px, light and dark, `vi` and `en`, with synthetic fixtures. |
| CI push on main `0ee97f8` | NEW | FAIL | [attempt 1](https://github.com/nguyencanhtrung/asr-studio/actions/runs/48648643128/attempts/1), [attempt 2](https://github.com/nguyencanhtrung/asr-studio/actions/runs/48648643128/attempts/2) | `Repository and browser tests` and `Quality and browser tests` failed on both attempts: `test_complete_pending_retry_survives_choice_reload_between_pointer_events` timed out after 2000 ms. Root cause: a layout shift in the meeting status row, fixed by [#348](https://github.com/nguyencanhtrung/asr-studio/issues/348) / [PR #349](https://github.com/nguyencanhtrung/asr-studio/pull/349). The failure stays recorded here. |
| CI push on main `2bb514a` (after the fix) | NEW | PASS | [run 48822321967](https://github.com/nguyencanhtrung/asr-studio/actions/runs/48822321967) | All jobs passed, including `Repository and browser tests` and `Quality and browser tests`. |
| UI: stable meeting status row | NEW | PASS | [PR #349](https://github.com/nguyencanhtrung/asr-studio/pull/349) | Parametrized layout test (390, 700, 820, 1024, 1280, 1440 px, vi and en) and the citation dock test, which now waits for the row reveal. Tradeoff: the settled header is about 32 px taller at wide widths. |
| Image and dependency runtime: Ubuntu upgrade and kept-back guard | NEW | PASS | [PR #336](https://github.com/nguyencanhtrung/asr-studio/pull/336), [PR #338](https://github.com/nguyencanhtrung/asr-studio/pull/338) | `Build container` passed for amd64 and arm64 in the PR CI. Image package versions change; each platform has its own inventory. |
| Local gate (`make fast`, `make lint`, `make test-web`, `scripts/check-release.py v0.4.1`) | NEW | PASS | none | Run on the rebased release candidate: `make fast` 2881 passed, 1083 skipped (browser tests); `make lint` clean; `make test-web` 1096/1096; `scripts/check-release.py v0.4.1` passed. Native extension tests: the CI job `Native Chrome extension tests` passed on each merged PR; locally, `pytest` under `xvfb-run` without the 720 s `check.sh` wrapper gave 78 passed (before the rebase onto `2bb514a`). |
| GPU ASR / diarization benchmarks | NOT_RUN | UNKNOWN | none | No ASR or diarization logic changed in `v0.4.1`. |
| Fresh image installation: `scripts/offline-smoke.py --mode pull` | NOT_RUN | UNKNOWN | none | Runs from the release tag after publication. |

## Benchmark configuration

No new or reused benchmark report. No performance claim is made.

## Known follow-up

- CI step "Check pinned AGY binary offline" still downloads agy 1.5.21 while the image ships 1.5.24.
- `tests/test_extension_media.py::test_bounded_media_child_dies_with_disposable_parent` can read its pid file between create and write (`int('')`). It failed once in [run 48796010136, attempt 1](https://github.com/nguyencanhtrung/asr-studio/actions/runs/48796010136/attempts/1) on PR #349 in `Repository and browser tests`. It is a rare race in the test; no issue exists yet.
