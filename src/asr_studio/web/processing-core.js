// Pure core for the durable automatic-processing workflow on the current meeting.
// The current meeting owns the visible scope. Navigation and visibility cancel reads;
// request/epoch guards make late replies inert even when an abort cannot stop them.

import { formatRecordingDuration } from "./history-core.js";
import { errorMessageForCode } from "./shell-core.js";
import { normalizePreferences } from "./processing-preferences-core.js";

const t = (text, params) => (params ? { text, params } : { text });
const done = (state, effects = []) => ({ state, effects });
const isObject = (value) => Boolean(value) && typeof value === "object" && !Array.isArray(value);
const TERMINAL = new Set(["succeeded", "canceled", "deleted"]);
const GLOBAL_ACTION_BLOCKED_REASONS = new Set([
  "stage_policy_admission_disabled",
  "unknown_stage_policy",
  "unknown_stage_policy_format",
  "unknown_stage_policy_gate",
]);
const STAGE_HOLD_REASONS = new Set([
  ...GLOBAL_ACTION_BLOCKED_REASONS,
  "diarization_rollback_fence",
]);
const MUTATING_ACTIONS = new Set(["retry_notes", "apply_current_settings", "use_current_source"]);
// Step reasons that older projections (without attention_reason) used for a confirmation hold.
const LEGACY_ATTENTION_STEP_REASONS = new Set(["interrupted_recording", "source_confirmation_required"]);
const SETTINGS_ATTENTION_REASONS = new Set(["account_changed", "recipe_changed"]);
const POLL_DELAY = 1000;
const POLL_ERROR_DELAY = 2000;

const cancelPoll = { type: "cancel", key: "processing/poll" };
const cancelMeetingRead = { type: "cancel", key: "processing/meeting-read" };
const cancelPreferencesRead = { type: "cancel", key: "processing/preferences-read" };
const cancelActionRead = { type: "cancel", key: "processing/action-read" };
const cancelAction = { type: "cancel", key: "processing/action" };

export const initialState = {
  meetingId: null,
  loadId: 0,
  workflow: null,
  recordingDurationSeconds: null,
  currentPreferences: null,
  preferencesRequestId: 0,
  visible: false,
  hidden: false,
  readId: 0,
  readPending: false,
  pollId: 0,
  pollPending: false,
  action: null,
  error: null,
  notice: null,
};

function getMeeting(payload) {
  const meeting = payload && isObject(payload.meeting) ? payload.meeting : payload;
  return isObject(meeting) ? meeting : null;
}

function getProcessing(payload) {
  const candidate = payload && isObject(payload.processing) ? payload.processing : payload;
  return candidate === null ? null : isObject(candidate) ? candidate : null;
}

function getRecordingDuration(meeting) {
  const duration = Number(meeting?.recording?.duration_seconds);
  return Number.isFinite(duration) && duration > 0 ? duration : null;
}

export function normalizeWorkflow(payload) {
  const source = getProcessing(payload);
  if (!source) return null;
  if (typeof source.id !== "string" || typeof source.meeting_id !== "string" || typeof source.state !== "string") return null;
  const epoch = Number(source.epoch);
  if (!Number.isSafeInteger(epoch) || epoch < 1 || !Array.isArray(source.steps) || !isObject(source.actions)) return null;
  const steps = source.steps
    .filter((step) => isObject(step) && (step.kind === "transcription" || step.kind === "notes") && typeof step.state === "string")
    .map((step) => ({ ...step }));
  if (steps.length !== 2 || !steps.some((step) => step.kind === "transcription") || !steps.some((step) => step.kind === "notes")) return null;
  const actionBlockedReasonPresent = Object.hasOwn(source, "action_blocked_reason");
  return {
    ...source,
    epoch,
    preferences_version: Number.isSafeInteger(Number(source.preferences_version)) ? Number(source.preferences_version) : null,
    steps,
    current_source: isObject(source.current_source) ? { ...source.current_source } : null,
    action_blocked_reason_present: actionBlockedReasonPresent,
    action_blocked_reason: actionBlockedReasonPresent && typeof source.action_blocked_reason === "string"
      ? source.action_blocked_reason
      : null,
    attention_reason: typeof source.attention_reason === "string" && source.attention_reason
      ? source.attention_reason
      : null,
    actions: {
      cancel: source.actions.cancel === true,
      retry_notes: source.actions.retry_notes === true,
      apply_current_settings: source.actions.apply_current_settings === true,
      use_current_source: source.actions.use_current_source === true,
    },
  };
}

function stepOf(workflow, kind) {
  return workflow?.steps?.find((step) => step.kind === kind) || null;
}

function active(workflow) {
  return Boolean(workflow) && !TERMINAL.has(workflow.state);
}

function hasManualStatus({ task = null, generation = null, notes = null } = {}) {
  return Boolean(task)
    || Boolean(generation)
    || typeof notes?.status === "string" && notes.status.length > 0
    || Number(notes?.count) > 0;
}

export function shouldRenderAutomaticStatus(workflow, manual = {}) {
  if (!workflow || hasManualStatus(manual)) return false;
  return workflow.state === "canceled" || !TERMINAL.has(workflow.state);
}

function actionMatches(state, action) {
  return Boolean(state.action)
    && state.meetingId === action.meta?.meetingId
    && state.action.requestId === action.meta?.requestId;
}

function request(method, url, ok, error, meta, body) {
  const init = {
    method,
    headers: method === "GET" ? { Accept: "application/json" } : { Accept: "application/json", "Content-Type": "application/json" },
    credentials: "same-origin",
    cache: "no-store",
  };
  if (body !== undefined) init.body = JSON.stringify(body);
  return { type: "fetch", key: meta.key, url, init, ok, error, meta };
}

function processingRead(state, meta) {
  return request(
    "GET",
    `/api/meetings/${encodeURIComponent(state.meetingId)}/processing`,
    "processing/action-state-loaded",
    "processing/action-state-failed",
    { ...meta, key: "processing/action-read", meetingId: state.meetingId },
  );
}

function meetingRead(state, readId) {
  return request(
    "GET",
    `/api/meetings/${encodeURIComponent(state.meetingId)}/processing`,
    "processing/meeting-read-loaded",
    "processing/meeting-read-failed",
    { key: "processing/meeting-read", meetingId: state.meetingId, loadId: state.loadId, readId },
  );
}

function shouldReadPreferences(workflow) {
  return Boolean(workflow)
    && !TERMINAL.has(workflow.state)
    && workflow.actions?.apply_current_settings === true
    && !actionBlockedReason(workflow);
}

function preferencesRead(state, requestId) {
  return request(
    "GET",
    "/api/processing-preferences",
    "processing/current-preferences-loaded",
    "processing/current-preferences-failed",
    { key: "processing/preferences-read", meetingId: state.meetingId, loadId: state.loadId, requestId },
  );
}

function actionFailure(error) {
  const status = Number.isFinite(error?.status) ? error.status : 0;
  const payload = error?.body && typeof error.body === "object" ? error.body : null;
  const detail = payload && (payload.detail || payload.error);
  const code = detail && typeof detail === "object" && typeof detail.code === "string" ? detail.code : `HTTP_${status}`;
  return {
    code,
    text: errorMessageForCode(code, status) || t("Không thể hoàn tất thao tác xử lý. Hãy tải lại trạng thái rồi thử lại."),
  };
}

