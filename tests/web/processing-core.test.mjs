import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import vm from "node:vm";

import {
  initialState,
  reduce,
  selectProcessing,
  shouldRenderAutomaticStatus,
} from "../../src/asr_studio/web/processing-core.js";

const i18nScript = readFileSync(new URL("../../src/asr_studio/web/i18n.js", import.meta.url), "utf8");

function storage(entries = {}) {
  const values = new Map(Object.entries(entries));
  return {
    get length() { return values.size; },
    key: (index) => [...values.keys()][index] ?? null,
    getItem: (key) => values.get(key) ?? null,
    setItem: (key, value) => values.set(key, String(value)),
    removeItem: (key) => values.delete(key),
  };
}

function englishTranslator() {
  const context = vm.createContext({
    window: { localStorage: storage({ "asr-studio:lang": "en" }), sessionStorage: storage() },
    document: { documentElement: {}, addEventListener() {} },
  });
  vm.runInContext(`${i18nScript}\nglobalThis.__translator = { t, UI_LOCALE };`, context);
  assert.equal(context.__translator.UI_LOCALE, "en-US");
  return context.__translator;
}

const workflow = (overrides = {}) => ({
  id: "workflow-1",
  meeting_id: "meeting-1",
  state: "waiting",
  epoch: 2,
  preferences_version: 4,
  ready_sequence: 1,
  current_source: {
    generation_id: "generation-1",
    source_version: 3,
    metadata_version: 5,
    notes_source_version: 2,
  },
  pinned: {
    asr_choice: "auto",
    asr_language: "vi",
    notes_provider: null,
    notes_model: null,
    notes_reasoning_effort: null,
    notes_output_language: "en",
  },
  steps: [
    { id: "transcription", kind: "transcription", state: "succeeded", waiting_reason: null, source_snapshot_id: null, recipe_version: 1 },
    { id: "notes", kind: "notes", state: "waiting", waiting_reason: "provider_unconfigured", source_snapshot_id: "snapshot-1", recipe_version: 2 },
  ],
  attempts: [],
  actions: { cancel: true, retry_notes: true, apply_current_settings: true, use_current_source: false },
  ...overrides,
});

function loaded() {
  return reduce(initialState, {
    type: "history/meeting-loaded",
    meta: { loadId: 1 },
    response: { body: { id: "meeting-1", processing: workflow() } },
  });
}

test("visible workflow installs both steps and schedules only the current meeting", () => {
  const result = loaded();
  const view = selectProcessing(result.state);
  assert.equal(view.visible, true);
  assert.equal(view.steps[0].state, "done");
  assert.equal(view.steps[1].state, "warning");
  assert.match(view.steps[1].reason.text, /provider/);
  assert.ok(result.effects.some((effect) => effect.type === "schedule" && effect.key === "processing/poll"));

  const left = reduce(result.state, { type: "history/home-clicked" });
  assert.equal(left.state.workflow, null);
  assert.ok(left.effects.some((effect) => effect.type === "cancel" && effect.key === "processing/poll"));
});

test("a skipped recipe is visible as skipped and makes no generated-output claim", () => {
  const result = reduce(initialState, {
    type: "history/meeting-loaded",
    meta: { loadId: 1 },
    response: {
      body: {
        id: "meeting-1",
        processing: workflow({
          state: "succeeded",
          stage_policy: { format_version: 1, asr: false, diarization: false, notes: false },
          current_source: {
            generation_id: null,
            source_version: null,
            metadata_version: 5,
            notes_source_version: 2,
          },
          steps: [
            { id: "transcription", kind: "transcription", state: "skipped", waiting_reason: "stage_disabled", source_snapshot_id: null, recipe_version: 1 },
            { id: "notes", kind: "notes", state: "skipped", waiting_reason: "stage_disabled", source_snapshot_id: null, recipe_version: 2 },
          ],
        }),
      },
    },
  });
  const view = selectProcessing(result.state);
  assert.equal(view.steps[0].state, "skipped");
  assert.equal(view.steps[1].state, "skipped");
  assert.equal(view.steps[0].value.text, "Đã bỏ qua");
  assert.match(view.message.text, /bỏ qua/);
  assert.doesNotMatch(view.source.text, /chép lời/);
});

test("manual task, generation, and notes status/revisions retain the history status strip", () => {
  const emptyManual = { task: null, generation: null, notes: { known: true, count: 0, status: null } };
  assert.equal(shouldRenderAutomaticStatus(workflow(), { ...emptyManual, task: { status: "running" } }), false);
  assert.equal(shouldRenderAutomaticStatus(workflow(), { ...emptyManual, task: { status: "succeeded" } }), false);
  assert.equal(shouldRenderAutomaticStatus(workflow(), { ...emptyManual, generation: { id: "generation-1" } }), false);
  assert.equal(shouldRenderAutomaticStatus(workflow(), { ...emptyManual, notes: { known: true, count: 0, status: "running" } }), false);
  assert.equal(shouldRenderAutomaticStatus(workflow(), { ...emptyManual, notes: { known: true, count: 1, status: null } }), false);
  assert.equal(shouldRenderAutomaticStatus(workflow(), emptyManual), true);
  assert.equal(shouldRenderAutomaticStatus(workflow({ state: "canceled" }), emptyManual), true);
  assert.equal(shouldRenderAutomaticStatus(workflow({ state: "succeeded" }), emptyManual), false);
});

test("a meeting without embedded processing reads the durable workflow endpoint", () => {
  const result = reduce(initialState, {
    type: "history/meeting-loaded",
    meta: { loadId: 1 },
    response: { body: { id: "meeting-1" } },
  });
  const read = result.effects.find((item) => item.type === "fetch" && item.key === "processing/meeting-read");
  assert.equal(read.url, "/api/meetings/meeting-1/processing");
  assert.deepEqual(read.meta, { key: "processing/meeting-read", meetingId: "meeting-1", loadId: 1, readId: 1 });

  const loaded = reduce(result.state, {
    type: "processing/meeting-read-loaded",
    meta: { meetingId: "meeting-1", loadId: 1, readId: 1 },
    response: { body: workflow() },
  });
  assert.equal(loaded.state.workflow.id, "workflow-1");
  assert.equal(loaded.state.readPending, false);
  assert.ok(loaded.effects.some((effect) => effect.type === "schedule" && effect.key === "processing/poll"));
});

test("a durable workflow read that arrives after navigation cannot install or restart polling", () => {
  const pending = reduce(initialState, {
    type: "history/meeting-loaded",
    meta: { loadId: 1 },
    response: { body: { id: "meeting-1" } },
  });
  const left = reduce(pending.state, { type: "history/home-clicked" });
  const late = reduce(left.state, {
    type: "processing/meeting-read-loaded",
    meta: { meetingId: "meeting-1", loadId: 1, readId: 1 },
    response: { body: workflow({ state: "running" }) },
  });
  assert.equal(late.state.workflow, null);
  assert.equal(late.state.readPending, false);
  assert.equal(late.effects.some((effect) => effect.type === "schedule"), false);
});

test("visibility cancels an in-flight poll and a late answer cannot restart it", () => {
  const state = loaded().state;
  const pending = reduce(state, { type: "processing/poll-due", meetingId: "meeting-1", loadId: state.loadId });
  assert.equal(pending.state.pollPending, true);
  const hidden = reduce(pending.state, { type: "task/visibility-changed", hidden: true });
  assert.equal(hidden.state.pollPending, false);
  assert.ok(hidden.effects.some((effect) => effect.type === "cancel" && effect.key === "processing/poll"));
  const late = reduce(hidden.state, {
    type: "processing/poll-loaded",
    meta: { meetingId: "meeting-1", loadId: state.loadId, pollId: pending.state.pollId },
    response: { body: workflow({ state: "succeeded" }) },
  });
  assert.equal(late.state.workflow.state, "waiting");
  assert.equal(late.effects.some((effect) => effect.type === "call" && effect.name === "meeting.refresh"), false);
  const visible = reduce(hidden.state, { type: "task/visibility-changed", hidden: false });
  assert.ok(visible.effects.some((effect) => effect.type === "schedule" && effect.key === "processing/poll"));
});

