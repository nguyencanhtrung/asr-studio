// Pure core of the provider connections (ChatGPT and Google Antigravity): state, one reducer for every
// provider, selectors. No DOM, network, timer, storage or clock: node --test loads this file directly.
// Contract: docs/adr/0010-frontend-reducer-core.md; state table: docs/frontend-design.md §11.6.
//
// A provider is a plain-data descriptor (endpoints, login kind, poll delays, effort support, storage
// key, copy). The flows (load, login, poll, cancel, save, verify, disconnect) are written once;
// a difference between providers is a descriptor field, read by a small branch.
// Time enters through `now` on the action (the runner stamps it); stale replies are dropped by ids in the state.
//
// User-visible text is data: t(text, params) only keeps the Vietnamese source string; the view translates it
// with the real t(). A param is a primitive, a t() result, a timestamp() marker, or an array of those.

import { combine } from "./store.js";
import { asrDisplayName, asrModelText, bytes, errorMessageForCode, isAsrModelId, isAsrModelRow } from "./shell-core.js";
import { ASR_MODEL_GUIDANCE } from "./task-core.js";
import { initialState as extensionDevicesInitialState, reduce as reduceExtensionDevices } from "./extension-devices-core.js";
import { initialState as processingPreferencesInitialState, reduce as reduceProcessingPreferences } from "./processing-preferences-core.js";
import { initialState as processingStagePolicyInitialState, reduce as reduceProcessingStagePolicy } from "./processing-stage-policy-core.js";

const t = (text, params) => (params ? { text, params } : { text });
const fill = (message, params) => ({ ...message, params });
export const timestamp = (value) => ({ fmt: "timestamp", value });

const KNOWN = ["connected", "disconnected", "reconnect_required"];
const SESSION_DONE = ["connected", "cancelled", "expired", "failed"];
const VIETNAMESE = /[À-ỹ]/u;
const CHOICE_CHANGED = {
  type: "call",
  key: "provider/choice-changed",
  name: "provider.choice-changed",
  args: ["provider-owner-changed"],
};

const EFFORT_LABELS = {
  none: t("Không suy luận (none)"),
  low: t("Thấp (low)"),
  medium: t("Trung bình (medium)"),
  high: t("Cao (high)"),
  xhigh: t("Rất cao (xhigh)"),
  max: t("Tối đa (max)"),
};
const DEFAULT_EFFORT_LABEL = t("Mặc định của model");

// Request errors every provider shares (the old connectionRequest table).
const REQUEST_ERRORS = {
  revocation_unconfirmed: t("Chưa xác nhận thu hồi phiên ChatGPT cũ. Hãy thử lại hoặc thu hồi quyền trong ChatGPT → Cài đặt → Mức sử dụng."),
  provider_busy: t("Một thao tác ChatGPT khác đang chạy. Hãy đợi một chút rồi thử lại."),
  provider_timeout: t("ChatGPT chưa phản hồi trong thời gian cho phép. Bạn có thể thử lại."),
  NETWORK_ERROR: t("Không kết nối được với máy chủ trên máy này."),
  INVALID_AUTHORIZATION_URL: t("Máy chủ trả về địa chỉ đăng nhập không hợp lệ."),
  UNSAFE_AUTHORIZATION_URL: t("Máy chủ không được gửi thông tin nhận dạng nhạy cảm đến trình duyệt."),
  INVALID_LOGIN_SESSION: t("Máy chủ trả về phiên đăng nhập không hợp lệ."),
  INVALID_LOGIN_STATUS: t("Máy chủ trả về trạng thái phiên đăng nhập không hợp lệ."),
  CANCEL_NOT_CONFIRMED: t("Máy chủ chưa hủy được phiên đăng nhập."),
  POPUP_BLOCKED: t("Trình duyệt đang chặn cửa sổ đăng nhập. Cho phép mở cửa sổ cho không gian làm việc này rồi thử lại."),
  SIGN_IN_FAILED: t("Không thể hoàn tất đăng nhập ChatGPT."),
  invalid_callback_url: t("URL callback không đúng với phiên đăng nhập hoặc cấu hình loopback. Hãy dán lại URL đầy đủ."),
  callback_replayed: t("URL callback này đã được dùng. Hãy bắt đầu hoặc tiếp tục phiên đăng nhập hiện tại."),
  invalid_registration_name: t("Tên đăng ký ChatGPT không hợp lệ."),
  registration_recreation_unavailable: t("Không thể tạo lại đăng ký ChatGPT từ kết nối hiện tại."),
  INVALID_PROVIDER_STATUS: t("Máy chủ chưa công bố trạng thái kết nối ChatGPT hợp lệ."),
  DISCONNECT_NOT_CONFIRMED: t("Máy chủ chưa xác nhận đã ngắt kết nối ChatGPT."),
  provider_reconnect_required: t("Tài khoản ChatGPT cần đăng nhập lại trước khi tiếp tục."),
  chatgpt_reconnect_required: t("Tài khoản ChatGPT cần đăng nhập lại trước khi tiếp tục."),
  reconnect_required: t("Tài khoản ChatGPT cần đăng nhập lại trước khi tiếp tục."),
  provider_auth_error: t("ChatGPT không chấp nhận thông tin đăng nhập hiện tại. Hãy kết nối lại tài khoản."),
  subscription_sharing_invalid_user: t("ChatGPT không chấp nhận thông tin đăng nhập hiện tại. Hãy kết nối lại tài khoản."),
  chatpass_v2_scope_not_authorized: t("Tài khoản chưa cấp quyền dùng gói ChatGPT. Hãy kết nối lại và cấp quyền cần thiết."),
  chatpass_v2_invalid_authorization_context: t("Cấu hình cấp quyền ChatGPT không hợp lệ. Hãy kiểm tra cấu hình kết nối trước khi đăng nhập lại."),
  scope_not_authorized: t("Tài khoản chưa cấp quyền dùng gói ChatGPT. Hãy kết nối lại và cấp quyền cần thiết."),
  invalid_grant: t("Quyền đăng nhập ChatGPT đã hết hạn. Hãy kết nối lại tài khoản."),
  invalid_refresh_token: t("Quyền đăng nhập ChatGPT đã hết hạn. Hãy kết nối lại tài khoản."),
  token_expired: t("Quyền đăng nhập ChatGPT đã hết hạn. Hãy kết nối lại tài khoản."),
  refresh_token_expired: t("Quyền đăng nhập ChatGPT đã hết hạn. Hãy kết nối lại tài khoản."),
  refresh_token_invalidated: t("Quyền đăng nhập ChatGPT đã hết hạn. Hãy kết nối lại tài khoản."),
  refresh_token_reused: t("Quyền đăng nhập ChatGPT đã hết hạn. Hãy kết nối lại tài khoản."),
  model_not_available: t("Model đã chọn không khả dụng với tài khoản ChatGPT này. Hãy chọn model khác."),
  model_unavailable: t("Model đã chọn không khả dụng với tài khoản ChatGPT này. Hãy chọn model khác."),
  invalid_reasoning_effort: t("Mức suy luận này không được model đã chọn hỗ trợ."),
};

function defaultError(code, status, provider) {
  if (Object.hasOwn(REQUEST_ERRORS, code) && provider !== "antigravity") return REQUEST_ERRORS[code];
  const shared = errorMessageForCode(code, status, provider);
  if (shared) return shared;
  if (status === 401) return t("Phiên truy cập không gian làm việc không còn hợp lệ. Hãy mở lại liên kết trong terminal.");
  if (status === 403) return t("ChatGPT đã từ chối yêu cầu. Hãy kiểm tra quyền truy cập tài khoản rồi thử lại.");
  if (status === 404) return t("Không tìm thấy phiên hoặc dữ liệu yêu cầu.");
  if (status === 409) return t("Trạng thái đã thay đổi. Hãy tải lại thông tin rồi thử lại.");
  if (status === 429) return t("Yêu cầu đã chạm giới hạn hiện tại. Hãy kiểm tra mức sử dụng ChatGPT.");
  if (status >= 500) return t("Máy chủ chưa thể hoàn tất yêu cầu. Hãy thử lại sau.");
  return t("Không thể hoàn tất thao tác. Hãy kiểm tra trạng thái rồi thử lại.");
}

// A server string is kept only when it is Vietnamese; our own t() result is kept as it is.
function localizedError(code, message, status, provider) {
  const shared = errorMessageForCode(code, status, provider);
  if (shared && ["provider_busy", "provider_in_use", "provider_unavailable"].includes(code)) return shared;
  if (Object.hasOwn(REQUEST_ERRORS, code) && provider !== "antigravity") return REQUEST_ERRORS[code];
  if (typeof message === "string" && VIETNAMESE.test(message)) return message;
  if (message && typeof message === "object") return message;
  if (shared) return shared;
  return defaultError(code, status, provider);
}

// Runner error {message, status?, body?} -> {code, message, status}.
function requestError(error, provider) {
  if (error.status === undefined) return { code: "NETWORK_ERROR", message: REQUEST_ERRORS.NETWORK_ERROR, status: 0 };
  const status = error.status;
  const payload = error.body && typeof error.body === "object" ? error.body : null;
  const detail = payload && (payload.detail || payload.error);
  if (detail && typeof detail === "object") {
    const code = typeof detail.code === "string" ? detail.code : `HTTP_${status}`;
    return { code, message: localizedError(code, detail.message, status, provider), status };
  }
  const code = `HTTP_${status}`;
  const text = typeof detail === "string" && detail.trim() ? detail.trim() : "";
  return { code, message: localizedError(code, text, status, provider), status };
}

const GENERIC_ERROR = { code: "CONNECTION_ERROR" }; // a 2xx reply that is not the expected JSON object