function pollEffect(state, delay = POLL_DELAY) {
  return {
    type: "schedule",
    key: "processing/poll",
    delay,
    action: { type: "processing/poll-due", meetingId: state.meetingId, loadId: state.loadId },
  };
}

function refreshEffect(meetingId) {
  return { type: "call", key: "processing/refresh-meeting", name: "meeting.refresh", args: [meetingId] };
}

function pollAgain(state, delay = POLL_DELAY) {
  return active(state.workflow) && state.visible && !state.hidden ? [pollEffect(state, delay)] : [];
}

function install(state, meeting, { loadId, visible = true } = {}) {
  if (!meeting || typeof meeting.id !== "string") return done(state);
  if (state.meetingId && state.meetingId !== meeting.id) return done(state);
  if (Number.isSafeInteger(loadId) && loadId < state.loadId) return done(state);
  const workflow = normalizeWorkflow(meeting.processing);
  const hasProcessing = Object.hasOwn(meeting, "processing");
  const readId = state.readId + 1;
  const meetingChanged = state.meetingId !== meeting.id;
  const duration = getRecordingDuration(meeting);
  const currentPreferences = meetingChanged ? null : state.currentPreferences;
  const needPreferences = shouldReadPreferences(workflow)
    && (!currentPreferences || workflow.preferences_version !== state.workflow?.preferences_version);
  const preferencesRequestId = needPreferences ? state.preferencesRequestId + 1 : state.preferencesRequestId;
  const next = {
    ...state,
    meetingId: meeting.id,
    loadId: Number.isSafeInteger(loadId) ? Math.max(state.loadId, loadId) : state.loadId,
    workflow,
    recordingDurationSeconds: duration ?? (meetingChanged ? null : state.recordingDurationSeconds),
    currentPreferences,
    preferencesRequestId,
    visible,
    pollPending: false,
    readId,
    readPending: !hasProcessing,
    action: null,
    error: null,
    notice: null,
  };
  return done(next, [
    cancelPoll,
    cancelMeetingRead,
    ...(meetingChanged ? [cancelPreferencesRead] : []),
    ...(hasProcessing ? [] : [meetingRead(next, readId)]),
    ...(needPreferences ? [preferencesRead(next, preferencesRequestId)] : []),
    ...pollAgain(next),
  ]);
}

function reset(state, meetingId = null) {
  return done(
    {
      ...initialState,
      meetingId,
      loadId: state.loadId + 1,
      hidden: state.hidden,
    },
    [cancelPoll, cancelMeetingRead, cancelPreferencesRead, cancelActionRead, cancelAction],
  );
}

function initialIntent(kind, workflow) {
  if (kind === "apply_current_settings" && workflow?.pinned) {
    return {
      asr: { choice: workflow.pinned.asr_choice, language: workflow.pinned.asr_language },
      notes: {
        provider: workflow.pinned.notes_provider,
        model: workflow.pinned.notes_model,
        reasoning_effort: workflow.pinned.notes_reasoning_effort,
        output_language: workflow.pinned.notes_output_language,
      },
    };
  }
  if (kind === "use_current_source") return sourceValues(workflow);
  if (kind === "retry_notes") {
    const notes = stepOf(workflow, "notes");
    return notes?.source_snapshot_id ? { source_snapshot_id: notes.source_snapshot_id, recipe_version: notes.recipe_version } : null;
  }
  return null;
}

function startAction(state, kind, requestId, intended = null) {
  if (!state.workflow || state.action || !state.workflow.actions?.[kind] || isMutationBlocked(state.workflow, kind)) return done(state);
  const action = { kind, requestId, phase: kind === "cancel" ? "sending" : "reading", intended: intended || initialIntent(kind, state.workflow) };
  if (kind === "cancel") {
    const body = { request_id: requestId, expected_pipeline_epoch: state.workflow.epoch };
    return done(
      { ...state, action, error: null, notice: null, pollPending: false },
      [cancelPoll, request("POST", `/api/meetings/${encodeURIComponent(state.meetingId)}/processing/cancel`, "processing/action-succeeded", "processing/action-failed", { key: "processing/action", meetingId: state.meetingId, requestId, kind }, body)],
    );
  }
  return done({ ...state, action, error: null, notice: null, pollPending: false }, [cancelPoll, processingRead(state, { requestId, kind })]);
}

function sourceValues(workflow) {
  const source = workflow?.current_source;
  if (!source) return null;
  const generationId = source.generation_id;
  if (generationId !== null && (typeof generationId !== "string" || !generationId)) return null;
  const sourceVersion = source.source_version === null ? null : Number(source.source_version);
  if ((generationId === null) !== (sourceVersion === null)) return null;
  const values = {
    generation_id: generationId,
    source_version: sourceVersion,
    metadata_version: Number(source.metadata_version),
    notes_source_version: Number(source.notes_source_version),
  };
  return (values.source_version === null || Number.isSafeInteger(values.source_version))
    && Number.isSafeInteger(values.metadata_version)
    && values.metadata_version > 0
    && Number.isSafeInteger(values.notes_source_version)
    && values.notes_source_version > 0
    ? values
    : null;
}

// The preflight read ends the action without a POST: install the fresh workflow so the
// operator sees what changed, and require a new click against the values now displayed.
function stopAfterRead(state, workflow, error) {
  const next = { ...state, workflow, action: null, pollPending: false, error, notice: null };
  return done(next, pollAgain(next));
}

function sameSource(left, right) {
  return Boolean(left) && Boolean(right)
    && left.generation_id === right.generation_id
    && left.source_version === right.source_version
    && left.metadata_version === right.metadata_version
    && left.notes_source_version === right.notes_source_version;
}

