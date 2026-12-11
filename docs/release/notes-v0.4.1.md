# v0.4.1 — ASR Studio

Evidence: [evidence-v0.4.1.md](evidence-v0.4.1.md)

## Changes

- **Status row stays put ([#348](https://github.com/nguyencanhtrung/asr-studio/issues/348) / [#349](https://github.com/nguyencanhtrung/asr-studio/pull/349)):**
  - The meeting status row keeps its height while the Notes status resolves. The transcript count pills sit on their own row at 681 px and wider, and the Notes chip reserves the width of its widest label.
  - The Start button no longer jumps about 32 px under the pointer during load.
  - Tradeoff: the settled header is about 32 px taller at wide widths.
- **Workspace details ([#344](https://github.com/nguyencanhtrung/asr-studio/issues/344) / [#345](https://github.com/nguyencanhtrung/asr-studio/pull/345)):**
  - The transcript shows the model and backend recorded for the selected transcript. Missing facts show as unknown.
  - The label reads "Model đã chạy" when a transcript is selected and "Model mặc định của worker" when none is.
  - The meeting-level processing disclosure is available on every tab. It holds the automatic-processing panel and the Notes task details.
  - ASR controls and run metadata form one aligned group. The group stacks below 680 px.
  - Notes versions use the compact label "Bản {n}" ("Version {n}"). The full provenance is in the option tooltip.
- **CI check modes ([#339](https://github.com/nguyencanhtrung/asr-studio/issues/339) / [#342](https://github.com/nguyencanhtrung/asr-studio/pull/342)):**
  - `scripts/check.sh` gains `--quick`, `--integration` and `--native-extension` modes next to `--fast`. The no-argument run keeps the previous coverage.
  - Lint, format and JavaScript errors fail the repository job before media tools and Chromium are installed.
- **Release source collection ([#333](https://github.com/nguyencanhtrung/asr-studio/issues/333) / [#334](https://github.com/nguyencanhtrung/asr-studio/pull/334), [#335](https://github.com/nguyencanhtrung/asr-studio/issues/335) / [#336](https://github.com/nguyencanhtrung/asr-studio/pull/336), [#337](https://github.com/nguyencanhtrung/asr-studio/issues/337) / [#338](https://github.com/nguyencanhtrung/asr-studio/pull/338)):**
  - Source downloads retry with backoff inside a fixed time budget. Truncated reads and checksum mismatches also retry.
  - The image has a `system-runtime` stage that upgrades Ubuntu packages, including phased updates. The build fails when a package stays kept back. Release sources then come from the archive.
  - The source probe workflow collects sources from that stage. Its trigger, stage match and kept-back guard are tighter.
- **Repository instructions ([#340](https://github.com/nguyencanhtrung/asr-studio/issues/340) / [#341](https://github.com/nguyencanhtrung/asr-studio/pull/341)):** the Studio hub bridge is dropped in favour of llmyard. No runtime change.

## Upgrade

- No storage schema change from `v0.4.0` (remains schema 26).
- Pull/pin `v0.4.1` or run `make update` / `./scripts/update.sh --apply`.
- Image packages change because of the Ubuntu upgrade. Each platform image has its own inventory and source archive.
- Chrome extension manifest version is `0.4.1`.

## Measurements

- Full CI suite passed on each merged PR ([#334](https://github.com/nguyencanhtrung/asr-studio/pull/334), [#336](https://github.com/nguyencanhtrung/asr-studio/pull/336), [#338](https://github.com/nguyencanhtrung/asr-studio/pull/338), [#341](https://github.com/nguyencanhtrung/asr-studio/pull/341), [#342](https://github.com/nguyencanhtrung/asr-studio/pull/342), [#345](https://github.com/nguyencanhtrung/asr-studio/pull/345), [#349](https://github.com/nguyencanhtrung/asr-studio/pull/349)), including `Build container` for `linux/amd64` and `linux/arm64`.
- The UI changes are covered by browser tests added in [#345](https://github.com/nguyencanhtrung/asr-studio/pull/345) and [#349](https://github.com/nguyencanhtrung/asr-studio/pull/349) (layout test at 390, 700, 820, 1024, 1280 and 1440 px in vi and en).
- No GPU ASR/diarization benchmarks were changed or re-run (`NOT_RUN`).

## Known follow-up

- CI step "Check pinned AGY binary offline" still downloads agy 1.5.21 while the image ships 1.5.24.