export const CHATGPT = {
  id: "chatgpt",
  launcherName: "OpenAI",
  endpoints: {
    providers: "/api/providers",
    preferences: "/api/notes-preferences",
    models: "/api/providers/chatgpt/models",
    loginSessions: "/api/providers/chatgpt/login-sessions",
    registrationRecreate: "/api/providers/chatgpt/registration/recreate",
    verify: "/api/providers/chatgpt/verify",
    connection: "/api/providers/chatgpt/connection",
  },
  catalog: "preferences", // the saved choice lives in /api/notes-preferences; saving PUTs it there
  storageKey: "asr.chatgpt.pendingLogin",
  login: {
    kind: "popup", // reserve a window, then send it to the authorization URL
    firstPoll: 500,
    poll: 1000,
    clientExpiry: true, // the poll ends the login when expires_at has passed
    restoreExpired: "poll", // a restored login is polled once; the poll finds it expired
    pollErrors: "retry", // a failed poll shows "check again"; no automatic retry
    cancelDisables: true,
    cancelStrict: true, // a cancel reply with an unknown status is an error
    clearOnFinish: true, // finishing a login clears the error and the message of the page
  },
  strictStatus: true, // a status outside connected/disconnected/reconnect_required is not a valid answer
  loadFailure: "keep-last", // a failed load keeps the last known status
  exclusive: false, // saving and verifying can overlap
  verifyWithEffort: true,
  confirmDisconnect: true, // two steps: ask, then DELETE; the reply must say disconnected
  clearMessages: true, // opening the dialog or starting a login clears the message line
  effort: { kind: "per-model", initial: "default" },
  reconnect: {
    suffix: "reconnect_required",
    ignoreStatus: 401, // a 401 is the workspace session, not the provider
    lowercase: true,
    codes: [
      "provider_auth_error",
      "subscription_sharing_invalid_user",
      "scope_not_authorized",
      "chatpass_v2_scope_not_authorized",
      "chatpass_v2_invalid_authorization_context",
      "invalid_grant",
      "invalid_refresh_token",
      "token_expired",
      "refresh_token_expired",
      "refresh_token_invalidated",
      "refresh_token_reused",
    ],
    local: false, // refresh the status first; no local guess
  },
  errorStyle: "chatgpt",
  errors: {},
  copy: {
    status: {
      connected: t("Đã kết nối"),
      reconnect_required: t("Cần đăng nhập lại"),
      disconnected: t("Chưa kết nối"),
      other: t("Chưa rõ trạng thái"),
    },
    loading: t("Đang kiểm tra"),
    unavailable: t("Không khả dụng"),
    unreadable: t("Không đọc được trạng thái"),
    noVerification: t("Chưa kiểm tra"),
    noAccount: t("Chưa có thông tin"),
    invalidStatus: t("Máy chủ chưa công bố trạng thái kết nối ChatGPT hợp lệ."),
    pending: t("Đang chờ bạn hoàn tất đăng nhập trong cửa sổ ChatGPT…"),
    pollFailed: t("Chưa đọc được trạng thái đăng nhập. Bạn có thể thử kiểm tra lại."),
    windowTitle: "Continue with ChatGPT",
    windowText: t("Đang chuẩn bị đăng nhập ChatGPT…"),
    replaced: t("Đã thay thế phiên đăng nhập đang chờ. Hãy tiếp tục ở cửa sổ ChatGPT mới; phản hồi từ cửa sổ cũ sẽ bị bỏ qua."),
    windowClosed: t("Cửa sổ đăng nhập đã đóng. Hãy hủy phiên này rồi bắt đầu lại."),
    loginConnected: t("Đã xác thực tài khoản ChatGPT."),
    callbackPending: t("Dán toàn bộ URL callback sau khi đăng nhập trên máy khác, rồi gửi để hoàn tất ở đây."),
    callbackSubmitting: t("Đang gửi URL callback…"),
    callbackFailed: t("URL callback chưa được chấp nhận. Hãy kiểm tra và dán lại URL đầy đủ."),
    callbackSubmitted: t("Đã gửi URL callback. Đang chờ máy chủ xác nhận…"),
    loginCancelled: t("Đã hủy đăng nhập ChatGPT."),
    loginExpired: t("Phiên đăng nhập đã hết hạn. Hãy bắt đầu lại để kết nối ChatGPT."),
    loginFailed: t("Đăng nhập ChatGPT chưa hoàn tất."),
    loginFailedError: t("Không thể hoàn tất đăng nhập ChatGPT."),
    choose: t("Chọn model"),
    noModels: t("Chưa có model khả dụng"),
    unavailableOption: t("{model} — không khả dụng với tài khoản này"),
    connectToLoad: t("Kết nối ChatGPT để tải model"),
    unavailableSaved: t("Model đã lưu “{model}” hiện không khả dụng. Hãy chọn model khác để thay đổi lựa chọn."),
    chooseToSave: t("Chọn model rồi lưu để dùng cho notes."),
    unsavedModel: t("Lựa chọn mới chưa được lưu."),
    unsavedEffort: t("Mức suy luận mới chưa được lưu."),
    saving: t("Đang lưu model…"),
    saved: t("Đã lưu {model} · effort {effort} cho notes."),
    saveFailed: t("Chưa lưu được model. Lựa chọn đã lưu trước đó vẫn được giữ nguyên."),
    verifying: t("Đang chạy một yêu cầu kiểm tra tổng hợp…"),
    verified: t("Đã xác minh {model} · effort {effort} lúc {time}."),
    verifyFailed: t("Không xác minh được kết nối. Yêu cầu không được tự động gửi lại."),
    disconnecting: t("Đang ngắt kết nối…"),
    disconnect: t("Ngắt kết nối"),
    disconnectedRemote: t("Đã xóa thông tin đăng nhập trong không gian làm việc và xác nhận thu hồi quyền truy cập từ xa."),
    disconnectedLocal: t("Đã ngắt kết nối trong không gian làm việc. ChatGPT chưa xác nhận thu hồi quyền từ xa; hãy kiểm tra ChatGPT → Cài đặt → Mức sử dụng."),
    recreateStarted: t("Đã ngắt kết nối ChatGPT hiện tại. Hãy kết nối lại để tiếp tục tạo Notes qua ChatGPT. Model và effort đã lưu sẽ được dùng lại. Hãy tiếp tục trong cửa sổ ChatGPT mới."),
    recreateConnected: t("Đã tạo lại đăng ký ASR Studio và xác thực tài khoản ChatGPT. Model và effort đã lưu được giữ nguyên."),
    recreateSubmitting: t("Đang tạo lại đăng ký…"),
    recreate: t("Đăng ký lại"),
    recreateConfirm: t("Tạo lại đăng ký và đăng nhập"),
  },
};

export const ANTIGRAVITY = {
  id: "antigravity",
  launcherName: "Google",
  overviewName: "Google Antigravity",
  endpoints: {
    providers: "/api/providers",
    preferences: null,
    models: "/api/providers/antigravity/models",
    preference: "/api/providers/antigravity/preference",
    loginSessions: "/api/providers/antigravity/login-sessions",
    verify: "/api/providers/antigravity/verify",
    connection: "/api/providers/antigravity/connection",
  },
  catalog: "self", // the catalog carries the saved model and effort; saving PUTs the provider preference
  storageKey: "asr.antigravity.pendingLogin",
  login: {
    kind: "code", // a link and a code input shown in the dialog; polling starts at once
    firstPoll: 0,
    poll: 1000,
    pollError: 2000,
    clientExpiry: false,
    restoreExpired: "discard", // an expired stored login is dropped without a request
    pollErrors: "reschedule",
    cancelDisables: false,
    cancelStrict: false, // any cancel reply ends the login
    clearOnFinish: false,
  },
  strictStatus: false,
  loadFailure: "badge-error",
  exclusive: true, // one operation at a time: save, verify, disconnect
  verifyWithEffort: false,
  confirmDisconnect: true,
  clearMessages: false,
  effort: { kind: "fixed", initial: "high" },
  effortLabels: { medium: "Medium", high: "High" },
  reconnect: {
    suffix: undefined,
    ignoreStatus: undefined,
    lowercase: false,
    codes: ["reconnect_required", "provider_disconnected"],
    local: true, // mark the status reconnect_required/disconnected at once, then refresh it
  },
  errorStyle: "antigravity",
  errors: {
    omp_unavailable: t("Bản cài này chưa có OMP 18.5.0. Hãy dựng lại image có runner đã pin."),
    omp_invalid_runtime: t("OMP không đáp ứng cấu hình cô lập bắt buộc."),
    login_unconfirmed: t("Đăng nhập AGY đã xong nhưng AGY báo chưa đăng nhập hoặc không có model. Hãy thử kết nối lại."),
    login_rejected: t("Google không chấp nhận mã đăng nhập. Hãy kết nối lại và dán mã mới."),
    reconnect_required: t("Phiên Google Antigravity không còn hiệu lực. Hãy kết nối lại."),
    provider_disconnected: t("Hãy kết nối Google Antigravity trước."),
    provider_quota: t("Tài khoản hoặc model Antigravity đã chạm giới hạn hiện tại."),
    model_unavailable: t("Model này không còn khả dụng với tài khoản Antigravity."),
    provider_timeout: t("AGY hoặc Google Antigravity không phản hồi trong thời gian cho phép."),
    DISCONNECT_NOT_CONFIRMED: t("Máy chủ chưa xác nhận đã ngắt kết nối Antigravity."),
  },
  copy: {
    status: {
      connected: t("Đã kết nối"),
      reconnect_required: t("Cần kết nối lại"),
      disconnected: t("Chưa kết nối"),
      other: t("Không khả dụng"),
    },
    loading: t("Đang kiểm tra"),
    unavailable: t("Không khả dụng"),
    unreadable: null,
    noVerification: null,
    noAccount: t("Chưa có thông tin"),
    invalidStatus: t("Thiếu trạng thái Antigravity."),
    pending: t("Hoàn tất đăng nhập Google trong trang vừa mở, rồi dán mã vào ô bên dưới."),
    invalidUrl: t("AGY trả về URL đăng nhập không hợp lệ."),
    unsafeUrl: t("AGY trả về URL đăng nhập không an toàn."),
    serverError: t("Không hoàn tất được thao tác Antigravity. Yêu cầu không được tự động gửi lại."),
    otherError: t("Không hoàn tất được thao tác Antigravity."),
    loginConnected: t("Đã kết nối Google Antigravity qua AGY."),
    loginCancelled: t("Đã hủy đăng nhập Antigravity."),
    choose: t("Chọn model Antigravity"),
    noModels: t("Không có model Antigravity khả dụng"),
    unavailableOption: t("{model} — không còn khả dụng"),
    unavailableSaved: t("Model đã lưu không còn trong catalog. Hãy chọn model khác."),
    connectToLoad: t("Kết nối Antigravity để tải model"),
    unsavedModel: t("Lựa chọn mới chưa được lưu."),
    unsavedEffort: t("Lựa chọn mới chưa được lưu."),
    saved: t("Đã lưu {model} · mức suy nghĩ {effort} cho Antigravity."),
    verifying: t("Đang gửi một yêu cầu tổng hợp qua model đã chọn…"),
    verified: t("Đã xác minh {model} lúc {time}."),
    verifyFailed: t("Kiểm tra thất bại; yêu cầu không được tự động gửi lại."),
    disconnecting: t("Đang ngắt kết nối…"),
    disconnect: t("Ngắt kết nối"),
    disconnectedLocal: t("Đã ngắt kết nối Antigravity trong ứng dụng. Đăng nhập AGY CLI vẫn còn trên máy chủ này."),
  },
};

// Header buttons: visible status and the spoken equivalent for each launcher state.
const LAUNCHER_COPY = {
  loading: [t("Đang kiểm tra"), t("đang kiểm tra trạng thái")],
  connected: [t("Đã kết nối"), t("đã kết nối")],
  reconnect_required: [t("Cần đăng nhập lại"), t("cần đăng nhập lại")],
  disconnected: [t("Chưa kết nối"), t("chưa kết nối")],
  error: [t("Không khả dụng"), t("không đọc được trạng thái")],
};

function initial(d) {
  return {
    id: d.id,
    info: null, // the provider object of /api/providers
    launcher: null, // {status, account}: what the header button shows; null until a status is known
    badge: { state: "loading", text: d.copy.loading },
    statusText: null,
    summary: null, // last verification, as text data; null hides the row
    loading: false,
    loadId: 0, // id of the latest load; other replies are stale
    headerGen: null, // loadId when the page-load status read started
    models: [],
    modelOptions: null, // option list of the model select, as data; null leaves the page markup alone
    selectedModel: "",
    savedModel: "",
    selectedEffort: d.effort.initial,
    savedEffort: d.effort.initial,
    // The owner pair is the provider's committed setting, separate from the
    // workflow draft shown in Automatic processing. Keep it while a catalog
    // read is loading or fails; never borrow it from the other provider.
    ownerModel: null,
    ownerEffort: d.effort.initial,
    ownerKnown: false,
    ownerFence: 0, // successful owner saves fence owner-bearing reads already in flight
    catalogStatus: "idle", // idle | loading | ready | error
    preferences: { provider: null, models: {}, reasoning_effort: "default", reasoning_efforts: {} },
    modelStatus: { state: "", text: null },
    verifyResult: { state: "", text: null },
    message: null,
    error: null, // {code, text, retryPoll}
    login: null, // {id, expiresAt}
    loginGen: 0, // id of the latest login/poll run; other replies are stale
    loginCopy: null,
    loginLink: null,
    inputPrompt: null,
    inputOpen: false,
    callbackPending: false,
    callbackRequest: 0,
    recreatingRegistration: false,
    recreateConfirming: false,
    recreateName: "ASR Studio",
    signInDisabled: false,
    cancelling: false,
    pending: { save: false, verify: false, disconnect: false, recreate: false },
    confirming: false, // chatgpt: the "keep or disconnect" question is open
    afterLoad: null, // "disconnected": answer notes.js when the load that follows a disconnect settles
    ui: null, // one-shot request to the view: focus:* or clear-input
  };
}

export const initialState = { chatgpt: initial(CHATGPT), antigravity: initial(ANTIGRAVITY), launcher: { section: "ai" }, asr: { status: "idle", models: [], diarization: null, request: 0, copy: null, installer: { available: false, models_writable: false }, open: false, notice: null }, devices: extensionDevicesInitialState, processingPreferences: processingPreferencesInitialState, processingStagePolicy: processingStagePolicyInitialState };

const done = (state, effects = []) => ({ state, effects });
const isObject = (value) => Boolean(value) && typeof value === "object" && !Array.isArray(value);

function call(d, key, op, url, { method = "GET", body, id, extra } = {}) {
  const headers = { Accept: "application/json" };
  if (method !== "GET" && method !== "HEAD") headers["Content-Type"] = "application/json";
  const init = { method, headers, credentials: "same-origin", cache: "no-store" };
  if (body !== undefined) init.body = JSON.stringify(body);
  return {
    type: "fetch",
    key: `${d.id}/${key}`,
    url,
    init,
    ok: "provider/response",
    error: "provider/request-failed",
    meta: { provider: d.id, op, id, ...extra },
  };
}

