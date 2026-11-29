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
    response: { body: workflow({ state: "needs_attention", epoch: 9 }) },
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
  assert.equal(view.message.text, "Bản ghi bị gián đoạn nên chưa tự xử lý. Bấm Chép lời phần đã ghi để bắt đầu chép lời và tạo notes.");
  assert.equal(view.steps[0].state, "problem");
  assert.match(view.steps[0].reason.text, /gián đoạn/);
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
  assert.equal(view.message.text, "Workflow đang chờ worker, model hoặc provider đã chọn.");
  assert.doesNotMatch(view.message.text, /xác nhận/i);
  assert.equal(view.sourceActionLabel, null);
  assert.doesNotMatch(view.source.text, /Xác nhận|Chép lời/);
});

const stageHoldEnglish = {
  stage_policy_admission_disabled: "The server has not enabled automatic processing. Check the configuration and reload the status; the app will not retry automatically.",
  unknown_stage_policy: "The server could not identify the processing configuration, so the workflow is being held. Check the configuration, then reload the status.",
  unknown_stage_policy_format: "The processing configuration format is unsupported, so the workflow is being held. Update the configuration, then reload the status.",
  unknown_stage_policy_gate: "The server could not verify permission to run automatically, so the workflow is being held. Check the configuration, then reload the status.",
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
    assert.equal(view.steps[0].reason.text, view.message.text, reason);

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
  assert.equal(fallback.message.text, "Máy chủ chưa cho phép tự động xử lý. Kiểm tra cấu hình rồi tải lại trạng thái; ứng dụng không tự thử lại.");
  assert.equal(
    translator.t(fallback.message.text, fallback.message.params),
    "The server has not enabled automatic processing. Check the configuration and reload the status; the app will not retry automatically.",
  );

  const rootReason = heldWorkflow("unknown_stage_policy_gate", {
    steps: heldWorkflow("stage_policy_admission_disabled").steps,
  });
  const root = selectProcessing(reduce(initialState, {
    type: "history/meeting-loaded",
    meta: { loadId: 1 },
    response: { body: { id: "meeting-1", processing: rootReason } },
  }).state);
  assert.equal(root.message.text, "Máy chủ chưa xác minh được quyền chạy tự động nên workflow đang được giữ lại. Kiểm tra cấu hình rồi tải lại trạng thái.");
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
      "Máy chủ đã tạm dừng chép lời tự động mà không tách người nói theo biện pháp an toàn khi rollback. Người vận hành cần gỡ biện pháp an toàn rồi tải lại trạng thái.",
      variant,
    );
    assert.equal(
      translator.t(view.message.text, view.message.params),
      "The server paused automatic transcription without speaker diarization under a rollback safeguard. An operator must lift the safeguard, then reload the status.",
      variant,
    );
    assert.equal(view.actions.retryNotes, true, variant);
    assert.equal(view.actions.applySettings, true, variant);
    assert.equal(view.actions.useSource, true, variant);
    assert.equal(view.sourceActionLabel.text, "Dùng nguồn đang hiển thị", variant);
    for (const type of [
      "processing/retry-notes-clicked",
      "processing/apply-settings-clicked",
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
  assert.equal(view.actions.applySettings, true);
  assert.equal(view.actions.useSource, true);
  assert.equal(view.message.text, "Workflow cần một xác nhận trước khi tiếp tục.");
  assert.equal(view.steps[0].reason.text, "Workflow cần bạn kiểm tra.");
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
    response: { body: { id: "meeting-1", processing: workflow({ state: "needs_attention", steps: [workflow().steps[0], notes] }) } },
  });
  const view = selectProcessing(result.state);
  const reason = view.steps.find((step) => step.kind === "notes").reason;
  assert.equal(reason.text, "Chọn Thử lại notes trước khi gửi yêu cầu mới.");
  const english = englishTranslator();
  assert.equal(english.t(reason.text, reason.params), "Choose Retry notes before sending a new request.");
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