test("completion refreshes the current meeting through the existing view boundary", () => {
  const state = loaded().state;
  const pending = reduce(state, { type: "processing/poll-due", meetingId: "meeting-1", loadId: state.loadId });
  const completed = reduce(pending.state, {
    type: "processing/poll-loaded",
    meta: { meetingId: "meeting-1", loadId: state.loadId, pollId: pending.state.pollId },
    response: {
      body: workflow({
        state: "succeeded",
        steps: workflow().steps.map((step) => ({ ...step, state: "succeeded", waiting_reason: null })),
        actions: { cancel: false, retry_notes: false, apply_current_settings: false, use_current_source: false },
      }),
    },
  });
  assert.deepEqual(completed.effects.find((effect) => effect.type === "call" && effect.name === "meeting.refresh"), {
    type: "call",
    key: "processing/refresh-meeting",
    name: "meeting.refresh",
    args: ["meeting-1"],
  });
  assert.equal(completed.effects.some((effect) => effect.type === "schedule" && effect.key === "processing/poll"), false);
});

test("cancel uses the displayed epoch and a stale poll cannot resurrect a canceled workflow", () => {
  const state = loaded().state;
  const canceled = reduce(state, { type: "processing/cancel-clicked", requestId: "cancel-1" });
  const effect = canceled.effects.find((item) => item.type === "fetch" && item.key === "processing/action");
  assert.deepEqual(JSON.parse(effect.init.body), { request_id: "cancel-1", expected_pipeline_epoch: 2 });

  const late = reduce(canceled.state, {
    type: "processing/poll-loaded",
    meta: { meetingId: "meeting-1", loadId: 1, pollId: state.pollId },
    response: { body: workflow({ state: "running" }) },
  }).state;
  assert.equal(late.workflow.state, "waiting");
});

test("notes retry reads the current workflow, then posts only a notes attempt", () => {
  const state = loaded().state;
  const started = reduce(state, { type: "processing/retry-notes-clicked", requestId: "retry-1" });
  assert.equal(started.state.action.phase, "reading");
  const read = reduce(started.state, {
    type: "processing/action-state-loaded",
    meta: { meetingId: "meeting-1", requestId: "retry-1", kind: "retry_notes" },
    response: { body: workflow() },
  });
  const effect = read.effects.find((item) => item.type === "fetch" && item.key === "processing/action");
  assert.deepEqual(JSON.parse(effect.init.body), {
    request_id: "retry-1",
    expected_pipeline_epoch: 2,
    source_snapshot_id: "snapshot-1",
    confirmed_recipe_version: 2,
  });
  assert.deepEqual(selectProcessing(read.state).intended.params, { recipe: 2 });
  assert.ok(!JSON.stringify(selectProcessing(read.state).intended).includes("snapshot-1"));
});

test("settings adoption reads preferences before sending the exact preference version", () => {
  const state = loaded().state;
  const started = reduce(state, { type: "processing/apply-settings-clicked", requestId: "apply-1" });
  const read = reduce(started.state, {
    type: "processing/action-state-loaded",
    meta: { meetingId: "meeting-1", requestId: "apply-1", kind: "apply_current_settings" },
    response: { body: workflow({ epoch: 7 }) },
  });
  const prefs = reduce(read.state, {
    type: "processing/apply-preferences-loaded",
    meta: { meetingId: "meeting-1", requestId: "apply-1", kind: "apply_current_settings", epoch: 7 },
    response: { body: { asr: { choice: "auto", language: "vi" }, notes: { provider: null, model: null, reasoning_effort: null, output_language: "en" }, version: 11 } },
  });
  const effect = prefs.effects.find((item) => item.type === "fetch" && item.key === "processing/action");
  assert.deepEqual(JSON.parse(effect.init.body), { expected_pipeline_epoch: 7, expected_preferences_version: 11 });
});

test("source adoption reads all four source versions before posting", () => {
  const state = reduce(loaded().state, {
    type: "history/meeting-fetched",
    meeting: { id: "meeting-1", processing: workflow({ state: "needs_attention", actions: { cancel: true, retry_notes: true, apply_current_settings: false, use_current_source: true } }) },
  }).state;
  const started = reduce(state, { type: "processing/use-source-clicked", requestId: "source-1" });
  const read = reduce(started.state, {
    type: "processing/action-state-loaded",
    meta: { meetingId: "meeting-1", requestId: "source-1", kind: "use_current_source" },
    response: { body: workflow({ state: "needs_attention", epoch: 9, actions: { cancel: true, retry_notes: true, apply_current_settings: true, use_current_source: true } }) },
  });
  const effect = read.effects.find((item) => item.type === "fetch" && item.key === "processing/action");
  assert.deepEqual(JSON.parse(effect.init.body), {
    expected_pipeline_epoch: 9,
    expected_generation_id: "generation-1",
    expected_source_version: 3,
    expected_metadata_version: 5,
    expected_notes_source_version: 2,
  });
});

test("metadata-only source adoption posts paired null generation and source versions", () => {
  const metadataOnly = workflow({
    state: "needs_attention",
    current_source: {
      generation_id: null,
      source_version: null,
      metadata_version: 2,
      notes_source_version: 1,
    },
    actions: { cancel: true, retry_notes: false, apply_current_settings: false, use_current_source: true },
  });
  const state = reduce(initialState, {
    type: "history/meeting-loaded",
    meta: { loadId: 1 },
    response: { body: { id: "meeting-1", processing: metadataOnly } },
  }).state;
  const started = reduce(state, { type: "processing/use-source-clicked", requestId: "source-metadata-1" });
  const read = reduce(started.state, {
    type: "processing/action-state-loaded",
    meta: { meetingId: "meeting-1", requestId: "source-metadata-1", kind: "use_current_source" },
    response: { body: metadataOnly },
  });
  const effect = read.effects.find((item) => item.type === "fetch" && item.key === "processing/action");
  assert.deepEqual(JSON.parse(effect.init.body), {
    expected_pipeline_epoch: 2,
    expected_generation_id: null,
    expected_source_version: null,
    expected_metadata_version: 2,
    expected_notes_source_version: 1,
  });
  assert.equal(selectProcessing(read.state).source.text, "Chỉ có thông tin cuộc họp · phiên bản {metadata}. Xác nhận để chép lời bản ghi gốc.");
  const succeeded = reduce(read.state, {
    type: "processing/action-succeeded",
    meta: { meetingId: "meeting-1", requestId: "source-metadata-1", kind: "use_current_source" },
    response: { body: workflow({ epoch: 3, current_source: metadataOnly.current_source }) },
  });
  assert.equal(selectProcessing(succeeded.state).notice.text, "Đã xác nhận thông tin cuộc họp. ASR tự động sẽ chép lời bản ghi gốc.");
  assert.equal(succeeded.effects.some((item) => item.name === "meeting.refresh"), false);
  const due = reduce(succeeded.state, { type: "processing/poll-due", meetingId: "meeting-1", loadId: succeeded.state.loadId });
  const polled = reduce(due.state, {
    type: "processing/poll-loaded",
    meta: { meetingId: "meeting-1", loadId: due.state.loadId, pollId: due.state.pollId },
    response: { body: workflow({ epoch: 3, current_source: metadataOnly.current_source }) },
  });
  assert.deepEqual(polled.state.notice, succeeded.state.notice);
  const changedDue = reduce(polled.state, { type: "processing/poll-due", meetingId: "meeting-1", loadId: polled.state.loadId });
  const changed = reduce(changedDue.state, {
    type: "processing/poll-loaded",
    meta: { meetingId: "meeting-1", loadId: changedDue.state.loadId, pollId: changedDue.state.pollId },
    response: { body: workflow({ epoch: 4, current_source: metadataOnly.current_source }) },
  });
  assert.equal(changed.state.notice, null);
});

