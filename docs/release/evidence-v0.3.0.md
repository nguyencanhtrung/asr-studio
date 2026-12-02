# v0.3.0 release evidence

The [GitHub Release](https://github.com/nguyencanhtrung/asr-studio/releases/tag/v0.3.0) and the tag pipeline record verification for the immutable tag: source commit, registry and configuration digests, inventories and source archives.

## Candidate

| Field | Value |
| --- | --- |
| Version and tag | `0.3.0 / v0.3.0` |
| Source commit | The commit tagged `v0.3.0` |
| Preparation base | `908f2da99813b67e76335bac6e7585554babd5e4` (main with #303 and #305) |
| Previous release | `v0.2.8` / `53c0f39878bcf175e65160cf255a579c5e80908a` (tag object `d902ece`) |
| Changed areas | UI and text, storage (schema 20 to 26), ASR and diarization model per run, Notes recipe and provider settings, Chrome extension stage policy, worker and task lifecycle (Extension stage-policy gate and fences, diarization rollback fence), fresh-install stage-policy default ([#305](https://github.com/nguyencanhtrung/asr-studio/pull/305)) |
| Storage schema | 20 in v0.2.8, 26 in v0.3.0 (forward-only) |
| Image, dependencies, native runtime | Unchanged. `git diff --stat v0.2.8 origin/main -- Dockerfile pyproject.toml uv.lock third_party` is empty. `compose.yaml` gained `ASR_DIARIZATION_ROLLBACK_FENCE` (default 0) for app and worker; it is runtime configuration, not an image input. The version bump touches `pyproject.toml` and `uv.lock` only for the project version. |
| Decision date | 2026-12-02 |
| CI (base) | [Pipeline on main 94a2929: success](https://github.com/nguyencanhtrung/asr-studio/actions/runs/46870029110) (#303); [#305 checks](https://github.com/nguyencanhtrung/asr-studio/pull/305/checks) |
| CI (candidate) | [#304 checks](https://github.com/nguyencanhtrung/asr-studio/pull/304/checks) |
| Release decision | Released on maintainer authorization with the `NOT_RUN` rows below open. They were listed to the maintainer as not run before the authorization. |

## Artifacts

| Platform | Registry digest | Configuration digest | Inventory | Source archive and SHA-256 | Publication checks |
| --- | --- | --- | --- | --- | --- |
| amd64 | See the tag pipeline | See the tag pipeline | See the tag pipeline | See the tag pipeline | See the tag pipeline |
| arm64 | See the tag pipeline | See the tag pipeline | See the tag pipeline | See the tag pipeline | See the tag pipeline |

Combined manifest digest: See the tag pipeline

## Checks and measurements

| Check | Evidence | Original result | Report or run | Scope or omission reason |
| --- | --- | --- | --- | --- |
| UI or text: browser scenarios with synthetic fixtures | NEW | PASS required to merge | [#304 checks](https://github.com/nguyencanhtrung/asr-studio/pull/304/checks) | Required-date dialog, Settings, Transcript, Notes, extension stage controls. Candidate CI runs the browser suites. |
| Storage: integration tests and persistence smoke | NEW | PASS required to merge | [#304 checks](https://github.com/nguyencanhtrung/asr-studio/pull/304/checks) | Migrations v21–v26: Notes saved versions and lifecycle, transcript edit events and reviews, stage-policy gate (v25), required meeting date (v26). |
| Storage: upgrade test v0.2.8 to v0.3.0 | NEW | PASS | Local script, synthetic data, source `a2057ed` | v0.2.8 code seeds schema 20 (dated and undated meetings, transcripts, cited Notes); the candidate opens a copy: schema 26, stage-policy gate `disabled / execution_not_ready`, NULL dates filled from `created_at`, other row counts unchanged, NULL insert/update rejected, `/api/meetings` and Notes return 200, undated-era Notes read stale, v0.2.8 refuses the upgraded database. Does not exercise `update.sh --apply`. The seed has no extension sessions, so the v25 stage-policy migration of existing sessions is not exercised. Later commits on the release branch change documentation only. |
| Worker and task lifecycle: long tasks under the stage-policy gate | NOT_RUN | UNKNOWN | none | Scheduling changed (gate, fences). Gate, drain and fence behaviour is covered by synthetic integration tests in CI; no long-task GPU measurement was run. |
| ASR and diarization (model per run): fixed audio sample on the affected path | NOT_RUN | UNKNOWN | none | Not run before release. Covered by synthetic tests only. |
| ASR and diarization: quality and timing measurement on GPU | NOT_RUN | UNKNOWN | none | Not run before release. Covered by synthetic tests only. |
| Notes and provider: fixed transcript samples with the affected configuration | NOT_RUN | UNKNOWN | none | Not run before release. Synthetic-provider integration tests run in CI. |
| Notes: quality, calls and latency measurement | NOT_RUN | UNKNOWN | none | Not run before release. Covered by synthetic tests only. |
| Image, dependency or native runtime | Not required | not applicable | none | No change to the image inputs; see Candidate. Per-platform inventory and source bundle still come from the tag pipeline. |
| Fresh source installation: `scripts/offline-smoke.py --mode source` | NOT_RUN | UNKNOWN | none | NOT_RUN by user decision. Would need a local Docker build with network fetches, real ASR and diarization on GPU and an authorized two-voice WAV. |
| Fresh image installation: `scripts/offline-smoke.py --mode pull` | NOT_RUN | UNKNOWN | none | Runs from the release tag after publication. |

## Benchmark configuration

No new or reused benchmark report. No performance claim is made.

## Limitations and blockers

- Native Windows ([#245](https://github.com/nguyencanhtrung/asr-studio/issues/245)) and macOS ([#246](https://github.com/nguyencanhtrung/asr-studio/issues/246)) Chrome profile acceptance remain open.
- Fresh-install Extension stage-policy default ships in [#305](https://github.com/nguyencanhtrung/asr-studio/pull/305). An upgrade from v0.2.8 keeps the gate disabled until the operator enables it.
- NOT_RUN scope: ASR and diarization per-run model (#269, #279) and real-provider sign-in and Notes (#268) are covered only by synthetic tests; no GPU or real-provider evidence exists for this release. Long-task scheduling under the gate is covered only by synthetic integration tests. Fresh source installation is NOT_RUN by user decision; fresh image installation runs after publication.
- Schema 26 is forward-only. A v0.2.8 binary refuses the migrated database. Rollback needs the cold backup.
- Sidebar launchers and theme options ship in [#303](https://github.com/nguyencanhtrung/asr-studio/pull/303).

Synthetic provider checks: CI integration and browser suites (scope: no real provider authentication or inference)
Real provider authentication and inference: NOT_RUN before release
Fresh source installation: NOT_RUN — user decision
Fresh image installation: NOT_RUN until the tag pipeline publishes the image