const loginUrl = (d, id, tail = "") => `${d.endpoints.loginSessions}/${encodeURIComponent(id)}${tail}`;
const windowEffect = (d, op, extra) => ({ type: "open-window", key: `${d.id}/login-window`, op, meta: { provider: d.id }, ...extra });
const pollWait = (d, delay, gen) => ({ type: "schedule", key: `${d.id}/poll-wait`, delay, action: { type: "provider/poll-due", provider: d.id, gen } });
const stopPoll = (d) => [{ type: "cancel", key: `${d.id}/poll-wait` }, { type: "cancel", key: `${d.id}/poll` }];
const persist = (d, login) =>
  login
    ? { type: "storage", key: d.storageKey, area: "session", op: "write", value: JSON.stringify(login) }
    : { type: "storage", key: d.storageKey, area: "session", op: "remove" };

// ---- errors ----

function errorText(d, error) {
  const code = (error && error.code) || "CONNECTION_ERROR";
  if (d.errorStyle === "chatgpt") return localizedError(code, error && error.message, error && error.status, d.id);
  if (["provider_busy", "provider_in_use", "provider_unavailable"].includes(code)) {
    const shared = errorMessageForCode(code, error && error.status, d.id);
    if (shared) return shared;
  }
  const known = Object.hasOwn(d.errors, error?.code) ? d.errors[error.code] : null;
  if (known) return known;
  if (code === "NETWORK_ERROR") return REQUEST_ERRORS.NETWORK_ERROR;
  if (error && error.status === 429) return d.errors.provider_quota;
  if (error && error.status >= 500) return d.copy.serverError;
  return errorMessageForCode(code, error && error.status, d.id) || d.copy.otherError;
}

function showError(d, s, error, retryPoll = false) {
  return { ...s, error: { code: (error && error.code) || "CONNECTION_ERROR", text: errorText(d, error), retryPoll } };
}

function needsReconnect(d, error) {
  const rule = d.reconnect;
  if (!error || error.status === rule.ignoreStatus) return false;
  const raw = String(error.code || "");
  const code = rule.lowercase ? raw.toLowerCase() : raw;
  return (rule.suffix !== undefined && code.endsWith(rule.suffix)) || rule.codes.includes(code);
}

// ---- provider status ----

function launcherOf(status, account) {
  return { status: KNOWN.includes(status) ? status : "error", account: account || "" };
}

function modelName(s, modelId) {
  return s.models.find((model) => model.id === modelId)?.display_name || modelId;
}

function summaryOf(d, s, verification) {
  if (!(verification && verification.model && verification.verified_at)) return null;
  const name = modelName(s, verification.model);
  if (!d.verifyWithEffort) return [name, " · ", timestamp(verification.verified_at)];
  return [name, t(" · effort {effort} · ", { effort: verification.reasoning_effort || "default" }), timestamp(verification.verified_at)];
}

function applyVerification(d, s, verification) {
  if (!s.info) return s;
  return { ...s, info: { ...s.info, verification }, summary: summaryOf(d, s, verification) };
}

// The old renderProvider: the new status reaches the badge, the ledger, the verification row and the header button.
// Only a full provider response is allowed to replace the committed owner pair. Cached or synthetic status
// objects are normalized back to the reducer's owner fields so a stale info object cannot undo a newer save.
function applyProvider(d, s, info, { ownerAuthority = false } = {}) {
  const nextInfo = { ...info };
  if (!ownerAuthority) {
    if (s.ownerKnown) {
      nextInfo.saved_model = s.ownerModel;
      nextInfo.reasoning_effort = s.ownerEffort;
    } else {
      delete nextInfo.saved_model;
      delete nextInfo.reasoning_effort;
    }
  }
  const status = nextInfo.status;
  const text = KNOWN.includes(status) ? d.copy.status[status] : d.copy.status.other;
  const hasOwnerModel = ownerAuthority && Object.hasOwn(info, "saved_model");
  const hasOwnerEffort = ownerAuthority && Object.hasOwn(info, "reasoning_effort");
  const owner = ownerAuthority && (hasOwnerModel || hasOwnerEffort)
    ? {
      ownerModel: typeof info.saved_model === "string" && info.saved_model ? info.saved_model : null,
      ownerEffort: typeof info.reasoning_effort === "string" && info.reasoning_effort ? info.reasoning_effort : d.effort.initial,
      ownerKnown: true,
    }
    : {};
  return {
    ...s,
    ...owner,
    info: nextInfo,
    badge: { state: KNOWN.includes(status) ? status : "error", text },
    statusText: text,
    summary: summaryOf(d, s, nextInfo.verification),
    launcher: launcherOf(status, nextInfo.account?.label),
  };
}

function placeholderOptions(label) {
  return [{ value: "", label, disabled: false }];
}

function clearModels(d, s, { preserveForm = false } = {}) {
  return {
    ...s,
    models: [],
    modelOptions: placeholderOptions(d.copy.connectToLoad),
    // Keep the historical Settings form behavior for ordinary disconnects:
    // clearing the live selection must not erase the last saved label. A
    // fenced stale owner read preserves both values explicitly.
    ...(preserveForm ? {} : { selectedModel: "" }),
  };
}

function localReconnect(d, s, error, { preserveForm = false } = {}) {
  const status = error.code === "provider_disconnected" ? "disconnected" : "reconnect_required";
  const info = { id: d.id, connection_version: 0, ...s.info, status, account: null, verification: null };
  return applyProvider(d, clearModels(d, s, { preserveForm }), info);
}

// ---- load: providers -> (preferences) -> models ----

function startLoad(d, s) {
  const loadId = s.loadId + 1;
  let next = { ...s, loadId, loading: true, catalogStatus: "loading", error: null };
  if (d.loadFailure === "keep-last") next = { ...next, badge: { state: "loading", text: d.copy.loading }, launcher: { status: "loading", account: "" } };
  return done(next, [call(d, "load", "providers", d.endpoints.providers, { id: loadId, extra: { ownerFence: s.ownerFence } })]);
}

function settle(d, s) {
  let next = { ...s, loading: false };
  const effects = [];
  if (next.afterLoad === "disconnected") {
    next = { ...next, afterLoad: null, pending: { ...next.pending, disconnect: false } };
    effects.push(CHOICE_CHANGED);
  }
  return done(next, effects);
}

function normalizePreferences(payload) {
  return {
    provider: ["chatgpt", "antigravity"].includes(payload.provider) ? payload.provider : null,
    models: isObject(payload.models) ? payload.models : {},
    reasoning_effort: typeof payload.reasoning_effort === "string" ? payload.reasoning_effort : "default",
    reasoning_efforts: isObject(payload.reasoning_efforts) ? payload.reasoning_efforts : {},
  };
}

const modelAvailable = (s, modelId) => Boolean(modelId && s.models.some((model) => model.id === modelId));

function supportedEfforts(s, modelId) {
  const model = s.models.find((item) => item.id === modelId);
  return Array.isArray(model?.reasoning_efforts) ? model.reasoning_efforts.filter((effort) => Object.hasOwn(EFFORT_LABELS, effort)) : [];
}

const effortValue = (d, s, modelId, wanted) => (d.effort.kind === "per-model" ? (supportedEfforts(s, modelId).includes(wanted) ? wanted : "default") : wanted);

function modelOptionsFor(d, models, selectedModel) {
  const options = [];
  if (!selectedModel) options.push(...placeholderOptions(models.length ? d.copy.choose : d.copy.noModels));
  else if (!models.some((model) => model.id === selectedModel)) {
    options.push({ value: selectedModel, label: fill(d.copy.unavailableOption, { model: selectedModel }), disabled: true });
  }
  for (const model of models) options.push({ value: model.id, label: model.display_name, disabled: false });
  return options;
}

function renderModels(d, s, catalog, { ownerAuthority = true } = {}) {
  const models = (Array.isArray(catalog.models) ? catalog.models : []).filter(
    (model) => model && typeof model.id === "string" && typeof model.display_name === "string",
  );
  let next = { ...s, models };
  let selectedModel = s.selectedModel;
  let savedEffort = s.savedEffort;
  if (ownerAuthority && d.catalog === "preferences") {
    const preferred = s.preferences.models[d.id];
    const fromCatalog = typeof catalog.selected_model === "string" ? catalog.selected_model : "";
    selectedModel = typeof preferred === "string" && preferred ? preferred : fromCatalog;
    savedEffort = typeof s.preferences.reasoning_efforts[d.id] === "string"
      ? s.preferences.reasoning_efforts[d.id]
      : s.preferences.reasoning_effort;
  } else if (ownerAuthority) {
    selectedModel = typeof catalog.selected_model === "string"
      ? catalog.selected_model
      : (s.ownerModel || "");
    savedEffort = catalog.reasoning_effort === "medium" ? "medium" : "high";
  }
  const available = models.some((model) => model.id === selectedModel);
  next = {
    ...next,
    modelOptions: modelOptionsFor(d, models, selectedModel),
    catalogStatus: "ready",
  };
  if (ownerAuthority) {
    next = {
      ...next,
      savedModel: selectedModel,
      selectedModel,
      savedEffort,
      ...(d.catalog === "preferences" ? {} : {
        ownerModel: selectedModel || null,
        ownerEffort: savedEffort,
        ownerKnown: true,
      }),
      selectedEffort: effortValue(d, next, selectedModel, savedEffort),
    };
    if (selectedModel && !available) {
      next.modelStatus = { state: "error", text: fill(d.copy.unavailableSaved, { model: selectedModel }) };
    } else if (d.catalog === "preferences") {
      next.modelStatus = { state: "", text: selectedModel ? null : d.copy.chooseToSave };
    }
  }
  return next;
}

function ownerReadIsCurrent(s, meta) {
  return meta?.ownerFence === undefined || meta.ownerFence === s.ownerFence;
}

function loadOk(d, s, meta, body) {
  if (meta.id !== s.loadId) return done(s);
  if (!isObject(body)) return loadFailed(d, s, GENERIC_ERROR, meta.op, meta.ownerFence);
  const ownerAuthority = ownerReadIsCurrent(s, meta);
  if (meta.op === "providers") {
    const info = (Array.isArray(body.providers) ? body.providers : []).find((item) => item && item.id === d.id);
    if (!info || (d.strictStatus && !KNOWN.includes(info.status))) {
      return loadFailed(d, s, { code: "INVALID_PROVIDER_STATUS", message: d.copy.invalidStatus }, meta.op, meta.ownerFence);
    }
    const next = applyProvider(d, s, info, { ownerAuthority });
    if (d.endpoints.preferences) return done(next, [call(d, "load", "preferences", d.endpoints.preferences, { id: meta.id, extra: { ownerFence: meta.ownerFence } })]);
    if (info.status === "connected") return done(next, [call(d, "load", "models", d.endpoints.models, { id: meta.id, extra: { ownerFence: meta.ownerFence } })]);
    const cleared = clearModels(d, next, { preserveForm: !ownerAuthority });
    if (!ownerAuthority) return settle(d, { ...cleared, catalogStatus: "ready" });
    if (d.id !== "antigravity") return settle(d, cleared);
    const savedModel = next.ownerKnown && next.ownerModel ? next.ownerModel : "";
    const savedEffort = next.ownerKnown ? next.ownerEffort : d.effort.initial;
    return settle(d, { ...cleared, selectedModel: savedModel, savedModel, selectedEffort: savedEffort, savedEffort, catalogStatus: "ready" });
  }
  if (meta.op === "preferences") {
    const preferences = normalizePreferences(body);
    if (!ownerAuthority) {
      if (s.info?.status === "connected") return done(s, [call(d, "load", "models", d.endpoints.models, { id: meta.id, extra: { ownerFence: meta.ownerFence } })]);
      return settle(d, { ...s, catalogStatus: "ready" });
    }
    const ownerModel = typeof preferences.models[d.id] === "string" && preferences.models[d.id]
      ? preferences.models[d.id]
      : null;
    const ownerEffort = typeof preferences.reasoning_efforts[d.id] === "string"
      ? preferences.reasoning_efforts[d.id]
      : preferences.reasoning_effort;
    const next = { ...s, preferences, ownerModel, ownerEffort, ownerKnown: true };
    if (s.info.status === "connected") return done(next, [call(d, "load", "models", d.endpoints.models, { id: meta.id, extra: { ownerFence: meta.ownerFence } })]);
    const selectedModel = preferences.models[d.id] || "";
    return settle(d, {
      ...next,
      models: [],
      selectedModel,
      savedModel: selectedModel,
      savedEffort: ownerEffort,
      selectedEffort: ownerEffort,
      modelOptions: placeholderOptions(d.copy.connectToLoad),
      catalogStatus: "ready",
      modelStatus: { state: "", text: null },
    });
  }
  return settle(d, renderModels(d, s, body, { ownerAuthority })); // models
}