test("metadata-only source text translates both ASR branches with the actual English translator", () => {
  const translator = englishTranslator();
  const expected = [
    [true, "Meeting details only · revision 7. No transcript has been created."],
    [false, "Meeting details only · revision 7. The transcript and notes are off."],
  ];
  const actual = [];
  for (const [asr] of expected) {
    const state = reduce(initialState, {
      type: "history/meeting-loaded",
      meta: { loadId: 1 },
      response: {
        body: {
          id: "meeting-1",
          processing: workflow({
            stage_policy: { format_version: 1, asr, diarization: false, notes: false },
            current_source: { generation_id: null, source_version: null, metadata_version: 7, notes_source_version: 1 },
          }),
        },
      },
    }).state;
    const source = selectProcessing(state).source;
    actual.push(translator.t(source.text, source.params));
  }
  assert.deepEqual(actual, expected.map(([, text]) => text));
});

test("a waiting metadata-only source stays descriptive when the server offers no source action", () => {
  const result = reduce(initialState, {
    type: "history/meeting-loaded",
    meta: { loadId: 1 },
    response: {
      body: {
        id: "meeting-1",
        processing: workflow({
          current_source: { generation_id: null, source_version: null, metadata_version: 7, notes_source_version: 1 },
          actions: { cancel: true, retry_notes: false, apply_current_settings: false, use_current_source: false },
        }),
      },
    },
  });
  const view = selectProcessing(result.state);
  assert.equal(view.source.text, "Chỉ có thông tin cuộc họp · phiên bản {metadata}. Transcript chưa được tạo.");
  assert.equal(view.sourceActionLabel, null);
  assert.doesNotMatch(view.source.text, /Xác nhận|Chép lời/);
});

test("source adoption rejects a mixed null generation/source pair before posting", () => {
  const mixed = workflow({
    state: "needs_attention",
    current_source: {
      generation_id: null,
      source_version: 3,
      metadata_version: 5,
      notes_source_version: 2,
    },
    actions: { cancel: true, retry_notes: false, apply_current_settings: false, use_current_source: true },
  });
  const state = reduce(initialState, {
    type: "history/meeting-loaded",
    meta: { loadId: 1 },
    response: { body: { id: "meeting-1", processing: mixed } },
  }).state;
  const started = reduce(state, { type: "processing/use-source-clicked", requestId: "source-mixed-1" });
  const read = reduce(started.state, {
    type: "processing/action-state-loaded",
    meta: { meetingId: "meeting-1", requestId: "source-mixed-1", kind: "use_current_source" },
    response: { body: mixed },
  });
  assert.equal(read.state.error.code, "source_changed");
  assert.equal(read.effects.some((item) => item.type === "fetch" && item.key === "processing/action"), false);
});

test("an interrupted recording waits for an explicit transcription start", () => {
  const held = workflow({
    state: "needs_attention",
    current_source: { generation_id: null, source_version: null, metadata_version: 1, notes_source_version: 1 },
    steps: [
      { id: "transcription", kind: "transcription", state: "needs_attention", waiting_reason: "interrupted_recording", source_snapshot_id: null, recipe_version: 1 },
      { id: "notes", kind: "notes", state: "needs_attention", waiting_reason: "interrupted_recording", source_snapshot_id: null, recipe_version: 1 },
    ],
    actions: { cancel: true, retry_notes: false, apply_current_settings: true, use_current_source: true },
  });
  const result = reduce(initialState, {
    type: "history/meeting-loaded",
    meta: { loadId: 1 },
    response: { body: { id: "meeting-1", processing: held } },
  });
  const view = selectProcessing(result.state);
  assert.equal(view.actions.useSource, true);
  assert.equal(view.sourceActionLabel.text, "Chép lời phần đã ghi");
  assert.equal(view.attention.title.text, "Bản ghi bị gián đoạn");
  assert.equal(view.message.text, "Chỉ phần đã ghi được lưu. Ứng dụng chưa tự chép lời để tránh xử lý bản ghi thiếu.");
  assert.equal(view.steps[0].state, "warning");
  assert.equal(view.steps[0].value.text, "Cần xác nhận");
  assert.equal(view.steps[0].reason, null);
});

test("an interrupted recording without a source action does not prompt for an unavailable start", () => {
  const held = workflow({
    state: "needs_attention",
    current_source: { generation_id: null, source_version: null, metadata_version: 1, notes_source_version: 1 },
    steps: [
      { id: "transcription", kind: "transcription", state: "needs_attention", waiting_reason: "interrupted_recording", source_snapshot_id: null, recipe_version: 1 },
      { id: "notes", kind: "notes", state: "needs_attention", waiting_reason: "interrupted_recording", source_snapshot_id: null, recipe_version: 1 },
    ],
    actions: { cancel: true, retry_notes: false, apply_current_settings: false, use_current_source: false },
  });
  const view = selectProcessing(reduce(initialState, {
    type: "history/meeting-loaded",
    meta: { loadId: 1 },
    response: { body: { id: "meeting-1", processing: held } },
  }).state);
  assert.equal(view.message.text, "Xử lý tự động đang chờ worker, model hoặc provider đã chọn.");
  assert.doesNotMatch(view.message.text, /xác nhận/i);
  assert.equal(view.sourceActionLabel, null);
  assert.doesNotMatch(view.source.text, /Xác nhận|Chép lời/);
});

const stageHoldEnglish = {
  stage_policy_admission_disabled: "The server has paused automatic processing. The recording is saved safely; an administrator must re-enable Transcript and Notes.",
  unknown_stage_policy: "The server could not identify the automatic processing configuration, so this recording is held.",
  unknown_stage_policy_format: "The automatic processing configuration format is unsupported, so this recording is held.",
  unknown_stage_policy_gate: "The server could not verify automatic processing permission, so this recording is held.",
};

function heldWorkflow(reason, overrides = {}) {
  return workflow({
    state: "needs_attention",
    action_blocked_reason: reason,
    current_source: { generation_id: null, source_version: null, metadata_version: 5, notes_source_version: 2 },
    steps: [
      { id: "transcription", kind: "transcription", state: "needs_attention", waiting_reason: reason, source_snapshot_id: null, recipe_version: 1 },
      { id: "notes", kind: "notes", state: "needs_attention", waiting_reason: reason, source_snapshot_id: "snapshot-1", recipe_version: 2 },
    ],
    actions: { cancel: true, retry_notes: true, apply_current_settings: true, use_current_source: true },
    ...overrides,
  });
}

function oldHeldWorkflow(reason, overrides = {}) {
  const next = heldWorkflow(reason, overrides);
  delete next.action_blocked_reason;
  return next;
}

