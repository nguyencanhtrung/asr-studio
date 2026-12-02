# Extension stage policy (#267, #277)

Status: maintained design and compatibility contract. The #277 implementation adds
server storage, authenticated stage preferences, immutable ready snapshots and runtime
fences, bounded operator cutover commands, Settings controls and the Extension's durable
capability/create boundary. The acceptance evidence belongs to the delivery PR; a saved
choice or create receipt is not a processing-success claim.

The contract follows the current implementation of [Extension ingest](../src/asr_studio/extension_ingest.py),
[processing](../src/asr_studio/processing.py), [Notes](../src/asr_studio/notes.py), and
[transcript history/review](../src/asr_studio/transcript_edits.py). The current
manual diarization capability is the #261 rerun contract in
[`routes.py`](../src/asr_studio/routes.py); it is not automatic Extension admission.

## Preserved behavior and policy boundary

| Input or workflow | Preserved legacy behavior | Policy-aware behavior |
| --- | --- | --- |
| File import, auto-ASR checked | The import flow saves media and hands off ASR once, using the meeting model/language. It does not create an automatic Extension Notes workflow. | Unchanged; Extension policy has no authority over file import. |
| File import, auto-ASR unchecked | Media is saved and manual Start remains available. | Unchanged, even when a future Extension ASR choice is on. |
| Browser choice and meeting options | `asr-studio:auto-transcribe`, the selected ASR model, and meeting language remain the import inputs. | Preserve the key, saved choice, model, and language exactly. |
| Existing Extension sessions, old clients, and existing workflows | Existing all-on stages, pinned recipes, attempts, epochs, source fences, and waiting states remain in force. | Decode absent policy fields as legacy all-on; never rewrite a running snapshot from current preferences. |
| New capable Extension recording | A capable create may persist only `stage_policy: {format_version: 1}`; stage booleans are not client input. | Choose and persist the current preference recipe only at the ready handoff described below. A fresh install starts `enabled`; an upgrade from a pre-policy release starts `disabled / execution_not_ready` until the explicit compatible cutover. |

The initial default recipe is `{asr: true, diarization: true, notes: true}`. It is
captured once for a new capable Extension recording; preference edits never silently
rewrite an existing workflow. The policy owns stages only. It does not own the browser
checkbox, ASR model, language, Notes provider/account, or credentials.

Policy-aware capture requires the updated Extension bundle and a compatible server with
admission enabled. Saving choices does not update an installed Extension or a running
deployment. Older clients continue to create legacy all-on sessions even when the saved
choices differ.

## Capability negotiation and reverse compatibility

The existing server advertises `resumable_upload` and `raw_receipt` in the capability
response. The backend now adds `features.stage_policy` with separate format knowledge
and admission:

Example after an upgrade from a pre-policy release (a fresh install reports `enabled` with reason `null`):

```json
{
  "contract_version": 1,
  "format_version": 1,
  "supported": true,
  "admission": {
    "state": "disabled",
    "reason": "execution_not_ready",
    "format_version": 1
  }
}
```

The authenticated operator endpoint is `GET`/`PUT
/api/processing-stage-policy/v1`. Its PUT object is strictly exactly
`expected_preference_version`, `format_version`, `asr`, `diarization`, and `notes`.
The response keeps `format_version`, `preference_version`, `execution_epoch` (on a
workflow), and admission as separate concepts. Existing processing Preferences PUT
and PATCH field sets remain unchanged. `extension_ingest._normalized_create_payload`
accepts the optional exact create intent `stage_policy: {format_version: 1}` while an
omitted field retains the old request fingerprint and legacy all-on meaning.

`extensions/chrome/protocol.js::stagePolicyFromCapabilities` validates the feature
separately from endpoint identity. Only a successfully parsed predecessor response
with no feature permits legacy admission. Malformed, transport-failed, unsupported,
and known-but-fenced responses cannot become feature absence. Contract and format
versions must equal 1; future values are unsupported.

The handshake preserves the legacy create shape and pairing/token schema:

1. A valid capability response may advertise a stage-policy feature and a supported
   format, for example `stage_policy: {supported: true, contract_version: 1,
   format_version: 1, admission: {format_version: 1, state: "enabled", reason: null}}`.
   A policy-aware client records the negotiated state in a durable, non-credential
   create intent **before the first create POST**. The persisted intent includes the
   immutable client recording identity, capture epoch, selected compatibility state,
   and the exact request shape to replay. A capable request adds only
   `stage_policy: {format_version: 1}`; the three booleans never cross the create
   boundary. It never stores or changes pairing/token data.
