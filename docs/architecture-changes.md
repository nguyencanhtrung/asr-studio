# Thay đổi kiến trúc và tối ưu v1 — ASR Studio

## 1. Mở đầu

**Mục đích.** Tổng kết các tối ưu và thay đổi kiến trúc/thiết kế kể từ đợt nghiệm thu #16 (image build từ revision `151f3e4`, xem báo cáo nghiệm thu (đã lưu ngoài Git)). Tài liệu sống theo giai đoạn phát triển; các mục đã được tách theo tag vào hồ sơ `docs/release/` cho #17. Số `#NN` là issue hoặc PR của repo trên GitHub.

## #277 — Separate future Extension stages from import and saved run recipes

**Problem.** The existing Extension workflow uses its full processing chain. Putting new
stage switches into the browser import form or rewriting an existing workflow from current
preferences would change an unrelated flow or an already accepted run.

**Design.** A separate authenticated, version-checked stage preference contract owns the
Extension choices. The updated client persists only negotiated format knowledge and its
exact create intent before creating a server session. Existing local recordings and legacy
clients retain their original request. The server pins the configured stage recipe with the
existing model/provider/language/source defaults in the derivative-ready transaction; the raw
archive receipt remains a separate durable boundary. Disabled dependencies are represented
as skipped, with no fabricated transcript or Notes output. Later preferences and manual
transcription cannot silently enable a previously disabled automatic stage. The two Settings
forms reconcile their shared preference version through server reads while keeping independent
drafts; a response from the workflow form never directly advances a stale stage CAS baseline.

**Cutover.** A persisted admission fence protects compatible runtime activation and
cancel-and-wait rollback. Source confirmation and interrupted-capture holds are independent
of that fence; reopening it must not grant consent, rerun a completed stage or change a
pinned recipe. Actual supported operator commands and process ordering belong in
[Extension stage policy](extension-stage-policy.md). An already running old binary must be
stopped/upgraded; the fence cannot patch it. A disposable seeded v24 copy proves the additive
upgrade keeps legacy rows all-on; a separate test proves only the candidate's newer-schema
guard. No predecessor binary is run. No live data, credentials or deployment volume is
changed by these tests.
Disable commits the gate and its affected workflow/task fences atomically; late scheduler
diagnostics compare the observed state, workflow epoch, and current attempt before writing.

**Bounded correction.** Format 0 is legacy only with SQL-`NULL` raw intent. Any present
raw value is preserved and quarantined at ready handoff, remains visible in the session
summary, and cannot reach automatic admission, reconciliation, recovery, publication, or
task claim—even when the gate is enabled. A native capability refresh that cannot apply to
the paired public binding records unknown local stage knowledge; capture can continue, but
no first create POST is allowed until a matching capability context is verified. Existing
create attempts replay their exact body. Genuine historical pre-intent rows keep their
original legacy body even before the first attempt; current capability verification never
upgrades that saved wire contract. New rows retain the stricter negotiation boundary.
Recursive operator JSON is rejected as
`invalid_json` with HTTP 400 and no preference revision change. This is a boundary-only
correction: no UI preference, pairing/token, or database schema changes.

**Settlement ordering.** A stopping task's persisted cutover cause survives re-enabling
admission before worker settlement. Notes retains its source and confirmation path;
transcription can resume. Normal worker exit, failure, interruption and restart share
this boundary. Explicit meeting cancellation wins over late settlement without reopening
steps. A remaining running step is settled as canceled even without a preceding cutover;
completed stages and the terminal workflow epoch are preserved. This reuses existing task
metadata and adds no schema or deployment operation.

**Evidence and trade-offs.** Maintained stage contract/runtime tests, client reducer/upload
checks and rendered/native scenarios verify separate boundaries. Final measured commands and
candidate/CI references belong in the PR verification summary; generated screenshots, logs and
SQLite copies stay outside Git. No throughput or inference-quality benchmark is claimed.
Explicit activation keeps mixed-version deployment fail-closed at the cost of an operator
cutover step. Silently treating unknown capability as a legacy request, sampling defaults at
create time, and changing import defaults were rejected because they break recovery or parity.

**Meeting action availability.** The read projection evaluates the existing live admission
and quarantine guard before advertising the three guarded mutations. Its additive nullable
`action_blocked_reason` explains a server hold without changing persisted workflow, source or
revision state. Legacy workflows keep their prior availability. Meeting guidance distinguishes
server holds from operator source consent, keeps terminal/skipped outcomes intact, and treats
stage-local diarization fencing separately from valid Notes/source recovery. Maintained
backend/core/browser regressions exercise these distinctions; the delivery PR records actual
commands and generated evidence. No schema, credential or deployment change is introduced.

**CI isolation.** Repository/browser checks and native Extension capture run on independent
runners. A browser failure therefore retains the opportunity to collect native evidence.
The existing required `Quality and browser tests` check waits for both lanes and runs even
after either fails; its executable gate accepts only two actual successful lane results.
The public release and recovery paths keep that required check name and dependency.
A focused transcript-navigation precheck gives early feedback in the CI browser before the
complete repository run. Its diagnostic fixture records only Escape event metadata, focus
and meeting-read ordering; the original assertions and production behavior remain unchanged.
The single historical CI-only Escape failure remains unclassified unless further evidence
identifies it. Local green retries are not reported as a product correction.
Native environment setup stays locked and preflighted, both native selections retain their
existing deadlines, and the internal bundle waits for both selections. A diagnostic internal
artifact does not authorize publication. Maintained delivery tests exercise successful,
failed, canceled, skipped and absent lane results; the PR records actual execution evidence.

Issue [#277](https://github.com/nguyencanhtrung/asr-studio/issues/277).
Tag: architecture, reliability, frontend design. Targets: `docs/extension-stage-policy.md`,
`docs/extension-automatic-processing.md`, `docs/frontend-design.md` and the Extension guide.


## #266 — Keep transcript history actions readable in the context panel

**Problem.** Visual inspection of the new transcript history found that revision metadata
and action buttons competed for the narrow desktop context column. Flex shrinking and
inherited word wrapping split Vietnamese button labels inside words.

**Design.** Each history entry stacks its metadata above its action group at every viewport.
Actions wrap as separate buttons and preserve whole words. This keeps the transcript reading
column, DOM order and keyboard navigation unchanged. Widening the context panel or reducing
the global font size would affect unrelated meeting content and was rejected.

**Evidence.** `test_edit_history_actions_keep_words_readable_and_keyboard_order` in
`tests/test_browser_meeting_tabs.py` measures rendered word ranges, horizontal overflow and
Tab focus in desktop/mobile, light/dark and Vietnamese/English variants. The guard fails
with the original component styling. External before/after captures accompany
[issue #266](https://github.com/nguyencanhtrung/asr-studio/issues/266) and PR #289.
Tag: design, accessibility. Backend history, source pins and Undo contracts are unchanged.

## #275 / PR #291 — Notes saved-version lifecycle and meeting-scoped Trash

Notes history keeps the immutable saved body and its source provenance in the existing
revision tables. Schema v24 adds an additive lifecycle marker and content-free operation
receipts: an eligible operator Save can be `trashed`, restored by its exact transition, or
`purged` while its fixed identity remains as a tombstone. The AI original and latest Save
of every Notes revision are protected. Lifecycle endpoints validate the owning meeting,
revision and saved version before looking up a receipt; replay of a purged operation uses
the durable revision/marker identity and never restores deleted Markdown into a receipt.

The Trash read is scoped to one meeting but includes every eligible Notes revision in that
meeting. The Notes UI renders only revision ID, Save version, timestamps, fixed-link target
and the exact restore transition; content and citations stay hidden until restore. Moving one
Save requires an exact-version confirmation. Empty Trash confirms the current digest and
identity set, then rechecks it atomically. Copy and email preview re-read the fixed version at
confirmation, so a version trashed or purged while a preview is open cannot use cached bytes.
The UI lists the exact purge set, restores individual rows, keeps keyboard focus on the
confirmation/status control, and remains readable at narrow widths in both locales/themes.

The migration is additive and retains foreign keys; upgrade and rollback verification use
disposable database copies. A schema-23 binary refuses a
schema-24 database. The compatible rollback build keeps lifecycle-aware hidden/purged reads,
ordinary Save/publication journaling and the lifecycle tables, but fences lifecycle mutations;
it does not claim to erase downloaded copies, backups or WAL data. Whole-meeting deletion
explicitly removes lifecycle and receipt children while preserving the existing media,
source and transcript cleanup contract. See [ADR 0014](adr/0014-notes-version-lifecycle.md),
the [user guide](user-guide.md#saved-notes), and [frontend transitions](frontend-design.md#117-notes-tab-meeting-notes).

## #258 — Separate Auto Processing workflow settings from owner defaults

**Problem.** Auto Processing exposed three owner mirrors beside its workflow controls. Those mirrors could lag the committed ASR and provider settings, and saving an owner value with the dialog open could advance the workflow-preferences revision. The Chromium fixture verifies exactly three rendered comboboxes by accessible role and name—`Ngôn ngữ transcript`, `Provider notes`, and `Ngôn ngữ đầu ra notes`—and verifies the owner links are visible. The Node fixture verifies that the workflow PATCH sends exactly four fields.

**Design.** The legacy six-field `PUT /api/processing-preferences` remains available. A four-field, version-checked `PATCH` writes the workflow language, provider, and output language. The server reads the selected provider's committed model and effort together and passes them to one workflow-row update. ASR owner persistence updates its ASR choice and version in one transaction. The Automation panel links to the provider and ASR owner panels and reports model availability separately from the saved owner pair. Re-entering Automation refreshes the committed pair through the existing local `GET /api/notes-preferences`, which reads each provider store separately. The workflow read reconciles the revision while preserving local edits.

**Owner saves.** Saving the ASR default updates the next workflow's ASR selection and revision. OpenAI's ordinary `PUT /api/notes-preferences` also updates the next workflow's Notes provider, model, effort, and revision. Antigravity's provider-specific save commits the owner pair. To adopt that pair in a configured workflow, save from Automation. Existing runs retain their pinned recipes and source revisions. Version conflicts return 409 for explicit recovery.

**Evidence.** `tests/test_browser_automatic_processing.py` covers the rendered controls and settings flow. `tests/test_browser_processing_repair.py` and `tests/test_browser_processing_owner_refresh.py` exercise ordered provider responses, local owner reads, and saved workflow state. `tests/web/processing-preferences-core.test.mjs` covers the owner-read and versioned workflow transitions. `tests/test_processing.py` verifies legacy API and pinned snapshot compatibility. [Issue #258](https://github.com/nguyencanhtrung/asr-studio/issues/258).

## #257 — Filter transcript without changing source or draft identity

Transcript search and review navigation belong to the existing `transcript-core` slice.
The view hides unmatched rows without rebuilding an open editor. Generation changes keep
unsaved text under its generation/segment IDs; filter and generation actions emit no writes.
The existing flag/reason semantics remain separate from processing and from any verified-review claim.

Playback reads all segments of the selected generation. Its last explicit source/seek target
keeps the real segment ID, so the view can offer a reachable clear-filter/reveal control when
that row is hidden. Filtering never changes the immutable Notes source or seeks to a visible substitute.
A save or assignment that removes a focused row from the results returns focus to search.
This extends ADR 0010's current core/view boundary; no new runner effect, API or persisted schema.
The generation header keeps a short count summary. In the #283 workspace, completed model,
language, runtime, diarization and review-policy metadata is inside the outer native `ASR · Chi tiết
xử lý` disclosure, with `Chi tiết transcript` and the runtime profile as nested disclosures;
`Chạy lại` stays beside it. Active progress, worker state, failure, cancel and task diagnostics
remain outside that completed metadata, and unavailable model controls stay hidden.
See [frontend transitions](frontend-design.md#1110-transcript), focused transcript/player browser tests,
and the committed [desktop light](evidence/issue-257/hidden-target-1280-light.png),
[desktop dark](evidence/issue-257/hidden-target-1280-dark.png),
[phone light](evidence/issue-257/hidden-target-320-light.png), and
[phone dark](evidence/issue-257/hidden-target-320-dark.png) recovery captures.

## #97 — Attribute quadratic clustering memory and document the RAM budget

**Problem and measured cause.** The historical four-hour composite reached 4.93 GiB runner RSS
([historical source](release/archive/v0.1.0/performance-v0.1.0.md)). Current phase instrumentation
on a public repeated four-hour waveform reaches 4.561 GiB: kernel HWM rises
inside centroid `fast_linkage` after `pdist` creates the condensed distance vector. The
[measurement report](release/diarization-memory.md) links raw per-phase results, model/runtime
hashes and the exact public input recipe. The fixtures differ, so these are not before/after
optimization scores.

**Decision.** Take the issue's documentation alternative and keep speaker clustering unchanged.
Publish provisional budgets of 8 GiB installed RAM and 6 GiB available to the worker for the
four-hour cap; larger ASR footprints or other processes can need more. These are provisioning
decisions, not certified minima for every recording. The report distinguishes cumulative kernel
HWM from sampled RSS and contains no private recording or transcript.

**Trade-offs and follow-up.** Windowed clustering or subsampling would need a speaker identity/merge
design and speaker-quality acceptance. This change adds read-only reproduction tools rather than
altering assignments. Full app/ASR/notes acceptance and representative real-meeting data remain
separate from these memory measurements. Issue [#97](https://github.com/nguyencanhtrung/asr-studio/issues/97).
Tag: performance, operations. Target: `docs/release/diarization-memory.md`, README hardware guidance.

## #239 — Keep interrupted extension captures recoverable

**Problem.** A source that ended during capture (for example a closed meeting tab) marked the
capture interrupted and the client then canceled the server session automatically. Staged chunks
and local audio survived, but finalize required `capture_complete: true` and rejected canceled
sessions, so the recorded part could not reach the library. One observed 69-minute capture ended
this way.

**Design change.** Interruption no longer cancels. The server session stays `receiving`, and
persisted chunks keep uploading. The user chooses **Save recorded part** or **Cancel server
session**. The first choice commits atomically in the extension and the other is refused. Once a
server session exists, the client records the interruption with
`POST .../recording-sessions/{id}/interrupt` (writer epoch and code; idempotent for the same
code). Save finalizes the persisted prefix with `capture_complete: false` and an
`interruption_code` from a fixed set that must equal the recorded one; the server applies the same manifest, chunk-digest and
archive-hash checks, stores `capture_interruption_code` (migration v20), and labels the recording
`interrupted`. The ready handoff creates the workflow in `needs_attention` with waiting reason
`interrupted_recording`; transcript and Notes start only after explicit source adoption. Cancel keeps
the earlier cancel semantics. A complete finalize payload and its hash are unchanged, so earlier
clients keep working; an incomplete finalize without a recorded interruption is still rejected,
and a session that recorded one cannot finalize as complete.

**Trade-offs.** An interrupted session left without a choice holds an active-session slot and its
staged bytes; no TTL is added. Save releases staging after verified archival. Cancel releases the
slot but keeps staged bytes, which still count toward the byte limit until the meeting is deleted. The extension shows the recorded duration as chunk
count × 5 s, an estimate. Existing canceled sessions are not migrated. Issue
[#239](https://github.com/nguyencanhtrung/asr-studio/issues/239).

Tag: architecture, reliability. Targets: `src/asr_studio/extension_ingest.py`,
`src/asr_studio/processing.py`, `extensions/chrome/upload-core.js`, `extensions/chrome/sw.js`.

## Extension upload while recording

**Problem and measured cause.** The client previously retained every chunk until Stop,
then sent chunks sequentially. The server's durable chunk path has a near-fixed cost:
57.5 ms for 16 kB chunks across 600 PUTs, 58.8 ms for 160 kB across 60 PUTs, and
61.8 ms for 960 kB across 10 PUTs; the same 57.6 MB projection was 207 s, 21 s,
and 4 s respectively. Source: the [extension upload timing report](release/extension-upload-timing.md)
(in-process ASGI, NVMe, sequential PUTs).

**Design change.** The client now uses one named 5,000 ms MediaRecorder timeslice,
creates the server session as soon as capture metadata is durable, and streams
persisted chunks while capture is recording or stopping. A Stop race re-reads the
durable capture state before finalize; upload failures leave capture running and
use a retry backoff. Interrupted captures cancel an existing server session while
retaining local bytes; local discard makes one bounded best-effort cancellation.
If a create response is lost after the server commits, interrupted recovery replays the idempotent create and cancels that same session before retaining the local bytes.
The wire contract and server implementation are unchanged. #239 later replaced the
automatic interruption cancel with an explicit Save/Cancel choice (see
[#239](#239--keep-interrupted-extension-captures-recoverable)).

**Before and after.** In the live single-run comparison, both recordings were
about 600 s under the loopback Chromium configuration documented in the [extension
upload timing report](release/extension-upload-timing.md). Before, the recording
was 601.1 s with 590 chunks, 0 chunks on the server before Stop, and 45.68 s from
Stop to receipt. After, the recording was 600.8 s with 120 chunks, 119 chunks on
the server before Stop, and 1.86 s from Stop to receipt. Actual slice sizes and
counts depend on the MediaRecorder stream.

**Trade-offs and rejected options.** A 5-second timeslice bounds the unsaved
interruption tail but can lose more recent audio than a shorter slice. Reducing
server fsync/commit cost per chunk was rejected because it weakens the durable-ACK
contract. A canceled server session keeps its staged chunks until the operator
deletes it; this preserves the server-side pending library entry and makes local
discard safe even when cancellation cannot reach the server.

**Follow-ups.** The single-run live Stop-to-receipt measurement is complete.
Long-duration (multi-hour) and physical-device qualification remain separate
acceptance work. Issue
[#234](https://github.com/nguyencanhtrung/asr-studio/issues/234).

Tag: performance, architecture. Targets: `extensions/chrome/offscreen.js`,
`extensions/chrome/sw.js`, `extensions/chrome/upload-core.js`, and the extension
capture documentation, and [the timing report](release/extension-upload-timing.md).

## Documentation policy

The [release process](release/process.md) defines checks and evidence reuse for new releases.
The former rule to copy entries by tag applied to the v0.1.0 dossier only.

1. Record each new design change in its PR.
2. Update the affected design or operating document.
3. Link detailed measurements from their original report.
4. Record the measured revision and configuration with each result.
5. Place the source link beside each measurement.
6. Keep private data outside public reports.

Release notes contain user changes, upgrade actions, and known limitations.
They link evidence instead of copying this history.
A release does not require every historical benchmark.
The [historical summaries](release/README.md#read-historical-evidence) retain links to the original v0.1.0 reports.

## #255 — Keep New Meeting upload progress actionable on mobile

**Problem.** The New Meeting dialog already had truthful upload and server-checking signals, but the real meter could sit below the scrollable content when a user submitted from the top of a short mobile dialog. The original dropzone was a label containing the file input, which also made the picker interaction and selected-file announcement share an awkward interactive boundary.

**Design change.** Keep the existing reducer/runner phases and effects, but use a native `button[type=button]` dropzone beside the policy-backed hidden file input. Put the noninteractive selected-file copy in the polite live status and keep **Change File** outside it. Move the single existing transfer meter, workflow status, and current cancel/retry/create actions into the sticky footer. During server checking the native progress element is indeterminate and the text reports actual checking/bytes state without inventing a percentage; validation detail remains in the scrollable content region.

**Evidence.** The focused browser command recorded in PR #271 and `tests/test_browser_create_flow.py` cover native keyboard/drag-drop behavior, light/dark mobile geometry, desktop layout, determinate transfer, indeterminate checking, and the held fixture screenshots. The committed fixtures are under `docs/assets/frontend/issue-255/`; the PR body pins all four light/dark desktop/mobile views to the reviewed commit. The reducer transition contract remains documented in `docs/frontend-design.md` §11.5; no phase, effect, API, backend, storage, auth, or extension contract changed.

**Trade-offs and follow-up.** Keeping detail scrollable preserves the existing form without duplicating assertive regions; the footer consumes a small fixed area on short dialogs but keeps status and actions available. Desktop/mobile and light/dark screenshots are generated by the focused browser fixture when `ASR_ISSUE_255_SCREENSHOT_DIR` is set. Broader visual/browser CI remains the delivery gate.

Tag: frontend design, accessibility. Targets: `src/asr_studio/web/shell.html`, `src/asr_studio/web/shell.css`, `src/asr_studio/web/shell.js`, `tests/test_browser_create_flow.py`, `docs/frontend-design.md`.

## 2. Chuỗi xử lý và chỗ mỗi thay đổi tác động

```text
upload
  │
chuẩn hoá — kiểm tra và chuyển audio phía server            (ngoài mốc AC-13)
  │
  ▼ POST /api/tasks: bắt đầu mốc AC-13
ASR — Whisper large-v3, CUDA
  │
diarization — pyannote Community-1, CUDA
  │   nạp model → giải mã đầu vào → diarizing
  │   ◄── [#71] giải mã một lần thành waveform 16 kHz mono; pipeline nhận waveform, không nhận đường dẫn
ghép người nói — căn đoạn ASR với lượt nói
  │
  ▼ transcript sẵn: mốc 1 của AC-13
bấm "Tạo notes" — notes không tự chạy sau transcript (#73)
  │
notes — chia chunk → trích xuất → hợp nhất → kiểm tra → render
  │   ◄── [#72] đầu ra vượt trần → gọi lại với mục tiêu độ dài nhỏ hơn
  ▼ notes sẵn: mốc 2 của AC-13

[#74] bao trùm ASR → notes: ORT_DISABLE_TELEMETRY=1 trong mọi tiến trình con của worker
[#99] đo cả đoạn từ POST /api/tasks tới notes sẵn (không đổi mã)
```

## 3. Các thay đổi đã chuyển vào hồ sơ phát hành

### #74 / PR #91 — Tắt telemetry ONNX Runtime trong tiến trình con của worker

Đã chuyển nguyên mục: [Quyền riêng tư](release/privacy-v0.1.0.md).

### #92 — Kiểm tra egress metadata trong offline smoke

#### Vấn đề

Issue #92 cần một bước smoke có mạng để phát hiện telemetry hoặc đích kết nối ngoài trong lúc
ASR và diarization chạy. Mục đích của bước này là bắt lại kiểu kết nối đã được nêu trong #74 mà
không ghi payload hay gọi provider.

#### Thay đổi thiết kế

- `scripts/offline-smoke.py --check-egress` theo dõi lần phiên âm thật đầu tiên trong network
  namespace của `app` và `worker`. WAV của bước này giữ trần 25 MiB và cho phép thời lượng tới
  1800 giây. Guard yêu cầu khoảng thời gian lớn hơn 8 giây từ quan sát `diarizing` đầu tiên tới
  quan sát `diarizing` cuối cùng. Poll chuyển stage muộn và thời gian dọn helper không được tính.
- `scripts/egress_observer.py` lấy mẫu `/proc/net/tcp*` và `/proc/net/udp*`, kèm PID/process
  metadata khi đọc được, và thu packet metadata bằng AF_PACKET. Nó giữ IP, port, DNS qname, TLS
  SNI, hướng và process metadata trong bộ nhớ hoặc evidence, không giữ payload.
- Policy chỉ tin exact IP của các service thuộc Compose project, exact resolver IP của từng
  container và loopback. Policy không coi mọi private, link-local, reserved, `.local` hoặc
  `.internal` là nội bộ. App listener response được phân biệt với initiated egress.
- DNS request được nhận diện khi đi tới resolver đã xác minh, kể cả khi Docker DNAT đổi port đích
  trước khi packet tới AF_PACKET. DNS response được giữ là inbound UDP. Mọi UDP khác, gồm UDP
  443, vẫn tạo endpoint metadata và đi qua deny policy.
- Mỗi observer chạy trong helper disposable với `--cap-drop ALL` và chỉ thêm `NET_RAW`,
  `SYS_PTRACE` và `DAC_READ_SEARCH`. Helper dùng network/PID namespace của đúng container đích,
  không dùng privileged mode, host PID hoặc host filesystem mount. Vì helper có proc access,
  thiết kế không tuyên bố rằng nó không thể đọc file đích qua `/proc`.
- Khi dừng, helper đọc hết packet đang chờ tới một lần đọc yên lặng, rồi gửi barrier health và
  chờ controller ACK trước khi thoát để chứng minh toàn bộ metadata trước barrier đã tới nơi.
  Capture dừng trước khi task kết thúc hoặc thiếu ACK đều fail.
  Mọi signal và xóa cưỡng bức kiểm tra nhãn ownership của helper trước khi thực hiện.
  Nguồn regression: `tests/test_offline_smoke.py`, `tests/test_egress_observer.py`.
- Bộ lấy mẫu bỏ `TIME_WAIT` đã đóng, không còn process sở hữu; packet capture vẫn giữ SYN.
  Các hàng đã đóng từng làm sample vượt giới hạn reader khi có nhiều HTTP poll. Lỗi stream giữ
  lý do cụ thể và không bị lỗi cleanup che mất. Regression có bảng nhiều hàng `TIME_WAIT`, một
  socket đang hoạt động và trường hợp task/cleanup cùng lỗi.

#### Số giới hạn và nguồn

Các con số dưới đây là guard hoặc giao thức quan sát, không phải benchmark hiệu năng.

| Hạng mục | Giá trị | Nguồn |
| --- | ---: | --- |
| WAV tối thiểu | 2 giây | [`MIN_AUDIO_SECONDS`](../scripts/offline-smoke.py) |
| WAV tối đa của egress path | 1800 giây | [`EGRESS_MAX_AUDIO_SECONDS`](../scripts/offline-smoke.py) |
| Trần file WAV | 25 MiB | [`MAX_AUDIO_BYTES`](../scripts/offline-smoke.py) |
| Diarization stage tối thiểu | lớn hơn 8 giây | [`EGRESS_MIN_DIARIZATION_SECONDS`](../scripts/offline-smoke.py) |
| Chu kỳ lấy mẫu mặc định | 0,2 giây | [`DEFAULT_SAMPLE_INTERVAL`](../scripts/egress_observer.py) |
| App listener của selftest | port 8765 | [`APP_LISTENER_PORT`](../scripts/egress_observer.py) |

Nguồn yêu cầu và giới hạn: [Issue #92](https://github.com/nguyencanhtrung/asr-studio/issues/92),
[`offline-smoke.py`](../scripts/offline-smoke.py), và
[`egress_observer.py`](../scripts/egress_observer.py). Không có số đo throughput, latency hoặc
độ chính xác được suy ra từ bước smoke này.

#### Đánh đổi và phương án đã loại

- Đọc socket table cho process ownership và AF_PACKET cho SYN/DNS/SNI: giữ được attribution và
  kiểm tra capture có nhìn thấy traffic, nhưng vẫn chỉ cung cấp metadata.
- Helper root với đúng ba capability được thêm: đáp ứng proc ownership trong shared PID namespace
  mà không cấp privileged, host PID hoặc host mount. Proc access là một giới hạn bảo mật cần ghi
  rõ, không được che bằng tuyên bố helper chỉ đọc network.
- Strict external deny với allowlist rỗng: phù hợp với smoke không gọi provider và không tạo
  quyết định allowlist động từ DNS hoặc private address. Provider traffic nằm ngoài bước này.
- First-to-last actual `diarizing` observation: số đo là lower bound. Không dùng poll terminal
  hoặc `finish_task` vì chúng có thể kéo dài số đo sau khi diarization đã kết thúc.

#### Giới hạn

TLS chỉ cho phép đọc ClientHello SNI khi handshake và segment cần thiết đều được capture. Observer
không kiểm tra payload mã hóa, certificate hoặc tên phát sinh sau ClientHello. Packet drop,
malformed packet, malformed evidence, process ownership không chứng minh được hoặc helper chết
đều làm smoke fail closed.

#### Liên kết issue/PR

[Issue #92](https://github.com/nguyencanhtrung/asr-studio/issues/92).

#### Tag

Kiến trúc | Quyền riêng tư

#### Tài liệu đích

- `docs/user-guide.md` — invocation, policy, capability và TLS limitation.
- `scripts/offline-smoke.py` — lifecycle và diarization lower-bound guard.
- `scripts/egress_observer.py` — capture, parsing và policy protocol.

### #72 / PR #94 — Phục hồi notes khi đầu ra của provider vượt trần

Đã chuyển nguyên mục: [Pipeline notes](release/notes-v0.1.0.md).

### #71 / PR #98 — Diarization giải mã bản ghi một lần thành waveform 16 kHz

Đã chuyển nguyên mục: [Hiệu năng](release/performance-v0.1.0.md).

### #99 / PR #103 — Đo lại AC-13 trên main sau #71, #72, #74

Đã chuyển nguyên mục: [Hiệu năng](release/performance-v0.1.0.md).

### #104 / PR #109 — Notes một lượt theo context thật của model

Đã chuyển nguyên mục: [Hiệu năng](release/performance-v0.1.0.md), [Pipeline notes](release/notes-v0.1.0.md).

### #17 / PR #112 — Nhật ký runtime và startup mặc định an toàn

Đã chuyển nguyên mục: [Quyền riêng tư](release/privacy-v0.1.0.md), [Kiến trúc runtime](release/runtime-v0.1.0.md).

### #100 / PR #111 — Notes văn phong telegraph, mỗi ý một mục

Đã chuyển nguyên mục: [Pipeline notes](release/notes-v0.1.0.md).

### #115 — Tắt PR Dependabot và xác minh config digest image công khai

#### Vấn đề

Metadata do BuildKit trả về sau khi push image có provenance và SBOM không bảo đảm chứa
`containerimage.config.digest`; gate cũ vì vậy dừng sau khi push thành công. Dependabot cũng
không còn là cơ chế cập nhật dependency được sử dụng trong repository.

#### Nguyên nhân đo được

Gate cũ đọc config digest từ `PUBLISHED_METADATA`, nhưng metadata published thực tế chỉ cung cấp
index/manifest digest và attestations. Việc tra cứu image công khai phải đi qua index rồi child
manifest đúng platform để lấy config descriptor.

Nguồn: `tests/test_published_image_contract.py`, `tests/test_image_config.py` và workflow phát hành.

#### Thay đổi thiết kế

Xóa cấu hình Dependabot để ngăn tạo PR cập nhật version. Helper `scripts/resolve-image-config.py`
dùng token GHCR anonymous, hash-check bytes của index, child manifest và config, bỏ qua descriptor
attestation, rồi yêu cầu đúng một child Linux cho platform. Workflow so sánh config digest công khai
với digest candidate trước các kiểm tra version, schema, revision và smoke; thứ tự publish source
trước image và kiểm tra hai kiến trúc trước khi gắn tag không đổi.

#### Số đo trước và sau

| | Trước | Sau |
| --- | --- | --- |
| Nguồn config digest của gate | metadata published không ổn định | registry index → child manifest → config |
| Số child native được chấp nhận | không xác minh | đúng 1 Linux child |

Nguồn: `tests/test_delivery_contract.py`, `tests/test_image_config.py` và `tests/test_published_image_contract.py`.

#### Đánh đổi và phương án đã loại

- Tra cứu registry anonymous: chịu thêm ba request artifact read-only ngoài token, đổi lại xác minh artifact thực sự đã public.
- Đọc lại metadata BuildKit sau push: loại vì metadata published có thể thiếu config digest khi có SBOM/provenance.
- Giữ Dependabot version updates: loại theo quyết định của issue #115; security alerts không thay đổi.

#### Follow-up

- #115: giữ các test negative cho platform thiếu, trùng, unknown và config sai.

#### Liên kết issue/PR

[Issue #115](https://github.com/nguyencanhtrung/asr-studio/issues/115).

#### Tag

Kiến trúc

#### Tài liệu đích

- `docs/release/runtime-v0.1.0.md` — release publication verification.

### #168 — Đổi mặc định GPU sang Qwen3-ASR và đánh dấu chuỗi lặp

#### Vấn đề

Mặc định GPU cũ là Whisper large-v3. Issue #168 yêu cầu chọn default theo kết quả đo; AC-01 của
#80 cũng cần một tín hiệu duyệt chung cho đoạn lặp, bất kể engine hay người nói.

#### Nguyên nhân đo được

AC-01 của issue #168: hai dạng lỗi của large-v3 được đo riêng và phản ứng khác nhau với cùng
thay đổi. Với câu ngắn,
large-v3 bịa dòng ở 8/27, 12/27 và 6/27 mẫu tương ứng với input as-is, thêm 0,5 giây cuối và thêm 0,5 giây đầu; `no_context` cho đúng các con số đó. Lỗi nhạy với biên input và không được
sửa bởi bất kỳ cấu hình decoder hoặc segmentation nào trong 12 cấu hình đã thử. Với clip dài,
WER của base là 0,789/0,896/0,970 và của `no_context` là 0,246/0,275/0,684 theo forward 0,5
giây, reverse 0,5 giây và forward 2 giây: conditioning là một yếu tố góp phần đo được, nhưng chưa phải toàn bộ. Cơ chế sâu hơn vẫn chưa biết.

| Engine | Dòng bịa, câu ngắn as-is/tail/head | Dòng bịa, clip dài forward/reverse/2 s | Dòng bịa, VIVOS/mixed/English | WER forward 0,5 s | VIVOS | mixed | English |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| large-v3 base | 8/12/6 | 0/7/9 | 0/0/0 | 0,7890 | 0,3572 | 0,6683 | 0,1988 |
| large-v3 `no_context` | 8/12/6 | 0/1/5 | 0/0/0 | 0,2457 | 0,1342 | 0,2670 | 0,0357 |
| Qwen product | 0/0/0 | 0/0/0 | 0/0/0 | 0,0592 | 0,0498 | 0,1456 | 0,0405 |
| PhoWhisper product | 0/0/0 | 0/0/0 | 0/0/0 | 0,0564 | 0,0281 | 0,3641 | 0,1071 |

PhoWhisper thắng ở forward 0,5 giây và VIVOS; `no_context` thắng ở English. Trên ba meeting,
số đoạn trùng liền kề và phần trăm cụm lặp lần đầu lần lượt là: A — base 159/3,0251%,
`no_context` 0/0%, Qwen 1/0,0188%; B — base 76/2,2880%, `no_context` 8/0,5830%, Qwen
2/0,0389%; C — base 67/2,7735%, `no_context` 0/0%, Qwen 0/0%. Phần trăm cụm lặp ở đây dùng một định nghĩa cho cả ba cấu hình, trong cùng phép đo. Khảo sát model không ghi định nghĩa của hai số 4,2 và 5,7, nên không so sánh được với hai số đó. Đoạn 10 phút có số output
khác nhau giữa các lần chạy là base 3, `no_context` 1, Qwen 1, PhoWhisper 3.

Số large-v3 dùng PCM WAV, còn product đưa audio qua AAC normalization; trên cùng clip, điều đó
đổi reverse từ 0,8960 thành 0,1185 và mixed từ 0,6683 thành 0,2945. Vì vậy số v0.2.1 đã công
bố chưa được tái lập đầy đủ. Phép so sánh ban đầu chưa có Whisper small; số đo riêng nằm trong ADR 0011.

Nguồn: [issue #168](https://github.com/nguyencanhtrung/asr-studio/issues/168), [số đo ứng viên model](model-candidates.md#đo-trên-bản-ghi-thật-11-2026).

#### Thay đổi thiết kế

`auto` dùng Qwen3-ASR-1.7B với Transformers và bfloat16 khi runtime profile là CUDA; trên CPU
vẫn dùng Whisper small với int8. `config.py`, Compose, `.env.example`, startup, model prepare,
offline smoke và capture dùng đường dẫn Qwen làm GPU hardware default. Engine được chọn theo
đường dẫn catalog đã resolve: một đường dẫn Whisper large-v3 explicit hoặc task cũ không bị đổi
sang Qwen. Whisper decoder tắt `condition_on_previous_text`; các engine khác không đổi.

Sau alignment, mọi engine được đánh dấu `repeated_segment` khi có run ít nhất ba segment liền
nhau có text giống nhau sau khi casefold, bỏ khoảng trắng và dấu câu. Tất cả thành viên run được
đánh dấu, không phụ thuộc speaker; Qwen không thêm `asr_uncertain` vì không có confidence tương ứng.

#### Số đo trước và sau

Revision/config: phép so sánh product dùng Qwen bfloat16; app dùng batch 4. Số trước là default
GPU và phép đo Whisper app được ghi trong cùng hồ sơ đo; không coi đây là phép đo nhân quả.

| | Trước | Sau |
| --- | --- | --- |
| GPU hardware default | Whisper large-v3 | Qwen3-ASR-1.7B |
| Đỉnh VRAM app | 5554 MiB, Whisper app | 8336 MiB, Qwen batch 4 |
| Model cần stage khi chuyển default | model cũ đã có | Qwen thêm 4.087.646.324 byte (~4,1 GB); `.env` cũ không tự đổi |
| Chuỗi lặp liền kề | chưa có reason chung | `repeated_segment` cho run từ 3 segment |

Nguồn: [issue #168](https://github.com/nguyencanhtrung/asr-studio/issues/168), [model candidates](model-candidates.md#đo-trên-bản-ghi-thật-11-2026).

Bản cài cũ giữ large-v3 nếu file `.env` hiện tại vẫn có `ASR_GPU_MODEL_PATH=/models/whisper-large-v3`;
`.env.example` không tự ghi đè file đó. Muốn chuyển sang Qwen, sửa dòng này thành
`/models/qwen3-asr-1.7b` rồi chuẩn bị model, hoặc chọn Qwen làm model mặc định trong Settings.

#### Đánh đổi và phương án đã loại

- Qwen làm default: tăng khoảng 4,1 GB tải xuống và đỉnh VRAM 8336 MiB, đổi lại kết quả so sánh tốt hơn trên mixed/English; Whisper large-v3 vẫn có thể chọn explicit.
- Giữ large-v3 làm default và chỉ đổi decoder: loại cho default theo kết quả so sánh; thay đổi `condition_on_previous_text` vẫn được giữ như một cải thiện decoder riêng.
- Chỉ đánh dấu segment có cùng speaker: loại vì chuỗi lặp cần được phát hiện độc lập với diarization.

#### Follow-up

- #80: kiểm chứng tín hiệu duyệt chuỗi lặp trên acceptance recordings và tiếp tục quyết định các thay đổi decoder khác.

#### Liên kết issue/PR

[Issue #168](https://github.com/nguyencanhtrung/asr-studio/issues/168), liên quan #80.

#### Tag

Hiệu năng | Kiến trúc

#### Tài liệu đích

- `docs/adr/0011-asr-model-per-run.md` — default theo phần cứng và lựa chọn từng run.
- `docs/user-guide.md` — model mặc định, artifact, VRAM và confidence behavior.
- `docs/backend-contract.md` — semantics của `auto` và task legacy.

### #119 (pha 0 của #118) — ADR và khung reducer/store cho frontend

#### Vấn đề

Frontend (`src/asr_studio/web/`) là JS thuần với state sửa trực tiếp ở khoảng 250 chỗ, chống response cũ bằng các bộ đếm rải rác và không có unit test JS (CI chưa cài Node). Issue #118 chuyển dần sang core thuần; pha 0 dựng nền, chưa chuyển module UI nào.

#### Nguyên nhân đo được

Khoảng 250 lệnh gán state trực tiếp (`history.js` 145, `shell.js` 78, `notes.js` 29), các bộ đếm `loadSeq`/`searchSeq`/`saveSeq`, giao tiếp bằng `CustomEvent` và hàm global; test chỉ có Playwright.

Nguồn: issue #118.

#### Thay đổi thiết kế

`docs/adr/0010-frontend-reducer-core.md` chốt kiến trúc; `src/asr_studio/web/store.js` là ES module không chạm DOM gồm `createStore`, `combine`, `createRunner` (effect `fetch`, `schedule`, `cancel`, latest-wins theo `key`, kết quả mang `meta` để reducer bỏ response cũ). `tests/web/*.test.mjs` chạy bằng `node --test`, nằm trong `scripts/check.sh` và job quality của CI (Node 24, action ghim SHA). File UI hiện có, CSP và hành vi người dùng không đổi; không thêm dependency hay build step.

#### Số đo trước và sau

Điều kiện đo: Node 24.13.0, `node --test 'tests/web/*.test.mjs'`, thời gian wall của các test một lần chạy cục bộ; thời gian chạy trên CI nằm trong log job quality.

| | Trước | Sau |
| --- | --- | --- |
| Unit test JS | 0 | 19 test, dưới 0,1 s |
| Node trong CI | không | Node 24 |

Nguồn: `tests/web/store.test.mjs`, `.github/workflows/pipeline.yml`.

#### Đánh đổi và phương án đã loại

- Store tự viết dưới 150 dòng: không middleware hay devtools, đổi lại không phụ thuộc thư viện.
- Framework hoặc bundler: loại theo phạm vi #118.
- `node --test` nhận glob `tests/web/*.test.mjs`: Node 24 coi đối số thư mục là đường dẫn module nên không dùng `tests/web/`.

#### Follow-up

- Pha 1–5 của #118 chuyển từng module; #117 cần thống nhất thứ tự với pha 1.

#### Liên kết issue/PR

Issue #119; thuộc #118.

#### Tag

Kiến trúc

#### Tài liệu đích

- `docs/release/runtime-v0.1.0.md` — kiến trúc frontend.

### #121 (pha 1 của #118) — dialog tạo cuộc họp chuyển sang reducer

#### Vấn đề

`shell.js` (dialog chọn file, upload, tạo cuộc họp) giữ một object `appState` sửa trực tiếp ở 75 chỗ, trộn logic với DOM, và chống response cũ bằng `runId`/`policyRunId` cùng cờ `startingUpload`. Logic upload, hủy, dọn upload dở và tạo cuộc họp không có unit test, chỉ có Playwright.

#### Nguyên nhân đo được

Đếm lệnh gán `appState.<trường>` (`=`, `+=`, `++`) trong `shell.js` trước pha 1 bằng `grep -cE`: 75 dòng. Số 78 ở #118 là ước lượng gộp thêm hai lệnh `.add`/`.delete` trên `appState.pendingCleanup` và khai báo `appState`; 75 là số dùng cho cột "Lệnh gán state" bên dưới. Các nhánh hủy giữa chừng, lỗi mạng, bấm lặp và thử lại chỉ kiểm được qua trình duyệt thật.

Nguồn: `git show 10162b3:src/asr_en_vi/web/shell.js`; issue #118.

#### Thay đổi thiết kế

- `shell-core.js`: core thuần (`initialState`, `reduce`, `selectView`, chính sách file, kiểm form, thông điệp lỗi). `shell.js` là ES module chỉ render và dispatch (`<script type="module">`, nạp trước các script `defer` chưa chuyển). Mọi id chống response cũ nằm trong state.
- `createRunner` thêm effect `upload` (XHR có tiến độ, hủy, cùng ngữ nghĩa `ok`/`error`/`meta`/latest-wins như `fetch`), `storage` và `navigate`. Upload là effect riêng để #117 chèn bước tách audio trước nó.
- `ApiError`, `requestJson`, `meetingIdFromPath`, `formatMeetingDate`, `sameOriginAudioSource` vẫn công bố trên `window` cho `history.js` tới pha 5.
- Route `/assets/store.js` và `/assets/shell-core.js` có bảo vệ truy cập như asset khác, kèm test.
- Test `tests/web/shell-view.test.mjs` chặn gán vào state, `let`/`var` cấp module và truy cập storage ngoài `readStored` trong view đã chuyển; chạy trong `check.sh` và CI.
- Gộp góp ý pha 0: quy tắc tiền tố `key`, ngữ nghĩa lỗi giữa lượt drain và trong callback `schedule` (ADR 0010, mục 11.2), test hàng đợi bị bỏ khi lỗi, contract test yêu cầu có file `tests/web/*.test.mjs`, Node 24 trong `docs/user-guide.md`.

#### Số đo trước và sau

Điều kiện đo: Node 24.13.0, `node --test 'tests/web/*.test.mjs'`, thời gian wall của các test một lần chạy cục bộ.

| | Trước | Sau |
| --- | --- | --- |
| Lệnh gán state trong `shell.js` | 75 | 0 |
| Unit test JS | 19 | 70, dưới 0,1 s |

Nguồn: `tests/web/shell-core.test.mjs`, `tests/web/store.test.mjs`, `tests/web/shell-view.test.mjs`.

#### Đánh đổi và phương án đã loại

- Đóng dialog gửi DELETE upload dở rồi đóng ngay thay vì chờ DELETE trả lời; DELETE lỗi vẫn được nhớ và thử lại.
- Giá trị đã nhớ (ngôn ngữ, chép lời ngay) được đọc mỗi lần mở dialog, không chỉ lúc tải trang, để giữ hành vi cũ khi storage đổi giữa hai lần mở.
- Hủy rồi đóng khi DELETE treo: id nằm ở `pendingCleanup` từ lúc hủy nên không mất; dialog không bị khóa. Dialog bị trình duyệt tự đóng (Esc lần hai) được state theo kịp qua action `dialog-closed`.
- Render chỉ ghi DOM khi giá trị đổi, để vùng `aria-live` không bị đọc lại.
- Không dùng `combine`: dialog là tính năng duy nhất trên store này tới khi pha sau thêm tính năng thứ hai.

#### Follow-up

- #117 thêm effect tách audio trước `shell/upload`.
- Pha 2–5 của #118.

#### Liên kết issue/PR

Issue #121; thuộc #118.

#### Tag

Kiến trúc

#### Tài liệu đích

- `docs/release/runtime-v0.1.0.md` — kiến trúc frontend.

### #123 (pha 2 của #118) — kết nối ChatGPT và Google dùng chung một core provider

#### Vấn đề

`connections.js` (ChatGPT, nút launcher, hộp thoại) và `antigravity.js` (Google Antigravity) mỗi file giữ một object state sửa trực tiếp, nhân đôi cùng một luồng (tải trạng thái, danh sách model, đăng nhập, poll, hủy, lưu, kiểm tra, ngắt kết nối) và chống response cũ bằng bộ đếm `pollGeneration`, `loadGeneration`, `pollTimer` và cờ `savingModel`, `verifying`, `disconnecting`, `busy`. Luồng đăng nhập, hết hạn, hủy giữa chừng và khôi phục sau tải lại chỉ kiểm được bằng Playwright.

#### Nguyên nhân đo được

Đếm lần gán vào `connectionState.<trường>` trong `connections.js` và `antigravityState.<trường>` trong `antigravity.js` tại 67b8f13 (bỏ chú thích; `=`, `+=`, `++`, `--` hậu tố và tiền tố, gán lồng): 32 + 3 tiền tố + 26 = 61. Cách đếm đầu tiên bằng `grep -c` trên dòng bỏ sót `++x` tiền tố và gán lồng nên ra 56; số đúng là 61. Hai file dài 912 + 461 dòng; chín cặp luồng lặp (tải, bắt đầu đăng nhập, poll, hủy, kết thúc đăng nhập, lưu, kiểm tra, ngắt kết nối, dựng danh sách model).

Nguồn: `git show 67b8f13:src/asr_en_vi/web/connections.js`, `git show 67b8f13:src/asr_en_vi/web/antigravity.js`; issue #118.

#### Thay đổi thiết kế

- `provider-core.js`: core thuần với một reducer cho mọi provider; mô tả provider là dữ liệu (endpoint, kiểu đăng nhập `popup`/`code`, độ trễ poll, hỗ trợ effort, khóa sessionStorage, bảng lỗi, văn bản). Hai provider dùng một store qua `combine`, tạo trong `connections.js` và `antigravity.js` import lại. Cả hai file là ES module chỉ render và dispatch (`<script type="module">`, giữ thứ tự cũ trong `shell.html`).
- `createRunner` thêm effect `open-window` (giữ chỗ cửa sổ rồi chuyển tới URL hoặc đóng), effect `event` (phát `asr:provider-choice-changed` cho `notes.js` đúng các thời điểm cũ) và tham số `now` đóng dấu đồng hồ lên action runner dispatch (hạn hết phiên đăng nhập đi vào reducer dưới dạng dữ liệu).
- Poll qua effect `schedule`; sessionStorage qua effect `storage`; khôi phục đăng nhập dở qua action `provider/boot-restored` mang chuỗi đã lưu.
- Route `/assets/provider-core.js` có bảo vệ truy cập và test asset; `connections.js`, `antigravity.js` thêm vào test asset.
- Gate `tests/web/shell-view.test.mjs` thêm hai view và core mới, mở rộng quy tắc theo góp ý pha 1 (bí danh `store.getState()`, lệnh đổi như `state.list.push`, object cấp module bị sửa), mỗi quy tắc có một ví dụ xấu trong test.
- Bảng trạng thái và chuyển trạng thái của core provider: `frontend-design.md` mục 11.6.

Khác biệt hành vi so với bản cũ (đều nhỏ, ghi để review): Google bỏ qua poll trả lời muộn sau hủy hoặc kết thúc (bản cũ có thể dựng lại phiên đã hủy) và tải trạng thái có id; bấm đăng nhập lặp trong lúc đang khởi động bị bỏ; khi hủy, Google ngừng poll trong lúc chờ DELETE và poll lại nếu hủy lỗi; nút Hủy của ChatGPT khóa tới khi DELETE trả lời; lỗi có câu riêng (cửa sổ đã đóng, URL không an toàn) hiện câu đó ở cả tiếng Anh; dòng chữ giống hệt không ghi lại vào vùng `aria-live`; cuộn tới mục Google không bị hủy bởi lượt tải mới hơn; Google với URL đăng nhập sai hoặc không an toàn giữ login và hiện bảng đăng nhập cùng nút Hủy (bản cũ giữ bảng ẩn, nút Hủy không với tới); ChatGPT bị chặn popup giữ focus ở nút đăng nhập (bản cũ về `body`); sau khi ngắt ChatGPT, ô effort ẩn chỉ còn `default`; nút Hủy ẩn bị `disabled` trước lần đọc đầu của hộp thoại; cuộn tới mục Google lệch khoảng 51 px khi đọc trạng thái lỗi hoặc cần đăng nhập lại (đích vẫn là mục Google).

#### Số đo trước và sau

Điều kiện đo: Node 24.13.0, `node --test 'tests/web/*.test.mjs'`, một lần chạy cục bộ; dòng gán đếm như mục "Nguyên nhân đo được".

| | Trước | Sau |
| --- | --- | --- |
| Lệnh gán state trong `connections.js` + `antigravity.js` | 61 (bản đầu ghi 56) | 0 |
| Bộ đếm và cờ chống response cũ trong view | 8 (`pollGeneration`, `loadGeneration`, `pollTimer` x2, `savingModel`, `verifying`, `disconnecting`, `busy`) | 0 (id trong state của core) |
| Unit test JS | 70 | 133, dưới 0,2 s |
| `connections.js` + `antigravity.js` (dòng) | 1373 | 1358: view 279 + core 1079 (`wc -l`) |

Nguồn: `tests/web/provider-core.test.mjs`, `tests/web/store.test.mjs`, `tests/web/shell-view.test.mjs`.

#### Đánh đổi và phương án đã loại

- Một core cho hai provider thay vì hai core: khác biệt là trường của mô tả (khoảng 20 trường) cộng vài nhánh nhỏ; đổi lại mỗi sửa luồng (badge, lưu, kiểm tra, ngắt kết nối) làm một lần. Phương án loại: một hàm reducer có `if (id === "chatgpt")` rải rác.
- Không thêm file store riêng: store chung nằm ở `connections.js` (module nạp trước) để tránh một route và test asset thừa.
- Đồng hồ vào reducer qua `now` do runner đóng dấu, thay vì `Date.now()` trong reducer hoặc view tự thêm vào từng action.
- Lỗi "trình duyệt tự đóng dialog lúc đang lưu" của pha 1 không sửa ở PR này (không thuộc luồng provider; vẫn mở ở #118).

#### Follow-up

- Pha 3–5 của #118.
- `tr`, `setProp` hiện lặp giữa `shell.js` và `connections.js`; gom khi bỏ global ở pha 5.

#### Liên kết issue/PR

Issue #123; thuộc #118.

#### Tag

Kiến trúc

#### Tài liệu đích

- `docs/release/runtime-v0.1.0.md` — kiến trúc frontend.

### #126 (pha 3 của #118) — `notes.js` chuyển sang reducer

#### Vấn đề

`notes.js` (2093 dòng) giữ một object `state` sửa trực tiếp ở hàng trăm chỗ, trộn logic với DOM và chống response cũ bằng bộ đếm `loadSeq`, `readSeq`, `pollSeq`, `selectionSeq`, `sourceSeq`, bộ hẹn giờ `pollTimer` và cờ `requestInFlight`, `cancelInFlight`, `saveInFlight`, `transcriptionRequestInFlight`. Những luồng khó nhất của tab (response tới sai thứ tự khi đổi cuộc họp, poll cũ, hủy giữa chừng, tạo hoặc lưu lặp, xung đột revision, khôi phục bản nháp) chỉ kiểm được bằng Playwright. Bản nháp và bước task còn được tạo ngay trong lúc render.

#### Nguyên nhân đo được

Đếm lần gán vào `state`, `choice`, `data`, `draft`, `notes` tại 6f1a609 trong `git show 6f1a609:src/asr_en_vi/web/notes.js`, bỏ chú thích, đếm từng lần xuất hiện (không phải dòng): gán và gán kép `<tên>(.trường|[chỉ số])+ (=|+=|-=|*=|/=|++|--)` 121; `++`/`--` tiền tố 3 (`++choice.loadSeq`, `++state.readSeq`, `++state.sourceSeq`); đổi Map/Set `state.<x>.set|delete|add|clear(`, `data.saveInFlight.add|delete(` 12; tổng 136. Mười tên `*Seq`, `*InFlight`, `*Timer` (`cancelInFlight`, `loadSeq`, `pollSeq`, `pollTimer`, `readSeq`, `requestInFlight`, `saveInFlight`, `selectionSeq`, `sourceSeq`, `transcriptionRequestInFlight`). Bản nháp (`revisionDraft`) và bước task (`renderTaskSteps`) còn được tạo và ghi vào state ngay trong lúc render.

Nguồn: `git show 6f1a609:src/asr_en_vi/web/notes.js`; issue #118.

#### Thay đổi thiết kế

- `notes-core.js`: core thuần (`initialState`, `reduce`, `selectView`, `selectSummary`, `hasUnsavedDraft`) cùng các hàm thuần chuyển từ `notes.js` (nhãn, thông báo lỗi theo mã, chuẩn hóa revision, trích dẫn và request chờ, `markdownBlocks`, `sourceReference`, `sourceFromHref`). Thời gian, id ngẫu nhiên (`requestId`), giá trị đã lưu (`stored`), địa chỉ trang (`href`, `origin`) và trạng thái ẩn của trang vào qua action.
- `notes.js`: ES module khoảng 0,5 nghìn dòng, store riêng, render từ `selectView` bằng `setProp`, handler chỉ dispatch. Vị trí trong `shell.html` giữ nguyên (sau `history.js`, trước `connections.js`); `<script type="module">` thay `defer`.
- Effect mới `call` (`key`, `name`, `args`, `ok`, `error`, `meta`) và tham số `calls` của `createRunner`: một cổng cho lệnh tới `history.js` (`setNotesSourceLock`, `setNotesSummary`, `selectTab`, `markNotesSource`, `showNotesSourceTab`, `focusSpeakerCatalog`, `refreshMeeting`, `seekNotesSource`, `playRecording`) và cho clipboard, tải file, `history.replaceState`. Kết quả bất đồng bộ (tua, phát, chép) về thành action; hủy/thay thế theo `key` như `fetch`.
- Poll bằng `schedule`; `localStorage` (chế độ Xem/Viết) và request chờ, ngôn ngữ đầu ra (local + session) bằng `storage`; id request tạo trong view (`crypto.randomUUID`) và vào bằng action `notes/start-clicked`.
- Route `/assets/notes-core.js` có bảo vệ truy cập; `notes.js` và `notes-core.js` thêm vào hai test asset.
- Gate `tests/web/shell-view.test.mjs`: thêm `notes.js` (view) và `notes-core.js` (core); sửa hai điểm mù từ pha 2: `${…}` trong template literal được quét như mã, bí danh lát cắt (`const s = state.x; s.y = 1`) bị bắt; mỗi điểm có ví dụ xấu trong test.
- Bảng trạng thái và chuyển trạng thái: `frontend-design.md` mục 11.7. ADR 0010 thêm effect `call`.

Khác biệt hành vi so với bản cũ (đều nhỏ, ghi để review): request đọc/tải lựa chọn có key riêng nên không bị hủy giữa chừng, response cũ bị bỏ bằng id (như bản cũ); sau khi tạo notes mà máy chủ trả task đã kết thúc ngay, nút "Đang gửi yêu cầu…" tắt trước khi lần đọc lại xong (bản cũ giữ tới khi đọc xong); ô cảnh báo liên kết hỏng chỉ dựng lại khi nội dung đổi (bản cũ dựng lại mỗi lần render, làm vùng `aria-live` đọc lại); nội dung vẫn giống nhau thì không ghi lại vào DOM; request chờ và ngôn ngữ đã lưu được đọc ở mỗi sự kiện context cho cuộc họp chưa có trong state (bản cũ đọc ngôn ngữ một lần, còn request chờ thì đọc lại ở mỗi lần render tới khi thấy); bản nháp và bước task được đối chiếu sau mỗi action thay vì khi render; tóm tắt gửi cho `history.js` chỉ khi context tới hoặc tóm tắt đổi (bản cũ gửi mỗi lần render); lỗi mở nguồn để nút "Tua bản ghi" bị khóa (bản cũ giữ trạng thái trước); vùng `aria-live` trạng thái notes chỉ ghi giá trị cuối (bản cũ ghi hai lần khi đang chép lời hoặc sau lỗi chưa chắc chắn); `markNotesSource` và `seekNotesSource` chạy sau một tick (`schedule` delay 0, action `source-shown`) để view vẽ thẻ nguồn trước, như bản cũ; gõ vào bản nháp render lại đầy đủ nên hộp xung đột ẩn ngay khi phím gõ làm hết xung đột (bản cũ chờ lần render đầy đủ kế tiếp); lưu bị 409 thì cảnh báo xung đột chỉ hiện khi bản mới nhất đã đọc xong (bản cũ không render giữa 409 và lần đọc đó); ô xem trước chỉ dựng lại khi các khối Markdown đổi (khóa JSON), nên ẩn/hiện tab trình duyệt hay một lượt poll không làm mất focus bàn phím trên chip trích dẫn (bản cũ dựng lại mỗi lần render); tên người nói mặc định đi cùng action context (view hỏi `history.js` khi nhận `asr:meeting-context`) thay vì hỏi lúc render, nên người nói mới thêm ở tab Bản ghi (chưa có đoạn nào) chưa vào câu nhắc tới context kế tiếp; render chỉ chạy khi có meeting (bản cũ còn vẽ lại tab ẩn khi trả lời tải/lưu lựa chọn, chép/tải xuống tới sau lúc rời cuộc họp; không thấy được).

#### Số đo trước và sau

Điều kiện đo: Node 24.13.0, `node --test tests/web/*.test.mjs`, một lần chạy cục bộ; lần gán đếm như mục "Nguyên nhân đo được" (`=`, `+=`, `++`/`--` tiền tố và hậu tố, gán lồng) vào `state` và các bí danh của nó (`state`, `choice`, `data`, `draft`, `notes`; tức `state.choice`, `meetingNotes()`, `revisionDraft()`), cộng lệnh `.set/.delete/.add/.clear` trên Map/Set của state: 121 phép gán + 3 tiền tố + 12 lệnh Map/Set = 136 trên `git show 6f1a609:src/asr_en_vi/web/notes.js` bỏ comment. Dòng này đếm cả thay đổi Map/Set, mà số đo của #123 không đếm. Sau: 0 ở `notes.js`, kiểm bằng gate; `notes-core.js` tạo state mới nên không gán tại chỗ.

| | Trước | Sau |
| --- | --- | --- |
| Lần gán/đổi state trong `notes.js` (gồm thay đổi Map/Set) | 136 | 0 |
| Bộ đếm và cờ chống response cũ trong view | 10 | 0 (id trong state của core; `transcriptionRequestInFlight` chỉ còn là tên trường do `history.js` gửi) |
| Unit test JS | 133 | 237 (98 cho core notes, 4 cho runner `call`, 2 thêm cho gate), 0,1 s |
| `notes.js` (dòng) | 2093 | khoảng 2,5 nghìn: view khoảng 0,5 nghìn + core khoảng 1,9 nghìn (`wc -l`) |

Nguồn: `tests/web/notes-core.test.mjs`, `tests/web/shell-view.test.mjs`.

#### Đánh đổi và phương án đã loại

- `history.js` chưa chuyển nên lệnh tới nó đi qua một effect `call` có tên, thay vì thêm một loại effect cho từng lệnh; câu hỏi chỉ đọc (`hasUnsavedTranscriptDrafts` lúc trang đóng, `currentContext` lúc boot, `defaultSpeakerNames` lúc nhận context) view gọi thẳng vì reducer không chờ giá trị trả về tức thời. Tên người nói vào state qua action context: `history.js` phát `asr:meeting-context` khi đổi tên, gán đoạn hay sửa đoạn; thêm người nói thì không, nên tên mới vào câu nhắc ở context kế tiếp.
- Request đọc không bị hủy khi có request mới hơn (key theo id) để giữ hành vi cũ; test Playwright của #12 chờ response thứ nhất đọc xong.
- Tổng số dòng tăng (khoảng 2,5 nghìn so với 2093) vì reducer tạo state mới thay vì gán tại chỗ: đổi lại mọi chuyển trạng thái nằm ở một nơi và test được ngoài trình duyệt.
- Câu "Revision notes mới nhất không khớp." giữ làm hằng `LATEST_MISMATCH`: bản cũ tạo nó rồi hiển thị câu của lỗi 409; bảng tiếng Anh vẫn cần nó.

#### Follow-up

- Lỗi pha 1 còn mở: dialog tự đóng trong lúc lưu (xem comment #118 ngày 2026-10-28); đọc notes của cuộc họp A trả lời muộn (start/cancel/409) làm rơi lần đọc đầu của cuộc họp B vì `readId` dùng chung (đã có ở bản cũ qua `readSeq`; bỏ qua đọc khi `meetingId` khác meeting hiện tại, hoặc stale theo từng meeting); `LATEST_MISMATCH` là chuỗi chết, xóa cùng bản tiếng Anh khi `i18n.js` mở ở pha 5.
- Pha 4–5 của #118; `tr`, `setProp` lặp giữa `shell.js`, `connections.js` và `notes.js`, gom khi bỏ global ở pha 5.
- Góp ý pha 2 còn mở: cuộn tới mục Google trước khi view Google render xong, `gen` trong meta của `POST …/input`, descriptor còn trường không ai đọc, cờ descriptor thực chất là switch theo provider.

#### Liên kết issue/PR

Issue #126; thuộc #118.

#### Tag

Kiến trúc

#### Tài liệu đích

- `docs/release/runtime-v0.1.0.md` — kiến trúc frontend.

### #128 (pha 4a của #118) — điều hướng và thư viện cuộc họp trong `history.js` chuyển sang reducer

#### Vấn đề

Phần điều hướng và thư viện của `history.js` (danh sách, tìm kiếm, lịch, chọn cuộc họp, tab, sửa tên/ngày, xóa) giữ trong object `state` sửa tại chỗ, chống response cũ bằng `loadSeq`, `searchSeq`, `saveSeq` và hai bộ hẹn giờ `searchTimer`, `tabTimer`. Thứ tự response (đổi cuộc họp giữa chừng, tìm kiếm gõ nhanh, lưu rồi đổi cuộc họp, xóa lỗi rồi tải lại) chỉ kiểm được bằng Playwright.

#### Nguyên nhân đo được

Đếm lần gán vào trường điều hướng/thư viện của `state` trong `git show 2819779:src/asr_en_vi/web/history.js`, bỏ chú thích, đếm từng lần xuất hiện (không phải dòng), cùng cách đếm với #126 (tính cả bí danh của `state`): gán và gán kép `<tên>(.trường|[chỉ số])+ (=|+=|-=|*=|/=|++|--)` vào các trường `calendar`, `deletionRequestMeetingId`, `deletionRequestPending`, `draft`, `editorBusy`, `loadSeq`, `meeting` (gồm `state.meeting.transcription =`), `meetings`, `notesCount`, `notesKnown`, `notesSourceLockKnown`, `notesSourceLocked`, `notesTaskStatus`, `query`, `recent`, `results`, `saveSeq`, `searchFailed`, `tab`, `tabTimer`, `total`, `view` = 54, cộng 3 phép gán qua bí danh `draft` của `state.draft` trong `showConflict` (`draft.original.title`, `draft.original.meeting_date`, `draft.version`) = 57; `++` tiền tố 3 (`++state.searchSeq`, `++state.loadSeq`, `++state.saveSeq`); đổi Map `deletionFailures.set|delete(` 3; tổng 63. Các trường task và transcript của `state` (`selectedGenerationId`, `taskPollId`, `transcriptMutation*`, `editingSegment`, …) và các phép gán vào `draft` của bản nháp transcript không được đếm. Năm bộ đếm và bộ hẹn giờ thuộc phần 4a: `loadSeq`, `saveSeq`, `searchSeq`, `searchTimer`, `tabTimer`. Các tên `*InFlight`/`*Timer` còn lại (`taskPollTimer`, `taskRequestInFlight`, `transcriptMutationInFlight`, `transcriptReloadInFlight`, `transcriptionRequestInFlight`) thuộc 4b/4c, giữ nguyên.

Nguồn: `git show 2819779:src/asr_en_vi/web/history.js`; issue #118.

#### Thay đổi thiết kế

- `history-core.js`: core thuần (`initialState`, `reduce`, các selector `selectHeading/Sidebar/Calendar/LockStatus/Editor/Deletion`) cùng hàm thuần chuyển từ `history.js` (ngày và lưới lịch, `meetingIdFromPathname`, chọn thế hệ transcript, tab mặc định). Địa chỉ trang (`pathname`, `search`, `hash`, tab hiện tại) vào qua trường `at` mà view đóng dấu lên mọi action; ngày hôm nay vào qua `history/booted`.
- `history.js`: ES module, một store `combine({history: reduce})`; `render` so sánh với bản đã vẽ và chỉ vẽ phần đổi; handler chỉ dispatch. Phần task (4b) và transcript (4c) còn mệnh lệnh, giữ trong object `legacy`; chúng báo sửa tại chỗ bằng `history/meeting-updated` và tải lại bằng `history/meeting-fetched`.
- Effect mới ở `history.js`: `history/list`, `/search`, `/search-timer`, `/tab-timer`, `/meeting`, `/save`, `/conflict`, `/delete`, và lệnh `address.push` qua `calls`.
- Route `/assets/history-core.js` có bảo vệ truy cập; thêm vào hai test asset. `shell.html` đổi `history.js` sang `type="module"`.
- Gate `tests/web/shell-view.test.mjs`: `history-core.js` vào CORES; `history.js` vào `PARTIAL` (phải là module, miễn quy tắc view cho tới khi 4c xong).
- Bảng trạng thái và chuyển trạng thái: `frontend-design.md` mục 11.8. ADR 0010 thêm một ý: địa chỉ vào core như dữ liệu `at`.

Khác biệt hành vi so với bản cũ (đều nhỏ, ghi để review): danh sách cuộc họp tải lại nhiều lần thì kết quả mới nhất theo id thắng (bản cũ: cái tới sau cùng); xóa ô tìm kiếm hủy luôn hẹn giờ và tìm kiếm đang chạy; lịch vẽ lại ngay khi danh sách về, còn thanh bên chờ kết quả tìm kiếm; `aria-current` ở thanh bên theo view ngay, `repaintSidebar` của phần cũ chỉ dựng lại khi dữ liệu đổi; tên và ngày đang sửa nằm trong state (sự kiện input), giá trị DOM đi kèm khi gửi; promise của `loadMeeting` trả `false` ngay lúc bị thay thế (bản cũ: khi response cũ tới); hộp thoại xóa hiện lỗi khi tải lại kết thúc hoặc bị thay; cài cuộc họp tạo bản sao đã gộp (bản cũ sửa object nhận về); phản hồi lưu không phải object tính là lỗi; tab chỉ vẽ lại khi đổi; ngày tính bằng số học ngày dân sự (cùng kết quả cho năm 1000–9999); focus bàn phím trên link ở sidebar được giữ khi danh sách dựng lại (bản cũ rơi về `body` khi tải xong hoặc làm mới danh sách); sau khi xóa thất bại, nút xác nhận tắt tới khi tải lại xong kể cả khi gõ lại tên (bản cũ bật lại nếu gõ lại tên); lần lưu metadata cũ của cuộc họp đã rời bị hủy khi lưu cuộc họp khác (khóa `history/save`, bản mới nhất thắng). Giữ như cũ: nút "Xóa ngày" gán `value` trực tiếp để bỏ ngày nhập dở; làm mới cùng cuộc họp vẽ tab trước khi báo `asr:meeting-context` cho `notes.js`, để focus tiêu đề nguồn không rơi vào panel đang ẩn. Số lần `asr:meeting-context` mỗi lần tải giữ 4.

#### Số đo trước và sau

Điều kiện đo: Node 24.13.0, `node --test tests/web/*.test.mjs`, một lần chạy cục bộ; lần gán đếm như mục "Nguyên nhân đo được": 57 phép gán (54 + 3 qua bí danh) + 3 tiền tố + 3 lệnh Map = 63 trên `git show 2819779:src/asr_en_vi/web/history.js` bỏ comment. Sau: 0 trong mã 4a của `history.js` (mọi thay đổi điều hướng/thư viện đi qua `reduce`); còn 1 phép gán ở cầu nối 4b/4c (`editTranscription` ghi `meeting.transcription` vào cuộc họp của store) và các sửa tại chỗ phần tử thế hệ transcript (`generation.source_version`, `item.text`, danh sách người nói), mà số đếm trước không tính; hết khi 4b/4c chuyển. `history-core.js` tạo state mới nên không gán tại chỗ.

| | Trước | Sau |
| --- | --- | --- |
| Lần gán/đổi state điều hướng/thư viện trong `history.js` (gồm Map) | 63 | 0 ở mã 4a; 1 ở cầu nối 4b/4c |
| Bộ đếm và bộ hẹn giờ chống response cũ ở phần 4a | 5 | 0 (id trong state của core) |
| Unit test JS | 237 | 314 (77 cho core history) |
| `history.js` (dòng) | 4295 | khoảng 4,8 nghìn: view và phần cũ 3857 + core 972 (`wc -l`) |

Nguồn: `tests/web/history-core.test.mjs`, `tests/web/shell-view.test.mjs`.

#### Đánh đổi và phương án đã loại

- Phần 4b/4c đọc state qua `legacy` và `nav()` chỉ để đọc; chúng sửa meeting tại chỗ rồi báo `history/meeting-updated` (chỉ nhận nếu đúng object store đang giữ; `editTranscription` truyền chính object nó vừa sửa, nên bản cầm từ trước một `await` bị bỏ qua). Đây là cầu nối tạm tới khi 4b/4c chuyển.
- `history.js` chưa vào gate view (VIEWS) vì còn mã 4b/4c mệnh lệnh; vào ở 4c.
- Chuỗi "Không thể tải dữ liệu cuộc họp." giữ làm giá trị dự phòng: `i18n.js` chưa mở và `test_i18n` đòi mọi mục catalog xuất hiện dạng `t("…")`.
- Tổng số dòng tăng vì reducer tạo state mới thay vì gán tại chỗ: đổi lại mọi chuyển trạng thái nằm ở một nơi và test được ngoài trình duyệt.

#### Follow-up

- 4b (task) và 4c (transcript) của #118, rồi `history.js` vào VIEWS; bỏ `legacy` và `history/meeting-updated`.
- Chuỗi dự phòng chết ở trên xóa cùng bản tiếng Anh khi `i18n.js` mở ở pha 5.

#### Liên kết issue/PR

Issue #128; thuộc #118.

#### Tag

Kiến trúc

#### Tài liệu đích

- `docs/release/runtime-v0.1.0.md` — kiến trúc frontend.

### #130 (pha 4b của #118) — task phiên âm trong `history.js` chuyển sang reducer

#### Vấn đề

Phần task phiên âm của `history.js` (bắt đầu, hủy, poll tiến độ, request id chờ ở sessionStorage, ngôn ngữ, lỗi task, chẩn đoán) chạy mệnh lệnh trên object `legacy`, với hẹn giờ `taskPollTimer`, cờ `taskRequestInFlight` và chống response cũ bằng so sánh `taskPollId` với `nav().meeting`. Thứ tự response (poll tới sau khi rời cuộc họp, bắt đầu hoặc hủy bị lỗi mạng, hủy giữa chừng, bấm lặp, khôi phục request chờ sau tải lại, đổi nhịp khi trang ẩn) chỉ kiểm được bằng Playwright.

#### Nguyên nhân đo được

Đếm trên `git show e9b3e50:src/asr_en_vi/web/history.js` bỏ chú thích, cùng cách đếm với #126 và #128 (từng lần xuất hiện, không phải dòng): 7 trường task của `legacy` (`taskPollTimer`, `taskPollId`, `taskRequestInFlight`, `pendingTaskRequestId`, `transcriptionLanguageMeetingId`, `transcriptionLanguageSelection`, `taskRequestError`) được gán 18 lần (`legacy.<trường> =`: `taskRequestError` 5, `taskPollTimer` 3, mỗi trường còn lại 2) và đọc/gán tổng cộng 42 lần; hai tên `*Timer`/`*InFlight` của phần task (`taskPollTimer` 9 lần xuất hiện, `taskRequestInFlight` 7). `transcriptionRequestInFlight` (2 lần) là tên trường hợp đồng gửi cho `notes.js`, giữ nguyên.

Nguồn: `git show e9b3e50:src/asr_en_vi/web/history.js`; issue #118, #130.

#### Thay đổi thiết kế

- `task-core.js`: core thuần (`initialState`, `reduce`, `selectTask`, `selectRuntime`, `selectRequestBusy`, `displayedLanguage`, `diagnosticCommand`). Id request mới, nhịp ẩn/hiện của trang, chuỗi sessionStorage và khóa tự chạy vào qua action; ghi sessionStorage và xóa khóa tự chạy bằng effect `storage`; poll bằng `schedule` + `fetch`; sao chép lệnh chẩn đoán bằng effect `call`.
- Lát `task` cùng store với `history` (`combine({history, task})`). Đối tượng task ở lại trong cuộc họp của `history-core`; bốn action `task/poll-loaded`, `task/start-succeeded`, `task/cancel-succeeded`, `task/refresh-loaded` do cả hai lát xử lý (`history-core` đặt task vào cuộc họp mới tạo, không sửa tại chỗ). View đóng dấu mọi action bằng `shown` (cuộc họp lát history đang giữ, kể cả ở trang chủ hoặc khi cuộc họp khác đang tải) như `at`, và đổi `legacy.rev`, `readyRev` của `history-core` thành `task/meeting-left`, `task/meeting-ready`.
- `history.js`: bỏ 7 trường task khỏi `legacy`, bỏ `editTranscription`, `startTaskPolling`, `pollTask` và các hàm request id; `renderTranscription` chỉ đọc `selectTask`. `history-core.js` thêm bốn case dùng chung và xuất `failureOf`; cuộc họp nhận task mang khóa nguồn notes như đã báo (`notes-core` chỉ đọc lại `notes_source_locked` khi nhận object cuộc họp mới, mà object nay đổi mỗi lượt poll). Thanh bên chỉ vẽ lại khi id cuộc họp mở đổi; "Tải lại bản mới nhất" bỏ kết quả theo `installRev` thay vì so object cuộc họp (object nay đổi mỗi lượt poll, nên so object sẽ bỏ nhầm khi đang chạy task).
- Route `/assets/task-core.js` có bảo vệ truy cập; thêm vào hai test asset. Gate `shell-view.test.mjs`: `task-core.js` vào CORES.
- Bảng trạng thái và chuyển trạng thái: `frontend-design.md` mục 11.9. ADR 0010 thêm một ý về `shown` và action dùng chung giữa các lát. Không thêm loại effect.

Khác biệt hành vi so với bản cũ (đều nhỏ, ghi để review; đã đối chiếu từng ý với `git show e9b3e50`): chỉ một lần đọc poll chạy cho mỗi task (bản cũ: `visibilitychange` hoặc cuộc họp tải lại giữa lúc đọc đặt thêm timer, hai lần đọc có thể chồng nhau); request poll bị hủy khi rời cuộc họp (bản cũ để chạy rồi bỏ kết quả); nút Hủy giữ tắt tới khi yêu cầu hủy xong (bản cũ: lượt poll kế tiếp vẽ lại và bật nút, bấm được lần hai); câu trả lời bắt đầu hoặc hủy tới sau khi một cuộc họp khác đã tải xong không đổi cuộc họp đang hiện (ở trang chủ hoặc khi cuộc họp khác đang tải thì như bản cũ: câu trả lời áp vào cuộc họp history còn giữ và poll chạy tới khi task kết thúc; bản cũ sửa object cuộc họp cũ, đặt `taskPollId` và timer cho cuộc họp không còn hiện, và với lỗi bắt đầu ghi một dòng lên trạng thái của cuộc họp khác), nhưng request chờ vẫn được rút; lỗi của yêu cầu gắn với cuộc họp của nó (bản cũ: một biến chung hiện ở mọi cuộc họp tới khi có bắt đầu hoặc hủy thành công); ô ngôn ngữ nhớ lựa chọn của người dùng, không nhớ giá trị vừa vẽ (bản cũ ghi lại giá trị đang hiện mỗi lần vẽ); request chờ đọc từ sessionStorage một lần khi cuộc họp tải xong (bản cũ: mỗi lần vẽ khi bộ nhớ chưa có của cuộc họp đó); dòng "mất kết nối", "không tải được transcript mới" và kết quả sao chép giữ tới sự kiện task kế tiếp, khi lần tải lại cuộc họp xong hoặc khi rời cuộc họp (khi mở lại cùng cuộc họp, bản cũ xóa ngay lúc bấm; bản cũ: tới lần vẽ transcript kế tiếp, do bất kỳ nguyên nhân); body 2xx không phải object là lỗi rõ ràng (bản cũ: khi bắt đầu, `TypeError` hiện chữ lỗi của JS ở khối lỗi; khi hủy, task bị gỡ khỏi cuộc họp, nút Bắt đầu hiện và poll dừng, không báo lỗi; khi poll, task rỗng được vẽ rồi dòng "mất kết nối"); khóa tự chạy mà `removeItem` bị chặn thì vẫn chạy đúng một lần (bản cũ: không chạy); nút Hủy vẽ lại khi bấm nên `asr:meeting-context` có thêm một lần (cùng nội dung) lúc bấm hủy và lúc sao chép lệnh; thanh bên không còn dựng lại khi cuộc họp cùng id được thay bằng object mới (người dùng không thấy). Chuỗi `asr:meeting-context` phát cho `notes.js` khác ở số lần, giá trị cuối giống hệt; mỗi lần thêm là một lần `notes.js` đọc lại notes (`GET …/notes`): lúc bắt đầu phát `{inflight true, task trước đó}` rồi `{false, task nhận}` (bản cũ: thêm `{true, task nhận}` ở giữa); poll tới `succeeded` (có đọc lại cuộc họp) phát 3 lần (bản cũ 4), tới `canceled` như cũ; tải cuộc họp khôi phục request chờ từ sessionStorage thêm 1 lần; mở lại cuộc họp đang có dòng "mất kết nối", "không tải được transcript mới" hoặc kết quả sao chép thêm 1 lần; hủy lỗi hoặc thành công thêm 1 đến 2 lần, trước câu trả lời vẫn mang task cũ; bấm sao chép lệnh chẩn đoán phát 1 lần; lần poll hoặc đọc lại thất bại cũng phát, nên khi máy chủ mất kết nối, lần đọc notes kèm theo cũng lỗi và tab Notes hiện lỗi đọc tới lượt poll tốt kế tiếp (bản cũ: không phát, tab Notes không đổi). Tải lại cuộc họp giữa lúc task chạy (không có request chờ) như cũ. Giữ như cũ: nhịp 1000/3000 ms, thử lại 3000 ms, `transcriptionRequestInFlight` giữ `true` tới khi đọc lại cuộc họp xong, `asr:meeting-context` cho `notes.js` giữ hình dạng và thời điểm sau mỗi lần vẽ task.

#### Số đo trước và sau

Điều kiện đo: Node 24.13.0, `node --test tests/web/*.test.mjs`, một lần chạy cục bộ; lần gán đếm như mục "Nguyên nhân đo được". Sau: 0 trường task trong `legacy`, 0 tên `taskPollTimer`/`taskRequestInFlight` trong `history.js` (cùng biểu thức chính quy trên bản hiện tại); `selectRequestBusy` thay cho cờ.

| | Trước | Sau |
| --- | --- | --- |
| Lần gán trường task của `legacy` | 18 | 0 |
| Tên `*Timer`/`*InFlight` của phần task trong `history.js` | 2 (16 lần xuất hiện) | 0 |
| Unit test JS | 314 | 399 (85 cho core task), 0,1 s |
| `history.js` (dòng) | 3857 | 3588 |
| `history-core.js` (dòng) | 972 | 998 (`wc -l`) |
| `task-core.js` (dòng) | 0 | 501 (`wc -l`) |

Nguồn: `tests/web/task-core.test.mjs`, `tests/web/shell-view.test.mjs`.

#### Đánh đổi và phương án đã loại

- `shown` đóng dấu lên mọi action thay vì để lát `task` giữ bản sao của cuộc họp: một bản sao sẽ lệch khỏi `meeting.transcription.task` mà `history-core` giữ và `notes.js` đọc. Đổi lại mỗi action mang thêm một object nhỏ; reducer test dựng nó bằng một hàm cùng hình dạng.
- `legacy.rev` và `readyRev` đổi thành action trong view vì `history-core` không phát được action; phản ứng trực tiếp trên `history/meeting-requested` buộc `task-core` lặp lại phép chọn cuộc họp (địa chỉ, `popped`, `hash-changed`).
- Yêu cầu bắt đầu, hủy và đọc lại cuộc họp không bị hủy khi rời cuộc họp (server đã nhận; hủy giữa đường làm mất câu trả lời, nên request chờ rút chậm); khóa `task/start` dùng chung vì cờ cũ cũng dùng chung.
- Chữ trạng thái theo từng status và bảng nhãn giai đoạn ở lại view (`TASK_STAGES` còn được test tương thích đọc từ `history.js`).

#### Follow-up

- 4c (transcript) của #118, rồi `history.js` vào VIEWS; bỏ `legacy`, `editTranscription` đã bỏ ở 4b, còn `history/meeting-updated` cho transcript.
- Chuỗi "Chưa xác nhận được việc nhận tác vụ…" không còn hiện (dòng trạng thái giữ "Bản ghi đã lưu…" như bản cũ); `history.js` giữ nó làm literal chết để `test_i18n` không báo mục dư: xóa literal và bản tiếng Anh khi `i18n.js` mở ở pha 5.

#### Liên kết issue/PR

Issue #130; thuộc #118.

#### Tag

Kiến trúc

#### Tài liệu đích

- `docs/release/runtime-v0.1.0.md` — kiến trúc frontend.

### #132 (pha 4c của #118) — sửa transcript trong `history.js` chuyển sang reducer

#### Vấn đề

Phần sửa transcript của `history.js` (chọn generation, trình sửa đoạn và đổi tên người nói, bản nháp theo generation, bốn lần ghi, xung đột 409 và "Tải lại bản mới nhất", dòng trạng thái và focus sau khi ghi) chạy mệnh lệnh trên 12 trường của object `legacy`, với cờ `transcriptMutationInFlight`, `transcriptReloadInFlight`, và sửa trực tiếp object cuộc họp trong store (`item.text = …`, `generation.source_version = …`, rồi `history/meeting-updated`). Thứ tự response (ghi tới sau khi cuộc họp được làm mới, đổi cuộc họp giữa lúc ghi, 409, bấm lưu lặp, bản nháp sống qua lần tải lại) chỉ kiểm được bằng Playwright.

#### Nguyên nhân đo được

Đếm trên `git show ee95686:src/asr_en_vi/web/history.js` bỏ chú thích (cùng cách đếm với #130: từng lần xuất hiện, `\b<tên>\b`; "gán" là `legacy.<trường> =` không phải `==`): 12 trường transcript của `legacy` (`selectedGenerationId`, `currentGenerationId`, `transcriptMutationInFlight`, `transcriptMutationFocus`, `…FocusAfter`, `…FocusDescriptor`, `transcriptMutationStatusDescriptor`, `transcriptMutationError`, `transcriptReloadInFlight`, `transcriptDrafts`, `editingSegment`, `renamingSpeaker`) có 134 lần xuất hiện, trong đó 32 lần gán (`transcriptDrafts` là `Map` sửa bằng `.set`/`.delete`, không đếm là gán); tên `*InFlight` của phần transcript: `transcriptMutationInFlight` (20 lần), `transcriptReloadInFlight` (8), `setTranscriptMutationInFlight` (hàm). `transcriptionRequestInFlight` là tên trường hợp đồng gửi cho `notes.js`, giữ nguyên.

Nguồn: `git show ee95686:src/asr_en_vi/web/history.js`; issue #118, #132.

#### Thay đổi thiết kế

- `transcript-core.js`: core thuần (`initialState`, `reduce`, `navigation`, `displayed`, `draftOf`, `fieldValue`, `hasUnsavedDrafts`, `speakerAddReady`, `awaitsLatestReload`). Bản nháp là object thường, không sửa tại chỗ; id lần ghi là bộ đếm trong state (không `crypto`); chữ gõ, giá trị ô chọn và hai descriptor của điều khiển đang dùng vào qua action; vị trí focus sau khi ghi là `focus {rev, mode, target, from}`; các bước DOM bản cũ làm theo thứ tự là hàng đợi `ops` mà view chạy rồi xác nhận (`transcript/painted`).
- Lát `transcript` cùng store với `history` và `task` (`combine({history, task, transcript})`). Câu trả lời của lần ghi là **một** action, `transcript/mutation-succeeded`, do cả hai lát xử lý: `history-core` đặt giá trị vào cuộc họp mới tạo (`applyFieldAnswer`, `applySpeakerAdded`, xuất ra để lát transcript tính cùng kết quả), không sửa tại chỗ. `transcript/reload-loaded` cũng vậy. View đóng dấu `shown` thêm `meeting`, `view`, `installRev`, và đổi `installRev` thành `transcript/meeting-installed`, `legacy.rev` (đổi cuộc họp) thành `transcript/meeting-switched`.
- `history.js`: bỏ 12 trường khỏi `legacy` (còn `notesSourceSegmentId` của 4d), bỏ `reportMeeting`, `history/meeting-updated`, mọi hàm lưu/mở/đóng trình sửa/tải lại/đối chiếu bản nháp; còn lại hàm dựng DOM, `runTranscriptOp` (chạy `ops`), `moveTranscriptFocus`, `paintTranscript`, `mutationFacts` và các handler chỉ dispatch. Sao chép bản nháp là effect `call transcript.copy`. `history-core.js` thêm `answerOf`, `applyFieldAnswer`, `applySpeakerAdded`, `isRecord` (core transcript dùng chung) và hai case dùng chung; cuộc họp nhận câu trả lời mang khóa nguồn notes như đã báo (như `takeTask`).
- Route `/assets/transcript-core.js` có bảo vệ truy cập; thêm vào hai test asset. Gate `shell-view.test.mjs`: `transcript-core.js` vào CORES.
- Bảng trạng thái và chuyển trạng thái: `frontend-design.md` mục 11.10, kể cả lỗi, xung đột và response cũ. ADR 0010 thêm một ý về lệnh vẽ là dữ liệu. Không thêm loại effect.

Khác biệt hành vi so với bản cũ (đều nhỏ; đã đối chiếu từng ý với `git show ee95686`): cuộc họp nhận giá trị đã lưu là object mới, không phải object sửa tại chỗ (bản cũ: `item.text = serverValue` trong `applyTranscriptMutationResult`), nên `notes.js` nhận object cuộc họp mới trong `asr:meeting-context` sau lần lưu (khóa nguồn notes giữ như đã báo; thêm người nói vẫn không báo `notes.js`, như cũ); dòng trạng thái chung chỉ được ghi khi chữ đổi (bản cũ ghi lại cùng chữ "Đang lưu…" ở mỗi lần đồng bộ điều khiển); nút "Thêm vào transcript hiện tại" cho một bản nháp đã mất không làm gì (bản cũ: `TypeError` ở `draft.value`, không bắt); ô tên người nói mới được core theo dõi bằng sự kiện `input` (bản cũ so với DOM lúc có kết quả): khác chỉ khi giá trị ô đổi mà không có sự kiện `input`; chữ báo kết quả sao chép ghi vào bản duyệt khớp generation, trường và mục (bản cũ: bản duyệt của nút bấm), khác chỉ khi hai bản duyệt cùng một bản nháp hiện cùng lúc (không xảy ra: bản duyệt trong bảng khôi phục chỉ có cho generation khác generation đang xem); việc chuyển nút tải lại giữa khối lỗi và trình sửa chạy khi đổi trạng thái mở/đóng, kể cả khi hàng không có trong DOM (bản cũ: bỏ qua nếu hàng không có); sau khi cài cuộc họp, phần transcript vẽ ở lượt dispatch kế tiếp (cùng đồng bộ), sau khi bản nháp được đối chiếu (bản cũ: đối chiếu rồi vẽ trong cùng lượt); bấm Lưu liên tiếp khi đang bận, trả lời cũ sau khi đổi cuộc họp và đổi generation hoạt động như cũ (đã kiểm bằng test Playwright hiện có). Các khác biệt còn lại, đều đã đối chiếu với `git show ee95686`:

- Lỗi cũ được sửa: đổi tên người nói khi một câu trả lời poll của tác vụ hoặc một lần tải lại cùng cuộc họp thay object cuộc họp trong lúc lần đổi tên đang bay làm `applyTranscriptMutationResult` ném `ReferenceError: item is not defined` (`item` khai báo `const` trong khối `if (generation) {}` ở trên, dùng ngoài khối, `history.js:1252` của bản cũ): bản cũ hiện lỗi đó ở dòng báo và dòng trạng thái chung, giữ ô đổi tên mở, bản nháp đã bị bỏ, không hiện "Đã lưu tên người nói."; bản mới cập nhật nhãn và hiện "Đã lưu tên người nói.".
- Thân phản hồi 2xx không phải object (chuỗi, `null`, mảng, số) là lần ghi lỗi ở cả hai lát, với chữ mặc định của từng loại ("Không thể lưu đoạn transcript.", "Không thể lưu tên người nói.", "Không thể lưu người nói.", "Không thể thêm người nói."); bản nháp và trình sửa giữ, trừ lựa chọn người nói (bản nháp bỏ như mọi lần lựa chọn lỗi). Bản cũ: với `null` hoặc thân không phải JSON, báo lỗi bằng chữ của `TypeError` do trình duyệt sinh (`result.text` trên `null`); với chuỗi, mảng hoặc số JSON, chạy nhánh thành công: không áp giá trị (phiên bản 0), bỏ bản nháp, đóng trình sửa về chữ cũ và báo chữ thành công của loại đó ("Đã lưu.", "Đã lưu tên người nói.", "Đã thêm người nói.", "Đã lưu lựa chọn người nói." với ô chọn về người nói cũ). Bản mới không phát `asr:meeting-context` cho trường hợp này (bản cũ: 1 lần với chuỗi, mảng hoặc số, trừ thêm người nói).
- "Tải lại bản mới nhất" thành công gửi 2 sự kiện `asr:meeting-context` (bản cũ 3: `meetingInstalled` vẽ lại và báo, rồi `renderTranscription` tường minh báo thêm một lần); payload như cũ, mỗi sự kiện là một lượt đọc của `notes.js`.
- Sau 409 của lựa chọn người nói, dòng trạng thái chung kết thúc bằng chữ xung đột; bản cũ kết thúc bằng "Thay đổi transcript đã hoàn tất." vì lần dựng lại bắt buộc chạy `syncTranscriptMutationControls` khi còn đang ghi và viết "Đang lưu…" đè lên chữ xung đột. Giữ hành vi mới.
- Cuộc họp hiện tại bị xóa khi một lần lưu đang bay: bản nháp đã lưu bị bỏ như cũ, kể cả tên người nói thêm (`hasUnsavedTranscriptDrafts()` là false); dòng trạng thái chung đọc "Thay đổi transcript đã hoàn tất." thay vì chữ thành công của bản cũ ("Đã lưu." cho chữ đoạn, "Đã lưu tên người nói." cho tên, "Đã thêm người nói." cho thêm và thêm lại); lựa chọn người nói như cũ (bản cũ đã trả về sớm và đọc "Thay đổi transcript đã hoàn tất."). Dòng này được ghi ngay vào view cuộc họp đang ẩn, như cũ.
- Mỗi lần kết quả được báo, dòng trạng thái chung được ghi lại kể cả khi chữ giống lần trước ("Không có thay đổi." hai lần liền, từ chối phiên bản lặp lại), như bản cũ, nên vùng aria-live đọc lại; chỉ "Đang lưu…" và các lần đồng bộ điều khiển không ghi lại cùng chữ.
- Lựa chọn người nói chỉ ghi dòng trạng thái chung, không ghi dòng `p.segment-edit-status` của hàng (bản cũ: descriptor `speaker-assignment` không có dòng đích).
- Đồng bộ điều khiển (`syncTranscriptMutationControls`) chạy khi lát transcript đổi, không chạy ở lượt vẽ mà lát không đổi (mỗi giây poll của tác vụ); các lần dựng lại hàng/chip/generation vẫn tự đồng bộ. Bản cũ chỉ đồng bộ khi vẽ khóa nguồn, tải lại bản mới nhất, dựng lại hàng hoặc chip, và khi bắt đầu/kết thúc một lần ghi; bản mới đồng bộ nhiều lần hơn (cả mỗi phím gõ), không thấy được vì kết quả chỉ phụ thuộc state.
- Mỗi phím gõ trong trình sửa chạy 2 dispatch (`transcript/draft-typed`, rồi `transcript/painted` vì mỗi lần nhớ bản nháp có một lệnh `review`) và 2 lượt vẽ, không đổi DOM ngoài bản duyệt bản nháp; ô thêm người nói thêm 1 dispatch và 1 lượt vẽ mỗi phím (`transcript/add-name-typed`). Bản cũ không dispatch gì khi gõ.
- Sao chép bản nháp dùng một khóa effect `transcript/copy` (mới nhất thắng): sao chép bản nháp thứ hai trước khi lần đầu xong thì bản duyệt đầu không nhận "Đã sao chép bản nháp." (bản cũ ghi cả hai); không xảy ra trong thực tế vì clipboard trả lời trong vài ms.

#### Số đo trước và sau

Điều kiện đo: Node 24.13.0, `node --test 'tests/web/*.test.mjs'`, một lần chạy cục bộ; lần xuất hiện và lần gán đếm như mục "Nguyên nhân đo được".

| | Trước | Sau |
| --- | --- | --- |
| Lần xuất hiện của 12 trường transcript của `legacy` trong `history.js` | 134 | 0 |
| Lần gán các trường đó | 32 | 0 |
| Tên `*InFlight` của phần transcript trong `history.js` | 3 (40 lần xuất hiện) | 0 |
| Unit test JS | 399 | 466 (62 cho core transcript) |
| `history.js` (dòng) | 3588 | 2748 |
| `history-core.js` (dòng) | 998 | 1095 (`wc -l`) |
| `transcript-core.js` (dòng) | 0 | 817 (`wc -l`) |

Nguồn: `tests/web/transcript-core.test.mjs`, `tests/web/history-core.test.mjs`, `tests/web/shell-view.test.mjs`.

#### Đánh đổi và phương án đã loại

- `ops` là hàng đợi trong state thay vì view so hai state rồi suy ra DOM: bản cũ sửa DOM từng bước (thay một hàng, giữ trình sửa đang mở và con trỏ, cập nhật nhãn mà không dựng lại) và so hai state không tái hiện được thứ tự đó mà không dựng lại hàng đang gõ. Đổi lại state mang cả việc vẽ chờ xác nhận.
- `shown.meeting` là cả object cuộc họp, không phải bản sao các generation: core cần so với cuộc họp lúc gửi (`mutation.meeting`) để biết trang đã được làm mới trong lúc ghi; một bản sao sẽ lệch khỏi cuộc họp `history-core` giữ.
- Lát chỉ vẽ khi đã đồng bộ với cuộc họp cài, nên mỗi lần cài có một lượt vẽ trễ (cùng một lượt dispatch) trước khi transcript hiện; đổi lại bản nháp luôn được đối chiếu trước khi vẽ như bản cũ.
- Lựa chọn generation tính lại từ cuộc họp ở mỗi action (`navigation`), nhớ `lastCurrent` thay vì `legacy.currentGenerationId` gán lúc vẽ.

#### Follow-up

- 4d (theo dõi phát, cuộn tay, đánh dấu và tua nguồn notes), rồi `history.js` vào VIEWS; bỏ `legacy`.

#### Liên kết issue/PR

Issue #132; thuộc #118.

#### Tag

Kiến trúc

#### Tài liệu đích

- `docs/release/runtime-v0.1.0.md` — kiến trúc frontend.

### #134 (pha 4d của #118) — phát lại và nguồn notes trong `history.js` chuyển sang reducer

#### Vấn đề

Phần phát lại của `history.js` (hàng đang phát theo thời gian bản ghi, tự cuộn theo, tạm dừng khi người dùng cuộn tay, đánh dấu và tua tới nguồn notes, cổng `playRecording`) chạy mệnh lệnh trên 3 biến `let` cấp module (`lastManualScroll`, `ownScrollUntil`, `activeSegmentId`), trường `legacy.notesSourceSegmentId` và đọc hàng thẳng từ DOM; `memo` và `noticeWritten` cũng giữ trạng thái đã vẽ ở cấp module. Vì vậy `history.js` còn nằm ngoài gate view (`PARTIAL`). Thứ tự (tua khi bản ghi chưa có metadata, đổi cuộc họp giữa lúc tua, cuộn tay sát mốc 2 giây) chỉ kiểm được bằng Playwright.

#### Nguyên nhân đo được

Đếm trên `git show ded1ced:src/asr_en_vi/web/history.js` bỏ chú thích (cùng cách đếm với #132: từng lần xuất hiện, `\b<tên>\b`): `legacy` 7 lần, `memo` 8, `lastManualScroll` 4, `ownScrollUntil` 5, `activeSegmentId` 3, `noticeWritten` 3; `legacy.notesSourceSegmentId =` được gán 2 lần; 4 dòng `let` ở cột 0 (`lastManualScroll`, `ownScrollUntil`, `activeSegmentId`, `noticeWritten`). Tên `transcriptionRequestInFlight` (2 lần) là tên trường hợp đồng gửi cho `notes.js`.

Nguồn: `git show ded1ced:src/asr_en_vi/web/history.js`; issue #118, #134.

#### Thay đổi thiết kế

- `playback-core.js`: core thuần (`initialState`, `reduce`, `activeRows`, `sourceRow`, `validSource`, `canPlay`, `isScrollKey`). Đồng hồ, dữ kiện âm thanh (`currentTime`, `paused`, `ended`, đã có metadata, cuộc họp của `<audio>`), hai dữ kiện bố cục (danh sách còn dưới thanh trình phát, focus ở ô nhập), cuộn/wheel/touch/phím cuộn và `prefers-reduced-motion` vào qua action; các hàng lấy từ `shown.rows` (đoạn của generation đang vẽ). Việc cần làm là dữ liệu: lệnh vẽ `ops` (`scroll`, `reveal`) view chạy rồi xác nhận bằng `playback/painted`; đặt thời gian `<audio>` là effect `call playback.seek`; chờ metadata là `schedule` 5000 ms.
- Lát `playback` cùng store với `history`, `task`, `transcript` (`combine({history, task, transcript, playback})`). `shown` thêm `tab`, `generationId`, `rows`; view đóng dấu mọi action bằng `now`.
- `history-core.js`: trường `legacy {rev, kind}` đổi tên thành `left`; view vẫn đổi bộ đếm đó thành `task/meeting-left`, `transcript/meeting-switched` và thêm `playback/meeting-left`.
- `history.js`: bỏ `legacy`, `memo`, `noticeWritten`, 3 biến `let` của phần phát lại, `waitForAudioMetadata`, `applyNotesSourceMark`, `followsPlayback`. Trạng thái đã vẽ nằm trong closure của subscriber; số của dòng trạng thái chung nằm ở `data-notice-rev` của chính phần tử. `transcriptionRequestInFlight` giữ nguyên tên (`notes.js` đọc), viết thành khóa có nháy; quy tắc "bộ đếm hoặc cờ yêu cầu" của gate view nay chỉ quét mã ngoài chuỗi. `history.js` vào `VIEWS` của gate (bỏ `PARTIAL`), `playback-core.js` vào `CORES`.
- Route `/assets/playback-core.js` có bảo vệ truy cập; thêm vào hai test asset.
- Bảng trạng thái và chuyển trạng thái: `frontend-design.md` mục 11.11, kể cả lỗi và response cũ. Không thêm loại effect.

Khác biệt hành vi so với bản cũ (đã đối chiếu từng ý với `git show ded1ced`):

- Tua đang đợi metadata bị bỏ (trả `false`) khi người dùng đổi cuộc họp, về trang chủ, hoặc khi generation đang xem đổi (người dùng chọn, hoặc lần chạy lại xong tự chuyển sang bản mới); bản cũ vẫn đặt thời gian khi `loadedmetadata` của bất kỳ cuộc họp nào tới (có thể đặt vào bản ghi của cuộc họp khác). Lần tua cùng đích (`meetingId`, `startSeconds`) với lần đang đợi nhập vào nó như bản cũ: cả hai cùng nhận kết quả (mở nguồn rồi bấm "Tua bản ghi" lúc chưa có metadata: cả hai `true`, `playRecording` vẫn chạy); mỗi lần vẫn có hạn 5000 ms riêng tính từ lúc nó gọi (lần đầu quá hạn trả `false`, lần sau vẫn đợi), như bản cũ; bản cũ đặt `currentTime` một lần cho mỗi lần đợi, nay một lần chung, cùng giá trị nên không khác quan sát được. Lần tua khác đích thay lần đang đợi và lần cũ trả `false`.
- `markNotesSource` gọi trong lúc store đang xử lý (từ `asr:meeting-context`) tô dấu khi lượt xử lý kết thúc thay vì ngay lập tức (cùng một tác vụ, trước khi trình duyệt vẽ); giá trị trả về vẫn đồng bộ và cùng quy tắc.
- Hàng đang phát tính từ đoạn của generation đang vẽ thay vì đọc DOM: khác chỉ trong khoảng giữa lúc state chọn generation khác và lúc danh sách được vẽ lại (không hàng nào đang phát trong khoảng đó; bản cũ dùng hàng của danh sách cũ).
- Dữ kiện bố cục (hai lần `getBoundingClientRect` và `activeElement`) đọc ở mỗi mẫu khi đang phát, không chỉ khi hàng hiện tại đổi; chỉ đọc, không thấy được.
- Lỗi `error` của `<audio>` luôn được lắng nghe (bản cũ chỉ trong lúc đợi metadata); không có tác dụng khi không có lần tua đang đợi.
- Phần tử `#transcript-mutation-status` thêm thuộc tính `data-notice-rev`; không thấy được.
- Cuộn, wheel, chạm và phím cuộn nay là action (mỗi sự kiện một lần dispatch nhẹ, không có `at` và `shown`); các lượt vẽ chỉ-phát-lại bỏ qua phần còn lại của `render`.

#### Số đo trước và sau

Điều kiện đo: Node 24.13.0, `node --test 'tests/web/*.test.mjs'`, một lần chạy cục bộ; lần xuất hiện đếm như mục "Nguyên nhân đo được".

| | Trước | Sau |
| --- | --- | --- |
| Lần xuất hiện của `legacy`, `memo`, `lastManualScroll`, `ownScrollUntil`, `activeSegmentId`, `noticeWritten` trong `history.js` | 30 | 0 |
| `let` cấp module trong `history.js` | 4 | 0 |
| Unit test JS | 466 | 510 (44 cho core phát lại) |
| `history.js` (dòng) | 2748 | 2738 |
| `playback-core.js` (dòng) | 0 | 187 (`wc -l`) |

Nguồn: `tests/web/playback-core.test.mjs`, `tests/web/shell-view.test.mjs`.

#### Đánh đổi và phương án đã loại

- Lát riêng thay vì mở rộng `transcript-core.js`: phát lại có đồng hồ, cuộn tay và lần tua riêng, không dùng bản nháp hay lần ghi của transcript; hai lát độc lập để mỗi core nhỏ và test riêng.
- Hàng cho core là mảng đoạn của generation (qua `shown.rows`) thay vì danh sách đo từ DOM: core quyết định hàng nào đang phát từ dữ liệu, view chỉ tô. Đổi lại view phải khai báo generation nào đang được vẽ (khóa vẽ của danh sách).
- `reveal` đo bố cục lúc vẽ (view báo lại `scroll-started`) thay vì view đưa bố cục của mọi hàng vào action: core chưa biết hàng nào được chọn khi nhận `mark-requested`.
- `playRecording` không có state: cổng tab là hàm thuần của core, còn `audio.play()` là việc của view.

#### Follow-up

- Phase 5 (#135): bỏ `window.ASRMeetingHistory` và `CustomEvent` còn sót, xóa code chết.

#### Liên kết issue/PR

Issue #134; thuộc #118.

#### Tag

Kiến trúc

#### Tài liệu đích

- `docs/release/runtime-v0.1.0.md` — kiến trúc frontend.

### #135 (pha 5 của #118) — bỏ global và `CustomEvent`, xóa code chết, gate quét mọi file

#### Vấn đề

Sau pha 4d mọi tính năng đã có reducer, nhưng bốn đường nối cũ vẫn còn: `window.ASRMeetingHistory` (lệnh từ `notes.js` tới `history.js`), `asr:meeting-context` (`CustomEvent` từ `history.js` tới `notes.js`), `asr:provider-choice-changed` (effect `event` từ `provider-core.js` tới `notes.js`) và `Object.assign(window, …)` trong `shell.js` (helper cho `history.js`, tới lúc đó ngầm là global). Gate view chỉ quét các file trong danh sách, nên một file mới hay `access.js`, `theme.js`, `i18n.js` nằm ngoài. Còn code chết để lại từ các pha trước và bốn bản sao helper (`tr`, `setProp`, `setAttr`).

#### Nguyên nhân đo được

Đếm trên `git show 4e29c59:src/asr_en_vi/web/*.js` (mọi file `.js`, từng lần xuất hiện): `CustomEvent` 3, `ASRMeetingHistory` 7, `asr:meeting-context` và `asr:provider-choice-changed` 6, `Object.assign(window` 1; `function tr(` 4 bản, `function setProp(` 4, `function setAttr(` 3. 32 `export` không file web nào khác và không test nào dùng. Hằng `LATEST_MISMATCH` (notes-core), literal `UNUSED_START_UNCONFIRMED` (history) và các mục EN của chúng không có nơi dùng; `ApiError` và `requestJson` (shell.js) không có nơi gọi nào sau pha 4 (`grep` trên toàn `web/`).

Nguồn: `git show 4e29c59`; issue #118, #135.

#### Thay đổi thiết kế

- `channel.js` (mới, 16 dòng): hai store dựng bằng `createStore`, `meetingContext` (action `channel/meeting-context {detail}`, state là `detail` cuối) và `providerChoice` (action `channel/provider-choice-changed`, state là bộ đếm). `history.js` dispatch lên `meetingContext` với một `detail` mới mỗi lần (cùng điểm báo, cùng trường, kể cả khóa có nháy `"transcriptionRequestInFlight"`); `notes.js` đăng ký, đổi thành `notes/context`, và vẫn đọc `currentContext()` đúng chỗ cũ (sau khi đăng ký). Subscriber chạy đồng bộ trong `dispatch`, theo thứ tự báo. Chi tiết: `frontend-design.md` 11.12, ADR 0010.
- Lệnh `notes.js` → `history.js`: `window.ASRMeetingHistory = Object.freeze({…})` thành `export const meetingHistory = Object.freeze({…})` (cùng hàm, cùng giá trị trả về); `notes.js` import nó, bỏ `meetingHistory()`, `toHistory` và mọi nhánh `Boolean(meetingHistory()) &&` (`history.js` luôn chạy trước).
- Bỏ loại effect `event` và tham số `emit` của runner (còn tám loại). `provider-core.js` phát `call provider.choice-changed` đúng chỗ cũ (cùng số lần); `connections.js` nối nó vào `providerChoice.dispatch`.
- `shell.js`: bỏ `Object.assign(window, …)`, `ApiError`, `requestJson`; export `tr`, `setProp`, `setAttr`, `formatMeetingDate`, `sameOriginAudioSource`, `meetingIdFromPath` và `history.js`, `notes.js`, `connections.js`, `antigravity.js` import chúng; còn 1 bản `tr`, `setProp`, `setAttr` (trước: 4, 4, 3). `tr` của shell xử lý thêm `fmt: "timestamp"` (bản của `connections.js`), gộp thành một; bản của `notes.js` và `history.js` là phần chung, nên không khác quan sát được. Không có global ngầm nào khác: mọi tên được dùng mà không khai báo trong file là `t`/`UI_LOCALE` (i18n) hoặc API trình duyệt (kiểm bằng phân tích tên chưa khai báo từng file).
- `access.js` là module (`type="module"` thay `defer`) và qua các quy tắc view của gate (không có core, xem mục dưới). `theme.js`, `i18n.js` giữ là script thường: ngoại lệ ghi trong ADR 0010 (chạy trước lần vẽ đầu; `t`/`UI_LOCALE` chỉ-đọc); `i18n.js` không có hàm cấp cao nhất nào khác ngoài binding `t`, `UI_LOCALE`.
- Gate (`tests/web/shell-view.test.mjs`): mọi `web/*.js` nằm đúng một trong `VIEWS`, `CORES`, `EXCEPTIONS`; quy tắc không-global/không-`CustomEvent` quét mọi file; trang không có script nội tuyến và chỉ ngoại lệ được nạp không-module; ngoại lệ chỉ khai báo tên trong danh sách cho phép; một tên từng là global mà không import thì fail. Quy tắc cũ giữ nguyên, không nới. Mỗi quy tắc mới có ví dụ xấu trong cùng test.
- Code chết đã xóa: `LATEST_MISMATCH` và mục EN, `UNUSED_START_UNCONFIRMED` và mục EN, chuỗi "Không thể tải dữ liệu cuộc họp." (fallback của `failureOf` trong `meetingLoadFailed`: lỗi từ runner luôn có `status` hoặc `message` khác rỗng nên nhánh fallback không bao giờ chạy trong trình duyệt; còn lại dùng câu mất kết nối mặc định) và mục EN, `BY_ID` (provider-core), `repaintSidebar()` của `history.js` và action `history/sidebar-repainted` (không ai gọi, cũng chết ở `4e29c59`; helper `repaintSidebar(state)` của core còn dùng), `effort.values` của Antigravity, `ApiError`, `requestJson`, 32 từ khóa `export` không ai import (hàm giữ lại vì nơi khác trong file dùng). `ANTIGRAVITY.login.firstPoll` được giữ: `pollWait(d, d.login.firstPoll, …)` đọc nó cho cả hai provider.
- Route `/assets/channel.js` có bảo vệ truy cập; thêm vào hai test asset.
- `access.js` không có core: trang trước đăng nhập chỉ có một form và một request, state duy nhất là nút đang bận; ADR 0010 ghi nó là ngoại lệ có lý do.
- Hook Playwright: `window.ASRMeetingHistory.*` (12 chỗ trong `tests/test_browser_*.py` và 1 trong `scripts/offline-smoke.py`) thành `import("/assets/history.js")` rồi `.meetingHistory.*`; `dispatchEvent(new CustomEvent('asr:provider-choice-changed'))` thành `import("/assets/channel.js")` rồi `providerChoice.dispatch(...)`. Cùng instance module với trang. Không sửa assertion về hành vi.
- Test flaky `test_incomplete_pending_request_waits_for_choice_loading_before_completion`: `localStorage` ghi bằng `page.add_init_script` trước `goto` thay vì sau `goto` (bản cũ ghi sau khi trang đã tải, có thể trước hoặc sau lúc notes đọc).

Khác biệt hành vi so với bản cũ (đối chiếu với `git show 4e29c59`):

- Tin báo lồng (báo trong lúc subscriber của kênh còn chạy) được xếp hàng, và nhiều tin lồng như vậy tới subscriber thành MỘT lần giao với state cuối (`providerChoice`: một lần giao, bộ đếm nhảy N); `dispatchEvent` cũ giao từng tin lồng ngay. Đã đo: toàn bộ suite trình duyệt (378 test, 2506 lần báo) và lần chạy đối chiếu 32 bước thấy 0 tin lồng, vì mọi chỗ báo chạy trong lần vẽ của history hoặc trong callback hoãn, và lệnh của subscriber notes tới history được store history xếp hàng. Thứ tự giữ nguyên. Không có kịch bản Playwright hiện có phụ thuộc vào điều này.
- Một lỗi tải cuộc họp có `error` không có `status` và `message` rỗng nay hiện câu mất kết nối thay cho "Không thể tải dữ liệu cuộc họp."; runner không tạo lỗi như vậy từ `fetch`.
- Một lỗi ném trong subscriber của kênh (lỗi lập trình trong reducer hoặc render của notes) nay đi ngược về nơi báo: lượt vẽ của history (hoặc lượt drain của store provider) dừng ở chỗ báo, như mọi lỗi subscriber của store (ADR 0010); `dispatchEvent` cũ ghi lỗi của listener rồi chạy tiếp. Tương tự, `notes.js` nay import `history.js` và `shell.js`, nên một lỗi khi nạp hai module đó làm `notes.js` không chạy. Không có đường chạy bình thường nào ném lỗi như vậy.
- Ngoài các mục trên, không còn khác biệt thấy được.

#### Số đo trước và sau

Điều kiện đo: Node 24.13.0, `node --test 'tests/web/*.test.mjs'`, một lần chạy cục bộ; đếm lần xuất hiện bằng `grep -o` trên mọi `src/asr_studio/web/*.js`, trước = `git show 4e29c59:<file>`.

| | Trước | Sau |
| --- | --- | --- |
| `CustomEvent`, `ASRMeetingHistory`, `asr:meeting-context`/`asr:provider-choice-changed`, `Object.assign(window` | 3, 7, 6, 1 | 0, 0, 0, 0 |
| Bản sao `tr`, `setProp`, `setAttr` | 4, 4, 3 | 1, 1, 1 |
| Loại effect | 9 | 8 |
| `export` cấp module trong `web/*.js` | 148 | 121 |
| Mục EN trong `i18n.js` | 715 | 712 |
| File `web/*.js` | 16 | 17 (`channel.js`) |
| Dòng `web/*.js` | 11291 | 11189 |
| Test trong `shell-view.test.mjs` | 8 | 13 |
| Unit test JS | 510 | 523 (10 cho kênh, 5 mới cho gate, bớt 1 test effect `event`, bớt 1 test của `history/sidebar-repainted`) |

Nguồn: `tests/web/channel.test.mjs`, `tests/web/shell-view.test.mjs`.

#### Đánh đổi và phương án đã loại

- Hai store nhỏ làm kênh thay vì một store cho cả trang: mỗi view giữ store, runner và phụ thuộc riêng; một store chung phải gộp mọi `calls` và `now` vào một runner.
- `call` vẫn là effect cho lệnh `notes` → `history` (có giá trị trả về hoặc lời hứa), không đổi thành action: hai store khác nhau không dùng chung hàng đợi action.
- Giữ `i18n.js`, `theme.js` là script thường thay vì module: chạy trước lần vẽ đầu và cung cấp `t` cho mọi module; ngoại lệ có lý do và gate (danh sách tên cho phép) chặn chúng lớn thêm.
- `store.js` ở `EXCEPTIONS` thay vì `CORES`: nó nhận `fetch`, timer, storage làm phụ thuộc nên tên tham số trùng quy tắc "core thuần".

#### Follow-up

- Quy tắc "tên từng là global" là danh sách cố định; phát hiện tên chưa khai báo tổng quát cần trình phân tích cú pháp (không thêm dependency).

#### Liên kết issue/PR

Issue #135; thuộc #118.

#### Tag

Kiến trúc

#### Tài liệu đích

- `docs/release/runtime-v0.1.0.md` — kiến trúc frontend.

### Tổng kết refactor #118

Mục tiêu: đưa `src/asr_studio/web/` từ JS dùng global và state sửa tại chỗ sang core reducer thuần, effect là dữ liệu, store tự viết (ADR 0010), không đổi hành vi người dùng thấy, không framework, không build step, không dependency runtime, không nới CSP.

| Pha | Issue / PR | Chuyển gì |
| --- | --- | --- |
| 0 | #119 / PR #120 | ADR 0010, `store.js` (`createStore`, `combine`, `createRunner`), `node --test` và Node trong CI |
| 1 | #121 / PR #122 | `shell-core.js` + `shell.js`: dialog tạo cuộc họp và upload |
| 2 | #123 / PR #124 | `provider-core.js`: một core cho ChatGPT và Google Antigravity, `connections.js`, `antigravity.js` |
| 3 | #126 / PR #127 | `notes-core.js` + `notes.js`: tab Meeting notes |
| 4a | #128 / PR #129 | `history-core.js`: điều hướng và thư viện cuộc họp |
| 4b | #130 / PR #131 | `task-core.js`: task phiên âm |
| 4c | #132 / PR #133 | `transcript-core.js`: sửa transcript và người nói |
| 4d | #134 / PR #136 | `playback-core.js`: phát lại, tua nguồn notes |
| 5 | #135 | `channel.js`; bỏ global, `CustomEvent`, effect `event`; `access.js` thành module qua quy tắc view; gate quét mọi file; xóa code chết |

Bảng state và chuyển trạng thái của từng core nằm ở `frontend-design.md` 11.5 đến 11.12; chi tiết, số đo và khác biệt hành vi từng pha ở các mục #119 đến #135 phía trên.

Gate trong CI (`tests/web/shell-view.test.mjs`, chạy trong `scripts/check.sh`): mọi `web/*.js` thuộc đúng một trong view, core, ngoại lệ; view không gán state hay giữ `let`/`var`/object cấp module; core không chạm DOM, mạng, timer, storage, đồng hồ, ngẫu nhiên; không file nào gán `window`/`globalThis`, dùng `CustomEvent` hay sự kiện `ns:tên`; trang không có script nội tuyến; ngoại lệ (`i18n.js`, `theme.js`, `store.js`) chỉ khai báo tên trong danh sách cho phép.

Unit test JS: 0 (trước pha 0) → 19 (pha 0) → 510 (hết pha 4d) → 523 (pha 5). Playwright giữ nguyên, trừ hook kỹ thuật ở pha 5.

Mục tùy chọn trong comment của #118: pha 5 xử lý `LATEST_MISMATCH` và mục EN của nó, `ANTIGRAVITY.effort.values` (xóa), test flaky `test_incomplete_pending_request_waits_for_choice_loading_before_completion` (`add_init_script` trước `goto`); `ANTIGRAVITY.login.firstPoll` giữ vì `pollWait` đọc nó cho cả hai provider; `memo.rendered`, các `let` cấp module và `PARTIAL` đã xong ở 4d.

Còn mở sau #118 (không đổi hành vi nên không làm trong pha 5): trình duyệt tự đóng dialog tạo cuộc họp giữa lúc lưu rồi mở lại (pha 1); cuộn tới mục Google trước khi view Google vẽ xong, và trả lời `POST …/input` của Google chưa kiểm thế hệ đăng nhập (pha 2); `readId` dùng chung giữa các cuộc họp (pha 3); khóa `history/save` latest-wins theo cuộc họp, poll cũ hơn câu trả lời hủy, `shownOf` thuần cho harness task (4a đến 4c); khóa `transcript/copy` latest-wins và chi phí mỗi phím gõ trong trình sửa (4c); hơn mười cờ descriptor provider còn là switch theo provider; live region không ghi lại khi chữ không đổi (chỉ sửa nếu kiểm bằng trình đọc màn hình thấy cần).

### #145 / PR #146 — upload file theo phần byte qua tunnel giới hạn body

#### Vấn đề

Cloudflare Tunnel có thể từ chối một request body khoảng 100 MiB. Upload cũ gửi toàn bộ file trong
một `PUT`, dù app cho phép file tới 4 GiB. Upload audio lớn vì vậy không thể tạo meeting.

#### Nguyên nhân đo được

Proxy proof dùng giới hạn đúng 104.857.600 byte. File WAV hợp lệ có 184.320.078 byte. Probe bị từ
chối gửi 104.857.601 byte (giới hạn + 1); việc một request toàn bộ file vượt giới hạn là suy ra từ
hai kích thước này. Ba request phần 67.108.864 byte hoặc nhỏ hơn đi qua proxy và tạo meeting.

Nguồn: `timeout 600 .venv/bin/python scripts/prove_chunked_upload.py --duration 960`.

#### Thay đổi thiết kế

- Migration schema 13 thêm `uploads.received_bytes`, mặc định `0`, có CHECK không vượt
  `declared_size`. Database schema cũ v0.1.2 đọc được và backfill về `0`.
- `PUT /api/uploads/{id}/content?offset=N` ghi tuần tự từ offset bền. Server cắt file tạm về
  offset đã commit, ghi phần mới, `fsync`, rồi cập nhật DB. `offset_mismatch` trả 409 và byte đã
  nhận. Writer đang chạy trả `upload_busy` cùng byte đã nhận; disconnect, cancel hoặc idle timeout
  giữ upload ở `receiving` và nhả single-writer guard. Khi request bị cancel, thao tác ghi/fsync/
  commit đang sở hữu được drain tới khi kết thúc trước khi cleanup đọc offset DB, truncate, đóng
  file hoặc nhả guard; nhờ đó worker cũ không thể ghi đè hoặc nhả guard của request mới.
- `ASR_UPLOAD_CHUNK_BYTES` mặc định 64 MiB và được công bố trong policy `chunk_bytes`. Browser
  dùng `File.slice`, gửi offset tuần tự, hiển thị progress cộng dồn, đọc lại trạng thái và thử
  lại cùng phần tối đa sáu lần với backoff mũ 1/2/4/8/16/32 giây (tổng 63 giây, vượt idle
  timeout writer 60 giây); GET trạng thái tạm thời dùng cùng giới hạn.
- `shell-core.js` giữ `uploadOffset`, `uploadRetries` và retry hữu hạn cho GET trạng thái. `store.js` giữ ngữ nghĩa XHR hiện có.
  Không đổi CSP, không tách hoặc nối audio ở server, không thêm dependency.

#### Số đo trước và sau

Điều kiện: revision làm việc của issue #145, Chromium headless, proxy Python giới hạn 100 MiB,
file WAV 16 phút và các lệnh ghi ngay cạnh số đo.

| Chỉ số | Trước | Sau |
| --- | --- | --- |
| Kích thước request content | 104.857.601 byte trong probe bị proxy từ chối (file 184.320.078 byte; full-file rejection là suy ra) | Tối đa 67.108.864 byte mỗi `PUT` |
| Proof qua proxy | HTTP 413 | 3 phần, upload `ready`, tạo meeting thành công |
| Backend/config/migration tests | Không có offset/resume coverage | 38 tests passed |
| Browser chunk proof | Không có | 1 Playwright test passed, gồm một request bị abort và resume |
| Browser RSS khi extract video 1 giờ | Chưa đo | +759.345.152 byte; JS heap +2.318.849 byte |
| Upload audio đo được sau extract 1 giờ | Chưa đo | 67.177.975 byte; tuyến tính 4 giờ ≈268.711.900 byte |

Commands:

```sh
timeout 600 .venv/bin/python scripts/prove_chunked_upload.py --duration 960
timeout 900 .venv/bin/python -u scripts/measure_browser_extract_memory.py --duration 3600
timeout 180 env ASR_RUN_BROWSER_TESTS=1 .venv/bin/python -m pytest -q tests/test_browser_create_flow.py -k browser_uploads
timeout 180 .venv/bin/python -m pytest -q tests/test_recordings.py tests/test_storage.py tests/test_transcription_config.py
```

#### Đánh đổi và phương án đã loại

- Upload theo phần giữ file tạm và trạng thái resume trong SQLite. Đổi lại, server phải truncate và
  `fsync` mỗi phần, còn browser phải đọc trạng thái sau lỗi mạng.
- Retry tự động tối đa sáu lần cho phần hiện tại, với cửa sổ backoff 63 giây để có thể vượt qua
  một writer bị giữ bởi tunnel. Retry không gửi lại inference và không tạo meeting mới.
- BufferTarget của bước extract video vẫn giữ audio trong bộ nhớ. Số đo một giờ cho thấy RSS tăng
  khoảng 724 MiB. Tuyến tính bốn giờ có thể cần thêm khoảng 256 MiB (269 MB) chỉ cho output audio,
  chưa tính các bản copy. Không hứa hỗ trợ bốn giờ video trên browser thiếu bộ nhớ.
- Không dùng một request lớn hơn edge limit, không chia audio thành nhiều file, và không nới CSP.

#### Follow-up

- Cần quyết định giới hạn sản phẩm cho video import dài hoặc triển khai streaming extraction trước
  khi hứa hỗ trợ video bốn giờ trên browser hạn chế bộ nhớ.
- Có thể thay proxy proof bằng nginx/Cloudflare staging khi môi trường tunnel sẵn sàng.

#### Liên kết issue/PR

Issue #145, PR #146; liên quan #117.

#### Tag

Hiệu năng; Kiến trúc

#### Tài liệu đích

- `docs/backend-contract.md` — giao thức upload theo phần byte.
- `docs/frontend-design.md` — state và retry của shell upload.
- `docs/user-guide.md` — flow upload và giới hạn bộ nhớ khi extract video.

### #117 / PR #142 — tách audio khỏi video ngay trên trình duyệt trước khi upload

#### Vấn đề

Truy cập từ xa qua Cloudflare Tunnel bị chặn request body trên khoảng 100 MB ở edge, trong khi `uploadWithProgress` gửi cả file trong một PUT. Video họp khoảng 1 giờ thường lớn hơn 100 MB nên không tải lên được, dù giới hạn của app là 4 GiB. Server chỉ giữ audio (`recordings/{id}.m4a`, AAC 160k), nên phần hình chỉ tốn băng thông.

#### Nguyên nhân đo được

Mẫu thử: video 1 giờ 640x360, H.264 khoảng 1 Mbit/s, AAC 160 kbit/s, `moov` ở cuối file (kiểu ghi của nhiều công cụ họp). File gốc 517.496.558 byte; phần audio 67.177.975 byte (khoảng 13 %), dưới 100 MB.

Nguồn: lệnh tạo mẫu bên dưới; Cloudflare 413 sau khoảng 3 MB với PUT 150 MB, 5 MB qua được (quan sát trong issue #117).

#### Thay đổi thiết kế

- `audio-extract.js` (mới, nạp bằng `import()` khi gặp video đầu tiên) dùng Mediabunny 1.61.6 để đọc file theo luồng và copy gói AAC (`mp4`/`mov` → `.m4a`) hoặc Opus (`webm` → `.webm`), không giải mã hay mã hóa lại (`copy: {mode: "forced"}`, video bị bỏ). Codec khác, không có audio, thiếu API hoặc lỗi đọc: ném lỗi có `kind`.
- Thư viện vendor nguyên bản (MPL-2.0, mức file) ở `web/vendor/mediabunny/` cùng `LICENSE` và `PROVENANCE.md` (tarball npm, tích hợp sha512, sha256 của file); `release-inventory.py` ghi mục `web_vendor` như `fonts`, `collect-release-notices.py` đếm nó. CSP không đổi: không CDN, không WASM, không `wasm-unsafe-eval`; lý do loại ffmpeg.wasm nêu trong issue.
- `store.js` thêm effect `extract` (`deps.extract(file, {signal, onProgress})`, cùng quy tắc latest-wins/cancel như `upload`); thiếu `deps.extract` thì trả lỗi `unsupported`.
- `shell-core.js` thêm `phase` `extracting`, `sendFile`, `notice`. Sau khi dọn upload cũ, file video đi qua `extracting`; kết quả (audio hoặc file gốc khi lỗi) quyết định tên và `size_bytes` gửi ở `POST /api/uploads` và nội dung PUT. Hủy được cả ở bước tách (không có slot nên không DELETE). Khi sửa này `cancelUpload` giữ các effect `cancel` ngay cả khi chưa có `uploadId`.
- API server không đổi; server vẫn chuyển mọi đầu vào thành M4A/AAC. Bảng chuyển trạng thái ở `frontend-design.md` 11.5.

#### Số đo trước và sau

Điều kiện: Chromium headless (Playwright) trên máy 32 luồng, giao diện thật; thời gian từ lúc bấm **Tạo cuộc họp** tới lúc nhãn thành **Đang tải lên** (gồm nạp thư viện, đọc file 517 MB từ đĩa, ghi bộ nhớ); PUT bị giữ nên không tính thời gian truyền. Ba lần chạy liên tiếp. Tạo mẫu:

```sh
ffmpeg -f lavfi -i testsrc2=size=640x360:rate=10 -f lavfi -i "sine=frequency=440:sample_rate=48000" \
  -t 3600 -c:v libx264 -preset veryfast -b:v 1000k -maxrate 1200k -bufsize 2M -pix_fmt yuv420p \
  -c:a aac -b:a 160k hour.mp4
```

| | Trước | Sau |
| --- | --- | --- |
| Byte gửi lên (1 giờ) | 517.496.558 | 67.177.975 |
| Thời gian chuẩn bị trước khi gửi | 0 s | 6,43 s; 6,33 s; 6,35 s |

Nguồn: lần đo cục bộ cho #117 (script đo nằm ngoài repo). Máy chậm hơn, đĩa chậm hoặc file lớn hơn cho thời gian dài hơn; thời gian chủ yếu là đọc file.

#### Đánh đổi và phương án đã loại

- Mediabunny: thư viện JS thuần, không WASM, đọc Blob theo luồng; đổi lại thêm một file vendor lớn (bản `min.mjs` khoảng 0,7 MB) và nghĩa vụ MPL-2.0 mức file (giữ nguyên file, kèm license và nguồn). Issue ghi MIT là sai; giấy phép đúng là MPL-2.0.
- Audio tách ra giữ trong bộ nhớ (BufferTarget) trước khi gửi: khoảng 72 MB cho 1 giờ ở 160 kbit/s là kích thước đầu ra, không phải đỉnh bộ nhớ: đỉnh gồm BufferTarget, bản copy và `File` tạo ra nên có thể gấp vài lần; audio dài hơn nhiều giờ dùng nhiều bộ nhớ hơn tương ứng.
- Track audio bắt đầu muộn hơn hình: file tách ra và bản server chuyển mã từ video gốc đều bắt đầu ở 0, nên hai bên khớp nhau (kiểm bằng so sánh PCM trong `tests/test_browser_audio_extract.py`); lệch so với hình có sẵn từ trước #117.
- Chỉ AAC (mp4/mov) và Opus (webm) được copy; các codec khác gửi nguyên file (không mã hóa lại ở trình duyệt).
- ffmpeg.wasm bị loại: khoảng 30 MB WASM, cần nới CSP `wasm-unsafe-eval`, nạp cả file vào RAM, thêm LGPL vào inventory.

#### Follow-up

- Upload chia phần cho file audio vẫn trên khoảng 100 MB (audio dài hơn khoảng 1,4 giờ ở 160 kbit/s, hoặc file gửi nguyên): ngoài phạm vi, cần issue riêng.
- Tệp `docs/release/runtime-inventory-amd64.json` và `third_party/NOTICE-MANIFEST.json` là bằng chứng sinh từ image; phải sinh lại ở lần build release kế tiếp để có mục `web_vendor`.

#### Liên kết issue/PR

Issue #117.

#### Tag

Hiệu năng; Kiến trúc; Quyền riêng tư

#### Tài liệu đích

- `docs/release/performance-v0.1.0.md` — số đo.
- `docs/release/runtime-v0.1.0.md` — luồng upload và thư viện vendor.
- `docs/release/privacy-v0.1.0.md` — file video không rời trình duyệt khi tách được; không có kết nối mới.

## 4. Mốc AC-13 (#16 → #99 → #104)

Đã chuyển bảng mốc và điều kiện đo vào báo cáo nghiệm thu (đã lưu ngoài Git).

## 5. Đang làm / tiếp theo

Các kết quả chưa đạt và follow-up nằm trong [release notes](release/notes.md).

### #83 — Tiến độ và trạng thái task phản ánh đúng giai đoạn

#### Vấn đề

Issue #83 ghi nhận thanh ASR báo 99–100% trong diarization, upload không có số đo khi server kiểm tra, notes dài không cho biết chunk/merge, busy notes chờ khóa provider, heartbeat cũ vẫn được diễn giải là worker đang chạy, và read timeout 300 giây giữ nguồn bị khóa quá lâu. Đây là các biểu hiện của số đo không cùng mẫu số hoặc trạng thái chưa được phản ánh kịp thời.

#### Nguyên nhân đo được

`task-core.js` dùng `transcript_end_seconds / audio_duration_seconds` cho mọi stage; notes chỉ có `on_coverage` sau kết quả hợp lệ; nhận notes lấy provider operation lock trước khi kiểm tra processing slot; ChatGPT đặt read timeout notes ở 300 giây. `compose.yaml` giữ `restart: unless-stopped`, nhưng Docker coi container bị dừng thủ công là ngoại lệ của restart policy.

Nguồn: issue #83, `tests/test_browser_task_progress.py`, `tests/test_notes_provider.py`, `tests/test_notes_worker.py`.

#### Thay đổi thiết kế

- Thanh transcript chỉ determinate trong stage `transcribing`; diarization và các stage sau dùng thanh indeterminate.
- Upload chuyển sang thanh indeterminate trong lúc `POST /complete` kiểm tra server, kèm byte đã truyền và đồng hồ elapsed được stamp bởi reducer runner.
- Notes pipeline phát callback progress allowlist riêng với coverage final-only: `preparing_source`, `generating`, `chunking`, `merging`, `repairing`, `rendering`. Chunk chỉ tăng sau validation thành công; merge/recovery để `total` trống khi tổng số lượt chưa biết. Task lưu các số đo trong migration schema 14 và UI notes hiển thị stage/count.
- Nhận notes kiểm tra processing slot nhanh trước provider operation lock, nhưng vẫn kiểm tra lại trong transaction. Notes UI ưu tiên `checking-worker` khi heartbeat active task đã cũ.
- HTTPX notes read timeout là 60 giây, còn total timeout mỗi lượt gọi 900 giây và deadline toàn tác vụ 3600 giây; không retry inference khi mất mạng.
- Không đổi restart policy hoặc thêm watchdog. Compose vẫn dùng `unless-stopped`; quy trình kiểm chứng recovery phải làm process worker crash để container thoát bất thường, sau đó startup recovery đánh dấu task dở `interrupted`. Không dùng `docker kill -s KILL` như bằng chứng container tự restart, vì [Docker ghi rõ manual stop suppresses restart policy](https://docs.docker.com/engine/containers/start-containers-automatically/).

#### Số đo trước và sau

| | Trước | Sau |
| --- | --- | --- |
| ASR bar trong diarization | 99–100% dù còn xử lý | indeterminate, không ETA giả |
| Server upload checking | 38–81 giây không có số | indeterminate + byte đã truyền + elapsed khi có clock |
| Notes chunk/merge | chỉ elapsed/provider/model | stage + chunk count hoàn tất; merge count hoàn tất; recovery count là số lượt bắt đầu, total indeterminate khi động |
| Busy notes admission | 5,0–5,1 giây trong bằng chứng issue | focused regression trả lời dưới 1 giây khi slot đã biết bận |
| Notes silent read | 300 giây read timeout | 60 giây read inactivity, 900 giây mỗi lượt gọi; 3600 giây toàn tác vụ |

Điều kiện đo sau: interpreter hiện có của workspace, `PYTHONPATH` trỏ source/test helpers, test offline/fake provider; browser chạy với `ASR_RUN_BROWSER_TESTS=1`. Không có live provider, model hoặc Docker socket trong phạm vi issue này.

Nguồn: issue #83; `tests/test_notes.py`, `tests/test_notes_provider.py`, `tests/test_notes_worker.py`, `tests/test_chatgpt_provider.py`, `tests/web/*.test.mjs`, `tests/test_browser_task_progress.py`. Read timeout semantics: [HTTPX timeouts](https://www.python-httpx.org/advanced/timeouts/).

#### Đánh đổi và phương án đã loại

- Dùng stage/count thật và để `total` indeterminate cho reduction động: giữ thông tin hữu ích mà không dựng tổng giả.
- Giảm read inactivity xuống 60 giây nhưng giữ total mỗi lượt gọi 900 giây và toàn tác vụ 3600 giây: mất mạng im lặng được báo sớm, còn lượt reasoning dài vẫn có ngân sách tổng. Lượt reasoning hợp lệ cũng có thể bị dừng nếu provider không gửi chunk nào trong 60 giây; timeout không tự chứng minh mất mạng.
- Kiểm tra slot trước provider lock và lặp lại trong transaction: busy refusal nhanh nhưng vẫn giữ tính đúng khi hai request chạy đồng thời; nếu slot bận, đọc lại idempotency để nhận ra request giống hệt vừa được chấp nhận.
- Giữ `unless-stopped` và recovery trong worker: phân biệt crash process với manual stop theo semantics của Docker; loại watchdog host/container vì vượt phạm vi và dễ che khuất lỗi vận hành.

#### Follow-up

- Khi chạy nghiệm thu Docker thật, inject process crash của worker (không manual-stop container), xác nhận container restart và task chuyển `interrupted` sau startup recovery.
- Nếu cần hiển thị phần trăm merge, pipeline phải cung cấp một tổng đã chứng minh được; không suy ra từ `MAX_REDUCTION_CALLS`.

#### Liên kết issue/PR

Issue #83; liên quan #82 và #118.

#### Tag

Kiến trúc | Notes | Hiệu năng

#### Tài liệu đích

- `docs/release/runtime-v0.1.0.md` — worker heartbeat/recovery.
- `docs/release/notes-v0.1.0.md` — notes progress/timeout.

### #84 — Giữ provider đang dùng và làm rõ các chuyển trạng thái kết nối

#### Vấn đề

Trong lúc một notes task đang dùng một provider, UI có thể không biết provider nào bị ghim; catalog `409 provider_in_use` bị diễn giải như lỗi unavailable. Antigravity ngắt kết nối ngay không có xác nhận, notes yêu cầu kết nối lại khi model đã lưu chỉ bị thiếu, và copy lỗi busy/disconnected/network không phân biệt đủ.

#### Nguyên nhân đo được

`GET /api/providers` chưa trả metadata active-task; reducer provider chung chưa khóa mutation theo metadata hoặc giữ badge/account khi catalog bị từ chối. Antigravity dùng descriptor không xác nhận disconnect, notes gộp trạng thái connected-missing-model vào nhánh connect, và lỗi HTTP typed 503 bị coi là chưa biết kết quả như mọi lỗi 5xx.

#### Thay đổi thiết kế

- Route thêm `in_use`/`in_use_reason: "notes"` từ cùng active-task guard dùng cho server mutation; chỉ provider được task ghim bị khóa, provider còn lại vẫn list/save/disconnect được.
- Provider core khóa model, effort, save, verify và disconnect của provider in-use, hiển thị lý do qua status có `aria-describedby`; catalog `provider_in_use` giữ status, account, badge và model đã biết. Dedicated provider copy được ưu tiên trước fallback HTTP nhưng vẫn giữ copy recovery riêng của server khi có.
- Cả ChatGPT và Antigravity đều có xác nhận disconnect. Antigravity chỉ báo xóa credential local/OMP; phản hồi không được diễn giải thành remote Google revocation. `provider_disconnected` yêu cầu connect, `reconnect_required` mới yêu cầu reconnect; `provider_unavailable` không khẳng định Internet bị ngắt, còn transport loss giữ mã network riêng.
- Notes tách `configure` khỏi `connect`: provider connected nhưng model saved không có/không usable mở choice hiện có và focus model, không tự chọn model. Typed provider/worker admission refusals là definitive kể cả khi HTTP 503; lỗi transport/timeout mơ hồ vẫn giữ pending để verify.

#### Số đo trước và sau

| | Trước | Sau |
| --- | --- | --- |
| Metadata provider đang được notes task dùng | không có trong `/api/providers` | `in_use` + `in_use_reason` theo provider |
| Antigravity disconnect | click trực tiếp, không xác nhận | xác nhận, focus keep/confirm, local-only result |
| Connected + saved model không dùng được | action yêu cầu kết nối | action `configure`, mở/focus model choice |
| Provider unavailable copy | có thể khẳng định nguyên nhân | cause-neutral, khuyên kiểm tra Internet/thử lại |

Kiểm chứng: focused Node reducer tests, backend/provider guard và i18n tests, cùng browser regressions cho confirmation, catalog refusal, recovery copy và model focus; không dùng live provider/inference.

#### Đánh đổi và phương án đã loại

- Metadata là advisory cho UI; server guard vẫn là authority, nên race giữa status read và mutation không mở thêm quyền.
- Giữ model/account/badge cũ khi catalog bị `provider_in_use` có thể để catalog stale, nhưng bảo toàn trạng thái kết nối và model đã lưu cho tới khi task kết thúc.
- Dùng một confirmation flow chung với copy local-only cho Antigravity, không mô phỏng remote revocation semantics mà OMP không chứng minh được.

#### Follow-up

- Theo dõi trạng thái provider khi tác vụ kết thúc trong lúc hộp thoại vẫn mở; việc làm mới chỉ đọc metadata, không tự gửi inference.

#### Liên kết issue/PR

Issue #84.

#### Tag

Kiến trúc

#### Tài liệu đích

- `docs/release/runtime-v0.1.0.md` — provider lifecycle và reducer transition.

### #85 — Làm rõ validation upload, giữ upload khi kết quả complete mơ hồ và ẩn danh row lỗi

#### Vấn đề

Một file media bị cắt vẫn được nhận khi duration khai báo lớn hơn nhiều duration giải mã được;
`duration_limit` còn bị giao diện diễn giải như lỗi dung lượng. Firefox cũng có thể mất phản hồi
`POST complete` trong lúc server vẫn kiểm tra, làm client xóa upload chưa biết kết quả. Các row
`failed` cũ giữ filename gốc, và ngày có năm ngoài miền lịch của UI vẫn được nhận.

#### Nguyên nhân đo được

Issue #85 ghi nhận sáu lỗi hành vi và một quyết định giữ nguyên: file M4A cắt còn 60% byte vẫn
trả HTTP 200; file im lặng dài 4 giờ 10 phút trả `413 duration_limit`; 4/5 lần đầu Firefox
quan sát thấy complete thất bại trong thời gian thử nghiệm; có 7 traceback `ClientDisconnect`;
32 row `failed` còn filename gốc; năm `0999` được nhận; và upload `ready` chưa gắn meeting giữ
148 MB theo retention 24 giờ hoặc tới restart (giữ nguyên theo thiết kế).

#### Thay đổi thiết kế

- `media.probe_media` coi duration của container là provisional cho A/V nếu selected audio
  không có duration riêng. `normalize_media` vẫn map đúng audio stream, giải mã với `max + 1`,
  rồi áp giới hạn lên audio đã chuẩn hóa. Chỉ selected-audio duration authoritative mới được
  so với duration giải mã (tolerance tối thiểu 2 giây hoặc 5%); audio-only được dùng container
  duration làm fallback authoritative. Thêm regression WebM thật có video dài hơn audio.
- API trả `duration_limit` với `max_duration_seconds` và tách `duration_mismatch`; UI có copy
  tiếng Việt/Anh riêng cho duration, trạng thái đang kiểm tra, phục hồi complete và upload được
  giữ lại.
- Sau complete bị mất response hoặc lỗi mơ hồ, reducer GET trạng thái upload. `validating` được
  poll mỗi giây không có deadline tổng ngắn; `ready` tạo meeting, `uploaded` complete lại,
  `failed` cleanup. GET tạm thời retry sáu lần với backoff 1/2/4/8/16/32 giây; hết retry thì
  giữ `uploadId`, cho kiểm tra lại hoặc hủy. Không DELETE khi trạng thái còn mơ hồ.
- Client disconnect được xử lý như kết quả dự kiến: drain/commit offset bền vững và trả 204 ở
  đường đi trực tiếp; cancellation thật sự vẫn propagate. Filename failed được đổi sang
  `removed-upload` khi fail/delete/expiry và qua một truy vấn ẩn danh toàn bộ hàng lỗi cũ khi cleanup,
  giữ nguyên `failure_code`; row `ready`/`consumed` giữ filename. Ngày giới hạn năm 1000–9999.
- Giữ status `ready` retention 24 giờ hoặc startup như quan sát #7; không đổi thành xóa sớm.

#### Số đo trước và sau

| Chỉ số/hành vi | Trước | Sau |
| --- | --- | --- |
| M4A bị cắt trong fixture thật | accepted và có thể tạo meeting | rejected với `duration_mismatch` sau normalize |
| A/V có container duration nhưng selected audio thiếu duration | dùng thời lượng container để giới hạn audio, có thể từ chối audio hợp lệ | container provisional; audio vẫn được decode/validate |
| `duration_limit` trên UI | copy lỗi dung lượng, không nêu trần | copy nêu đúng trần, detail có `max_duration_seconds` |
| Complete response mơ hồ | cleanup có thể DELETE upload | GET state; validating poll, uncertainty giữ upload |
| Filename của failed row cũ | 32 row gốc không tự đổi | ẩn danh toàn bộ hàng lỗi cũ trong giao dịch, giữ diagnostics |
| Năm cuộc họp | nhận `0999` | chỉ nhận 1000–9999 |
| Upload ready chưa gắn meeting | giữ theo retention | giữ theo cùng retention; status 7 không đổi |

Kiểm chứng: media/recording focused pytest, reducer/history Node tests, i18n checks và real-browser
checks chạy trên Chromium và Firefox với media tổng hợp.

#### Đánh đổi và phương án đã loại

- Giữ upload khi complete mơ hồ dùng thêm poll và retention, nhưng tránh mất dữ liệu khi server đã
  chuyển sang `ready`; đã loại DELETE ngay theo lỗi client.
- Không dùng video/container duration để cắt hoặc so sánh A/V vì nó làm hỏng WebM/Matroska có
  audio duration thiếu; chọn audio decode là authority sau normalize.
- Ẩn danh toàn bộ hàng lỗi cũ bằng một truy vấn thay cho chờ thêm lượt cleanup hoặc xóa hàng, để giữ
  diagnostics, audit và tên mà người dùng còn cần.

#### Follow-up

- Theo dõi kiểm tra media dài qua tunnel trên Firefox; nguyên nhân timeout ban đầu chưa được tái hiện xác định, còn luồng phục hồi đã có kiểm thử mất phản hồi.
- Theo dõi telemetry nếu có để điều chỉnh retry/backoff sau khi có dữ liệu production.

#### Liên kết issue/PR

Issue #85.

#### Tag

Upload, media validation, recovery, privacy

#### Tài liệu đích

- `docs/backend-contract.md` — upload state machine, duration contract, cleanup và date range.
- `docs/frontend-design.md` — validation recovery state/effects và UI transitions.
- `docs/architecture-changes.md` — mục này.

## 6. Mẫu mục mới

Mục mới sao chép mẫu dưới đây và giữ nguyên tên các heading, để việc tách theo tag không phải viết lại.

````markdown
### #<issue> / PR #<pr> — <tiêu đề ngắn: thay đổi gì>

#### Vấn đề

<Bối cảnh cần để hiểu mục này một mình (thuật ngữ, mốc AC) trong một hai dòng; điều gì sai hoặc chậm.>

#### Nguyên nhân đo được

<Nguyên nhân kèm số đo; bảng nếu nhiều số.>

Nguồn: <issue/PR/comment hoặc mục của tài liệu trong repo>.

#### Thay đổi thiết kế

<Thiết kế mới: module, hàm, hằng số, hành vi mới; điều gì không đổi.>

#### Số đo trước và sau

<Điều kiện đo (revision, mẫu, cấu hình), rồi bảng trước/sau.>

| | Trước | Sau |
| --- | --- | --- |
| <chỉ số> | <số> | <số> |

Nguồn: <issue/PR/tài liệu>. <Nếu nguồn lệch nhau: dùng số đo mới nhất, ghi một dòng chênh lệch.>

#### Đánh đổi và phương án đã loại

- <Phương án đã chọn>: <đánh đổi>.
- <Phương án đã loại>: <lý do>.

#### Follow-up

- #<n>: <một dòng>.

#### Liên kết issue/PR

Issue #<n>, PR #<n>; liên quan #<n>.

#### Tag

<một hoặc nhiều tag trong bảng ở mục 1: Hiệu năng | Kiến trúc | Quyền riêng tư | Notes>

#### Tài liệu đích

- <tệp và mục sẽ nhận nội dung khi release>
````

### #86 — Chi tiết giao diện nhỏ: thứ tự điều khiển, rail và focus

#### Vấn đề

Ở viewport 360 px, thứ tự vẽ của header khác thứ tự Tab; ba cuộc họp gần đây đẩy Version khỏi vùng nhìn thấy ở desktop ngắn; vòng focus của transcript có thể nằm dưới player dính; wordmark hiển thị dấu `/` dù tên sản phẩm là ASR EN VI.

#### Nguyên nhân đo được

Header dùng thứ tự DOM khác với hàng provider được xếp lại bằng CSS; rail không giữ footer trong vùng nhìn khi nội dung cần cuộn; `scroll-padding-top` bằng đúng 64 px của player, không chừa khoảng cho outline; wordmark chứa separator không thuộc tên hiển thị.

Nguồn: Issue #86 và kiểm thử layout browser của sản phẩm.

#### Thay đổi thiết kế

Header đặt nhóm hành động trước nhóm trạng thái provider trong DOM và giữ cùng thứ tự ở desktop/mobile. Footer rail sticky trên nền rail, vẫn cho phép cuộn nội bộ danh sách và lịch. Vùng transcript dùng `scroll-padding-top` bằng chiều cao player cộng 8 px; `#form-error` có `tabindex="-1"` để luồng lỗi có thể focus mà vẫn giữ nguyên ID/alert. Wordmark workspace hiển thị đúng `ASR EN VI`; accessible name của liên kết brand không đổi. Chiều rộng rail giữ 236 px desktop và 208 px ở breakpoint hẹp.

#### Số đo trước và sau

Kiểm thử trên Chromium và Firefox, light/dark, viewport 360×844, 1024×768 và 1280×800; transcript focus dùng 24 đoạn đã lưu.

| Chỉ số | Trước | Sau |
| --- | --- | --- |
| Thứ tự DOM/visual của header ở 360 px | lệch | trùng; EN → Lịch → tạo → OpenAI → Google |
| Version với 3 cuộc họp ở 1024×768 và 1280×800 | có thể dưới mép nhìn | nhìn thấy; rail vẫn cuộn nội bộ |
| Scroll padding của transcript | 64 px | 72 px (64 + 8 px clearance) |
| Wordmark nhìn thấy | `ASR / EN VI` | `ASR EN VI` |

Nguồn: `tests/test_browser_layout_details.py`, Issue #86.

#### Đánh đổi và phương án đã loại

- Sticky footer giữ Version trong vùng thao tác mà không ẩn recent/calendar; phần còn lại của rail vẫn cuộn nội bộ.
- Đổi thứ tự markup thay vì dùng tabindex dương hoặc chỉ xếp lại bằng CSS, để thứ tự keyboard và thứ tự vẽ có cùng nguồn.

#### Follow-up

- Không có thay đổi sản phẩm ngoài phạm vi layout của Issue #86.

#### Liên kết issue/PR

Issue #86.

#### Tag

Kiến trúc

#### Tài liệu đích

- `docs/architecture-changes.md` — mục này.

### #86 — Đồng bộ dữ liệu cuộc họp và phản hồi theo trạng thái

#### Vấn đề và thiết kế

Tab khác không biết revision hoặc khóa nguồn mới cho tới khi tải lại. Các mutation đã được server xác nhận nay phát thông báo gồm ID cuộc họp và loại thay đổi qua `BroadcastChannel`; store `meetingChanges` chuyển dữ liệu này thành effect đọc lại trạng thái chính thức. Receiver không phát lại thông báo. ID cuộc họp của mutation vẫn được dùng nếu tab phát đã điều hướng sang cuộc họp khác, vì kết quả lưu thuộc cuộc họp nguồn.

Reducer tiếp tục giữ bản nháp, selection và conflict khi cài dữ liệu mới. Notes chỉ phát khi revision hoặc khóa nguồn đổi, không phát theo mỗi tick tiến độ. Cách này tránh echo và giữ nhịp poll hiện có; thông báo giữa các tab chỉ là gợi ý đọc lại, server vẫn quyết định quyền ghi. Trình duyệt không có BroadcastChannel tiếp tục dùng cơ chế đọc và kiểm tra version hiện có.

HTTP 401 với payload middleware `{detail: "Authentication required"}` dừng poll và chuyển tới `/access`, thay vì báo mất mạng rồi thử lại vô hạn. Lỗi 401 có code của provider vẫn đi theo luồng khôi phục kết nối provider. Thông báo thành công/hủy dựa trên transcript thực đã lưu; mutation bị từ chối không báo thành công ở live region. Trường ngày bị khóa có lý do và `aria-describedby`; lỗi upload mới được đưa vào vùng nhìn thấy một lần; các liên kết lịch có tiêu đề đầy đủ.

#### Kiểm chứng và đánh đổi

Kiểm thử hai tab giữ bản nháp của tab nhận khi tab phát lưu rồi chuyển cuộc họp; một thông báo được phát, không echo. Các regression reducer kiểm tra workspace/provider 401, mutation bị từ chối và lý do khóa. `docs/frontend-design.md` ghi đúng rail 236 px/208 px. BroadcastChannel không thay thế kiểm tra version ở server và không cung cấp đồng bộ giữa thiết bị.

Nguồn: Issue #86; `tests/test_browser_history.py`, `tests/web/channel.test.mjs`, `tests/web/history-core.test.mjs`, `tests/web/notes-core.test.mjs`, `tests/web/task-core.test.mjs`, `tests/web/transcript-core.test.mjs`.

Đọc notes được gộp theo object cuộc họp mới từ server: các lần vẽ lại cùng context vẫn cập nhật trạng thái local nhưng không mở thêm request. Thông báo từ tab khác đi qua history rồi tới notes; thông báo local của mutation dùng đường đọc trực tiếp. Regression browser đếm đúng một lần đọc thay vì sáu, đồng thời giữ bản nháp. Cả poll transcription và notes đều xử lý payload 401 của workspace bằng effect chuyển tới `/access`, không xóa bản nháp, pending request hoặc trạng thái worker. 401 có cấu trúc của provider không kích hoạt điều hướng này.

### #85, #86 — Phân biệt thời lượng ước lượng và giữ vòng focus trên footer

#### Vấn đề và nguyên nhân đo được

MP3 VBR không có Xing/VBRI có thể được ffprobe ước lượng duration từ bitrate dù stream trả về trường duration. Khi coi số này là metadata khai báo, một file đầy đủ 120 giây có estimate lớn hơn 150 giây bị từ chối. Ở sidebar 1024×768 có ba cuộc họp gần đây, footer sticky cũng che một phần ngày 31/8/2026 đang focus: outline bottom 710,95 px vượt footer top 694,41 px.

#### Thay đổi thiết kế

Server dùng `format_name` thực từ ffprobe để coi MP3 và raw AAC/ADTS là provisional; không dùng đuôi file và không tăng dung sai mismatch. M4A vẫn giữ kiểm tra metadata so với audio đã decode. Bước decode vẫn giới hạn `max + 1`, và duration của audio đầu ra quyết định giới hạn thực.

Sidebar dùng token chung cho chiều cao footer và phần scroll padding, cộng padding đáy cùng khoảng hở focus; mobile đặt scroll padding này về 0. Không đổi kích thước rail, nội dung footer hoặc thứ tự Tab.

#### Trước và sau, với điều kiện kiểm tra

| Trường hợp | Trước | Sau |
| --- | --- | --- |
| MP3 VBR 120 giây, không Xing, estimate >150 giây, policy 150 giây | bị từ chối | decode 119–121 giây và chấp nhận |
| Cùng MP3, policy 90 giây | từ chối theo duration ước lượng | từ chối `duration_limit` sau decode có giới hạn |
| M4A 180 giây bị giữ lại 60% byte | từ chối theo metadata/audio lệch | tiếp tục từ chối |
| Focus ngày 31/8, 3 recent, 1024×768 | outline bottom vượt footer top khoảng 16,55 px | full outline bottom ≤ footer top +0,5 px trong kiểm tra Chromium/Firefox, light/dark |

Nguồn: `tests/test_media.py`, `tests/test_browser_layout_details.py`; fixture media được tạo trong thư mục tạm của test.

#### Đánh đổi, phương án đã loại và follow-up

MP3/raw AAC không dùng duration ước lượng để phát hiện phần thiếu; decode có giới hạn vẫn bảo vệ policy thời lượng. Loại phương án nới dung sai toàn bộ vì sẽ làm yếu kiểm tra M4A bị cắt. Scroll padding giữ nguyên cách cuộn/sidebar thay vì che bớt nội dung hoặc đổi thứ tự keyboard. Không có follow-up bắt buộc.

Issue #85, #86. Tag: kiến trúc, accessibility. Tài liệu đích: `docs/backend-contract.md`, `docs/frontend-design.md`.

### #166 — Tách notes service khỏi worker model và giữ invariant một slot

#### Vấn đề và quyết định

Notes provider không nên nằm trong worker transcription: worker cần chạy ASR/diarization
local, không cần provider mount và chỉ dùng mạng nội bộ. `notes-service` nhận notes task,
giữ provider mount và mạng egress; `compose.model-prepare.yaml` giữ mạng mặc định cho
process one-shot chuẩn bị model. Các service vẫn dùng cùng data volume hiện có, vì vậy
đây là boundary mạng/provider, không phải filesystem isolation của recording.

Schema v16 thêm `tasks.owner_role` với mặc định `legacy` cho row cũ
([`storage.py`](../src/asr_studio/storage.py)). `processing_slot` hiện có vẫn là nguồn
sự thật duy nhất; claim/recovery lọc kind và role trong transaction và không clear slot
của task khác ([`tasks.py`](../src/asr_studio/tasks.py)). `accepted` vẫn là pending để
split role claim task cũ; `running` được đánh dấu `interrupted` khi role tương ứng chết,
`stopping` thành `canceled`, còn task của role đang sống được bảo vệ.

Legacy combined worker giữ exclusive `.worker.lock`. Mỗi split role giữ exclusive lock
riêng và shared `.worker.lock` trong toàn bộ lifetime, trước runtime/provider init và
recovery. Vì thế owner_role chỉ tương thích dữ liệu, không phải bằng chứng service còn
sống. Heartbeat/readiness và lock/recovery được tách riêng trong
[`service_runtime.py`](../src/asr_studio/service_runtime.py), với regression ở
[`test_service_isolation.py`](../tests/test_service_isolation.py).

#### Đánh đổi, giới hạn và rollback

Tách database/recording volume sẽ cho isolation mạnh hơn nhưng cần thay layout snapshot,
recording và publication hiện tại; issue này ghi rõ giới hạn shared data volume thay vì
hứa cách ly audio. Bản application cũ không mở database schema mới; rollback phải dùng
backup database trước migration hoặc một application tương thích để export/migrate, không
xóa cột bằng tay. Runtime stack/provider/egress checks vẫn là các kiểm tra độc lập.

Issue #166. Tag: kiến trúc, vận hành, riêng tư. Tài liệu đích: [ADR 0013](adr/0013-notes-service-boundary.md),
[`docs/user-guide.md`](user-guide.md), [`docs/release/privacy-v0.1.0.md`](release/privacy-v0.1.0.md).

### #177 — callback ChatGPT từ GUI remote và tạo lại registration ASR Studio

#### Vấn đề và nguyên nhân

Khi ASR Studio chạy trên một máy nhưng trình duyệt ở máy khác, callback OAuth
`http://127.0.0.1/...` trỏ về máy trình duyệt và không thể hoàn tất phiên trên server. Các
registration ChatGPT cũ cũng tiếp tục mang metadata tên cũ dù sản phẩm đã dùng tên ASR Studio.

#### Thay đổi thiết kế

GUI có ô dán toàn bộ callback URL trong phiên đăng nhập ChatGPT. Endpoint đã xác thực nhận URL
chỉ trong POST JSON, giới hạn body bằng cách đọc stream trước khi parse JSON, kiểm tra đúng callback
HTTP `127.0.0.1` đã cấu hình và session được gán, rồi dùng lại toàn bộ state/PKCE/nonce/client-id/
expiry/one-time checks. URL không được fetch, lưu trong reducer/browser storage, ghi vào lỗi hay log.
Callback GET loopback hiện có vẫn giữ nguyên.

`ASR_PUBLIC_URL` giờ cho phép loopback HTTP/HTTPS như trước hoặc một HTTPS public origin được cấu
hình chính xác; public HTTP, credentials, path, query, fragment và wildcard bị từ chối. Host và
Origin vẫn khớp tuyệt đối, cookie được ép `Secure` khi GUI là HTTPS, Compose vẫn bind loopback và
không tin forwarded headers. Callback OAuth là cấu hình riêng, luôn HTTP `127.0.0.1`.

Registration động mới gợi ý `ASR Studio`. Đăng nhập bình thường vẫn reuse issued registration.
Thao tác GUI tạo registration mới yêu cầu xác nhận, thu hồi quyền kết nối cũ dưới operation lock,
bảo toàn host ID và chỉ xóa state cũ sau khi adapter revoke xác nhận; nếu revoke thất bại,
connection và registration cũ được giữ nguyên. Sau khi thu hồi thành công, connection version tăng
và lựa chọn notes provider cũ bị vô hiệu hóa. URL sai mã hóa hoặc state không phải ASCII bị từ chối
trước khi claim session. GUI bỏ effect callback và phản hồi cũ khi hủy; nếu yêu cầu hủy lỗi,
người dùng vẫn gửi lại được URL. Đóng Settings xóa ô nhập; kết thúc đăng nhập focus thông báo
trạng thái. Khi server xác nhận thu hồi, GUI cập nhật trạng thái chưa kết nối ngay và báo lại
trạng thái đã kết nối sau callback. Phản hồi tạo lại chỉ báo bắt đầu lượt cấp quyền mới, không
báo registration mới đã hoàn tất trước consent.

#### Đánh đổi, phương án đã loại và follow-up

Public HTTPS origin tăng khả năng truy cập qua Internet nhưng không mở rộng bind hoặc tin host tùy
ý; reverse proxy phải được quản trị riêng. Callback thủ công giúp GUI remote mà không biến callback
thành public redirect, đổi lại người dùng phải dán URL sau khi cấp quyền. Không có measurement
performance được thu thập và thay đổi này không tuyên bố một measurement. Kiểm thử OAuth dùng
adapter giả lập; test giả không chứng minh consent thật, tên hiển thị thật hoặc entitlement thật.

Issue #177. Tag: kiến trúc, bảo mật, accessibility. Tài liệu đích: `docs/user-guide.md`,
`docs/frontend-design.md`, `src/asr_studio/config.py`.

### #77/#78/#79/#107/#108/#110 — Notes synthesis giữ nguồn và có giới hạn

#### Vấn đề và thay đổi

Map tuần tự theo ngân sách và final chỉ đọc các bản nháp có thể giữ trạng thái cũ, bỏ cam kết
qua ranh giới hoặc thiếu ngữ cảnh trích dẫn. Chống lặp chỉ bằng prompt cũng chưa có bước đối chiếu
riêng. Hợp đồng nền dùng `notes-hierarchical-v16`; bản audit-only hiện tại dùng
`notes-hierarchical-v19`, schema công khai vẫn là `1`.

Độ dài là `max(end_seconds) - min(start_seconds)`. Khi span lớn hơn `3_600` giây, planner
chia phần sở hữu xấp xỉ một giờ, giữ segment nguyên vẹn và overlap tối đa `2_000` byte; phần quá
lớn vẫn được tách theo ngân sách byte, không nội suy timestamp. Hai owner model đã biết dùng tối
đa `2` map worker. Kết quả được hợp nhất theo thứ tự nguồn; tiến độ tăng khi từng map hoàn tất,
không tăng trước khi có kết quả. Call index, một lượt repair chung, recovery và tổng số request
vẫn có giới hạn nguyên tử. Usage được cô lập theo thread/call; OMP prepare được serialize.
ChatGPT serialize phần đọc/làm mới/lưu token trong cùng provider instance, nên các map không
đồng thời xoay cùng refresh token. Kiểm tra chống ghi đè khi kết nối thật sự đổi vẫn giữ nguyên;
mutex không bao phần request model nên map vẫn chạy song song.

Final dùng nguồn đã lọc và các bản nháp khi vừa ngân sách. Khi có transcript đầy đủ,
hướng dẫn dùng đúng `SYNTHESIS_INPUT_JSON.source` và cho phép khôi phục chi tiết/mã nguồn mà
draft bỏ sót. Giới hạn “chỉ đọc draft” chỉ áp dụng cho fallback không có transcript.
Prompt yêu cầu giữ các nhóm liệt kê, số lượng, điều kiện và ý kiến riêng với quyết định;
không thay nhiều chi tiết bằng một câu tổng quát để rút ngắn tài liệu. Nếu không vừa, fallback phân tầng dùng
các draft từ đầy đủ coverage và nói rõ giới hạn. Với nguồn đơn, ChatGPT dùng audit hợp nhất
schema 1 đã có bằng chứng; Antigravity dùng audit chọn catalog tham chiếu, có guard chặn prose
mới, đổi nhóm, lặp origin và metadata action mới. Cả hai chỉ chạy khi toàn nguồn và draft vừa
ngân sách, dùng cùng provider/model và có tối đa một logical audit. Tham chiếu giữ nguyên mục
hoặc tiền tố được phép; source quote chỉ ở key_topics/confirmation_items, runtime giữ ngôn ngữ
gốc, source ID và thêm nhãn. Guard không chứng minh mọi claim draft là đúng. Đường ChatGPT có
thể viết lại prose và cần source review. Không audit đệ quy; lỗi sau repair/recovery chung giữ
Notes cũ. Nếu audit không vừa, ghi `prompt_budget`.

Final phân cấp không chạy audit bổ sung: các lần thử chưa đạt lợi ích chất lượng nên ghi
`quality_not_qualified`. Chính sách phụ thuộc provider/dạng planner, không phụ thuộc dataset,
source text hay đáp án. Primary prompt/schema/model/caps không đổi. Các output đã có request
fingerprint giống hệt có thể tái dùng làm regression; phải khai báo đó là replay, không phải một
lượt inference hay đo latency mới.

Đối chiếu phân biệt chưa có đồng thuận với quyết định bác bỏ/hoãn; đề xuất chưa cam kết chỉ
ở một mục cần xác nhận, không lặp lại trạng thái chờ trong quyết định và câu hỏi mở.
Quy tắc dùng chung phân loại mức cam kết trong nguồn trước khi chọn nhóm, thay thứ tự ưu tiên
section cũ. Đề xuất và các trạng thái chưa chấp nhận/chưa có người nhận/chưa triển khai là
cùng một thông tin đang chờ; quyết định bác bỏ/hoãn cần thỏa thuận tường minh riêng. Quy tắc
này áp dụng từ source/map, không chỉ tại final audit, để tránh giữ nhãn sai từ bản nháp.
Quy tắc cũng giữ thì và mức chắc chắn: dự kiến thảo luận/khám không trở thành sự kiện đã xảy ra.
Bản nháp và kiến thức miền không phải bằng chứng; chi tiết nhiễu không có căn cứ bị bỏ, không
được tự khôi phục thành thuật ngữ hoặc thủ thuật. Quyết định không nhắc lại việc đã có trong
action_items; key_topics chỉ giữ lý do mà mục khác chưa nêu. Bỏ câu khái quát lặp nội dung
chi tiết, giữ các ý riêng. Đề xuất/điều kiện phải được thể hiện trong nội dung, không chỉ qua
tên nhóm; không thêm số, định ngữ hoặc mức cụ thể không có nguồn.

Đối chiếu giữ trạng thái cuối, nối request/acceptance, đóng câu hỏi đã có câu trả lời và không
suy diễn owner, deadline, thuật ngữ hoặc thủ thuật từ đoạn nhiễu. Nó là bước xử lý chất lượng,
không phải bằng chứng rằng mọi đầu ra đều đúng. Coalesce xác định chỉ gộp full content giống hệt
trong cùng nhóm hoặc giữa `overview`/`key_topics`, union citation trong giới hạn. Khác biệt về
loại mục, mức chắc chắn, owner, deadline hoặc phủ định được giữ; không xóa chỉ vì chung ID hay
chủ đề. Bước đối chiếu nguồn quyết định các xung đột ngữ nghĩa.

#### Kiểm chứng, đánh đổi và follow-up

Các regression kiểm tra ranh giới thời lượng, map song song và thứ tự kết quả, tiến độ khi map
còn chạy, payload source/draft, giới hạn audit/repair/recovery, coalesce giữ mức chắc chắn và
chẩn đoán lỗi audit đã lọc nội dung riêng tư. Nguồn:
`tests/test_notes_document.py`, `tests/test_issue_104_budgets.py`,
`tests/test_notes_provider.py`, `tests/test_chatgpt_transport.py`,
`tests/test_antigravity_provider.py`, `tests/test_omp_contract.py`.

Lượt đối chiếu có thêm chi phí/quota và thời gian. v19 thu hẹp về các đường nguồn đơn đã đạt;
không mở thêm vòng thử prompt. Kiểm tra routing bằng request fingerprint và replay giữ nguyên
output thực đã được chấm, không công bố điểm inference mới. Nguồn dài còn thiếu một checkpoint
nội dung nên #79 vẫn mở. Các ngưỡng cohort riêng tư và thời gian ASR/diarization/người duyệt chưa
đo vẫn chưa được công nhận; #88 theo dõi audio đại diện và duyệt của người dùng.

Tag: kiến trúc, chất lượng Notes. Tài liệu đích: `docs/specification.md`, báo cáo nghiệm thu.

### #79 / PR #181 — Đối chiếu có cấu trúc cho Notes dài ChatGPT (`notes-hierarchical-v20`)

Liên kết: [#79](https://github.com/nguyencanhtrung/asr-studio/issues/79),
[PR #181](https://github.com/nguyencanhtrung/asr-studio/pull/181).

#### Vấn đề và thay đổi

Đường phân cấp trước đây bỏ audit sau final (`quality_not_qualified`), nên ý mà map đã trích có
thể mất ở final và claim không có nguồn vẫn được công bố. Baseline đo trên `d726bf5`
(nguồn: `/tmp/asr-notes-recheck-20261108/aggregate-metadata.json`, `semantic_gate`): ca dài
`long_found` 9/12 (cần ≥10), 6 vấn đề về nguồn hỗ trợ (cần 0; không đồng nghĩa 6 sự kiện bịa),
`long_critical` 7/7, Notes ca dài
157,688 giây với 4 provider call. Chất lượng sau thay đổi **đang chờ** lượt nghiệm thu có đầu vào khóa của 5 ca; mục này không công bố số mới.

Sau final của nguồn dài, khi provider là ChatGPT với budget token đã biết, pipeline gửi đúng một
lượt `reconcile` (module `notes_reconcile.py`) trước khi khôi phục source ID. Ledger bất biến
gồm mọi mục final (`f…`) và mọi mục map sau khi bỏ trùng overlap (`m…`). Model trả bản vá theo
schema nội bộ `ledger_version` 1, không trả tài liệu: mỗi ref có đúng một disposition
`keep`/`update`/`merge`/`remove`/`confirm`, cộng tối đa 16 `additions`. Code từ chối ref thiếu,
lặp hoặc lạ; `merge` và `remove` lý do `duplicate` phải trỏ tới ref khác đang `keep`/`update`,
nên không có chuỗi hay vòng; `remove` khác cần lý do `unsupported`/`superseded`/`nonmaterial`
và không có target. Không có ngưỡng tỷ lệ xóa.

Mục `keep` giữ nguyên bản gốc, không lấy lại từ model. `update`, `confirm` có prose mới và
`additions` cần source ID hợp lệ trong nguồn chiếu toàn phần và quote nguyên văn (chuỗi con
NFC) từ segment được trích. Addition có thể lấy ý từ toàn bộ nguồn, không chỉ từ ref map. Các
guard bảo thủ: số/tên mới (token có chữ số, từ viết hoa giữa câu) phải có trong segment được
trích; `update`/`confirm` không được bỏ từ phủ định/điều kiện/không chắc chắn của mục gốc;
`confirm` chỉ hạ mục vào `confirmation_items`, và mọi số/tên còn lại phải có trong nguồn được
trích, nên tên không có căn cứ phải bị bỏ hoặc ẩn danh; owner/deadline mới phải xuất hiện trong
segment được trích (owner có thể là speaker của segment đó), hoặc là null. Đây là kiểm tra từ
vựng, **không chứng minh entailment**; đánh giá ngữ nghĩa vẫn thuộc gate frozen. Cuối cùng code
kiểm tra lại tài liệu schema 1 đã dựng; source ID được khôi phục đúng một lần khi công bố.

#### Ngân sách và lỗi

Schema nội bộ được truyền qua seam `response_schema` của transport; `None` giữ request schema 1
y như cũ. Byte schema thật được tính trong `_check_prompt` (token và request-body guard) và
trong guard body/context của adapter ChatGPT. Antigravity không bật reconcile và không đổi.
Lượt reconcile dùng chung một repair của task và trần `MAX_PROVIDER_CALLS` hiện có; không có
recovery prompt hạ cỡ (prompt đó mô tả tài liệu schema 1), không audit đệ quy. Bản vá không hợp
lệ sau repair dùng chung, hoặc khi repair đã dùng/không có (output lỗi vượt 8.000 byte), làm
task lỗi `notes_invalid_output` và giữ Notes đã lưu trước đó. Nếu toàn nguồn + ledger + schema
không vừa ngân sách, task lỗi giới hạn `notes_synthesis_limit_exceeded` thay vì công bố bản
chưa kiểm. Hệ quả: transcript quá lớn để mang toàn nguồn trong một request ChatGPT (trước đây
vẫn có Notes qua fallback chỉ đọc draft) nay thất bại. Coverage ghi
`source_audit = {"status": "applied", "mode": "reconcile", "provider_call_index", "counts"}`.
Đường ChatGPT nguồn đơn (`rewrite`), Antigravity (`references` / `quality_not_qualified`) và
model không rõ giữ nguyên.

#### Kiểm chứng và giới hạn

`tests/test_notes_reconcile.py` dùng fixture tổng hợp: thiếu/lặp/lạ ref, map fact chưa được
xử lý, merge/target/vòng, quote sai và source ID lạ, metadata action, addition từ toàn nguồn,
confirm giữ phủ định/không giữ tên không có nguồn, một lượt reconcile, repair dùng chung,
lỗi prompt budget và byte schema thật tại pipeline/adapter. Mỗi guard mới được đảo một lần và
test đỏ. Guard từ vựng có thể từ chối nhầm khi bản dịch thêm từ viết hoa không có trong nguồn
(ví dụ tên thứ trong tuần), khi đó task lỗi thay vì công bố. Ý mà cả map và final đều bỏ và model
không thêm lại vẫn mất. Thêm một model call cho nguồn dài; latency chưa đo.

Tag: kiến trúc, chất lượng Notes. Tài liệu đích: `docs/backend-contract.md`.

### #79 / PR #181 — Map theo phần 15 phút và reconcile là bước tổng hợp cuối (`notes-hierarchical-v21`)

#### Vấn đề

Bản v20 đã cố định định dạng (replay SDK đã ghi lại không cần call mới), nhưng nội dung vẫn mất
ý ở hai chỗ: map theo phần một giờ gộp nhiều ý thành chủ đề chung, và final tự do gộp thô trước
khi reconcile chạy. Baseline chỉ đọc từ file, chấm tài liệu (tạm thời) của output v20
(`/tmp/asr-notes-reconcile-20261108/score-long/report.md`): ca dài found 8/12 (cần ≥10),
critical 7/7, strict material 1 (tên chỉ có trong segment không được trích), còn cụm số nhiễu
dạng "A to B" giảm dần bị nêu như số lượng chắc chắn. Số liệu sau thay đổi **chưa công bố** cho
tới lượt nghiệm thu có đầu vào khóa.

#### Thay đổi

- Chỉ nguồn ChatGPT có budget token đã biết và khoảng thời gian > 3.600 giây
  (`NotesPlan.fact_inventory`): plan chia toàn nguồn thành phần ≤ `FACT_PART_SPAN_SECONDS`
  (900 giây), segment nguyên vẹn, owned ID một lần, overlap ≤ 2.000 byte; tối đa 2 map song
  song và trần call giữ nguyên. Prompt map có thêm quy tắc danh mục sự kiện (mỗi mục một ý;
  tách yêu cầu, ủng hộ/phản đối kèm lý do, việc sau quyết định và lập trường các bên khỏi kết
  quả chính thức; không sửa tên/số nhiễu, ghi phần chưa rõ). Prompt ≤ 1 giờ, prompt reduce/final
  và mọi đường Antigravity/model không rõ giữ nguyên từng byte.
- Với đường đó, reconcile **thay** final tự do: ledger dựng từ seed schema 1 rỗng + mọi mục map,
  kèm toàn nguồn đã chiếu; đúng một call `reconcile` có cấu trúc, khôi phục ID đúng một lần rồi
  kết thúc. Không có final/reduce tự do. Provider khác và ChatGPT chunk ≤ 1 giờ giữ final +
  reconcile/reduction như v20. Schema công khai 1 và `ledger_version` 1 không đổi.
- Gộp không mất mát: payload cho mỗi mục `allowed_merge_targets` (cùng nhóm, text gốc chứa trọn
  text mục sau khi chỉ casefold và gộp khoảng trắng/dấu câu). `merge`/`remove duplicate` chỉ
  hợp lệ khi text **đã áp dụng** của target cùng nhóm chứa trọn ý; nếu không thì giữ riêng hoặc
  update target đầy đủ hơn rồi merge. `remove superseded` cần source ID và quote nguyên văn từ
  segment đứng sau mục bị thay; target tùy chọn và echo trích dẫn của bản compat vẫn giữ.
- Gợi ý và guard nguồn (tất định, không dùng tên/ID của bộ dữ liệu):
  - Tên nhiều từ viết hoa có trong toàn nguồn nhưng không có trong segment mục trích: payload
    `attention.uncited_names` kèm tối đa 3 ID ứng viên gần nhất. Bỏ qua cụm chỉ gồm từ mà nguồn
    cũng dùng ở dạng chữ thường (tiêu đề chung), tiêu đề dịch không có trong nguồn và tên một từ.
    Mọi mục cuối (kể cả `keep`) bị từ chối nếu tên đó chỉ có ở segment không trích; merge có thể
    sửa trích dẫn. Owner của action luôn phải có nguyên văn trong segment trích hoặc là speaker
    của segment đó, kể cả khi không đổi.
  - Cụm "A to/đến B" với A > B và không có từ chỉ hướng (from/từ, giảm, drop, reduce, down…)
    trong cùng mệnh đề: payload `attention.unclear_ranges` (giá trị, segment, span thô). Mục cuối
    nêu A mà không có dấu chưa rõ bị từ chối, xét cả nguồn của mục gốc nên bỏ ID không lách được;
    chỉ một quote nguyên văn từ segment sau có A và không có cụm nhiễu mới giải được.
- `PROMPT_VERSION` = `notes-hierarchical-v21`.

#### Kiểm chứng và giới hạn

Fixture tổng hợp, tên và câu đều bịa. Test mới đỏ trên `0d8f5b5`, xanh sau thay đổi; replay
SDK đã ghi: 4 ca ngắn khớp byte và tài liệu, ca dài cache-miss như dự kiến vì request mới.
Guard là kiểm tra từ vựng, không chứng minh entailment. Toàn nguồn + ledger không đảm bảo giữ
mọi ý ngữ nghĩa: ý map bỏ sót và model không thêm lại vẫn mất. Guard tên có thể từ chối nhầm
(cụm viết hoa có cả ở nguồn mà mục trích sai segment), khi đó dùng repair chung hoặc task lỗi và
giữ Notes cũ. Guard số có thể bắt nhầm cụm giảm dần hợp lệ không có từ chỉ hướng (ví dụ giờ
"10 to 5"). Nhiều map hơn làm ledger lớn hơn; nguồn + ledger vượt ngân sách vẫn là lỗi giới hạn
có biên. Latency và chất lượng chưa đo.

### #79 — Reconcile là overlay thưa, mặc định giữ (`notes-hierarchical-v22`, `ledger_version` 2)

#### Vấn đề

Đo trước thay đổi (nguồn: `eval-atomic/results/long.json` + `long.log`, ca dài v21, 557 segment):
call `reconcile` (prompt 247.894 byte) kết thúc `provider_output_too_large` sau 676,6 giây. Model
phải trả một disposition `keep` cho mỗi ref (294 ref map), nên phần lớn đầu ra là boilerplate.

#### Thay đổi

- Hợp đồng đổi định dạng, không đổi ngưỡng chất lượng. Model chỉ trả các thao tác **có thay đổi**;
  bỏ bản ghi `keep` không đổi. Mã khởi tạo `keep` cho mọi ref bất biến của ledger, thao tác được
  nêu chỉ ghi đè đúng ref đó. Thiếu thao tác nghĩa là giữ, không bao giờ bỏ (model bỏ sót không
  gây mất ý). `counts.default_kept` cho biết số ref được mã giữ mặc định.
- `keep` tường minh vẫn được chấp nhận (tương thích), không yêu cầu. Vá đầy đủ cũ chạy với
  `ledger_version` 2.
- Schema nội bộ `ledger_version` 2: `dispositions` chỉ còn `maxItems` = số ref (bỏ `minItems`).
  Schema công khai 1 không đổi; byte các frame SDK ngắn đủ điều kiện không đổi, chỉ prompt dài
  đổi (EN/VI, có ví dụ vá rỗng `{"ledger_version":2,"dispositions":[],"additions":[]}`).
- Mọi guard giữ nguyên: ref lạ/lặp, vòng, sai hình dạng, evidence/owner/marker/range, merge không
  mất mát và metadata action (owner/deadline). Mục giữ mặc định đi qua cùng kiểm tra grounding
  toàn bộ mục cuối, nên tên/range/owner sai vẫn bị từ chối.
- `PROMPT_VERSION` = `notes-hierarchical-v22`.

#### Kiểm chứng và giới hạn

Test đơn vị đỏ trên `b2d57fb`, xanh sau thay đổi. **Không** tuyên bố chất lượng hay latency sau
thay đổi: chưa gọi model, đo sau chờ lượt nghiệm thu có đầu vào khóa.

### #79 — Reconcile gom lỗi theo ref và sửa thưa (`notes-hierarchical-v23`)

#### Vấn đề quan sát

Lượt v22 ca dài (call reconcile, đầu ra 26.129 byte, 40 thao tác) lỗi `notes_invalid_output`
(`validation_reason` = `text`). Chẩn đoán offline: 6 thao tác được nêu lỗi độc lập (bỏ từ phủ định,
owner không có trong nguồn, tên không trích, quote đổi chữ hoa/thường) và 44 ref có `attention`
mà model không nêu, nên bị giữ mặc định rồi trượt kiểm tra grounding. Validator chỉ báo lỗi đầu
tiên; repair chung gửi lại toàn bộ đầu ra nên vượt trần 8.000 byte và `repair_state` =
`unavailable`. Một lỗi là dương tính giả của mã: tên bị tách giữa hai segment liền nhau
(`… Discovery` / `Park …`) bị nhãn người nói chen vào giữa.

#### Thay đổi

- Văn bản trích dẫn dùng để kiểm tra tên: các segment được trích xếp theo thứ tự nguồn; chỉ segment
  liền kề mới nối liền, segment không liền kề và nhãn người nói được ngăn bằng dấu phân cách mà
  cụm tên không vượt qua được. Tên chỉ có trong segment không trích vẫn bị từ chối.
- `apply` kiểm tra từng ref độc lập (thao tác sai hình dạng, ref lạ/lặp, update/confirm/remove,
  merge, giữ mặc định, grounding, addition) và gom mọi lỗi vào `ReconcilePatchError`. Chẩn đoán
  công khai theo lỗi đầu tiên theo thứ tự ledger; thông điệp chỉ có số ref lỗi, không có văn bản
  nguồn. Lỗi toàn cục (không phải JSON, sai hình dạng ngoài cùng, kiểm tra tài liệu) vẫn dừng ngay.
- Prompt chính EN/VI yêu cầu nêu mọi ref có `attention`, giữ từ phủ định/chắc chắn khi update và
  chép quote đúng chữ hoa/thường. Bỏ sót vẫn là giữ mặc định; guard không nới.
- Repair dùng chung duy nhất của tác vụ: lỗi theo ref → prompt thưa chỉ gồm ref lỗi (mục gốc,
  `attention`, thao tác trước, lỗi, tên cần trích và ID ứng viên) và các segment được trích hoặc ứng
  viên. Phản hồi chỉ được nêu ref lỗi và thay tối đa số addition lỗi; mã ghép lên các thao tác đã
  chấp nhận rồi kiểm tra lại toàn bộ ledger. Repair sai ở bất kỳ đâu bị từ chối toàn bộ, tác vụ lỗi
  và giữ Notes cũ. Lỗi toàn cục dùng repair chung cũ (trần 8.000 byte). Prompt repair qua cùng kiểm
  tra ngân sách model/schema thật (`_check_prompt` với schema nội bộ); phản hồi vẫn trần 64.000 byte.
- Repair phải nêu rõ mọi ref lỗi, kể cả khi mục gốc sẽ qua guard nếu bỏ qua thao tác lỗi;
  thiếu ref không được âm thầm khôi phục mục gốc. Ref không lỗi vẫn giữ nguyên.
- Riêng map danh mục sự kiện ChatGPT dài chạy tối đa 3 phần song song (v21/v22 là 2),
  giữ nguyên số call và thứ tự kết quả theo nguồn. Các đường map khác vẫn tối đa 2.
  Mục tiêu là giảm phần thời gian map; chưa suy ra mức tăng tốc khi chưa đo lượt chạy đầy đủ.
- `PROMPT_VERSION` = `notes-hierarchical-v23`. Prompt ngắn không đổi.

#### Kiểm chứng và giới hạn

Test đơn vị mới đỏ trên `687a831`, xanh sau thay đổi. Áp lại offline phản hồi v22 thật (chỉ chẩn
đoán, prompt chính đã đổi nên không phải replay chính xác): 49 lỗi được gom (5 thao tác nêu + 44 giữ
mặc định), dương tính giả tên ranh giới hết, prompt repair khoảng 78 KB qua kiểm tra ngân sách.
Lượt kiểm chứng code ở thời điểm ghi mục này chưa xác nhận chất lượng hay độ trễ ca dài;
bằng chứng nghiệm thu cập nhật tại #79 / PR #181. Model vẫn có thể trả repair sai, khi đó tác vụ lỗi.
Regression cũng tạo một revision đã lưu, chạy lại Notes rồi nhận `notes_invalid_output` và so toàn
bộ revision trước/sau để xác nhận bản cũ được giữ nguyên. Đường Antigravity và model không rõ có
kiểm tra riêng mức song song, không chỉ kiểm tra nhánh map danh mục sự kiện.

### #79 — Liên kết ngữ cảnh tiền đề sau reconcile (`notes-hierarchical-v24`)

#### Vấn đề quan sát

Lượt chấm độc lập ca dài v23 (11 call thật): 0 thông tin bịa, nhưng 17 mục nêu đúng nguồn mà
segment được trích không tự xác lập người/tổ chức/vai trò/số văn bản: tên tự giới thiệu, lời mời
phát biểu hay số dự luật nằm ở segment liền trước, còn segment được trích chỉ có "she", "the bill"
hoặc người nói chưa gắn tên. Nhãn diarization có thể đổi giữa câu nên không dùng làm ranh giới.

#### Thay đổi

- `notes_context.link_antecedent_context` chạy bằng mã, chỉ ở đường danh mục sự kiện ChatGPT dài,
  sau call reconcile/repair cuối và sau khôi phục ID; không thêm call model, không đổi byte prompt,
  schema hay trần phản hồi.
- Mốc lấy từ mục: tên sau danh xưng/vai trò, chủ ngữ phát biểu đầu mục (`X:`, `X requested …`),
  tổ chức có từ nối thường (`Friends of the …`; ưu tiên khớp đúng, từ cuối chỉ được lệch ASR khi
  cùng độ dài ≥ 6, đúng một ký tự bên trong bị thay, 2 ký tự đầu/cuối giống; nhiều cách viết gần
  khác nhau trong một hay nhiều segment thì bỏ),
  số ≥ 5 chữ số nguyên văn, vai trò đầu mục hoặc owner là vai trò. Với mỗi cụm segment được trích
  thiếu mốc, mã lùi tối đa 16 segment và 180 giây tìm lần xuất hiện gần nhất, thêm segment đó và
  cầu nối tới cụm; không vượt qua tiêu đề mục chương trình mới. Quá 12 ID/mục hoặc vượt trần ref
  thì bỏ, không cắt. Overview không đổi.
- Chỉ thêm `source_ids` có thật theo thứ tự nguồn; không sửa văn bản, mục, owner, hạn, không bỏ
  trích dẫn cũ, không dùng nhãn người nói. Tài liệu được kiểm tra lại; lỗi thì giữ bản trước.
  Manifest ghi `source_context` (`applied` + số mục/ID, hoặc `skipped`).
- Liên kết này là nguồn gốc ngữ cảnh, không phải bằng chứng ngữ nghĩa rằng mục được nguồn hàm ý.
- `PROMPT_VERSION` = `notes-hierarchical-v24`; schema công khai 1, ledger nội bộ 2 giữ nguyên.

#### Kiểm chứng và giới hạn

Test dữ liệu bịa (tên lặp, nhãn đổi giữa câu, đại từ, chủ đề cũ ngoài cửa sổ, thiếu mốc, giới hạn)
và test pipeline đỏ trước, xanh sau. Replay chính xác 11 frame SDK của lượt v23: 0 call mới,
văn bản/metadata/trích dẫn cũ giữ nguyên. Bản cuối có 33 mục thêm 145 ID; một chuỗi ngữ cảnh dư
vượt mục chương trình được bỏ. Chấm độc lập 34 pool đã thay đổi trước đó đạt 0 lỗi hỗ trợ quan
trọng; bản cuối tái sử dụng đúng 33 pool đã chấm này và 256 pool của lượt chấm đầy đủ ban đầu,
không có pool chưa được kiểm. Kết quả cố định: 11/12, đủ 7/7 điểm quan trọng, 0 claim quan trọng
thiếu nguồn hỗ trợ, 0 ID không tồn tại; G09 còn một phần. Kết quả cuối nằm trong
báo cáo nghiệm thu (đã lưu ngoài Git); bằng chứng chi tiết giữ bền cục bộ (gitignored).
Lượt thực đo v23 là 474,498 giây/11 call; v24 replay đúng request cũ, không phải lượt đo
end-to-end mới. Mốc ngoài cửa sổ hoặc bị ASR đổi quá xa vẫn chưa được liên kết.

### #183 — Gemini giữ sự kiện và kiểm gắn nguồn (`notes-hierarchical-v34`)

**Vấn đề.** Cùng transcript/gold đã khóa, bản trước đạt 8/12 nội dung, 6/7 ý quan trọng,
9 khẳng định quan trọng thiếu căn cứ; mẫu ngắn 8/9. Map theo giờ bỏ mất sự kiện, final tự do
thêm số từ ASR mơ hồ và gắn tên người từ danh sách thay vì lời giới thiệu. Nguồn baseline:
`reports/.notes-gemini-local-20261108/{score-long,score-short}/assessment.json` (cục bộ).

**Thiết kế.** Chỉ Gemini đã đăng ký ngân sách, nguồn trên một giờ: map theo 900 giây thành
sổ sự kiện → reconcile toàn nguồn → một lượt kiểm gắn nguồn bằng tham chiếu bất biến →
khôi phục ID và nối ngữ cảnh cục bộ. Prompt nguồn yêu cầu số/tên có căn cứ và phân biệt
quyết định đổi lịch với công việc phát sinh; ca ngắn giữ số lượt gọi hiện có.

- `notes_reconcile.py` kiểm cả tên một từ và tên không có trong nguồn. Trong nhánh bắt buộc
  kiểm ngữ nghĩa, trích dẫn lỗi định dạng có thể được gắn lại bằng toàn bộ segment nguồn
  đã khai báo và đã trích, trong giới hạn độ dài hiện hành. Không thay câu chữ, ID hoặc
  metadata; các kiểm số, tên, modality vẫn áp dụng. Hợp đồng mặc định giữ kiểm quote nguyên văn.
- `notes_semantic.py` chia một lượt kiểm thành tối đa hai tập mục cân bằng, không chồng lặp,
  chạy song song. Mỗi tập có toàn nguồn nhưng chỉ ref/text ref của mình; mọi mục được kiểm
  đúng một lần. Bản vá chỉ chọn câu gốc/hậu tố ẩn danh do mã sinh, nối ID và xóa owner/deadline.
  Mã kiểm đủ tập, không chồng lặp, đúng scope và tổng patch tối đa 64.000 byte trước khi áp
  một lần. Lỗi một tập làm cả tác vụ lỗi; một repair dùng chung, các trần khác giữ nguyên.
  Không sinh câu mới hay suy người nói từ nhãn. Kiểm cả tiêu đề/mục xác nhận, phân biệt ủng hộ
  với bảo trợ, không tách số ASR ghép thành số lượng hay đoán chữ số mã văn bản. Prompt nguồn
  Gemini danh mục sự kiện cũng giữ các phân biệt này; prompt ngắn/ChatGPT/fallback giữ nguyên.
  Mục chưa đủ căn cứ chuyển sang confirmation bằng trích đoạn nguồn nguyên văn, bỏ khẳng định
  chưa xác minh và metadata. Ref sai/lặp/chéo, ID sai, xung đột thao tác hoặc quá giới hạn vẫn lỗi.
- Bản vá có thể chọn biến thể đánh dấu riêng mã điều khoản phụ chưa rõ, giữ phần quyết định đã có nguồn. Chỉ nhận nhãn pháp lý; tên viết tắt cần ngữ cảnh pháp lý và không có dấu hiệu phiên bản phần mềm, giữ ngày dạng chấm. Số lượng nghi do ASR ghép danh sách kích cỡ được đánh dấu riêng theo ngôn ngữ nếu không có tổng số độc lập trong nguồn của mục, trước khi sinh lựa chọn văn bản; không khôi phục số mơ hồ qua lựa chọn câu gốc. Không sửa transcript hay số hồ sơ/biểu quyết/tiền/ngày.
- Sau bản vá, mã đánh dấu số lượng xấp xỉ bị viết thành chính xác, so đúng giá trị/đơn vị với nguồn riêng của mục. Ý định bỏ phiếu có tên phải có nhận diện cục bộ đã trích hoặc câu báo cáo trực tiếp đúng người, nếu không chuyển thành trích đoạn cần kiểm tra; tên cùng đoạn hoặc lời cảm ơn bên thứ ba không đủ; chỉ nhận lời cảm ơn gọi trực tiếp người phát biểu. Strict ưu tiên nối câu bị cắt và lời giao lượt lân cận, giữ giới hạn segment/thời gian và 12 ID thêm/mục. Không thêm lượt gọi model.
- V33 chỉ thêm một ID cho tên tổ chức đầy đủ khớp nguyên văn trong cửa sổ riêng 32 segment/600 giây, dừng tiêu đề nghị sự; không rút ngắn cầu nối của cửa sổ cũ. Vai trò chính thức chưa có từ ngữ chứng thực trong nguồn của confirmation_items chuyển sang trích đoạn cần kiểm tra. Số hiệu phụ sau quan hệ sửa/thay văn bản được đánh dấu chưa rõ khi nguồn có các biến thể gần nhau cùng nhóm; giữ số hiệu chính, không xử lý danh sách nhiều văn bản và không sửa trích đoạn nguyên văn.
- V34 kiểm người nói được quy tên ở mọi thì ("states", "urges", "said") và tên trước danh từ phát biểu ("X testimony", "X comments"). Tên có chức danh hoặc được nguồn coi là người (kính ngữ, tự giới thiệu, thứ tự gọi phát biểu) cần nhận diện cục bộ trong nguồn riêng của mục: lời tự giới thiệu, câu báo cáo trực tiếp, lời giao lượt đúng tên ngay trước lượt nói hoặc lời cảm ơn trực tiếp ngay sau. Danh sách, điểm danh, cảm ơn người khác, nhãn người nói hay ASR sai chính tả không đủ. Không đạt thì mã bỏ phần quy tên đầu câu bằng hậu tố nguyên văn, nếu không có thì chuyển sang trích đoạn cần kiểm tra. Tên tổ chức không chức danh nằm ngoài phạm vi. Ở confirmation/action items, chủ thể nhóm đứng đầu (hội đồng, ủy ban, ban, commission) phải được nguồn của mục nêu; nhãn hồ sơ như "Council Bill" và danh từ chung ở giữa câu không bị xét. Việc "hoàn thành" một sản phẩm mà nguồn chỉ nêu tiến độ một phần ("much of the work needed to") cũng chuyển sang trích đoạn. Prompt kiểm ngữ nghĩa thêm các quy tắc này; prompt nguồn, ChatGPT và mẫu ngắn giữ nguyên. Không thêm lượt gọi.
- V32 thêm liên kết provenance cho tên viết tắt/tên đầy đủ và khoảng thời gian cùng số/đơn vị trong cửa sổ 16 segment/180 giây; tên viết tắt không dùng suy người nói. Cùng mục nghị sự có số hồ sơ/tiêu đề và kết quả đã trích, mã nối từ nội dung thiếu trong cửa sổ 32 segment/360 giây, dừng ở tiêu đề khác kể cả khi có từ chỉ kết quả. Overview chỉ nhận liên kết viết tắt ở strict. Tất cả liên kết mới xét sau liên kết cũ, không bỏ nguồn cũ, không cắt liên kết để vừa trần và không thêm lượt gọi.
- `notes_context.py` thêm neo số hồ sơ ngắn có nhãn và câu kết quả gần kiến nghị cho Gemini.
  Neo có cấu trúc tìm tối đa 32 segment/360 giây: tiêu đề cùng số hồ sơ hoặc khối biểu quyết
  kế tiếp có đúng tên người bỏ phiếu. Dừng ở tiêu đề khác, kể cả bên trong khối; không suy
  hướng bỏ phiếu từ ASR. Giữ cửa sổ thường 16 segment/180 giây và trần thêm 12 ID/mục;
  khối không vừa thì không thêm, không cắt và không chiếm chỗ trích dẫn cũ. Liên kết là
  provenance, không phải chứng minh.
- Antigravity gửi và đếm đúng schema tùy chọn trong ngân sách RPC. ChatGPT/model fallback giữ
  thông điệp mặc định; schema công khai 1, ledger 2, một lượt repair dùng chung và các trần giữ nguyên.

**Đo và đánh đổi.** V32 toàn chuỗi mới: 459.075208 giây, 12 call thực tế, 0 cache; 141 mục,
còn 3 vấn đề nguồn. V33 toàn chuỗi mới: 503.474369 giây, 12 call thực tế, 0 cache; 157 mục,
11/12 nội dung (1 một phần), 7/7 ý quan trọng, 0 ID sai nhưng còn 5 khẳng định quan trọng
thiếu căn cứ. Chưa đạt. V34 phát lại 12 phản hồi v33 đã lưu: 10 request trùng khớp, 2 request
kiểm ngữ nghĩa đổi (chỉ thêm biến thể ẩn danh và quy tắc mới; mọi text ref được dùng giữ nguyên
câu chữ) dùng lại phản hồi cùng bước và cùng ref. Kết quả 157 mục, 0 ID sai, chỉ năm mục lỗi
đổi (hai bỏ quy tên, ba sang trích đoạn), quyết định giữ nguyên. Đây là replay kỹ thuật, không
phải replay SDK nguyên vẹn hay lần đo mới; v34 chưa được nghiệm thu. Nguồn cục bộ:
`reports/.notes-gemini-fix-local-20261108/` `v33-score-a/report.md`, `v33-score-b/report.md`,
`v34-writer/report.md`.

Thêm một lượt kiểm ngữ nghĩa giúp sửa việc gắn tên/ngữ cảnh mà kiểm từ vựng không xác định
được; chi phí tăng so với bản final tự do. Không dùng tóm tắt mạnh hơn vì làm mất sự kiện.
Ẩn danh chỉ bỏ phần quy thuộc/bổ ngữ đầu câu; trường hợp không có biến thể hoặc nguồn đủ rõ
phải giữ ở mục cần xác nhận. Chất lượng phán đoán vẫn phụ thuộc model. Tác vụ ghim prompt cũ
đang chờ sẽ lỗi `notes_contract_changed` sau nâng cấp và cần tạo lần chạy mới.

Issue [#183](https://github.com/nguyencanhtrung/asr-studio/issues/183).
Tag: architecture, quality, performance. Đích: `docs/backend-contract.md`,
báo cáo nghiệm thu (đã lưu ngoài Git). Dữ liệu chi tiết chỉ lưu cục bộ, không đưa vào tài liệu.

### #183 (tiếp) — Gemini reconcile hai view song song (`notes-hierarchical-v35`)

**Vấn đề.** Lần đo thực tế v34 bị ngắt ở hạn 660 giây (wall 665,271395749005 giây), không có
Notes cuối; đây là lỗi và không có điểm chất lượng. Đã ghi 12 phản hồi hoàn tất, không phải
một lượt chạy trọn vẹn. Reconcile chính (call 10) mất 309,379 giây, 57.533 token đầu ra, trong đó
43.683 token suy luận; repair (call 11) mất 98,588 giây, 14.716 token đầu ra, 14.412 token suy
luận. Hai lượt này chiếm 407,967 giây. Lần đạt chất lượng gần nhất vẫn là v33: chưa đạt
(5 khẳng định quan trọng thiếu căn cứ), 503,474369 giây, 12 call, 0 cache.

**Thiết kế.** Chỉ với Gemini đã đăng ký trên nhánh fact inventory, `ReconcileLedger.partitions()`
chia sổ thành tối đa `MAX_RECONCILE_PARTS` = 2 view liên tục, cân bằng. Mỗi view có toàn nguồn và
giữ ref toàn cục, chỉ sở hữu mục của mình. Mục của view kia là ngữ cảnh chỉ đọc, không có ref.
Chỉ view đầu được thêm mục; schema, parser và repair của view sau từ chối mục thêm. Hai request
chạy song song, mỗi request có closure, kế hoạch repair, schema, parser riêng. Lượt repair
duy nhất, trần call toàn cục và trần reduction vẫn dùng chung, cả hai view đều bị tính.
Một view lỗi dừng view còn lại và tác vụ lỗi, không công bố gì. `combine_results` chỉ nhận đủ
các view, kiểm lại và gộp một lần. Manifest `source_audit` thêm `part_count` và
`provider_call_indices`. ChatGPT, model chưa đăng ký và ca ngắn giữ đúng request cũ.
`semantic_audit` (tối đa hai phần), các trần tài liệu và cách giữ Notes cũ không đổi.

**Đánh đổi.** Mỗi view gửi lại toàn nguồn và toàn sổ, nên token đầu vào gần gấp đôi. Đổi lại,
mỗi view tạo khoảng nửa bản vá, và thời gian chờ là thời gian của view chậm hơn. Fixture dự kiến
9 map + 2 reconcile + 2 kiểm ngữ nghĩa = 13 call, thêm 1 nếu dùng repair chung (14).
`MAX_PROVIDER_CALLS` vẫn là 54. Request dài đổi nên không replay nguyên vẹn được, chỉ có kiểm
tích hợp tổng hợp. Chất lượng và thời gian v35 chưa đo. Nguồn cục bộ:
`reports/.notes-gemini-fix-local-20261108/eval-v34-physical/` (`interrupted.json`,
`physical.log`, `capture/call-0010.json`, `capture/call-0011.json`).

### #183 (tiếp) — Kiểm ngữ nghĩa bốn phần, quyết định rõ cho mọi mục (`notes-hierarchical-v36`)

**Vấn đề.** Lần đo thực tế v35 chưa đạt: 10/12 (2 mục một phần), 7/7 ý quan trọng, 3 khẳng định
quan trọng thiếu căn cứ, 0 ID sai, 598,342213 giây, 14 call, 0 cache. Ba lỗi: tổ chức trong một
mục overview không nằm trong nguồn của chính mục dù nguồn có; đối tác dịch vụ bị nâng thành bên
phát triển do gộp vai trò qua hai hạng mục liền kề; một lời đề nghị gắn tên người nói chỉ dựa vào
lời tự giới thiệu ở xa và sự liên tục vai trò, không có nhân chứng cục bộ. Bản vá thưa v1 chỉ liệt
kê mục cần đổi, nên mục không được nhắc vẫn được giữ mà không có quyết định của model.

**Thiết kế.** Chỉ với Gemini đã đăng ký:

- `semantic_audit` chia mục thành tối đa `MAX_AUDIT_PARTS` = 4 phần liên tục, cân bằng, không
  chồng lặp (`min(4, N)` phần; 0 hoặc 1 mục: một phần). Mỗi phần có toàn nguồn, giữ ref toàn cục,
  chỉ sở hữu ref của mình và chạy song song qua controller chung (số luồng = số phần).
- `AUDIT_VERSION` = 2: phản hồi đúng bốn trường `audit_version`, `verified`, `changes`,
  `unresolved_refs`. `verified` là object bắt buộc có đủ mọi ref sở hữu, giá trị boolean:
  `true` khi giữ nguyên đã kiểm, `false` khi ref có đúng một thay đổi hoặc nằm trong
  `unresolved_refs`. Thiếu ref, ref lạ, ref của phần khác, giá trị không phải boolean hay
  quyết định mâu thuẫn đều làm phần lỗi và đi vào repair dùng chung. Chỉ gộp `verified` của các
  phần đủ và rời nhau, rồi parse bản gộp một lần dưới trần 64.000 byte. Manifest thêm số mục đã xét
  và số mục model xác nhận; đây là độ phủ quyết định, không phải điểm chất lượng.
- Vai trò phụ không chắc chắn: khi một lõi định lượng độc lập đứng trước vị ngữ trách nhiệm ở
  cuối có tên bên thực hiện, mã sinh biến thể `.p` (và kết hợp với ẩn danh/điều khoản trong trần
  biến thể) thay đúng một cụm đó bằng nhãn cố định `[responsibility unclear]` / `[vai trò chưa rõ]`.
  Lõi trước/sau giữ nguyên byte; không đụng chữ số, ngày, phủ định, điều kiện, tình thái, đơn vị,
  vai trò chính, trích dẫn, biểu quyết/phê duyệt hay số hồ sơ chính. Model chỉ chọn ref, không viết
  câu mới; manifest đếm `responsibility_unclear` riêng.
- Prompt map fact inventory của Gemini đã đăng ký thêm quy tắc chung: giữ bước tiếp theo cùng điều
  kiện kích hoạt, tiên quyết hoặc lần phê duyệt sau; hạn chót không thay bước tiếp theo; gắn vai trò
  của từng bên với đúng đối tượng/hạng mục, danh sách nhiều bên không cho mỗi bên cùng vai trò, không
  chuyển bên hay vai trò sang ví dụ liền kề. Không có từ khóa hay thực thể của bộ dữ liệu. ChatGPT,
  model chưa đăng ký và Gemini ca ngắn giữ đúng request cũ.

**Đánh đổi.** Bốn phần nhỏ hơn mỗi phần gửi lại toàn nguồn, nên token đầu vào kiểm ngữ nghĩa tăng
khoảng gấp đôi so với hai phần; thời gian chờ là phần chậm nhất. Chi phí và thời gian chưa đo.
Fixture dự kiến 9 map + 2 reconcile + 4 kiểm ngữ nghĩa = 15 call, thêm 1 nếu dùng repair chung (16);
`MAX_PROVIDER_CALLS` vẫn 54, trần mỗi request và bản gộp 64.000 byte không đổi. Quyết định rõ cho
mọi mục chỉ chứng minh độ phủ, không chứng minh model đúng về ngữ nghĩa; biến thể vai trò chưa rõ là
nhãn không chắc chắn, không khẳng định vai trò. Chất lượng và thời gian v36 chưa đo; v35 vẫn là kết
quả thực tế mới nhất. Nguồn cục bộ: `reports/.notes-gemini-fix-local-20261108/`
(`v35-physical-qualification.json`, `v35-score-a/report.md`, `v35-score-b/report.md`).

### #183 (tiếp) — Liên kết hồ sơ/số lượng đầy đủ và nguồn hiển thị có giới hạn (`notes-hierarchical-v37`)

**Vấn đề.** Lần đo thực tế v36 chưa đạt: 12/12, 7/7 ý quan trọng, 3 khẳng định quan trọng thiếu
căn cứ, 0 ID sai, 181 mục, 636,865098 giây (trên 600), 15 call, 0 cache. Cả ba lỗi là thiếu trích
dẫn: sự kiện có trong nguồn nhưng không nằm trong nguồn của chính mục (một mục overview, hai mục
key_topics). Mỗi phần kiểm ngữ nghĩa gửi lại toàn nguồn: 557 segment, tổng 771.809 byte prompt
cho bốn phần.

**Thiết kế.** Chỉ với Gemini đã đăng ký:

- Liên kết ngữ cảnh sau call cuối thêm chế độ `complete_bindings` (mặc định tắt, chỉ bật cùng
  strict trên nhánh fact inventory). Số hồ sơ có nhãn rõ (bill, resolution, ordinance,
  appointment...) mà nguồn của mục chưa có được nối với tiêu đề nghị sự gần nhất phía trước có
  đúng số hồ sơ đó, trong cửa sổ 32 segment/360 giây, dừng khi đổi mục nghị sự. Cụm số lượng
  nguyên văn (con số cùng danh từ cụ thể) nằm giữa hai đoạn đã trích của mục, cùng mục nghị sự,
  được nối với segment chứa đúng cụm đó. Không đoán hay sửa chữ số, không ghép danh sách, không
  suy ra số lượng hay vai trò. Overview chỉ nhận thêm liên kết hồ sơ có nhãn trong chế độ này.
  Liên kết mới xét sau liên kết cũ, giữ thứ tự ID cũ, thêm trọn nhóm hoặc không thêm, trong trần
  12 ID thêm/mục và trần tham chiếu. Đây là liên kết nguồn, không phải bằng chứng ngữ nghĩa;
  không sửa câu chữ/metadata.
- Mỗi phần kiểm ngữ nghĩa chỉ thấy nguồn hiển thị: mọi segment các mục của phần trích dẫn, ứng
  viên liên kết strict (chạy chỉ đọc trên bản sao chỉ có các mục của phần, cùng
  `complete_bindings`) và một segment kề trước/sau mỗi đoạn đã trích, cùng mục nghị sự và cách
  không quá 120 giây. Không bỏ hay cắt ID của mục; ID, thứ tự và thời điểm toàn cục giữ nguyên.
  `source_scope` nêu tổng số segment, vị trí gốc của segment hiển thị và các khoảng bị lược;
  hai segment ở hai bên một khoảng lược không liền kề, không suy ra lượt nói hay cùng người nói.
  Nguồn hiển thị cũng là phạm vi trích dẫn của request: ID không hiển thị bị từ chối kể cả khi có
  trong toàn nguồn, rồi đi vào repair dùng chung; bản gộp từ chối ID mà phần đó không được thấy.
  Phần không có mục dùng toàn nguồn. Các kiểm tra tất định của mã vẫn đọc toàn nguồn.

**Đánh đổi.** Trên bốn phần thực tế của v36 (call 12-15, dựng lại đúng từng mục), nguồn hiển thị
giảm prompt từ 771.809 xuống 323.790 byte (0,4195), giữ mọi ID của mục; 7/9 ID mà model v36 đã
thêm vẫn hiển thị, 2 ID ở xa hơn sẽ bị từ chối và đi vào repair hoặc mục giữ nguyên. Đây là giảm
dữ liệu đầu vào, không phải bằng chứng về thời gian: thời gian v36 theo token đầu ra/suy luận.
Model có thể không thấy segment ở xa làm rõ hoặc mâu thuẫn; chất lượng cần chấm mù. Reconcile hai
view vẫn đọc toàn nguồn. Không thêm call, pass hay model; `MAX_PROVIDER_CALLS` 54, bản gộp 64.000
byte, một repair dùng chung và fixture 15 call (+1 repair, tối đa 16) không đổi. ChatGPT và ca ngắn
giữ đúng request cũ. Chất lượng và thời gian v37 chưa đo. Nguồn cục bộ:
`reports/.notes-gemini-fix-local-20261108/` (`v36-physical-qualification.json`,
`v36-runtime-proof.json`, `v36-score-a/report.md`, `v36-score-b/report.md`,
`v37-scope-plan/report.md`, `v37-audit-scope/scope-measure.json`).

### #183 (tiếp) — Kiểm ngữ nghĩa tám phần và tên người nói phải có trong nguồn (`notes-hierarchical-v38`)

**Nguyên nhân đo được.** Lần đo mới v37 mất 660,67189 giây (15 lượt gọi thật, 0 cache, 193 mục,
0 ID không hợp lệ), vượt trần 600 giây. Theo capture: map xong ở khoảng 162 giây, reconcile hai
view toàn nguồn xong ở khoảng 387 giây, bốn phần kiểm ngữ nghĩa (49/48/48/48 mục) xong sau
186,946/225,611/250,046/273,530 giây. Phần chậm có khoảng 39.000 token suy luận; prompt nhỏ hơn của
v37 không rút ngắn thời gian. Nút thắt là đầu ra/suy luận tuần tự trong mỗi phần. Chấm mù v37:
10/12 mẫu (G12 một phần, G08 thiếu), đủ 7 ý quan trọng, 0 ID không hợp lệ, 2 khẳng định quan trọng
thiếu nguồn: hai mục đầu câu là tên người nói không chức danh đi với động từ "compared"/"affirmed";
nguồn của mục không có tên hay lời giao lượt, và tên không có nguyên văn trong transcript (lời giao
lượt chưa trích chỉ có biến thể ASR tách chữ).

**Thiết kế.**

- `MAX_AUDIT_PARTS` 4 → 8: `min(8, N)` tập mục liên tục, cân bằng (phần lớn hơn trước), không chồng
  lặp; N < 8 thì N phần một mục, không tạo phần rỗng. Executor chạy `len(parts)` phần song song,
  như trước. Hợp đồng mỗi phần giữ nguyên: nguồn hiển thị, `audit_version` 2 với `verified` bắt
  buộc boolean cho mọi ref sở hữu, mọi phần phải hợp lệ rồi mới gộp và áp một lần, một phần lỗi
  làm tác vụ lỗi, bản gộp tối đa 64.000 byte, một repair dùng chung, `MAX_PROVIDER_CALLS` 54. Không
  thêm pass kiểm hay nới guard; reconcile hai view toàn nguồn và map ba worker không đổi. Fixture
  dài: 9 map + 2 reconcile + 8 kiểm = 19 call, tối đa 20 với repair dùng chung.
- Danh mục động từ quy lời (`ATTRIBUTION_FORMS`) thêm `compare`, `affirm` ở mọi thì; danh sách
  động từ cũ của liên kết ngữ cảnh chung (ChatGPT) giữ nguyên.
- `unverified_speakers`: tên quy cho người nói ở đầu câu mà không có đúng nguyên tên (so khớp cả
  từ, không phân biệt hoa thường) ở bất kỳ đâu trong toàn nguồn cũng cần bằng chứng cục bộ như tên
  có chức danh; không có thì mã bỏ phần quy tên bằng hậu tố nguyên văn hoặc chuyển mục sang trích
  đoạn cần kiểm tra. Bằng chứng tự giới thiệu, câu báo cáo, lời giao lượt/cảm ơn cục bộ đã trích
  không đổi. Tên tổ chức không chức danh có trong nguồn vẫn ngoài phạm vi; tên tổ chức không có
  trong nguồn bị xử lý như trên.

**Đánh đổi.** Tám phần nghĩa là gấp đôi request song song và lặp lại chỉ dẫn/schema cùng segment
kề ở mỗi phần (tốn thêm token đầu vào, tăng rủi ro giới hạn tốc độ provider); mỗi phần ít mục hơn
nên thấy ít ngữ cảnh lân cận hơn. Quy
tắc tên vắng mặt là so khớp từ vựng: tên được model sửa đúng từ biến thể ASR cũng bị bỏ hoặc chuyển
kiểm tra; nhãn đầu câu viết hoa kết thúc bằng dấu hai chấm mà nguồn không có (ví dụ "Quote:") cũng
bị bỏ như một tên. Trên tài liệu v37 đã đóng băng, chạy lại bước kiểm tất định chỉ đổi đúng hai mục
thiếu nguồn (bỏ tên đầu câu), không mục nào khác. ChatGPT 11 call và bốn ca ngắn phát lại đúng
request, tài liệu giống hệt. Nguồn: `src/asr_studio/notes_semantic.py`,
`src/asr_studio/notes_context.py`, `src/asr_studio/notes_document.py`; hồ sơ cục bộ
`reports/.notes-gemini-fix-local-20261108/` (`v37-runtime-proof.json`,
`eval-v37-physical/capture/`, `v37-score-a/assessment.json`, `v37-score-b/assessment.json`).

**Kết quả đo v38 (09/11/2026, chưa đạt).** Lần đo thực tế gemini-3.8-flash trên cùng transcript cố
định (nguồn sha256 `c0a4de56…`, 557 segment): 517,149696 giây (≤ 600), 20 lượt gọi thật, 0 cache,
178 mục cuối (179 mục vào kiểm, 1 mục trùng nguyên văn được gộp), tám phần kiểm 23/23/23/22/22/22/22/22
mục với cùng guard, reconcile toàn nguồn, bản gộp 64.000 byte, trần 54 call. 20 call gồm 9 map,
2 reconcile, 1 repair reconcile dùng chung (call 12; `source_audit.provider_call_indices` [10, 12])
và 8 phần kiểm (call 13-20). So với v37 (cùng nguồn, mẫu đo): 660,67189 → 517,149696 giây; phần
kiểm dài nhất 273,53 → 163,754 giây; kiểm bắt đầu sau 386,775 → 353,095 giây. Không quy toàn bộ
chênh lệch cho việc chia phần: đầu ra, suy luận và số mục (193 → 178) khác nhau giữa hai lần.
Chấm mù độc lập (A, B; 89 + 89 = 178 mục): 7/12 mẫu (5 một phần, 0 thiếu), 5/7 ý quan trọng,
2 khẳng định quan trọng thiếu nguồn, 0 ID không hợp lệ. Tiêu chí chất lượng chưa đạt nên v38 không
được ghi là đạt; các mục lịch sử v36/v37 giữ nguyên. Hồ sơ cục bộ: `v38-runtime-proof.json`,
`v38-performance-comparison.json`, `eval-v38-physical/results/long.json`, `v38-score-a/assessment.json`,
`v38-score-b/assessment.json`.

### #183 (tiếp) — Lõi hồ sơ-kết quả ứng viên, nguồn nghị sự dài và guard thành tích (`notes-hierarchical-v39`)

**Vấn đề và nguyên nhân đo được (v38).** Lần đo v38 (517,149696 giây, 20 lượt gọi thật, 0 cache,
179 mục vào kiểm, 178 mục cuối, 8 phần kiểm) đạt 7/12 mẫu, 5/7 ý quan trọng, 2 khẳng định quan trọng
thiếu nguồn. Ba quyết định có kết quả biểu quyết trực tiếp trong nguồn bị chuyển thành trích đoạn
cần kiểm tra: model đánh dấu unresolved vì chi tiết phụ (mục đích, tên/chức danh, mã điều khoản phụ
ASR không rõ) hoặc thiếu tiêu đề hồ sơ trong nguồn của mục, nên ba mẫu chỉ còn một phần. Tiêu đề
nghị sự của một bổ nhiệm nằm 35 segment/524 giây trước kết quả, ngoài cửa sổ 32/360. Một khẳng định
thiếu nguồn ghép công việc người nói tự nhận ("we initiated in my committee") vào danh sách thành
tích của người được đề cử; khẳng định còn lại thiếu số lượng ở segment tiếp nối bị cắt câu.

**Thiết kế.**

- `notes_outcomes.outcome_core_candidate`: với mục `decisions` không phải trích đoạn, mã đề xuất
  một lõi ứng viên (không chứng minh sự thật của quyết định) gồm đúng chữ của văn bản gốc: một hồ sơ chính có nhãn và số (một họ hồ sơ, không danh
  sách/số nhiều), một động từ kết quả rõ ràng; kết quả biểu quyết và "as amended" chỉ khi chính lượt
  biểu quyết của kết quả nêu trực tiếp (mệnh đề kết quả hoặc các câu ngay trước nó trong segment đó
  và segment liền trước, dừng ở câu của lượt biểu quyết khác như sửa đổi hay hồ sơ có nhãn; "N in
  favor, unopposed/not opposed" là N-0; không đếm điểm danh, không suy số thiếu). Mục có phủ định,
  điều kiện, kiến nghị, biểu quyết tương lai hay câu hỏi không có lõi; nhãn "No.", danh từ riêng
  ("Plan") và tháng "May" không bị coi là phủ định/dự định/khả năng. Nguồn hỗ trợ chỉ lấy từ ID
  được trích và ứng viên strict `complete_bindings` của chính mục (cùng hợp đồng nguồn hiển thị);
  segment nêu riêng hồ sơ đó (ưu tiên tiêu đề nghị sự của đúng hồ sơ; danh sách/khoảng số cùng họ
  không nhãn như "Appointments 7401 and 7402" không nêu hồ sơ nào) phải đứng trước câu kết quả. Câu
  kết quả khẳng định trực tiếp với danh từ hồ sơ làm chủ ngữ ("The bill passed"), không phải câu
  hỏi, lời thuật lại hay nghi ngờ; không có hồ sơ có nhãn khác, tiêu đề hay chuyển mục từ hồ sơ đến
  hết câu kết quả (đọc toàn nguồn; nghị sự khác ở câu sau vẫn được), và không có câu thất bại trong
  pool. Tên, vai trò, ngày, mục đích và mã điều khoản phụ không vào lõi.
- Kiểm ngữ nghĩa có thêm text ref bất biến `.c` cho lõi ứng viên; chỉ một thay đổi hợp lệ của model
  (verified=false, ref không nằm trong unresolved) chọn `.c`, khi đó mã thêm ID ứng viên (trong trần,
  hiển thị, giữ ID cũ) rồi vẫn qua mọi guard tất định và kiểm tra tài liệu. Input liệt kê `source_ids` đề xuất ngay trên text_ref `.c` (chỉ `.c`, đều thuộc nguồn hiển thị, bằng đúng ID sẽ được nối; không phải bằng chứng) để model kiểm nhóm trích dẫn cuối. Ref unresolved luôn thành
  trích đoạn cần kiểm tra dù có `.c`: mã không ghi đè từ chối của model bằng nhận dạng từ vựng,
  vì chỉnh sửa nguồn, cơ quan khác và bất định có vô số biến thể ngôn ngữ; lõi ngắn hơn bất biến chỉ
  là lựa chọn thêm. Manifest đếm `core_selected` (model chọn, không tính vào `model_verified`);
  `core_preserved` luôn 0, đã loại bỏ, giữ cho tương thích. Mục khác, trích đoạn có nhãn và đường `.r`/`.p`/ẩn danh không đổi.
- Mã viết tắt luật (ví dụ SMC) sau nhãn `CB <số>` hoặc động từ sửa đổi được coi là tham chiếu pháp
  lý phụ, nên `.r` chỉ đánh dấu chưa rõ các số điều khoản, không che hồ sơ chính.
- Guard thành tích: mục nêu danh sách credentials/qualifications/experience bị chuyển sang trích
  đoạn cần kiểm tra khi một mục trong danh sách chỉ khớp (≥ 2 gốc từ nội dung, ≥ một nửa) với mệnh
  đề đã trích có sở hữu ngôi thứ nhất rõ ("we initiated", "my committee"), không phủ định, không có
  từ ngôi thứ ba, và không khớp mệnh đề nào khác. Không đổi vai trò, không viết lại câu.
- Liên kết strict `complete_bindings` (mặc định tắt, chỉ Gemini đã đăng ký): tiêu đề nghị sự rõ của
  đúng hồ sơ chính có thể được nối trong cửa sổ 64 segment/900 giây, qua lời nhắc cùng hồ sơ (sửa
  đổi/kiến nghị) nhưng dừng ở hồ sơ hay tiêu đề khác; số lượng nguyên văn thiếu có thể nối câu tiếp
  nối bị cắt phía sau (4 segment/120 giây, không qua kết câu/tiêu đề/chuyển mục). Cửa sổ 32/360 cũ,
  chế độ mặc định và strict không bật vẫn như cũ.
- Prompt kiểm (EN/VI) gọi `.c` là ứng viên, yêu cầu model kiểm nó với nguồn đã trích như `.o` (rút lại, lịch sử, ủy ban/cơ quan khác, điều kiện), chỉ chọn khi hồ sơ và kết quả được hỗ trợ và chỉ chi tiết phụ chưa rõ, nêu `.c`, "unopposed/not opposed" là 0 phiếu chống, và công việc người nói tự
  nhận không phải thành tích của người được đề cử. `AUDIT_VERSION` 2, 8 phần, 2 view reconcile toàn
  nguồn, 3 worker map, bản gộp 64.000 byte, trần 54 call, một repair dùng chung không đổi; không thêm
  pass hay model.

**Đo trước/sau.** Trước: số v38 ở trên. Bản phát lại tất định trước đó công bố lõi thay mọi ref
unresolved; cách đó bị bỏ vì mã ghi đè từ chối của model. Các bản vá v38 thô nay giữ nguyên
unresolved (trích đoạn); không điều chỉnh chúng để chọn `.c` và không có kết luận phục hồi chất
lượng. Ba lõi ứng viên đã biết vẫn được đề xuất cho lần chọn thật sau của model. Đây không phải đo
chất lượng hay thời gian. Đo thực tế v39 sau đó: 9/12 mẫu, 7/7 ý quan trọng, 3 khẳng định thiếu
nguồn, 701,858427 giây, 20 lượt gọi, 0 cache (`v39-physical-qualification.json`); chưa đạt, xem v40.

**Đánh đổi.** Lõi bỏ chi tiết phụ đúng của quyết định (tên, chức danh, mục đích); kết quả biểu quyết
xa hơn segment liền trước, gắn với lượt biểu quyết khác hoặc bị ASR làm sai không được giữ; câu
kết quả có chủ ngữ hay dấu câu ASR bất thường có thể không được chứng minh. Guard thành tích là so khớp từ vựng
tiếng Anh và có thể bỏ sót; mệnh đề lẫn ngôi thứ ba được để cho model. Mỗi quyết định thêm một lượt
liên kết strict chỉ đọc khi dựng kiểm. Nguồn: `src/asr_studio/notes_outcomes.py`,
`src/asr_studio/notes_semantic.py`, `src/asr_studio/notes_context.py`,
`src/asr_studio/notes_document.py`; hồ sơ cục bộ `reports/.notes-gemini-fix-local-20261108/`
(`v38-runtime-proof.json`, `v38-score-a/assessment.json`, `v38-score-b/assessment.json`).

**Gợi ý mệnh đề chưa nêu trong reconcile (v39).** Nguyên nhân đo trên sổ v38 (call 10/11/12):
reconcile không bỏ mục nào; 5/6 chỗ thiếu của ba mẫu một phần là mệnh đề có trong chính segment
mục map đã trích nhưng text bỏ sót (ngày/điều kiện sau báo cáo, tổ chức người nói đại diện, lý do,
bước của quy trình, sự ủng hộ). Prompt map vốn đã yêu cầu các ý này. Thiết kế: chỉ nhánh fact
inventory của Gemini đã đăng ký bật `include_clause_cues` (mặc định tắt; ChatGPT, mặc định và
Gemini ngắn không đổi byte). Mỗi view reconcile thêm `attention.unstated_clauses` cho ref nó sở
hữu: câu/mệnh đề nguyên văn từ segment mục đã trích, có < 30% từ nội dung trùng text, và có lớp
quan hệ chưa nêu (bước/giai đoạn có thứ tự, ngày/hạn, trình tự, nguyên nhân, đại diện, ủng hộ/phản
đối; EN/VI) hoặc số/từ viết hoa thiếu; bước có thứ tự được gợi ý cả khi trùng từ cao nếu text chưa
nêu bước nào. Ưu tiên: bước, ngày, rồi quan hệ, rồi số/tên; mỗi mục một gợi ý tốt nhất trước gợi
ý thứ hai. Trần: ≤ 2/mục, ≤ 48 và ≤ 16.384 byte UTF-8/view, trích ≤ 200 ký tự (cắt thì
`truncated`). Gợi ý chỉ là chỉ dẫn: ref không nêu vẫn hợp lệ; quy tắc có điều kiện yêu cầu update
có quote đúng nguyên văn, giữ mọi ý/phủ định/mức chắc chắn, không coi nhãn người nói là danh tính.
Không thêm pass, call, schema hay đường repair; repair không mang gợi ý. Đo đầu vào trên hai view
v38 dựng lại (payload trùng byte bản đã lưu): 48 gợi ý/view, prompt +10.431/+10.968 byte (≈ 5%),
dựng < 0,1 giây; 6/6 mục chứa chỗ thiếu có ít nhất một segment nhân chứng được gợi ý (6/8 segment;
8/8 khi bỏ trần). Đây chỉ là đo đầu vào, không phải đo chất lượng hay thời gian. Đánh đổi: so khớp
từ vựng, nhiều gợi ý nguyên nhân/ngày là nhiễu; mục nhiều hơn 48 thì phần sau mất gợi ý; model vẫn
có thể bỏ qua. Nguồn: `src/asr_studio/notes_reconcile.py`, `src/asr_studio/notes_pipeline.py`,
`tests/test_notes_unstated_clauses.py`; hồ sơ cục bộ `v39-omissions/report.md`,
`v39-clause-cues/engineering/cues-v38.json`, `v39-clause-cues/engineering/prompt-check.json`.

### #183 (tiếp) — Bốn view reconcile, năm worker map và quyết định gợi ý bắt buộc (`notes-hierarchical-v40`)

**Nguyên nhân đo được (v39).** Lần đo v39 (`v39-physical-qualification.json`): 9/12 mẫu (3 một
phần), 7/7 ý quan trọng, 3 khẳng định quan trọng thiếu nguồn, 0 ID sai, 701,858427 giây, 20 lượt
gọi, 0 cache. Thời gian (`v39-timing/report.md`, cộng theo đường găng): map 163,3 giây (3 worker,
chuỗi 3 call), reconcile 308,8 giây (2 view, thời gian theo số disposition xuất ra), repair 42,8
giây nằm trên đường găng, kiểm ngữ nghĩa 186,4 giây (phần chậm nhất trong 8). Chất lượng
(`v40-design/report.md`): view 0 liệt kê 26/26 ref chỉ có gợi ý mệnh đề, view 1 liệt kê 0/21, vì
prompt cho phép bỏ qua gợi ý; hai mẫu một phần và một khẳng định sai mức độ (mong muốn thành kết
quả) có gợi ý không được quyết định. Một khẳng định "đang chờ biểu quyết" còn giữ dù segment sau
ghi kết quả; câu superseded hiện hành ("chấp nhận một người không phải superseded") đẩy model giữ
trạng thái cũ.

**Thiết kế.**

- `ReconcileLedger.partitions`: tối đa `MAX_RECONCILE_PARTS` = 4 view liên tục, cân bằng (chênh
  nhau tối đa 1 mục, view lớn trước), không rỗng, `part` = (chỉ số, số view thật = `min(4, N)`).
  Mỗi view có toàn nguồn, giữ ref toàn cục, thấy mọi mục của view khác là ngữ cảnh chỉ đọc theo
  thứ tự sổ; chỉ view đầu được thêm mục (trần 16 cũ). `combine_results` vẫn đòi đúng các view theo
  thứ tự, không thiếu/lặp/lạ, đếm khớp phần sở hữu, kiểm lại tài liệu gộp với cùng trần. Chỉ nhánh
  fact inventory của Gemini đã đăng ký chia; mặc định và ChatGPT không đổi.
- Map fact inventory Gemini đã đăng ký chạy tối đa 5 worker (trước 3); ChatGPT giữ 3,
  map khác vẫn 2. Nội dung request không đổi.
- `cue_checked` (chỉ khi `include_clause_cues`): schema thêm object bắt buộc gồm đúng ref sở hữu
  có `attention.unstated_clauses`, mỗi ref một boolean; không có ref gợi ý thì không có khóa. `true`
  = update của ref bổ sung ít nhất một gợi ý quan trọng, bắt buộc có update; `false` = gợi ý không
  quan trọng với mục, mọi disposition hoặc không liệt kê. Thiếu, thừa (ref sở hữu không gợi ý),
  sai kiểu, `true` không có update làm ref đó lỗi; khóa ngoài ref sở hữu hoặc map không phải object
  là lỗi toàn cục (repair chung có giới hạn). Prompt (EN/VI) yêu cầu quyết định mọi gợi ý, gợi ý
  chỉ là chỉ dẫn, đọc toàn segment kể cả khi bị cắt. Manifest `source_audit.counts.cue_checked`
  đếm `checked`/`accepted`/`declined`: độ phủ quyết định của model, không phải bằng chứng đúng.
- Repair thưa giữ tính chất cũ: chỉ ref lỗi. Quyết định đã chấp nhận của ref khác được giữ trong
  `ReconcileRepair.cue_checked`; repair chỉ quyết định ref lỗi có gợi ý, thấy gợi ý và nguồn của
  chính chúng, với schema riêng (`schema(repair)`, pipeline gửi qua `repair_schema`); mã gộp rồi
  kiểm lại toàn bộ map. Vẫn một repair dùng chung cho mọi view và kiểm ngữ nghĩa; một view lỗi làm
  tác vụ lỗi, không công bố gì.
- Quy tắc sửa (EN/VI, chỉ ledger có gợi ý, cả prompt chính và repair): update sửa mọi mệnh đề phụ
  không có căn cứ và giữ phần có căn cứ; nỗ lực/mong muốn/kêu gọi/cơ hội không phải kết quả hay chỉ
  thị; trạng thái đang chờ/kiến nghị/đề xuất/dự kiến phải đối chiếu kết quả ghi ở segment sau của
  cùng hồ sơ trong toàn nguồn, trích cả hai giai đoạn. Guard dùng chung giữ mọi từ chắc chắn/phủ
  định của text gốc (pending, proposed, may, ...) vẫn giữ nguyên, nên prompt dạy giữ từ đó như bổ
  ngữ lịch sử ("previously pending ...; later confirmed"), hoặc remove superseded khi mục khác đã nêu
  kết quả; câu superseded được làm rõ: người/kế hoạch đã chấp nhận không lỗi thời, khẳng định "vẫn
  đang chờ" thì có thể. Prompt `_instructions` chung không đổi byte, nên ChatGPT không đổi.
- Kiểm ngữ nghĩa (EN/VI) thêm: mức độ, hoàn thành và trạng thái hiện tại là khẳng định trọng yếu;
  riêng kiến nghị của ủy ban không xác lập quyết định cuối còn chờ. Không thêm rewrite/xóa chữ,
  vá tên từ vựng hay ghi đè quarantine.
- Không đổi: trần 54 call, 24 reduction, một repair, 8 phần kiểm, 64.000 byte, gợi ý ≤ 2/mục,
  ≤ 48 và ≤ 16.384 byte/view, ≤ 200 ký tự. Ở 24 chunk: 24 map + 4 reconcile (1 + 3 view thêm vào
  trần reduction) + ≤ 8 kiểm + 1 repair ≤ 54 (`tests/test_notes_parallel_reconcile.py`).

**Đo thực tế v40 — chưa đạt.** 298,034664 giây, 14 lượt gọi, 0 cache; lỗi
`notes_invalid_output`, không tạo Notes. Không có điểm chất lượng hoặc thời gian toàn chuỗi thành
công cho v40. Nguồn cục bộ: `v40-physical-qualification.json`.

**Đánh đổi.** Bốn lần prefill toàn nguồn (~0,92 MB prompt reconcile) có thể chậm nếu provider giới
hạn; nhiều view hơn thì nhiều cơ hội một view lỗi, trong khi vẫn chỉ một repair; `cue_checked`
thêm ~10 byte/ref gợi ý và buộc update/không cho mỗi gợi ý. Bản phát lại reconcile Gemini v39
thiếu `cue_checked` nên không phát lại được; cần đo
thực tế mới. Nguồn: `src/asr_studio/notes_reconcile.py`, `src/asr_studio/notes_pipeline.py`,
`src/asr_studio/notes_semantic.py`, `tests/test_notes_cue_checked.py`,
`tests/test_notes_partitioned_reconcile.py`, `tests/test_notes_parallel_reconcile.py`; hồ sơ cục
bộ `v39-physical-qualification.json`, `v39-timing/report.md`, `v40-design/report.md`.

### #183 (tiếp) — Gom lỗi các view vào một repair dùng chung (`notes-hierarchical-v41`)

**Nguyên nhân.** V40 dừng sau 298,034664 giây, 14 lượt gọi, 0 cache, không có Notes
(`v40-physical-qualification.json`). Phát lại đúng phản hồi primary đã lưu: hai view hợp lệ,
hai view có tổng bốn ref lỗi tên/số chưa đủ nguồn. Mỗi view tự xin repair làm một view dùng hết
lượt sửa trong khi view khác vẫn lỗi (`v40-failure-diagnosis/primary-errors.json`).

**Thiết kế.** Thu kết quả primary của các view trước; giữ nguyên view hợp lệ và gom view lỗi
vào một request repair. Mỗi phần sửa vẫn dùng ledger, ref, quyết định gợi ý đã chấp nhận,
nguồn hiển thị, schema và bộ kiểm riêng. Mọi phần phải hợp lệ trước khi gộp/công bố; không nới
kiểm tra nguồn, không thêm lượt repair hay bước đối chiếu toàn nguồn. Trần phản hồi repair áp
dụng cho toàn gói theo byte UTF-8; primary cũng dùng cùng guard raw 64.000 byte. `provider_call_indices` vẫn theo view: chỉ số repair lặp nếu cùng request
sửa nhiều view, không phải nhiều lượt gọi; `provider_calls` đếm request thực tế. Mặc định và
ChatGPT giữ hành vi cũ.

**Đánh đổi và nghiệm thu.** Chờ đủ primary rồi mới sửa có thể làm repair bắt đầu muộn hơn;
gói không vừa ngân sách hoặc còn lỗi sau sửa vẫn dừng toàn tác vụ. Chưa đo v41; điểm chất lượng
9/12, 7/7 ý quan trọng và 3 khẳng định thiếu nguồn vẫn thuộc lần Notes hoàn chỉnh v39, không
phải v40/v41 (`v39-physical-qualification.json`). Tag: architecture; đích: `docs/backend-contract.md`;
[issue #183](https://github.com/nguyencanhtrung/asr-studio/issues/183),
[PR #184](https://github.com/nguyencanhtrung/asr-studio/pull/184).

### #183 (tiếp) — Nguồn tally của overview và bằng chứng owner cục bộ (`notes-hierarchical-v42`)

**Nguyên nhân đo được.** V41 hoàn chỉnh: 420.570653 giây, 22 lượt gọi,
0 cache; 11/12 nội dung, 7/7 ý quan trọng nhưng còn 2
khẳng định thiếu nguồn (`v41-physical-qualification.json`, `v41-score-a/g04-clarification.md`).
Một overview nêu nhất trí nhưng chỉ trích tiêu đề/kết luận, thiếu tally ngay trước kết luận;
một owner dựa vào lời tự giới thiệu ở xa, không gắn với lượt cam kết được trích.

**Thiết kế.** Chỉ Gemini đã đăng ký: overview có claim biểu quyết được nối thêm đúng segment
ngay trước kết luận nếu nêu tally rõ, cùng hồ sơ đã chứng minh, trong cửa sổ cũ. Bỏ qua kết quả
có phản đối/mơ hồ, hồ sơ khác hoặc ID của mục tiếp theo sau kết luận; không suy diễn số hay sửa
text, giữ các trần ID. Guard `unverified_owner` giữ bằng chứng giao việc/nêu tên trực tiếp hoặc
nhận diện trong lượt nói cục bộ; nhãn speaker chỉ chia lượt. Lời tự giới thiệu xa hay lượt cam
kết chưa xác định không đủ để giữ owner. Mơ hồ thì chỉ đặt owner null, giữ text/deadline/nguồn.
`owner_unverified` đếm guard này; `cleared_owner` vẫn chỉ đếm lệnh của model, `model_verified`
vẫn là tổng Boolean gốc. Không thêm lượt gọi, không sửa prompt ChatGPT.

**Kiểm chứng và đánh đổi.** Ngoại tuyến trên đầu ra v41: nối đúng 3 ID tally, giữ câu chữ và
bỏ owner không chứng minh được (`v42-root-engineering.json`); không phải phép đo v42. Owner có
thể bị bỏ khi thiếu nhận diện cục bộ, ưu tiên không gán sai người. V42 chưa đo thực tế; không
ghép thời gian v41 với kiểm tra mã mới. Lượt v42 đầy đủ đo 500.522354 giây,
22 lượt gọi, 0 cache; 7/12 nội dung, 5/7 ý quan trọng,
0 khẳng định quan trọng thiếu nguồn, 0 ID sai trên 141 mục:
chưa đạt độ phủ (`v42-physical-qualification.json`, `v42-score-a/assessment.json`,
`v42-score-b/item73-clarification.md`). Tag: architecture; đích: `docs/backend-contract.md`;
[issue #183](https://github.com/nguyencanhtrung/asr-studio/issues/183),
[PR #184](https://github.com/nguyencanhtrung/asr-studio/pull/184).

### #185 — Tải OMP release có giới hạn và kiểm tra toàn vẹn

Hai build ARM64 của [PR #184](https://github.com/nguyencanhtrung/asr-studio/pull/184)
bị HTTP 504 ở URL release OMP. Cùng asset với `?download=1` trả HTTP 200 và khớp SHA-256
hiện hành (nguồn cục bộ: `reports/.notes-gemini-fix-local-20261108/final-test/arm64-attempt2.log`,
`omp-arm64-body-sha256.txt`). Dockerfile dùng tham số tải asset và retry hữu hạn cho cả
binary/license: 3 retry, chờ 2 giây, cửa sổ retry 180 giây, connect 15 giây, mỗi transfer 180 giây.
Giữ OMP 18.5.0, SHA-256, HTTPS/TLS và license; lỗi cuối/checksum vẫn làm build thất bại.
Đánh đổi: lỗi mạng có thể kéo dài build trong giới hạn trên, không bỏ kiểm tra hay dùng mirror.
Issue [#185](https://github.com/nguyencanhtrung/asr-studio/issues/185).
Tag: operations. Đích: `Dockerfile`.

## Notes transcript acceptance scope — issue #88 (2026-11-08)

- Problem: the original dataset issue mixed Notes-from-transcript checks with
  audio, diarization and end-to-end acceptance, so a usable transcript benchmark
  could not resolve it.
- Decision: the operator narrowed #88 to a public continuous meeting transcript,
  immutable source/gold prepared before output, and a real bounded Notes run with
  valid schema and citation IDs. Content-quality acceptance remains in #79.
- Evidence: [the resolved criteria and measured receipt in #88](https://github.com/nguyencanhtrung/asr-studio/issues/88).
  Original audio requirements remain in that issue's historical section and are
  outside this Notes task; this change does not certify ASR accuracy or audio
  processing time.
- Trade-off: this closes the transcript-fixture gap without claiming representative
  audio coverage. It does not relax the frozen content gate for #79.
- Follow-up: #79 and PR #181; tag: acceptance; target: Notes acceptance documentation.

### #183 — Sửa ngắn nội dung tại bước kiểm nguồn (`notes-hierarchical-v43`)

**Nguyên nhân.** Giao thức chỉ cho chọn câu/biến thể sẵn có hoặc cách ly cả mục. Trên cùng
đầu vào đã lưu, nhánh cũ cách ly kết luận bill trong khi nhánh mới sửa phần phụ và giữ
kết quả có nguồn (`revised-v43/pilot/results/A-5.json`, `B-5.json`).

**Thiết kế.** Semantic audit hiện có nhận `revised_text` tùy chọn, chỉ với ref `.o` được
model đánh dấu thay đổi; không thêm lượt gọi. Giới hạn ký tự `max(300, ceil(1.5 × độ dài
câu gốc))`, cùng trần byte/mục/tài liệu hiện hành. Giữ ID cũ, chỉ thêm ID hiển thị trong
chính phần kiểm; owner/deadline chỉ giữ hoặc xóa. Bộ lọc token số/mã là kiểm cấu trúc,
không chứng minh nghĩa; điều kiện/phủ định và chuẩn hóa ASR vẫn cần model và đối chiếu
độc lập. Các guard nguồn/owner hiện hành tiếp tục chạy. Coverage ghi `model_revised`
và `revised_refs`, bao gồm cả đề xuất sau đó bị guard cách ly; đây không phải số mục
được chứng minh đúng. Mặc định tắt, chỉ nhánh Gemini đã đăng ký bật; map/reconcile và
ChatGPT giữ nguyên. Nguồn hợp đồng: `revised-v43/contract.json` và mã hiện hành.

**Đo kiểm có kiểm soát.** Pilot gửi 8 request thật, 0 cache, cùng đầu vào
và 4 phần kiểm mỗi nhánh; bốn phần còn lại dùng phản hồi đã lưu.
Nhánh cũ có 14 mục cách ly/1972 từ review; nhánh mới
7 mục/845 từ, 3 đề xuất sửa. Không phải lượt tạo Notes đầy đủ,
không dùng 205.301654 giây của pilot làm thời gian nghiệm thu (`revised-v43/pilot/results/summary.json`,
`runtime-proof.json`). Đối chiếu độc lập: giữ đủ hai critical và 3/4 nhóm mục tiêu nhưng còn 1 mục thiếu nguồn, 0 ID sai; pilot không đạt. Không mở lượt đầy đủ theo giới hạn đã thống nhất (`revised-v43/pilot-qualification.json`, `pilot-assess/root-blocker-proof.json`).

**Đánh đổi.** Cho sửa câu đủ khả năng giữ lõi và phục hồi quan hệ; schema không bảo đảm
sự thật. Giữ menu biến thể cũ để giới hạn thay đổi. Không tiếp tục mở rộng nguyên văn,
không dùng xóa token làm bằng chứng giữ nghĩa. Một mẫu A/B không chứng minh ổn định.

**Theo dõi.** [#183](https://github.com/nguyencanhtrung/asr-studio/issues/183),
[PR #184](https://github.com/nguyencanhtrung/asr-studio/pull/184); chỉ xem xét lượt đầy đủ
sau pilot đạt, không tự mở vòng thử tiếp nếu thất bại. Tag: architecture; đích:
`docs/backend-contract.md`.

**Giới hạn tại pilot trước bản sửa dưới đây.** Kiểm tra adversarial xác nhận bản sửa có thể khôi phục số ASR đã bị đánh dấu chưa rõ (`revised-v43/root-quantity-regression.json`, `test/quantity_probe.txt`); đây là hồi quy bắt buộc sửa. Bộ test đầy đủ bị timeout 1.200 giây, có một dấu lỗi trước khi dừng, chưa có summary; không coi là pass (`revised-v43/test/full.rc`, `test/report.md`).


### #183 — Giữ dấu số ASR và nguồn cho từng hồ sơ trong nhóm

**Nguyên nhân.** Rewrite bỏ qua dấu số ASR; danh sách hồ sơ chỉ gắn nguồn thành viên đầu.
Hai ca tái hiện trên phản hồi đã lưu: trước 0/2, sau
2/2 đạt (`required-fixes-r2/frozen-before-proof.json`,
`current-green-proof.json`, trong hồ sơ cục bộ nêu ở báo cáo nghiệm thu).

**Thiết kế.** Áp lại bộ đánh dấu số trên nguồn cuối của câu sửa. Liệt kê thành viên theo
loại/số; nối nguồn strict trong cửa sổ và trần hiện hành trước khi cách ly nhóm chưa đủ
nguồn, cả mục giữ nguyên. Gộp bản vá giữ riêng nguồn hiển thị của phần sở hữu; số lượng
thuần và số hồ sơ khác loại không thay thế bằng chứng. Giữ câu/ID cũ; bộ đếm model giữ
nghĩa ban đầu. Không đổi prompt/schema hoặc thêm bước.

**Kiểm chứng.** Fast bản cuối 2185 pass/557 skip (`short-fix/fast.log`).
Full trước bổ sung nhánh mã hồ sơ ngắn: `2728 passed, 10 skipped in 1145.91s (0:19:05)`, exit 0
(`test/full.log`, `actualfull.rc`, `report.md`). Bản cuối kiểm lại phần Notes bị ảnh hưởng;
các kiểm tra không phụ thuộc phần mã đổi dùng lại kết quả trên (`docs-check/report.md`).
ChatGPT 11/11 khung phản hồi giữ nguyên request, coverage và tài liệu;
0 lượt gọi mới (`controls-final-proof.json`). Đây là kiểm hồi quy offline, không
phải nghiệm thu Gemini toàn chuỗi.

**Đánh đổi.** Thiếu nguồn thì cần kiểm tra; mã không suy luận đúng/sai ngữ nghĩa từ số.
Tái dùng liên kết giới hạn thay vì thêm lượt model hoặc mở rộng phạm vi nguồn.

**Theo dõi.** [#183](https://github.com/nguyencanhtrung/asr-studio/issues/183),
[PR #184](https://github.com/nguyencanhtrung/asr-studio/pull/184): còn nghiệm thu đầy đủ
Gemini; [#185](https://github.com/nguyencanhtrung/asr-studio/issues/185): build native.
Tag: architecture; đích: `docs/backend-contract.md`.


## #217 — Extension device access in existing Settings

**Problem.** The prototype used a separate scratch operator server; production ASR Studio
had no extension authority or device-management surface. Its existing browser cookie
represented operator access and could not provide separately revocable device access.

**Change.** Add Devices to the current Settings dialog and expose a separate extension
namespace in the same backend. Pairing codes authorize narrow device credentials; device
credentials exchange for temporary sessions. The operator controls expiry and revocation.
Credentials bind to the configured endpoint and server identity. Additional extension origins
do not widen the existing web cookie/Origin boundary. Keep the private credential-hashing
key in auth storage and credential hashes/state in the application database.
Persist the public installation identity after the private file is durable, so a missing
auth file cannot silently bootstrap a different server on a later read or restart.

**Evidence and limits.** The API and Settings regression tests cover synthetic pairing,
expiry, revocation, explicit re-pairing, endpoint guards and state persistence. This is a
functional change, not a latency benchmark; no before/after performance measurement is
claimed. Tests and limitations are recorded in the delivery PR.

**Trade-offs.** Keep the existing operator login separate from extension bearer credentials.
A shared operator cookie would grant unnecessarily broad access; a separate production
operator website would duplicate Settings. Endpoint aliases require their own pairing,
which makes endpoint changes explicit. Persistent auth and data volumes remain necessary.
Credential hashing does not implement recording encryption or backup.

**Follow-ups.** [#218](https://github.com/nguyencanhtrung/asr-studio/issues/218) adds durable
audio ingest; [#219](https://github.com/nguyencanhtrung/asr-studio/issues/219) adds automatic
transcript/notes; [#220](https://github.com/nguyencanhtrung/asr-studio/issues/220) delivers the
production client. Physical microphone and long-recording validation remain under
[#205](https://github.com/nguyencanhtrung/asr-studio/issues/205) and
[#206](https://github.com/nguyencanhtrung/asr-studio/issues/206).
Tag: architecture, privacy, design. Target: [extension device guide](extension-devices.md).

## Settings Devices — newest-first list and retained revocations

**Problem.** The Devices panel originally rendered server rows in insertion order and kept
revoked rows in the default list, making recent access harder to find and obscuring the
recovery path for a device whose recordings still belong to the retained record.

**Design change.** The auth service now returns device records ordered by `created_at` descending
with a deterministic descending record-ID tie break; the pure frontend core applies the same
normalization before rendering. Revoked rows remain in server state and are hidden by default.
Settings owns an explicit **Show revoked devices** filter, resets it when the dialog reopens,
and uses the retained row for explicit re-pairing. A confirmed revoke marks only the matching
record revoked, refreshes authoritative state, hides it from the default list immediately, and
focuses the translated status line. Failed or stale replies leave the valid record and its
retry focus intact.

**Evidence and limits.** Focused Python, reducer, and rendered-browser regressions use disposable
synthetic device records to cover ordering, filtering, revoke failure/staleness, focus, status
announcements, and retained re-pair behavior. No performance measurement or live-service
qualification is claimed.

**Trade-offs.** Filtering at the core keeps revoked records available for recovery without
deleting device or recording data. Sorting at both the server and normalization boundary keeps
API consumers and out-of-order test input deterministic. A separate archive store or hard delete
was rejected because it would obscure ownership and make re-pair recovery unsafe.

**Follow-up.** Keep recording ownership and explicit data deletion in their existing workflows;
this change does not alter recording or echo code. Issue [#227](https://github.com/nguyencanhtrung/asr-studio/issues/227).

Tag: architecture, privacy, design. Targets: `extension_auth.py`, `extension-devices-core.js`,
the Settings device view, and [extension device guide](extension-devices.md).

## #218 — Durable bounded extension recording ingest

**Problem.** #217 established extension device authority, but the production application still
needed a recoverable audio-ingest path. The earlier prototype server is contract research only;
it is not part of this deployment. This issue does not ship the recording client, automatic ASR or
Notes workflow, or physical-microphone/long-recording qualification.

**Change.** The application now exposes only `asr-extension-v1` recording-session routes. A first
accepted session creates one pending meeting and one source-aware recording link. The canonical
artifact lifecycle and error state live in `extension_recording_sessions`; `recordings` keeps the
nullable extension link and derivative fields, so the two tables cannot disagree about lifecycle.
Chunk bytes are written through bounded temporary files, fsynced and renamed into managed staging;
the exact raw archive is fsynced and receipt-committed before media normalization. After that commit,
the archive lane fsyncs and removes the session's staging chunks before deleting their database rows.
The configured `ASR_DATA_DIR` root is resolved before extension storage checks, so an existing
symlinked data root remains supported. Managed child directories are still required to be private
real directories, and child symlinks are rejected.
Recovery repeats this cleanup only after it verifies the immutable raw receipt. Startup selects
receiving/finalizing/archiving sessions and any session with retained staging, while ready/failed
terminal archives without staging are left untouched; their raw receipt remains verified by the
existing status, retry and media paths when needed. Raw and derivative temp directories are each
enumerated once, valid `.{session_id}-...` names are grouped, and cleanup takes the corresponding
session lock before unlinking the names captured by that enumeration. A temp file created after
enumeration is left for a later recovery rather than risking deletion by a live publisher. One lifetime-owned,
bounded worker supervises separate archive/receipt and normalization lanes: there is one archive
operation and one normalization job at a time, while an archive can proceed when normalization is
paused. The normalization lane publishes the derivative and only then marks the artifact ready.
Recovery, upload, publication and deletion share a per-session ownership lock; deletion leaves a
tombstone fence for old replay and status requests.

**Client and operator seams.** The session summary advertises the negotiated `limits` object used by
the promoted client. Its receipt `recording_id` is the extension upload session ID
(`upload.serverSessionId`), while `recording.id` remains the separate library-row ID; the two IDs
must not be conflated. A failed media finalization keeps the verified raw receipt and can be
requeued through `POST /api/meetings/{meeting_id}/recording/retry`, which is protected by the
existing operator session cookie and same-origin Origin checks. The route only verifies the raw
archive, changes failed state back to `finalizing`, and wakes the bounded worker; it rejects
incomplete, canceled, deleted, and out-of-scope recordings, and an extension bearer cannot call
it. `_commit_ready_derivative` delegates its row updates to the connection-aware
`publish_ready_derivative(connection, ...)` helper. That helper does no transaction ownership,
network, or media work, allowing #219 to insert workflow intent in the same caller-owned
transaction without changing #218's processing boundary.

**Finite limits and sources.** These are admission/operational guards, not throughput or reliability
measurements. The effective recording and staging limits are the minimum of the configured upload
limit, 4 GiB recording cap and `ASR_EXTENSION_MAX_STAGING_BYTES` (default 512 MiB). The default
global active-session cap is 64; each chunk is at most 8 MiB and a manifest has at most 65,536
chunks. Finalize-body capacity is `16 KiB + 160 bytes × max_chunks`. Media finalization is bounded
to 30 minutes wall time, 512 MiB output and a 64 MiB free-disk reserve. Each chunk body also has a
30-second idle-read deadline and a 300-second total-read deadline. An original body remains capped
by the negotiated 8 MiB chunk limit; a replay body is capped by the smaller of that limit and its
committed chunk length. A timeout returns retryable `chunk_timeout` (HTTP 408) after aborting the
lease, reservation and session lock; an oversized replay returns `chunk_too_large` without changing
the committed chunk. Values come from
[`config.py`](../src/asr_studio/config.py), [`extension_ingest.py`](../src/asr_studio/extension_ingest.py)
and the capabilities response; operators can configure the staging and active-session caps.
Compose forwards both configurable caps from `.env`. Probe, remux, conversion and
output validation share one monotonic deadline. Extension media commands enter a
separate process group and receive a child-only `RLIMIT_FSIZE` before execution;
the file limit is the output budget plus one sentinel byte, and any overflow is
rejected. This bounds writes during processing, not only after the command exits.
The runner still enforces its deadline after output pipes close and kills its
owned process group before returning. See [`media.py`](../src/asr_studio/media.py)
and [`test_extension_media.py`](../tests/test_extension_media.py).

**Evidence and trade-offs.** Language omission is part of the immutable replay fingerprint, global
staging includes durable in-flight reservations and chunks for sessions without a raw receipt, and
exact replay remains possible while a session is still receiving. SQLite ready guards explicitly require non-null
duration as well as `> 0`. Focused fault tests cover stalled original/replay bodies, replay byte
bounds, raw receipt ordering, quota,
cancellation, corruption, publication/recovery locking, caller-transaction rollback, deletion
fences, distinct client/library receipt IDs, operator retry authorization and ready invariants;
the backend handoff also passed the non-browser regression suite. Browser/model and real-device
qualification remain separate acceptance work. The design retains raw bytes after a media failure
for bounded retry. Incomplete or canceled sessions without a raw receipt can consume staging until
operator cleanup. Receipted sessions do not retain their chunk staging.
Invalid or foreign ingest IDs are checked before allocating lifecycle lock files.
Finalize replay cannot restart failed media work through extension authority.
Operator retry hashes the retained archive outside SQLite's write transaction;
the receipt identity is rechecked in the short publication transaction.

**Follow-ups.** #219 adds automatic ASR/Notes, #220 delivers the production client, and #205/#206
own physical-microphone and long-recording validation. Issue [#218](https://github.com/nguyencanhtrung/asr-studio/issues/218).
Tag: architecture, storage, privacy. Targets: `src/asr_studio/extension_ingest.py`,
`src/asr_studio/extension_routes.py`, `src/asr_studio/routes.py`, `src/asr_studio/storage.py`,
`src/asr_studio/recordings.py`, the history UI, and the extension API.

Finalize replay and cancellation use short SQLite state transitions, so a media subprocess cannot
hold their responses behind its filesystem lifecycle lock. Chunk requests encountering that lock
return a retryable `session_busy` response; recovery and file publication retain the exclusive lock.
Cancellation and deletion markers are observed during archiving and media work, and every final
publication rechecks the durable fence. Canceled state cannot be overwritten by late progress.

A receipt returned by create/status/finalize replay also verifies the surviving raw archive outside
SQLite write transactions. Missing or corrupt raw bytes return `raw_corrupt`, allowing the client
to retain its local copy; stored receipt identity remains immutable. Error-level FFmpeg diagnostics
reject malformed extension media even when the process exits successfully. This validation does
not infer missing audio after an otherwise valid streaming-container boundary; capture completion
still depends on the client's final-blob barrier and complete hashed manifest. These boundaries are
covered by `tests/test_extension_lifecycle.py` and `tests/test_extension_media.py`. Rendered failure
and success focus checks cover both UI languages and themes in
`tests/test_browser_extension_ingest.py`.

Derivative allocation failures are converted into recoverable artifact errors without discarding
the raw receipt or terminating the media loop. A standby application keeps waiting for the actual
exclusive service lock after another instance starts first; it does not infer ownership from an
old heartbeat. Disk-exhaustion and ownership-transfer regressions are in
`tests/test_extension_lifecycle.py`.

The required cross-session correction separates raw archiving from normalization under the same
`media` lifetime lock. The archive lane selects receipt-less finalizations first and also retries
receipt-bearing sessions whose staging cleanup still has durable rows; the normalization lane only
selects a verified receipt after staging rows are gone. This keeps the single normalization job
bounded without allowing a paused A normalization to delay B's raw receipt. Stop joins both lanes
before releasing the lock, and a standby/restarted application therefore cannot duplicate either
owner. On Linux, each bounded media subprocess inherits a kernel parent-death kill guard and all
platforms verify the spawning parent before `exec`, so a hard-killed worker cannot leave
ffprobe/ffmpeg running after the media flock is released. This child guard belongs only to the
normalization lane; it is not a shared lease that can block archive receipts after restart.
Transient SQLite errors are logged and retried with bounded lane backoff rather than ending the
worker loop or spinning.

The [CI quality log](https://github.com/nguyencanhtrung/asr-studio/actions/runs/43705934863/job/132786889750)
records Ubuntu 26.04 and FFmpeg 8.0.1 and exposed an Opus parser diagnostic on otherwise
valid streaming WebM. The strict extension path now skips that optional parser during
remux and full decoding, while retaining WebM demux validation, decoder error rejection,
timestamp filling, duration/output limits and the shared deadline. This is limited to
extension WebM/Opus; ordinary uploads keep their existing command options. The
[FFmpeg 8 parser source](https://www.ffmpeg.org/doxygen/8.0/opus_2parser_8c_source.html)
shows the complete-frame branch reaching duration parsing without the empty-input guard
used by its other branch; the EOF-flush explanation is an inference from that source and
reproduction with a generated valid file. `tests/test_extension_media.py` covers streaming
and seekable inputs, duration overflow, truncated containers and an invalid late Opus
packet that passes the initial header probe but must fail full decoding. No diagnostic
string is allowlisted and no error log is suppressed.

If retained staging belongs to a receipt whose raw archive is missing or corrupt,
the archive lane records `raw_corrupt` and keeps the chunks. Both lane selectors
exclude that failed session, preventing repeated cleanup attempts while the
client status check continues to reject a cleanup-authorizing receipt. Missing
and same-size corrupted raw archives have focused lifecycle regressions.

## #219 — Durable automatic transcript and meeting-notes processing

**Problem.** Ready extension recordings previously stopped at the recording
boundary. Automatic transcription and Notes needed to reuse the existing task
workers/providers without turning a waiting intention into a task or losing the
operator's source and account choices across restart.

**Change.** Schema migration 19 adds singleton processing preferences, one
workflow per extension session, transcription/Notes steps and attempts, an
outbox, immutable Notes source snapshots, and task-to-workflow fencing. Ready
derivative publication creates the workflow in the caller's transaction.
Admission inserts the task, advances the attempt/step, and claims the existing
processing slot in that same transaction; idempotency replay is checked first.
Automatic attempts use the namespaced key
`auto:<workflow>:<kind>:attempt:<attempt_number>`, leaving epoch-suffixed legacy
keys readable while preventing a later epoch from reusing one. Failed-step
requeue uses a savepoint per row, so a malformed legacy attempt cannot abort
admission for unrelated workflows.
The bounded scheduler uses the existing runtime/model readiness and task
workers, FIFO scans, a finite GUI grace window across scheduler passes and both
automatic task kinds, and a process-lifetime service lock. Notes admission also
requires the existing split Notes service or legacy worker readiness. Provider
operation locks and account pins are acquired before SQLite work; provider
calls and media work never run inside a database transaction. Automatic Notes
tasks copy the production prompt/schema versions and reject a changed provider
effort until the operator explicitly adopts the current recipe.

**Operator seams.** Processing preferences and meeting processing state are
additive API surfaces documented in
[automatic processing](extension-automatic-processing.md). Explicit cancel, Notes retry, current-settings adoption,
and current-source adoption compare the displayed workflow/preferences/source
revisions. Active, canceled, and deletion-marked work is fenced; a configured
provider is never selected implicitly. A successful automatic transcript keeps
its frozen source even when Notes configuration is absent, so Notes-only retry
does not rerun ASR. Existing manual transcript and Notes routes continue to
create and retain manual revisions. The authenticated asset allowlist serves
the processing core modules used by the workspace shell.

Current-source adoption also covers the pre-transcript metadata-only state with
a paired null generation/source revision. It requires the current metadata and
Notes-source revisions, starts a fresh viable ASR attempt against the original
recording, and does not create a Notes snapshot until ASR publishes a
generation. Metadata-only confirmation keeps the panel mounted and retains its success
feedback during polling for the same workflow epoch, preserving focus after
the confirmation button is hidden. Existing transcript adoption remains Notes-only. The history status
strip gives manual transcript tasks/generations and Notes status/revisions
precedence; a canceled automatic warning is retained only when no manual result
exists.

**Evidence and limits.** Backend fault tests cover ready handoff rollback,
idempotent/restarted admission, slot serialization, worker/model/provider
waiting, late cancellation/deletion fences, source/account/version changes,
Notes-only retry, manual revision retention, ownership fairness, Notes runner
contract compatibility, worker readiness recovery, legacy automatic-key retry,
isolated malformed-step requeue, and authenticated processing-asset delivery.
No live provider, inference, browser, or media qualification is claimed here;
the production client remains a separate integration surface.

Tag: architecture, storage, privacy. Targets:
[`processing.py`](../src/asr_studio/processing.py),
[`processing_routes.py`](../src/asr_studio/processing_routes.py),
[`storage.py`](../src/asr_studio/storage.py), [`tasks.py`](../src/asr_studio/tasks.py),
[`notes.py`](../src/asr_studio/notes.py), and the backend tests.

**Frontend integration.** Settings → Devices uses the existing modal, catalogs
and design tokens for explicit ASR and Notes preferences. The existing meeting
page shows separate transcript and Notes progress, waiting reasons, and
version-checked recovery actions. Pure reducers emit request and scheduling
effects; stale responses are rejected by request, meeting and workflow
identities. Polling stops on navigation or hidden pages. Completion refreshes
the existing meeting state while retaining local transcript edits. The view
keeps temporary keyboard focus ownership only while the user remains on the
pending action.

The authenticated asset routes include both processing core modules. Browser
regressions cover successful and failed preference saves in English and
Vietnamese under light and dark themes, plus cancellation, metadata-only
confirmation, manual transcript/Notes precedence, and stale-action focus.
Internal source identifiers remain in API requests; the meeting UI shows
readable content and meeting-information revisions.

The UI reads the standalone processing endpoint when a meeting response lacks
its additive processing field, preserving manual-meeting compatibility without
maintaining a second workflow state. No provider fallback or implicit ASR rerun
is introduced. Metadata-only confirmation is labeled separately from transcript
source adoption, and the canceled-workflow exception is limited to meetings
without a manual task, generation, or Notes result. See [automatic processing](extension-automatic-processing.md).

Settings adoption uses the same provider-effort resolution as task admission:
Antigravity's supported `default` matches its resolved `high` recipe, while a
different provider/model or genuinely changed effort still requires confirmation.
The focused regression covers both this accepted equivalence and rejection of
a changed ChatGPT effort without advancing the workflow.

The Devices panel keeps pairing and existing device actions first in keyboard
order, followed by automatic-processing preferences. Their ASR selector has a
distinct label so manual transcription retains its existing accessible name.
The automatic status panel sits before the compact status strip, preserving the
header-to-tab adjacency on small screens. Existing model, pairing and mobile
tab regressions cover these integration boundaries; the pairing selector check
is scoped to its form because processing preferences add their own controls.

## #220 — Bounded production extension client

**Problem.** The reviewed client source lived beside a scratch server and a
prototype operator surface. Copying that tree into an installed extension could
reuse prototype credentials or IndexedDB audio and could send result navigation
to an endpoint that did not own the recording.

**Change.** Promote only the extension client into `extensions/chrome`. Keep the
public key stable. The client checks the production protocol and API version in
`extensions/chrome/protocol.js`, binds API traffic to the exact configured
authority and backend identity, and stores the capability web URL as a separate
click-only navigation root. HTTP accepts only literal loopback. Remote API
traffic requires HTTPS. Meeting links must match the pinned web root and the
`/meetings/<id>` path. The namespaced storage keys in `sw.js` and the database
name in `db.js` prevent silent prototype-state adoption.

Each API request also checks the current Chrome host permission for its bound
endpoint. The native permission-revocation test showed that server CORS can permit
fetch after Chrome revocation, so browser network behavior alone is insufficient.
A missing grant leaves audio local and exposes a retry action that asks for the
same endpoint permission before resuming with the original binding.

HTTP 408 and 429 use the existing retryable upload path, retaining local audio
until a verified receipt. Authentication, ownership and payload conflicts still
require their existing recovery actions. The native temporary-response scenario
in `tests/test_browser_extension_capture.py` checks automatic retry against the
same server without duplicate meetings.

The offscreen document remains the capture owner. Stop waits for the durable
final audio barrier. Upload cleanup occurs only after the matching raw receipt,
where `receipt.recording_id` is the server session ID. The client then stops
receipt polling and does not poll transcript or notes processing. History stays
newest first, interrupted recordings stay recoverable, and discard removes the
local session and chunks.

**Evidence and limits.** Independent contract tests are in
`extensions/chrome/tests/`. Bundle reproducibility, checksum, provenance, and
exclusion rules are checked by `tests/test_extension_bundle.py` and implemented
by `scripts/bundle-extension.py`. The client README records installation,
update timing, source separation, and the absence of physical-microphone or
long-duration reliability claims. Native browser capture is checked in `tests/test_browser_extension_capture.py`
against the production application API over loopback HTTP and a hostname-based
HTTPS fixture. It closes the actual action popup and control page while the
native offscreen recorder continues, then stops and checks raw receipt, local
cleanup, absent processing polling, and both synthetic tone frequencies. The
fixture uses its own profile, data directory, Xvfb display, and certificate;
physical capture qualification remains follow-up work.

**Trade-offs.** The bundle uses the existing no-build JavaScript client and
standard-library Python packaging so the source bytes remain inspectable and no
new dependency is introduced. A changed web origin cannot silently retarget a
pending or historical recording. A user must pair the intended endpoint again.

**Follow-ups.** [#218](https://github.com/nguyencanhtrung/asr-studio/issues/218)
owns the backend ingest contract. [#219](https://github.com/nguyencanhtrung/asr-studio/issues/219)
owns production E2E and processing integration. The quality job runs the native capture gate before creating an internal
extension zip with checksum and source revision; the pinned artifact action makes
it downloadable from the successful run. No store publication or deployment is
performed. `tests/test_delivery_contract.py` checks this delivery ordering.
Tag: architecture, privacy, design. Target: `extensions/chrome/`,
`scripts/bundle-extension.py`, and the focused tests above.

The native processing scenario in
`tests/test_browser_extension_capture.py::test_native_capture_runs_transcript_and_notes_after_client_receipt`
also waits for the client receipt before starting the actual task worker. It
then exercises automatic transcription, the unconfigured-notes wait, explicit
settings adoption, and publication into the existing meeting page.
`tests/native_processing_helpers.py` supplies synthetic inference output and
the external notes-provider response; task admission, slot ownership, immutable
source checks, the notes runner's version guard, rendering and publication
remain production code. This catches integration failures that a pre-rendered
notes result would bypass. It is workflow evidence, not ASR accuracy or live
provider qualification.

## [#232](https://github.com/nguyencanhtrung/asr-studio/issues/232) — Explicit GUI origins and origin-bound browser sessions

**Problem.** The original Host guard compared every GUI request with only
`ASR_PUBLIC_URL`. The existing wrong-Host regression observed the resulting
`Invalid host` response for a loopback or alias request, even when the request
could reach the backend through a local tunnel or proxy.

**Change.** Keep `ASR_PUBLIC_URL` as the canonical origin and add bounded,
normalized `ASR_WEB_ORIGINS` values for explicit GUI aliases. HTTP remains
limited to literal loopback hosts. Remote origins require HTTPS. The app maps a
preserved Host header to exactly one configured GUI origin and compares unsafe
request Origin values with that selected destination. It does not trust
forwarded headers, subnets or Tailscale identity headers. The ChatGPT callback
keeps its separate exact-host GET exception.

New logins issue signed v2 sessions bound to the normalized origin. Alias
cookies use distinct host-only names, while the canonical cookie keeps the
existing name. Legacy v1 sessions remain canonical-only. Secure, HttpOnly,
SameSite and no-Domain behavior stays tied to the selected origin and the
existing force-on override. Rotation still invalidates every session format
without changing stored application data.

`access show --origin` validates the selection before it reads authentication
state or prints a token. GUI aliases do not become extension endpoints. Compose
passes the new setting while its backend bind stays on loopback. Operating
guidance covers TLS reverse proxies, LAN/VPN HTTPS and private Tailscale Serve.
Remote plaintext must be redirected or rejected at the proxy before login UI
traffic reaches the user. The docs do not require blanket HSTS because HTTP and
HTTPS loopback aliases can coexist.

**Evidence and limits.** Configuration, middleware, auth, CLI, Compose and
behavioral regressions are covered in the focused Python tests. The rendered
browser test covers fragment removal, cookie flags and cross-origin session
isolation when the opt-in browser gate is enabled. Configuring GUI origins does
not change network listeners, DNS, firewall rules or proxy routes. The proxy
must still enforce remote HTTPS and preserve Host during rollout. Browser
cookies remain hostname-scoped across ports; distinct names prevent collisions
and signed origins prevent acceptance at another GUI origin.

Tag: security, architecture, access. Target: `src/asr_studio/config.py`,
`src/asr_studio/app.py`, `src/asr_studio/auth.py`, `src/asr_studio/routes.py`,
`src/asr_studio/cli.py`, `compose.yaml`, `docs/web-access.md` and focused tests.

## Settings dialog regrouping and density pass

**Problem.** In the base revision, the single AI provider panel held both providers. At 1440 × 900 with both providers connected, it was 1,775px tall in a 649px viewport and showed 13 controls. The model select sat below account administration. The dialog used serif headings at 24px, 20px, 18px and 16px, with a dead `font-variation-settings: "opsz" 64`. Field labels used four styles, the dialog used seven font weights, and labels mixed Vietnamese and English.

**Cause.** The base revision placed both provider forms in one scrolling content column below a five-item navigation list. Account administration came before the model select. The dialog therefore combined provider state, account controls and model controls in one long AI provider panel. Its heading and field-label rules used the mixed serif/sans sizes, four label styles, seven weights and unused `opsz` setting recorded above.

**Change.** Keep the three notes-model stores and existing API/data contracts, but regroup the pages: a read-only **AI Provider** overview links to **OpenAI**, **Google Antigravity**, disabled **Local AI**, and **Automatic processing**; **ASR Model**, **Devices**, **Theme** and **About** remain top-level pages. Desktop keeps sub-items in the vertical list; phones keep only top-level items in the row and add a back link. Provider pages use an always-present account disclosure, closed when connected and steady and open while disconnected or while sign-in, an error, confirmation or focus requires it; account rows render only when account data exists. They have no visible duplicate model heading, one automatic-processing status line, and two sans heading roles: 18px page title and 15px group title, both 600. The serif role remains only on the dialog title.

**Measured result.** At 1440 × 900 in the light fixture with both providers connected, the base single AI provider panel holding both providers measured `light-desktop.ai_panel_scroll.scrollHeight = 1775` with `clientHeight = 649`. The final OpenAI page measured `light-desktop.ai_panel_scroll.scrollHeight = 693` with `clientHeight = 649`. At 390 × 844 in the light fixture with both providers connected, the base panel measured `light-mobile.ai_panel_scroll.scrollHeight = 1984` with `clientHeight = 691`; the final OpenAI page measured `light-mobile.ai_panel_scroll.scrollHeight = 799` with `clientHeight = 691`. The final dialog-title probe is `light-desktop.fonts["dialog title h2"].css.size = 24px`, weight 500, normal variation and -0.36px tracking. The final page-title probe is `light-desktop.fonts["group title h3"].css.size = 18px` and weight 600. The 15px/600 group-title rule is asserted by `tests/test_browser_settings.py::test_settings_heading_levels_and_provider_titles_use_the_two_sans_roles`.

**Trade-offs and rejected options.** The pages were regrouped, not merged, so each provider keeps its state and form boundary. **Continue with ChatGPT** remains the provider phrase. A provider form stays off the overview so the overview remains read-only. Provider sub-items were rejected on the phone row because they do not fit 320px. **Local AI** is a disabled sub-item rather than a page because it has no available behavior.

**Follow-ups.** Future provider pages should use the same overview-row and heading-role contracts. No new dependency or color token was added. The disclosure marker has one 150 ms rotation, covered by the existing reduced-motion override.

Tag: design, frontend. Target: `DESIGN.md` and `docs/frontend-design.md`.

## Release discovery and host-managed updates

A public release record can precede the image manifest or extension attachments.
The host checks the manifest for its Docker platform and pins the child digest.
The Chrome worker checks the release attachments after the user grants GitHub access.
The web app reads the host result from a read-only mount. Neither audio processing
nor the web request path needs a release-service connection.

The host takes an exclusive admission lock before checking durable work. API
requests and the processing scheduler hold shared locks while admitting work.
Waiting Notes workflows survive the restart in SQLite. Running workflows and
active tasks hold the update until they finish. A persistent maintenance marker keeps
requests out across container replacement or an interrupted migration. The old
data volume is archived cold before a manual schema change. Scheduled updates
defer that transition. See [host updates and recovery](user-guide.md#host-updates)
and [extension updates](../extensions/chrome/README.md#updates-and-verification-limits).

The paired extension verifies the API when the worker starts or refreshes a
session token. A rejected authorized request can also trigger a capability
check while the cached token is still valid. A version mismatch shows a warning
in the popup and control page. Pending audio stays in its original local
session and retries against the same pairing. This keeps a capability request
out of the successful per-chunk path while making a failed upgrade visible.
[Acceptance criteria and evidence](https://github.com/nguyencanhtrung/asr-studio/issues/243)

## #251 — Keep meeting navigation and product links within reach on phones

The phone layout hid the recent/search section, mini calendar, GitHub link and version.
The full calendar and the Settings gear provided alternate touch entry points. The
mobile sidebar now uses a native disclosure for the same history and mini calendar
that stay open on wider screens. The footer shows both providers and keeps the gear
and GitHub icons together with the build version below them. The links share the
product configuration used by About.

The mobile month grid keeps one event link per day and the day selection opens the
complete list. This bounds cell height while keeping a meeting directly reachable
from the grid. The disclosure belongs to the current page. Search, calendar selection,
history and provider status continue to use their existing state and APIs.

The browser checks cover mobile disclosure, keyboard flow, full-calendar navigation,
desktop footer alignment and actual link destinations. The screenshots use
synthetic meetings rendered by Chromium against a disposable FastAPI service.
[Screenshots](assets/frontend/issue-251) · [Issue #251](https://github.com/nguyencanhtrung/asr-studio/issues/251).

Tag: design. Target: frontend design and release notes.

## [#252](https://github.com/nguyencanhtrung/asr-studio/issues/252) — Provider sign-in parity in Settings

**Problem and measured cause.** The provider Settings surface exposed ordinary ChatGPT
re-login and registration recreation as related account actions, but the destructive
confirmation button and the ordinary re-login control both announced “Đăng nhập lại”
(“Sign in again”). The browser baseline also read the 360px launcher and status-dot
bounding boxes across the #251 responsive disclosure transition: the launcher box was
at `y = 656.59375` while the status dot was at `y = 109`, producing one failure after
77 passing tests in 127.26 s. This was a fixture timing/geometry boundary, not a
provider contract failure.

**Design change.** Keep ordinary OpenAI re-login on its normal login-session endpoint
and expose it as “Đăng nhập lại” / “Sign in again”. Give registration recreation its
own explicit “Tạo lại đăng ký và đăng nhập” / “Recreate registration and sign in”
accessible name. The warning says that recreation will disconnect the current ChatGPT
connection, make notes generation through ChatGPT unavailable until reconnection, and
preserve saved model and reasoning-effort preferences. This matches the server effect:
it invalidates the connection version and clears only the legacy provider-state
`notes_provider` marker; it does not clear the saved model/effort fields or SQLite's
last-provider preference. Preserve the OMP status-only GET reschedule recovery and keep
inference, verification, preference, and input mutations single-attempt. The browser
forwards the existing trimmed opaque OMP value without parsing or persistence. Terminal
OMP outcomes clear any unsent input through the existing one-shot `clear-input` action,
and a defensive response prompt cannot replace that clear. Mobile history uses the
native disclosure transition; native keyboard behavior remains unchanged. The launcher
fixture waits for settled geometry and reads all relevant rectangles in one DOM
evaluation.

**Before and after.** The baseline run was 77 passed and 1 failed in 127.26 s
(`baseline-browser.log` in the issue run directory); the
failure was the 360px geometry assertion above. The final d07c48e targeted browser
suite passed 86 tests in 145.76 s (`logs-final-d07/browser-targeted.log` in the issue run directory);
the earlier corrected-copy fixture passed both Vietnamese and English cases (`2 passed`
in 4.24 s; `logs-corrected-copy/browser-copy-parity.log` in the issue run directory).
The final Node 24 web suite passed 672 tests, including 99 provider reducer tests
(`logs-final-d07/node-web-all.log` and `logs-final-d07/node-provider-core.log` in the
issue run directory).
Fixture screenshots cover desktop/mobile light/dark states and
use only synthetic provider data: [desktop light Vietnamese](assets/frontend/issue-252/desktop-light-vi.png),
[desktop dark English](assets/frontend/issue-252/desktop-dark-en.png),
[mobile light Vietnamese](assets/frontend/issue-252/mobile-light-vi.png), and
[mobile dark English](assets/frontend/issue-252/mobile-dark-en.png).

**Trade-offs and rejected options.** Native `<dialog>` focus containment and opener
restoration remain the browser primitive; no custom keydown focus trap was added.
Status polling was not changed to a manual retry because the existing status-only GET
recovery is part of the provider contract. No backend, provider API, credential,
redirect/PKCE, or persisted processing state was changed.

**Follow-ups.** Keep the final PR and CI evidence attached to issue #252; the conductor
merges only after the fresh review gate and latest checks are green.

Tag: design, privacy. Target: `src/asr_studio/web/`, targeted browser/reducer tests,
and `docs/assets/frontend/issue-252/`.


## #256 — Meeting Notes editor and clipboard previews

**Problem.** Notes exposed a Markdown textarea and a partial View renderer. Saved
copy and export re-read the selected revision, but an answer from a selection
the user had left could update revision state. A preview also has a narrower
lifetime than an ordinary copy or download because it belongs to the Notes tab.

**Design.** View, direct editing and formatted copy share a bounded Markdown
projection. Direct editing maps the selected display range to canonical
Markdown before replacing it. The textarea also tracks the edit range so its
normalized line breaks do not replace surrounding stored delimiters. Ambiguous
rich ranges with different authored entity spellings remain available in Markdown. Table and paragraph boundaries keep
following bullets and literal numbers in their original blocks. A paragraph
whose continuation looks like an ordered item uses Markdown for editing and
keeps its literal numbering in formatted copies. Raw editing remains
available for structural changes and unsupported syntax. The fallback holds focus for the current revision and edit session,
even if the draft becomes eligible for direct editing. Draft offsets track
whitespace entities generated during direct editing so that normalization
preserves the original spelling of saved entities. Historical source links
and stored proof still bind by revision and bullet. A preview pins its saved revision, renders independently of the draft,
and copies only after confirmation. Email sections come from headings in the
saved Markdown. The meeting context carries the active tab so leaving Notes can
cancel a preview independently of plain copy and export.

View citation matching remains independent of rich-edit eligibility: unsupported
lists retain safe unchanged generated-bullet chips, while fenced/HTML/indented
raw blocks remain non-citable. Raw-boundary headings and hard-break paragraphs
still preserve section scope and safe authored source links in View. Saved rich
and email previews use the same neutral light document surface as clipboard HTML,
including when the app shell is dark.

The projection decodes only the supported authored entities (`&amp;`, `&AMP;`,
`&#32;`, and `&#9;`) in labels, text, and destinations, while preserving their
source ranges for direct edits. Other entity spellings, delimiter runs whose
source edges are not CommonMark-flanking, and loose same-delimiter ordered-list
items remain literal/raw so View does not claim richer structure than the
authored Markdown supports.

**Verification.** The Notes reducer and Notes editor browser tests cover exact
source bytes after an edit, tab and revision races, mixed-format source parity,
and clipboard outcomes. This change adds no runtime library or export format.
Fixture-only light/dark desktop/mobile captures of the rendered rich editor are
tracked under `docs/assets/frontend/issue-256/` and are pinned to the reviewed
commit in the PR evidence.

**Trade-off.** The direct editor exposes editable text inside the supported
blocks. Changes to list structure, table dimensions, link targets, and
unsupported syntax use the raw editor. Copy for email places the saved body on
the clipboard and displays the subject separately.

**Follow-ups.** [Issue #256](https://github.com/nguyencanhtrung/asr-studio/issues/256).
Tag: architecture, design. Target: [Frontend design §11.7](frontend-design.md#117-notes-tab-meeting-notes).

## #282 — Put saved Notes before completed processing and regeneration

**Problem and measured cause.** The completed step list and generation group preceded the saved document, consuming the initial viewport. On a disposable persisted “Sample meeting” fixture at desktop 1440 × 900, the preview began at y=1050.859375px before this correction and y=630.921875px afterward. Source: [Chromium measurements](assets/frontend/issue-282/measurements.json), both themes and UI languages, same data for baseline `a112687` and candidate. The first content item ends at y=704.40625px after the correction. The mobile records measure improvement without claiming that the document fits its initial viewport.

**Design.** Keep the saved version/actions and provenance/mode controls directly before the document; place regeneration afterward. Successful steps/runtime are in a closed keyboard-operable native disclosure after the document. Active, error and other incomplete states stay expanded before it with cancel/retry accessible. Empty action feedback no longer reserves space. The duplicate visual panel heading remains available to assistive technology. The existing reducer, API, source identity, draft/conflict semantics and original Settings/GitHub footer are preserved.

**Trade-offs.** The task state may move content downward while a run needs attention. This intentionally favors visible progress and recovery. Hiding all task details or reordering only with CSS would obscure active work or make keyboard order disagree with the document. Small screens retain the established full-width text actions and wrapping controls.

**Evidence and follow-ups.** [Before/after fixture images and keyboard focus](assets/frontend/issue-282/), `tests/test_browser_notes_layout.py`, and existing Notes/editor/provider browser workflows. Independent tester, final reviewer and remote CI remain conductor-owned gates. [Issue #282](https://github.com/nguyencanhtrung/asr-studio/issues/282); adjacent Transcript and Settings corrections belong to #283 and #284.

**Accessibility regression.** The processing disclosure uses the control type token. Layout probes distinguish assistive-only headings from visible clipping; a deliberate visible overflow remains detectable. The typography matrix retains its existing font, keyboard and overflow requirements.

**External-run focus.** A queued or failed server run hides the completed-run summary. If that summary owns focus, transfer focus to an available cancel control or the programmatically focusable status, after moving the active details above the document. Bring that replacement into view; ordinary polling and focus elsewhere remain untouched. The visible-focus regression is `tests/test_browser_notes_disclosure_focus.py`.

**Tag / target.** Design; `DESIGN.md` and `docs/frontend-design.md`.

## #283 — Transcript reading workspace

**Problem and evidence.** Completed controls and the speaker catalog precede reading. In the
disposable desktop fixture, the search top moved from 1301.515625px to
588.6875px; the first segment top moved from 1467.515625px to
807.6875px. Its final height is 89.59375px. These measurements come
from the local-only `before.json` and `after.json` records under
`/tmp/asr-visual-correction/evidence/issue-283/preserved-5baadbf/` (desktop, light, VI).
The [capture instructions](assets/frontend/issue-283/README.md) describe the fixture,
source limits, hashes and external artifact location. Generated images and records
are not versioned in Git.
These are viewport coordinates for that sample, not a general performance claim.

**Design change.** Search leads, successful process metadata collapses, and a context disclosure
holds the selected saved segment and the actual speaker controls. Desktop places it alongside
the list; mobile places it before the list and initially closes it. Rerun, active/pending/error
status, cancel and diagnostics remain outside completed metadata. Native summary activation keeps
keyboard focus; the Notes naming link opens the context disclosure before focusing its catalog
heading. The live status stays outside closed metadata, beside progress and Cancel before the
reading list. Ordinary success is assistive-only; a selected-model blocking reason stays visible
and replaces misleading rerun invitation text. Unchanged polling does not rewrite the live text.
Completion hands an already-focused status to the visible summary with its accessible description;
other focused controls and ordinary refresh scroll remain unchanged. Native audio, source links, the existing
row editor and all mutation effects keep their owners and semantics.

**Trade-offs.** Reassignment stays in the original row editor, reached through context Edit,
instead of introducing another select with duplicate focus and conflict ownership. Context
selection is generation-scoped presentation data in the disclosure DOM, derived from visible
segments; it does not become playback or draft state. A user-open disclosure stays open through
ordinary refreshes, and auto-closing never hides a focused control. No speculative backend
features from #266 or typography changes from #249 are included.

**Verification and follow-up.** Real disposable-browser evidence covers desktop/mobile,
light/dark and VI/EN; focused regression coverage is in
`tests/test_browser_transcript_workspace.py` with existing history/player scenarios.
The committed capture runner reproduces the sample without provider calls or model loading.
Independent verification and full CI remain required before issue acceptance.

**Interaction evidence.** Reached ASR browser paths wait for the saved-generation paint,
focus the native summary, and activate it with Enter only when closed; original visibility,
model, default and provenance assertions remain. The context capture scrolls the actual speaker
catalog into view. `tests/test_browser_transcript_feedback.py` covers accessible completion,
unchanged polling, server-derived unready-model guidance and status/Cancel before a long
reading list. Chromium semantic-role and accessibility snapshots are checked; testing with
real assistive technology is not claimed. Source/API/model/default/recording contracts remain
unchanged, with no speculative #266 functionality.

**Tag / target:** design; `DESIGN.md` Transcript Workspace. Issue:
[#283](https://github.com/nguyencanhtrung/asr-studio/issues/283).

## #284 — Group Settings navigation and compact provider defaults

**Problem.** The modal's single navigation list mixed provider pages, processing,
devices and app preferences. Provider model and effort fields stacked on desktop,
pushing account controls down the scrollable content column.

**Design.** Add visible navigation group labels while preserving the tab IDs,
keyboard order, mobile top-level navigation, modal lifecycle and deep entry points.
Place model and effort alongside each other on desktop, retaining stacked fields
on narrow screens. Existing account and diagnostic disclosures remain available;
no authentication, API, model catalog or device state changes are introduced.
The high-effort option now uses the existing translation table, retaining the
same server value while displaying its English label in English UI. Automatic
processing and ASR align as peer items on desktop; the existing mobile parent
relationship and overview entry points remain intact.

**Evidence.** `tests/test_browser_settings_layout.py` checks the rendered field
positions for both providers, saving provider defaults, processing and all
top-level destinations, the mobile navigation boundary, Home/End/arrow keys,
narrow-screen containment and focus restoration in both themes. The capture
matrix documented in `docs/assets/frontend/issue-284/README.md` includes automatic
processing and waits for visible panels, provider controls, fonts and idle network.
Images are local-only artifacts outside Git; the maintained capture utility is
`tests/visual/capture_settings.py`. It disables animations during screenshots to
settle finite tab transitions without changing product behavior. Existing Settings and connection
regressions cover account, callback, failure and modal keyboard behavior.

**Trade-off.** Keep the existing modal instead of the prototype's workspace page.
Mobile keeps the existing compact tabs and provider overview links rather than
squeezing desktop group labels into a horizontal navigation row.

**Follow-ups.** [Issue #284](https://github.com/nguyencanhtrung/asr-studio/issues/284).
Tag: design. Target: `docs/frontend-design.md`.

## #265 — Immutable saved Notes history

**Problem.** Notes previously kept only the latest Markdown projection for each generated revision. A later Save could therefore replace the content needed by an old link or export, while pre-migration data could not truthfully reconstruct overwritten AI or operator versions.

**Design.** Schema 22 adds `notes_saved_versions` as an additive, immutable SQLite table. Migration backfills only the current projection that still exists, and triggers journal generated Notes plus compatible legacy Saves in the caller's transaction. Each row keeps the Notes revision's source snapshot, saved timestamp and observed origin (`ai`, `operator`, or `legacy`). Versioned routes and the reducer/view use an exact revision-plus-edit-version address for fixed links and selected-history copy, email preview and export; legacy reads continue to resolve the latest Save of that same revision. A compatible older runtime can retain the table and triggers, while raw schema-21 binaries are refused by the existing guard. Meeting deletion removes related history in its existing fixture-only transaction. No trash/restore/permanent-delete API is added.

**Before and after numbers.** No performance claim is made. On the candidate, the writer fast gate recorded 2,519 passed and 876 skipped in 228.91 seconds; source: `/tmp/asr-visual-correction/issue-265-formal/writer-fast-rerun.log`.

**Trade-offs.** Old overwritten history remains unavailable and is disclosed instead of being invented. The UI blocks editing a fixed version and reconciles the latest projection before returning to editing, which preserves draft/focus safety at the cost of an extra authenticated read. Migration and destructive checks use disposable SQLite fixtures only.

**Follow-ups.** [Issue #265](https://github.com/nguyencanhtrung/asr-studio/issues/265); trash, restore and permanent delete remain [Issue #275](https://github.com/nguyencanhtrung/asr-studio/issues/275).
Tag: architecture, design, data-retention. Target: `docs/adr/0005-markdown-notes.md`, `docs/frontend-design.md`, `src/asr_studio/notes_history.py`.

## #266 — Per-generation transcript edit history and review state

**Problem.** Transcript edits previously changed the current generation without a durable
revision journal. Speaker merges could not preview their affected scope or undo only their
own assignments safely. Manual review state also had no persisted home separate from
automatic confidence flags and source content.

**Design.** Schema 23 adds additive, generation-scoped edit events and segment review rows.
Text and speaker writes record their inverse changes in the same transaction as the source
version update. Speaker merge requires a server preview count and confirmation, then uses
optimistic assignment value/version checks for atomic apply and scoped Undo. Unrelated
edits remain intact when every touched assignment still matches. Historical projections
remain read-only. A new generation starts without review rows. Notes sources, citations,
saved history and legacy exports remain owned by the existing Notes tables and routes.

**Before and after.** No performance claim is made. Before, transcript edit and manual
review state were not journaled per generation. After, the focused transcript/schema tests,
web reducer tests and the writer fast gate pass on copied fixtures; the full CI-equivalent
browser/media run remains an independent candidate gate.

**Trade-offs and rejected options.** The journal stores inverse changes instead of copying
every full transcript projection, which keeps unrelated edits and old-generation reads
explicit. A schema22 binary still refuses schema23. The named rollback uses the new
backend with predecessor web assets and is reported as UI rollback, not old-backend
binary compatibility. No live database, provider, model or deployment state is changed.

**Follow-ups.** [Issue #266](https://github.com/nguyencanhtrung/asr-studio/issues/266).
Tag: architecture, design, data-retention. Target: `docs/adr/0006-transcript-generations.md`,
`docs/frontend-design.md`, `src/asr_studio/transcript_history.py` and transcript history tests.

## Handoff workspace composition — #295

**Problem and cause.** The previous preview retained a form-heavy composition.
Notes reading competed with editing actions and repeated provenance; Transcript
and Settings preserved controls without the handoff's hierarchy. Functional and
width checks alone did not establish visual acceptance.

**Change.** The workspace has a compact sidebar/header, real metadata/status and
stable tabs. Notes has one toolbar outside the reading paper; active drafts own
Save/Cancel, while copy/email/export/history remain available in reading mode.
Routine provenance follows the document. Direct calendar month/year selection
moves into a disclosure with the existing state and keyboard handlers.

Transcript has a reading column and responsive segment/speaker context. The same
media element drives a bottom transport and an accessible native-controls
Details disclosure. Follow scrolling clears the dock. Asynchronous play results
belong to their captured meeting/audio key; a user abort is not a media failure,
and raising a muted volume unmutes it. Source pins, drafts, review, safe Undo and
generation ownership retain their existing contracts.

Settings stays a native modal with full provider-specific forms and independent
section scrolling. Calendar keeps event chips, day details, history and undated
meetings. Import keeps its actual limits, validation, model/language/auto-ASR
options and cancel/retry. Keep the owner's original centered Settings/GitHub and
build Version footer; phone provider launchers remain reachable above reserved
content space. The player clears that footer.

**Before and after evidence.** Existing browser checks cover reading/editing,
conflicts, revision/source navigation, calendar keyboard access and playback
follow/focus. Real synthetic recording checks exercise transport/native controls;
removing play error guards makes stale-source and user-abort checks fail. CI
collects Notes/Transcript plus calendar/import/Settings captures outside Git,
with an actual source/asset manifest. Connected Settings fixtures are explicitly
synthetic display evidence, not real provider authentication. No performance or
live inference claim is made; current-candidate results belong in the issue/PR.

**Trade-offs and rejected options.** Compact secondary actions keep accessible
names. Keep native controls rather than replacing the media element and losing
its download/mute options. Keep the modal and original footer even though the
prototype illustrates another placement. Real model/account readiness and API
state override prototype examples. The UI is isolated on existing main behavior;
new Extension stage controls remain separate in #277. No backend, schema,
credential, model default, Extension endpoint or deployment changes are included.

**Follow-up and target.** [#295](https://github.com/nguyencanhtrung/asr-studio/issues/295)
requires independent functional/visual acceptance, latest-main integration and
exact-head CI before merge, followed by cleanup. Tag: design/accessibility.
Targets: `DESIGN.md` and `docs/frontend-design.md`.


### #295 parity hardening after full-suite validation

The workspace keeps its bottom audio dock, separate Notes toolbar and 720–800px
reading measure. Existing assertions now exercise those deliberate layouts while
retaining revision reconciliation, source pins, actual media, draft recovery and
native keyboard navigation. Editable Notes paper and language-choice controls use
the contrast-safe control border; read-only paper retains the quiet hairline.
Calendar controls and the phone breadcrumb use their semantic type floors. The
icon-only native sidebar summary contains a visually hidden label instead of an
anonymous text grid item or zero-size text.

Transcript recovery notices are ordered by generation and edit kind without
mutating draft buckets. A completed rerun keeps an already visible, focused search
above the dock/footer; it does not bring back a search the reader deliberately
scrolled away from. Native Tab order continues through the workspace breadcrumb
and all audio/context controls. No custom Tab cycle is introduced. The same audio
element, generation identity, saved sources and manual edits remain authoritative.
These changes introduce no backend, authentication, storage or Extension contract.


### #295 handoff visual-state remediation

Provider detail cards keep a complete border and inset header instead of inheriting the old uncarded first-section reset. Notes mode styling follows the actual pressed mode across reading, rich editing and Markdown; the edit entry does not pretend to be selected while reading. Transcript review navigation uses compact localized labels with full accessible names; ordinary desktop controls share a row while conditional filter/source actions retain space.

The normative frontend-design sections now describe the bottom audio dock, safe focus/follow area, source-card flow, mobile context after the reading list, accessible mini-calendar and original Settings/GitHub/version footer. Historical top-player height limits and duplicate follow-scroll guidance are removed rather than contradicted by an appended note. Actual current-candidate rendered/CI evidence belongs in the issue/PR; no performance or live-provider claim is added. Tag: design/accessibility. Target: docs/frontend-design.md.


### #295 media error state

The audio transport treats a media error as stopped even when the browser still reports `paused=false`. The play action follows the same condition, so it attempts playback rather than pausing an already failed stream. Failure copy describes playback failure without assuming that the saved recording is invalid. The selected source, native controls and download remain available; no recording, provider, backend or storage contract changes.


### #295 playback icon attribute synchronization

The icons inside the custom Play/Pause button are SVG elements, so assigning their `hidden` property did not update the rendered `hidden` attributes during real media playback. The renderer now toggles those attributes from the existing media element state; the transport's media, pressed-state, seek, rate, volume, source and overflow behavior remain unchanged. The existing real-media browser scenario covers the initial, playing and paused rendered icon states.

**Tag / target:** accessibility. Targets: `src/asr_studio/web/history.js`, `tests/test_browser_transcript_layout.py`.


### #295 guarded transcript reveal and phone reading rows

**Problem.** A published transcript paired with a failed recording could measure the hidden player as a zero rectangle, then scroll review and citation targets above the viewport. At phone widths, the review control occupied the transcript's second grid row, leaving the reading text in a narrow column.

**Design.** `transcriptFocusGeometry` now ignores disconnected elements and hidden ancestors, and only uses visible player/footer rectangles as lower occluders. Playback keeps the existing scroll-started/manual-scroll ownership and adds each row's `scroll-margin-top` to the shared ceiling. Rows taller than the safe area align their start so the review focus fallback and timestamp remain visible. At <=680px, timestamp, speaker/Edit and Checked share the top grid row; the review wrapper stays in the DOM while its status and reload controls use full-width rows, and text, editing content and provenance markers span the card's reading width; desktop composition is unchanged.

**Evidence and trade-offs.** Focused Chromium guards cover a published transcript with a failed recording at desktop and mobile/footer sizes, including review next/previous, filter clear and a notes citation reveal; VI/EN phone cases cover the shipped phone and narrower widths for overflow and real child-control hit bounds. The review-state guard holds the actual review PATCH at 390px and 320px, checks pending and uncertain/reload status geometry, then releases the reload read. The old hidden-player calculation and two-column rule are each red under the corresponding guard. No performance, backend, storage or media-contract claim is made. Source: `tests/test_browser_transcript_layout.py`; normative notes behavior remains in `docs/frontend-design.md` §6.3.

**Tag / target.** design, accessibility. Targets: `src/asr_studio/web/history.js`, `src/asr_studio/web/history.css`.


### #295 desktop context clearance and canonical transport guidance

**Problem.** The desktop context panel capped its height against the viewport alone while a fixed transport occupied the lower edge. A long speaker catalog could therefore scroll controls beneath the dock. Canonical Layout/Player/elevation text still described the earlier top native player and contradicted the bottom transport.

**Change.** The view measures the visible dock after updating its controls, observes dock size changes and responds to viewport resize. A CSS variable gives the desktop nested scroller the remaining height above that dock and its gap. The same measurement supplies the page scroll inset so natural keyboard entry also clears expanded native controls. Expanded native Details uses the same real media element; the narrow-screen context stays in document flow. Layout, Player and Flat-by-Default guidance now describe this behavior and the deliberate restrained transport shadow.

**Evidence and trade-offs.** `tests/test_browser_transcript_layout.py::test_desktop_context_keyboard_controls_clear_of_actual_audio_dock` uses a long real fixture transcript/catalog, a mid-page sticky position, native Tab navigation to add/merge controls, native Details and a resized viewport. It checks control hit bounds and focus clearance against the rendered dock; the companion natural-entry guard checks every Tab stop without placing the panel at its sticky edge. Candidate results and mutation evidence belong in the issue/PR and external artifacts, not a guessed benchmark here. The observer is view-only geometry; it adds no feature store, request, backend, media source, authentication, storage or Extension change. A fixed assumed compact height was rejected because native controls can expand.

**Tag / target.** design, accessibility. Targets: `DESIGN.md`, `docs/frontend-design.md`. Scope and acceptance: [#295](https://github.com/nguyencanhtrung/asr-studio/issues/295), [PR #296](https://github.com/nguyencanhtrung/asr-studio/pull/296).

### #295 canonical documentation correction

The canonical transcript guidance still had a few stale descriptions: mobile context was above the reading list, recording identity was tied to a sticky top player, the source card was described between that player and the transcript, and the playback table named generic nearest scrolling. The docs now match the shipped bottom dock and normal-flow markup: context follows the narrow reading list, recording identity and source card remain separate normal-flow content, and focus/reveal follows the actual dock/footer safe rectangle with explicit delta, oversized-row, no-op, reduced-motion and app-scroll ownership semantics. This is a documentation-only correction; it changes no runtime, data, provider or media contract and adds no performance or test result.

**Tag / target:** design/accessibility. Targets: `DESIGN.md`, `docs/frontend-design.md`.

### #295 Home draft-preserving route and canonical Notes guidance

**Problem.** The Workspace breadcrumb kept a native `/` navigation while the wordmark already used the in-memory Home route. With a dirty Notes or Transcript editor, that mismatch invoked the existing `beforeunload` safeguard and could abandon drafts when the user continued.

**Change.** Both Home links now carry the same marker and share the existing `history/home-clicked` handler. Its modifier/button, origin/path/query/hash, target and download guards and heading focus remain unchanged; no new router or draft store was added. The canonical Notes passages now describe `view`/`rich`/`write`, the rich editor with full-fidelity Markdown fallback, immediately visible Save/Cancel in unpinned editing modes with clean Save disabled, and the toolbar action-group placement. Pinned read-only behavior, mode preference, drafts/conflicts/history/copy/export/citations, and the reload/close warning remain intact.

**Evidence and limits.** The focused real-browser guards are `tests/test_browser_history.py::test_wordmark_home_preserves_unsaved_transcript_draft` and `::test_workspace_home_preserves_unsaved_notes_draft`: the old binding fails the two breadcrumb cases on `beforeunload`, while the shared handler passes all four wordmark/breadcrumb × Transcript/Notes cases. Logs are outside Git under `/tmp/asr-visual-correction/issue-295-r5-home-notes/writer/` (`red-breadcrumb-guard.*`, `green-home-four.*`). No performance, deployment, provider, backend or storage claim is made.

**Tag / target.** architecture, design/accessibility. Targets: `src/asr_studio/web/history.js`, `src/asr_studio/web/shell.html`, `tests/test_browser_history.py`, `DESIGN.md`, `docs/frontend-design.md`.

### #295 settled Automatic processing capture evidence

**Problem and cause.** The Settings capture helper treated a visible panel, ready fonts
and network idle as settled evidence. The existing disposable no-worker fixture could still
show the real Automatic processing form's ASR owner as `Checking` with disabled workflow
selectors; this was a capture-timing defect, not proof of a persistent product failure.

**Change.** The helper now waits for `aria-busy="false"`, a non-loading ASR owner
`data-state` with meaningful text, enabled workflow selectors and a clean disabled Save
button before each processing screenshot. When a notes provider is configured, its owner
summary must settle too. The fixture seeds the real workflow row to the same provider recipe
returned by `MockProviderApi` and uses the existing disposable stub model files plus a
synthetic CUDA `RuntimeProfile`/worker heartbeat. These are display fixtures only: they do
not provide GPU weights, inference, live authentication or provider access. The workspace
capture asserts that the processing profile outputs exist. The focused Settings browser
guard reproduces the old network-idle/loading acceptance and verifies rejection until the
real response reaches its explicit terminal unavailable-worker state.

**Trade-offs and limits.** Waiting on semantic state adds a bounded read-settle wait but
keeps transient evidence out of the handoff. No production UI, backend, provider, model
default, storage or media contract changes.

**Tag / target.** design, accessibility. Targets: `tests/visual/capture_settings.py`,
`tests/visual/capture_workspace.py`, `tests/test_browser_settings.py`.

### #295 deterministic Settings capture guard

The regression guard holds the initial real `/api/processing-preferences` GET, which
owns the form's loading state. It installs the entered/released server-side barrier
after navigation reaches network idle and before Settings opens. The original section,
panel, font-readiness and network-idle sequence then observes a genuinely pending form;
the capture predicate must reject it. The test explicitly releases the read, verifies
HTTP 200, and checks the ready clean form with its unavailable-worker warning and no
form error. It also accepts the already-settled state. A `finally` release protects
cleanup on failure. No DOM state, endpoint, production behavior or capture predicate
is changed, and no arbitrary sleep coordinates the response.

**Tag / target:** design, accessibility. Target: `tests/test_browser_settings.py`.


### #277 pairing ownership and explicit Notes cutover retry

**Problem.** A startup capability probe could finish after Clear Pairing, a server URL
change or re-pairing and write its captured credential back to trusted storage. A
global admission re-enable could also create a fresh Notes attempt after an earlier
request had started and been canceled during maintenance, implicitly sending its
transcript again.

**Change.** Trusted-context storage commits share a serialized read/modify/write
boundary and refreshes retain ownership only while the original bearer still exists.
Network waits remain outside that boundary. No credential key, schema, permission or
pairing API changes. Notes gate reconciliation uses persisted task start markers from
the current workflow epoch: started work stays held for the existing explicit Retry
action, including when an earlier failed/interrupted attempt has already been
automatically requeued. The source/recipe pin remains intact; never-started work can
reopen normally. The existing
cancellation reason remains compatible, while the Notes attention view explains the
required Retry in Vietnamese and English without changing ordinary cancellation copy.

**Evidence and trade-offs.** The native regression observes the held response body
and real Chrome storage promises before checking durable state; it does not assume a
fixed delay means the refresh finished. The original producer restores a cleared
credential under that guard. Synthetic Notes tests exercise request dispatch,
disable/drain/settlement/re-enable, explicit retry, source fencing and never-started
controls. The dedicated native file is a mandatory bounded CI step before bundle
creation, alongside the existing capture and stage-matrix selections. Source tests:
`tests/test_browser_extension_pairing_refresh.py`,
`tests/test_extension_stage_runtime.py`, `tests/web/processing-core.test.mjs` and
`tests/test_delivery_contract.py`. Measured logs stay outside Git under
`/tmp/asr-visual-correction/issue-277-integrated-r1/`; no real-provider, microphone,
weights, deployment or performance certification is claimed.

**Compatibility.** No migration, volume or token format change is required. Keep the
admission gate disabled during a compatible rollback; do not re-enable a build with
known implicit-retry behavior. Existing legacy/import defaults and model ownership
remain unchanged.

**Tag / target.** privacy, architecture, UX. Targets: Extension stage policy,
automatic processing and frontend guidance. Scope: [#277](https://github.com/nguyencanhtrung/asr-studio/issues/277),
[PR #294](https://github.com/nguyencanhtrung/asr-studio/pull/294).

### Required meeting date

**Problem.** Upload reads the date from file metadata and Extension recordings use the
session start date (UTC), so the "Chưa đặt ngày" calendar bucket only served files without
metadata and manual date clearing.

**Change.** `meeting_date` is required. Schema v26 fills NULL rows from the date part
of `created_at` and adds triggers that reject a NULL date on insert or update. The API
returns 400 `invalid_meeting_date` for a missing or null date. The upload dialog
requires a date (metadata prefills it), the editor loses **Xóa ngày**, and the calendar
loses the undated bucket. Old notes snapshots without a date show **—**.

**Compatibility.** Forward-only data fill. The migration does not bump metadata or notes
source versions, but notes made while a meeting was undated kept a NULL snapshot date, so
after the fill they read stale (accurate: they were written without a date) and can be
regenerated. Clients that send no date get 400. A v25 binary cannot open a v26 database; roll back from a backup. PR #302.

**Tag / target.** UX, data. Targets: `storage.py`, `recordings.py`, `routes.py`, upload
dialog, meeting editor, calendar.

### Settings rail: item icons and uniform kickers

**Problem.** Group titles carried icons and indented their items, the gap between groups was small, and page kickers followed no rule (`AI & PROVIDERS`, `MODEL / PIPELINE`, one shared `LOCAL AI / MODEL CATALOG`).

**Change.** Group titles are plain text; every nav item has a leading 16px static SVG icon aligned with the title text. The indent rule is removed and group spacing grows. "Tổng quan kết nối" becomes "Tổng quan". Each page kicker reads `<group title> / <item label>`, with matching English strings. Browser tests derive the expected kicker from the nav DOM and check icon alignment.

PR #301.

**Tag / target:** design, UX. Target: Settings modal rail, `shell.html`, `connections.css`, `i18n.js`.

### Sidebar launchers: online only; Display mode matches Language

**Problem.** The sidebar footer showed boxed launchers for every provider, including offline ones, and the Display mode options stacked icon over label in a smaller box than the Language options.

**Change.** Launchers are borderless on the sidebar background and show only for `connected` providers (`selectLauncherVisibility` in `provider-core.js`; `connections.js` applies `hidden`). The row hides when none is online; one item is centered. A connected provider stays visible while Settings reloads it. A hidden `#launcher-local` placeholder (i18n label) awaits a `local` slice, an `online(state.local)` check and a click listener. Notes' connect action uses `settingsRequests` instead of clicking a hidden launcher. Display mode options reuse the Language row (radio, 16px icon, label). Offline providers stay reachable through Settings.

**Tag / target.** UX, design. Targets: `provider-core.js`, `connections.js`, `shell.html`, `shell.css`, `connections.css`, browser and node tests.

### Fresh install opens the stage-policy gate

**Problem.** Migration v25 created the stage-policy gate as `disabled / execution_not_ready` on every database, so on a new install Extension recordings were refused with `stage_policy_admission_disabled` until an operator ran the CLI `stage-policy enable`.

**Change.** When `initialize()` finds a database with no prior schema (only the baseline marker), v25 leaves the gate `enabled` with no reason, because no pre-policy process can exist. An upgrade from an earlier schema still gets `disabled / execution_not_ready`; a database already at v25 or later is untouched, so an operator disable persists. Unknown gate formats stay disabled.

**Compatibility.** No schema change. Upgrades behave as before. A fresh database that crashed mid-migration resumes as an upgrade and stays disabled (fail closed).

**Tag / target.** Fix, data. Targets: `storage.py`, `docs/extension-stage-policy.md`, `docs/extension-automatic-processing.md`.

### Workspace details: execution provenance and compact controls

**Problem.** Runtime diagnostics showed the current worker's hardware default next to
a saved transcript, which could identify Whisper while the selected transcript was
produced by Qwen. ASR controls spread across unrelated columns, a processing
disclosure occupied the meeting status bar, and verbose Notes version labels
pushed toolbar actions onto another row.

**Change.** Execution diagnostics use the selected transcript's recorded model and
backend; missing historical facts remain unknown. With no transcript selected,
the model is explicitly labeled as the current worker's model. ASR controls and
execution metadata form aligned groups. Processing disclosures sit with their
processing content and stay available across document tabs, keeping the tab row
stable. Step labels use the existing UI font. The Notes picker
shows the version alone, retains full provenance in tooltips and document details,
and shares a desktop row with actions; narrow screens wrap the controls.

**Trade-offs.** A historical transcript no longer borrows runtime facts from the
current worker. Compact version labels defer source/provider detail to the
existing provenance surface. No data migration or theme replacement is involved.

**Tag / target.** UX, design. Targets: workspace processing details, ASR execution
metadata, Notes version picker and toolbar.

## Meeting processing UI in three layers

**Problem.** The "Chi tiết xử lý" toggle controlled different regions depending on the
workflow state (the automatic-processing panel was always visible while running or waiting for
action and only hidden behind the toggle once complete), the toggle appeared and disappeared
by state, tabs jumped when Notes finished, the panel repeated the status chips, and a closed
stage-policy admission gate showed an unexplained "needs action" state with no way to learn how
to open it.

**Design.** The chip bar is the single status source with one vocabulary for automatic and
manual runs. A non-collapsible attention callout (`#processing-attention`) appears only when the
user must decide, processing is blocked, or an error needs action, with one message and one
primary action. A stable toggle row owns one region (`#processing-details`, one
`aria-controls`) next to a one-line status summary; details stay closed in every state, never
open or close on their own, and the manual choice is kept per meeting in memory only. Settings
shows the admission gate state and the operator enable command with a copy button.

**Trade-offs and rejected options.** Opening details by default while running recreates the
layout jump when Notes finish, and keeping actions inside the collapsible region hides them once
closed, so both were rejected. No GUI Enable button: the gate is a cutover safety fence whose
command requires acknowledging that older processes are stopped. The count pill that repeated
the tab badge was removed. The copy does not claim held work resumes after the gate opens; that
behaviour is not verified.

**Follow-ups.** Verify resume behaviour of held workflows after enabling the gate.

- Revalidate cached preferences while apply-settings is available (needs one serialized read path; see PR notes).

Tag: design; target document: `DESIGN.md`.