function postReadAction(state, workflow) {
  const action = state.action;
  const epoch = Number(workflow?.epoch);
  if (!action || !workflow || !Number.isSafeInteger(epoch)) return done({ ...state, action: null, error: { code: "invalid_response", text: t("Máy chủ trả về trạng thái xử lý không hợp lệ.") } });
  if (workflow.meeting_id !== state.meetingId || !workflow.actions) return done({ ...state, action: null, error: { code: "meeting_changed", text: t("Cuộc họp đã thay đổi. Hãy tải lại trạng thái rồi thử lại.") } });
  if (!workflow.actions[action.kind] || isMutationBlocked(workflow, action.kind)) {
    return stopAfterRead(state, workflow, {
      code: "action_unavailable",
      text: t("Trạng thái xử lý tự động đã thay đổi nên thao tác này không còn khả dụng; chưa gửi yêu cầu. Hãy xem trạng thái mới."),
    });
  }
  if (action.kind === "apply_current_settings") {
    const nextAction = { ...action, phase: "reading-preferences", epoch };
    return done(
      { ...state, workflow, action: nextAction },
      [request("GET", "/api/processing-preferences", "processing/apply-preferences-loaded", "processing/apply-preferences-failed", { key: "processing/action-read", meetingId: state.meetingId, requestId: action.requestId, kind: action.kind, epoch })],
    );
  }
  if (action.kind === "use_current_source") {
    const source = sourceValues(workflow);
    if (!source) return done({ ...state, workflow, action: null, error: { code: "source_changed", text: t("Chưa có transcript nguồn mới để áp dụng.") } });
    // Confirm only what the operator saw: the POST carries the click-time source, never a
    // newer one substituted by this read. The epoch is a concurrency token, not displayed.
    if (!sameSource(action.intended, source)) {
      return stopAfterRead(state, workflow, {
        code: "source_changed_after_click",
        text: t("Nguồn đang hiển thị đã thay đổi sau khi bạn bấm nên chưa gửi yêu cầu. Hãy xem nguồn mới rồi bấm lại."),
      });
    }
    const nextAction = { ...action, phase: "sending", epoch, intended: { ...source } };
    return done(
      { ...state, workflow, action: nextAction },
      [request("POST", `/api/meetings/${encodeURIComponent(state.meetingId)}/processing/use-current-source`, "processing/action-succeeded", "processing/action-failed", { key: "processing/action", meetingId: state.meetingId, requestId: action.requestId, kind: action.kind }, { expected_pipeline_epoch: epoch, expected_generation_id: source.generation_id, expected_source_version: source.source_version, expected_metadata_version: source.metadata_version, expected_notes_source_version: source.notes_source_version })],
    );
  }
  if (action.kind === "retry_notes") {
    const notes = stepOf(workflow, "notes");
    const snapshot = notes && typeof notes.source_snapshot_id === "string" ? notes.source_snapshot_id : null;
    const recipe = Number(notes?.recipe_version);
    if (!snapshot || !Number.isSafeInteger(recipe)) return done({ ...state, workflow, action: null, error: { code: "source_changed", text: t("Nguồn notes đã thay đổi. Hãy tải lại trạng thái rồi thử lại.") } });
    if (action.intended?.source_snapshot_id !== snapshot || Number(action.intended?.recipe_version) !== recipe) {
      return stopAfterRead(state, workflow, {
        code: "source_changed_after_click",
        text: t("Nguồn notes hoặc phiên bản cài đặt đã thay đổi sau khi bạn bấm nên chưa gửi yêu cầu. Hãy xem trạng thái mới rồi bấm lại."),
      });
    }
    const nextAction = { ...action, phase: "sending", epoch, intended: { source_snapshot_id: snapshot, recipe_version: recipe } };
    return done(
      { ...state, workflow, action: nextAction },
      [request("POST", `/api/meetings/${encodeURIComponent(state.meetingId)}/processing/retry-notes`, "processing/action-succeeded", "processing/action-failed", { key: "processing/action", meetingId: state.meetingId, requestId: action.requestId, kind: action.kind }, { request_id: action.requestId, expected_pipeline_epoch: epoch, source_snapshot_id: snapshot, confirmed_recipe_version: recipe })],
    );
  }
  return done({ ...state, action: null, error: { code: "invalid_request", text: t("Thao tác xử lý không hợp lệ.") } });
}

function applyPreferencesRead(state, action) {
  if (!actionMatches(state, action) || action.meta.kind !== "apply_current_settings") return done(state);
  const preferences = normalizePreferences(action.response?.body);
  const epoch = Number(action.meta.epoch);
  if (!preferences || !Number.isSafeInteger(epoch)) return done({ ...state, action: null, error: { code: "invalid_response", text: t("Máy chủ trả về cài đặt xử lý không hợp lệ.") } });
  const nextAction = { ...state.action, phase: "sending", epoch, intended: preferences };
  return done(
    { ...state, currentPreferences: preferences, action: nextAction },
    [request("POST", `/api/meetings/${encodeURIComponent(state.meetingId)}/processing/apply-current-settings`, "processing/action-succeeded", "processing/action-failed", { key: "processing/action", meetingId: state.meetingId, requestId: state.action.requestId, kind: state.action.kind }, { expected_pipeline_epoch: epoch, expected_preferences_version: preferences.version })],
  );
}

function actionSucceeded(state, action) {
  if (!actionMatches(state, action)) return done(state);
  const workflow = normalizeWorkflow(action.response?.body);
  if (!workflow || workflow.meeting_id !== state.meetingId) return done({ ...state, action: null, error: { code: "invalid_response", text: t("Máy chủ chưa xác nhận trạng thái xử lý.") } });
  const kind = state.action.kind;
  const notice = kind === "retry_notes"
    ? t("Đã yêu cầu thử lại notes từ transcript đã dùng cho lần xử lý này. Transcript không chạy lại.")
    : kind === "use_current_source"
      ? state.action.intended?.generation_id
        ? stageEnabled(workflow, "notes")
          ? t("Đã áp dụng nguồn transcript đang hiển thị. Notes sẽ dùng phiên bản đã xác nhận.")
          : t("Đã áp dụng nguồn transcript đang hiển thị. Notes đang tắt nên xử lý tự động hoàn tất mà không tạo notes.")
        : stageEnabled(workflow, "asr")
          ? stageEnabled(workflow, "notes")
            ? t("Đã xác nhận thông tin cuộc họp. ASR tự động sẽ chép lời bản ghi gốc.")
            : t("Đã xác nhận thông tin cuộc họp. ASR sẽ chép lời bản ghi gốc; Notes đang tắt.")
          : t("Đã xác nhận thông tin cuộc họp. ASR và Notes đang tắt; bản ghi sẽ giữ nguyên.")
      : kind === "apply_current_settings"
        ? t("Đã áp dụng cài đặt đang hiển thị cho lượt xử lý tự động này.")
        : t("Đã hủy xử lý tự động. Không tự chạy lại.");
  const currentPreferences = kind === "apply_current_settings" && state.action.intended?.version
    ? state.action.intended
    : state.currentPreferences;
  const next = { ...state, workflow, currentPreferences, action: null, pollPending: false, error: null, notice };
  const refreshSource = kind === "use_current_source" && state.action.intended?.generation_id;
  const effects = [cancelPoll, ...(refreshSource ? [refreshEffect(state.meetingId)] : []), ...pollAgain(next)];
  return done(next, effects);
}

