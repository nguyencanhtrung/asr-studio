# v0.3.0 release evidence

Draft. Rows marked `TODO(root)` need input before the release decision.

## Candidate

| Field | Value |
| --- | --- |
| Version and tag | `0.3.0 / v0.3.0` |
| Source commit | `TODO(root): candidate commit` |
| Preparation base | `7aab9af850de0d3a858e589b97e78ca6a7bcfbad` (origin/main) |
| Previous release | `v0.2.8` / `53c0f39878bcf175e65160cf255a579c5e80908a` (tag object `d902ece`) |
| Changed areas | UI and text, storage (schema 20 to 26), ASR and diarization model per run, Notes recipe and provider settings, Chrome extension stage policy, worker and task lifecycle (Extension stage-policy gate and fences, diarization rollback fence), fresh-install stage-policy default ([#305](https://github.com/nguyencanhtrung/asr-studio/pull/305)) |
| Storage schema | 20 in v0.2.8, 26 in v0.3.0 (forward-only) |
| Image, dependencies, native runtime | Unchanged. `git diff --stat v0.2.8 origin/main -- Dockerfile pyproject.toml uv.lock third_party` is empty. `compose.yaml` gained `ASR_DIARIZATION_ROLLBACK_FENCE` (default 0) for app and worker; it is runtime configuration, not an image input. The version bump touches `pyproject.toml` and `uv.lock` only for the project version. |
| Decision date | `TODO(root)` |
| CI (base) | [Pipeline on main 7aab9af: success](https://github.com/nguyencanhtrung/asr-studio/actions/runs/46804137670) |
| CI (candidate) | `TODO(root): candidate-commit CI run link` |
| Release decision | `TODO(root)` |

## Artifacts

| Platform | Registry digest | Configuration digest | Inventory | Source archive and SHA-256 | Publication checks |
| --- | --- | --- | --- | --- | --- |
| amd64 | `TODO(tag pipeline)` | `TODO(tag pipeline)` | `TODO(tag pipeline)` | `TODO(tag pipeline)` | `TODO(tag pipeline)` |
| arm64 | `TODO(tag pipeline)` | `TODO(tag pipeline)` | `TODO(tag pipeline)` | `TODO(tag pipeline)` | `TODO(tag pipeline)` |

Combined manifest digest: `TODO(tag pipeline)`

## Checks and measurements

| Check | Evidence | Original result | Report or run | Scope or omission reason |
| --- | --- | --- | --- | --- |
| UI or text: browser scenarios with synthetic fixtures | NEW | `TODO(root)` | `TODO(root): candidate CI run` | Required-date dialog, Settings, Transcript, Notes, extension stage controls. Candidate CI runs the browser suites. |
| Storage: integration tests and persistence smoke | NEW | `TODO(root)` | `TODO(root): candidate CI run` | Migrations v21–v26: Notes saved versions and lifecycle, transcript edit events and reviews, stage-policy gate (v25), required meeting date (v26). |
| Storage: upgrade test v0.2.8 to v0.3.0 | NEW | PASS | Local script, synthetic data, base `7aab9af` | v0.2.8 code seeds schema 20 (dated and undated meetings, transcripts, cited Notes); main opens a copy: schema 26, NULL dates filled from `created_at`, other row counts unchanged, NULL insert/update rejected, `/api/meetings` and Notes return 200, undated-era Notes read stale, v0.2.8 refuses the upgraded database. Does not exercise `update.sh --apply`. The seed has no extension sessions, so the v25 stage-policy migration of existing sessions is not exercised. #305 changes `initialize()`, so `TODO(root)`: rerun on the frozen candidate and assert the gate reads `disabled / execution_not_ready` after the schema-20 upgrade. |
| Worker and task lifecycle: long tasks under the stage-policy gate | NOT_RUN | UNKNOWN | none | Scheduling changed (gate, fences). Gate, drain and fence behaviour is covered by synthetic integration tests in CI; a long-task GPU measurement is pending user decision. |
| ASR and diarization (model per run): fixed audio sample on the affected path | NOT_RUN | UNKNOWN | none | NOT_RUN — pending user decision. |
| ASR and diarization: quality and timing measurement on GPU | NOT_RUN | UNKNOWN | none | NOT_RUN — pending user decision. |
| Notes and provider: fixed transcript samples with the affected configuration | NOT_RUN | UNKNOWN | none | NOT_RUN — pending user decision. Synthetic-provider integration tests run in CI. |
| Notes: quality, calls and latency measurement | NOT_RUN | UNKNOWN | none | NOT_RUN — pending user decision. |
| Image, dependency or native runtime | Not required | not applicable | none | No change to the image inputs; see Candidate. Per-platform inventory and source bundle still come from the tag pipeline. |
| Fresh source installation: `scripts/offline-smoke.py --mode source` | NOT_RUN | UNKNOWN | none | NOT_RUN by user decision. Would need a local Docker build with network fetches, real ASR and diarization on GPU and an authorized two-voice WAV. |
| Fresh image installation: `scripts/offline-smoke.py --mode pull` | NOT_RUN | UNKNOWN | none | Runs from the release tag after publication. |

## Benchmark configuration

No new or reused benchmark report. No performance claim is made.

## Limitations and blockers

- Native Windows ([#245](https://github.com/nguyencanhtrung/asr-studio/issues/245)) and macOS ([#246](https://github.com/nguyencanhtrung/asr-studio/issues/246)) Chrome profile acceptance remain open.
- Fresh-install Extension stage-policy default ships in [#305](https://github.com/nguyencanhtrung/asr-studio/pull/305); merge it before the candidate is frozen. An upgrade from v0.2.8 keeps the gate disabled until the operator enables it.
- NOT_RUN scope: ASR and diarization per-run model (#269, #279) and real-provider sign-in and Notes (#268) are covered only by synthetic tests; no GPU or real-provider evidence for this release unless run before the decision. Long-task scheduling under the gate is covered only by synthetic integration tests. Fresh source installation is NOT_RUN by user decision; fresh image installation runs after publication.
- Schema 26 is forward-only. A v0.2.8 binary refuses the migrated database. Rollback needs the cold backup.
- Sidebar launchers and theme options ship in [#303](https://github.com/nguyencanhtrung/asr-studio/pull/303); merge it before the candidate is frozen.

Synthetic provider checks: `TODO(root)` (scope: no real provider authentication or inference)
Real provider authentication and inference: NOT_RUN — pending user decision
Fresh source installation: NOT_RUN — user decision
Fresh image installation: NOT_RUN until the tag pipeline publishes the image
