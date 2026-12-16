// Pure state machine for the stage switches used by future Extension recordings.
// It deliberately does not share the legacy processing-preferences request: the
// backend version fence is shared, but the wire body and draft ownership are not.

const t = (text, params) => (params ? { text, params } : { text });
const done = (state, effects = []) => ({ state, effects });
const isObject = (value) => Boolean(value) && typeof value === "object" && !Array.isArray(value);
const STAGES = ["asr", "diarization", "notes"];
const ADMISSION_STATES = ["enabled", "draining", "disabled"];
export const STAGE_POLICY_ENABLE_COMMAND = "docker compose exec -T app python -m asr_studio.cli stage-policy enable --acknowledge-old-processes-stopped --json";
const GET = {
  method: "GET",
  headers: { Accept: "application/json" },
  credentials: "same-origin",
  cache: "no-store",
};
const cancelRead = { type: "cancel", key: "provider/processing-stage-policy" };
const cancelSave = { type: "cancel", key: "provider/processing-stage-policy-save" };
const POLICY_CHANGED = {
  type: "call", key: "provider/processing-stage-policy-changed",
  name: "processing.stage-policy-changed", args: [],
};

export const initialState = {
  open: false,
  status: "idle", // idle | loading | ready | saving | paused | unsupported | error | conflict
  request: 0,
  mutation: 0,
  revalidating: false, // a background GET from section entry is in flight
  refreshVersion: 0,
  saved: null,
  draft: null,
  error: null,
  notice: null,
  copy: null,
};

function validVersion(value) {
  return Number.isSafeInteger(value) && value >= 1;
}

function unsupportedVersion(payload) {
  return isObject(payload)
    && ((validVersion(payload.contract_version) && payload.contract_version !== 1)
      || (validVersion(payload.format_version) && payload.format_version !== 1));
}

function clonePolicy(policy) {
  return { asr: policy.asr, diarization: policy.diarization, notes: policy.notes };
}

function validPolicy(policy) {
  return isObject(policy) && STAGES.every((stage) => typeof policy[stage] === "boolean");
}

export function normalizeStagePolicy(payload) {
  if (!isObject(payload) || payload.contract_version !== 1 || payload.format_version !== 1
    || !validVersion(payload.preference_version) || !validPolicy(payload.policy) || !isObject(payload.admission)) return null;
  const { admission } = payload;
  if (!ADMISSION_STATES.includes(admission.state) || admission.format_version !== payload.format_version) return null;
  if (admission.reason !== null && typeof admission.reason !== "string") return null;
  if (typeof payload.updated_at !== "string" || payload.updated_at.length === 0) return null;
  return {
    contractVersion: payload.contract_version,
    formatVersion: payload.format_version,
    preferenceVersion: payload.preference_version,
    policy: clonePolicy(payload.policy),
    admission: {
      state: admission.state,
      formatVersion: admission.format_version,
      reason: admission.reason,
    },
    updatedAt: payload.updated_at,
  };
}

function cloneDraft(draft) {
  return clonePolicy(draft);
}

function samePolicy(left, right) {
  return Boolean(left && right) && STAGES.every((stage) => left[stage] === right[stage]);
}

function dirty(state) {
  return Boolean(state.saved && state.draft && !samePolicy(state.saved.policy, state.draft));
}

function readEffect(request, reconcile = false, revalidate = false) {
  return {
    type: "fetch",
    key: "provider/processing-stage-policy",
    url: "/api/processing-stage-policy/v1",
    init: GET,
    ok: "provider/processing-stage-policy-loaded",
    error: "provider/processing-stage-policy-failed",
    meta: revalidate ? { request, reconcile, revalidate } : { request, reconcile },
  };
}