2. A new client may use the legacy shape only when a valid predecessor capability
   response is successfully parsed and is known to lack the feature. A transport
   error, timeout, malformed response, API mismatch, or capability fetch that cannot
   be classified is `unknown`, not feature absence; it must not silently downgrade.
3. After the first POST, a lost ACK, reconnect, or changed capability response replays
   the same persisted identity and exact JSON shape. It does not renegotiate and add or
   remove policy fields. Same identity and payload returns the durable session; a
   conflicting payload remains an idempotency conflict.
4. An old client talking to a new server sends no policy field and is treated as an
   immutable legacy all-on session. The server must not read current stage preferences
   into that old request.
5. A policy-aware rollback server advertises format knowledge separately from admission,
   for example `format_version: 1, admission: "disabled"`. That is `known-but-disabled`,
   not `absent`: new captures wait or show attention and cannot silently become all-on.
   The rollback gate must remain visible to reconciliation, admission, retry, and claim.

Protocol tests cover a valid predecessor response with no feature, a valid
format-known/disabled response, malformed or transport-failed capability lookup, lost
create ACK and reconnect after capability change, exact replay identity, and the
existing unknown-field rejection. They prove no new field is sent to a predecessor
server and no pairing/token schema is changed. The server response for a capable create
must acknowledge `stage_policy: {format_version: 1, intent: {format_version: 1}}`; a
legacy response may omit the field or return explicit format 0 with null intent.

### Bounded boundary correction

Format 0 is legacy only when the persisted raw intent column is SQL `NULL`. A format-0
session with any non-`NULL` raw value—including valid-looking JSON, unsupported JSON,
JSON `null`, empty text, malformed text, or deeply nested text—is contradictory recovery
data. The server preserves the raw value, exposes `stage_policy` in the authenticated
summary, and quarantines the ready workflow with `unknown_stage_policy`; reconciliation,
retry, automatic admission, publication, recovery, and task claim cannot reinterpret it
as legacy all-on. A genuine format-0/SQL-`NULL` session keeps its existing all-on
compatibility behavior.

On native capture, a capability response whose refreshed public binding cannot be applied
to the paired context makes the new capture's local stage knowledge unknown. Recording may
continue locally, but the first create request waits for a verified context matching the
reply; it does not migrate the URL, re-pair, revoke, or rewrite the bearer. Once the
durable create-attempt marker exists, the original request body is replayed exactly.
A genuine historical pre-intent row also retains its original legacy body before its first
attempt: matching capability verification authorizes sending, but does not add a new stage
field to that historical payload. Newly recorded rows cannot use this exception because
they carry the durable intent or stage-policy endpoint marker.
The operator JSON boundary also maps recursive decoder failure to `invalid_json` (HTTP 400)
without changing the preference revision. These corrections add no UI preference,
pairing/token, or database schema field.

## Operator cutover, drain, and rollback

Worker settlement retains the cutover cause recorded on a stopping task even if admission
reopens first. Notes keeps its pinned source and requires explicit confirmation before
another provider request; transcription remains resumable. Worker failure, interruption,
and restart use the same durable cause. An explicit meeting cancellation takes precedence
and remains canceled when the old worker settles. With ordinary Cancel and no preceding
cutover, the remaining running step also becomes canceled at settlement; the canceled
workflow epoch, frozen source and previously completed stages remain unchanged.

The persisted admission states are only `enabled` and `disabled`. `draining` is not a
supported persisted mode: drain is the observed combination of active stage tasks and the
processing slot, so an operator cannot accidentally leave a claimable half-draining gate.
Unknown persisted formats or admission values remain disabled and cannot be enabled by the
operator command.

The commands use the current source's `ASR_DATA_DIR` and do not initialize a missing database:

```text
python -m asr_studio.cli stage-policy status --json
python -m asr_studio.cli stage-policy disable --reason binary-replacement --json
python -m asr_studio.cli stage-policy enable --acknowledge-old-processes-stopped --json
python -m asr_studio.cli stage-policy rollback --reason incompatible-rollback --json
```

