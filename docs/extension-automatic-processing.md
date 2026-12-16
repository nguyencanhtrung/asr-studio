# Automatic extension-recording processing

Automatic processing starts when an extension recording reaches the ready handoff. The workflow keeps its own transcript and notes steps. A waiting workflow is not the same as a running manual task, and it does not silently choose another provider.

## Settings

Open Settings, then Devices, then Automatic processing. The settings are explicit:

- transcript language (`en` or `vi`)
- optional notes provider (`chatgpt` or `antigravity`)
- notes output language

The ASR default belongs to the ASR Model panel. The notes model and reasoning effort belong to
the selected provider panel. Automatic Processing reports those committed owner values and does
not render duplicate model or effort selectors. A missing owner value remains unconfigured. A
disconnected provider remains disconnected. The UI does not choose a provider or model.

When no notes provider is selected, the UI explains that the transcript can finish while notes wait. A disconnected provider remains disconnected. The UI does not fall back to another provider or silently choose a model.

The settings read uses `GET /api/processing-preferences`. The legacy `PUT /api/processing-preferences`
contract still accepts exactly these six fields: `asr_choice`, `asr_language`, `notes_provider`,
`notes_model`, `notes_reasoning_effort`, and `notes_output_language`.

The Automatic Processing form uses the additive `PATCH /api/processing-preferences` contract with
`expected_version`, `asr_language`, `notes_provider`, and `notes_output_language`. The server reads
the selected provider's committed model and effort under one provider-store snapshot. It stores
that pair in the workflow defaults without changing provider stores or existing pinned workflows.
A stale version returns an explicit conflict. The response version is retained and is used when a
meeting adopts current settings.

Stage policy is a separate, versioned contract. The authenticated operator reads
`GET /api/processing-stage-policy/v1` and writes exactly
`expected_preference_version`, `format_version`, `asr`, `diarization`, and `notes` with
`PUT /api/processing-stage-policy/v1`. The response exposes policy format,
`preference_version`, and admission separately. The backend gate is `enabled` on a
fresh install and `disabled` with reason `execution_not_ready` after an upgrade from a
pre-policy release; this is intentionally not a runtime readiness claim. Existing six-field Preferences PUT and four-field Preferences PATCH
remain unchanged.

The Settings panel keeps the three stage switches compact. It always displays the server admission gate state (`Bật` / `Tạm dừng` and reason) alongside the copyable CLI enable command (no GUI enable button/endpoint is exposed), separately from the saved draft. A successful save notice appears only after the response confirms the submitted version and values. Version, format, and admission reason stay in Advanced details.
Notes needs a transcript but does not need speaker diarization.

The extension capability response exposes the same format knowledge under
`features.stage_policy`, but does not expose Settings booleans. A capable extension
pins only the exact create intent `stage_policy: {format_version: 1}` before its first
recording-session POST. The public connection object keeps its established identity shape; stage
knowledge stays in the trusted binding and the durable capture intent. A row from before durable
intents is legacy only when it has no `createIntent`, no endpoint stage-policy binding, and no
`stage_policy` member in its stored request. An explicit unknown or malformed new intent is never
treated as legacy. Before `createAttempted`, a successful capability probe may rebuild the intent
from the exact stored request. After `createAttempted`, recovery replays that stored request
without changing its identity, credentials, language, or first body.

A fresh install opens the server admission gate automatically, so Extension recordings process
without an operator step. An upgrade from a pre-policy release keeps the gate disabled until the
operator enables it with the acknowledgement below. Detection relies on the app
initializing the new database before the worker starts, as Compose orders it; processes
that race on an empty database fail closed (disabled).

The local operator cutover is separate from the extension preference API. Use the current-source
commands `python -m asr_studio.cli stage-policy status --json`, `disable --reason ...`, and
`enable --acknowledge-compatible-processes-stopped`; `rollback --reason ...` is the disable path
for binary replacement. For a first upgrade from a pre-policy release, pause new captures and
settle or cancel existing work using that release's controls before stopping its app, scheduler,
and workers. Back up persistent data, install the compatible source, and let its startup perform
the additive upgrade with admission disabled. Start only compatible processes, inspect status,
and enable with the explicit acknowledgement. The pre-policy release has no gate command.