function errorFor(error, kind = "read") {
  const status = Number.isFinite(error?.status) ? error.status : 0;
  if (status === 404 || status === 405) {
    return { code: "unsupported", text: t("Máy chủ chưa hỗ trợ công tắc xử lý cho Extension mới.") };
  }
  if (status === 409 && kind === "save") {
    return { code: "conflict", text: t("Cài đặt đã đổi ở nơi khác. Bản nháp được giữ; hãy tải lại rồi kiểm tra trước khi lưu lại.") };
  }
  if (status === 409) {
    return { code: "conflict", text: t("Cài đặt đã đổi ở nơi khác. Hãy tải lại để kiểm tra phiên bản mới.") };
  }
  return { code: status ? `HTTP_${status}` : "network_error", text: t("Không thể xác minh công tắc xử lý Extension. Hãy thử lại.") };
}

function unsupportedError() {
  return { code: "unsupported_format", text: t("Phiên bản công tắc xử lý Extension chưa được ứng dụng này hỗ trợ.") };
}

function statusFor(saved) {
  return saved.admission.state === "enabled" ? "ready" : "paused";
}

function reconciledDraft(server, draft, baseline) {
  const next = cloneDraft(server.policy);
  if (!draft || !baseline) return next;
  for (const stage of STAGES) {
    if (draft[stage] !== baseline.policy[stage]) next[stage] = draft[stage];
  }
  return next;
}

function saveEffect(state, mutation) {
  const submitted = {
    expected_preference_version: state.saved.preferenceVersion,
    format_version: state.saved.formatVersion,
    ...cloneDraft(state.draft),
  };
  return {
    type: "fetch",
    key: "provider/processing-stage-policy-save",
    url: "/api/processing-stage-policy/v1",
    init: {
      method: "PUT",
      headers: { Accept: "application/json", "Content-Type": "application/json" },
      credentials: "same-origin",
      cache: "no-store",
      body: JSON.stringify(submitted),
    },
    ok: "provider/processing-stage-policy-saved",
    error: "provider/processing-stage-policy-save-failed",
    meta: { mutation, submitted },
  };
}

function acknowledgesSave(saved, meta) {
  const submitted = meta?.submitted;
  return Boolean(saved && isObject(submitted))
    && saved.preferenceVersion === submitted.expected_preference_version + 1
    && saved.formatVersion === submitted.format_version
    && STAGES.every((stage) => saved.policy[stage] === submitted[stage]);
}

function startRead(state, reconcile = false) {
  if (!state.open) return done(state);
  const request = state.request + 1;
  return done({ ...state, status: "loading", request, revalidating: false, refreshVersion: 0, error: null, notice: null }, [readEffect(request, reconcile)]);
}

// An operator gate command changes admission without bumping the shared
// preference version, so entering the section re-reads server truth. A settled
// form reads in the background: status, controls, focus and draft stay; the
// reply merges touched fields like any reconcile read. A pending open/reload
// read is superseded. A PUT owns the slice (its ACK carries fresh admission),
// and error/conflict/unsupported keep their explicit Reload recovery.
function revalidateOnEntry(state, action) {
  if (!state.open || action.section !== "processing" || action.previousSection === "processing") return done(state);
  if (state.status === "loading") return startRead(state, Boolean(state.saved));
  if (!["ready", "paused"].includes(state.status)) return done(state);
  const request = state.request + 1;
  return done({ ...state, request, revalidating: true }, [readEffect(request, true, true)]);
}

// The workflow form shares the server's preference version, but not these
// booleans. Its response is only a reason to read server truth, never permission
// to advance our CAS baseline without reconciling the actual stage policy.
function observeWorkflowVersion(state, action) {
  const version = action.response?.body?.version;
  if (!state.open || !validVersion(version)
    || (state.saved && version <= state.saved.preferenceVersion)) return done(state);
  const next = { ...state, refreshVersion: Math.max(state.refreshVersion || 0, version) };
  if (["loading", "saving", "error", "conflict", "unsupported"].includes(state.status)) return done(next);
  return startRead(next, true);
}

function invalidResponse(state, source = "read") {
  return done({
    ...state,
    status: "error",
    error: {
      code: "invalid_response",
      source,
      text: t("Máy chủ trả về công tắc xử lý Extension không hợp lệ.")
    },
    notice: null,
  });
}

