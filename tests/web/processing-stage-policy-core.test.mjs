import assert from "node:assert/strict";
import test from "node:test";

import {
  initialState,
  reduce,
  selectStagePolicy,
  STAGE_POLICY_ENABLE_COMMAND,
} from "../../src/asr_studio/web/processing-stage-policy-core.js";

const policyResponse = (overrides = {}) => ({
  contract_version: 1,
  format_version: 1,
  preference_version: 7,
  policy: { asr: true, diarization: false, notes: true },
  admission: { state: "enabled", format_version: 1, reason: null },
  updated_at: "2026-11-27 09:10:11",
  ...overrides,
});

function loadState(response = policyResponse()) {
  let result = reduce(initialState, { type: "provider/dialog-opened" });
  const request = result.state.request;
  result = reduce(result.state, {
    type: "provider/processing-stage-policy-loaded",
    meta: { request },
    response: { body: response },
  });
  return result.state;
}

test("opening Settings reads the stage policy through its own effect", () => {
  const result = reduce(initialState, { type: "provider/dialog-opened" });
  assert.equal(result.state.status, "loading");
  assert.equal(result.state.open, true);
  assert.equal(result.effects.length, 1);
  assert.deepEqual(result.effects[0], {
    type: "fetch",
    key: "provider/processing-stage-policy",
    url: "/api/processing-stage-policy/v1",
    init: {
      method: "GET",
      headers: { Accept: "application/json" },
      credentials: "same-origin",
      cache: "no-store",
    },
    ok: "provider/processing-stage-policy-loaded",
    error: "provider/processing-stage-policy-failed",
    meta: { request: 1, reconcile: false },
  });
});

test("a disabled admission preserves all stored booleans and exposes effective skips", () => {
  const state = loadState(policyResponse({
    policy: { asr: false, diarization: true, notes: true },
    admission: { state: "disabled", format_version: 1, reason: "execution_not_ready" },
  }));
  const view = selectStagePolicy(state);
  assert.equal(state.status, "paused");
  assert.deepEqual(state.draft, { asr: false, diarization: true, notes: true });
  assert.deepEqual(view.effective, { asr: false, diarization: false, notes: false });
  assert.deepEqual(view.controls, { asr: false, diarization: true, notes: true });
  assert.equal(view.admission.reason, "execution_not_ready");
});

test("draining admission is a known fenced state, not a malformed legacy response", () => {
  const state = loadState(policyResponse({
    admission: { state: "draining", format_version: 1, reason: "draining" },
  }));
  assert.equal(state.status, "paused");
  assert.equal(selectStagePolicy(state).admission.state, "draining");
});

test("future policy versions fail closed as unsupported", () => {
  let state = reduce(initialState, { type: "provider/dialog-opened" });
  state = reduce(state.state, {
    type: "provider/processing-stage-policy-loaded",
    meta: { request: state.state.request },
    response: { body: policyResponse({ contract_version: 2 }) },
  }).state;
  assert.equal(state.status, "unsupported");
  assert.equal(state.saved, null);

  state = reduce(initialState, { type: "provider/dialog-opened" });
  state = reduce(state.state, {
    type: "provider/processing-stage-policy-loaded",
    meta: { request: state.state.request },
    response: { body: policyResponse({ format_version: 2 }) },
  }).state;
  assert.equal(state.status, "unsupported");
  assert.equal(state.saved, null);
});

test("saving sends only the strict stage-policy body and keeps a dependent draft value", () => {
  let state = loadState(policyResponse({ policy: { asr: false, diarization: true, notes: false } }));
  state = reduce(state, { type: "provider/processing-stage-policy-edited", field: "notes", value: true }).state;
  const result = reduce(state, { type: "provider/processing-stage-policy-save-requested" });
  assert.equal(result.state.status, "saving");
  assert.deepEqual(result.effects[0].init.body && JSON.parse(result.effects[0].init.body), {
    expected_preference_version: 7,
    format_version: 1,
    asr: false,
    diarization: true,
    notes: true,
  });
  assert.equal(Object.keys(JSON.parse(result.effects[0].init.body)).length, 5);
});

test("a stale response cannot replace a newer stage-policy request", () => {
  const opened = reduce(initialState, { type: "provider/dialog-opened" });
  const reopened = reduce(opened.state, { type: "provider/processing-stage-policy-reload-requested" });
  const stale = reduce(reopened.state, {
    type: "provider/processing-stage-policy-loaded",
    meta: { request: opened.state.request },
    response: { body: policyResponse({ preference_version: 99 }) },
  });
  assert.equal(stale.state.status, "loading");
  assert.equal(stale.state.saved, null);
});

