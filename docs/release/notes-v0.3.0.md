# v0.3.0 — ASR Studio

Date: `TODO(root): release date`
Source commit: `TODO(root): candidate commit`
Evidence: [evidence-v0.3.0.md](evidence-v0.3.0.md)

## Changes

- The workspace has a new shell and design: phone-friendly meeting navigation and footer, a reorganized Settings modal with icon-led navigation, a redesigned New Meeting upload flow, and a reading-first Transcript and Notes layout. ([#296](https://github.com/nguyencanhtrung/asr-studio/pull/296), [#264](https://github.com/nguyencanhtrung/asr-studio/pull/264), [#271](https://github.com/nguyencanhtrung/asr-studio/pull/271), [#285](https://github.com/nguyencanhtrung/asr-studio/pull/285), [#286](https://github.com/nguyencanhtrung/asr-studio/pull/286), [#287](https://github.com/nguyencanhtrung/asr-studio/pull/287), [#298](https://github.com/nguyencanhtrung/asr-studio/pull/298), [#300](https://github.com/nguyencanhtrung/asr-studio/pull/300), [#301](https://github.com/nguyencanhtrung/asr-studio/pull/301))
- The sidebar shows only online providers, without a frame, and Display mode options match the Language rows. ([#303](https://github.com/nguyencanhtrung/asr-studio/pull/303))
- A meeting date is required. Existing undated meetings take the UTC date of their creation time (`substr(created_at,1,10)`), so an early-morning local meeting may get the previous day. The undated calendar bucket is gone. ([#302](https://github.com/nguyencanhtrung/asr-studio/pull/302))
- Settings has a model manager for ASR models and separates Automation defaults from provider recipes. Provider sign-in is simpler. ([#268](https://github.com/nguyencanhtrung/asr-studio/pull/268), [#269](https://github.com/nguyencanhtrung/asr-studio/pull/269), [#274](https://github.com/nguyencanhtrung/asr-studio/pull/274))
- Each transcript re-run can choose its diarization mode. Each Notes generation takes an explicit per-run recipe. ([#279](https://github.com/nguyencanhtrung/asr-studio/pull/279), [#276](https://github.com/nguyencanhtrung/asr-studio/pull/276))
- Transcript: search and review filters, edit history and review state. ([#273](https://github.com/nguyencanhtrung/asr-studio/pull/273), [#289](https://github.com/nguyencanhtrung/asr-studio/pull/289))
- Notes: a rich editor with clipboard previews, immutable saved history, and trash and restore for earlier saved versions. ([#272](https://github.com/nguyencanhtrung/asr-studio/pull/272), [#288](https://github.com/nguyencanhtrung/asr-studio/pull/288), [#291](https://github.com/nguyencanhtrung/asr-studio/pull/291))
- Chrome extension recordings can skip ASR, diarization or Notes per stage. Settings holds the Extension stage switches. Existing clients keep all stages on. Devices and the extension popup state more clearly what is saved: stopping, upload and the durable raw receipt are separate. ([#294](https://github.com/nguyencanhtrung/asr-studio/pull/294), [#270](https://github.com/nguyencanhtrung/asr-studio/pull/270))
- `make` shortcuts cover the documented commands, and `make key` prints the access link. ([#297](https://github.com/nguyencanhtrung/asr-studio/pull/297), [#299](https://github.com/nguyencanhtrung/asr-studio/pull/299))

## Upgrade

- Storage schema changes from 20 to 26. The migration is forward-only. A v0.2.8 binary refuses a v26 database ("Database schema is newer than this application"). Rollback requires the pre-upgrade backup.
- The host updater cannot install this release unattended: `--scheduled` stops on a schema change. On a v0.2.8 host, run `./scripts/update.sh --apply` manually. It stops Compose, archives the whole data volume, then switches the checkout and image pin. A failed start after the switch leaves services stopped and the journal in place. See [host updates and schema recovery](../user-guide.md#host-updates).
- Without the updater, pause new captures, let running work finish or cancel it, stop Compose, take a cold backup of the data volume, check out `v0.3.0`, pin the published image and run `./scripts/start.sh --pull`.
- Extension stage policy depends on how you got v0.3.0. A fresh install admits automatic processing of Extension recordings out of the box ([#305](https://github.com/nguyencanhtrung/asr-studio/pull/305)). An upgrade from v0.2.8 keeps the gate disabled, and recordings wait with "Máy chủ chưa cho phép…" until an operator enables it. After the upgrade settles and only v0.3.0 processes run, follow [Enable automatic processing](../user-guide.md#enable-automatic-processing) (`stage-policy status`, then `stage-policy enable --acknowledge-old-processes-stopped`).
- API clients must send `meeting_date` (`YYYY-MM-DD`) in `POST /api/meetings`. A missing or invalid value returns HTTP 400 `invalid_meeting_date`. `PATCH` with `meeting_date: null` also returns 400 `invalid_meeting_date`. The Chrome extension needs no change for this; the server dates Extension meetings with the session start date in UTC.
- Extension: stop capture and wait for the durable receipt. Verify the ZIP checksum, replace the unpacked directory, reload the same Chrome profile and check pairing. Follow the [extension update instructions](../../extensions/chrome/README.md#updates-and-verification-limits). Roll back the extension only after every policy-aware capture has its durable receipt or has been resolved: a pre-policy bundle cannot replay pending format-1 captures ([details](../extension-stage-policy.md#operator-cutover-drain-and-rollback)).

## Known limitations

- No native Windows or macOS Chrome profile acceptance. [Windows #245](https://github.com/nguyencanhtrung/asr-studio/issues/245) · [macOS #246](https://github.com/nguyencanhtrung/asr-studio/issues/246)

## Measurements

New measurements: none for GPU ASR, diarization or real providers (see evidence). One new synthetic check: a v0.2.8 to v0.3.0 storage upgrade test (schema 20 to 26, synthetic data).
Reused evidence: none.
Omitted checks: GPU ASR and diarization sample and timing, real-provider Notes checks and long-task scheduling measurement (`NOT_RUN`, pending decision); fresh source installation smoke (`NOT_RUN` by user decision); fresh image installation smoke (runs after the tag pipeline publishes). See [evidence-v0.3.0.md](evidence-v0.3.0.md).

Earlier timings apply only to the recorded configuration.