function loadFailed(d, s, error, operation = "load", ownerFence) {
  return fail(d, s, error, "load", operation, ownerFence);
}

// A failed call that may mean the provider needs a new sign-in: re-read the status, then finish the operation.
function fail(d, s, error, after, operation = after, ownerFence) {
  if (!needsReconnect(d, error)) return resume(d, s, error, after, operation);
  const ownerAuthority = ownerReadIsCurrent(s, { ownerFence });
  const next = d.reconnect.local ? localReconnect(d, s, error, { preserveForm: !ownerAuthority }) : s;
  return done(next, [call(d, `refresh-${after}`, "refresh", d.endpoints.providers, { extra: { after, error, operation, loadId: s.loadId, ownerFence } })]);
}

function refreshed(d, s, meta, body, recoveryError = null) {
  if (meta.after === "load" && meta.loadId !== s.loadId) return done(s); // a newer load owns the page now
  let next = s;
  const info = isObject(body) && Array.isArray(body.providers) ? body.providers.find((item) => item && item.id === d.id) : null;
  if (info && (!d.strictStatus || KNOWN.includes(info.status))) {
    const ownerAuthority = ownerReadIsCurrent(s, meta);
    next = applyProvider(d, s, info, { ownerAuthority });
    if (!d.strictStatus && info.status !== "connected") next = clearModels(d, next, { preserveForm: !ownerAuthority });
  }
  const operation = meta.operation ?? meta.after;
  const isCatalogRecovery = meta.after === "load" && ["providers", "preferences", "models"].includes(operation);
  // A failed follow-up status read is a catalog/status failure only when the
  // original operation was the catalog load. Save/verify/disconnect recovery
  // must retain the original refusal/reconnect error and its existing copy.
  const resumeError = isCatalogRecovery && recoveryError ? recoveryError : meta.error;
  return resume(d, next, resumeError, meta.after, operation);
}

function setPending(s, op, value) {
  return { ...s, pending: { ...s.pending, [op]: value } };
}

function resume(d, s, error, after, operation = after) {
  if (after === "load") {
    const catalogError = operation === "providers" || operation === "preferences" || operation === "models"
      ? { catalogStatus: "error" }
      : {};
    if (error?.code === "provider_in_use" && s.info?.status === "connected") {
      return settle(d, showError(d, { ...s, ...catalogError }, error));
    }
    let next = s;
    if (d.loadFailure === "keep-last") {
      if (s.info) next = applyProvider(d, s, s.info);
      else next = { ...s, launcher: { status: "error", account: "" }, badge: { state: "error", text: d.copy.unavailable }, statusText: d.copy.unreadable };
    } else if (!needsReconnect(d, error)) {
      next = { ...s, launcher: { status: "error", account: "" }, badge: { state: "error", text: d.copy.unavailable } };
    }
    return settle(d, showError(d, { ...next, ...catalogError }, error));
  }
  if (after === "save") {
    const next = setPending(s, "save", false);
    const shown = showError(d, d.copy.saveFailed ? { ...next, modelStatus: { state: "error", text: d.copy.saveFailed } } : next, error);
    return done({ ...shown, error: { ...shown.error, operation: "save" } });
  }
  const next = setPending(s, "verify", false);
  return done(showError(d, { ...next, verifyResult: { state: "error", text: d.copy.verifyFailed } }, error));
}

// ---- login ----

function validateAuthorizationUrl(value) {
  let url;
  try {
    url = new URL(value);
  } catch {
    return { error: { code: "INVALID_AUTHORIZATION_URL", message: t("Máy chủ trả về địa chỉ đăng nhập không hợp lệ.") } };
  }
  if (url.protocol !== "https:" || url.hostname !== "auth.openai.com" || url.username || url.password) {
    return { error: { code: "INVALID_AUTHORIZATION_URL", message: t("Địa chỉ đăng nhập không thuộc dịch vụ ChatGPT chính thức.") } };
  }
  if (url.searchParams.has("id_token_hint")) {
    return { error: { code: "UNSAFE_AUTHORIZATION_URL", message: t("Máy chủ không được gửi thông tin nhận dạng nhạy cảm đến trình duyệt.") } };
  }
  return { url: url.href };
}

const loginExpired = (login, now) => {
  const expires = Date.parse(login.expiresAt);
  return Number.isFinite(expires) && now >= expires;
};

// The old setPendingLogin / setAntigravityLogin: remember the login and show what the session offers.
function applySession(d, s, session) {
  const login = { id: session.id, expiresAt: session.expires_at };
  let next = { ...s, login };
  const effects = [persist(d, login)];
  if (d.login.kind === "popup") return { state: { ...next, loginCopy: d.copy.pending }, effects };
  next = { ...next, loginCopy: typeof session.instructions === "string" && session.instructions ? session.instructions : d.copy.pending };
  if (typeof session.authorization_url === "string" && session.authorization_url) {
    let url = null;
    try {
      url = new URL(session.authorization_url);
    } catch {
      return { state: next, effects, error: { code: "INVALID_AUTHORIZATION_URL", message: d.copy.invalidUrl } };
    }
    const localHttp = url.protocol === "http:" && ["127.0.0.1", "localhost"].includes(url.hostname);
    if (!(url.protocol === "https:" || localHttp) || url.username || url.password) {
      return { state: next, effects, error: { code: "INVALID_AUTHORIZATION_URL", message: d.copy.unsafeUrl } };
    }
    next = { ...next, loginLink: url.href };
  }
  if (typeof session.input_prompt === "string" && session.input_prompt) {
    const shouldFocusInput = !s.inputOpen || s.inputPrompt !== session.input_prompt;
    next = {
      ...next,
      inputPrompt: session.input_prompt,
      inputOpen: true,
      ...(shouldFocusInput && s.ui !== "clear-input" ? { ui: "focus:input" } : {}),
    };
  }
  return { state: next, effects };
}

function finishLogin(d, s, status, payload) {
  const gen = s.loginGen + 1;
  const recreating = s.recreatingRegistration;
  let next = {
    ...s,
    login: null,
    loginGen: gen,
    callbackRequest: s.callbackRequest + 1,
    callbackPending: false,
    recreatingRegistration: false,
    recreateConfirming: false,
    cancelling: false,
    signInDisabled: false,
    loginLink: null,
    inputOpen: false,
    ui: d.id === "chatgpt" ? "clear-callback-input:focus-message" : "clear-input",
    inputPrompt: null,
    pending: { ...s.pending, recreate: false },
  };
  const effects = [...stopPoll(d), persist(d, null)];
  if (d.login.clearOnFinish) next = { ...next, error: null };
  if (status === "connected") {
    next = { ...next, message: recreating ? d.copy.recreateConnected : d.copy.loginConnected };
    const load = startLoad(d, next);
    return done(load.state, [...effects, ...load.effects, CHOICE_CHANGED]);
  }
  if (recreating) {
    const message = status === "expired" ? d.copy.loginExpired : status === "failed" ? d.copy.loginFailed : d.copy.loginCancelled;
    const load = startLoad(d, { ...next, message });
    return done(load.state, [...effects, ...load.effects, CHOICE_CHANGED]);
  }
  if (status === "cancelled") return done({ ...next, message: d.copy.loginCancelled }, effects);
  if (status === "expired") {
    if (d.login.clearOnFinish) return done({ ...next, message: d.copy.loginExpired }, effects);
    return done(showError(d, next, { code: "provider_timeout" }), effects);
  }
  if (status === "failed") {
    if (d.login.clearOnFinish) {
      const error = payload && isObject(payload.error) ? payload.error : {};
      const shown = {
        code: typeof error.code === "string" ? error.code : "SIGN_IN_FAILED",
        message: typeof error.message === "string" ? error.message : d.copy.loginFailedError,
      };
      return done({ ...showError(d, next, shown), message: d.copy.loginFailed }, effects);
    }
    return done(showError(d, next, (payload && payload.error) || { code: "provider_unavailable" }), effects);
  }
  return done(next, effects);
}

function startLogin(d, s) {
  if (s.signInDisabled || s.login) return done(s); // a second click while the first is still starting
  const next = { ...s, error: null, signInDisabled: true, ui: "clear-callback-input", ...(d.clearMessages ? { message: null } : {}) };
  if (d.login.kind === "popup") {
    return done(next, [windowEffect(d, "reserve", { title: d.copy.windowTitle, text: d.copy.windowText, ok: "provider/window-reserved", error: "provider/window-blocked" })]);
  }
  return done(next, [call(d, "login-start", "login-start", d.endpoints.loginSessions, { method: "POST", body: {} })]);
}

function loginStartFailed(d, s, error, recreation = false) {
  const next = recreation
    ? { ...setPending(showError(d, s, error), "recreate", false), recreateConfirming: true }
    : { ...showError(d, s, error), signInDisabled: false };
  return done(
    { ...next, signInDisabled: false },
    d.login.kind === "popup" ? [windowEffect(d, "close")] : [],
  );
}

function loginStarted(d, s, session, now, recreation = false) {
  if (d.login.kind === "code") {
    if (!isObject(session)) return loginStartFailed(d, s, { code: "INVALID_LOGIN_SESSION", message: REQUEST_ERRORS.INVALID_LOGIN_SESSION }, recreation);
    const applied = applySession(d, s, session);
    const next = { ...applied.state, signInDisabled: false };
    if (applied.error) return loginStartFailed(d, next, applied.error, recreation);
    return done(next, [...applied.effects, call(d, "poll", "poll", loginUrl(d, session.id), { extra: { gen: s.loginGen } })]);
  }
  if (!session || session.status !== "pending" || !session.id || !session.expires_at) {
    return loginStartFailed(d, s, { code: "INVALID_LOGIN_SESSION", message: REQUEST_ERRORS.INVALID_LOGIN_SESSION }, recreation);
  }
  const checked = validateAuthorizationUrl(session.authorization_url);
  if (checked.error) return loginStartFailed(d, s, checked.error, recreation);
  const applied = applySession(d, s, session);
  let next = {
    ...applied.state,
    loginGen: s.loginGen + 1,
    recreatingRegistration: recreation,
    recreateConfirming: false,
    pending: { ...s.pending, recreate: false },
    signInDisabled: false,
  };
  if (recreation) {
    next = applyProvider(d, clearModels(d, next), { ...(next.info || {}), id: d.id, status: "disconnected", account: null, verification: null });
    next = { ...next, message: d.copy.recreateStarted };
  }
  else if (session.replaced_previous === true) next = { ...next, message: d.copy.replaced };
  if (loginExpired(next.login, now)) {
    const finished = finishLogin(d, next, "expired");
    return done(finished.state, [...applied.effects, windowEffect(d, "close"), ...finished.effects]);
  }
  return done(next, [
    ...applied.effects,
    ...(recreation ? [CHOICE_CHANGED] : []),
    windowEffect(d, "navigate", { url: checked.url, closed: "provider/window-closed" }),
    pollWait(d, d.login.firstPoll, next.loginGen),
  ]);
}

function pollDue(d, s, gen, now) {
  if (gen !== s.loginGen || !s.login) return done(s);
  if (d.login.clientExpiry && loginExpired(s.login, now)) return finishLogin(d, s, "expired");
  return done(s, [call(d, "poll", "poll", loginUrl(d, s.login.id), { extra: { gen } })]);
}

function pollOk(d, s, meta, session, now) {
  if (meta.gen !== s.loginGen || !s.login) return done(s);
  const status = isObject(session) ? session.status : undefined;
  if (status === "pending") {
    if (d.login.clientExpiry) {
      if (loginExpired(s.login, now)) return finishLogin(d, s, "expired");
      return done({ ...s, loginCopy: d.copy.pending }, [pollWait(d, d.login.poll, meta.gen)]);
    }
    const applied = applySession(d, s, session);
    if (applied.error) return pollFailed(d, applied.state, meta, applied.error, applied.effects);
    return done(applied.state, [...applied.effects, pollWait(d, d.login.poll, meta.gen)]);
  }
  if (SESSION_DONE.includes(status)) return finishLogin(d, s, status, d.login.clearOnFinish ? session : { error: session.error });
  return pollFailed(d, s, meta, { code: "INVALID_LOGIN_STATUS", message: REQUEST_ERRORS.INVALID_LOGIN_STATUS });
}

const loginMissing = (error) => Boolean(error && (error.code === "login_session_not_found" || error.status === 404));