test("global stage holds are truthful in Vietnamese and English and hide every mutation action", () => {
  const translator = englishTranslator();
  for (const [reason, expectedEnglish] of Object.entries(stageHoldEnglish)) {
    const result = reduce(initialState, {
      type: "history/meeting-loaded",
      meta: { loadId: 1 },
      response: { body: { id: "meeting-1", processing: heldWorkflow(reason) } },
    });
    const view = selectProcessing(result.state);
    assert.equal(translator.t(view.message.text, view.message.params), expectedEnglish, reason);
    assert.equal(view.actions.cancel, true, reason);
    assert.equal(view.actions.retryNotes, false, reason);
    assert.equal(view.actions.applySettings, false, reason);
    assert.equal(view.actions.useSource, false, reason);
    assert.equal(view.sourceActionLabel, null, reason);
    assert.doesNotMatch(view.message.text, /Xác nhận|Bấm Chép lời/, reason);
    assert.doesNotMatch(view.source.text, /Xác nhận|Chép lời/, reason);
    assert.equal(view.steps[0].value.text, "Tạm giữ", reason);
    assert.equal(view.steps[0].reason, null, reason);
    assert.equal(view.attention.tone, "info", reason);
    assert.equal(view.attention.primaryAction.kind, "open_settings_processing", reason);
    assert.equal(view.attention.primaryAction.label.text, "Cách bật", reason);

    for (const type of [
      "processing/retry-notes-clicked",
      "processing/apply-settings-clicked",
      "processing/use-source-clicked",
    ]) {
      const blocked = reduce(result.state, { type, requestId: `${reason}-request` });
      assert.equal(blocked.state.action, null, `${reason}: ${type}`);
      assert.equal(blocked.effects.some((effect) => effect.type === "fetch"), false, `${reason}: ${type}`);
    }
    const cancel = reduce(result.state, { type: "processing/cancel-clicked", requestId: `${reason}-cancel` });
    assert.equal(cancel.state.action.kind, "cancel", `${reason}: cancel remains available`);
  }
});

test("old projections fall back to a known step hold and optional root reason wins over step text", () => {
  const translator = englishTranslator();
  const oldProjection = oldHeldWorkflow("stage_policy_admission_disabled");
  const fallback = selectProcessing(reduce(initialState, {
    type: "history/meeting-loaded",
    meta: { loadId: 1 },
    response: { body: { id: "meeting-1", processing: oldProjection } },
  }).state);
  assert.equal(fallback.workflow.action_blocked_reason_present, false);
  assert.equal(fallback.message.text, "Máy chủ đang tạm dừng xử lý tự động. Bản ghi đã lưu an toàn; Transcript và Notes cần quản trị viên bật lại.");
  assert.equal(
    translator.t(fallback.message.text, fallback.message.params),
    "The server has paused automatic processing. The recording is saved safely; an administrator must re-enable Transcript and Notes.",
  );

  const rootReason = heldWorkflow("unknown_stage_policy_gate", {
    steps: heldWorkflow("stage_policy_admission_disabled").steps,
  });
  const root = selectProcessing(reduce(initialState, {
    type: "history/meeting-loaded",
    meta: { loadId: 1 },
    response: { body: { id: "meeting-1", processing: rootReason } },
  }).state);
  assert.equal(root.message.text, "Máy chủ chưa xác minh được quyền xử lý tự động nên đã tạm giữ bản ghi này.");
});

test("a stage-local diarization fence keeps valid notes and source actions available", () => {
  const translator = englishTranslator();
  const shared = {
    current_source: { generation_id: "generation-1", source_version: 3, metadata_version: 5, notes_source_version: 2 },
    steps: [
      { id: "transcription", kind: "transcription", state: "needs_attention", waiting_reason: "diarization_rollback_fence", source_snapshot_id: null, recipe_version: 1 },
      { id: "notes", kind: "notes", state: "waiting", waiting_reason: "provider_unconfigured", source_snapshot_id: "snapshot-1", recipe_version: 2 },
    ],
  };
  const projections = [
    ["absent", oldHeldWorkflow("diarization_rollback_fence", shared)],
    ["null", heldWorkflow("diarization_rollback_fence", { ...shared, action_blocked_reason: null })],
  ];
  for (const [variant, local] of projections) {
    const result = reduce(initialState, {
      type: "history/meeting-loaded",
      meta: { loadId: 1 },
      response: { body: { id: "meeting-1", processing: local } },
    });
    const view = selectProcessing(result.state);
    assert.equal(
      view.message.text,
      "Máy chủ đang tạm dừng chép lời tự động không tách người nói theo biện pháp an toàn khi khôi phục phiên bản.",
      variant,
    );
    assert.equal(
      translator.t(view.message.text, view.message.params),
      "The server paused automatic transcription without speaker diarization under a rollback safeguard.",
      variant,
    );
    assert.equal(view.actions.retryNotes, true, variant);
    assert.equal(view.actions.applySettings, false, variant);
    assert.equal(view.actions.useSource, true, variant);
    assert.equal(view.sourceActionLabel.text, "Dùng nguồn đang hiển thị", variant);
    for (const type of [
      "processing/retry-notes-clicked",
      "processing/use-source-clicked",
    ]) {
      const started = reduce(result.state, { type, requestId: `diarization-${variant}-${type}` });
      assert.ok(started.effects.some((effect) => effect.type === "fetch"), `${variant}: ${type}`);
    }
  }
});

test("an explicit null global block reason clears stale step-gate fallback", () => {
  const cleared = heldWorkflow("stage_policy_admission_disabled", {
    action_blocked_reason: null,
    current_source: { generation_id: null, source_version: null, metadata_version: 5, notes_source_version: 2 },
  });
  const view = selectProcessing(reduce(initialState, {
    type: "history/meeting-loaded",
    meta: { loadId: 1 },
    response: { body: { id: "meeting-1", processing: cleared } },
  }).state);
  assert.equal(view.workflow.action_blocked_reason_present, true);
  assert.equal(view.actions.retryNotes, true);
  assert.equal(view.actions.applySettings, false);
  assert.equal(view.actions.useSource, true);
  assert.equal(view.message.text, "Chỉ có thông tin cuộc họp · phiên bản {metadata}. Xác nhận để chép lời bản ghi gốc.");
  assert.equal(view.steps[0].reason.text, "Xử lý tự động cần bạn kiểm tra.");
  assert.equal(view.sourceActionLabel.text, "Xác nhận thông tin cuộc họp");
});

test("a completed ASR-off workflow keeps descriptive source metadata without a confirmation prompt", () => {
  const result = reduce(initialState, {
    type: "history/meeting-loaded",
    meta: { loadId: 1 },
    response: {
      body: {
        id: "meeting-1",
        processing: workflow({
          state: "succeeded",
          action_blocked_reason: "stage_policy_admission_disabled",
          stage_policy: { format_version: 1, asr: false, diarization: false, notes: false },
          current_source: { generation_id: null, source_version: null, metadata_version: 8, notes_source_version: 2 },
          steps: [
            { id: "transcription", kind: "transcription", state: "skipped", waiting_reason: "stage_disabled", source_snapshot_id: null, recipe_version: 1 },
            { id: "notes", kind: "notes", state: "skipped", waiting_reason: "stage_disabled", source_snapshot_id: null, recipe_version: 2 },
          ],
          actions: { cancel: false, retry_notes: false, apply_current_settings: false, use_current_source: false },
        }),
      },
    },
  });
  const view = selectProcessing(result.state);
  assert.match(view.message.text, /Bản ghi đã lưu/);
  assert.match(view.source.text, /Transcript và notes đang tắt/);
  assert.doesNotMatch(view.source.text, /Xác nhận/);
  assert.equal(view.sourceActionLabel, null);
});