`status` reads the gate, tasks and slot from one SQLite read snapshot. It reports `accepted`,
`running`, and `stopping` workflow tasks, the task occupying the processing slot and whether
that slot belongs to stage-policy work, plus `drained`. Each task carries `stage_policy_owned`
(text output: `stage_policy_owned=yes|no`). A task of a genuine legacy format-zero workflow
reports `no`, and so does the slot it or a manual task occupies: the gate does not settle that
work, so it still blocks `drained`. `disable`
persists the fence before reconciling accepted/running work: accepted work is canceled and its
own slot is released; running work is asked to stop and remains visible as `stopping` until the
worker settles it. The command never reports `drained: true` while a stage task or occupied slot
remains. Wait for `drained: true` before replacing binaries or cancel only the reported stage
task through the existing worker/operator lifecycle.

For the first upgrade from a pre-policy release, pause new captures and settle or cancel
existing work using that release's controls, then stop its app, scheduler and workers. Back up
the persistent data before installing the compatible source. The new app's normal startup
performs the additive upgrade with admission disabled. Start only compatible app, scheduler and
worker processes, inspect status, then enable with the explicit acknowledgement flag. The
pre-policy binary has no gate command; a gate cannot stop an already running old process.

For maintenance or rollback after the gate exists, pause new captures, disable the gate while
the compatible workers are still running, and observe status until they settle requested
cancellations. If a task or the slot reports `stage_policy_owned=no` / `Own slot: no`, legacy or
manual work holds it; settle it through its existing controls too. Stop the app, scheduler and workers only after the reported drain, then replace them with
a schema-compatible build and keep admission disabled during maintenance. Stopping the workers
before they settle running tasks cannot make a drain complete.

The disable command commits the persisted gate and its workflow/task fences in the same
`BEGIN IMMEDIATE` transaction. A process interruption after that commit therefore cannot leave
a previously started Notes retry without its confirmation fence; enable may reconcile the
already-persisted holds after compatible processes are ready. Scheduler prerequisite and provider diagnostics use
the observed step state, workflow epoch, and nullable current-attempt identity as a compare-and-set,
so a late result cannot replace a newer cutover, source, or retry hold. The same strict persisted
intent decoder is used by authenticated session summaries and ready handoff; malformed, nonfinite,
or excessively nested JSON is quarantined without rewriting the original bytes.

The older `--acknowledge-compatible-processes-stopped` spelling remains an alias. Both
spellings assert that the old processes have stopped and the remaining deployment is
compatible; they do not require stopping compatible workers before they can settle running
cancellations. The acknowledgement is an operator assertion about process compatibility, not an automatic
process probe. `rollback` is the same disable-and-reconcile fence with a rollback reason.
`asr-studio-stage-policy-maintenance-v1` names this compatible source's disabled-gate mode;
it is not a published image/tag or an older released binary. A pre-migration binary that
rejects schema v25 is not a rollback target. Enabling never patches an old process or establishes
model/provider readiness.

After compatible workers settle a started automatic Notes task, enabling admission
keeps the current workflow epoch on an explicit-retry hold. The durable evidence is
the start marker on any Notes task in that epoch, including an earlier failed or
interrupted attempt whose automatic retry was already queued. A global gate change
does not resend a transcript that may already have reached the provider. The meeting's
existing Retry Notes action confirms the pinned source and recipe before creating a
new epoch/attempt. Accepted or waiting Notes work whose task never started can reopen
normally. The persisted start markers and attempt history survive the cutover;
compatible maintenance still keeps admission disabled until processes are ready.

Keep the updated Extension bundle while local policy-aware captures are pending. A pre-policy
bundle cannot reconstruct their persisted format-1 create requests and is not a compatible
client rollback target. Finish a durable receipt or explicitly resolve the recording using the
compatible client before replacing it; never erase an attempt marker to force a legacy request.
Existing pre-intent local rows still retain their original legacy request.

An invalid preference format captured by a capable format-1 session is a durable policy
quarantine, not a legacy all-on workflow and not a valid all-off recipe. Gate toggles, retries,
source/settings adoption, task claim, publication, scheduler admission, and worker recovery
preserve that quarantine. Explicit legacy sessions with create format 0 retain their all-on
compatibility semantics.

## Recipe, precedence, and truth matrix

Store all three strict booleans even when ASR-off makes downstream choices ineffective.
Keep separate: policy `format_version` (schema meaning), preference `version` (optimistic
concurrency), and workflow `epoch` (execution/source fence). The versioned stage endpoint and workflow projection expose them separately; the existing `/api/processing-preferences` PUT/PATCH contracts
remain unchanged and are not a stage-policy endpoint.