For maintenance after the gate exists, pause new captures and disable admission while the
compatible workers are still running. Wait for reported `drained: true`, settling any legacy or
manual slot owner through its existing controls too, before stopping and replacing the processes.
Keep admission disabled until compatible runtime activation. Status reports
accepted/running/stopping stage work and the actual processing-slot owner. See the detailed
[operator cutover order](extension-stage-policy.md#operator-cutover-drain-and-rollback). There is no persisted `draining` mode, and an unknown gate remains
fail-closed. Worker/model/provider readiness is a separate waiting condition after admission;
the gate command does not claim inference readiness or silently choose a fallback.

## Meeting status

The meeting page renders processing in three layers: the header chip bar is the single status source (`Đang chờ`, `Đang chép lời`, `Đang tạo`, `Hoàn tất`, `Đã bỏ qua`, `Tạm giữ`, `Cần xác nhận`, `Thất bại`, `Đã hủy`), a non-collapsible attention callout (`#processing-attention`) appears only for confirmation, blocked (`Tạm giữ`), or error states without stealing focus, and a toggle row (**Chi tiết xử lý** + one-line `role="status"` summary updated only on step changes) controls a single `#processing-details` region that stays closed by default in every state. Inside details, Transcript and Notes rows translate durable waiting, skip, and failure reasons without repeating the callout message: `skipped_asr_disabled` is ASR off (on the Notes row, Notes depends on that transcript), and `skipped_notes_disabled` is Notes off in the saved settings. A Notes step held for explicit retry after a cutover (`canceled_by_operator`) prescribes **Retry notes** only while that action is offered; otherwise it says a new confirmation is needed once the server allows processing, and Cancel stays available inside details. An automatic run with ASR or Notes disabled does not claim that missing generated output completed.

The workflow response includes nullable `action_blocked_reason`, evaluated from the same
live admission and quarantine guard as its mutation endpoints. While that guard blocks work,
`retry_notes`, `apply_current_settings`, and `use_current_source` are unavailable; Cancel keeps
its established lifecycle. Reading status does not modify the saved recipe, steps, attempts or
source. A completed or skipped result stays completed or skipped during maintenance. A
stage-local diarization fence has its own explanation and does not automatically remove valid
Notes or source-recovery actions. Older responses without the optional field retain their
existing waiting-reason interpretation.

The workflow supports these public actions:

- `POST /api/meetings/{id}/processing/cancel` with `request_id` and `expected_pipeline_epoch`
- `POST /api/meetings/{id}/processing/retry-notes` with `request_id`, `expected_pipeline_epoch`, `source_snapshot_id`, and `confirmed_recipe_version`
- `POST /api/meetings/{id}/processing/apply-current-settings` with `expected_pipeline_epoch` and `expected_preferences_version`
- `POST /api/meetings/{id}/processing/use-current-source` with `expected_pipeline_epoch`, the paired `expected_generation_id`/`expected_source_version` (both present for an existing transcript, or both `null` before the first transcript), `expected_metadata_version`, and `expected_notes_source_version`

Before a mutation, the UI reads the current workflow. If that read no longer offers the clicked action (it is false, or `action_blocked_reason` blocks it), the UI shows the fresh workflow, sends no request and explains that the action is no longer available. Notes retry and current-source adoption send only the snapshot/recipe or generation/source/metadata/Notes-source versions displayed at the click; if the read shows different values, the UI shows them and sends nothing until the operator clicks again. Apply current settings reads the current preferences, because that is what the action applies. Notes retry creates only a notes attempt. It does not rerun ASR. Cancel fences the workflow and does not restart it. Current-source adoption is explicit and cannot overwrite unconfirmed transcript or metadata edits.

When no current transcript generation exists, current-source adoption is the explicit confirmation of the meeting metadata and Notes-source revisions. With ASR enabled, it starts a fresh ASR attempt against the original recording, resets the waiting transcription and Notes steps, and creates no Notes snapshot until ASR publishes a real transcript. With ASR disabled, the action confirms the recorded part without promising transcription or Notes. Existing-transcript adoption never reruns ASR: with Notes effective it freezes that transcript as the Notes source; with Notes off (or ASR off) it completes the workflow without Notes, and the button, explanation and success notice say so. Notes does not require diarization.

A saved prefix of an interrupted capture (`capture_complete: false`) creates its workflow in `needs_attention` with `attention_reason: interrupted_recording` (enabled steps also carry that waiting reason; skipped steps keep their skip reason). The scheduler skips it until the operator adopts the current source. The UI labels that action **Transcribe recorded part** only when ASR is on and no transcript generation exists; otherwise it is **Confirm recorded part**, with copy that names the existing transcript or the disabled stages. The recording keeps `recording.interrupted = {code}` after processing starts.

Automatic ASR records the transcript generation, transcript source, notes-source, and meeting-metadata revisions observed at handoff. It checks those revisions again before admission and publication; a change pauses the workflow for an explicit source choice. After the bounded automatic-admission budget is reached, the scheduler waits for a free processing slot and gives the GUI grace window before admitting another automatic task.

## Frontend state boundary

`processing-core.js` and `processing-preferences-core.js` contain pure reducers. They return data-only effects. The view renders selectors, dispatches user actions, and owns only DOM focus. Request IDs, workflow epochs, meeting IDs, load IDs, and poll IDs make stale replies inert.

The meeting page accepts the additive `processing` object on meeting responses. During rollout, if that object is absent, the core reads the same durable state from `GET /api/meetings/{id}/processing`. If the endpoint returns 404, the meeting remains a legacy/manual meeting and the automatic panel stays hidden.

Polling runs only while an active workflow is visible. Navigation, hidden-page transitions, cancellation, and terminal workflow states cancel or stop the poll. A completed workflow asks the existing meeting-history boundary to refresh the current meeting. The refresh keeps the current page and uses the existing transcript merge rules, so it does not replace local edits with an older response.

When a meeting still has a manual task, a manual transcript generation, or manual Notes status/revisions, the existing history status strip remains authoritative for the transcript and Notes labels. A canceled automatic workflow remains visible as a cancellation warning only when none of those manual results exists; succeeded and deletion-terminal workflows do not take over the strip.

All user-facing core text remains translation data. The UI is tested in Vietnamese and English, with light and dark themes, failed and successful actions, status updates, and focus recovery.

Metadata-only confirmation keeps the processing panel in place while ASR is queued. Its success feedback survives polling for the same workflow epoch and clears when the epoch changes or the user navigates. This avoids replacing the focused control through an unnecessary meeting refresh before any transcript exists.