function pollFailed(d, s, meta, error, effects = []) {
  if (meta.gen !== s.loginGen || !s.login) return done(s);
  if (d.login.pollErrors === "retry") return done({ ...showError(d, s, error, true), loginCopy: d.copy.pollFailed }, effects);
  if (loginMissing(error)) return finishLogin(d, s, "expired");
  return done(showError(d, s, error), [...effects, pollWait(d, d.login.pollError, meta.gen)]);
}

function cancelLogin(d, s) {
  if (!s.login) return done(s);
  const gen = s.loginGen + 1;
  const next = { ...s, loginGen: gen, cancelling: d.login.cancelDisables, ...(d.login.clearOnFinish ? { error: null } : {}), ...(d.id === "chatgpt" ? { callbackPending: false, callbackRequest: s.callbackRequest + 1 } : {}) };
  const effects = d.id === "chatgpt" ? [{ type: "cancel", key: `${d.id}/callback` }] : [];
  return done(next, [...stopPoll(d), ...effects, call(d, "login-cancel", "cancel", loginUrl(d, s.login.id), { method: "DELETE", extra: { gen } })]);
}

function cancelOk(d, s, meta, session) {
  if (meta.gen !== s.loginGen) return done(s);
  const status = isObject(session) ? session.status : undefined;
  if (SESSION_DONE.includes(status) || !d.login.cancelStrict) return finishLogin(d, s, status, session);
  return cancelFailed(d, s, meta, { code: "CANCEL_NOT_CONFIRMED", message: REQUEST_ERRORS.CANCEL_NOT_CONFIRMED });
}

function cancelFailed(d, s, meta, error) {
  if (meta.gen !== s.loginGen) return done(s);
  if (d.login.pollErrors === "reschedule" && loginMissing(error)) return finishLogin(d, s, "expired");
  return done(showError(d, { ...s, cancelling: false }, error), [pollWait(d, d.login.poll, meta.gen)]);
}

function submitCallback(d, s, value) {
  const text = typeof value === "string" ? value.trim() : "";
  if (d.id !== "chatgpt" || !s.login || s.cancelling || s.callbackPending || !text) return done(s);
  const request = s.callbackRequest + 1;
  const next = {
    ...s,
    callbackRequest: request,
    callbackPending: true,
    loginCopy: d.copy.callbackSubmitting,
    error: null,
    ui: "clear-callback-input",
  };
  return done(next, [
    call(d, "callback", "callback", loginUrl(d, s.login.id, "/input"), {
      method: "POST",
      body: { callback_url: text },
      extra: { gen: s.loginGen, callback: request },
    }),
  ]);
}

function callbackOk(d, s, meta, session, now) {
  if (meta.gen !== s.loginGen || meta.callback !== s.callbackRequest || !s.login) return done(s);
  const status = isObject(session) ? session.status : undefined;
  const next = { ...s, callbackPending: false, loginCopy: d.copy.callbackSubmitted };
  if (SESSION_DONE.includes(status)) return finishLogin(d, next, status, session);
  if (status === "pending") return done(next, [pollWait(d, d.login.poll, meta.gen)]);
  return callbackFailed(d, next, meta, { code: "INVALID_LOGIN_STATUS", message: REQUEST_ERRORS.INVALID_LOGIN_STATUS });
}

function callbackFailed(d, s, meta, error) {
  if (meta.gen !== s.loginGen || meta.callback !== s.callbackRequest || !s.login) return done(s);
  return done({ ...showError(d, { ...s, callbackPending: false, loginCopy: d.copy.callbackPending, ui: "focus:callback-input" }, error) });
}

function recreateRegistration(d, s, displayName) {
  if (
    d.id !== "chatgpt"
    || !s.info
    || !["connected", "reconnect_required"].includes(s.info.status)
    || !s.recreateConfirming
    || s.pending.recreate
  ) return done(s);
  const name = typeof displayName === "string" ? displayName.trim() : "";
  const next = setPending({ ...s, recreateName: name, error: null, message: null }, "recreate", true);
  return done(next, [
    windowEffect(d, "reserve", {
      title: d.copy.windowTitle,
      text: d.copy.windowText,
      ok: "provider/recreate-window-reserved",
      error: "provider/recreate-window-blocked",
    }),
  ]);
}

function submitInput(d, s, value) {
  const text = typeof value === "string" ? value.trim() : "";
  if (!s.login || !text) return done(s);
  return done(s, [call(d, "login-input", "input", loginUrl(d, s.login.id, "/input"), { method: "POST", body: { value: text } })]);
}

function recreateWindowBlocked(d, s) {
  if (d.id !== "chatgpt" || !s.pending.recreate) return done(s);
  return done({
    ...showError(d, setPending(s, "recreate", false), { code: "POPUP_BLOCKED" }),
    recreateConfirming: true,
  });
}

function inputOk(d, s, session) {
  const cleared = { ...s, inputOpen: false, ui: "clear-input" };
  if (!isObject(session)) return done(showError(d, cleared, GENERIC_ERROR));
  const applied = applySession(d, cleared, session);
  if (applied.error) return done(showError(d, applied.state, applied.error), applied.effects);
  return done(applied.state, applied.effects);
}

function restore(d, s, raw, now) {
  let saved;
  try {
    saved = JSON.parse(raw);
  } catch {
    return done(s, [persist(d, null)]);
  }
  if (!saved || typeof saved.id !== "string" || typeof saved.expiresAt !== "string") return done(s);
  if (d.login.restoreExpired === "poll") {
    if (!saved.id || !Number.isFinite(Date.parse(saved.expiresAt))) return done(s);
    const applied = applySession(d, s, { id: saved.id, expires_at: saved.expiresAt });
    return done(applied.state, [...applied.effects, pollWait(d, 0, s.loginGen)]);
  }
  const expires = Date.parse(saved.expiresAt);
  if (!(Number.isFinite(expires) && expires > now)) return done(s, [persist(d, null)]);
  return done({ ...s, login: { id: saved.id, expiresAt: saved.expiresAt } }, [call(d, "poll", "poll", loginUrl(d, saved.id), { extra: { gen: s.loginGen } })]);
}

// ---- model choice, save, verify, disconnect ----

const busy = (d, s, op) => (d.exclusive ? Object.values(s.pending).some(Boolean) : s.pending[op]);
const providerInUse = (s) => Boolean(s.info && s.info.in_use === true);

function editChoice(d, s, field, value) {
  if (providerInUse(s)) return done(s);
  if (d.catalog === "preferences") {
    if (field === "model") {
      const effort = value === s.savedModel ? s.savedEffort : "default";
      const next = { ...s, selectedModel: value, selectedEffort: effort };
      next.selectedEffort = effortValue(d, next, value, effort);
      return done(value === s.savedModel ? next : { ...next, modelStatus: { state: "", text: d.copy.unsavedModel } });
    }
    return done({ ...s, selectedEffort: value, modelStatus: { state: "", text: d.copy.unsavedEffort } });
  }
  const next = field === "model" ? { ...s, selectedModel: value } : { ...s, selectedEffort: value };
  const same = next.selectedModel === next.savedModel && next.selectedEffort === next.savedEffort;
  return done({ ...next, modelStatus: { state: "", text: same ? null : d.copy.unsavedModel } });
}

function saveChoice(d, s) {
  if (providerInUse(s)) return done(s);
  const model = s.selectedModel;
  const effort = effortValue(d, s, model, s.selectedEffort);
  if (d.catalog === "preferences" ? !modelAvailable(s, model) || busy(d, s, "save") : !model || busy(d, s, "save")) return done(s);
  const next = setPending({ ...s, ...(d.catalog === "preferences" ? { error: null, modelStatus: { state: "", text: d.copy.saving } } : {}) }, "save", true);
  const request =
    d.catalog === "preferences"
      ? call(d, "save", "save", d.endpoints.preferences, { method: "PUT", body: { provider: d.id, model, reasoning_effort: effort }, extra: { model, effort } })
      : call(d, "save", "save", d.endpoints.preference, { method: "PUT", body: { model, reasoning_effort: effort }, extra: { model, effort } });
  return done(next, [request]);
}

function savedModelSupported(d, model) {
  if (typeof model !== "string" || !model.trim()) return false;
  // Antigravity stores restricted ASCII IDs; ChatGPT counts Unicode code points.
  if (d.id === "antigravity") return model.length <= 240 && !/[^A-Za-z0-9._:/-]/.test(model);
  return Array.from(model).length <= 200;
}

function savedEffortSupported(d, s, model, effort) {
  if (d.effort.kind === "fixed") return Object.hasOwn(d.effortLabels, effort);
  if (effort === "default") return true;
  const row = s.models.find((choice) => choice.id === model);
  return Object.hasOwn(EFFORT_LABELS, effort)
    && (!Array.isArray(row?.reasoning_efforts) || row.reasoning_efforts.includes(effort));
}

function saveOk(d, s, body) {
  const reply = isObject(body) ? body : {};
  const notesPreferences = d.catalog === "preferences";
  const models = isObject(reply.models) ? reply.models : {};
  const reasoningEfforts = isObject(reply.reasoning_efforts) ? reply.reasoning_efforts : {};
  const savedModel = notesPreferences ? models[d.id] : reply.model;
  const savedEffort = notesPreferences && Object.hasOwn(reasoningEfforts, d.id)
    ? reasoningEfforts[d.id]
    : reply.reasoning_effort;
  if (!savedModelSupported(d, savedModel) || typeof savedEffort !== "string"
    || !savedEffortSupported(d, s, savedModel, savedEffort) || !notesPreferences && reply.provider !== d.id) {
    const error = { code: "provider_invalid_response", text: errorMessageForCode("provider_invalid_response", undefined, d.id), retryPoll: false, operation: "save" };
    return done({ ...setPending(s, "save", false), error, modelStatus: { state: "error", text: null } });
  }
  let next = {
    ...setPending(s, "save", false),
    error: s.error?.operation === "save" ? null : s.error,
    ownerFence: s.ownerFence + 1,
    modelOptions: modelOptionsFor(d, s.models, savedModel),
    savedModel,
    selectedModel: savedModel,
    savedEffort,
    ownerModel: savedModel,
    ownerEffort: savedEffort,
    ownerKnown: true,
  };
  if (notesPreferences) {
    next.preferences = { provider: d.id, models, reasoning_effort: savedEffort, reasoning_efforts: reasoningEfforts };
  }
  next.selectedEffort = effortValue(d, next, savedModel, savedEffort);
  const label = d.effortLabels ? d.effortLabels[savedEffort] ?? savedEffort : savedEffort;
  next = { ...next, modelStatus: { state: "saved", text: fill(d.copy.saved, { model: modelName(next, savedModel), effort: label }) } };
  return done(next, [CHOICE_CHANGED]);
}

function verifyConnection(d, s) {
  if (providerInUse(s)) return done(s);
  const model = s.selectedModel;
  const effort = effortValue(d, s, model, s.selectedEffort);
  if (d.verifyWithEffort ? !modelAvailable(s, model) || busy(d, s, "verify") : !model || busy(d, s, "verify")) return done(s);
  const next = setPending({ ...s, ...(d.verifyWithEffort ? { error: null } : {}), verifyResult: { state: "", text: d.copy.verifying } }, "verify", true);
  const body = d.verifyWithEffort ? { model, reasoning_effort: effort } : { model };
  return done(next, [call(d, "verify", "verify", d.endpoints.verify, { method: "POST", body, extra: { model, effort } })]);
}

function verifyOk(d, s, meta, result) {
  const reply = isObject(result) ? result : {};
  let next = setPending(s, "verify", false);
  if (d.verifyWithEffort) {
    const effort = reply.reasoning_effort || meta.effort;
    next = {
      ...next,
      verifyResult: { state: "success", text: fill(d.copy.verified, { model: modelName(next, reply.model), effort, time: timestamp(reply.verified_at) }) },
    };
    next = applyVerification(d, next, { model: reply.model, reasoning_effort: effort, verified_at: reply.verified_at });
    return done(next);
  }
  next = { ...next, verifyResult: { state: "success", text: fill(d.copy.verified, { model: modelName(next, meta.model), time: timestamp(reply.verified_at) }) } };
  next = applyVerification(d, next, reply);
  return done(next);
}

function disconnect(d, s) {
  if (providerInUse(s) || (d.confirmDisconnect && !s.confirming) || busy(d, s, "disconnect")) return done(s);
  const next = setPending({ ...s, ...(d.confirmDisconnect ? { error: null } : {}) }, "disconnect", true);
  return done(next, [call(d, "disconnect", "disconnect", d.endpoints.connection, { method: "DELETE" })]);
}