`Run` below means eligible after the existing readiness, source, slot, and epoch checks;
it does not guarantee provider or worker success. `Skip` is projected from the
persisted terminal reason and captured recipe. It is distinct from a disabled or
unknown admission fence and never claims generated output.

| ASR | Diarization | Notes | Result |
| --- | --- | --- | --- |
| off | off | off | ASR and Notes are skipped; media only |
| off | off | on | ASR and Notes are skipped; media only |
| off | on | off | ASR and Notes are skipped; media only |
| off | on | on | ASR and Notes are skipped; media only |
| on | off | off | ASR-only no-speaker transcript |
| on | off | on | ASR-only transcript, then Notes |
| on | on | off | ASR plus Community-1 transcript |
| on | on | on | Existing full workflow |

ASR-off is media-only: no automatic ASR or Notes task is created, and a later manual
transcript does not implicitly start Notes. An incomplete capture still requires explicit
source confirmation before media-only completion. Diarization-off is metadata on the
captured ASR mode, not cancellation of ASR. Notes depends on the transcript, not speaker
labels. A future automatic ASR-on/diarization-off path needs its own capability and
selected-model readiness; #261's manual `off.ready` does not establish it.

The API projects disabled terminal step reasons as `skipped`; the durable step row
retains its terminal state and explicit `skipped_*` reason. `Skip` must be
distinguished from waiting, failure, cancellation, and capability rejection:

| State | Meaning | Required behavior |
| --- | --- | --- |
| waiting | A captured enabled stage lacks a worker, model, slot, source, or provider. | Keep the captured recipe and retry when the same prerequisite recovers. |
| needs attention | Capability is unsupported/unknown, capture is interrupted, or rollback admission is fenced. | Require explicit confirmation or compatible deployment; do not infer all-on. |
| failed | An accepted attempt or media operation failed. | Preserve receipt/output and use the existing bounded retry; no provider/model fallback. |
| skipped | A captured recipe intentionally disabled the stage. | Create no task and show no generated-output success claim. |
| canceled | Operator cancellation or deletion fence. | Fence late publication and do not rearm the canceled epoch automatically. |

Missing or disconnected selected Notes provider is `provider_unconfigured` or
`provider_unavailable` and remains waiting with zero alternate-provider calls. A
provider error never chooses another provider, model, account, or language.

## Receipt, ready handoff, and idempotency

The ready boundary is intentionally later than a client ACK:

1. Finalize records immutable intent and manifest identity. A `202` or receipt ACK means
   the request is durable or being archived; it is not processing-ready media.
2. The archive lane verifies and persists the raw receipt (`raw_key`, byte count, SHA-256,
   receipt time) before derivative conversion. A durable receipt may survive derivative
   failure and cannot start ASR by itself.
3. Only after derivative metadata is ready does the caller transaction publish derivative
   state, session readiness, the captured recipe/workflow snapshot, and its outbox event.
   This is the `publish_ready_derivative` → `ready_handoff_tx` boundary. Conversion,
   model preparation, worker execution, provider calls, and network work stay outside it.
4. A ready replay keyed by the durable session identity creates at most one workflow and
   one ready event. A conflicting recording identity, finalize manifest, or policy payload
   is rejected without overwriting the receipt or snapshot.
5. Lost tabs and reconnects resume the persisted create intent, chunks, receipt, and
   derivative attempt. They never generate a new client identity, reset an epoch, or
   start processing from an ACK before derivative readiness.
6. Interrupted capture preserves the saved prefix and interruption reason. It waits for
   explicit Save/Cancel/source confirmation; it does not silently convert the prefix to a
   complete all-on workflow. The captured recipe remains the recipe after confirmation.

Existing running workflows retain their pinned ASR/Notes recipe, attempts, epoch, source
snapshot, and task ownership. A policy change can apply only to a new eligible recording
or an explicit, separately fenced operator adoption.

## Transcript, Notes, and review-version boundaries

The automatic source fence must retain the current semantics delivered by #265 and #266:

- Notes saved history keeps each saved revision's fixed identity, immutable Markdown/source
  snapshot, and source citations. A retry reuses the pinned source snapshot instead of
  silently reading a newer transcript.