test("a conflict preserves the draft and requires an explicit reload", () => {
  let state = loadState();
  state = reduce(state, { type: "provider/processing-stage-policy-edited", field: "diarization", value: true }).state;
  const saving = reduce(state, { type: "provider/processing-stage-policy-save-requested" });
  const conflict = reduce(saving.state, {
    type: "provider/processing-stage-policy-save-failed",
    meta: { mutation: saving.state.mutation },
    error: { status: 409, message: "HTTP 409" },
  });
  assert.equal(conflict.state.status, "conflict");
  assert.equal(conflict.state.draft.diarization, true);
  assert.equal(selectStagePolicy(conflict.state).canSave, false);
});

test("an opaque server error never becomes a saved success", () => {
  let state = loadState();
  state = reduce(state, { type: "provider/processing-stage-policy-edited", field: "notes", value: false }).state;
  const saving = reduce(state, { type: "provider/processing-stage-policy-save-requested" });
  const failed = reduce(saving.state, {
    type: "provider/processing-stage-policy-save-failed",
    meta: { mutation: saving.state.mutation },
    error: { status: 502, message: "HTTP 502" },
  });
  assert.equal(failed.state.status, "error");
  assert.equal(failed.state.notice, null);
  assert.equal(failed.state.draft.notes, false);
});

test("another form's version refresh reads stage truth and preserves only touched draft fields", () => {
  let state = reduce(loadState(), { type: "provider/processing-stage-policy-edited", field: "asr", value: false }).state;
  let result = reduce(state, { type: "provider/processing-preferences-saved", response: { body: { version: 8 } } });
  assert.equal(result.state.status, "loading");
  assert.equal(result.state.saved.preferenceVersion, 7);
  assert.equal(result.effects[0].url, "/api/processing-stage-policy/v1");
  assert.equal(result.effects[0].meta.reconcile, true);
  result = reduce(result.state, { type: "provider/processing-stage-policy-loaded", meta: result.effects[0].meta,
    response: { body: policyResponse({ preference_version: 8, policy: { asr: true, diarization: true, notes: true } }) } });
  assert.deepEqual(result.state.draft, { asr: false, diarization: true, notes: true });
  result = reduce(result.state, { type: "provider/processing-stage-policy-save-requested" });
  assert.equal(JSON.parse(result.effects[0].init.body).expected_preference_version, 8);
  assert.equal(JSON.parse(result.effects[0].init.body).diarization, true);
});

test("a workflow response during a stage read queues one newer read without retrying a write", () => {
  let result = reduce(initialState, { type: "provider/dialog-opened" });
  const first = result.effects[0].meta;
  result = reduce(result.state, { type: "provider/processing-preferences-loaded", response: { body: { version: 9 } } });
  assert.deepEqual(result.effects, []);
  result = reduce(result.state, { type: "provider/processing-preferences-loaded", response: { body: { version: 8 } } });
  assert.equal(result.state.refreshVersion, 9);
  result = reduce(result.state, { type: "provider/processing-stage-policy-loaded", meta: first,
    response: { body: policyResponse({ preference_version: 8 }) } });
  assert.equal(result.effects.length, 1);
  assert.equal(result.effects[0].init.method, "GET");
  assert.equal(result.state.refreshVersion, 0);
  result = reduce(result.state, { type: "provider/processing-stage-policy-loaded", meta: result.effects[0].meta,
    response: { body: policyResponse({ preference_version: 9 }) } });
  assert.equal(result.state.saved.preferenceVersion, 9);
  assert.deepEqual(result.effects, []);
});

test("a workflow save during a stage mutation is reconciled only after the mutation settles", () => {
  let state = reduce(loadState(), { type: "provider/processing-stage-policy-edited", field: "asr", value: false }).state;
  let result = reduce(state, { type: "provider/processing-stage-policy-save-requested" });
  const mutation = result.effects[0].meta;
  result = reduce(result.state, { type: "provider/processing-preferences-saved", response: { body: { version: 9 } } });
  assert.equal(result.state.status, "saving");
  assert.deepEqual(result.effects, []);
  result = reduce(result.state, { type: "provider/processing-stage-policy-saved", meta: mutation,
    response: { body: policyResponse({ preference_version: 8, policy: { asr: false, diarization: false, notes: true } }) } });
  assert.deepEqual(result.effects.map(effect => effect.type), ["call", "fetch"]);
  assert.equal(result.effects[1].init.method, "GET");
  assert.equal(result.effects[1].meta.reconcile, true);
});