function disconnectOk(d, s, result) {
  if (d.confirmDisconnect && !(isObject(result) && result.status === "disconnected")) {
    return done(showError(d, setPending(s, "disconnect", false), { code: "DISCONNECT_NOT_CONFIRMED", message: REQUEST_ERRORS.DISCONNECT_NOT_CONFIRMED }));
  }
  if (!d.confirmDisconnect) {
    const load = startLoad(d, { ...s, message: d.copy.disconnectedLocal, afterLoad: "disconnected" });
    return load;
  }
  const info = { ...(s.info || {}), id: d.id, status: "disconnected", account: null, verification: null };
  const next = applyProvider(
    d,
    {
      ...setPending(s, "disconnect", false),
      models: [],
      modelOptions: placeholderOptions(d.copy.connectToLoad),
      selectedModel: "",
      verifyResult: { state: "", text: null },
      confirming: false,
      ui: "focus:sign-in",
      message: d.id === "antigravity"
        ? d.copy.disconnectedLocal
        : result.remote_revocation_confirmed === true ? d.copy.disconnectedRemote : d.copy.disconnectedLocal,
    },
    info,
  );
  return done(next, [CHOICE_CHANGED]);
}

// ---- header status read on page load ----

function headerLoaded(d, s, body) {
  const providers = isObject(body) && Array.isArray(body.providers) ? body.providers : [];
  const entry = providers.find((item) => item && item.id === d.id);
  const known = Boolean(entry) && KNOWN.includes(entry.status);
  if (d.loadFailure === "keep-last") {
    // A dialog or login read that started meanwhile is newer than this slower page-load answer.
    if (s.headerGen !== s.loadId) return done(s);
    return done(known ? applyProvider(d, s, entry) : { ...s, launcher: { status: "error", account: "" } });
  }
  if (s.launcher) return done(s); // a status already shown by the dialog read is newer
  return done({ ...s, launcher: launcherOf(known ? entry.status : "error", entry?.account?.label) });
}

// ---- reducers ----

function reduceProvider(d, state, action) {
  const meta = action.meta;
  switch (action.type) {
    case "provider/header-requested":
      return done({ ...state, headerGen: state.loadId });
    case "provider/dialog-opened": {
      const next = d.clearMessages ? { ...state, message: null } : state;
      return startLoad(d, next);
    }
    case "provider/dialog-closed":
      return d.id === "chatgpt" ? done({ ...state, ui: "clear-callback-input" }) : done(state);
    case "provider/response":
    case "provider/request-failed": {
      if (meta.op === "header") return headerLoaded(d, state, action.type === "provider/response" ? action.response.body : null);
      if (meta.provider !== d.id) return done(state);
      return action.type === "provider/response" ? onResponse(d, state, meta, action.response.body, action.now) : onFailure(d, state, meta, requestError(action.error, d.id), action.now);
    }
    default:
      break;
  }
  if ((action.provider ?? meta?.provider) !== d.id) return done(state);
  switch (action.type) {
    case "provider/boot-restored":
      return restore(d, state, action.raw, action.now);
    case "provider/login-requested":
      return startLogin(d, state);
    case "provider/window-reserved":
      return done(state, [call(d, "login-start", "login-start", d.endpoints.loginSessions, { method: "POST", body: {}, extra: { recreation: state.pending.recreate } })]);
    case "provider/window-blocked":
      return done({ ...showError(d, state, { code: "POPUP_BLOCKED" }), signInDisabled: false });
    case "provider/recreate-window-reserved":
      if (d.id !== "chatgpt" || !state.pending.recreate) return done(state);
      return done(state, [call(d, "registration-recreate", "registration-recreate", d.endpoints.registrationRecreate, { method: "POST", body: { display_name: state.recreateName }, extra: { recreation: true } })]);
    case "provider/recreate-window-blocked":
      return recreateWindowBlocked(d, state);
    case "provider/window-closed":
      return done(showError(d, state, { code: "POPUP_BLOCKED", message: d.copy.windowClosed }));
    case "provider/poll-due":
      return pollDue(d, state, action.gen, action.now);
    case "provider/poll-retry-requested":
      return done({ ...state, error: null }, state.login ? [pollWait(d, 0, state.loginGen)] : []);
    case "provider/login-cancel-requested":
      return cancelLogin(d, state);
    case "provider/login-input-submitted":
      return submitInput(d, state, action.value);
    case "provider/login-callback-submitted":
      return submitCallback(d, state, action.value);
    case "provider/registration-recreate-confirm-toggled":
      if (
        d.id !== "chatgpt"
        || !state.info
        || !["connected", "reconnect_required"].includes(state.info.status)
        || state.login
        || state.pending.recreate
      ) return done(state);
      return done({
        ...state,
        recreateConfirming: action.open === true,
        recreateName: action.open === true ? "ASR Studio" : state.recreateName,
        error: null,
        ui: action.open === true ? "focus:registration-name" : "focus:registration-trigger",
      });
    case "provider/registration-recreate-requested":
      return recreateRegistration(d, state, action.displayName);
    case "provider/choice-edited":
      return editChoice(d, state, action.field, action.value);
    case "provider/save-requested":
      return saveChoice(d, state);
    case "provider/verify-requested":
      return verifyConnection(d, state);
    case "provider/disconnect-confirm-toggled":
      if (providerInUse(state)) return done(state);
      return done({ ...state, confirming: action.open, ui: action.open ? "focus:disconnect-confirm" : "focus:disconnect-trigger" });
    case "provider/disconnect-requested":
      return disconnect(d, state);
    case "provider/ui-handled":
      return done({ ...state, ui: null });
    default:
      return done(state);
  }
}

function onResponse(d, s, meta, body, now) {
  switch (meta.op) {
    case "providers":
    case "preferences":
    case "models":
      return loadOk(d, s, meta, body);
    case "refresh":
      return refreshed(d, s, meta, body);
    case "login-start":
      return loginStarted(d, s, body, now, meta.recreation === true);
    case "registration-recreate":
      return loginStarted(d, s, body, now, true);
    case "poll":
      return pollOk(d, s, meta, body, now);
    case "cancel":
      return cancelOk(d, s, meta, body);
    case "input":
      return inputOk(d, s, body);
    case "callback":
      return callbackOk(d, s, meta, body, now);
    case "save":
      return saveOk(d, s, body);
    case "verify":
      return verifyOk(d, s, meta, body);
    default:
      return disconnectOk(d, s, body);
  }
}

function onFailure(d, s, meta, error) {
  switch (meta.op) {
    case "providers":
    case "preferences":
    case "models":
      return meta.id === s.loadId ? loadFailed(d, s, error, meta.op, meta.ownerFence) : done(s);
    case "refresh":
      return refreshed(d, s, meta, null, error);
    case "login-start":
      return loginStartFailed(d, s, error, meta.recreation === true);
    case "registration-recreate":
      return loginStartFailed(d, s, error, true);
    case "poll":
      return pollFailed(d, s, meta, error);
    case "cancel":
      return cancelFailed(d, s, meta, error);
    case "input":
      return done(showError(d, s, error));
    case "callback":
      return callbackFailed(d, s, meta, error);
    case "save":
      return fail(d, s, error, "save");
    case "verify":
      return fail(d, s, error, "verify");
    default:
      return done(showError(d, setPending(s, "disconnect", false), error));
  }
}

// The settings ids are one namespace for the top-level tabs and the AI Provider sub-items. i18n.js
// writes the session key directly because it is a plain script and cannot import this module.
export const SETTINGS_SECTIONS = ["ai", "openai", "antigravity", "local", "processing", "asr", "diarization", "devices", "extension", "theme", "about"];
// The phone row lists every section a user can open from the rail, so none is reachable only through a card.
export const SETTINGS_TOP_LEVELS = ["ai", "processing", "asr", "diarization", "devices", "extension", "theme", "about"];
export const SETTINGS_AI_SUB_ITEMS = ["openai", "antigravity", "local", "processing"];
export const SETTINGS_SECTION_KEY = "asr-studio:settings-section";

export const providerSettingsSection = (provider) => provider === CHATGPT.id ? "openai" : provider === ANTIGRAVITY.id ? "antigravity" : "ai";
export const settingsParent = (section) => SETTINGS_AI_SUB_ITEMS.includes(section) ? "ai" : section;

// The launcher slice: the page-load status read and the open settings item.
function reduceLauncher(state, action) {
  if (action.type === "provider/header-requested") {
    return { state, effects: [{ type: "fetch", key: "provider/header", url: CHATGPT.endpoints.providers, init: { method: "GET", headers: { Accept: "application/json" }, credentials: "same-origin", cache: "no-store" }, ok: "provider/response", error: "provider/request-failed", meta: { op: "header" } }] };
  }
  if (action.type === "provider/dialog-opened") {
    const reopened = action.section ? [{ type: "storage", key: SETTINGS_SECTION_KEY, area: "session", op: "remove" }] : [];
    const requested = action.section === "local" ? "ai" : action.section;
    const section = SETTINGS_SECTIONS.includes(requested) ? requested : providerSettingsSection(action.launcher);
    return done({ section }, reopened);
  }
  if (action.type === "provider/settings-section-selected") {
    if (!SETTINGS_SECTIONS.includes(action.section) || action.section === "local") return done(state);
    return done({ section: action.section });
  }
  return done(state);
}

// The ASR slice: the model catalog the settings dialog shows, read each time the dialog opens.
// The newest read wins; a reply of an older read is dropped by its id.
// An install runs in a separate service: the page asks (POST), then reads the catalog every second while the
// dialog is open and a job is active. The reducer only holds what the server last said, plus the one optimistic
// step (queued, cancelling) that keeps a click from looking ignored.
const GET = { method: "GET", headers: { Accept: "application/json" }, credentials: "same-origin", cache: "no-store" };
const DIARIZATION_FETCH = { type: "fetch", key: "provider/diarization", url: "/api/diarization-capability", init: GET, ok: "provider/diarization-loaded", error: "provider/diarization-failed" };
const asrFetch = (request) => ({ type: "fetch", key: "provider/asr-models", url: "/api/asr-models", init: GET, ok: "provider/asr-loaded", error: "provider/asr-failed", meta: { id: request } });
// The meeting behind the dialog reads its model list again. Closing can beat a save, so a save says so too.
const ASR_SETTINGS_CHANGED = { type: "call", key: "provider/asr-settings-changed", name: "asr.settings-changed", args: [] };
const ASR_POLL = { type: "schedule", key: "provider/asr-poll", delay: 1000, action: { type: "provider/asr-poll" } };
const ASR_STOP_POLL = { type: "cancel", key: ASR_POLL.key };
const JOB_ACTIVE = ["queued", "running", "cancelling"];
const jobActive = (choice) => JOB_ACTIVE.includes(choice.install?.state);
const installerUsable = (installer) => installer.available && installer.models_writable;
const asrPolling = (state) => state.open && state.installer.available && state.models.some(jobActive);
const withPoll = (state) => done(state, asrPolling(state) ? [ASR_POLL] : []);
const withInstall = (state, id, install) => ({ ...state, models: state.models.map((choice) => (choice.id === id ? { ...choice, install } : choice)) });
const pendingInstall = (state, id) => {
  const pending = state.pendingInstalls;
  return pending && Object.hasOwn(pending, id) ? pending[id] : null;
};
const DEFINITIVE_INSTALL_REFUSALS = new Set(["gpu_required", "installer_unavailable", "models_not_writable", "model_ready", "install_not_active", "unknown_model", "worker_unavailable"]);
const PREPARE_FALLBACK_REFUSALS = new Set(["installer_unavailable", "models_not_writable"]);
const rawModelName = (choice) => typeof choice?.model_name === "string" ? choice.model_name : null;
const isDefinitiveInstallRefusal = (code) => DEFINITIVE_INSTALL_REFUSALS.has(code);