- Text or speaker edits change transcript `source_version` and keep older Notes snapshots
  immutable. A meeting-date change after a Notes source snapshot is frozen may mark the
  published revision stale, but it does not replace the pinned snapshot.
- The #266 manual Reviewed mark has its own `review_version`. It is review metadata, not a
  transcript text/speaker change and must not increment `source_version` or invalidate a
  Notes source. Automatic publication must not claim that a manual review mark proves a
  new transcript source.

Future admission and publication tests must exercise a date edit between source freeze and
Notes admission, an active Notes task's edit lock, a text/speaker edit, and a review-only
edit. They must assert the correct source/review versions and immutable citation source.

## Additive migration and rollback

Migration v25 is additive. `processing_preferences` stores the policy format and three
booleans; `processing_cutover_gate` stores the format-aware admission state; workflows
and extension sessions store the immutable format marker, and capable sessions retain
the exact validated create-intent JSON. Preserve existing ASR/Notes recipe fields and
preference revisions. Existing rows with absent policy fields decode as legacy all-on;
malformed or unknown policy versions fence execution and require attention rather than
defaulting to all-on. Recovery accepts only actual SQLite integer `0` or `1` markers:
REAL, TEXT, BLOB, and other values remain visible as JSON-safe raw markers while the
workflow is quarantined. Session summaries expose the saved intent only after the
same strict validation used for create requests. Invalid intent, including JSON
numeric overflow such as `1e309`, projects as `null` without rewriting the stored
bytes; ready handoff still quarantines that workflow rather than running it.
A database created from nothing (no prior schema) ends migration with the gate `enabled` and no
reason, because no pre-policy process can exist. An upgrade from any earlier schema keeps
`disabled` with reason `execution_not_ready` until the operator enables it. A database already at
v25 or later is never touched, so an operator disable survives restart. Only known format 1 is
opened; an unknown format stays disabled.

Rollback is a scheduling contract, not an attention label. Before replacing binaries,
fence non-all-on execution: ready admission, scheduler/requeue/source-adoption paths that
create or rearm incompatible work, and claim/publication on both app and worker. Saving
future stage Preferences and accepting format-1 recording sessions and archives stay
allowed; neither starts work or changes an existing snapshot. Drain or cancel
accepted/running work with epoch/attempt fences; release only its slot. A compatible
rollback build keeps the additive schema, snapshots, terminal reasons, format knowledge,
and persisted gate, and schedules known all-on work only. A pre-migration binary that
rejects the newer schema is not a rollback target.

The disposable migration evidence names the current-source compatible maintenance runtime
`asr-studio-stage-policy-maintenance-v1`: it opens a seeded v24-shaped copy with
pre-policy sessions and an in-flight workflow, upgrades it to v25, retains v1 format
knowledge, and leaves admission `disabled / execution_not_ready` (upgrade path). Legacy rows read as
format 0 all-on with unchanged ids, source references and create replay. This name is
not an old released binary. No predecessor binary is run; a separate test proves only
that the candidate's schema guard refuses a newer schema.

## Compatibility fixtures and evidence limits

The maintained compatibility baseline is disposable and synthetic:

- `tests/test_extension_ingest.py` and `tests/test_extension_lifecycle.py` cover exact
  create/finalize fields, chunk replay, durable receipt before derivative readiness,
  receipt replay, recovery, and idempotency conflicts.
- `tests/test_extension_interrupted_capture.py` covers a saved prefix waiting for explicit
  start. `tests/test_processing.py` covers legacy preferences, pinned workflows, source
  snapshots, waiting providers, scheduler slot ownership, and Notes publication.
- `tests/test_browser_create_flow.py` covers the import checkbox on/off behavior, remembered
  browser choice, model and language handoff. These tests do not exercise Extension stage
  switches or create Extension workflows.

#277 backend evidence now includes disposable fixtures for all eight recipes, policy persistence and stale writes,
old/new client capability negotiation, receipt pause versus derivative readiness, replay and
lost tabs, interrupted source confirmation, provider-unset/disconnected/no-fallback behavior,
worker/model outage, source/review fences, and rollback drain/cancel/claim gates. Browser
evidence may use native Chrome with fixture HTTPS and synthetic provider responses only.
Those fixtures do not establish real LAN, Tailscale, tunnel, cloud-provider, real-inference,
deployment, or production-network coverage. New toggles must not be presented as successful
until their #277 implementation and acceptance evidence exist.
