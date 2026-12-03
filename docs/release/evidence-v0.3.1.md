# v0.3.1 release evidence

The [GitHub Release](https://github.com/nguyencanhtrung/asr-studio/releases/tag/v0.3.1) and the tag pipeline record verification for the immutable tag: source commit, registry and configuration digests, inventories and source archives.

## Candidate

| Field | Value |
| --- | --- |
| Version and tag | `0.3.1 / v0.3.1` |
| Source commit | The commit tagged `v0.3.1` |
| Preparation base | `eaaefba` (`main` after [#306](https://github.com/nguyencanhtrung/asr-studio/pull/306) and [#309](https://github.com/nguyencanhtrung/asr-studio/pull/309)) |
| Previous release | `v0.3.0` |
| Changed areas | UI and text (`#automatic-processing-panel` placement and collapsed `succeeded` disclosure, [#309](https://github.com/nguyencanhtrung/asr-studio/pull/309)), host updater (`#306`) |
| Storage schema | 26 (unchanged from `v0.3.0`) |
| Image, dependencies, native runtime | Unchanged from `v0.3.0`. Version bump touches `pyproject.toml`, `src/asr_studio/__init__.py`, and `uv.lock` (`asr-studio` entry only). |
| Decision date | 2026-12-03 |
| CI (base) | [Pipeline run 47010185702 on PR #309: success](https://github.com/nguyencanhtrung/asr-studio/actions/runs/47010185702) |

## Artifacts

| Platform | Registry digest | Configuration digest | Inventory | Source archive and SHA-256 | Publication checks |
| --- | --- | --- | --- | --- | --- |
| amd64 | See the tag pipeline | See the tag pipeline | See the tag pipeline | See the tag pipeline | See the tag pipeline |
| arm64 | See the tag pipeline | See the tag pipeline | See the tag pipeline | See the tag pipeline | See the tag pipeline |

Combined manifest digest: See the tag pipeline

## Checks and measurements

| Check | Evidence | Original result | Report or run | Scope or omission reason |
| --- | --- | --- | --- | --- |
| UI or text: web unit tests (`node --test tests/web/*.test.mjs`) | NEW | PASS (1024/1024) | PR [#309](https://github.com/nguyencanhtrung/asr-studio/pull/309) | Covers `selectProcessing().autoOpen` for `succeeded`, `skipped`, active, `error`, `notice`, and `action` states. |
| UI or text: browser scenarios with synthetic fixtures | NEW | PASS | [Run 47010185702](https://github.com/nguyencanhtrung/asr-studio/actions/runs/47010185702) | Full `Repository and browser tests` and `Native Chrome extension tests`, including `test_succeeded_automatic_processing_panel_sits_below_status_bar_and_collapses`, `test_native_stage_matrix`, and `test_browser_meeting_tabs.py`. |
| Host updater (`#306`) | NEW | PASS | [PR #306](https://github.com/nguyencanhtrung/asr-studio/pull/306) & [Run 47010185702](https://github.com/nguyencanhtrung/asr-studio/actions/runs/47010185702) | `tests/test_host_updates.py` covered in CI. |
| GPU ASR / diarization / real-provider benchmarks | NOT_RUN | UNKNOWN | none | No ASR, diarization, or Notes provider logic changed in `v0.3.1`. |
| Fresh image installation: `scripts/offline-smoke.py --mode pull` | NOT_RUN | UNKNOWN | none | Runs from the release tag after publication. |

## Benchmark configuration

No new or reused benchmark report. No performance claim is made.
