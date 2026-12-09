# v0.4.0 — ASR Studio

Evidence: [evidence-v0.4.0.md](evidence-v0.4.0.md)

## Changes

- **Antigravity uses the official CLI ([#318](https://github.com/nguyencanhtrung/asr-studio/issues/318), [#319](https://github.com/nguyencanhtrung/asr-studio/issues/319), [#322](https://github.com/nguyencanhtrung/asr-studio/pull/322), [#323](https://github.com/nguyencanhtrung/asr-studio/pull/323)):**
  - Google Antigravity Notes run on the official `agy` CLI 1.5.24 with the owner's subscription, replacing the unofficial OMP runner.
  - Effort comes from the model ID (for example `gemini-4-hydrogen-high`).
  - The `agy` call keeps the adapter's deny-all tool settings and runs in the caller's process group, so cancel stops it.
- **Sign-in from the GUI ([#324](https://github.com/nguyencanhtrung/asr-studio/issues/324) / [#325](https://github.com/nguyencanhtrung/asr-studio/pull/325), [#326](https://github.com/nguyencanhtrung/asr-studio/issues/326) / [#327](https://github.com/nguyencanhtrung/asr-studio/pull/327)):**
  - Connect opens the Google sign-in link. Open it, then paste the code or the full landing URL into the GUI.
  - A signed-out profile now shows the sign-in link. The `agy` sign-in error on stderr was not detected before.
  - Disconnect keeps the CLI sign-in.
  - Fallback: `docker compose exec -it notes-service agy`.
- **OMP removed ([#321](https://github.com/nguyencanhtrung/asr-studio/issues/321) / [#328](https://github.com/nguyencanhtrung/asr-studio/pull/328)):**
  - Existing OMP-era Antigravity connections must sign in again.
  - Legacy `provider/omp` credentials are deleted on startup. A cleanup failure does not stop the app.
- **Keyring unlock secret:**
  - `start.sh` creates `.asr-studio/agy-keyring-unlock` when it is missing. The `agy` credential store uses it.
  - `ASR_AGY_KEYRING_FILE` overrides the path. Set it as a shell variable, not only in `.env`.
- **arm64 images ([#322](https://github.com/nguyencanhtrung/asr-studio/pull/322)):**
  - The image build uses BuildKit `TARGETARCH`, so arm64 images ship the correct native binaries.
- **Agy qualification harness ([#316](https://github.com/nguyencanhtrung/asr-studio/pull/316)):** test-only subscription qualification of Notes tasks. No runtime change.

## Upgrade

- No storage schema change from `v0.3.1` (remains schema 26).
- Pull/pin `v0.4.0` or run `make update` / `./scripts/update.sh --apply`, then restart with `./scripts/start.sh` so the keyring secret exists.
- Sign in to Antigravity again: Connect, open the Google link, paste the code.
- Chrome extension manifest version is `0.4.0`.

## Measurements

- Full CI suite passed on each merged PR ([#316](https://github.com/nguyencanhtrung/asr-studio/pull/316), [#322](https://github.com/nguyencanhtrung/asr-studio/pull/322), [#323](https://github.com/nguyencanhtrung/asr-studio/pull/323), [#325](https://github.com/nguyencanhtrung/asr-studio/pull/325), [#327](https://github.com/nguyencanhtrung/asr-studio/pull/327), [#328](https://github.com/nguyencanhtrung/asr-studio/pull/328)), including `Build container` for `linux/amd64` and `linux/arm64`.
- Owner live checks on the real subscription (agy 1.5.24): [#320](https://github.com/nguyencanhtrung/asr-studio/issues/320), [#324](https://github.com/nguyencanhtrung/asr-studio/issues/324), [#326](https://github.com/nguyencanhtrung/asr-studio/issues/326). Real quota and model-access error texts were not observed; the adapter marks those mappings UNVERIFIED.
- No GPU ASR/diarization benchmarks were changed or re-run (`NOT_RUN`).