test("other form observations cannot clear a real conflict or trigger automatic resubmission", () => {
  let state = reduce(loadState(), { type: "provider/processing-stage-policy-edited", field: "asr", value: false }).state;
  let result = reduce(state, { type: "provider/processing-stage-policy-save-requested" });
  result = reduce(result.state, { type: "provider/processing-stage-policy-save-failed", meta: result.effects[0].meta,
    error: { status: 409 } });
  const error = result.state.error;
  result = reduce(result.state, { type: "provider/processing-preferences-loaded", response: { body: { version: 8 } } });
  assert.equal(result.state.status, "conflict");
  assert.equal(result.state.error, error);
  assert.equal(result.state.draft.asr, false);
  assert.deepEqual(result.effects, []);
  result = reduce(result.state, { type: "provider/processing-stage-policy-reload-requested" });
  assert.equal(result.effects[0].init.method, "GET");
  assert.equal(result.effects[0].meta.reconcile, true);
});

test("only a validated stage save notifies the other Settings form", () => {
  let state = reduce(loadState(), { type: "provider/processing-stage-policy-edited", field: "asr", value: false }).state;
  const saving = reduce(state, { type: "provider/processing-stage-policy-save-requested" });
  const meta = saving.effects[0].meta;
  const invalid = reduce(saving.state, { type: "provider/processing-stage-policy-saved", meta,
    response: { body: policyResponse({ preference_version: 9 }) } });
  assert.deepEqual(invalid.effects, []);
  const valid = reduce(saving.state, { type: "provider/processing-stage-policy-saved", meta,
    response: { body: policyResponse({ preference_version: 8, policy: { asr: false, diarization: false, notes: true } }) } });
  assert.deepEqual(valid.effects, [{ type: "call", key: "provider/processing-stage-policy-changed",
    name: "processing.stage-policy-changed", args: [] }]);
  const stale = reduce(valid.state, { type: "provider/processing-preferences-loaded", response: { body: { version: 7 } } });
  assert.equal(stale.state, valid.state);
  assert.deepEqual(stale.effects, []);
});

// Section-entry revalidation. An operator gate command changes admission
// without bumping the shared preference version, so entering Automatic
// processing must read server truth even when the version is unchanged.
const enterProcessing = (state, previousSection = "ai") => reduce(state, {
  type: "provider/settings-section-selected", section: "processing", previousSection,
});

for (const [from, to, settled] of [["enabled", "disabled", "paused"], ["disabled", "enabled", "ready"]]) {
  test(`entering Automatic processing revalidates admission ${from} -> ${to} at an unchanged version and keeps dirty edits`, () => {
    let state = loadState(policyResponse({ admission: { state: from, format_version: 1, reason: from === "disabled" ? "operator_disabled" : null } }));
    state = reduce(state, { type: "provider/processing-stage-policy-edited", field: "notes", value: false }).state;
    const before = selectStagePolicy(state);
    const entered = enterProcessing(state);
    assert.equal(entered.effects.length, 1);
    assert.equal(entered.effects[0].init.method, "GET");
    assert.equal(entered.effects[0].url, "/api/processing-stage-policy/v1");
    assert.equal(entered.effects[0].meta.request, state.request + 1);
    // A background read: the controls stay usable and keep the focused field.
    assert.equal(entered.state.status, state.status);
    assert.deepEqual(selectStagePolicy(entered.state).controls, before.controls);
    assert.equal(selectStagePolicy(entered.state).loading, false);
    // The user may keep editing while the read is in flight.
    const edited = reduce(entered.state, { type: "provider/processing-stage-policy-edited", field: "diarization", value: true }).state;
    const reply = reduce(edited, {
      type: "provider/processing-stage-policy-loaded",
      meta: entered.effects[0].meta,
      response: { body: policyResponse({ admission: { state: to, format_version: 1, reason: to === "disabled" ? "operator_disabled" : null } }) },
    });
    assert.deepEqual(reply.effects, []);
    assert.equal(reply.state.status, settled);
    assert.equal(reply.state.saved.admission.state, to);
    assert.equal(reply.state.saved.preferenceVersion, 7);
    assert.deepEqual(reply.state.draft, { asr: true, diarization: true, notes: false });
    assert.equal(selectStagePolicy(reply.state).canSave, true);
  });
}