test("guard 409 responses use distinct localized error copy", () => {
  const translator = englishTranslator();
  const errors = {
    stage_policy_admission_disabled: "The server has not enabled automatic processing. Check the configuration before trying again; the request was not retried.",
    unknown_stage_policy: "The server could not identify the processing configuration; the request was held. Check the configuration before trying again.",
    unknown_stage_policy_format: "The processing configuration format is unsupported; the request was held. Update the configuration before trying again.",
    unknown_stage_policy_gate: "The server could not verify permission to run automatically; the request was held. Check the configuration before trying again.",
    diarization_rollback_fence: "The server paused automatic transcription without speaker diarization under a rollback safeguard; the request was not retried.",
  };
  for (const [code, expectedEnglish] of Object.entries(errors)) {
    const started = reduce(loaded().state, { type: "processing/retry-notes-clicked", requestId: `${code}-request` });
    const failed = reduce(started.state, {
      type: "processing/action-failed",
      meta: { meetingId: "meeting-1", requestId: `${code}-request`, kind: "retry_notes" },
      error: { status: 409, body: { detail: { code } } },
    });
    assert.equal(failed.state.error.code, code);
    assert.equal(translator.t(failed.state.error.text.text, failed.state.error.text.params), expectedEnglish, code);
    assert.equal(failed.effects.some((effect) => effect.type === "fetch"), false, code);
  }
});


test("cutover Notes hold explains explicit retry without issuing another request", () => {
  const notes = { ...workflow().steps[1], state: "needs_attention", waiting_reason: "canceled_by_operator" };
  const result = reduce(initialState, {
    type: "history/meeting-loaded", meta: { loadId: 1 },
    response: { body: { id: "meeting-1", processing: workflow({ state: "needs_attention", attention_reason: "canceled_by_operator", steps: [workflow().steps[0], notes] }) } },
  });
  const view = selectProcessing(result.state);
  assert.equal(view.attention.message.text, "Lần tạo notes trước đã dừng. Chọn Thử lại notes để tạo lại từ transcript đã dùng cho lần xử lý này.");
  assert.equal(view.steps.find((step) => step.kind === "notes").reason, null);
  assert.equal(view.actions.retryNotes, true);
  assert.equal(result.effects.some((effect) => effect.type === "fetch" && effect.init?.method === "POST"), false);
});

test("ordinary canceled Notes keeps the existing cancellation message", () => {
  const notes = { ...workflow().steps[1], state: "canceled", waiting_reason: "canceled_by_operator" };
  const result = reduce(initialState, {
    type: "history/meeting-loaded", meta: { loadId: 1 },
    response: { body: { id: "meeting-1", processing: workflow({ state: "canceled", steps: [workflow().steps[0], notes], actions: { cancel: false, retry_notes: false } }) } },
  });
  const view = selectProcessing(result.state);
  const reason = view.steps.find((step) => step.kind === "notes").reason;
  assert.equal(reason.text, "Đã hủy bởi người dùng.");
  const english = englishTranslator();
  assert.equal(english.t(reason.text, reason.params), "Canceled by the user.");
  assert.equal(view.actions.retryNotes, false);
});

// ---- #277 audit regressions: fixtures mirror processing_state() output exactly ----
// processing_state orders steps by kind ("notes" before "transcription"), always sends
// execution_epoch/attempts/action_blocked_reason, and adds attention_reason (the workflow's
// last_error_code while needs_attention, otherwise null). Actions follow the server formula.

function apiStep(kind, state, waitingReason, extra = {}) {
  return {
    id: `step-${kind}`,
    kind,
    state,
    waiting_reason: waitingReason,
    task_id: null,
    attempt_number: 0,
    source_snapshot_id: null,
    source_generation_id: null,
    source_version: null,
    notes_source_version: 1,
    metadata_version: 1,
    recipe_version: 1,
    ...extra,
  };
}

function serverActions({ state, action_blocked_reason: blocked, steps }, { activeTask = false } = {}) {
  const mutable = blocked === null && !activeTask;
  return {
    cancel: !["canceled", "deleted", "succeeded"].includes(state),
    retry_notes: mutable && !["canceled", "deleted"].includes(state)
      && steps.some((step) => step.kind === "notes" && step.source_snapshot_id),
    apply_current_settings: mutable && ["waiting", "needs_attention"].includes(state),
    use_current_source: mutable && state === "needs_attention",
  };
}

function apiWorkflow({
  policy = { asr: true, diarization: false, notes: true },
  state,
  epoch = 1,
  attentionReason = null,
  blocked = null,
  source = { generation_id: null, source_version: null, metadata_version: 1, notes_source_version: 1 },
  transcription,
  notes,
  activeTask = false,
}) {
  const projection = {
    id: "workflow-1",
    meeting_id: "meeting-1",
    state,
    epoch,
    execution_epoch: epoch,
    ready_sequence: 1,
    stage_policy: { format_version: 1, ...policy },
    pinned: {
      asr_choice: "auto",
      asr_language: "vi",
      notes_provider: null,
      notes_model: null,
      notes_reasoning_effort: null,
      notes_output_language: "vi",
    },
    preferences_version: 1,
    current_source: source,
    steps: [notes, transcription],
    attempts: [],
    action_blocked_reason: blocked,
    attention_reason: state === "needs_attention" ? attentionReason : null,
  };
  return { ...projection, actions: serverActions(projection, { activeTask }) };
}

// The initial ready handoff for any of the eight ASR/diarization/Notes recipes.
function handoff(policy, { interrupted = false, source, blocked = null } = {}) {
  const attentionReason = interrupted ? "interrupted_recording" : blocked;
  const state = attentionReason ? "needs_attention" : policy.asr ? "waiting" : "succeeded";
  const stepFor = (kind) => {
    const enabled = kind === "transcription" ? policy.asr : policy.asr && policy.notes;
    if (!enabled) return apiStep(kind, "skipped", policy.asr ? "skipped_notes_disabled" : "skipped_asr_disabled");
    return attentionReason ? apiStep(kind, "needs_attention", attentionReason) : apiStep(kind, "waiting", null);
  };
  return apiWorkflow({
    policy,
    state,
    attentionReason,
    blocked,
    source,
    transcription: stepFor("transcription"),
    notes: stepFor("notes"),
  });
}

const ALL_RECIPES = [false, true].flatMap((asr) => [false, true].flatMap((diarization) => [false, true].map((notes) => ({ asr, diarization, notes }))));
const recipeName = ({ asr, diarization, notes }) => `${Number(asr)}${Number(diarization)}${Number(notes)}`;
const WITH_GENERATION = { generation_id: "generation-1", source_version: 2, metadata_version: 1, notes_source_version: 1 };

function view(processing) {
  return selectProcessing(install(processing).state);
}

function install(processing) {
  return reduce(initialState, {
    type: "history/meeting-loaded",
    meta: { loadId: 1 },
    response: { body: { id: "meeting-1", processing } },
  });
}

function trWith(translator, message) {
  if (message === null || message === undefined) return "";
  if (typeof message !== "object") return String(message);
  if (Array.isArray(message)) return message.map((item) => trWith(translator, item)).join("");
  const params = message.params
    && Object.fromEntries(Object.entries(message.params).map(([name, value]) => [name, trWith(translator, value)]));
  return translator.t(message.text, params);
}

function english(text) {
  return trWith(englishTranslator(), text);
}

function posts(result) {
  return result.effects.filter((effect) => effect.type === "fetch" && effect.init?.method === "POST");
}

