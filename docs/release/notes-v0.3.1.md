# v0.3.1 — ASR Studio

Evidence: [evidence-v0.3.1.md](evidence-v0.3.1.md)

## Changes

- **UX v2 handoff alignment for Automatic processing panel ([#307](https://github.com/nguyencanhtrung/asr-studio/issues/307) / [#309](https://github.com/nguyencanhtrung/asr-studio/pull/309)):**
  - Moved `#automatic-processing-panel` below `.meeting-status-bar` in `src/asr_studio/web/shell.html` (with updated spacing in `src/asr_studio/web/shell.css`) so `.meeting-status-bar` sits directly under `.meeting-metadata`.
  - Added `autoOpen` in `selectProcessing` (`src/asr_studio/web/processing-core.js`): completed workflows (`workflow.state === "succeeded"`) with no `skipped` steps, active `action`, `error`, or `notice` now start collapsed by default.
  - Workflows in `waiting`, `running`, `needs_attention`, or `canceled` states—or `succeeded` workflows with a `skipped` stage, active `action`, `error`, or `notice`—remain open automatically.
  - Wired `#processing-details-toggle` (`Chi tiết xử lý` / `Processing details`) in `src/asr_studio/web/history.js` to toggle collapsed completed automatic-processing workflows open/closed while keeping `aria-expanded` in sync and preserving user toggle state across polls on the same meeting.
- **Host updater (`#306`):**
  - Inspect running container version during host updates and expose `make update` ([#306](https://github.com/nguyencanhtrung/asr-studio/pull/306)).
- **Chrome extension pairing timestamp fix (`6654980`):**
  - Updated `ISO_DATE_TIME` in `extensions/chrome/protocol.js` to accept fractional seconds up to 9 digits (including 6-digit microsecond `device_expires_at` values returned by the backend), fixing `protocol_mismatch` when pairing devices with an expiration lifetime.
  - Added unit tests for `isValidDeviceExpiresAt` in `extensions/chrome/tests/protocol.test.mjs`.

## Upgrade

- No storage schema change from `v0.3.0` (remains schema 26).
- Pull/pin `v0.3.1` or run `make update` / `./scripts/update.sh --apply`.

## Measurements

- Full CI suite (`Repository and browser tests`, `Quality and browser tests`, `Native Chrome extension tests`, `Build container` for `linux/amd64` and `linux/arm64`) passed on PR [#309](https://github.com/nguyencanhtrung/asr-studio/pull/309) (run [47010185702](https://github.com/nguyencanhtrung/asr-studio/actions/runs/47010185702)).
- Web unit tests (`node --test tests/web/*.test.mjs`) passed 1024/1024 locally and in CI.
- Chrome extension unit tests (`node --test extensions/chrome/tests/*.test.mjs`) passed 69/69 locally.
- No GPU ASR/diarization or real-provider benchmarks were changed or re-run (`NOT_RUN`, scope unchanged from `v0.3.0`).
