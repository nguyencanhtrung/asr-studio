# v0.4.2 release evidence

The [GitHub Release](https://github.com/nguyencanhtrung/asr-studio/releases/tag/v0.4.2) and the tag pipeline record verification for the immutable tag: source commit, registry and configuration digests, inventories and source archives.

## Candidate

| Field | Value |
| --- | --- |
| Version and tag | `0.4.2 / v0.4.2` |
| Source commit | The commit tagged `v0.4.2` |
| Preparation base | `6e6f2e9` (`main` after [#352](https://github.com/nguyencanhtrung/asr-studio/pull/352)) |
| Previous release | `v0.4.1` |
| Changed areas | UI and text only (PR #352: three-layer meeting processing UI; no backend, ASR, notes, dependency, or image change beyond the version bump) |
| Storage schema | 26 (unchanged from `v0.4.1`) |
| Version bump | `pyproject.toml`, `src/asr_studio/__init__.py`, `uv.lock` (`asr-studio` entry), `extensions/chrome/manifest.json`, pinned versions in release tests |
| Decision date | 2026-12-16 |
| CI (last PR head) | [Pipeline run 49691507378 on PR #352 (`f4d7392`): success](https://github.com/nguyencanhtrung/asr-studio/actions/runs/49691507378) |

## Artifacts

| Platform | Registry digest | Configuration digest | Inventory | Source archive and SHA-256 | Publication checks |
| --- | --- | --- | --- | --- | --- |
| amd64 | See the tag pipeline | See the tag pipeline | See the tag pipeline | See the tag pipeline | See the tag pipeline |
| arm64 | See the tag pipeline | See the tag pipeline | See the tag pipeline | See the tag pipeline | See the tag pipeline |

Combined manifest digest: See the tag pipeline

## Checks and measurements

| Check | Evidence | Original result | Report or run | Scope or omission reason |
| --- | --- | --- | --- | --- |
| CI on PR #352 head `f4d7392` (`Repository and browser tests`, `Native Chrome extension tests`, `Quality and browser tests`, `Build container` amd64 and arm64, `Check linked issue criteria`) | NEW | PASS | [#352](https://github.com/nguyencanhtrung/asr-studio/pull/352): [run 49691507378](https://github.com/nguyencanhtrung/asr-studio/actions/runs/49691507378) | Publication jobs skipped on pull requests by design. |
| UI: three-layer meeting processing UI | NEW | PASS | [PR #352](https://github.com/nguyencanhtrung/asr-studio/pull/352) | New reducer tests and browser tests with synthetic fixtures at 1280 and 390 px. Rendered before/after comparison done on synthetic data. |
| Local gate before merge (`make fast`, `make test-web`, browser tests) | NEW | PASS | none | `make fast` 2881 passed, 1088 skipped; `make test-web` 1099 passed; 14 browser test files 385 passed (`ASR_RUN_BROWSER_TESTS=1`). |
| CI push on main `6e6f2e9` | NEW | PASS | [run 49728872865](https://github.com/nguyencanhtrung/asr-studio/actions/runs/49728872865) | Pipeline on the merge commit of PR #352 completed successfully. |
| GPU ASR / diarization benchmarks | NOT_RUN | UNKNOWN | none | No ASR or diarization logic changed in `v0.4.2`. |
| Fresh image installation: `scripts/offline-smoke.py --mode pull` | NOT_RUN | UNKNOWN | none | Runs from the release tag after publication. |

## Benchmark configuration

No new or reused benchmark report. No performance claim is made.

## Known follow-up

- Revalidating cached preferences while "apply current settings" is available is not included; it needs one serialized read path (see [architecture changes](../architecture-changes.md)).
- CI step "Check pinned AGY binary offline" still downloads agy 1.5.21 while the image ships 1.5.24.
- `tests/test_extension_media.py::test_bounded_media_child_dies_with_disposable_parent` can read its pid file between create and write (`int('')`). It failed once in [run 48796010136, attempt 1](https://github.com/nguyencanhtrung/asr-studio/actions/runs/48796010136/attempts/1) on PR #349 in `Repository and browser tests`. It is a rare race in the test; no issue exists yet.