test("section-entry revalidation adopts a newer server baseline and merges only touched fields", () => {
  let state = reduce(loadState(), { type: "provider/processing-stage-policy-edited", field: "asr", value: false }).state;
  const entered = enterProcessing(state);
  const reply = reduce(entered.state, {
    type: "provider/processing-stage-policy-loaded",
    meta: entered.effects[0].meta,
    response: { body: policyResponse({ preference_version: 8, policy: { asr: true, diarization: true, notes: true } }) },
  });
  assert.equal(reply.state.saved.preferenceVersion, 8);
  assert.deepEqual(reply.state.draft, { asr: false, diarization: true, notes: true });
});

test("section-entry revalidation ignores navigation that does not enter the section", () => {
  const state = loadState();
  for (const action of [
    { type: "provider/settings-section-selected", section: "processing", previousSection: "processing" },
    { type: "provider/settings-section-selected", section: "asr", previousSection: "processing" },
  ]) {
    const result = reduce(state, action);
    assert.equal(result.state, state);
    assert.deepEqual(result.effects, []);
  }
  const closed = enterProcessing(initialState);
  assert.equal(closed.state, initialState);
  assert.deepEqual(closed.effects, []);
});

test("a stale section-entry reply cannot overwrite a newer read or a reopened dialog", () => {
  const state = loadState();
  const first = enterProcessing(state);
  const second = enterProcessing(reduce(first.state, { type: "provider/settings-section-selected", section: "asr", previousSection: "processing" }).state, "asr");
  assert.notEqual(second.effects[0].meta.request, first.effects[0].meta.request);
  const stale = reduce(second.state, {
    type: "provider/processing-stage-policy-loaded",
    meta: first.effects[0].meta,
    response: { body: policyResponse({ admission: { state: "disabled", format_version: 1, reason: "old" } }) },
  });
  assert.equal(stale.state, second.state);
  const closed = reduce(second.state, { type: "provider/dialog-closed" }).state;
  const late = reduce(closed, {
    type: "provider/processing-stage-policy-loaded",
    meta: second.effects[0].meta,
    response: { body: policyResponse() },
  });
  assert.equal(late.state, closed);
});

test("section entry during the open read supersedes it with a fresh GET", () => {
  const opened = reduce(initialState, { type: "provider/dialog-opened" });
  const entered = enterProcessing(opened.state);
  assert.equal(entered.effects.length, 1);
  assert.equal(entered.effects[0].init.method, "GET");
  assert.equal(entered.state.status, "loading");
  const stale = reduce(entered.state, {
    type: "provider/processing-stage-policy-loaded",
    meta: opened.effects[0].meta,
    response: { body: policyResponse({ admission: { state: "disabled", format_version: 1, reason: "old" } }) },
  });
  assert.equal(stale.state, entered.state);
  const fresh = reduce(entered.state, {
    type: "provider/processing-stage-policy-loaded",
    meta: entered.effects[0].meta,
    response: { body: policyResponse() },
  });
  assert.equal(fresh.state.status, "ready");
  assert.deepEqual(fresh.state.draft, { asr: true, diarization: false, notes: true });
});

test("section entry never clobbers an in-flight PUT; a later save cancels the background read", () => {
  let state = reduce(loadState(), { type: "provider/processing-stage-policy-edited", field: "asr", value: false }).state;
  const saving = reduce(state, { type: "provider/processing-stage-policy-save-requested" });
  const during = enterProcessing(saving.state);
  assert.equal(during.state, saving.state);
  assert.deepEqual(during.effects, []);

  // Revalidation first, then Save: the save owns the slice and the read reply is stale.
  const entered = enterProcessing(state);
  const saved = reduce(entered.state, { type: "provider/processing-stage-policy-save-requested" });
  assert.equal(saved.state.status, "saving");
  assert.deepEqual(saved.effects.map((effect) => effect.type), ["cancel", "fetch"]);
  assert.equal(saved.effects[1].init.method, "PUT");
  const late = reduce(saved.state, {
    type: "provider/processing-stage-policy-loaded",
    meta: entered.effects[0].meta,
    response: { body: policyResponse({ admission: { state: "disabled", format_version: 1, reason: "late" } }) },
  });
  assert.equal(late.state, saved.state);
});