export function reduce(state, action) {
  switch (action.type) {
    case "history/meeting-requested":
      return reset(state, typeof action.meetingId === "string" ? action.meetingId : null);
    case "history/meeting-link-clicked":
      return reset(state, typeof action.meetingId === "string" ? action.meetingId : null);
    case "history/meeting-change-received":
      if (state.meetingId !== action.meetingId) return done(state);
      return reset(state, state.meetingId);
    case "history/home-clicked":
    case "history/home-shown":
    case "history/popped":
      return reset(state);
    case "history/asr-settings-changed": {
      if (!shouldReadPreferences(state.workflow)) return done(state);
      const preferencesRequestId = state.preferencesRequestId + 1;
      return done({ ...state, preferencesRequestId }, [preferencesRead(state, preferencesRequestId)]);
    }
    case "task/visibility-changed": {
      const hidden = action.hidden === true;
      const next = { ...state, hidden, pollPending: hidden ? false : state.pollPending };
      if (hidden) return done(next, [cancelPoll]);
      return done(next, pollAgain(next));
    }
    case "history/meeting-loaded": {
      const meeting = getMeeting(action.response?.body);
      return install(state, meeting, { loadId: Number(action.meta?.loadId), visible: true });
    }
    case "history/meeting-fetched":
      return install(state, getMeeting(action.meeting), { visible: true });
    case "history/recording-refresh-loaded":
    case "history/asr-settings-read":
    case "task/refresh-loaded":
    case "transcript/reload-loaded": {
      const meeting = getMeeting(action.response?.body);
      if (state.meetingId && meeting?.id !== state.meetingId) return done(state);
      return install(state, meeting, { visible: true });
    }
    case "processing/poll-due": {
      if (action.meetingId !== state.meetingId || action.loadId !== state.loadId || state.hidden || !state.visible || !active(state.workflow) || state.pollPending) return done(state);
      const pollId = state.pollId + 1;
      return done(
        { ...state, pollId, pollPending: true },
        [request("GET", `/api/meetings/${encodeURIComponent(state.meetingId)}/processing`, "processing/poll-loaded", "processing/poll-failed", { key: "processing/poll", meetingId: state.meetingId, loadId: state.loadId, pollId })],
      );
    }
    case "processing/poll-loaded": {
      const meta = action.meta || {};
      if (meta.meetingId !== state.meetingId || meta.loadId !== state.loadId || meta.pollId !== state.pollId || !state.pollPending) return done(state);
      const workflow = normalizeWorkflow(action.response?.body);
      if (!workflow || workflow.meeting_id !== state.meetingId) return done({ ...state, pollPending: false, error: { code: "invalid_response", text: t("Máy chủ trả về trạng thái xử lý không hợp lệ.") } }, pollAgain(state, POLL_ERROR_DELAY));
      const becameComplete = workflow.state === "succeeded" && state.workflow?.state !== "succeeded";
      const needPreferences = shouldReadPreferences(workflow) && !state.currentPreferences;
      const preferencesRequestId = needPreferences ? state.preferencesRequestId + 1 : state.preferencesRequestId;
      const next = { ...state, workflow, preferencesRequestId, pollPending: false, error: null, notice: workflow.epoch === state.workflow?.epoch ? state.notice : null };
      return done(next, [
        ...(becameComplete ? [refreshEffect(state.meetingId)] : []),
        ...(needPreferences ? [preferencesRead(next, preferencesRequestId)] : []),
        ...pollAgain(next),
      ]);
    }
    case "processing/meeting-read-loaded": {
      const meta = action.meta || {};
      if (meta.meetingId !== state.meetingId || meta.loadId !== state.loadId || meta.readId !== state.readId || !state.readPending) return done(state);
      const workflow = normalizeWorkflow(action.response?.body);
      if (!workflow || workflow.meeting_id !== state.meetingId) {
        return done({ ...state, readPending: false, error: { code: "invalid_response", text: t("Máy chủ trả về trạng thái xử lý không hợp lệ.") } });
      }
      const needPreferences = shouldReadPreferences(workflow) && !state.currentPreferences;
      const preferencesRequestId = needPreferences ? state.preferencesRequestId + 1 : state.preferencesRequestId;
      const next = { ...state, workflow, preferencesRequestId, readPending: false, error: null, notice: null };
      return done(next, [...(needPreferences ? [preferencesRead(next, preferencesRequestId)] : []), ...pollAgain(next)]);
    }
    case "processing/meeting-read-failed": {
      const meta = action.meta || {};
      if (meta.meetingId !== state.meetingId || meta.loadId !== state.loadId || meta.readId !== state.readId || !state.readPending) return done(state);
      const status = Number(action.error?.status);
      if (status === 404) return done({ ...state, workflow: null, readPending: false, error: null, notice: null });
      return done({ ...state, readPending: false, error: { code: "processing_read_failed", text: t("Không thể đọc trạng thái xử lý tự động. Hãy tải lại cuộc họp.") }, notice: null });
    }
    case "processing/current-preferences-loaded": {
      const meta = action.meta || {};
      if (meta.meetingId !== state.meetingId || meta.loadId !== state.loadId || meta.requestId !== state.preferencesRequestId) return done(state);
      const preferences = normalizePreferences(action.response?.body);
      return preferences ? done({ ...state, currentPreferences: preferences }) : done(state);
    }
    case "processing/current-preferences-failed":
      return done(state);
    case "processing/poll-failed": {
      const meta = action.meta || {};
      if (meta.meetingId !== state.meetingId || meta.loadId !== state.loadId || meta.pollId !== state.pollId || !state.pollPending) return done(state);
      const next = { ...state, pollPending: false, error: actionFailure(action.error) };
      return done(next, pollAgain(next, POLL_ERROR_DELAY));
    }
    case "processing/cancel-clicked":
      return startAction(state, "cancel", action.requestId);
    case "processing/retry-notes-clicked":
      return startAction(state, "retry_notes", action.requestId, action.intended || null);
    case "processing/apply-settings-clicked":
      return startAction(state, "apply_current_settings", action.requestId, action.intended || null);
    case "processing/use-source-clicked":
      return startAction(state, "use_current_source", action.requestId, action.intended || null);
    case "processing/action-state-loaded": {
      if (!actionMatches(state, action)) return done(state);
      const workflow = normalizeWorkflow(action.response?.body);
      return postReadAction(state, workflow);
    }
    case "processing/apply-preferences-loaded":
      return applyPreferencesRead(state, action);
    case "processing/action-state-failed":
    case "processing/apply-preferences-failed":
    case "processing/action-failed":
      if (!actionMatches(state, action)) return done(state);
      {
        const next = { ...state, action: null, pollPending: false, error: actionFailure(action.error), notice: null };
        return done(next, [cancelPoll, ...pollAgain(next, POLL_ERROR_DELAY)]);
      }
    case "processing/action-succeeded":
      return actionSucceeded(state, action);
    default:
      return done(state);
  }
}

const WAITING_REASONS = {
  worker_offline: t("Đang chờ worker chép lời."),
  model_unavailable: t("Model ASR đang chờ sẵn sàng."),
  diarization_model_unavailable: t("Model nhận diện người nói đang chờ sẵn sàng."),
  slot_busy: t("Đang chờ slot xử lý của máy."),
  provider_unconfigured: t("Chưa chọn provider notes. Transcript có thể hoàn tất; notes sẽ chờ."),
  provider_unavailable: t("Provider notes hiện chưa khả dụng."),
  account_changed: t("Tài khoản provider đã thay đổi. Hãy xác nhận lại cài đặt."),
  recipe_changed: t("Cài đặt notes đã thay đổi. Hãy xác nhận lại rồi thử lại."),
  source_confirmation_required: t("Cần xác nhận nguồn dữ liệu đang hiển thị."),
  interrupted_recording: t("Bản ghi bị gián đoạn. Ứng dụng chưa tự chép lời để tránh xử lý bản ghi thiếu."),
  transcript_required: t("Đang chờ transcript trước khi tạo notes."),
  canceled_by_operator: t("Đã hủy bởi người dùng."),
  stage_disabled: t("Bước này đang tắt trong cài đặt xử lý tự động."),
  skipped_asr_disabled: t("ASR đang tắt trong cài đặt xử lý tự động nên không chép lời."),
  skipped_notes_disabled: t("Notes đang tắt trong cài đặt xử lý tự động."),
  stage_policy_admission_disabled: t("Máy chủ đang tạm dừng xử lý tự động. Bản ghi đã lưu an toàn; Transcript và Notes cần quản trị viên bật lại."),
  unknown_stage_policy: t("Máy chủ chưa nhận diện được cấu hình xử lý tự động nên đã tạm giữ bản ghi này."),
  unknown_stage_policy_format: t("Định dạng cấu hình xử lý tự động không được hỗ trợ nên đã tạm giữ bản ghi này."),
  unknown_stage_policy_gate: t("Máy chủ chưa xác minh được quyền xử lý tự động nên đã tạm giữ bản ghi này."),
  diarization_rollback_fence: t("Máy chủ đang tạm dừng chép lời tự động không tách người nói theo biện pháp an toàn khi khôi phục phiên bản."),
};

