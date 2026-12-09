# v0.4.0 release evidence

The [GitHub Release](https://github.com/nguyencanhtrung/asr-studio/releases/tag/v0.4.0) and the tag pipeline record verification for the immutable tag: source commit, registry and configuration digests, inventories and source archives.

## Candidate

| Field | Value |
| --- | --- |
| Version and tag | `0.4.0 / v0.4.0` |
| Source commit | The commit tagged `v0.4.0` |
| Preparation base | `0be2bc4` (`main` after [#332](https://github.com/nguyencanhtrung/asr-studio/pull/332)) |
| Previous release | `v0.3.1` |
| Changed areas | Notes provider (Antigravity moves from OMP to the `agy` CLI, GUI sign-in), image and native runtime (`agy` CLI, keyring unlock secret, image stages use BuildKit `TARGETARCH`), UI and text (sign-in screen), startup script (`start.sh`) |
| Storage schema | 26 (unchanged from `v0.3.1`) |
| Version bump | `pyproject.toml`, `src/asr_studio/__init__.py`, `uv.lock` (`asr-studio` entry), `extensions/chrome/manifest.json`, pinned versions in release tests |
| Decision date | 2026-12-09 |
| CI (base) | [Pipeline run 48283579929 on PR #328: success](https://github.com/nguyencanhtrung/asr-studio/actions/runs/48283579929) |

## Artifacts

| Platform | Registry digest | Configuration digest | Inventory | Source archive and SHA-256 | Publication checks |
| --- | --- | --- | --- | --- | --- |
| amd64 | See the tag pipeline | See the tag pipeline | See the tag pipeline | See the tag pipeline | See the tag pipeline |
| arm64 | See the tag pipeline | See the tag pipeline | See the tag pipeline | See the tag pipeline | See the tag pipeline |

Combined manifest digest: See the tag pipeline

## Checks and measurements

| Check | Evidence | Original result | Report or run | Scope or omission reason |
| --- | --- | --- | --- | --- |
| CI per merged PR (`Repository and browser tests`, `Native Chrome extension tests`, `Quality and browser tests`, `Build container` amd64 and arm64, `Check linked issue criteria`) | NEW | PASS | PRs [#316](https://github.com/nguyencanhtrung/asr-studio/pull/316), [#322](https://github.com/nguyencanhtrung/asr-studio/pull/322), [#323](https://github.com/nguyencanhtrung/asr-studio/pull/323), [#325](https://github.com/nguyencanhtrung/asr-studio/pull/325), [#327](https://github.com/nguyencanhtrung/asr-studio/pull/327), [#328](https://github.com/nguyencanhtrung/asr-studio/pull/328), [#332](https://github.com/nguyencanhtrung/asr-studio/pull/332); latest [Pipeline run 48352620523 on `dba7a1e` (PR #332): success](https://github.com/nguyencanhtrung/asr-studio/actions/runs/48352620523) | Publication jobs skipped on pull requests by design. |
| Notes provider: live Notes on the owner subscription (`gemini-4-hydrogen-high`, agy 1.5.24) | NEW | PASS | [#320](https://github.com/nguyencanhtrung/asr-studio/issues/320) | Notes generated from the UI; deny-rule canary not read (`DENIED`); no helper processes left; prompt starting with `-` accepted. |
| Notes provider: unattended token refresh | NEW | PASS | [#320](https://github.com/nguyencanhtrung/asr-studio/issues/320) | About 20 h idle (2026-12-08 to 2026-12-09), below the 24 h target in #320, then `agy -p` returned `SUCCESS` without re-login. |
| Sign-in from the GUI | NEW | PASS | [#324](https://github.com/nguyencanhtrung/asr-studio/issues/324) | Signed-out profile, Connect, Google link, pasted code, Notes generated without restarting notes-service. |
| Signed-out Connect shows the sign-in link (stderr fix) | NEW | PASS | [#326](https://github.com/nguyencanhtrung/asr-studio/issues/326) | Owner check on `main` `d10ce62`. |
| Real quota or model-access error text | NOT_RUN | UNKNOWN | [#320](https://github.com/nguyencanhtrung/asr-studio/issues/320) | Not observed. The adapter keeps those mappings UNVERIFIED. |
| Image and native runtime: arm64 | NEW | PASS | [PR #322](https://github.com/nguyencanhtrung/asr-studio/pull/322) | The arm64 lane runs on a native `ubuntu-24.04-arm` runner and `scripts/container-smoke.sh` runs `agy --version` (1.5.24) there. CI log showed `case "amd64"` on that lane before the fix. |
| Legacy OMP cleanup | NEW | PASS | [#321](https://github.com/nguyencanhtrung/asr-studio/issues/321) | Live on `6e0ef2c`: `provider/omp` gone after startup, `omp` not found, `agy models` still lists models, services healthy. |
| Upgrade from an OMP-connected v0.3.1 store | NOT_RUN | UNKNOWN | none | Not exercised end to end. |
| Local gate (`make fast`, `make lint`, `make test-web`, `make test-extension`) | NEW | PASS | none | Run on the rebased release head `4c685f2`: `make fast` 2872 passed, 1049 skipped (browser tests); `make lint` clean; `make test-web` 1093/1093; `make test-extension` 78 passed. |
| GPU ASR / diarization benchmarks | NOT_RUN | UNKNOWN | none | No ASR or diarization logic changed in `v0.4.0`. |
| Fresh image installation: `scripts/offline-smoke.py --mode pull` | NOT_RUN | UNKNOWN | none | Runs from the release tag after publication. |

## Benchmark configuration

No new or reused benchmark report. No performance claim is made.

## Known follow-up

- CI step "Check pinned AGY binary offline" still downloads agy 1.5.21 while the image ships 1.5.24.