test("a failed section-entry read reports unverified switches and keeps the draft", () => {
  let state = reduce(loadState(), { type: "provider/processing-stage-policy-edited", field: "notes", value: false }).state;
  const entered = enterProcessing(state);
  const failed = reduce(entered.state, {
    type: "provider/processing-stage-policy-failed",
    meta: entered.effects[0].meta,
    error: { status: 0, message: "offline" },
  });
  assert.equal(failed.state.status, "error");
  assert.equal(failed.state.error.code, "network_error");
  assert.equal(failed.state.draft.notes, false);
});

test("section entry does not auto-clear a conflict; Reload stays explicit", () => {
  let state = reduce(loadState(), { type: "provider/processing-stage-policy-edited", field: "asr", value: false }).state;
  const saving = reduce(state, { type: "provider/processing-stage-policy-save-requested" });
  const conflict = reduce(saving.state, { type: "provider/processing-stage-policy-save-failed",
    meta: saving.effects[0].meta, error: { status: 409 } }).state;
  const entered = enterProcessing(conflict);
  assert.equal(entered.state, conflict);
  assert.deepEqual(entered.effects, []);
});

test("a background revalidation keeps the acknowledged save notice", () => {
  let state = reduce(loadState(), { type: "provider/processing-stage-policy-edited", field: "asr", value: false }).state;
  const saving = reduce(state, { type: "provider/processing-stage-policy-save-requested" });
  state = reduce(saving.state, { type: "provider/processing-stage-policy-saved", meta: saving.effects[0].meta,
    response: { body: policyResponse({ preference_version: 8, policy: { asr: false, diarization: false, notes: true } }) } }).state;
  const notice = state.notice;
  assert.ok(notice);
  const entered = enterProcessing(state, "asr");
  const reply = reduce(entered.state, { type: "provider/processing-stage-policy-loaded", meta: entered.effects[0].meta,
    response: { body: policyResponse({ preference_version: 8, policy: { asr: false, diarization: false, notes: true },
      admission: { state: "disabled", format_version: 1, reason: "operator_disabled" } }) } });
  assert.equal(reply.state.notice, notice);
  assert.equal(reply.state.status, "paused");
});

test("selectStagePolicy exposes gate state, reason, CLI command, and copy action", () => {
  const state = loadState();
  const enabled = selectStagePolicy(state);
  assert.equal(enabled.gate.enabled, true);
  assert.equal(enabled.gate.label.text, "Bật");
  assert.equal(enabled.gate.command, STAGE_POLICY_ENABLE_COMMAND);

  const disabled = selectStagePolicy(loadState(policyResponse({
    admission: { state: "disabled", format_version: 1, reason: "operator_disabled" },
  })));
  assert.equal(disabled.gate.enabled, false);
  assert.equal(disabled.gate.label.text, "Tạm dừng");
  assert.equal(disabled.gate.reasonText.text, "Lý do: {reason}.");
  assert.equal(disabled.gate.reasonText.params.reason, "operator_disabled");
  assert.equal(disabled.gate.command, STAGE_POLICY_ENABLE_COMMAND);

  const copying = reduce(state, { type: "provider/processing-stage-policy-copy-requested" });
  assert.deepEqual(copying.effects, [{
    type: "call",
    key: "provider/processing-stage-policy-copy",
    name: "clipboard.write",
    args: [STAGE_POLICY_ENABLE_COMMAND],
    ok: "provider/processing-stage-policy-copy-succeeded",
    error: "provider/processing-stage-policy-copy-failed",
    meta: { request: state.request },
  }]);
  const copied = reduce(copying.state, { type: "provider/processing-stage-policy-copy-succeeded", meta: { request: state.request } });
  assert.equal(selectStagePolicy(copied.state).copyStatus.text, "Đã sao chép lệnh.");
  const failed = reduce(copying.state, { type: "provider/processing-stage-policy-copy-failed", meta: { request: state.request } });
  assert.equal(failed.effects[0].type, "call");
  assert.equal(failed.effects[0].name, "processing.select-command");
  assert.equal(selectStagePolicy(failed.state).copyStatus.text, "Lệnh đã được chọn. Nhấn Ctrl+C hoặc ⌘C để sao chép.");
});