function asrInstallCall(state, action, method, optimistic) {
  if (!isAsrModelId(action.id)) return done(state);
  const pending = pendingInstall(state, action.id);
  if (pending && (method === "POST" || pending.method === "DELETE")) return done(state);
  const choice = state.models.find((item) => item.id === action.id && item.id !== "auto");
  // A second click on a job that is already going asks for nothing; Cancel is the only click that does.
  if (!choice || (method === "POST" && jobActive(choice))) return done(state);
  // Cancel waits until the server has the job: before that there is nothing to cancel and the job would still start.
  if (method === "DELETE" && (choice.install?.sending || choice.install?.state === "cancelling")) return done(state);
  const init = { method, headers: { Accept: "application/json" }, credentials: "same-origin", cache: "no-store" };
  // A new request id drops a catalog read that was already in flight: its answer predates this click.
  // Only the newest create or cancel of a model may answer: a late reply must not undo a later click.
  const mutation = (state.mutation ?? 0) + 1;
  const next = withInstall({ ...state, request: state.request + 1, notice: null, mutation, latest: { ...state.latest, [action.id]: mutation }, pendingInstalls: { ...state.pendingInstalls, [action.id]: { method, optimistic } } }, action.id, optimistic);
  return done(next, [{ type: "fetch", key: `provider/asr-install/${method}/${action.id}`, url: `/api/asr-models/${encodeURIComponent(action.id)}/install`, init, ok: "provider/asr-install-sent", error: "provider/asr-install-refused", meta: { id: action.id, method, mutation } }]);
}

function reduceAsr(state, action) {
  switch (action.type) {
    case "provider/dialog-opened": {
      const request = state.request + 1;
      return done({ ...state, status: "loading", summaryStatus: null, request, copy: null, notice: null, defaultRefusal: null, open: true, diarization: null }, [asrFetch(request), DIARIZATION_FETCH]);
    }
    case "provider/diarization-loaded": {
      const community = action.response.body?.community_1;
      const known = community && typeof community.ready === "boolean";
      return done({ ...state, diarization: known ? (community.ready ? "ready" : "unavailable") : null });
    }
    case "provider/diarization-failed":
      return done({ ...state, diarization: null });
    case "provider/settings-section-selected": {
      if (action.section !== "processing" || action.previousSection === "processing" || !state.open) return done(state);
      if (state.defaultPending !== undefined || state.defaultCatalogRequest === state.request) return done({ ...state, summaryStatus: "loading" });
      // The first Automation visit can share a catalog already loading at open.
      // Re-entry requests the current snapshot, superseding any older keyed read.
      if (state.status === "loading" && state.summaryStatus !== "loading") {
        return done({ ...state, summaryStatus: "loading" });
      }
      const request = state.request + 1;
      return done({ ...state, request, summaryStatus: "loading" }, [asrFetch(request)]);
    }
    case "provider/dialog-closed":
      return done({ ...state, open: false }, [ASR_STOP_POLL, ASR_SETTINGS_CHANGED]);
    case "provider/asr-poll": {
      if (!state.open || state.defaultCatalogRequest === state.request) return done(state);
      const request = state.request + 1;
      return done({ ...state, request }, [asrFetch(request)]);
    }
    case "provider/asr-loaded": {
      if (action.meta.id !== state.request) return done(state);
      const settled = { ...state, defaultCatalogRequest: undefined };
      const list = action.response.body?.asr_models;
      const summaryStatus = state.defaultPending === undefined ? null : state.summaryStatus;
      if (!Array.isArray(list)) {
        const invalid = { ...settled, status: "error", summaryStatus };
        return state.defaultCatalogRequest === state.request ? withPoll(invalid) : done(invalid);
      }
      const models = list.filter(isAsrModelRow).map((row) => {
        const pending = pendingInstall(state, row.id);
        // A catalog-confirmed job can be canceled while its create response is on the way.
        if (!pending || pending.method === "POST" && (jobActive(row) || row.ready === true)) return row;
        return { ...row, install: pending.optimistic };
      });
      const installer = action.response.body?.installer;
      const { default_model: saved, hardware_model: hardware } = action.response.body;
      const defaultModel = isAsrModelId(saved) && saved !== "auto" ? saved : null;
      const hardwareModel = typeof hardware === "string" ? hardware : null;
      const next = { ...settled, summaryStatus, models, defaultModel, defaultDamaged: action.response.body?.default_damaged === true, hardwareModel, installer: { available: installer?.available === true, models_writable: installer?.models_writable === true },
        // A reply with no usable model must say so; an empty list would leave the section blank.
        status: models.some((choice) => choice.id !== "auto") ? "ready" : "empty" };
      return withPoll(next);
    }
    case "provider/asr-failed":
      // A failed poll keeps the rows: the next tick reads again.
      if (action.meta.id !== state.request) return done(state);
      const summaryStatus = state.summaryStatus === "loading" && state.defaultPending === undefined
        ? "error" : state.summaryStatus;
      const next = { ...state, summaryStatus, defaultCatalogRequest: undefined };
      if (next.status === "ready") return withPoll(next);
      const failed = { ...next, status: "error" };
      return state.defaultCatalogRequest === state.request ? withPoll(failed) : done(failed);
    // The new value shows at once. A catalog read already in flight predates it and is dropped.
    case "provider/asr-default-chosen": {
      if (!isAsrModelId(action.value)) return done(state);
      const value = action.value === "auto" ? null : action.value;
      if (value && !state.models.some((choice) => choice.id === value && choice.ready === true)) return done(state);
      const defaultMutation = (state.defaultMutation ?? 0) + 1;
      const init = { method: "PUT", headers: { Accept: "application/json", "Content-Type": "application/json" }, credentials: "same-origin", cache: "no-store", body: JSON.stringify({ asr_model: value }) };
      return done({ ...state, request: state.request + 1, defaultMutation, defaultPending: value, defaultRefusal: null }, [
        { type: "fetch", key: "provider/asr-default", url: "/api/asr-models/default", init, ok: "provider/asr-default-saved", error: "provider/asr-default-refused", meta: { mutation: defaultMutation } },
      ]);
    }
    case "provider/asr-default-saved":
    case "provider/asr-default-refused": {
      if (action.meta.mutation !== state.defaultMutation) return done(state);
      const refused = action.type === "provider/asr-default-refused";
      const request = state.request + 1;
      const saved = action.response?.body?.default_model;
      const value = !refused && (saved === null || (isAsrModelId(saved) && saved !== "auto")) ? saved : state.defaultModel;
      return done({ ...state, request, defaultCatalogRequest: request, defaultModel: value, defaultPending: undefined, defaultRefusal: refused ? action.error?.body?.detail?.code ?? "request_failed" : null }, [ASR_STOP_POLL, asrFetch(request), ...(refused ? [] : [ASR_SETTINGS_CHANGED])]);
    }
    case "provider/asr-install-requested":
      return asrInstallCall(state, action, "POST", { state: "queued", sending: true });
    case "provider/asr-cancel-requested":
      return asrInstallCall(state, action, "DELETE", { state: "cancelling" });
    case "provider/asr-install-sent": {
      const { id, mutation } = action.meta;
      if (mutation !== state.latest?.[id] || !pendingInstall(state, id)) return done(state);
      const { [id]: settled, ...pendingInstalls } = state.pendingInstalls;
      const install = isObject(action.response.body?.install) ? action.response.body.install : { state: "queued" };
      const request = state.request + 1;
      const next = withInstall({ ...state, pendingInstalls, request }, id, install);
      const loadingOpenCatalog = next.open && (next.status === "loading" || next.summaryStatus === "loading");
      if (loadingOpenCatalog) return done(next, [asrFetch(request)]);
      // An install can finish before its POST response is constructed. Verify model readiness once.
      if (next.open && action.meta.method === "POST" && install.state === "idle"
        && !next.models.some((row) => row.id === id && row.ready === true)) return done(next, [ASR_POLL]);
      return withPoll(next);
    }
    // The server said no (no installer, no GPU, already prepared, nothing to cancel): say why, then read the truth.
    case "provider/asr-install-refused": {
      const { id, mutation } = action.meta;
      if (mutation !== state.latest?.[id] || !pendingInstall(state, id)) return done(state);
      const { [id]: settled, ...pendingInstalls } = state.pendingInstalls;
      const code = action.error?.body?.detail?.code ?? "request_failed";
      const request = state.request + 1;
      const fallback = action.meta.method !== "DELETE" && isDefinitiveInstallRefusal(code);
      const next = fallback
        ? withInstall(state, action.meta.id, { state: "refused", error: code, fallback: true, showPrepare: PREPARE_FALLBACK_REFUSALS.has(code) })
        : state;
      return done({ ...next, pendingInstalls, request, notice: { id, code } }, [asrFetch(request)]);
    }
    // The copy button: the clipboard is a call effect; the feedback line is state. A refused clipboard selects the command.
    case "provider/asr-copy-requested": {
      const command = selectAsr(state).rows.find((row) => row.id === action.id)?.command;
      if (!command) return done(state);
      return done({ ...state, copy: null }, [{ type: "call", key: "provider/asr-copy", name: "clipboard.write", args: [command], ok: "provider/asr-copy-succeeded", error: "provider/asr-copy-failed", meta: { id: action.id, request: state.request } }]);
    }
    case "provider/asr-copy-succeeded":
      return action.meta.request === state.request ? done({ ...state, copy: { id: action.meta.id, how: "copied" } }) : done(state);
    case "provider/asr-copy-failed":
      if (action.meta.request !== state.request) return done(state);
      return done({ ...state, copy: { id: action.meta.id, how: "selected" } }, [{ type: "call", key: "provider/asr-select", name: "asr.select-command", args: [action.meta.id] }]);
    default:
      return done(state);
  }
}

// One store for every provider; every reducer sees every action.
export const reduce = combine({
  chatgpt: (state, action) => reduceProvider(CHATGPT, state, action),
  antigravity: (state, action) => reduceProvider(ANTIGRAVITY, state, action),
  launcher: reduceLauncher,
  asr: reduceAsr,
  devices: reduceExtensionDevices,
  processingPreferences: reduceProcessingPreferences,
  processingStagePolicy: reduceProcessingStagePolicy,
});

// ---- selectors ----

export function selectLauncher(d, s) {
  const launcher = s.launcher;
  if (!launcher) return null;
  const [label, spoken] = LAUNCHER_COPY[launcher.status] || LAUNCHER_COPY.error;
  const account = launcher.status === "connected" ? t(" với {account}", { account: launcher.account || t("tài khoản") }) : "";
  return {
    status: launcher.status,
    ariaLabel: t("Kết nối {name}: {state}", { name: d.launcherName, state: [spoken, account] }),
    title: [d.launcherName, ": ", label],
  };
}

// Which sidebar launchers show: only providers whose status is connected. The row hides when none do.
// `local` is the Local AI placeholder: it is not integrated, so it is never online today.
export function selectLauncherVisibility(state) {
  // A reload that keeps the last state ("loading" with a connected `info`) stays online: no hide/show flash.
  const online = (slice) => slice?.launcher?.status === "connected" || (slice?.launcher?.status === "loading" && slice.info?.status === "connected");
  // Local AI is not wired. To enable it: add a `local` provider slice (status in `launcher`), replace `false`
  // below with `online(state.local)`, and add a click listener for #launcher-local in connections.js
  // (launcherElements.local exists; only chatgpt/antigravity have listeners and renderLauncher state).
  const visible = { chatgpt: online(state.chatgpt), antigravity: online(state.antigravity), local: false };
  const count = Object.values(visible).filter(Boolean).length;
  return { ...visible, count };
}

const overviewProvider = (d, s, section) => {
  const status = s.statusText || s.badge.text || d.copy.loading;
  const selected = s.savedModel;
  return {
    id: section,
    name: d.overviewName || d.launcherName,
    status,
    model: selected ? modelName(s, selected) : t("Chưa chọn model"),
    effort: selected && s.savedEffort && s.savedEffort !== "default" ? (d.effortLabels?.[s.savedEffort] ?? s.savedEffort) : null,
    tone: s.badge.state,
    disabled: false,
  };
};

// The overview is read-only: it summarizes the two provider slices and exposes navigation only.
// Provider controls remain on their own sub-item pages.
export function selectProviderOverview(state) {
  return [
    overviewProvider(CHATGPT, state.chatgpt, "openai"),
    overviewProvider(ANTIGRAVITY, state.antigravity, "antigravity"),
    { id: "local", name: "Local AI", status: t("Sắp hỗ trợ"), model: null, disabled: true },
  ];
}

// What the settings dialog shows for the catalog: server readiness and the resolved default.
const ASR_STATUS = {
  ready: t("Sẵn sàng"),
  not_prepared: t("Chưa chuẩn bị"),
  installing: t("Đang cài đặt"),
  gpu_required: t("Cần GPU NVIDIA"),
  worker_unavailable: t("Chưa kiểm tra được"),
};

const ASR_COPY = {
  copied: t("Đã sao chép lệnh."),
  selected: t("Không sao chép được. Lệnh đã được chọn; nhấn Ctrl+C."),
};