const WAITING_SUMMARY = {
  worker_offline: t("Đang chờ worker chép lời"),
  model_unavailable: t("Đang chờ model ASR sẵn sàng"),
  diarization_model_unavailable: t("Đang chờ model tách người nói"),
  slot_busy: t("Đang chờ slot xử lý"),
  provider_unconfigured: t("Chưa chọn provider notes"),
  provider_unavailable: t("Đang chờ provider notes khả dụng"),
  transcript_required: t("Đang chờ transcript trước khi tạo notes"),
};

function stepHoldReason(workflow, reasons = STAGE_HOLD_REASONS) {
  return workflow?.steps?.find((step) => reasons.has(step.waiting_reason))?.waiting_reason || null;
}

function actionBlockedReason(workflow) {
  if (!workflow || TERMINAL.has(workflow.state)) return null;
  if (workflow.action_blocked_reason_present) {
    return GLOBAL_ACTION_BLOCKED_REASONS.has(workflow.action_blocked_reason) ? workflow.action_blocked_reason : null;
  }
  return stepHoldReason(workflow, GLOBAL_ACTION_BLOCKED_REASONS);
}

function displayHoldReason(workflow) {
  if (!workflow || TERMINAL.has(workflow.state)) return null;
  if (workflow.action_blocked_reason_present) {
    if (STAGE_HOLD_REASONS.has(workflow.action_blocked_reason)) return workflow.action_blocked_reason;
    return stepHoldReason(workflow, new Set(["diarization_rollback_fence"]));
  }
  return stepHoldReason(workflow);
}

function stepReasonFor(workflow, step) {
  if (!step) return null;
  if (workflow?.action_blocked_reason_present
    && workflow.action_blocked_reason === null
    && GLOBAL_ACTION_BLOCKED_REASONS.has(step.waiting_reason)) return null;
  return step.waiting_reason;
}

function isMutationBlocked(workflow, kind) {
  return MUTATING_ACTIONS.has(kind) && Boolean(actionBlockedReason(workflow));
}

function hasAvailableMutationAction(workflow) {
  return Boolean(workflow)
    && !actionBlockedReason(workflow)
    && (workflow.actions.retry_notes === true
      || workflow.actions.apply_current_settings === true
      || workflow.actions.use_current_source === true);
}

function holdText(reason) {
  return WAITING_REASONS[reason] || t("Xử lý tự động đang được giữ lại để kiểm tra cấu hình.");
}

function stageEnabled(workflow, kind) {
  const policy = workflow?.stage_policy;
  if (!isObject(policy) || policy.format_version !== 1 || typeof policy.asr !== "boolean"
    || typeof policy.diarization !== "boolean" || typeof policy.notes !== "boolean") return true;
  if (kind === "asr") return policy.asr;
  return policy.asr && policy[kind];
}

function stageSkipped(workflow, kind) {
  return !stageEnabled(workflow, kind) || stepOf(workflow, kind)?.state === "skipped";
}

// The workflow's own reason for a confirmation hold. A skipped stage keeps its skip reason,
// so an ASR-off interrupted prefix is only identifiable from attention_reason; projections
// without that field still expose the reason on a held step.
function attentionReason(workflow) {
  if (!workflow || TERMINAL.has(workflow.state)) return null;
  if (workflow.state === "needs_attention") {
    if (workflow.attention_reason) return workflow.attention_reason;
    for (const kind of ["transcription", "notes"]) {
      const reason = stepOf(workflow, kind)?.waiting_reason;
      if (LEGACY_ATTENTION_STEP_REASONS.has(reason) || SETTINGS_ATTENTION_REASONS.has(reason)) return reason;
    }
    return null;
  }
  if (workflow.state === "waiting") {
    if (SETTINGS_ATTENTION_REASONS.has(workflow.attention_reason)) return workflow.attention_reason;
    for (const kind of ["transcription", "notes"]) {
      const reason = stepOf(workflow, kind)?.waiting_reason;
      if (SETTINGS_ATTENTION_REASONS.has(reason)) return reason;
    }
  }
  return null;
}

// A skipped row names its real cause. Notes skipped because ASR is off is an unmet
// dependency, not a Notes-off setting: the saved Notes choice may still be on.
function skipReason(workflow, step, waitingReason) {
  const policy = workflow?.stage_policy;
  const known = isObject(policy) && policy.format_version === 1 && typeof policy.asr === "boolean" && typeof policy.notes === "boolean";
  if (step.kind === "transcription") {
    return waitingReason === "skipped_asr_disabled" || (known && !policy.asr)
      ? WAITING_REASONS.skipped_asr_disabled
      : WAITING_REASONS.stage_disabled;
  }
  if (waitingReason === "skipped_asr_disabled" || (known && !policy.asr)) {
    return t("Notes cần transcript từ ASR, nhưng ASR đang tắt trong cài đặt xử lý tự động.");
  }
  return waitingReason === "skipped_notes_disabled" || (known && !policy.notes)
    ? WAITING_REASONS.skipped_notes_disabled
    : WAITING_REASONS.stage_disabled;
}

function stepView(step, waitingReason = step?.waiting_reason, { workflow = null, retryNotes = false, globalHoldReason = null } = {}) {
  if (!step) return { state: "idle", value: t("Chưa bắt đầu"), reason: null };
  if (["accepted", "running", "stopping"].includes(step.state)) {
    return {
      state: "active",
      value: step.state === "stopping"
        ? t("Đang dừng")
        : step.kind === "transcription" ? t("Đang chép lời") : t("Đang tạo"),
      reason: null,
    };
  }
  if (step.state === "skipped") return { state: "skipped", value: t("Đã bỏ qua"), reason: skipReason(workflow, step, waitingReason) };
  if (step.state === "succeeded") return { state: "done", value: t("Hoàn tất"), reason: null };
  if (step.state === "canceled") return { state: "warning", value: t("Đã hủy"), reason: WAITING_REASONS[waitingReason] || null };
  if (step.state === "failed") {
    return {
      state: "problem",
      value: t("Thất bại"),
      reason: WAITING_REASONS[waitingReason] || t("Xử lý tự động gặp lỗi."),
    };
  }
  if (step.state === "needs_attention") {
    if (step.kind === "notes" && waitingReason === "canceled_by_operator") {
      // Prescribe the button only while it is shown; a blocked or busy workflow hides it.
      return {
        state: "warning",
        value: globalHoldReason ? t("Tạm giữ") : t("Cần xác nhận"),
        reason: retryNotes
          ? t("Chọn Thử lại notes trước khi gửi yêu cầu mới.")
          : t("Lần gửi Notes trước đã dừng. Khi máy chủ cho phép xử lý, cần xác nhận lại trước khi gửi Notes lần nữa."),
      };
    }
    if (STAGE_HOLD_REASONS.has(waitingReason) || Boolean(globalHoldReason)) {
      return { state: "warning", value: t("Tạm giữ"), reason: WAITING_REASONS[waitingReason] || null };
    }
    return {
      state: "warning",
      value: t("Cần xác nhận"),
      reason: WAITING_REASONS[waitingReason] || t("Xử lý tự động cần bạn kiểm tra."),
    };
  }
  if (STAGE_HOLD_REASONS.has(waitingReason) || Boolean(globalHoldReason)) {
    return { state: "warning", value: t("Tạm giữ"), reason: WAITING_REASONS[waitingReason] || null };
  }
  if (SETTINGS_ATTENTION_REASONS.has(waitingReason)) {
    return {
      state: "warning",
      value: t("Cần xác nhận"),
      reason: WAITING_REASONS[waitingReason] || t("Xử lý tự động cần bạn kiểm tra."),
    };
  }
  return { state: "warning", value: t("Đang chờ"), reason: WAITING_REASONS[waitingReason] || t("Đang chờ xử lý.") };
}