test("#277 A: an ASR-off interrupted handoff explains the saved prefix from attention_reason", () => {
  for (const policy of ALL_RECIPES.filter((recipe) => !recipe.asr)) {
    const processing = handoff(policy, { interrupted: true });
    assert.deepEqual(processing.steps.map((step) => step.waiting_reason), ["skipped_asr_disabled", "skipped_asr_disabled"]);
    const shown = view(processing);
    const name = recipeName(policy);
    assert.equal(shown.actions.useSource, true, name);
    assert.equal(shown.message.text, "Chỉ phần đã ghi được lưu. ASR và Notes đang tắt; xác nhận để giữ phần đã ghi.", name);
    assert.equal(shown.sourceActionLabel.text, "Xác nhận phần đã ghi", name);
    assert.notEqual(shown.sourceActionLabel.text, "Xác nhận thông tin cuộc họp", name);
    assert.equal(english(shown.sourceActionLabel), "Confirm recorded part", name);
  }
});

test("#277 A: an interrupted handoff still falls back to the legacy step reason without attention_reason", () => {
  const processing = handoff({ asr: true, diarization: false, notes: true }, { interrupted: true });
  delete processing.attention_reason;
  assert.equal(view(processing).sourceActionLabel.text, "Chép lời phần đã ghi");
});

test("#277 B: interrupted copy never promises transcription when a generation already exists", () => {
  const cases = [
    [{ asr: true, diarization: false, notes: true }, "Chỉ phần đã ghi được lưu. Đã có transcript; xác nhận để dùng transcript này mà không chép lời lại.", "Tạo notes từ transcript này"],
    [{ asr: true, diarization: true, notes: false }, "Chỉ phần đã ghi được lưu. Đã có transcript; xác nhận để dùng transcript này mà không chép lời lại.", "Xác nhận phần đã ghi"],
    [{ asr: false, diarization: false, notes: true }, "Chỉ phần đã ghi được lưu. ASR và Notes đang tắt; xác nhận để giữ phần đã ghi.", "Xác nhận phần đã ghi"],
  ];
  for (const [policy, message, label] of cases) {
    const shown = view(handoff(policy, { interrupted: true, source: WITH_GENERATION }));
    const name = recipeName(policy);
    assert.equal(shown.sourceActionLabel.text, label, name);
    assert.equal(shown.message.text, message, name);
    assert.doesNotMatch(shown.message.text, /Bấm Chép lời/, name);
    assert.ok(english(shown.message).length > 0 && !/[À-ỹ]/.test(english(shown.message)), name);
  }
  const fresh = view(handoff({ asr: true, diarization: false, notes: false }, { interrupted: true }));
  assert.equal(fresh.sourceActionLabel.text, "Chép lời phần đã ghi");
});

test("#277 B: adopting an existing generation with Notes off says processing completes without Notes", () => {
  for (const policy of [{ asr: true, diarization: false, notes: false }, { asr: false, diarization: false, notes: true }]) {
    const held = apiWorkflow({
      policy,
      state: "needs_attention",
      attentionReason: "source_confirmation_required",
      source: WITH_GENERATION,
      transcription: policy.asr ? apiStep("transcription", "needs_attention", "source_confirmation_required") : apiStep("transcription", "skipped", "skipped_asr_disabled"),
      notes: apiStep("notes", "skipped", policy.asr ? "skipped_notes_disabled" : "skipped_asr_disabled"),
    });
    const started = reduce(install(held).state, { type: "processing/use-source-clicked", requestId: "adopt-1" });
    const read = reduce(started.state, {
      type: "processing/action-state-loaded",
      meta: { meetingId: "meeting-1", requestId: "adopt-1", kind: "use_current_source" },
      response: { body: held },
    });
    assert.equal(posts(read).length, 1);
    const completed = apiWorkflow({
      policy,
      state: "succeeded",
      epoch: 2,
      source: WITH_GENERATION,
      transcription: policy.asr ? apiStep("transcription", "succeeded", null) : apiStep("transcription", "skipped", "skipped_asr_disabled"),
      notes: apiStep("notes", "skipped", policy.asr ? "skipped_notes_disabled" : "skipped_asr_disabled"),
    });
    const succeeded = reduce(read.state, {
      type: "processing/action-succeeded",
      meta: { meetingId: "meeting-1", requestId: "adopt-1", kind: "use_current_source" },
      response: { body: completed },
    });
    const notice = selectProcessing(succeeded.state).notice;
    assert.equal(notice.text, "Đã áp dụng nguồn transcript đang hiển thị. Notes đang tắt nên xử lý tự động hoàn tất mà không tạo notes.", recipeName(policy));
    assert.equal(english(notice), "The displayed transcript source was applied. Notes is off, so automatic processing completes without notes.");
  }
});

test("#277 C: a cutover Notes hold only prescribes Retry notes while that action is available", () => {
  const notes = apiStep("notes", "needs_attention", "canceled_by_operator", { source_snapshot_id: "snapshot-1", source_generation_id: "generation-1", source_version: 2, attempt_number: 1 });
  const transcription = apiStep("transcription", "succeeded", null, { attempt_number: 1 });
  const blocked = apiWorkflow({
    state: "needs_attention",
    attentionReason: "canceled_by_operator",
    blocked: "stage_policy_admission_disabled",
    source: WITH_GENERATION,
    transcription,
    notes,
  });
  assert.equal(blocked.actions.retry_notes, false);
  const shown = view(blocked);
  const reason = shown.steps.find((step) => step.kind === "notes").reason;
  assert.equal(shown.actions.retryNotes, false);
  assert.equal(shown.actions.cancel, true);
  assert.doesNotMatch(reason.text, /Chọn Thử lại notes/);
  assert.equal(reason.text, "Lần gửi Notes trước đã dừng. Khi máy chủ cho phép xử lý, cần xác nhận lại trước khi gửi Notes lần nữa.");
  assert.equal(english(reason), "The previous Notes request stopped. Once the server allows processing, confirm again before Notes is sent again.");

  const busy = apiWorkflow({ state: "needs_attention", attentionReason: "canceled_by_operator", source: WITH_GENERATION, transcription, notes, activeTask: true });
  assert.doesNotMatch(view(busy).steps.find((step) => step.kind === "notes").reason.text, /Chọn Thử lại notes/);

  const open = apiWorkflow({ state: "needs_attention", attentionReason: "canceled_by_operator", source: WITH_GENERATION, transcription, notes });
  const openView = view(open);
  assert.equal(openView.attention.message.text, "Lần tạo notes trước đã dừng. Chọn Thử lại notes để tạo lại từ transcript đã dùng cho lần xử lý này.");
  assert.equal(openView.steps.find((step) => step.kind === "notes").reason, null);
});

test("#277 D: every recipe names the real skip cause on each skipped row", () => {
  const expected = {
    asrOff: ["ASR đang tắt trong cài đặt xử lý tự động nên không chép lời.", "ASR is off in automatic processing settings, so no transcription runs."],
    notesDependency: ["Notes cần transcript từ ASR, nhưng ASR đang tắt trong cài đặt xử lý tự động.", "Notes needs a transcript from ASR, but ASR is off in automatic processing settings."],
    notesOff: ["Notes đang tắt trong cài đặt xử lý tự động.", "Notes is off in automatic processing settings."],
  };
  for (const policy of ALL_RECIPES) {
    for (const interrupted of [false, true]) {
      const shown = view(handoff(policy, { interrupted }));
      const name = `${recipeName(policy)}${interrupted ? "-interrupted" : ""}`;
      const [transcription, notes] = [shown.steps[0], shown.steps[1]];
      if (!policy.asr) {
        assert.equal(transcription.state, "skipped", name);
        assert.deepEqual([transcription.reason.text, english(transcription.reason)], expected.asrOff, name);
        assert.deepEqual([notes.reason.text, english(notes.reason)], expected.notesDependency, name);
      } else {
        assert.notEqual(transcription.state, "skipped", name);
        if (policy.notes) assert.notEqual(notes.state, "skipped", name);
        else assert.deepEqual([notes.reason.text, english(notes.reason)], expected.notesOff, name);
      }
    }
  }
});