const DEFAULT_REFUSALS = {
  not_prepared: t("Model này chưa được cài, nên chưa đặt làm mặc định được."),
  gpu_required: t("Model này cần GPU NVIDIA, nên không đặt làm mặc định được trên máy này."),
  worker_unavailable: t("Worker chưa sẵn sàng nên chưa đổi được model mặc định."),
};

// The control above the list: the hardware's default, or one model that can run here now.
function defaultControl(s, auto, rows, usable, hardware) {
  const chosen = s.defaultPending !== undefined ? s.defaultPending : s.defaultModel ?? null;
  const options = [
    { value: "auto", label: hardware ? t("Tự động theo phần cứng ({model})", { model: hardware }) : t("Tự động theo phần cứng") },
    ...rows.map((row) => ({ value: row.id, label: row.state === "ready" ? row.label : t("{model} · chưa sẵn sàng", { model: row.label }), disabled: row.state !== "ready" })),
  ];
  const name = rows.find((row) => row.id === chosen)?.label ?? chosen;
  const broken = Boolean(chosen && auto && !auto.ready && s.defaultPending === undefined);
  const damaged = Boolean(s.defaultDamaged && !chosen && usable);
  return {
    value: chosen ?? "auto",
    options,
    disabled: !usable,
    refusal: s.defaultRefusal ? DEFAULT_REFUSALS[s.defaultRefusal] ?? t("Chưa đổi được model mặc định. Hãy thử lại.") : null,
    text: damaged
      ? t("Không đọc được model mặc định đã lưu, nên đang dùng theo phần cứng của máy. Hãy chọn lại.")
      : broken
      ? t("Model mặc định {model} chưa chạy được trên máy này. Lần chép lời Tự động sẽ bị từ chối cho đến khi bạn cài lại hoặc chọn mặc định khác.", { model: name })
      : chosen
        ? t("Lần chép lời Tự động dùng {model}. Mỗi lần chạy vẫn chọn được model khác.", { model: name })
        : hardware
          ? t("Mặc định theo phần cứng của máy: {model}.", { model: hardware })
          : t("Mặc định theo phần cứng của máy."),
    broken: broken || damaged,
  };
}

const INSTALL_GUIDANCE = t("Tải model công khai về máy này. Bản ghi không rời khỏi máy.");
const INSTALL_PHASES = {
  sending: t("Đang gửi yêu cầu cài đặt…"),
  queued: t("Đang chờ cài đặt…"),
  downloading: t("Đang tải model…"),
  converting: t("Đang chuyển đổi model…"),
  verifying: t("Đang kiểm tra file model…"),
  cancelling: t("Đang hủy…"),
};
// What a failed or refused install says, in plain words and with the way out.
const INSTALL_ERRORS = {
  insufficient_disk: (space) => (space ? t("Không đủ dung lượng: cần {required}, còn {free}. Giải phóng chỗ trống rồi thử lại.", space) : t("Không đủ dung lượng. Giải phóng chỗ trống rồi thử lại.")),
  network: () => t("Mất kết nối khi tải model. Kiểm tra mạng của máy rồi thử lại."),
  disk_full: () => t("Ổ đĩa đầy giữa chừng. Giải phóng chỗ trống rồi thử lại."),
  integrity: () => t("File tải về không hợp lệ. Thử lại để tải lại."),
  target_not_empty: () => t("Thư mục model đã có file khác nên không ghi đè. Chuyển file đó đi rồi thử lại."),
  models_not_writable: () => t("Dịch vụ cài đặt không ghi được vào thư mục model. Kiểm tra quyền của thư mục."),
  interrupted: () => t("Quá trình cài đặt bị gián đoạn. Thử lại."),
};
const INSTALL_REFUSALS = {
  gpu_required: t("Model này cần GPU NVIDIA nên không cài được ở đây."),
  model_ready: t("Model này đã sẵn sàng."),
  installer_unavailable: t("Dịch vụ cài model chưa chạy. Dùng lệnh chuẩn bị model."),
  models_not_writable: t("Dịch vụ cài đặt không ghi được vào thư mục model. Kiểm tra quyền của thư mục."),
  worker_unavailable: ASR_MODEL_GUIDANCE.worker_unavailable,
  install_not_active: t("Không còn lượt cài nào để hủy."),
  request_failed: t("Không gửi được yêu cầu. Thử lại."),
};

const finite = (value) => (Number.isFinite(value) && value >= 0 ? value : null);

// The install block of one unprepared model: the offer, the running job, or the failure with its retry.
function installView(choice, notice) {
  const job = isObject(choice.install) ? choice.install : { state: "idle" };
  const required = finite(choice.required_bytes);
  const free = finite(choice.free_bytes);
  const space = required === null ? null : free === null ? { required: bytes(required) } : { required: bytes(required), free: bytes(free) };
  const spaceLine = space ? (space.free ? t("Cần {required} trống, còn {free}.", space) : t("Cần {required} trống.", space)) : null;
  const refusal = notice ? INSTALL_REFUSALS[notice.code] ?? INSTALL_REFUSALS.request_failed : null;
  if (JOB_ACTIVE.includes(job.state)) {
    const phase = job.sending ? "sending" : job.state === "running" ? job.phase ?? "downloading" : job.state;
    const total = finite(job.bytes_total);
    const done = finite(job.bytes_done);
    const counting = phase === "downloading" && total && done !== null;
    return {
      view: { kind: "progress", phase: typeof phase === "string" && Object.hasOwn(INSTALL_PHASES, phase) ? INSTALL_PHASES[phase] : INSTALL_PHASES.downloading, cancelDisabled: job.state === "cancelling" || job.sending === true, refusal },
      progress: { ratio: counting ? Math.min(done / total, 1) : null, detail: counting ? t("{done} / {total}", { done: bytes(done), total: bytes(total) }) : null },
    };
  }
  if (job.state === "failed") {
    const message = (INSTALL_ERRORS[job.error] ?? INSTALL_ERRORS.interrupted)(finite(job.required_bytes) !== null && finite(job.free_bytes) !== null ? { required: bytes(job.required_bytes), free: bytes(job.free_bytes) } : space);
    return { view: { kind: "failed", message, refusal }, progress: null };
  }
  const roomy = required === null || free === null || free >= required;
  return { view: { kind: "offer", spaceLine, blocked: !roomy, blockedMessage: roomy ? null : INSTALL_ERRORS.insufficient_disk(space), refusal }, progress: null };
}

export function selectAsr(s) {
  const text = { loading: t("Đang tải danh sách model…"), error: t("Không tải được danh sách model. Mở lại Cài đặt để thử lại."), empty: t("Máy chủ không trả về model nào. Mở lại Cài đặt để thử lại.") }[s.status] ?? null;
  const auto = s.models.find((choice) => choice.id === "auto");
  const models = s.models.filter((choice) => choice.id !== "auto");
  if (s.status === "loading" && !models.length) return { text, defaultText: null, rows: [] };
  if (s.status === "error" || s.status === "empty") return { text, defaultText: null, rows: [] };
  const hardware = s.hardwareModel ?? (auto?.chosen ? null : rawModelName(auto));
  const hardwareLabel = asrDisplayName(hardware);
  const hardwareMatches = hardware !== null ? models.filter((choice) => rawModelName(choice) === hardware) : [];
  const defaultId = s.defaultModel ?? (hardwareMatches.length === 1 ? hardwareMatches[0].id : null);
  const usable = installerUsable(s.installer);
  const rows = models.map((choice) => {
    const reason = choice.ready === true ? "ready" : Object.hasOwn(ASR_STATUS, choice.reason) ? choice.reason : "not_prepared";
    const notice = s.notice?.id === choice.id ? s.notice : null;
    const prepareFallback = choice.install?.fallback === true;
    // Without a usable installer the page keeps what it always had: the command to copy.
    const install = reason === "not_prepared" && !prepareFallback && (usable || (s.installer.available && jobActive(choice))) ? installView(choice, notice) : null;
    const busy = install?.view.kind === "progress";
    const state = busy ? "installing" : reason;
    const refusal = notice ? INSTALL_REFUSALS[notice.code] ?? INSTALL_REFUSALS.request_failed : null;
    const command = reason === "not_prepared" && !install && (!prepareFallback || choice.install?.showPrepare === true) ? choice.prepare_command || "" : "";
    return {
      id: choice.id,
      ...asrModelText(choice),
      isDefault: choice.id === defaultId,
      state,
      status: ASR_STATUS[state],
      guidance: install ? INSTALL_GUIDANCE : refusal ?? (reason === "not_prepared" && choice.prepare_command
        ? INSTALL_REFUSALS[s.installer.available ? "models_not_writable" : "installer_unavailable"]
        : ASR_MODEL_GUIDANCE[reason] ?? null),
      command,
      copy: s.copy?.id === choice.id ? ASR_COPY[s.copy.how] : null,
      install: install?.view ?? null,
      progress: install?.progress ?? null,
    };
  });
  // No worker means no model can be checked: say it once, above the list, instead of on every row.
  const workerDown = rows.length > 0 && rows.every((row) => row.state === "worker_unavailable");
  return {
    text: workerDown ? ASR_MODEL_GUIDANCE.worker_unavailable : text,
    defaultText: null,
    defaultControl: auto ? defaultControl(s, auto, rows, !workerDown, hardwareLabel) : null,
    rows: workerDown ? rows.map((row) => ({ ...row, guidance: null })) : rows,
  };
}

export function selectView(d, s) {
  const connected = s.info?.status === "connected";
  const inUse = providerInUse(s);
  const mutationReason = inUse ? errorMessageForCode("provider_in_use", 409, d.id) : null;
  const model = s.selectedModel;
  const available = modelAvailable(s, model);
  const efforts = d.effort.kind === "per-model" ? [{ value: "default", label: DEFAULT_EFFORT_LABEL }, ...supportedEfforts(s, model).map((value) => ({ value, label: EFFORT_LABELS[value] }))] : null;
  let effort = efforts ? effortValue(d, s, model, s.selectedEffort) : s.selectedEffort;
  if (efforts && model && !available && model === s.savedModel && Object.hasOwn(EFFORT_LABELS, s.savedEffort)) {
    effort = s.savedEffort;
    efforts.push({ value: effort, label: EFFORT_LABELS[effort], disabled: true });
  }
  const view = {
    effortOptions: efforts,
    effortValue: effort,
    account: s.info ? s.info.account?.label || d.copy.noAccount : null,
    modelSectionHidden: !connected,
    signInHidden: connected || Boolean(s.login),
    registrationHidden: d.id !== "chatgpt"
      || !s.info
      || !["connected", "reconnect_required"].includes(s.info.status)
      || Boolean(s.login),
    reloginHidden: d.id !== "chatgpt"
      || !s.info
      || s.info.status !== "connected"
      || Boolean(s.login || s.pending.recreate),
    reloginDisabled: inUse || s.signInDisabled || s.pending.recreate,
    registrationConfirming: d.id === "chatgpt" && s.recreateConfirming,
    registrationDisabled: inUse || s.pending.recreate,
    registrationLabel: d.copy.recreateConfirm,
    registrationSubmitting: d.copy.recreateSubmitting,
  };
  if (d.exclusive) {
    const anyBusy = busy(d, s, "save");
    const mutationBlocked = inUse || anyBusy;
    return {
      ...view,
      mutationReason,
      modelDisabled: !connected || mutationBlocked,
      effortDisabled: !connected || mutationBlocked,
      saveDisabled: !available || mutationBlocked || (model === s.savedModel && effort === s.savedEffort),
      verifyDisabled: !available || mutationBlocked,
      loginHidden: !s.login,
      disconnectHidden: !connected,
      disconnectDisabled: inUse || s.pending.disconnect,
      disconnectLabel: s.pending.disconnect ? d.copy.disconnecting : d.copy.disconnect,
    };
  }
  const canUse = connected && available;
  const preferenceActive = typeof s.preferences.models[d.id] === "string" && s.preferences.models[d.id] !== "";
  return {
    ...view,
    mutationReason,
    modelDisabled: !connected || inUse || s.pending.save || s.models.length === 0,
    effortDisabled: !canUse || inUse || s.pending.save || efforts.length < 2,
    saveDisabled: !canUse || inUse || s.pending.save || (model === s.savedModel && effort === s.savedEffort && preferenceActive),
    verifyDisabled: !canUse || inUse || s.pending.verify,
    pendingHidden: !s.login,
    cancelDisabled: !s.login || s.cancelling,
    disconnectHidden: !s.info || s.info.status === "disconnected",
    disconnectDisabled: inUse || s.pending.disconnect,
    disconnectLabel: s.pending.disconnect ? d.copy.disconnecting : d.copy.disconnect,
  };
}