function overallText(workflow, holdReason = displayHoldReason(workflow)) {
  if (!workflow) return null;
  const asrSkipped = stageSkipped(workflow, "asr");
  const notesSkipped = stageSkipped(workflow, "notes");
  const transcriptStep = stepOf(workflow, "transcription");
  const notesStep = stepOf(workflow, "notes");
  if (workflow.state === "succeeded") {
    if (asrSkipped && notesSkipped) return t("Bản ghi đã lưu. Transcript và notes đã bỏ qua theo cài đặt.");
    if (asrSkipped) return t("Bản ghi đã lưu. Transcript đã bỏ qua theo cài đặt; Notes không chạy.");
    if (notesSkipped) return t("Transcript đã hoàn tất. Notes đã bỏ qua theo cài đặt.");
    return t("Transcript và notes đã hoàn tất.");
  }
  if (workflow.state === "canceled") return t("Đã hủy xử lý tự động. Không tự chạy lại.");
  if (holdReason) return holdText(holdReason);
  if (workflow.state === "running") {
    if (["accepted", "running", "stopping"].includes(notesStep?.state)) {
      return notesStep.state === "stopping" ? t("Đang dừng tạo notes.") : t("Đang tạo notes.");
    }
    if (["accepted", "running", "stopping"].includes(transcriptStep?.state)) {
      return transcriptStep.state === "stopping" ? t("Đang dừng chép lời.") : t("Đang chép lời.");
    }
    if (asrSkipped && notesSkipped) return t("Đang hoàn tất bản ghi. Transcript và notes đã tắt.");
    if (asrSkipped) return t("Đang tạo notes. Transcript đã bỏ qua theo cài đặt.");
    if (notesSkipped) return t("Đang chép lời. Notes đã bỏ qua theo cài đặt.");
    return t("Đang xử lý tự động.");
  }
  if (workflow.state === "needs_attention") {
    return hasAvailableMutationAction(workflow)
      ? t("Xử lý tự động cần một xác nhận trước khi tiếp tục.")
      : t("Xử lý tự động đang chờ worker, model hoặc provider đã chọn.");
  }
  return t("Xử lý tự động đang chờ worker, model hoặc provider đã chọn.");
}

function sourceText(source, workflow = null, { holdReason = null, canConfirm = false } = {}) {
  if (!source) return null;
  if (holdReason) return t("Nguồn hiện tại được giữ nguyên trong lúc tạm giữ. Chưa có thao tác xác nhận nào khả dụng.");
  if (source.generation_id === null && source.source_version === null) {
    if (!canConfirm) {
      return stageEnabled(workflow, "asr")
        ? t("Chỉ có thông tin cuộc họp · phiên bản {metadata}. Transcript chưa được tạo.", { metadata: source.metadata_version })
        : t("Chỉ có thông tin cuộc họp · phiên bản {metadata}. Transcript và notes đang tắt.", { metadata: source.metadata_version });
    }
    return stageEnabled(workflow, "asr")
      ? t("Chỉ có thông tin cuộc họp · phiên bản {metadata}. Xác nhận để chép lời bản ghi gốc.", {
        metadata: source.metadata_version,
      })
      : t("Chỉ có thông tin cuộc họp · phiên bản {metadata}. Xác nhận nguồn hiện tại.", {
        metadata: source.metadata_version,
      });
  }
  if (!stageEnabled(workflow, "asr")) {
    return t("Nguồn đã chọn · nội dung phiên bản {source} · thông tin cuộc họp phiên bản {metadata}", {
      source: source.source_version,
      metadata: source.metadata_version,
    });
  }
  return t("Transcript đã chọn · nội dung phiên bản {source} · thông tin cuộc họp phiên bản {metadata}", {
    source: source.source_version,
    metadata: source.metadata_version,
  });
}

function providerName(provider) {
  if (provider === "chatgpt") return "ChatGPT";
  if (provider === "antigravity") return "Google Antigravity";
  return t("chưa chọn");
}

function languageName(lang) {
  if (lang === "vi") return t("Tiếng Việt");
  if (lang === "en") return "English";
  return lang || t("chưa chọn");
}

function asrChoiceName(choice) {
  return choice === "auto" ? t("Tự động") : choice || t("Tự động");
}

function intersperse(items, separator) {
  return items.flatMap((item, index) => (index === 0 ? [item] : [separator, item]));
}

function computeSettingsDiff(workflow, currentPreferences) {
  if (!workflow || !currentPreferences) return null;
  const pinned = workflow.pinned;
  if (!pinned) {
    return workflow.preferences_version !== currentPreferences.version
      ? { changed: true, line: null }
      : { changed: false, line: null };
  }
  const parts = [];
  if (pinned.asr_choice !== currentPreferences.asr.choice) {
    parts.push(t("Model ASR: {from} → {to}", { from: asrChoiceName(pinned.asr_choice), to: asrChoiceName(currentPreferences.asr.choice) }));
  }
  if (pinned.asr_language !== currentPreferences.asr.language) {
    parts.push(t("Ngôn ngữ transcript: {from} → {to}", { from: languageName(pinned.asr_language), to: languageName(currentPreferences.asr.language) }));
  }
  const pinnedProvider = pinned.notes_provider || null;
  const currentProvider = currentPreferences.notes.provider || null;
  if (pinnedProvider !== currentProvider) {
    parts.push(t("Provider notes: {from} → {to}", { from: providerName(pinnedProvider), to: providerName(currentProvider) }));
  } else if ((pinned.notes_model || null) !== (currentPreferences.notes.model || null)) {
    parts.push(t("Model notes: {from} → {to}", { from: pinned.notes_model || t("chưa chọn"), to: currentPreferences.notes.model || t("chưa chọn") }));
  } else if ((pinned.notes_reasoning_effort || null) !== (currentPreferences.notes.reasoning_effort || null)) {
    parts.push(t("Mức suy luận: {from} → {to}", { from: pinned.notes_reasoning_effort || t("mặc định"), to: currentPreferences.notes.reasoning_effort || t("mặc định") }));
  }
  if (pinned.notes_output_language !== currentPreferences.notes.output_language) {
    parts.push(t("Ngôn ngữ notes: {from} → {to}", { from: languageName(pinned.notes_output_language), to: languageName(currentPreferences.notes.output_language) }));
  }
  if (parts.length === 0) return { changed: false, line: null };
  return {
    changed: true,
    line: t("Cài đặt đã đổi sau khi ghi: {changes}", { changes: intersperse(parts, ", ") }),
  };
}