export function reduce(state, action) {
  switch (action.type) {
    case "provider/dialog-opened": {
      const request = state.request + 1;
      return done({ ...state, open: true, status: "loading", request, revalidating: false, refreshVersion: 0, saved: null, draft: null, error: null, notice: null, copy: null }, [readEffect(request)]);
    }
    case "provider/dialog-closed":
      return done({ ...initialState, request: state.request + 1, mutation: state.mutation + 1 }, [cancelRead, cancelSave]);
    case "provider/processing-stage-policy-reload-requested":
      return startRead(state, true);
    case "provider/settings-section-selected":
      return revalidateOnEntry(state, action);
    case "provider/processing-preferences-loaded":
    case "provider/processing-preferences-saved":
      return observeWorkflowVersion(state, action);
    case "provider/processing-stage-policy-loaded": {
      if (!state.open || action.meta?.request !== state.request) return done(state);
      const current = { ...state, revalidating: false };
      const saved = normalizeStagePolicy(action.response?.body);
      if (!saved) {
        if (unsupportedVersion(action.response?.body)) {
          return done({ ...current, status: "unsupported", error: unsupportedError(), notice: null });
        }
        return invalidResponse(current);
      }
      const draft = action.meta?.reconcile === true
        ? reconciledDraft(saved, state.draft, state.saved)
        : cloneDraft(saved.policy);
      const confirmed = {
        ...current,
        status: statusFor(saved),
        saved,
        draft,
        refreshVersion: 0,
        error: null,
        // A background revalidation does not retract an earlier acknowledged save.
        notice: action.meta?.revalidate === true ? state.notice : null,
      };
      // A workflow response may arrive while this older read is in flight.
      // Consume that observation once; never poll or retry a failed save.
      return state.refreshVersion > saved.preferenceVersion
        ? startRead(confirmed, true) : done(confirmed);
    }
    case "provider/processing-stage-policy-failed": {
      if (!state.open || action.meta?.request !== state.request) return done(state);
      const error = errorFor(action.error);
      return done({ ...state, revalidating: false, status: error.code === "unsupported" ? "unsupported" : error.code === "conflict" ? "conflict" : "error", error, notice: null });
    }
    case "provider/processing-stage-policy-edited": {
      if (!state.draft || state.status === "saving" || !STAGES.includes(action.field) || typeof action.value !== "boolean") return done(state);
      return done({ ...state, draft: { ...state.draft, [action.field]: action.value }, error: null, notice: null });
    }
    case "provider/processing-stage-policy-save-requested": {
      if (!state.open || !state.saved || !state.draft || !dirty(state) || !["ready", "paused"].includes(state.status)) return done(state);
      const mutation = state.mutation + 1;
      // A background section-entry read must not settle this PUT's status.
      if (state.revalidating) {
        const request = state.request + 1;
        return done({ ...state, status: "saving", request, revalidating: false, mutation, error: null, notice: null }, [cancelRead, saveEffect(state, mutation)]);
      }
      return done({ ...state, status: "saving", mutation, error: null, notice: null }, [saveEffect(state, mutation)]);
    }
    case "provider/processing-stage-policy-saved": {
      if (!state.open || action.meta?.mutation !== state.mutation) return done(state);
      const saved = normalizeStagePolicy(action.response?.body);
      if (!saved) {
        if (unsupportedVersion(action.response?.body)) {
          return done({ ...state, status: "unsupported", error: unsupportedError(), notice: null });
        }
        return invalidResponse({ ...state, status: "error" }, "mutation");
      }
      if (!acknowledgesSave(saved, action.meta)) return invalidResponse({ ...state, status: "error" }, "mutation");
      const confirmed = { ...state, status: statusFor(saved), saved, draft: cloneDraft(saved.policy), refreshVersion: 0, error: null, notice: t("Đã lưu công tắc xử lý cho bản ghi Extension mới.") };
      const next = state.refreshVersion > saved.preferenceVersion ? startRead(confirmed, true) : done(confirmed);
      return done(next.state, [POLICY_CHANGED, ...next.effects]);
    }
    case "provider/processing-stage-policy-save-failed": {
      if (!state.open || action.meta?.mutation !== state.mutation) return done(state);
      const error = errorFor(action.error, "save");
      return done({ ...state, status: error.code === "unsupported" ? "unsupported" : error.code === "conflict" ? "conflict" : "error", error, notice: null });
    }
    case "provider/processing-stage-policy-copy-requested":
      if (!state.open) return done(state);
      return done({ ...state, copy: null }, [{
        type: "call",
        key: "provider/processing-stage-policy-copy",
        name: "clipboard.write",
        args: [STAGE_POLICY_ENABLE_COMMAND],
        ok: "provider/processing-stage-policy-copy-succeeded",
        error: "provider/processing-stage-policy-copy-failed",
        meta: { request: state.request },
      }]);
    case "provider/processing-stage-policy-copy-succeeded":
      return state.open && action.meta?.request === state.request ? done({ ...state, copy: "copied" }) : done(state);
    case "provider/processing-stage-policy-copy-failed":
      if (!state.open || action.meta?.request !== state.request) return done(state);
      return done({ ...state, copy: "selected" }, [{ type: "call", key: "provider/processing-stage-policy-select", name: "processing.select-command", args: [] }]);
    default:
      return done(state);
  }
}