function clickAndRead(processing, read, { type, kind, requestId = `${kind}-1` }) {
  const started = reduce(install(processing).state, { type, requestId });
  assert.equal(started.state.action.kind, kind);
  return reduce(started.state, {
    type: "processing/action-state-loaded",
    meta: { meetingId: "meeting-1", requestId, kind },
    response: { body: read },
  });
}

const REVOKED_TEXT = "Trạng thái xử lý tự động đã thay đổi nên thao tác này không còn khả dụng; chưa gửi yêu cầu. Hãy xem trạng thái mới.";

test("#277 E: a preflight read that revokes the clicked action installs it and sends nothing", () => {
  const notes = apiStep("notes", "needs_attention", "canceled_by_operator", { source_snapshot_id: "snapshot-1", recipe_version: 2 });
  const transcription = apiStep("transcription", "succeeded", null);
  const displayed = apiWorkflow({ state: "needs_attention", attentionReason: "canceled_by_operator", source: WITH_GENERATION, transcription, notes });
  const gateClosed = apiWorkflow({ state: "needs_attention", attentionReason: "canceled_by_operator", blocked: "stage_policy_admission_disabled", source: WITH_GENERATION, transcription, notes });
  const staleTrue = { ...gateClosed, actions: { ...gateClosed.actions, retry_notes: true, apply_current_settings: true, use_current_source: true } };
  const canceled = apiWorkflow({ state: "canceled", epoch: 2, source: WITH_GENERATION, transcription, notes: { ...notes, state: "canceled" } });
  const kinds = [
    ["processing/retry-notes-clicked", "retry_notes"],
    ["processing/apply-settings-clicked", "apply_current_settings"],
    ["processing/use-source-clicked", "use_current_source"],
  ];
  for (const [type, kind] of kinds) {
    for (const [label, read] of [["gate closed", gateClosed], ["stale true with block", staleTrue], ["canceled", canceled]]) {
      const result = clickAndRead(displayed, read, { type, kind });
      const name = `${kind}: ${label}`;
      assert.equal(result.effects.some((effect) => effect.type === "fetch"), false, name);
      assert.equal(result.state.action, null, name);
      assert.equal(result.state.workflow.state, read.state, name);
      assert.equal(result.state.workflow.action_blocked_reason, read.action_blocked_reason, name);
      assert.equal(result.state.error.code, "action_unavailable", name);
      assert.equal(result.state.error.text.text, REVOKED_TEXT, name);
      const shown = selectProcessing(result.state);
      assert.equal(shown.busy, false, name);
      assert.equal(shown.actions.retryNotes || shown.actions.applySettings || shown.actions.useSource, false, name);
    }
  }
  assert.equal(english({ text: REVOKED_TEXT }), "Automatic processing changed and this action is no longer available; no request was sent. Review the updated status.");
});

test("#277 F: use source posts only the source displayed at click; a changed read requires a new click", () => {
  const held = (source, epoch = 1) => apiWorkflow({
    state: "needs_attention",
    epoch,
    attentionReason: "interrupted_recording",
    source,
    transcription: apiStep("transcription", "needs_attention", "interrupted_recording"),
    notes: apiStep("notes", "needs_attention", "interrupted_recording"),
  });
  const displayed = held({ generation_id: "generation-1", source_version: 2, metadata_version: 1, notes_source_version: 1 });
  const changedReads = [
    held({ generation_id: "generation-1", source_version: 3, metadata_version: 1, notes_source_version: 2 }),
    held({ generation_id: "generation-2", source_version: 2, metadata_version: 1, notes_source_version: 1 }),
    held({ generation_id: "generation-1", source_version: 2, metadata_version: 2, notes_source_version: 1 }),
    held({ generation_id: null, source_version: null, metadata_version: 1, notes_source_version: 1 }),
  ];
  for (const read of changedReads) {
    const result = clickAndRead(displayed, read, { type: "processing/use-source-clicked", kind: "use_current_source" });
    assert.equal(posts(result).length, 0, JSON.stringify(read.current_source));
    assert.equal(result.state.action, null);
    assert.deepEqual(result.state.workflow.current_source, read.current_source);
    assert.equal(result.state.error.code, "source_changed_after_click");
    assert.equal(result.state.error.text.text, "Nguồn đang hiển thị đã thay đổi sau khi bạn bấm nên chưa gửi yêu cầu. Hãy xem nguồn mới rồi bấm lại.");
    assert.equal(english(result.state.error.text), "The displayed source changed after you clicked, so no request was sent. Review the new source, then click again.");
    assert.equal(selectProcessing(result.state).actions.useSource, true);

    const again = reduce(result.state, { type: "processing/use-source-clicked", requestId: "use-again" });
    const confirmed = reduce(again.state, {
      type: "processing/action-state-loaded",
      meta: { meetingId: "meeting-1", requestId: "use-again", kind: "use_current_source" },
      response: { body: { ...read, epoch: 3, execution_epoch: 3 } },
    });
    const [post] = posts(confirmed);
    assert.deepEqual(JSON.parse(post.init.body), {
      expected_pipeline_epoch: 3,
      expected_generation_id: read.current_source.generation_id,
      expected_source_version: read.current_source.source_version,
      expected_metadata_version: read.current_source.metadata_version,
      expected_notes_source_version: read.current_source.notes_source_version,
    });
  }
});

test("#277 F: retry notes posts only the snapshot and recipe displayed at click", () => {
  const retryable = (snapshot, recipe) => apiWorkflow({
    state: "needs_attention",
    attentionReason: "canceled_by_operator",
    source: WITH_GENERATION,
    transcription: apiStep("transcription", "succeeded", null),
    notes: apiStep("notes", "needs_attention", "canceled_by_operator", { source_snapshot_id: snapshot, recipe_version: recipe }),
  });
  for (const read of [retryable("snapshot-2", 2), retryable("snapshot-1", 3)]) {
    const result = clickAndRead(retryable("snapshot-1", 2), read, { type: "processing/retry-notes-clicked", kind: "retry_notes" });
    assert.equal(posts(result).length, 0);
    assert.equal(result.state.action, null);
    assert.equal(result.state.workflow.steps.find((step) => step.kind === "notes").source_snapshot_id, read.steps[0].source_snapshot_id);
    assert.equal(result.state.error.code, "source_changed_after_click");
    assert.equal(result.state.error.text.text, "Nguồn notes hoặc phiên bản cài đặt đã thay đổi sau khi bạn bấm nên chưa gửi yêu cầu. Hãy xem trạng thái mới rồi bấm lại.");
    assert.equal(english(result.state.error.text), "The notes source or settings revision changed after you clicked, so no request was sent. Review the updated status, then click again.");
  }
  const same = clickAndRead(retryable("snapshot-1", 2), { ...retryable("snapshot-1", 2), epoch: 4, execution_epoch: 4 }, { type: "processing/retry-notes-clicked", kind: "retry_notes" });
  assert.deepEqual(JSON.parse(posts(same)[0].init.body), {
    request_id: "retry_notes-1",
    expected_pipeline_epoch: 4,
    source_snapshot_id: "snapshot-1",
    confirmed_recipe_version: 2,
  });
});