function buildAttention({
  workflow,
  state,
  holdReason,
  globalHoldReason,
  attention,
  asrEnabled,
  notesEnabled,
  hasGeneration,
  transcribesPrefix,
  source,
  sourceActionLabel,
  canUseSource,
  canRetryNotes,
  canApplySettings,
  settingsDiff,
}) {
  const error = state.error;
  const failedStep = workflow.steps.find((step) => step.state === "failed") || null;

  // Confirmation actions available when not globally blocked.
  const sourceBtn = canUseSource ? { kind: "use_current_source", label: sourceActionLabel, busyLabel: t("Đang áp dụng nguồn…") } : null;
  const settingsBtn = canApplySettings ? { kind: "apply_current_settings", label: t("Dùng cài đặt mới nhất"), busyLabel: t("Đang đọc cài đặt…") } : null;
  const retryBtn = canRetryNotes ? { kind: "retry_notes", label: t("Thử lại notes"), busyLabel: t("Đang yêu cầu thử lại…") } : null;
  const cancelBtn = workflow.actions.cancel === true ? { kind: "cancel", label: t("Hủy xử lý tự động"), busyLabel: t("Đang hủy…") } : null;

  if (holdReason) {
    const isGate = GLOBAL_ACTION_BLOCKED_REASONS.has(holdReason);
    return {
      kind: "blocked",
      tone: error ? "danger" : "info",
      reason: holdReason,
      title: holdReason === "diarization_rollback_fence" ? t("Tạm giữ chép lời tự động") : t("Tạm giữ xử lý tự động"),
      message: error ? error.text : holdText(holdReason),
      diffLine: null,
      primaryAction: isGate
        ? { kind: "open_settings_processing", label: t("Cách bật") }
        : (retryBtn || sourceBtn || settingsBtn),
      secondaryAction: isGate ? null : (retryBtn && sourceBtn ? sourceBtn : null),
      cancelAction: null,
    };
  }

  const interrupted = canUseSource && attention === "interrupted_recording";
  if (interrupted) {
    const duration = state.recordingDurationSeconds ? formatRecordingDuration(state.recordingDurationSeconds) : null;
    const message = !asrEnabled
      ? duration
        ? t("Chỉ phần đã ghi ({duration}) được lưu. ASR và Notes đang tắt; xác nhận để giữ phần đã ghi.", { duration })
        : t("Chỉ phần đã ghi được lưu. ASR và Notes đang tắt; xác nhận để giữ phần đã ghi.")
      : hasGeneration
        ? duration
          ? t("Chỉ phần đã ghi ({duration}) được lưu. Đã có transcript; xác nhận để dùng transcript này mà không chép lời lại.", { duration })
          : t("Chỉ phần đã ghi được lưu. Đã có transcript; xác nhận để dùng transcript này mà không chép lời lại.")
        : duration
          ? t("Chỉ phần đã ghi ({duration}) được lưu. Ứng dụng chưa tự chép lời để tránh xử lý bản ghi thiếu.", { duration })
          : t("Chỉ phần đã ghi được lưu. Ứng dụng chưa tự chép lời để tránh xử lý bản ghi thiếu.");
    return {
      kind: "confirmation",
      tone: error ? "danger" : "neutral",
      reason: "interrupted_recording",
      title: t("Bản ghi bị gián đoạn"),
      message: error ? error.text : message,
      diffLine: settingsDiff?.changed ? settingsDiff.line : null,
      primaryAction: sourceBtn,
      secondaryAction: settingsBtn,
      cancelAction: cancelBtn,
    };
  }

  if ((workflow.state === "needs_attention" || SETTINGS_ATTENTION_REASONS.has(attention)) && !globalHoldReason && (canUseSource || canRetryNotes || canApplySettings)) {
    if (attention === "source_confirmation_required" && sourceBtn) {
      return {
        kind: "confirmation",
        tone: error ? "danger" : "neutral",
        reason: "source_confirmation_required",
        title: t("Cần xác nhận nguồn dữ liệu"),
        message: error ? error.text : (source || t("Nguồn transcript hoặc thông tin cuộc họp đã thay đổi. Hãy xác nhận để tiếp tục.")),
        diffLine: settingsDiff?.changed ? settingsDiff.line : null,
        primaryAction: sourceBtn,
        secondaryAction: settingsBtn,
        cancelAction: cancelBtn,
      };
    }
    if (retryBtn && (attention === "canceled_by_operator" || workflow.steps.find((step) => step.kind === "notes")?.waiting_reason === "canceled_by_operator")) {
      return {
        kind: "confirmation",
        tone: error ? "danger" : "neutral",
        reason: "canceled_by_operator",
        title: t("Cần xác nhận tạo notes"),
        message: error ? error.text : t("Lần tạo notes trước đã dừng. Chọn Thử lại notes để tạo lại từ transcript đã dùng cho lần xử lý này."),
        diffLine: settingsDiff?.changed ? settingsDiff.line : null,
        primaryAction: retryBtn,
        secondaryAction: settingsBtn,
        cancelAction: null,
      };
    }
    if (settingsBtn && (SETTINGS_ATTENTION_REASONS.has(attention) || settingsDiff?.changed)) {
      return {
        kind: "confirmation",
        tone: error ? "danger" : "neutral",
        reason: attention || "settings_changed",
        title: t("Cần xác nhận cài đặt xử lý"),
        message: error
          ? error.text
          : attention === "account_changed"
            ? WAITING_REASONS.account_changed
            : attention === "recipe_changed"
              ? WAITING_REASONS.recipe_changed
              : t("Xử lý tự động cần xác nhận cài đặt trước khi tiếp tục."),
        diffLine: settingsDiff?.changed ? settingsDiff.line : null,
        primaryAction: settingsBtn,
        secondaryAction: sourceBtn,
        cancelAction: null,
      };
    }
    if (sourceBtn) {
      return {
        kind: "confirmation",
        tone: error ? "danger" : "neutral",
        reason: attention || "confirmation",
        title: t("Cần xác nhận xử lý"),
        message: error ? error.text : (source || t("Xử lý tự động cần một xác nhận trước khi tiếp tục.")),
        diffLine: settingsDiff?.changed ? settingsDiff.line : null,
        primaryAction: sourceBtn,
        secondaryAction: settingsBtn,
        cancelAction: cancelBtn,
      };
    }
  }

  if (error || failedStep) {
    return {
      kind: "error",
      tone: "danger",
      reason: error?.code || failedStep?.waiting_reason || "failed",
      title: t("Xử lý tự động gặp lỗi"),
      message: error ? error.text : (WAITING_REASONS[failedStep?.waiting_reason] || t("Xử lý tự động thất bại.")),
      diffLine: null,
      primaryAction: retryBtn || sourceBtn || settingsBtn,
      secondaryAction: null,
      cancelAction: null,
    };
  }

  return null;
}