export function selectStagePolicy(state) {
  const saved = state?.saved;
  const draft = state?.draft;
  const admission = saved?.admission || null;
  const effective = draft ? {
    asr: draft.asr,
    diarization: draft.asr && draft.diarization,
    notes: draft.asr && draft.notes,
  } : null;
  const controls = draft ? {
    asr: state.status === "loading" || state.status === "saving",
    diarization: state.status === "loading" || state.status === "saving" || !draft.asr,
    notes: state.status === "loading" || state.status === "saving" || !draft.asr,
  } : { asr: true, diarization: true, notes: true };
  const dirtyState = dirty(state || {});
  const message = state?.status === "paused"
    ? state.saved?.admission.state === "draining"
      ? t("Máy chủ đang chuyển trạng thái. Stage chưa chạy.")
      : t("Máy chủ chưa cho phép chạy stage. Bản ghi không được xem là đã xử lý.")
    : state?.status === "unsupported"
      ? t("Máy chủ chưa công bố hỗ trợ công tắc xử lý cho Extension mới.")
      : null;
  const gate = admission ? {
    enabled: admission.state === "enabled",
    state: admission.state,
    label: admission.state === "enabled" ? t("Bật") : t("Tạm dừng"),
    reason: admission.reason,
    reasonText: admission.state === "enabled"
      ? admission.reason || t("Máy chủ đang cho phép tự động xử lý các bản ghi Extension mới.")
      : admission.state === "draining"
        ? t("Đang rút phiên xử lý ({reason}).", { reason: admission.reason || "draining" })
        : admission.reason === "execution_not_ready"
          ? t("Chưa xác nhận các tiến trình cũ đã dừng sau khi nâng cấp (execution_not_ready).")
          : admission.reason
            ? t("Lý do: {reason}.", { reason: admission.reason })
            : t("Máy chủ đang tạm dừng nhận xử lý tự động."),
    command: STAGE_POLICY_ENABLE_COMMAND,
  } : null;
  return {
    status: state?.status || "idle",
    draft,
    saved,
    admission,
    gate,
    copyStatus: state?.copy === "copied"
      ? t("Đã sao chép lệnh.")
      : state?.copy === "selected"
        ? t("Lệnh đã được chọn. Nhấn Ctrl+C hoặc ⌘C để sao chép.")
        : null,
    effective,
    controls,
    dirty: dirtyState,
    loading: state?.status === "loading",
    saving: state?.status === "saving",
    canSave: Boolean(state?.open && draft && saved && dirtyState && ["ready", "paused"].includes(state.status)),
    version: saved?.preferenceVersion || null,
    formatVersion: saved?.formatVersion || null,
    notice: state?.notice || null,
    error: state?.error || null,
    message,
  };
}