test("selectProcessing keeps autoOpen=false in every state and derives 3-layer attention, summary, and settingsDiff", () => {
  const succeeded = apiWorkflow({
    state: "succeeded",
    source: WITH_GENERATION,
    transcription: apiStep("transcription", "succeeded", null),
    notes: apiStep("notes", "succeeded", null, { source_snapshot_id: "snapshot-1", recipe_version: 2 }),
  });

  const quiet = selectProcessing({ ...initialState, meetingId: "meeting-1", visible: true, workflow: succeeded });
  assert.equal(quiet.visible, true);
  assert.equal(quiet.autoOpen, false);
  assert.equal(quiet.attention, null);
  assert.equal(quiet.summary.text.text, "Hoàn tất");

  const withError = selectProcessing({
    ...initialState,
    meetingId: "meeting-1",
    visible: true,
    workflow: succeeded,
    error: { code: "network_error", text: { text: "err" } },
  });
  assert.equal(withError.autoOpen, false);
  assert.equal(withError.attention.tone, "danger");

  const withNotice = selectProcessing({
    ...initialState,
    meetingId: "meeting-1",
    visible: true,
    workflow: succeeded,
    notice: { text: "done" },
  });
  assert.equal(withNotice.autoOpen, false);

  const withAction = selectProcessing({
    ...initialState,
    meetingId: "meeting-1",
    visible: true,
    workflow: succeeded,
    action: { kind: "retry_notes", requestId: "retry_notes-1", phase: "reading" },
  });
  assert.equal(withAction.autoOpen, false);

  const withSkipped = selectProcessing({
    ...initialState,
    meetingId: "meeting-1",
    visible: true,
    workflow: apiWorkflow({
      state: "succeeded",
      source: WITH_GENERATION,
      transcription: apiStep("transcription", "succeeded", null),
      notes: apiStep("notes", "skipped", "skipped_notes_disabled"),
    }),
  });
  assert.equal(withSkipped.autoOpen, false);
  assert.equal(withSkipped.summary.text.text, "Hoàn tất · có bước đã bỏ qua");

  for (const state of ["waiting", "running", "needs_attention", "canceled"]) {
    const activeView = selectProcessing({
      ...initialState,
      meetingId: "meeting-1",
      visible: true,
      workflow: apiWorkflow({
        state,
        source: WITH_GENERATION,
        transcription: apiStep("transcription", state === "running" ? "succeeded" : "waiting", null),
        notes: apiStep("notes", state === "running" ? "running" : "waiting", null),
      }),
    });
    assert.equal(activeView.autoOpen, false, `expected autoOpen=false for ${state}`);
    if (state === "running") {
      assert.equal(activeView.message.text, "Đang tạo notes.");
      assert.equal(activeView.summary.text.text, "Đang tạo notes");
    }
  }

  // applySettings stays hidden when current preferences match pinned recipe, and appears with diff when changed.
  const interrupted = handoff({ asr: true, diarization: false, notes: true }, { interrupted: true });
  let diffState = reduce(initialState, {
    type: "history/meeting-loaded",
    meta: { loadId: 1 },
    response: { body: { id: "meeting-1", processing: interrupted, recording: { duration_seconds: 125 } } },
  }).state;
  assert.equal(selectProcessing(diffState).actions.applySettings, false);
  const diffEnglish = english(selectProcessing(diffState).attention.message);
  assert.match(diffEnglish, /Only the recorded part \(2 min\) was saved/);

  diffState = reduce(diffState, {
    type: "processing/current-preferences-loaded",
    meta: { meetingId: "meeting-1", loadId: 1, requestId: diffState.preferencesRequestId },
    response: {
      body: {
        version: 2,
        asr: { choice: "large-v3", language: "en" },
        notes: { provider: "chatgpt", model: "gpt-5", reasoning_effort: "high", output_language: "en" },
      },
    },
  }).state;
  const diffView = selectProcessing(diffState);
  assert.equal(diffView.actions.applySettings, true);
  assert.equal(diffView.attention.secondaryAction.kind, "apply_current_settings");
  assert.equal(diffView.attention.secondaryAction.label.text, "Dùng cài đặt mới nhất");
  assert.ok(diffView.attention.diffLine);
  const diffLineEn = english(diffView.attention.diffLine);
  assert.doesNotMatch(diffLineEn, /\[object Object\]|[À-ỹ]/);
  assert.match(diffLineEn, /Settings changed after recording: ASR model: Automatic → large-v3/);

  assert.equal(selectProcessing(initialState).autoOpen, false);
});

test("waiting Notes step with account_changed or recipe_changed derives confirmation callout and Cần xác nhận chip", () => {
  for (const reason of ["account_changed", "recipe_changed"]) {
    const waitingNotes = workflow({
      state: "waiting",
      attention_reason: null,
      steps: [
        { kind: "transcription", state: "succeeded", waiting_reason: null },
        { kind: "notes", state: "waiting", waiting_reason: reason, recipe_version: 1 },
      ],
      actions: { cancel: true, retry_notes: false, apply_current_settings: true, use_current_source: false },
    });
    const state = reduce(initialState, {
      type: "history/meeting-loaded",
      meta: { loadId: 1 },
      response: { body: { id: "meeting-1", processing: waitingNotes } },
    }).state;
    const view = selectProcessing(state);
    assert.equal(view.attention?.kind, "confirmation", `expected confirmation callout for ${reason}`);
    assert.equal(view.attention?.reason, reason);
    assert.equal(view.attention?.primaryAction?.kind, "apply_current_settings");
    assert.equal(view.steps[1].value.text, "Cần xác nhận");
    assert.equal(view.summary.text.text, "Cần xác nhận");
  }
});

test("canceled_by_operator callout and retry_notes notice state the frozen snapshot, not current transcript", () => {
  const held = apiWorkflow({
    state: "needs_attention",
    attentionReason: "canceled_by_operator",
    source: WITH_GENERATION,
    transcription: apiStep("transcription", "succeeded", null),
    notes: apiStep("notes", "needs_attention", "canceled_by_operator", {
      source_snapshot_id: "snapshot-1",
      recipe_version: 2,
    }),
  });
  const loaded = reduce(initialState, {
    type: "history/meeting-loaded",
    meta: { loadId: 1 },
    response: { body: { id: "meeting-1", processing: held } },
  }).state;
  const view = selectProcessing(loaded);
  assert.equal(view.attention?.reason, "canceled_by_operator");
  assert.doesNotMatch(view.attention.message.text, /transcript hiện tại/i);
  assert.match(view.attention.message.text, /transcript đã dùng cho lần xử lý này/);
  const messageEn = english(view.attention.message);
  assert.doesNotMatch(messageEn, /current transcript/i);
  assert.match(messageEn, /transcript used for this processing run/);

  const clicked = reduce(loaded, { type: "processing/retry-notes-clicked", requestId: "retry-1" }).state;
  const read = reduce(clicked, {
    type: "processing/action-state-loaded",
    meta: { meetingId: "meeting-1", requestId: "retry-1", kind: "retry_notes" },
    response: { body: held },
  }).state;
  const succeeded = reduce(read, {
    type: "processing/action-succeeded",
    meta: { meetingId: "meeting-1", requestId: "retry-1", kind: "retry_notes" },
    response: { body: { ...held, state: "running", attention_reason: null } },
  }).state;
  const afterView = selectProcessing(succeeded);
  assert.doesNotMatch(afterView.notice.text, /transcript hiện tại/i);
  assert.match(afterView.notice.text, /transcript đã dùng cho lần xử lý này/);
  const noticeEn = english(afterView.notice);
  assert.doesNotMatch(noticeEn, /current transcript/i);
  assert.match(noticeEn, /transcript used for this processing run/);
});