function workflowSummary(workflow, { asrSkipped, notesSkipped, holdReason, attentionView }) {
  if (!workflow) return null;
  if (attentionView) {
    if (attentionView.kind === "blocked") return { key: `auto:blocked:${attentionView.reason}`, text: t("Đang tạm giữ") };
    if (attentionView.kind === "error") return { key: `auto:error:${attentionView.reason}`, text: t("Thất bại") };
    return { key: `auto:confirm:${attentionView.reason}`, text: t("Cần xác nhận") };
  }
  if (workflow.state === "canceled") return { key: "auto:canceled", text: t("Không tự chạy lại") };
  if (workflow.state === "succeeded") {
    return {
      key: `auto:succeeded:${asrSkipped}:${notesSkipped}`,
      text: asrSkipped || notesSkipped ? t("Hoàn tất · có bước đã bỏ qua") : t("Hoàn tất"),
    };
  }
  if (workflow.state === "running") {
    const notesStep = stepOf(workflow, "notes");
    const transcriptStep = stepOf(workflow, "transcription");
    if (["accepted", "running", "stopping"].includes(notesStep?.state)) {
      return {
        key: `auto:running:notes:${notesStep.state}`,
        text: notesStep.state === "stopping" ? t("Đang dừng tạo notes") : t("Đang tạo notes"),
      };
    }
    return {
      key: `auto:running:asr:${transcriptStep?.state || "running"}`,
      text: transcriptStep?.state === "stopping" ? t("Đang dừng chép lời") : t("Đang chép lời"),
    };
  }
  if (workflow.state === "waiting") {
    const transcriptStep = stepOf(workflow, "transcription");
    const notesStep = stepOf(workflow, "notes");
    const waitingStep = transcriptStep?.state === "waiting" ? transcriptStep : notesStep?.state === "waiting" ? notesStep : null;
    const reason = waitingStep?.waiting_reason || (holdReason || "default");
    const text = WAITING_SUMMARY[reason] || WAITING_REASONS[reason] || t("Đang chờ xử lý");
    return { key: `auto:waiting:${reason}`, text };
  }
  return { key: `auto:${workflow.state}`, text: t("Đang chờ xử lý") };
}

export function selectProcessing(state) {
  const workflow = state.workflow;
  if (!workflow) {
    return {
      visible: false,
      autoOpen: false,
      workflow: null,
      steps: [],
      actions: {},
      attention: null,
      summary: null,
      settingsDiff: null,
      message: null,
      error: state.error,
      notice: state.notice,
      action: state.action,
    };
  }
  const action = state.action;
  const intent = action?.intended;
  const asrEnabled = stageEnabled(workflow, "asr");
  const notesEnabled = stageEnabled(workflow, "notes");
  const asrSkipped = stageSkipped(workflow, "asr");
  const notesSkipped = stageSkipped(workflow, "notes");
  const holdReason = displayHoldReason(workflow);
  const globalHoldReason = actionBlockedReason(workflow);
  const transcriptStep = stepOf(workflow, "transcription");
  const notesStep = stepOf(workflow, "notes");
  const attention = attentionReason(workflow);
  const settingsDiff = computeSettingsDiff(workflow, state.currentPreferences);
  const stepRequestsSettings = SETTINGS_ATTENTION_REASONS.has(attention)
    || SETTINGS_ATTENTION_REASONS.has(transcriptStep?.waiting_reason)
    || SETTINGS_ATTENTION_REASONS.has(notesStep?.waiting_reason);
  const canApplySettings = !globalHoldReason
    && workflow.actions.apply_current_settings === true
    && (Boolean(settingsDiff?.changed) || stepRequestsSettings);
  const canRetryNotes = !globalHoldReason && workflow.actions.retry_notes === true;
  const canUseSource = !globalHoldReason && workflow.actions.use_current_source === true;

  const rawTranscript = stepView(transcriptStep, stepReasonFor(workflow, transcriptStep), { workflow, globalHoldReason });
  const rawNotes = stepView(notesStep, stepReasonFor(workflow, notesStep), { workflow, retryNotes: canRetryNotes, globalHoldReason });
  const hasGeneration = typeof workflow.current_source?.generation_id === "string";
  const transcribesPrefix = asrEnabled && !hasGeneration;
  const interruptedStart = canUseSource && !holdReason && attention === "interrupted_recording";
  const source = sourceText(workflow.current_source, workflow, {
    holdReason: globalHoldReason,
    canConfirm: canUseSource,
  });
  const sourceActionLabel = !canUseSource
    ? null
    : interruptedStart
      ? transcribesPrefix
        ? t("Chép lời phần đã ghi")
        : notesEnabled && hasGeneration ? t("Tạo notes từ transcript này") : t("Xác nhận phần đã ghi")
      : workflow.current_source?.generation_id === null && workflow.current_source?.source_version === null
        ? t("Xác nhận thông tin cuộc họp")
        : t("Dùng nguồn đang hiển thị");

  const attentionView = buildAttention({
    workflow,
    state,
    holdReason,
    globalHoldReason,
    attention,
    asrEnabled,
    notesEnabled,
    hasGeneration,
    transcribesPrefix,
    source,
    sourceActionLabel,
    canUseSource,
    canRetryNotes,
    canApplySettings,
    settingsDiff,
  });

  // Never repeat the callout's own reason on each stage row inside #processing-details.
  const suppressedReason = attentionView?.reason || null;
  const dedupeReason = (step, viewStep) => {
    if (!step || step.state === "skipped" || !viewStep.reason) return viewStep;
    const rawReason = stepReasonFor(workflow, step);
    if (rawReason && (rawReason === suppressedReason || (globalHoldReason && GLOBAL_ACTION_BLOCKED_REASONS.has(rawReason)))) {
      return { ...viewStep, reason: null };
    }
    return viewStep;
  };
  const transcript = dedupeReason(transcriptStep, rawTranscript);
  const notes = dedupeReason(notesStep, rawNotes);

  const intended = globalHoldReason
    ? null
    : action?.kind === "apply_current_settings" && intent?.asr
      ? t("Áp dụng ASR {choice} · {language}; notes {provider} · {model} · {effort} · {output}.", {
        choice: intent.asr.choice,
        language: intent.asr.language,
        provider: intent.notes.provider || t("chưa chọn provider"),
        model: intent.notes.model || t("chưa chọn model"),
        effort: intent.notes.reasoning_effort || t("mặc định"),
        output: intent.notes.output_language,
      })
      : action?.kind === "use_current_source" && intent && Object.hasOwn(intent, "generation_id")
        ? sourceText(intent, workflow, { canConfirm: canUseSource })
        : action?.kind === "retry_notes" && intent?.source_snapshot_id
          ? t("Tạo lại notes từ bản transcript đã lưu · cài đặt phiên bản {recipe}.", { recipe: intent.recipe_version })
          : null;

  const summary = workflowSummary(workflow, { asrSkipped, notesSkipped, holdReason, attentionView });

  return {
    visible: true,
    // Closed by default in every state; never auto-opens or auto-closes.
    autoOpen: false,
    workflow,
    steps: [
      { kind: "transcription", label: "Transcript", ...transcript },
      { kind: "notes", label: "Notes", ...notes },
    ],
    actions: {
      cancel: workflow.actions.cancel === true,
      retryNotes: canRetryNotes,
      applySettings: canApplySettings,
      useSource: canUseSource,
    },
    attention: attentionView,
    summary,
    settingsDiff,
    message: attentionView?.message || overallText(workflow, holdReason),
    source,
    sourceActionLabel,
    error: state.error,
    notice: state.notice,
    action,
    intended,
    busy: Boolean(action),
  };
}
