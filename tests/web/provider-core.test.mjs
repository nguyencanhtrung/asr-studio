import assert from "node:assert/strict";
import test from "node:test";

import { createRunner, createStore } from "../../src/asr_studio/web/store.js";
import { ANTIGRAVITY, CHATGPT, SETTINGS_SECTION_KEY, SETTINGS_SECTIONS, SETTINGS_TOP_LEVELS, initialState, reduce, selectAsr, selectLauncher, selectLauncherVisibility, selectProviderOverview, selectView, settingsParent } from "../../src/asr_studio/web/provider-core.js";

const tick = () => new Promise((resolve) => setImmediate(resolve));
const reply = (status, body) => ({ ok: status < 400, status, text: async () => JSON.stringify(body) });
const T0 = Date.parse("2026-01-01T00:00:00Z");
const LATER = new Date(T0 + 60_000).toISOString();
const SOON = new Date(T0 + 600_000).toISOString();

const LIST = {
  providers: [
    { id: "chatgpt", status: "connected", account: { label: "a@example.com" }, in_use: false, in_use_reason: null },
    { id: "antigravity", status: "connected", account: { label: "g@example.com" }, in_use: false, in_use_reason: null },
  ],
};
const LIST_IN_USE = {
  providers: [
    { id: "chatgpt", status: "connected", account: { label: "a@example.com" }, in_use: true, in_use_reason: "notes" },
    { id: "antigravity", status: "connected", account: { label: "g@example.com" }, in_use: false, in_use_reason: null },
  ],
};
const LIST_OUT = { providers: [{ id: "chatgpt", status: "disconnected" }, { id: "antigravity", status: "disconnected" }] };
const LIST_OUT_WITH_OWNER = {
  providers: [
    { id: "chatgpt", status: "disconnected" },
    { id: "antigravity", status: "disconnected", saved_model: "g-saved", reasoning_effort: "medium" },
  ],
};
const MODELS = {
  chatgpt: { models: [{ id: "m1", display_name: "M1", reasoning_efforts: ["low", "high"] }, { id: "m2", display_name: "M2" }], selected_model: "m1" },
  antigravity: { models: [{ id: "g1", display_name: "G1" }, { id: "g2", display_name: "G2" }], selected_model: "g1", reasoning_effort: "medium" },
};
const PREFS = { provider: "chatgpt", models: { chatgpt: "m1" }, reasoning_effort: "low" };

// Per provider: the second model to pick and the endpoint of its save request.
const CASES = [
  { d: CHATGPT, other: "m2", save: ["PUT", "/api/notes-preferences"], login: "popup" },
  { d: ANTIGRAVITY, other: "g2", save: ["PUT", "/api/providers/antigravity/preference"], login: "code" },
];

// Real store and runner over fakes: requests wait in `calls` until a test answers them; timers wait in `timers`.
function setup() {
  const calls = [];
  const fetch = (url, init) =>
    new Promise((resolve, reject) => {
      calls.push({ url, init, resolve, reject, method: init.method, body: init.body && JSON.parse(init.body), done: false });
    });
  const clock = { now: T0 };
  const timers = [];
  const written = [];
  const events = [];
  const clipboard = { refuse: false, written: [], selected: [] };
  const opened = { blocked: false, popup: null, replaced: [] };
  const open = () => {
    if (opened.blocked) return null;
    opened.popup = {
      closed: false,
      opener: "set",
      document: { title: "", body: { textContent: "" } },
      location: { replace: (url) => opened.replaced.push(url) },
      close() {
        this.closed = true;
      },
    };
    return opened.popup;
  };
  const run = createRunner({
    fetch,
    setTimeout: (callback, delay) => timers.push({ callback, delay, live: true }) - 1,
    clearTimeout: (id) => {
      if (timers[id]) timers[id].live = false;
    },
    XMLHttpRequest: class {},
    storage: { session: () => ({ setItem: (k, v) => written.push(["write", k, v]), removeItem: (k) => written.push(["remove", k]) }) },
    navigate: () => {},
    open,
    calls: {
      "provider.choice-changed": () => events.push("provider.choice-changed"),
      "asr.settings-changed": () => {},
      "clipboard.write": async (text) => {
        if (clipboard.refuse) throw new Error("denied");
        clipboard.written.push(text);
      },
      "asr.select-command": (id) => clipboard.selected.push(id),
    },
    now: () => clock.now,
  });
  const store = createStore({ reduce, initialState, run });
  const answer = async (match, status, body) => {
    const call = calls.find((c) => !c.done && match(c));
    assert.ok(call, "no pending call");
    call.done = true;
    call.resolve(reply(status, body));
    await tick();
  };
  const fail = async (match) => {
    const call = calls.find((c) => !c.done && match(c));
    assert.ok(call, "no pending call");
    call.done = true;
    call.reject(new TypeError("offline"));
    await tick();
  };
  const is = (method, path) => (c) => c.method === method && c.url.includes(path);
  const pending = (match) => calls.filter((c) => !c.done && match(c));
  const fire = (delay) => {
    const timer = timers.find((item) => item.live && (delay === undefined || item.delay === delay));
    assert.ok(timer, `no timer ${delay}`);
    timer.live = false;
    timer.callback();
  };
  const live = () => timers.filter((item) => item.live).map((item) => item.delay);
  return { store, calls, answer, fail, is, pending, fire, live, clock, written, events, clipboard, opened, state: () => store.getState() };
}

const own = (env, d) => env.state()[d.id];
const dispatch = (env, d, type, extra = {}) => env.store.dispatch({ type: `provider/${type}`, provider: d.id, ...extra });

// Open the dialog and answer both loads: the provider is connected with its catalog.
async function loaded(env, { list = LIST, open = true } = {}) {
  if (open) env.store.dispatch({ type: "provider/dialog-opened", launcher: "chatgpt" });
  await env.answer(env.is("GET", "/api/providers"), 200, list);
  await env.answer(env.is("GET", "/api/notes-preferences"), 200, PREFS);
  await env.answer(env.is("GET", "/api/providers/chatgpt/models"), 200, MODELS.chatgpt);
  await env.answer(env.is("GET", "/api/providers"), 200, list);
  if (list.providers.some((item) => item.id === "antigravity" && item.status === "connected")) {
    await env.answer(env.is("GET", "/api/providers/antigravity/models"), 200, MODELS.antigravity);
  }
}

// ---- settings sections ----

test("the settings dialog opens at the overview, provider sub-item, or saved section", () => {
  const opened = (state, action) => reduce(state, { type: "provider/dialog-opened", ...action });
  const selected = reduce(initialState, { type: "provider/settings-section-selected", section: "about" }).state;
  assert.equal(selected.launcher.section, "about");
  assert.equal(opened(selected, { launcher: null }).state.launcher.section, "ai");
  assert.equal(opened(selected, { launcher: "chatgpt" }).state.launcher.section, "openai");
  assert.equal(opened(selected, { launcher: "antigravity" }).state.launcher.section, "antigravity");

  const reopened = opened(initialState, { launcher: null, section: "theme" });
  assert.equal(reopened.state.launcher.section, "theme");
  const removal = reopened.effects.filter((effect) => effect.key === SETTINGS_SECTION_KEY);
  assert.deepEqual(removal, [{ type: "storage", key: SETTINGS_SECTION_KEY, area: "session", op: "remove" }]);
  assert.equal(opened(initialState, { launcher: null }).effects.some((effect) => effect.key === SETTINGS_SECTION_KEY), false);
});

test("settings ids share one namespace, skip Local AI, and use five phone tabs", () => {
  const google = reduce(initialState, { type: "provider/dialog-opened", launcher: "antigravity" }).state;
  assert.deepEqual(google.launcher, { section: "antigravity" });
  assert.equal(Object.hasOwn(google.launcher, "scroll"), false);
  assert.deepEqual(SETTINGS_TOP_LEVELS, ["ai", "processing", "asr", "diarization", "devices", "extension", "theme", "about"]);
  assert.deepEqual(SETTINGS_SECTIONS, ["ai", "openai", "antigravity", "local", "processing", "asr", "diarization", "devices", "extension", "theme", "about"]);
  assert.ok(SETTINGS_SECTIONS.includes("local"));
  assert.equal(settingsParent("processing"), "ai");
  assert.equal(reduce(initialState, { type: "provider/settings-section-selected", section: "local" }).state.launcher.section, "ai");
  assert.equal(reduce(initialState, { type: "provider/settings-section-selected", section: "processing" }).state.launcher.section, "processing");
});

test("the provider overview is read-only and summarizes status and selected model", () => {
  const state = {
    ...initialState,
    chatgpt: {
      ...initialState.chatgpt,
      statusText: "Đã kết nối",
      savedModel: "m1",
      selectedModel: "draft-model",
      models: [
        { id: "m1", display_name: "Saved model" },
        { id: "draft-model", display_name: "Draft model" },
      ],
    },
    antigravity: { ...initialState.antigravity, savedModel: "g1", models: [{ id: "g1", display_name: "G1" }] },
  };
  const rows = selectProviderOverview(state);
  assert.deepEqual(rows.map((row) => row.id), ["openai", "antigravity", "local"]);
  assert.equal(rows[0].model, "Saved model");
  assert.equal(rows[1].name, "Google Antigravity");
  assert.equal(rows[2].disabled, true);
  assert.equal(rows[2].status.text, "Sắp hỗ trợ");
});

// ---- load ----

test("opening the dialog loads status, preferences and catalog for both providers", async () => {
  const env = setup();
  env.store.dispatch({ type: "provider/dialog-opened", launcher: "antigravity" });
  assert.equal(own(env, CHATGPT).badge.state, "loading");
  assert.equal(own(env, CHATGPT).launcher.status, "loading");
  assert.equal(own(env, ANTIGRAVITY).badge.state, "loading"); // Google keeps its markup until the answer
  await loaded(env, { list: LIST, open: false });
  const chatgpt = own(env, CHATGPT);
  assert.equal(chatgpt.badge.state, "connected");
  assert.deepEqual(chatgpt.models.map((m) => m.id), ["m1", "m2"]);
  assert.equal(chatgpt.selectedModel, "m1");
  assert.equal(chatgpt.selectedEffort, "low");
  assert.deepEqual(selectView(CHATGPT, chatgpt).effortOptions.map((o) => o.value), ["default", "low", "high"]);
  const google = own(env, ANTIGRAVITY);
  assert.equal(google.savedModel, "g1");
  assert.equal(google.selectedEffort, "medium");
  assert.equal(selectLauncher(ANTIGRAVITY, google).status, "connected");
  assert.equal(chatgpt.loading || google.loading, false);
});

test("in-use metadata blocks only the pinned provider and keeps the other provider usable", async () => {
  const env = setup();
  await loaded(env, { list: LIST_IN_USE });
  const pinned = own(env, CHATGPT);
  const before = pinned.selectedModel;
  dispatch(env, CHATGPT, "choice-edited", { field: "model", value: "m2" });
  dispatch(env, CHATGPT, "save-requested");
  dispatch(env, CHATGPT, "verify-requested");
  dispatch(env, CHATGPT, "disconnect-confirm-toggled", { open: true });
  assert.equal(pinned.selectedModel, before);
  assert.equal(pinned.confirming, false);
  assert.equal(env.pending((call) => call.url.includes("/api/notes-preferences")).length, 0);
  assert.equal(selectView(CHATGPT, pinned).modelDisabled, true);
  assert.equal(selectView(CHATGPT, pinned).disconnectDisabled, true);
  assert.match(selectView(CHATGPT, pinned).mutationReason.text, /đổi model/);
  assert.equal(selectView(ANTIGRAVITY, own(env, ANTIGRAVITY)).modelDisabled, false);
  assert.equal(selectView(ANTIGRAVITY, own(env, ANTIGRAVITY)).disconnectDisabled, false);
});

test("a provider_in_use catalog refusal preserves the known connected provider state", async () => {
  const env = setup();
  await loaded(env);
  env.store.dispatch({ type: "provider/dialog-opened", launcher: "chatgpt" });
  await env.answer(env.is("GET", "/api/providers"), 200, LIST_IN_USE);
  await env.answer(env.is("GET", "/api/providers"), 200, LIST_IN_USE);
  await env.answer(env.is("GET", "/api/notes-preferences"), 200, PREFS);
  await env.answer(env.is("GET", "/api/providers/chatgpt/models"), 409, { detail: { code: "provider_in_use" } });
  await env.answer(env.is("GET", "/api/providers/antigravity/models"), 200, MODELS.antigravity);
  const s = own(env, CHATGPT);
  assert.equal(s.info.status, "connected");
  assert.equal(s.info.in_use, true);
  assert.equal(s.badge.state, "connected");
  assert.equal(s.info.account.label, "a@example.com");
  assert.deepEqual(s.models.map((model) => model.id), ["m1", "m2"]);
  assert.equal(s.error.code, "provider_in_use");
});

test("dedicated provider copy wins over a generic HTTP status, while transport loss stays distinct", async () => {
  const unavailable = setup();
  await loaded(unavailable);
  dispatch(unavailable, CHATGPT, "choice-edited", { field: "model", value: "m2" });
  dispatch(unavailable, CHATGPT, "save-requested");
  await unavailable.answer(unavailable.is("PUT", "/api/notes-preferences"), 503, {
    detail: { code: "provider_unavailable", message: "The provider is offline." },
  });
  assert.match(unavailable.state().chatgpt.error.text.text, /tạm thời không khả dụng/);
  assert.doesNotMatch(unavailable.state().chatgpt.error.text.text, /không kết nối được Internet/);

  const network = setup();
  await loaded(network);
  dispatch(network, CHATGPT, "choice-edited", { field: "model", value: "m2" });
  dispatch(network, CHATGPT, "save-requested");
  await network.fail(network.is("PUT", "/api/notes-preferences"));
  assert.deepEqual(network.state().chatgpt.error.text, { text: "Không kết nối được với máy chủ trên máy này." });
});

test("ChatGPT sign-in keeps its recovery copy on a 503", async () => {
  const env = setup();
  dispatch(env, CHATGPT, "login-requested");
  await env.answer(env.is("POST", "/api/providers/chatgpt/login-sessions"), 503, {
    detail: { code: "SIGN_IN_FAILED", message: "The sign-in service failed." },
  });
  assert.deepEqual(own(env, CHATGPT).error.text, { text: "Không thể hoàn tất đăng nhập ChatGPT." });
});

for (const { d, other } of CASES) {
  test(`${d.id}: a load answer with an old request id is stale`, async () => {
    const env = setup();
    env.store.dispatch({ type: "provider/dialog-opened", launcher: d.id });
    const first = own(env, d).loadId;
    env.store.dispatch({ type: "provider/dialog-opened", launcher: d.id });
    assert.equal(own(env, d).loadId, first + 1);
    // Reaches the reducer even if the runner had not dropped it.
    env.store.dispatch({
      type: "provider/response",
      meta: { provider: d.id, op: "providers", id: first },
      response: { status: 200, body: LIST },
    });
    assert.equal(own(env, d).info, null);
    await env.answer((c) => c.url.includes("/api/providers") && !c.done && c.method === "GET", 200, LIST);
    assert.ok(other);
  });

  test(`${d.id}: a network error on load shows the error and the unavailable badge`, async () => {
    const env = setup();
    env.store.dispatch({ type: "provider/dialog-opened", launcher: d.id });
    await env.fail(env.is("GET", "/api/providers"));
    await env.fail(env.is("GET", "/api/providers"));
    const s = own(env, d);
    assert.equal(s.badge.state, "error");
    assert.equal(s.error.code, "NETWORK_ERROR");
    assert.equal(s.launcher.status, "error");
    assert.equal(s.loading, false);
    assert.deepEqual(s.error.text, { text: "Không kết nối được với máy chủ trên máy này." });
  });
}

test("a failed load after a known status keeps the last status (ChatGPT)", async () => {
  const env = setup();
  await loaded(env);
  env.store.dispatch({ type: "provider/dialog-opened", launcher: "chatgpt" });
  await env.fail(env.is("GET", "/api/providers"));
  await env.fail(env.is("GET", "/api/providers"));
  const s = own(env, CHATGPT);
  assert.equal(s.badge.state, "connected");
  assert.equal(s.error.code, "NETWORK_ERROR");
});

test("an invalid ChatGPT status answer is an error; a missing Google entry too", async () => {
  const env = setup();
  env.store.dispatch({ type: "provider/dialog-opened", launcher: "chatgpt" });
  await env.answer(env.is("GET", "/api/providers"), 200, { providers: [{ id: "chatgpt", status: "weird" }] });
  await env.answer(env.is("GET", "/api/providers"), 200, { providers: [] });
  assert.equal(own(env, CHATGPT).error.code, "INVALID_PROVIDER_STATUS");
  assert.equal(own(env, ANTIGRAVITY).error.code, "INVALID_PROVIDER_STATUS");
  assert.equal(own(env, ANTIGRAVITY).badge.state, "error");
});

test("the page-load status reads both buttons; a newer dialog read wins", async () => {
  const env = setup();
  env.store.dispatch({ type: "provider/header-requested" });
  await env.answer(env.is("GET", "/api/providers"), 200, LIST);
  assert.equal(own(env, CHATGPT).launcher.status, "connected");
  assert.equal(own(env, ANTIGRAVITY).launcher.status, "connected");

  const slow = setup();
  slow.store.dispatch({ type: "provider/header-requested" });
  slow.store.dispatch({ type: "provider/dialog-opened", launcher: "chatgpt" }); // newer ChatGPT read
  await slow.answer((c) => c.url.includes("/api/providers") && c.method === "GET" && c.init.headers.Accept && true, 200, LIST_OUT);
  const first = own(slow, CHATGPT);
  assert.notEqual(first.launcher?.status, "disconnected"); // the loading state stays; the stale header answer is dropped
});

test("the page-load status read failing sets both buttons to error", async () => {
  const env = setup();
  env.store.dispatch({ type: "provider/header-requested" });
  await env.fail(env.is("GET", "/api/providers"));
  assert.equal(own(env, CHATGPT).launcher.status, "error");
  assert.equal(own(env, ANTIGRAVITY).launcher.status, "error");
});

test("a disconnected Antigravity load keeps its committed owner pair", async () => {
  const env = setup();
  env.store.dispatch({ type: "provider/dialog-opened", launcher: "antigravity" });
  await env.answer(env.is("GET", "/api/providers"), 200, LIST_OUT_WITH_OWNER);
  await env.answer(env.is("GET", "/api/providers"), 200, LIST_OUT_WITH_OWNER);
  assert.equal(own(env, ANTIGRAVITY).savedModel, "g-saved");
  assert.equal(own(env, ANTIGRAVITY).savedEffort, "medium");
  assert.equal(own(env, ANTIGRAVITY).selectedModel, "g-saved");
  assert.equal(own(env, ANTIGRAVITY).selectedEffort, "medium");
});

test("a page-load answer does not overwrite a Google status the dialog already showed", async () => {
  const env = setup();
  env.store.dispatch({ type: "provider/header-requested" });
  env.store.dispatch({ type: "provider/dialog-opened", launcher: "antigravity" });
  const [header, chatgptRead, googleRead] = env.calls;
  assert.equal(header.init.method, "GET");
  for (const call of [chatgptRead, googleRead]) {
    call.done = true;
    call.resolve(reply(200, LIST));
  }
  await tick();
  header.done = true;
  header.resolve(reply(200, LIST_OUT)); // the slower page-load answer
  await tick();
  assert.equal(own(env, ANTIGRAVITY).launcher.status, "connected");
});

// ---- repeated actions while busy ----

for (const { d, other, save } of CASES) {
  test(`${d.id}: save, verify and disconnect ignore a second request while one runs`, async () => {
    const env = setup();
    await loaded(env);
    dispatch(env, d, "choice-edited", { field: "model", value: other });
    dispatch(env, d, "save-requested");
    dispatch(env, d, "save-requested");
    assert.equal(env.pending(env.is(...save)).length, 1);
    assert.equal(selectView(d, own(env, d)).saveDisabled, true);
    await env.answer(env.is(...save), 200, d === CHATGPT
      ? { models: { chatgpt: other }, reasoning_effort: "default" }
      : { provider: d.id, model: other, reasoning_effort: "high" });
    assert.equal(own(env, d).savedModel, other);
    assert.equal(own(env, d).ownerModel, other);
    assert.equal(own(env, d).ownerEffort, own(env, d).savedEffort);
    assert.deepEqual(env.events, ["provider.choice-changed"]);

    dispatch(env, d, "verify-requested");
    dispatch(env, d, "verify-requested");
    assert.equal(env.pending(env.is("POST", "/verify")).length, 1);
    await env.answer(env.is("POST", "/verify"), 200, { model: other, reasoning_effort: "default", verified_at: LATER });
    assert.ok(own(env, d).summary);
    assert.equal(own(env, d).verifyResult.state, "success");

    dispatch(env, d, "disconnect-confirm-toggled", { open: true });
    dispatch(env, d, "disconnect-requested");
    dispatch(env, d, "disconnect-requested");
    assert.equal(env.pending(env.is("DELETE", "/connection")).length, 1);
  });
}

test("ChatGPT owner save installs the exact returned model and effort as the committed pair", async () => {
  const env = setup();
  await loaded(env);
  dispatch(env, CHATGPT, "choice-edited", { field: "model", value: "m2" });
  dispatch(env, CHATGPT, "save-requested");
  await env.answer(env.is("PUT", "/api/notes-preferences"), 200, {
    models: { chatgpt: "gpt-5.5" },
    reasoning_effort: "high",
    reasoning_efforts: { chatgpt: "high" },
  });
  const saved = own(env, CHATGPT);
  assert.equal(saved.ownerModel, "gpt-5.5");
  assert.equal(saved.ownerEffort, "high");
  assert.equal(saved.savedModel, "gpt-5.5");
  assert.equal(saved.savedEffort, "high");
  assert.equal(saved.preferences.reasoning_efforts.chatgpt, "high");
});

test("an OpenAI catalog reply cannot replace an explicit unconfigured owner snapshot", async () => {
  const env = setup();
  env.store.dispatch({ type: "provider/dialog-opened", launcher: "chatgpt" });
  await env.answer(env.is("GET", "/api/providers"), 200, LIST);
  await env.answer(env.is("GET", "/api/notes-preferences"), 200, {
    provider: null,
    models: {},
    reasoning_effort: "default",
    reasoning_efforts: { chatgpt: "default", antigravity: "medium" },
  });
  assert.equal(own(env, CHATGPT).ownerModel, null);
  assert.equal(own(env, CHATGPT).ownerEffort, "default");
  assert.equal(own(env, CHATGPT).ownerKnown, true);

  // A first owner save can land after preferences and before the held catalog
  // reply. The catalog may fill historical form fields, but not the committed pair.
  await env.answer(env.is("GET", "/api/providers/chatgpt/models"), 200, {
    models: [{ id: "m2", display_name: "M2", reasoning_efforts: ["low", "high"] }],
    selected_model: "m2",
  });
  const chatgpt = own(env, CHATGPT);
  assert.equal(chatgpt.selectedModel, "m2");
  assert.equal(chatgpt.savedModel, "m2");
  assert.equal(chatgpt.ownerModel, null);
  assert.equal(chatgpt.ownerEffort, "default");
  assert.equal(chatgpt.ownerKnown, true);
});

test("a read that started before an owner save cannot restore either provider's old pair", () => {
  for (const { d, other, save } of CASES) {
    const providerModels = d === CHATGPT
      ? [
        { id: "m1", display_name: "M1", reasoning_efforts: ["low", "high"] },
        { id: "m2", display_name: "M2", reasoning_efforts: ["low", "high"] },
      ]
      : [{ id: "g1", display_name: "G1" }, { id: "g2", display_name: "G2" }];
    const initialModel = d === CHATGPT ? "m1" : "g1";
    const initialEffort = d === CHATGPT ? "low" : "high";
    const next = d === CHATGPT ? "m2" : "g2";
    let state = {
      ...initialState,
      [d.id]: {
        ...initialState[d.id],
        info: { id: d.id, status: "connected", account: { label: "fixture" } },
        models: providerModels,
        modelOptions: providerModels.map((model) => ({ value: model.id, label: model.display_name, disabled: false })),
        selectedModel: initialModel,
        savedModel: initialModel,
        selectedEffort: initialEffort,
        savedEffort: initialEffort,
        ownerModel: initialModel,
        ownerEffort: initialEffort,
        ownerKnown: true,
        catalogStatus: "loading",
        preferences: d === CHATGPT ? PREFS : initialState[d.id].preferences,
      },
    };

    const started = reduce(state, { type: "provider/dialog-opened", launcher: d.id });
    const providerRead = started.effects.find(
      (effect) => effect.meta?.provider === d.id && effect.meta.op === "providers",
    );
    assert.ok(providerRead);
    const afterProviderRead = reduce(started.state, {
      type: "provider/response",
      meta: providerRead.meta,
      response: { body: LIST },
    });
    const ownerRead = afterProviderRead.effects.find(
      (effect) => effect.meta?.provider === d.id && ["preferences", "models"].includes(effect.meta.op),
    );
    assert.ok(ownerRead);
    state = afterProviderRead.state;

    state = reduce(state, { type: "provider/choice-edited", provider: d.id, field: "model", value: next }).state;
    if (d === ANTIGRAVITY) {
      state = reduce(state, { type: "provider/choice-edited", provider: d.id, field: "effort", value: "medium" }).state;
    }
    const requested = reduce(state, { type: "provider/save-requested", provider: d.id });
    const saveEffect = requested.effects.find((effect) => effect.meta?.provider === d.id && effect.meta.op === "save");
    assert.ok(saveEffect);
    assert.equal(saveEffect.url, save[1]);
    state = requested.state;
    const acknowledged = reduce(state, {
      type: "provider/response",
      meta: saveEffect.meta,
      response: {
        body: d === CHATGPT
          ? { models: { chatgpt: next }, reasoning_effort: "high", reasoning_efforts: { chatgpt: "high" } }
          : { provider: d.id, model: next, reasoning_effort: "medium" },
      },
    }).state;
    assert.equal(acknowledged[d.id].ownerFence, 1);

    const staleBody = d === CHATGPT
      ? { ...PREFS, models: { chatgpt: initialModel }, reasoning_effort: initialEffort, reasoning_efforts: { chatgpt: initialEffort } }
      : { models: [{ id: "g1", display_name: "G1" }, { id: "g2", display_name: "G2" }], selected_model: initialModel, reasoning_effort: initialEffort };
    const stalePreferences = reduce(acknowledged, {
      type: "provider/response",
      meta: ownerRead.meta,
      response: { body: staleBody },
    });
    state = stalePreferences.state;
    for (const effect of stalePreferences.effects.filter((item) => item.meta?.provider === d.id && item.meta.op === "models")) {
      state = reduce(state, {
        type: "provider/response",
        meta: effect.meta,
        response: { body: { models: providerModels, selected_model: initialModel, reasoning_effort: initialEffort } },
      }).state;
    }
    const result = state[d.id];
    assert.equal(result.loading, false);
    assert.equal(result.ownerModel, next);
    assert.equal(result.ownerEffort, d === CHATGPT ? "high" : "medium");
    assert.equal(result.savedModel, next);
    assert.equal(result.selectedModel, next);
    assert.equal(result.selectedEffort, d === CHATGPT ? "high" : "medium");
  }
});

test("a reconnect recovery failure settles the original catalog read and keeps the confirmed owner", () => {
  const env = setup();
  let state = env.state();
  const opened = reduce(state, { type: "provider/dialog-opened", launcher: "chatgpt" });
  state = opened.state;
  const loadId = state.chatgpt.loadId;
  state = reduce(state, {
    type: "provider/response",
    meta: { provider: "chatgpt", op: "providers", id: loadId, ownerFence: state.chatgpt.ownerFence },
    response: { body: LIST },
  }).state;
  state = reduce(state, {
    type: "provider/response",
    meta: { provider: "chatgpt", op: "preferences", id: loadId, ownerFence: state.chatgpt.ownerFence },
    response: { body: PREFS },
  }).state;
  const failedCatalog = reduce(state, {
    type: "provider/request-failed",
    meta: { provider: "chatgpt", op: "models", id: loadId, ownerFence: state.chatgpt.ownerFence },
    error: { status: 409, body: { detail: { code: "reconnect_required" } } },
  });
  assert.equal(failedCatalog.effects[0].meta.operation, "models");
  const recoveryFailed = reduce(failedCatalog.state, {
    type: "provider/request-failed",
    meta: failedCatalog.effects[0].meta,
    error: { status: 503, body: { detail: { code: "unavailable" } } },
  }).state.chatgpt;
  assert.equal(recoveryFailed.loading, false);
  assert.equal(recoveryFailed.catalogStatus, "error");
  assert.equal(recoveryFailed.info.status, "connected");
  assert.equal(recoveryFailed.ownerModel, "m1");
  assert.equal(recoveryFailed.ownerEffort, "low");
});

test("a verification reply updates only verification and cannot revert a newer owner pair", async () => {
  const env = setup();
  await loaded(env);
  const before = own(env, ANTIGRAVITY);
  const state = {
    ...env.state(),
    antigravity: {
      ...before,
      info: { ...before.info, saved_model: "older-model", reasoning_effort: "high" },
      ownerModel: "committed-new-model",
      ownerEffort: "medium",
      ownerKnown: true,
      savedModel: "committed-new-model",
      savedEffort: "medium",
      selectedModel: "committed-new-model",
      selectedEffort: "medium",
      pending: { ...before.pending, verify: true },
    },
  };
  const next = reduce(state, {
    type: "provider/response",
    meta: { provider: "antigravity", op: "verify", model: "committed-new-model", effort: "medium" },
    response: { body: { model: "committed-new-model", verified_at: LATER } },
  }).state.antigravity;
  assert.equal(next.ownerModel, "committed-new-model");
  assert.equal(next.ownerEffort, "medium");
  assert.equal(next.savedModel, "committed-new-model");
  assert.equal(next.savedEffort, "medium");
  assert.equal(next.info.verification.model, "committed-new-model");
});

test("Google runs one operation at a time; ChatGPT lets save and verify overlap", async () => {
  const env = setup();
  await loaded(env);
  dispatch(env, ANTIGRAVITY, "choice-edited", { field: "model", value: "g2" });
  dispatch(env, ANTIGRAVITY, "save-requested");
  dispatch(env, ANTIGRAVITY, "verify-requested");
  assert.equal(env.pending(env.is("POST", "/api/providers/antigravity/verify")).length, 0);
  dispatch(env, CHATGPT, "choice-edited", { field: "model", value: "m2" });
  dispatch(env, CHATGPT, "save-requested");
  dispatch(env, CHATGPT, "verify-requested");
  assert.equal(env.pending(env.is("POST", "/api/providers/chatgpt/verify")).length, 1);
});

// ---- model choice ----

test("ChatGPT: changing the model resets the effort; the save request carries both", async () => {
  const env = setup();
  await loaded(env);
  dispatch(env, CHATGPT, "choice-edited", { field: "effort", value: "high" });
  assert.equal(own(env, CHATGPT).modelStatus.text.text, "Mức suy luận mới chưa được lưu.");
  dispatch(env, CHATGPT, "choice-edited", { field: "model", value: "m2" });
  assert.equal(own(env, CHATGPT).selectedEffort, "default");
  dispatch(env, CHATGPT, "save-requested");
  const call = env.pending(env.is("PUT", "/api/notes-preferences"))[0];
  assert.deepEqual(call.body, { provider: "chatgpt", model: "m2", reasoning_effort: "default" });
});

test("Google: effort edits mark the choice unsaved until it matches the saved one again", async () => {
  const env = setup();
  await loaded(env);
  dispatch(env, ANTIGRAVITY, "choice-edited", { field: "effort", value: "high" });
  assert.equal(own(env, ANTIGRAVITY).modelStatus.text.text, "Lựa chọn mới chưa được lưu.");
  dispatch(env, ANTIGRAVITY, "choice-edited", { field: "effort", value: "medium" });
  assert.equal(own(env, ANTIGRAVITY).modelStatus.text, null);
  assert.equal(selectView(ANTIGRAVITY, own(env, ANTIGRAVITY)).saveDisabled, true);
});

test("a saved model that left the catalog stays visible as a disabled option", async () => {
  const env = setup();
  env.store.dispatch({ type: "provider/dialog-opened", launcher: "chatgpt" });
  await env.answer(env.is("GET", "/api/providers"), 200, LIST);
  await env.answer(env.is("GET", "/api/notes-preferences"), 200, { ...PREFS, models: { chatgpt: "gone" } });
  await env.answer(env.is("GET", "/api/providers/chatgpt/models"), 200, MODELS.chatgpt);
  const s = own(env, CHATGPT);
  assert.equal(s.modelOptions[0].value, "gone");
  assert.equal(s.modelOptions[0].disabled, true);
  assert.equal(s.modelStatus.state, "error");
  assert.equal(selectView(CHATGPT, s).saveDisabled, true);
});

// ---- reconnect required ----

for (const { d, other, save } of CASES) {
  test(`${d.id}: a reconnect-required save error refreshes the status and never replays the save`, async () => {
    const env = setup();
    await loaded(env);
    dispatch(env, d, "choice-edited", { field: "model", value: other });
    dispatch(env, d, "save-requested");
    await env.answer(env.is(...save), 409, { detail: { code: "reconnect_required" } });
    const waiting = own(env, d);
    assert.equal(waiting.pending.save, true); // still busy until the status read ends
    if (d === ANTIGRAVITY) {
      assert.equal(waiting.info.status, "reconnect_required"); // the conservative state applies at once
      assert.deepEqual(waiting.models, []);
    }
    await env.answer(env.is("GET", "/api/providers"), 200, { providers: [{ id: d.id, status: "reconnect_required" }] });
    const s = own(env, d);
    assert.equal(s.info.status, "reconnect_required");
    assert.equal(s.pending.save, false);
    assert.equal(s.error.code, "reconnect_required");
    assert.equal(env.calls.filter((c) => c.method === "PUT").length, 1);
    assert.deepEqual(env.events, []);
  });

  test(`${d.id}: the status read after a reconnect error failing keeps the state and shows the error`, async () => {
    const env = setup();
    await loaded(env);
    dispatch(env, d, "choice-edited", { field: "model", value: other });
    dispatch(env, d, "save-requested");
    await env.answer(env.is(...save), 409, { detail: { code: "reconnect_required" } });
    await env.fail(env.is("GET", "/api/providers"));
    assert.equal(own(env, d).pending.save, false);
    assert.equal(own(env, d).error.code, "reconnect_required");
  });
}

test("ChatGPT: a 401 is the workspace session, not a provider reconnect", async () => {
  const env = setup();
  await loaded(env);
  dispatch(env, CHATGPT, "choice-edited", { field: "model", value: "m2" });
  dispatch(env, CHATGPT, "save-requested");
  await env.answer(env.is("PUT", "/api/notes-preferences"), 401, { detail: { code: "reconnect_required" } });
  assert.equal(env.pending(env.is("GET", "/api/providers")).length, 0);
  assert.equal(own(env, CHATGPT).modelStatus.state, "error");
  assert.equal(own(env, CHATGPT).pending.save, false);
});

test("a failed verify shows the failure text and is not sent again", async () => {
  const env = setup();
  await loaded(env);
  dispatch(env, CHATGPT, "verify-requested");
  await env.answer(env.is("POST", "/api/providers/chatgpt/verify"), 500, {});
  assert.equal(own(env, CHATGPT).verifyResult.state, "error");
  assert.equal(env.calls.filter((c) => c.url.includes("/verify")).length, 1);
});

// ---- disconnect ----

test("ChatGPT: disconnect asks first, needs a disconnected answer, and tells notes.js", async () => {
  const env = setup();
  await loaded(env);
  dispatch(env, CHATGPT, "disconnect-confirm-toggled", { open: true });
  assert.equal(own(env, CHATGPT).confirming, true);
  assert.equal(own(env, CHATGPT).ui, "focus:disconnect-confirm");
  dispatch(env, CHATGPT, "disconnect-requested");
  await env.answer(env.is("DELETE", "/connection"), 200, { status: "connected" });
  assert.equal(own(env, CHATGPT).error.code, "DISCONNECT_NOT_CONFIRMED");
  assert.equal(own(env, CHATGPT).confirming, true);
  assert.deepEqual(env.events, []);
  dispatch(env, CHATGPT, "disconnect-requested");
  await env.answer(env.is("DELETE", "/connection"), 200, { status: "disconnected", remote_revocation_confirmed: true });
  const s = own(env, CHATGPT);
  assert.equal(s.info.status, "disconnected");
  assert.equal(s.confirming, false);
  assert.deepEqual(s.models, []);
  assert.equal(s.ui, "focus:sign-in");
  assert.equal(s.message.text.startsWith("Đã xóa thông tin"), true);
  assert.deepEqual(env.events, ["provider.choice-changed"]);
});

test("Google: disconnect confirms locally, then tells notes.js; the busy flag holds until then", async () => {
  const env = setup();
  await loaded(env);
  dispatch(env, ANTIGRAVITY, "disconnect-confirm-toggled", { open: true });
  assert.equal(own(env, ANTIGRAVITY).confirming, true);
  assert.equal(own(env, ANTIGRAVITY).ui, "focus:disconnect-confirm");
  dispatch(env, ANTIGRAVITY, "disconnect-requested");
  await env.answer(env.is("DELETE", "/api/providers/antigravity/connection"), 200, { status: "disconnected", remote_revocation_confirmed: false });
  const s = own(env, ANTIGRAVITY);
  assert.equal(s.info.status, "disconnected");
  assert.equal(s.pending.disconnect, false);
  assert.equal(s.ui, "focus:sign-in");
  assert.deepEqual(env.events, ["provider.choice-changed"]);
});

test("a cached disconnect status cannot restore a stale Antigravity owner pair", () => {
  const env = setup();
  const current = own(env, ANTIGRAVITY);
  const state = {
    ...env.state(),
    antigravity: {
      ...current,
      ownerModel: "new-model",
      ownerEffort: "medium",
      ownerKnown: true,
      savedModel: "new-model",
      savedEffort: "medium",
      pending: { ...current.pending, disconnect: true },
      info: {
        ...current.info,
        status: "connected",
        saved_model: "old-model",
        reasoning_effort: "high",
      },
    },
  };
  const next = reduce(state, {
    type: "provider/response",
    meta: { provider: "antigravity", op: "disconnect" },
    response: { body: { status: "disconnected" } },
  }).state.antigravity;
  assert.equal(next.ownerModel, "new-model");
  assert.equal(next.ownerEffort, "medium");
  assert.equal(next.info.saved_model, "new-model");
  assert.equal(next.info.reasoning_effort, "medium");
  assert.equal(next.info.status, "disconnected");
});

test("a failed disconnect keeps the connection and frees the button", async () => {
  for (const { d } of CASES) {
    const env = setup();
    await loaded(env);
    dispatch(env, d, "disconnect-confirm-toggled", { open: true });
    dispatch(env, d, "disconnect-requested");
    await env.fail(env.is("DELETE", "/connection"));
    assert.equal(own(env, d).pending.disconnect, false);
    assert.equal(own(env, d).info.status, "connected");
    assert.equal(own(env, d).error.code, "NETWORK_ERROR");
  }
});

// ---- ChatGPT login ----

const SESSION = { id: "s1", status: "pending", expires_at: SOON, authorization_url: "https://auth.openai.com/authorize?x=1" };

async function chatgptLogin(env, session = SESSION) {
  dispatch(env, CHATGPT, "login-requested");
  await env.answer(env.is("POST", "/api/providers/chatgpt/login-sessions"), 200, session);
}

test("ChatGPT: login reserves the window first, sends it to the URL and polls", async () => {
  const env = setup();
  dispatch(env, CHATGPT, "login-requested");
  assert.equal(env.opened.popup.opener, null);
  assert.equal(env.opened.popup.document.title, "Continue with ChatGPT");
  assert.equal(own(env, CHATGPT).signInDisabled, true);
  await env.answer(env.is("POST", "/login-sessions"), 200, SESSION);
  assert.deepEqual(env.opened.replaced, ["https://auth.openai.com/authorize?x=1"]);
  assert.deepEqual(env.live(), [500]);
  assert.deepEqual(env.written.at(-1), ["write", "asr.chatgpt.pendingLogin", JSON.stringify({ id: "s1", expiresAt: SOON })]);
  env.fire(500);
  await env.answer(env.is("GET", "/login-sessions/s1"), 200, { status: "pending" });
  assert.deepEqual(env.live(), [1000]);
  env.fire(1000);
  await env.answer(env.is("GET", "/login-sessions/s1"), 200, { status: "connected" });
  const s = own(env, CHATGPT);
  assert.equal(s.login, null);
  assert.equal(s.message.text, "Đã xác thực tài khoản ChatGPT.");
  assert.deepEqual(env.written.at(-1), ["remove", "asr.chatgpt.pendingLogin"]);
  assert.deepEqual(env.events, ["provider.choice-changed"]);
  assert.equal(env.pending(env.is("GET", "/api/providers")).length, 1); // the account reload
});

test("ChatGPT: a blocked window ends the login before any request", () => {
  const env = setup();
  env.opened.blocked = true;
  dispatch(env, CHATGPT, "login-requested");
  assert.equal(env.calls.length, 0);
  assert.equal(own(env, CHATGPT).error.code, "POPUP_BLOCKED");
  assert.equal(own(env, CHATGPT).signInDisabled, false);
});

test("ChatGPT: pasted callback is transient, session-bound and stale replies are ignored", async () => {
  const env = setup();
  const pasted = "http://127.0.0.1:8765/auth/chatgpt/callback?state=oauth-state&code=one-time-code&client_id=oaiapp_test-123456";
  await chatgptLogin(env);
  dispatch(env, CHATGPT, "login-callback-submitted", { value: pasted });
  const pending = env.pending(env.is("POST", "/login-sessions/s1/input"));
  assert.equal(pending.length, 1);
  assert.deepEqual(pending[0].body, { callback_url: pasted });
  assert.equal(own(env, CHATGPT).callbackPending, true);
  assert.equal(JSON.stringify(own(env, CHATGPT)).includes(pasted), false);
  await env.answer(env.is("POST", "/login-sessions/s1/input"), 400, { detail: { code: "invalid_callback_url" } });
  assert.equal(own(env, CHATGPT).login.id, "s1");
  assert.equal(own(env, CHATGPT).callbackPending, false);
  assert.equal(own(env, CHATGPT).error.code, "invalid_callback_url");
  assert.equal(own(env, CHATGPT).ui, "focus:callback-input");

  dispatch(env, CHATGPT, "login-callback-submitted", { value: pasted });
  const gen = own(env, CHATGPT).loginGen;
  dispatch(env, CHATGPT, "login-cancel-requested");
  await env.answer(env.is("POST", "/login-sessions/s1/input"), 200, { status: "connected" });
  assert.equal(own(env, CHATGPT).login.id, "s1");
  assert.equal(own(env, CHATGPT).loginGen, gen + 1);
  assert.equal(own(env, CHATGPT).callbackPending, false);
  await env.answer(env.is("DELETE", "/login-sessions/s1"), 200, { status: "cancelled" });
  assert.equal(own(env, CHATGPT).login, null);
});

test("ChatGPT: ordinary re-login is exposed separately from registration recreation", async () => {
  const env = setup();
  await loaded(env);
  const view = selectView(CHATGPT, own(env, CHATGPT));
  assert.equal(view.reloginHidden, false);
  assert.equal(view.registrationHidden, false);
  assert.equal(view.registrationLabel.text, "Tạo lại đăng ký và đăng nhập");
  const reconnectView = selectView(CHATGPT, {
    ...own(env, CHATGPT),
    info: { ...own(env, CHATGPT).info, status: "reconnect_required" },
  });
  assert.equal(reconnectView.signInHidden, false);
  assert.equal(reconnectView.reloginHidden, true);

  dispatch(env, CHATGPT, "login-requested");
  await env.answer(env.is("POST", "/api/providers/chatgpt/login-sessions"), 200, SESSION);
  assert.equal(own(env, CHATGPT).recreatingRegistration, false);
  assert.equal(own(env, CHATGPT).info.status, "connected");
  assert.equal(env.pending(env.is("POST", "/api/providers/chatgpt/registration/recreate")).length, 0);
  dispatch(env, CHATGPT, "login-cancel-requested");
  await env.answer(env.is("DELETE", "/login-sessions/s1"), 200, { status: "cancelled" });
  assert.equal(own(env, CHATGPT).info.status, "connected");
});

test("ChatGPT: explicit registration recreation uses its own endpoint and keeps normal login reuse", async () => {
  const env = setup();
  await loaded(env);
  dispatch(env, CHATGPT, "registration-recreate-confirm-toggled", { open: true });
  assert.equal(own(env, CHATGPT).recreateConfirming, true);
  dispatch(env, CHATGPT, "registration-recreate-requested", { displayName: "My ASR Studio" });
  const recreate = env.pending(env.is("POST", "/api/providers/chatgpt/registration/recreate"))[0];
  assert.deepEqual(recreate.body, { display_name: "My ASR Studio" });
  assert.equal(own(env, CHATGPT).pending.recreate, true);
  await env.answer(env.is("POST", "/api/providers/chatgpt/registration/recreate"), 201, SESSION);
  assert.equal(own(env, CHATGPT).recreatingRegistration, true);
  assert.equal(own(env, CHATGPT).info.status, "disconnected");
  assert.equal(own(env, CHATGPT).info.account, null);
  assert.match(own(env, CHATGPT).message.text, /ngắt kết nối ChatGPT hiện tại/);
  assert.match(own(env, CHATGPT).message.text, /Hãy kết nối lại để tiếp tục tạo Notes qua ChatGPT/);
  assert.match(own(env, CHATGPT).message.text, /Model và effort đã lưu sẽ được dùng lại/);
  assert.deepEqual(env.events, ["provider.choice-changed"]);
  env.fire(500);
  await env.answer(env.is("GET", "/login-sessions/s1"), 200, { status: "connected" });
  assert.match(own(env, CHATGPT).message.text, /tạo lại đăng ký ASR Studio và xác thực tài khoản ChatGPT/);
  assert.match(own(env, CHATGPT).message.text, /Model và effort đã lưu được giữ nguyên/);
  assert.deepEqual(env.events, ["provider.choice-changed", "provider.choice-changed"]);
});

test("ChatGPT: recreation failure leaves the confirmation available", async () => {
  const env = setup();
  await loaded(env);
  dispatch(env, CHATGPT, "registration-recreate-confirm-toggled", { open: true });
  dispatch(env, CHATGPT, "registration-recreate-requested", { displayName: "My ASR Studio" });
  await env.fail(env.is("POST", "/api/providers/chatgpt/registration/recreate"));
  const s = own(env, CHATGPT);
  assert.equal(s.info.status, "connected");
  assert.equal(s.pending.recreate, false);
  assert.equal(s.recreateConfirming, true);
  assert.equal(s.error.code, "NETWORK_ERROR");
});

test("ChatGPT: a second sign-in click while the first starts sends one request", async () => {
  const env = setup();
  dispatch(env, CHATGPT, "login-requested");
  dispatch(env, CHATGPT, "login-requested");
  assert.equal(env.pending(env.is("POST", "/login-sessions")).length, 1);
});

test("ChatGPT: an unsafe authorization URL or a bad session closes the window and frees the button", async () => {
  for (const session of [
    { ...SESSION, authorization_url: "https://evil.example/x" },
    { ...SESSION, authorization_url: "https://auth.openai.com/a?id_token_hint=z" },
    { ...SESSION, authorization_url: "nope" },
    { id: "s1", status: "failed" },
  ]) {
    const env = setup();
    await chatgptLogin(env, session);
    assert.equal(env.opened.popup.closed, true);
    assert.equal(own(env, CHATGPT).signInDisabled, false);
    assert.equal(own(env, CHATGPT).login, null);
    assert.ok(own(env, CHATGPT).error);
  }
  const env = setup();
  dispatch(env, CHATGPT, "login-requested");
  await env.fail(env.is("POST", "/login-sessions"));
  assert.equal(env.opened.popup.closed, true);
  assert.equal(own(env, CHATGPT).error.code, "NETWORK_ERROR");
});

test("ChatGPT: a window the user closed shows an error but the poll still runs", async () => {
  const env = setup();
  dispatch(env, CHATGPT, "login-requested");
  env.opened.popup.closed = true;
  await env.answer(env.is("POST", "/login-sessions"), 200, SESSION);
  assert.equal(own(env, CHATGPT).error.code, "POPUP_BLOCKED");
  assert.deepEqual(env.opened.replaced, []);
  assert.deepEqual(env.live(), [500]);
});

test("ChatGPT: a login that expires between the answer and the first poll ends as expired", async () => {
  const env = setup();
  await chatgptLogin(env, { ...SESSION, expires_at: LATER });
  env.clock.now = T0 + 120_000;
  env.fire(500);
  assert.equal(own(env, CHATGPT).message.text.startsWith("Phiên đăng nhập đã hết hạn"), true);
  assert.equal(own(env, CHATGPT).login, null);
  assert.equal(env.pending(env.is("GET", "/login-sessions/s1")).length, 0);

  const late = setup();
  late.clock.now = T0 + 120_000; // already past when the answer arrives
  dispatch(late, CHATGPT, "login-requested");
  await late.answer(late.is("POST", "/login-sessions"), 200, { ...SESSION, expires_at: LATER });
  assert.equal(late.opened.popup.closed, true);
  assert.deepEqual(late.opened.replaced, []);
  assert.equal(own(late, CHATGPT).login, null);
});

test("ChatGPT: a pending answer past expiry ends the login", async () => {
  const env = setup();
  await chatgptLogin(env, { ...SESSION, expires_at: LATER });
  env.fire(500);
  env.clock.now = T0 + 120_000;
  await env.answer(env.is("GET", "/login-sessions/s1"), 200, { status: "pending" });
  assert.equal(own(env, CHATGPT).login, null);
  assert.equal(own(env, CHATGPT).message.text.startsWith("Phiên đăng nhập đã hết hạn"), true);
});

test("ChatGPT: a poll error offers a retry; the retry polls again", async () => {
  const env = setup();
  await chatgptLogin(env);
  env.fire(500);
  await env.fail(env.is("GET", "/login-sessions/s1"));
  const s = own(env, CHATGPT);
  assert.equal(s.error.retryPoll, true);
  assert.equal(s.error.code, "NETWORK_ERROR");
  assert.deepEqual(env.live(), []); // no automatic retry
  dispatch(env, CHATGPT, "poll-retry-requested");
  assert.equal(own(env, CHATGPT).error, null);
  assert.deepEqual(env.live(), [0]);
  env.fire(0);
  await env.answer(env.is("GET", "/login-sessions/s1"), 200, { status: "mystery" });
  assert.equal(own(env, CHATGPT).error.code, "INVALID_LOGIN_STATUS");
});

test("ChatGPT: a missing poll session stays a manual retry error", async () => {
  const env = setup();
  await chatgptLogin(env);
  env.fire(500);
  await env.answer(env.is("GET", "/login-sessions/s1"), 404, {
    detail: { code: "login_session_not_found" },
  });
  const s = own(env, CHATGPT);
  assert.notEqual(s.login, null);
  assert.equal(s.error.retryPoll, true);
  assert.equal(s.error.code, "login_session_not_found");
  assert.deepEqual(env.live(), []);
});

test("ChatGPT: cancelling mid-way drops the poll in flight and ends the login", async () => {
  const env = setup();
  await chatgptLogin(env);
  env.fire(500);
  const gen = own(env, CHATGPT).loginGen;
  dispatch(env, CHATGPT, "login-cancel-requested");
  assert.equal(own(env, CHATGPT).loginGen, gen + 1);
  assert.equal(own(env, CHATGPT).cancelling, true);
  // The poll answer that left before the cancel is stale, at the reducer too.
  env.store.dispatch({ type: "provider/response", meta: { provider: "chatgpt", op: "poll", gen }, response: { body: { status: "connected" } }, now: T0 });
  assert.notEqual(own(env, CHATGPT).login, null);
  await env.answer(env.is("DELETE", "/login-sessions/s1"), 200, { status: "cancelled" });
  const s = own(env, CHATGPT);
  assert.equal(s.login, null);
  assert.equal(s.message.text, "Đã hủy đăng nhập ChatGPT.");
  assert.deepEqual(env.events, []);
  assert.deepEqual(env.written.at(-1), ["remove", "asr.chatgpt.pendingLogin"]);
});

test("a cancel answer from an older cancel is ignored, answer or error (both providers)", async () => {
  for (const { d } of CASES) {
    const env = setup();
    if (d === CHATGPT) await chatgptLogin(env);
    else await googleLogin(env);
    dispatch(env, d, "login-cancel-requested");
    const stale = { provider: d.id, op: "cancel", gen: own(env, d).loginGen - 1 };
    env.store.dispatch({ type: "provider/response", meta: stale, response: { body: { status: "cancelled" } } });
    env.store.dispatch({ type: "provider/request-failed", meta: stale, error: { message: "x", status: 500, body: {} } });
    assert.notEqual(own(env, d).login, null);
    assert.equal(own(env, d).error, null);
  }
});

test("ChatGPT: a cancel the server does not confirm keeps the login and polls again", async () => {
  const env = setup();
  await chatgptLogin(env);
  dispatch(env, CHATGPT, "login-cancel-requested");
  await env.answer(env.is("DELETE", "/login-sessions/s1"), 200, { status: "pending" });
  assert.equal(own(env, CHATGPT).error.code, "CANCEL_NOT_CONFIRMED");
  assert.equal(own(env, CHATGPT).cancelling, false);
  assert.notEqual(own(env, CHATGPT).login, null);
  assert.deepEqual(env.live(), [1000]);
});

test("ChatGPT: a failed login shows the server's error and the failure message", async () => {
  const env = setup();
  await chatgptLogin(env);
  env.fire(500);
  await env.answer(env.is("GET", "/login-sessions/s1"), 200, { status: "failed", error: { code: "access_denied", message: "Bị từ chối" } });
  const s = own(env, CHATGPT);
  assert.equal(s.error.code, "access_denied");
  assert.equal(s.error.text, "Bị từ chối");
  assert.equal(s.message.text, "Đăng nhập ChatGPT chưa hoàn tất.");
});

test("ChatGPT: a replaced login says so", async () => {
  const env = setup();
  await chatgptLogin(env, { ...SESSION, replaced_previous: true });
  assert.equal(own(env, CHATGPT).message.text.startsWith("Đã thay thế phiên đăng nhập"), true);
});

// ---- Google login ----

const CODE_SESSION = {
  id: "g1",
  status: "pending",
  expires_at: SOON,
  instructions: "Mở trang rồi dán mã.",
  authorization_url: "https://accounts.example.com/auth",
  input_prompt: "Mã xác nhận",
};

async function googleLogin(env, session = CODE_SESSION) {
  dispatch(env, ANTIGRAVITY, "login-requested");
  await env.answer(env.is("POST", "/api/providers/antigravity/login-sessions"), 200, session);
}

test("Google: login shows the link and the code input, polls at once and again every second", async () => {
  const env = setup();
  await googleLogin(env);
  const s = own(env, ANTIGRAVITY);
  assert.equal(s.loginLink, "https://accounts.example.com/auth");
  assert.equal(s.inputOpen, true);
  assert.equal(s.ui, "focus:input");
  assert.equal(s.loginCopy, "Mở trang rồi dán mã.");
  assert.equal(s.signInDisabled, false);
  await env.answer(env.is("GET", "/login-sessions/g1"), 200, { ...CODE_SESSION });
  assert.deepEqual(env.live(), [1000]);
  env.fire(1000);
  await env.answer(env.is("GET", "/login-sessions/g1"), 200, { status: "connected" });
  assert.equal(own(env, ANTIGRAVITY).login, null);
  assert.equal(own(env, ANTIGRAVITY).loginLink, null);
  assert.equal(own(env, ANTIGRAVITY).ui, "clear-input");
  assert.equal(own(env, ANTIGRAVITY).message.text, "Đã kết nối Google Antigravity qua AGY.");
  assert.deepEqual(env.events, ["provider.choice-changed"]);
});

test("Google: an unsafe or malformed link is an error and does not start polling", async () => {
  for (const url of ["http://example.com/x", "nope", "https://u:p@example.com/"]) {
    const env = setup();
    await googleLogin(env, { ...CODE_SESSION, authorization_url: url });
    assert.equal(own(env, ANTIGRAVITY).error.code, "INVALID_AUTHORIZATION_URL");
    assert.equal(env.pending(env.is("GET", "/login-sessions/g1")).length, 0);
    assert.equal(own(env, ANTIGRAVITY).signInDisabled, false);
  }
  const env = setup();
  await googleLogin(env, { ...CODE_SESSION, authorization_url: "http://127.0.0.1:1455/cb" });
  assert.equal(own(env, ANTIGRAVITY).loginLink, "http://127.0.0.1:1455/cb");
});

test("Google: submitting the code posts it trimmed, clears the field and applies the answer", async () => {
  const env = setup();
  await googleLogin(env);
  dispatch(env, ANTIGRAVITY, "login-input-submitted", { value: "   " });
  assert.equal(env.pending(env.is("POST", "/input")).length, 0);
  dispatch(env, ANTIGRAVITY, "login-input-submitted", { value: " code-1 " });
  const call = env.pending(env.is("POST", "/login-sessions/g1/input"))[0];
  assert.deepEqual(call.body, { value: "code-1" });
  assert.equal(JSON.stringify(own(env, ANTIGRAVITY)).includes("code-1"), false);
  await env.answer(env.is("POST", "/input"), 200, { id: "g1", status: "pending", expires_at: SOON });
  const s = own(env, ANTIGRAVITY);
  assert.equal(s.inputOpen, false);
  assert.equal(s.ui, "clear-input");
  dispatch(env, ANTIGRAVITY, "login-input-submitted", { value: "x" });
  await env.fail(env.is("POST", "/input"));
  assert.equal(own(env, ANTIGRAVITY).error.code, "NETWORK_ERROR");
  assert.equal(env.pending(env.is("POST", "/login-sessions/g1/input")).length, 0);
});

test("Google: status-only poll recovery expires missing sessions and reschedules other GET errors", async () => {
  const env = setup();
  await googleLogin(env);
  await env.answer(env.is("GET", "/login-sessions/g1"), 404, { detail: { code: "login_session_not_found" } });
  assert.equal(own(env, ANTIGRAVITY).login, null);
  assert.equal(own(env, ANTIGRAVITY).error.code, "provider_timeout");

  const flaky = setup();
  await googleLogin(flaky);
  await flaky.fail(flaky.is("GET", "/login-sessions/g1"));
  assert.notEqual(own(flaky, ANTIGRAVITY).login, null);
  assert.equal(own(flaky, ANTIGRAVITY).error.retryPoll, false);
  assert.deepEqual(flaky.live(), [2000]);
  flaky.fire(2000);
  assert.equal(flaky.pending(flaky.is("GET", "/login-sessions/g1")).length, 1);
});

test("Google: cancelling mid-way drops a poll answer that was already in flight", async () => {
  const env = setup();
  await googleLogin(env);
  const poll = env.pending(env.is("GET", "/login-sessions/g1"))[0];
  assert.ok(poll);
  dispatch(env, ANTIGRAVITY, "login-cancel-requested");
  // The runner drops the answer of the replaced poll; a stale action reaching the reducer is ignored too.
  env.store.dispatch({ type: "provider/response", meta: { provider: "antigravity", op: "poll", gen: 0 }, response: { body: { ...CODE_SESSION } }, now: T0 });
  assert.equal(own(env, ANTIGRAVITY).login.id, "g1");
  await env.answer(env.is("DELETE", "/login-sessions/g1"), 200, { status: "cancelled" });
  const s = own(env, ANTIGRAVITY);
  assert.equal(s.login, null);
  assert.equal(s.message.text, "Đã hủy đăng nhập Antigravity.");
  assert.equal(s.inputOpen, false);
  assert.equal(s.ui, "clear-input");
});

test("Google: cancelling a login the server forgot ends it; another cancel error resumes polling", async () => {
  const env = setup();
  await googleLogin(env);
  dispatch(env, ANTIGRAVITY, "login-cancel-requested");
  await env.answer(env.is("DELETE", "/login-sessions/g1"), 404, {});
  assert.equal(own(env, ANTIGRAVITY).login, null);

  const other = setup();
  await googleLogin(other);
  dispatch(other, ANTIGRAVITY, "login-cancel-requested");
  await other.answer(other.is("DELETE", "/login-sessions/g1"), 500, {});
  assert.notEqual(own(other, ANTIGRAVITY).login, null);
  assert.deepEqual(other.live(), [1000]);
});

test("Google: an expired or failed session shows the matching error", async () => {
  const expired = setup();
  await googleLogin(expired);
  await expired.answer(expired.is("GET", "/login-sessions/g1"), 200, { status: "expired" });
  assert.equal(own(expired, ANTIGRAVITY).error.code, "provider_timeout");
  assert.equal(own(expired, ANTIGRAVITY).ui, "clear-input");
  const failed = setup();
  await googleLogin(failed);
  await failed.answer(failed.is("GET", "/login-sessions/g1"), 200, { status: "failed", error: { code: "provider_quota" } });
  assert.equal(own(failed, ANTIGRAVITY).error.code, "provider_quota");
  assert.equal(own(failed, ANTIGRAVITY).ui, "clear-input");
});

test("Google: a new input prompt cannot replace a pending clear-input action", async () => {
  const env = setup();
  await googleLogin(env);
  dispatch(env, ANTIGRAVITY, "login-input-submitted", { value: "code-1" });
  await env.answer(env.is("POST", "/input"), 200, { ...CODE_SESSION, input_prompt: "Mã mới" });
  const s = own(env, ANTIGRAVITY);
  assert.equal(s.inputOpen, true);
  assert.equal(s.inputPrompt, "Mã mới");
  assert.equal(s.ui, "clear-input");
});

// ---- restore after reload ----

test("restore: a stored ChatGPT login is polled once; an expired one is finished by that poll", async () => {
  const env = setup();
  const raw = JSON.stringify({ id: "s9", expiresAt: SOON });
  env.store.dispatch({ type: "provider/boot-restored", provider: "chatgpt", raw, now: T0 });
  assert.equal(own(env, CHATGPT).login.id, "s9");
  assert.deepEqual(env.live(), [0]);
  env.fire(0);
  await env.answer(env.is("GET", "/login-sessions/s9"), 200, { status: "cancelled" });
  assert.equal(own(env, CHATGPT).login, null);

  const old = setup();
  old.store.dispatch({ type: "provider/boot-restored", provider: "chatgpt", raw: JSON.stringify({ id: "s9", expiresAt: LATER }), now: T0 });
  old.clock.now = T0 + 120_000;
  old.fire(0);
  assert.equal(own(old, CHATGPT).login, null);
  assert.equal(old.calls.length, 0);
  assert.equal(own(old, CHATGPT).message.text.startsWith("Phiên đăng nhập đã hết hạn"), true);
});

test("restore: a stored Google login polls at once; an expired one is dropped without a request", () => {
  const env = setup();
  env.store.dispatch({ type: "provider/boot-restored", provider: "antigravity", raw: JSON.stringify({ id: "g7", expiresAt: SOON }), now: T0 });
  assert.equal(own(env, ANTIGRAVITY).login.id, "g7");
  assert.equal(env.pending(env.is("GET", "/login-sessions/g7")).length, 1);

  const old = setup();
  old.store.dispatch({ type: "provider/boot-restored", provider: "antigravity", raw: JSON.stringify({ id: "g7", expiresAt: LATER }), now: T0 + 120_000 });
  assert.equal(own(old, ANTIGRAVITY).login, null);
  assert.equal(old.calls.length, 0);
  assert.deepEqual(old.written, [["remove", "asr.antigravity.pendingLogin"]]);
});

test("restore: nothing stored does nothing; broken JSON is removed; wrong shapes are ignored", () => {
  for (const { d } of CASES) {
    const env = setup();
    env.store.dispatch({ type: "provider/boot-restored", provider: d.id, raw: null, now: T0 });
    env.store.dispatch({ type: "provider/boot-restored", provider: d.id, raw: JSON.stringify({ id: 5 }), now: T0 });
    assert.deepEqual(env.written, []);
    assert.equal(own(env, d).login, null);
    env.store.dispatch({ type: "provider/boot-restored", provider: d.id, raw: "{oops", now: T0 });
    assert.deepEqual(env.written, [["remove", d.storageKey]]);
  }
});

test("restore for one provider leaves the other one alone", () => {
  const env = setup();
  env.store.dispatch({ type: "provider/boot-restored", provider: "chatgpt", raw: JSON.stringify({ id: "s9", expiresAt: SOON }), now: T0 });
  assert.equal(own(env, ANTIGRAVITY).login, null);
});

// ---- shared pieces ----

test("provider launchers select a direct settings page without a scroll effect", async () => {
  const env = setup();
  env.store.dispatch({ type: "provider/dialog-opened", launcher: "antigravity" });
  assert.deepEqual(env.state().launcher, { section: "antigravity" });
  assert.equal(own(env, CHATGPT).loading && own(env, ANTIGRAVITY).loading, true);
  await env.answer(env.is("GET", "/api/providers"), 200, LIST);
  await env.answer(env.is("GET", "/api/notes-preferences"), 200, PREFS);
  await env.answer(env.is("GET", "/api/providers/chatgpt/models"), 200, MODELS.chatgpt);
  assert.equal(own(env, ANTIGRAVITY).loading, true);
  await env.answer(env.is("GET", "/api/providers"), 200, LIST);
  await env.answer(env.is("GET", "/antigravity/models"), 200, MODELS.antigravity);
  assert.equal(own(env, CHATGPT).loading || own(env, ANTIGRAVITY).loading, false);
  env.store.dispatch({ type: "provider/dialog-opened", launcher: "chatgpt" });
  assert.deepEqual(env.state().launcher, { section: "openai" });
});

test("provider actions are namespaced and other features' actions leave the state alone", () => {
  const env = setup();
  const before = env.state();
  env.store.dispatch({ type: "shell/dialog-opened" });
  assert.equal(env.state(), before);
  env.store.dispatch({ type: "provider/save-requested", provider: "chatgpt" }); // nothing selected: ignored
  assert.equal(env.state().chatgpt, before.chatgpt);
  assert.equal(env.calls.length, 0);
});

test("the launcher selector names the provider, the state and the account", () => {
  const env = setup();
  assert.equal(selectLauncher(CHATGPT, own(env, CHATGPT)), null);
  env.store.dispatch({ type: "provider/header-requested" });
  const launcher = selectLauncher(CHATGPT, { launcher: { status: "connected", account: "a@b" } });
  assert.equal(launcher.status, "connected");
  assert.deepEqual(launcher.title, ["OpenAI", ": ", { text: "Đã kết nối" }]);
  assert.equal(launcher.ariaLabel.params.name, "OpenAI");
});

// ---- round 2: stale replies and network errors ----

test("a failed load that is no longer the latest changes nothing", async () => {
  const env = setup();
  env.store.dispatch({ type: "provider/dialog-opened", launcher: "chatgpt" });
  const [stale] = env.calls; // ChatGPT load 1
  env.store.dispatch({ type: "provider/dialog-opened", launcher: "chatgpt" });
  await env.fail((c) => c === stale);
  assert.equal(own(env, CHATGPT).error, null);
  assert.equal(own(env, CHATGPT).loading, true);
});

test("a status refresh after a failed load is dropped when a newer load started", async () => {
  const env = setup();
  env.store.dispatch({ type: "provider/dialog-opened", launcher: "chatgpt" });
  await env.answer(env.is("GET", "/api/providers"), 403, { detail: { code: "provider_auth_error" } }); // ChatGPT: needs a refresh
  const refresh = env.pending(env.is("GET", "/api/providers")).at(-1);
  env.store.dispatch({ type: "provider/dialog-opened", launcher: "chatgpt" });
  await env.answer((c) => c === refresh, 200, LIST_OUT);
  assert.equal(own(env, CHATGPT).error, null);
  assert.equal(own(env, CHATGPT).loading, true);
});

test("request errors: 401 and 5xx get their own text; a non-object 2xx reply is a connection error", async () => {
  for (const [status, text] of [[401, "Phiên truy cập"], [500, "Máy chủ chưa thể"]]) {
    const env = setup();
    env.store.dispatch({ type: "provider/dialog-opened", launcher: "chatgpt" });
    await env.answer(env.is("GET", "/api/providers"), status, {});
    assert.equal(own(env, CHATGPT).error.code, `HTTP_${status}`);
    assert.ok(own(env, CHATGPT).error.text.text.startsWith(text), String(status));
  }
  const env = setup();
  env.store.dispatch({ type: "provider/dialog-opened", launcher: "chatgpt" });
  await env.answer(env.is("GET", "/api/providers"), 200, null);
  assert.equal(own(env, CHATGPT).error.code, "CONNECTION_ERROR");
});

test("starting a load clears the last error; a failed verify frees the pending flag", async () => {
  const env = setup();
  await loaded(env);
  dispatch(env, CHATGPT, "verify-requested");
  assert.equal(own(env, CHATGPT).pending.verify, true);
  await env.answer(env.is("POST", "/api/providers/chatgpt/verify"), 500, {});
  assert.equal(own(env, CHATGPT).pending.verify, false);
  assert.ok(own(env, CHATGPT).error);
  env.store.dispatch({ type: "provider/dialog-opened", launcher: "chatgpt" });
  assert.equal(own(env, CHATGPT).error, null);
});

test("Google: 429 reads as quota and a 5xx as the server-error text", async () => {
  for (const [status, expected] of [[429, ANTIGRAVITY.errors.provider_quota], [500, ANTIGRAVITY.copy.serverError]]) {
    const env = setup();
    await loaded(env);
    dispatch(env, ANTIGRAVITY, "verify-requested");
    await env.answer(env.is("POST", "/api/providers/antigravity/verify"), status, {});
    assert.deepEqual(own(env, ANTIGRAVITY).error.text, expected, String(status));
  }
});

test("provider-busy mutation failures remain errors without replaying the verify request", async () => {
  const env = setup();
  await loaded(env);
  dispatch(env, CHATGPT, "verify-requested");
  await env.answer(env.is("POST", "/api/providers/chatgpt/verify"), 409, { detail: { code: "provider_busy" } });
  assert.equal(own(env, CHATGPT).error.code, "provider_busy");
  assert.equal(env.pending(env.is("POST", "/api/providers/chatgpt/verify")).length, 0);
  assert.equal(env.live().length, 0);
});

test("Google: a login-session answer that is not an object ends the start and frees the button", async () => {
  const env = setup();
  await googleLogin(env, null);
  const s = own(env, ANTIGRAVITY);
  assert.equal(s.error.code, "INVALID_LOGIN_SESSION");
  assert.equal(s.signInDisabled, false);
  assert.equal(s.login, null);
});

// ---- ASR models in Settings ----

const ASR = {
  asr_models: [
    { id: "auto", model_name: "whisper-large-v3", ready: true, reason: null, prepare_command: null },
    { id: "whisper-large-v3", model_name: "whisper-large-v3", ready: true, reason: null, prepare_command: null },
    { id: "pho-whisper-large", model_name: "pho", ready: false, reason: "not_prepared", prepare_command: "prepare pho" },
    { id: "qwen3-asr-1.7b", model_name: "qwen", ready: false, reason: "gpu_required", prepare_command: null },
    { id: "future-model", model_name: "x", ready: true, reason: null, prepare_command: null },
    { id: "future%2Fmodel", ready: true },
  ],
};
const asrCalls = (env) => env.calls.filter((c) => c.url === "/api/asr-models");

test("opening Settings lists safe catalog rows with readiness and server labels", async () => {
  const env = setup();
  env.store.dispatch({ type: "provider/dialog-opened", launcher: null });
  assert.equal(env.state().asr.status, "loading");
  await env.answer(env.is("GET", "/api/asr-models"), 200, ASR);
  const view = selectAsr(env.state().asr);
  assert.deepEqual(view.rows.map((row) => [row.id, row.state, row.isDefault]), [
    ["whisper-large-v3", "ready", true],
    ["pho-whisper-large", "not_prepared", false],
    ["qwen3-asr-1.7b", "gpu_required", false],
    ["future-model", "ready", false],
  ]);
  assert.deepEqual(view.rows.map((row) => row.command), ["", "prepare pho", "", ""]); // only an unprepared model has one
  assert.match(view.rows[2].guidance.text, /chỉ chạy trên GPU NVIDIA/);
  assert.deepEqual(view.defaultControl.options.map((item) => item.value), ["auto", "whisper-large-v3", "pho-whisper-large", "qwen3-asr-1.7b", "future-model"]);
  assert.equal(view.defaultControl.options.at(-1).label, "x");
  assert.equal(view.defaultControl.value, "auto");
});

test("a model catalog reply of an older read is dropped, and a failed read shows an error", async () => {
  const env = setup();
  env.store.dispatch({ type: "provider/dialog-opened", launcher: null });
  env.store.dispatch({ type: "provider/dialog-opened", launcher: null });
  assert.equal(asrCalls(env).length, 2);
  // A reply of the first read that still arrives (the id is what drops it) changes nothing.
  env.store.dispatch({ type: "provider/asr-loaded", meta: { id: 1 }, response: { body: ASR } });
  assert.equal(env.state().asr.status, "loading");
  env.store.dispatch({ type: "provider/asr-failed", meta: { id: 1 } });
  assert.equal(env.state().asr.status, "loading");
  asrCalls(env)[0].done = true; // the runner aborted the first request; only the second can answer
  await env.answer(env.is("GET", "/api/asr-models"), 500, {});
  assert.equal(env.state().asr.status, "error");
  assert.deepEqual(selectAsr(env.state().asr).rows, []);
});

test("Automation shares the initial ASR read, then re-entry fences the held catalog", () => {
  const opened = reduce(initialState, { type: "provider/dialog-opened", launcher: null });
  const firstVisit = reduce(opened.state, {
    type: "provider/settings-section-selected",
    section: "processing",
    previousSection: "devices",
  });
  assert.equal(firstVisit.state.asr.summaryStatus, "loading");
  assert.equal(firstVisit.effects.filter((effect) => effect.url === "/api/asr-models").length, 0);

  const left = reduce(firstVisit.state, {
    type: "provider/settings-section-selected",
    section: "devices",
    previousSection: "processing",
  });
  const reentered = reduce(left.state, {
    type: "provider/settings-section-selected",
    section: "processing",
    previousSection: "devices",
  });
  const refreshed = reentered.effects.find((effect) => effect.url === "/api/asr-models");
  assert.ok(refreshed);
  assert.equal(reentered.state.asr.request, opened.state.asr.request + 1);
  assert.equal(reentered.state.asr.summaryStatus, "loading");

  const stale = reduce(reentered.state, {
    type: "provider/asr-loaded",
    meta: { id: opened.state.asr.request },
    response: { body: { ...ASR, default_model: null } },
  });
  assert.equal(stale.state.asr, reentered.state.asr);

  const failed = reduce(reentered.state, { type: "provider/asr-failed", meta: refreshed.meta });
  assert.equal(failed.state.asr.summaryStatus, "error");
  assert.equal(failed.state.asr.status, "error");

  const settled = reduce(reentered.state, {
    type: "provider/asr-loaded",
    meta: refreshed.meta,
    response: { body: { ...ASR, default_model: "whisper-large-v3" } },
  });
  assert.equal(settled.state.asr.summaryStatus, null);
  assert.equal(settled.state.asr.defaultModel, "whisper-large-v3");
  assert.equal(selectAsr(settled.state.asr).defaultControl.value, "whisper-large-v3");
});

test("Automation re-entry does not overtake an ASR default save", () => {
  const state = {
    ...initialState,
    asr: {
      ...initialState.asr,
      open: true,
      status: "ready",
      request: 5,
      defaultPending: "whisper-large-v3",
      models: ASR.asr_models,
    },
  };
  const result = reduce(state, {
    type: "provider/settings-section-selected",
    section: "processing",
    previousSection: "devices",
  });
  assert.deepEqual(result.state.asr, { ...state.asr, summaryStatus: "loading" });
  assert.equal(result.effects.some((effect) => effect.url === "/api/asr-models"), false);
});

test("the copy button writes the command through the clipboard effect and the reducer owns the feedback", async () => {
  const env = setup();
  env.store.dispatch({ type: "provider/dialog-opened", launcher: null });
  await env.answer(env.is("GET", "/api/asr-models"), 200, ASR);
  env.store.dispatch({ type: "provider/asr-copy-requested", id: "pho-whisper-large" });
  await tick();
  assert.deepEqual(env.clipboard.written, ["prepare pho"]);
  assert.deepEqual(env.state().asr.copy, { id: "pho-whisper-large", how: "copied" });
  const rows = selectAsr(env.state().asr).rows;
  assert.deepEqual(rows.map((row) => row.copy?.text ?? null), [null, "Đã sao chép lệnh.", null, null]);
  // A model without a command, or an unknown id, copies nothing.
  env.store.dispatch({ type: "provider/asr-copy-requested", id: "qwen3-asr-1.7b" });
  env.store.dispatch({ type: "provider/asr-copy-requested", id: "nope" });
  await tick();
  assert.deepEqual(env.clipboard.written, ["prepare pho"]);
  // Opening Settings again clears the line.
  env.store.dispatch({ type: "provider/dialog-opened", launcher: null });
  assert.equal(env.state().asr.copy, null);
});

test("a refused clipboard selects the command and says to press Ctrl+C", async () => {
  const env = setup();
  env.store.dispatch({ type: "provider/dialog-opened", launcher: null });
  await env.answer(env.is("GET", "/api/asr-models"), 200, ASR);
  env.clipboard.refuse = true;
  env.store.dispatch({ type: "provider/asr-copy-requested", id: "pho-whisper-large" });
  await tick();
  assert.deepEqual(env.clipboard.written, []);
  assert.deepEqual(env.clipboard.selected, ["pho-whisper-large"]);
  assert.deepEqual(env.state().asr.copy, { id: "pho-whisper-large", how: "selected" });
  assert.match(selectAsr(env.state().asr).rows[1].copy.text, /Ctrl\+C/);
});

test("a copy result that arrives after Settings was reopened changes nothing", async () => {
  const env = setup();
  env.store.dispatch({ type: "provider/dialog-opened", launcher: null });
  await env.answer(env.is("GET", "/api/asr-models"), 200, ASR);
  env.store.dispatch({ type: "provider/dialog-opened", launcher: null });
  env.store.dispatch({ type: "provider/asr-copy-succeeded", meta: { id: "pho-whisper-large", request: 1 } });
  env.store.dispatch({ type: "provider/asr-copy-failed", meta: { id: "pho-whisper-large", request: 1 } });
  assert.equal(env.state().asr.copy, null);
  assert.deepEqual(env.clipboard.selected, []);
});

test("a catalog reply with no usable model says so instead of showing a blank section", async () => {
  for (const body of [[], [null, 5, { id: "../unsafe" }], [{ id: "auto", model_name: "x", ready: true }]]) {
    const env = setup();
    env.store.dispatch({ type: "provider/dialog-opened", launcher: null });
    await env.answer(env.is("GET", "/api/asr-models"), 200, { asr_models: body });
    assert.equal(env.state().asr.status, "empty");
    const view = selectAsr(env.state().asr);
    assert.deepEqual(view.rows, []);
    assert.match(view.text.text, /không trả về model nào/);
  }
});

test("without a worker every model reports that it cannot be checked", async () => {
  const env = setup();
  env.store.dispatch({ type: "provider/dialog-opened", launcher: null });
  const down = { asr_models: ["auto", "whisper-large-v3", "pho-whisper-large", "qwen3-asr-1.7b"].map((id) => ({ id, model_name: null, ready: false, reason: "worker_unavailable", prepare_command: null })) };
  await env.answer(env.is("GET", "/api/asr-models"), 200, down);
  const view = selectAsr(env.state().asr);
  assert.deepEqual(view.rows.map((row) => row.state), ["worker_unavailable", "worker_unavailable", "worker_unavailable"]);
  assert.equal(view.rows.some((row) => row.isDefault), false);
});

// ---- installing an ASR model from Settings ----

const PHO = "pho-whisper-large";
const GB = 10 ** 9;
const model = (id, extra = {}) => ({ id, model_name: id, ready: false, reason: "not_prepared", prepare_command: `prepare ${id}`, required_bytes: 9 * GB, free_bytes: 100 * GB, install: { state: "idle" }, ...extra });
const catalog = ({ pho = {}, qwen = {}, installer = { available: true, models_writable: true } } = {}) => ({
  asr_models: [
    { id: "auto", model_name: "whisper-large-v3", ready: true, reason: null, prepare_command: null },
    { ...model("whisper-large-v3"), ready: true, reason: null, prepare_command: null, install: { state: "idle" } },
    model(PHO, pho),
    model("qwen3-asr-1.7b", { reason: "gpu_required", prepare_command: null, ...qwen }),
  ],
  installer,
});
const phoRow = (env) => selectAsr(env.state().asr).rows.find((row) => row.id === PHO);
const catalogCalls = (env) => env.calls.filter((c) => c.method === "GET" && c.url === "/api/asr-models");

async function openedWith(body) {
  const env = setup();
  env.store.dispatch({ type: "provider/dialog-opened", launcher: null });
  await env.answer(env.is("GET", "/api/asr-models"), 200, body);
  return env;
}

test("with an installer an unprepared model offers Cài đặt model with the space it needs, and no command", async () => {
  const env = await openedWith(catalog());
  const row = phoRow(env);
  assert.equal(row.command, "");
  assert.equal(row.install.kind, "offer");
  assert.deepEqual(row.install.spaceLine, { text: "Cần {required} trống, còn {free}.", params: { required: { fmt: "bytes", value: 9 * GB }, free: { fmt: "bytes", value: 100 * GB } } });
  assert.equal(row.install.blocked, false);
  // A model that cannot run here gets no button, and a prepared one has no install block.
  const rows = selectAsr(env.state().asr).rows;
  assert.deepEqual(rows.map((r) => r.install?.kind ?? null), [null, "offer", null]);
});

test("without a usable installer the copy command stays, as it always was", async () => {
  for (const installer of [{ available: false, models_writable: false }, { available: true, models_writable: false }, undefined]) {
    const env = await openedWith({ ...catalog(), installer });
    const row = phoRow(env);
    assert.equal(row.install, null);
    assert.equal(row.command, `prepare ${PHO}`);
  }
});

test("less free space than the model needs blocks the button and says how much is missing", async () => {
  const env = await openedWith(catalog({ pho: { free_bytes: 2 * GB } }));
  const { install } = phoRow(env);
  assert.equal(install.blocked, true);
  assert.deepEqual(install.blockedMessage.params, { required: { fmt: "bytes", value: 9 * GB }, free: { fmt: "bytes", value: 2 * GB } });
  const unknown = await openedWith(catalog({ pho: { free_bytes: null } }));
  assert.equal(phoRow(unknown).install.blocked, false);
  assert.equal(phoRow(unknown).install.spaceLine.text, "Cần {required} trống.");
});

test("Cài đặt model posts once, distinguishes sending from queued, and follows the job until ready", async () => {
  const env = await openedWith(catalog());
  env.store.dispatch({ type: "provider/asr-install-requested", id: PHO });
  assert.equal(phoRow(env).state, "installing");
  assert.equal(phoRow(env).install.phase.text, "Đang gửi yêu cầu cài đặt…");
  assert.equal(env.pending(env.is("POST", `/api/asr-models/${PHO}/install`)).length, 1);
  await env.answer(env.is("POST", `/api/asr-models/${PHO}/install`), 202, { install: { state: "queued" } });
  assert.equal(phoRow(env).install.phase.text, "Đang chờ cài đặt…");
  assert.deepEqual(env.live(), [1000]); // reading again while the job is active

  env.fire(1000);
  await env.answer(env.is("GET", "/api/asr-models"), 200, catalog({ pho: { install: { state: "running", phase: "downloading", bytes_done: 3 * GB, bytes_total: 6 * GB } } }));
  let row = phoRow(env);
  assert.equal(row.install.phase.text, "Đang tải model…");
  assert.equal(row.progress.ratio, 0.5);
  assert.deepEqual(row.progress.detail.params, { done: { fmt: "bytes", value: 3 * GB }, total: { fmt: "bytes", value: 6 * GB } });
  assert.deepEqual(env.live(), [1000]);

  env.fire(1000);
  await env.answer(env.is("GET", "/api/asr-models"), 200, catalog({ pho: { install: { state: "running", phase: "converting", bytes_done: 6 * GB, bytes_total: 6 * GB } } }));
  row = phoRow(env);
  assert.match(row.install.phase.text, /chuyển đổi/);
  assert.equal(row.progress.ratio, null); // an unknown share is not drawn as a number

  env.fire(1000);
  await env.answer(env.is("GET", "/api/asr-models"), 200, catalog({ pho: { ready: true, reason: null, prepare_command: null, install: { state: "idle" } } }));
  row = phoRow(env);
  assert.deepEqual([row.state, row.status.text, row.install, row.command], ["ready", "Sẵn sàng", null, ""]);
  assert.deepEqual(env.live(), []); // nothing left to wait for: polling stops by itself
});

test("install and cancel encode safe catalog IDs and reject unsafe segments before requests", async () => {
  const id = "future+v2";
  const unsafe = "future%2Fv2";
  const body = catalog();
  body.asr_models.push(model(id), model(unsafe));
  const env = await openedWith(body);
  env.store.dispatch({ type: "provider/asr-install-requested", id });
  const url = "/api/asr-models/future%2Bv2/install";
  await env.answer(env.is("POST", url), 202, { install: { state: "queued" } });
  env.store.dispatch({ type: "provider/asr-cancel-requested", id });
  assert.equal(env.pending(env.is("DELETE", url)).length, 1);

  const state = env.store.getState();
  const forged = { ...state, asr: { ...state.asr, models: [...state.asr.models, model(unsafe)] } };
  for (const type of ["provider/asr-install-requested", "provider/asr-cancel-requested"]) {
    assert.deepEqual(reduce(forged, { type, id: unsafe }).effects, []);
  }
});

test("a double click makes one request on screen and Hủy asks to stop the job", async () => {
  const env = await openedWith(catalog());
  env.store.dispatch({ type: "provider/asr-install-requested", id: PHO });
  env.store.dispatch({ type: "provider/asr-install-requested", id: PHO });
  assert.equal(env.pending(env.is("POST", "/install")).length, 1); // the second click asked for nothing
  await env.answer(env.is("POST", "/install"), 202, { install: { state: "running", phase: "downloading", bytes_done: 0, bytes_total: 6 * GB } });
  env.store.dispatch({ type: "provider/asr-cancel-requested", id: PHO });
  assert.equal(phoRow(env).install.cancelDisabled, true);
  assert.equal(phoRow(env).install.phase.text, "Đang hủy…");
  await env.answer(env.is("DELETE", `/api/asr-models/${PHO}/install`), 202, { install: { state: "cancelling" } });
  env.fire(1000);
  await env.answer(env.is("GET", "/api/asr-models"), 200, catalog());
  assert.equal(phoRow(env).install.kind, "offer"); // the partial download is gone and it can be started again
  assert.deepEqual(env.live(), []);
});

test("Hủy waits until the server has the job, so a job cannot start after it looked cancelled", async () => {
  const env = await openedWith(catalog());
  env.store.dispatch({ type: "provider/asr-install-requested", id: PHO });
  assert.equal(phoRow(env).install.cancelDisabled, true);
  env.store.dispatch({ type: "provider/asr-cancel-requested", id: PHO });
  assert.equal(env.pending(env.is("DELETE", "/install")).length, 0);
  assert.equal(env.pending(env.is("POST", "/install")).length, 1); // the create is still on its way
  await env.answer(env.is("POST", "/install"), 202, { install: { state: "queued" } });
  assert.equal(phoRow(env).install.cancelDisabled, false);
  assert.deepEqual(env.live(), [1000]); // the job is known: its progress is being read
  env.store.dispatch({ type: "provider/asr-cancel-requested", id: PHO });
  env.store.dispatch({ type: "provider/asr-cancel-requested", id: PHO });
  assert.equal(env.pending(env.is("DELETE", "/install")).length, 1);
});

test("a late reply to a create cannot undo the cancel that came after it", async () => {
  const env = await openedWith(catalog());
  env.store.dispatch({ type: "provider/asr-install-requested", id: PHO });
  const create = env.pending(env.is("POST", "/install"))[0];
  // The dialog reopens, reads the job the server already has, and the user cancels it.
  env.store.dispatch({ type: "provider/dialog-opened", launcher: null });
  await env.answer(env.is("GET", "/api/asr-models"), 200, catalog({ pho: { install: { state: "running", phase: "downloading", bytes_done: 1, bytes_total: 2 } } }));
  env.store.dispatch({ type: "provider/asr-cancel-requested", id: PHO });
  assert.equal(phoRow(env).install.phase.text, "Đang hủy…");
  env.store.dispatch({ type: "provider/asr-install-sent", response: { status: 202, body: { install: { state: "queued" } } }, meta: { id: PHO, mutation: 1 } });
  assert.ok(create);
  assert.equal(phoRow(env).install.phase.text, "Đang hủy…");
  env.store.dispatch({ type: "provider/asr-install-refused", error: { body: { detail: { code: "gpu_required" } } }, meta: { id: PHO, mutation: 1 } });
  assert.equal(phoRow(env).install.refusal, null);
});

test("a reply of a catalog read made before the click cannot undo the click", async () => {
  const env = await openedWith(catalog({ pho: { install: { state: "idle" } } }));
  env.store.dispatch({ type: "provider/asr-poll" });
  const staleId = env.state().asr.request; // the read made before the click
  env.store.dispatch({ type: "provider/asr-install-requested", id: PHO });
  // The runner aborts that read; if its answer still arrives, the id drops it.
  env.store.dispatch({ type: "provider/asr-loaded", meta: { id: staleId }, response: { body: catalog() } });
  assert.equal(phoRow(env).install.kind, "progress");
});

test("a failed install says what went wrong in plain words and offers Thử lại", async () => {
  const messages = {
    network: /Mất kết nối/,
    disk_full: /Ổ đĩa đầy/,
    integrity: /không hợp lệ/,
    target_not_empty: /đã có file khác/,
    models_not_writable: /không ghi được/,
    interrupted: /gián đoạn/,
    insufficient_disk: /Không đủ dung lượng: cần \{required\}, còn \{free\}/,
    unheard_of: /gián đoạn/,
  };
  for (const [error, pattern] of Object.entries(messages)) {
    const failed = { state: "failed", error, required_bytes: 9 * GB, free_bytes: 1 * GB };
    const env = await openedWith(catalog({ pho: { install: failed } }));
    const { install } = phoRow(env);
    assert.equal(install.kind, "failed");
    assert.match(install.message.text, pattern);
    assert.deepEqual(env.live(), []); // a failure is final: no polling
  }
  // Thử lại is the same request as the first one.
  const env = await openedWith(catalog({ pho: { install: { state: "failed", error: "network" } } }));
  env.store.dispatch({ type: "provider/asr-install-requested", id: PHO });
  assert.equal(env.pending(env.is("POST", "/install")).length, 1);
  assert.equal(phoRow(env).install.kind, "progress");
});

test("a refused install shows why, then reads the catalog again for the truth", async () => {
  const env = await openedWith(catalog());
  env.store.dispatch({ type: "provider/asr-install-requested", id: PHO });
  await env.answer(env.is("POST", "/install"), 409, { detail: { code: "model_ready" } });
  assert.match(catalogCalls(env).at(-1).url, /asr-models/);
  await env.answer(env.is("GET", "/api/asr-models"), 200, catalog({ pho: { ready: true, reason: null, prepare_command: null } }));
  assert.equal(phoRow(env).state, "ready");

  const down = await openedWith(catalog());
  down.store.dispatch({ type: "provider/asr-install-requested", id: PHO });
  await down.fail(down.is("POST", "/install"));
  await down.answer(down.is("GET", "/api/asr-models"), 200, catalog());
  assert.match(phoRow(down).install.refusal.text, /Không gửi được yêu cầu/);
  const withNotice = selectAsr(down.state().asr).rows.find((row) => row.id === PHO);
  assert.equal(withNotice.install.kind, "offer");
});

test("a definitive refusal clears sending, keeps the prepare command through a failed refresh, and reconciles", async () => {
  const env = await openedWith(catalog());
  env.store.dispatch({ type: "provider/asr-install-requested", id: PHO });
  const mutation = env.state().asr.latest[PHO];
  env.store.dispatch({
    type: "provider/asr-install-refused",
    error: { status: 409, body: { detail: { code: "models_not_writable" } } },
    meta: { id: PHO, method: "POST", mutation },
  });
  assert.equal(phoRow(env).install, null);
  assert.equal(phoRow(env).command, "prepare pho-whisper-large");
  assert.match(phoRow(env).guidance.text, /không ghi được/);
  await env.fail(env.is("GET", "/api/asr-models"));
  assert.equal(phoRow(env).install, null);
  assert.equal(phoRow(env).command, "prepare pho-whisper-large");
  env.store.dispatch({ type: "provider/asr-poll" });
  await env.answer(env.is("GET", "/api/asr-models"), 200, catalog({ pho: { install: { state: "idle" } } }));
  assert.equal(phoRow(env).install.kind, "offer");
  assert.equal(phoRow(env).command, "");
});

test("other definitive refusals clear sending without offering a stale install action", async () => {
  for (const code of ["gpu_required", "worker_unavailable", "model_ready", "unknown_model"]) {
    const env = await openedWith(catalog());
    env.store.dispatch({ type: "provider/asr-install-requested", id: PHO });
    const mutation = env.state().asr.latest[PHO];
    env.store.dispatch({ type: "provider/asr-install-refused", error: { status: 409, body: { detail: { code } } }, meta: { id: PHO, method: "POST", mutation } });
    assert.equal(phoRow(env).install, null, code);
    assert.equal(phoRow(env).command, "", code);
  }
});

test("an uncertain install transport keeps sending until catalog truth replaces it", async () => {
  const env = await openedWith(catalog());
  env.store.dispatch({ type: "provider/asr-install-requested", id: PHO });
  const mutation = env.state().asr.latest[PHO];
  env.store.dispatch({ type: "provider/asr-install-refused", error: { status: 503 }, meta: { id: PHO, method: "POST", mutation } });
  assert.equal(phoRow(env).install.phase.text, "Đang gửi yêu cầu cài đặt…");
  await env.fail(env.is("GET", "/api/asr-models"));
  assert.equal(phoRow(env).install.phase.text, "Đang gửi yêu cầu cài đặt…");
  env.fire(1000);
  await env.answer(env.is("GET", "/api/asr-models"), 200, catalog({ pho: { install: { state: "running", phase: "downloading", bytes_done: 1, bytes_total: 2 } } }));
  assert.equal(phoRow(env).install.phase.text, "Đang tải model…");
  assert.equal(phoRow(env).install.cancelDisabled, false);
});

test("polling reads only while Settings is open, and closing it stops the timer", async () => {
  const env = await openedWith(catalog({ pho: { install: { state: "running", phase: "downloading", bytes_done: 1, bytes_total: 2 } } }));
  assert.deepEqual(env.live(), [1000]);
  env.store.dispatch({ type: "provider/dialog-closed" });
  assert.deepEqual(env.live(), []);
  // A poll that was already due does nothing once the dialog is closed.
  const before = catalogCalls(env).length;
  env.store.dispatch({ type: "provider/asr-poll" });
  assert.equal(catalogCalls(env).length, before);
  // Opening again reads again, and resumes polling while the job is still going.
  env.store.dispatch({ type: "provider/dialog-opened", launcher: null });
  await env.answer(env.is("GET", "/api/asr-models"), 200, catalog({ pho: { install: { state: "running", phase: "downloading", bytes_done: 1, bytes_total: 2 } } }));
  assert.deepEqual(env.live(), [1000]);
});

test("an idle catalog does not poll, and a failed poll keeps the rows on screen", async () => {
  const env = await openedWith(catalog());
  assert.deepEqual(env.live(), []);
  const busy = await openedWith(catalog({ pho: { install: { state: "running", phase: "downloading", bytes_done: 1, bytes_total: 2 } } }));
  busy.fire(1000);
  await busy.fail(busy.is("GET", "/api/asr-models"));
  assert.equal(busy.state().asr.status, "ready");
  assert.equal(phoRow(busy).install.kind, "progress");
  assert.deepEqual(busy.live(), [1000]); // and it tries again
});

test("a job found running when Settings opens is shown at once, and stays shown if the installer stops", async () => {
  const running = { state: "running", phase: "verifying", bytes_done: 6 * GB, bytes_total: 6 * GB };
  const env = await openedWith(catalog({ pho: { install: running } }));
  assert.match(phoRow(env).install.phase.text, /kiểm tra file/);
  assert.equal(phoRow(env).state, "installing");
  const stopped = await openedWith(catalog({ pho: { install: running }, installer: { available: false, models_writable: false } }));
  assert.equal(phoRow(stopped).install, null); // no installer: back to the command, not a bar that never moves
  assert.equal(phoRow(stopped).command, `prepare ${PHO}`);
  assert.deepEqual(stopped.live(), []); // and nothing keeps reading for a service that is gone
});

// ---- the default model in Settings ----

test("a model that cannot run here cannot be chosen as the default", () => {
  const state = { ...initialState.asr, status: "ready", models: ASR.asr_models.slice(0, 5), installer: { available: true, models_writable: true }, hardwareModel: "whisper-large-v3" };
  const control = selectAsr(state).defaultControl;
  assert.deepEqual(control.options.filter((o) => o.disabled).map((o) => o.value), ["pho-whisper-large", "qwen3-asr-1.7b"]);
  assert.equal(control.options.find((o) => o.value === "whisper-large-v3").disabled, false);
  assert.equal(control.disabled, false);
});

test("manual badges use the server ID; hardware Auto requires an unambiguous server name", async () => {
  const id = "future+v2";
  const future = model(id, { label: "Future v2", model_name: "shared", ready: true });
  const other = model("future-base", { model_name: "shared", ready: true });
  const auto = { id: "auto", model_name: "shared", chosen: true, ready: true };
  const body = { asr_models: [auto, other, future], hardware_model: "shared", default_model: id };
  const env = await openedWith(body);
  const badges = (asr) => selectAsr(asr).rows.filter((row) => row.isDefault).map((row) => row.id);
  assert.deepEqual(badges(env.state().asr), [id]);
  assert.deepEqual(selectAsr(env.state().asr).defaultControl.text.params, { model: "Future v2" });
  assert.deepEqual(badges((await openedWith({ ...body, default_model: null })).state().asr), []);

  const hardware = { asr_models: [{ ...auto, model_name: "unknown", chosen: false }, future], hardware_model: "shared" };
  assert.deepEqual(badges((await openedWith(hardware)).state().asr), [id]);
  const absent = { asr_models: [auto, future], hardware_model: "/private/shared" };
  const unknown = selectAsr((await openedWith(absent)).state().asr);
  assert.equal(unknown.rows.some((row) => row.isDefault), false);
  assert.equal(unknown.defaultControl.options[0].label.text, "Tự động theo phần cứng");
  const padded = selectAsr((await openedWith({ asr_models: [auto, future], hardware_model: "shared " })).state().asr);
  assert.equal(padded.rows.some((row) => row.isDefault), false);
  assert.deepEqual(padded.defaultControl.options[0].label.params, { model: "shared" });
  const exactUnsafe = selectAsr((await openedWith({
    asr_models: [{ ...auto, model_name: "fixture@weights" }, { ...future, model_name: "fixture@weights" }],
    hardware_model: "fixture@weights",
  })).state().asr);
  assert.deepEqual(exactUnsafe.rows.filter((row) => row.isDefault).map((row) => row.id), [id]);
  assert.equal(exactUnsafe.defaultControl.options[0].label.text, "Tự động theo phần cứng");
});

test("default actions require a safe ready catalog ID and an acknowledged badge follows the response", async () => {
  const env = await openedWith({ ...ASR, default_model: "whisper-large-v3" });
  for (const value of ["../future", "future%2Fmodel", "absent-model", "pho-whisper-large", null]) {
    env.store.dispatch({ type: "provider/asr-default-chosen", value });
  }
  assert.equal(env.pending(env.is("PUT", "/api/asr-models/default")).length, 0);
  const state = env.store.getState();
  const forged = { ...state, asr: { ...state.asr, models: [...state.asr.models, model("../future", { ready: true })] } };
  assert.deepEqual(reduce(forged, { type: "provider/asr-default-chosen", value: "../future" }).effects, []);
  env.store.dispatch({ type: "provider/asr-default-chosen", value: "future-model" });
  assert.equal(selectAsr(env.state().asr).defaultControl.value, "future-model");
  assert.equal(selectAsr(env.state().asr).rows.find((row) => row.isDefault).id, "whisper-large-v3");
  await env.answer(env.is("PUT", "/api/asr-models/default"), 200, { default_model: "whisper-large-v3" });
  assert.equal(selectAsr(env.state().asr).rows.find((row) => row.isDefault).id, "whisper-large-v3");
  env.store.dispatch({ type: "provider/asr-default-chosen", value: "future-model" });
  await env.answer(env.is("PUT", "/api/asr-models/default"), 200, { default_model: "future-model" });
  assert.equal(selectAsr(env.state().asr).rows.find((row) => row.isDefault).id, "future-model");
});

test("a chosen default that stopped working says so instead of looking fine", () => {
  const models = [{ id: "auto", model_name: "pho", ready: false, reason: "not_prepared", chosen: true }, ...ASR.asr_models.slice(1, 3)];
  const state = { ...initialState.asr, status: "ready", models, defaultModel: "pho-whisper-large", installer: { available: true, models_writable: true } };
  const control = selectAsr(state).defaultControl;
  assert.equal(control.broken, true);
  assert.equal(control.value, "pho-whisper-large");
  assert.deepEqual(control.text.params, { model: "PhoWhisper-large" });
});

test("choosing sends the id, and the hardware choice sends null", () => {
  for (const [value, sent] of [["whisper-large-v3", "whisper-large-v3"], ["auto", null]]) {
    const { state: next, effects } = reduce({ ...initialState, asr: { ...initialState.asr, status: "ready", models: ASR.asr_models } }, { type: "provider/asr-default-chosen", value });
    const put = effects.find((e) => e.url === "/api/asr-models/default");
    assert.equal(put.init.method, "PUT");
    assert.deepEqual(JSON.parse(put.init.body), { asr_model: sent });
    assert.equal(next.asr.defaultPending, sent);
  }
});

test("a refused choice goes back to what the server has and says why; a read in flight cannot undo a click", () => {
  const base = { ...initialState, asr: { ...initialState.asr, status: "ready", models: ASR.asr_models, defaultModel: "whisper-large-v3", request: 5 } };
  const { state: chosen } = reduce(base, { type: "provider/asr-default-chosen", value: "auto" });
  assert.equal(chosen.asr.request, 6);
  const { state: stale } = reduce(chosen, { type: "provider/asr-loaded", meta: { id: 5 }, response: { body: { ...ASR, default_model: "whisper-large-v3" } } });
  assert.equal(stale.asr.defaultPending, null);
  // A read after the click may still answer the old value; the refusal must fall back to the server's own.
  const { state: polled } = reduce(chosen, { type: "provider/asr-loaded", meta: { id: 6 }, response: { body: { ...ASR, default_model: "whisper-large-v3" } } });
  assert.equal(selectAsr(polled.asr).defaultControl.value, "auto");
  const { state: backed } = reduce(polled, { type: "provider/asr-default-refused", meta: { mutation: polled.asr.defaultMutation }, error: { body: { detail: { code: "not_prepared" } } } });
  assert.equal(backed.asr.defaultModel, "whisper-large-v3");
  const { state: refused } = reduce(chosen, { type: "provider/asr-default-refused", meta: { mutation: chosen.asr.defaultMutation }, error: { body: { detail: { code: "not_prepared" } } } });
  assert.equal(refused.asr.defaultModel, "whisper-large-v3");
  assert.equal(refused.asr.defaultRefusal, "not_prepared");
  const { state: newer } = reduce(chosen, { type: "provider/asr-default-chosen", value: "whisper-large-v3" });
  const { state: late } = reduce(newer, { type: "provider/asr-default-saved", meta: { mutation: chosen.asr.defaultMutation } });
  assert.equal(late.asr.defaultPending, "whisper-large-v3");
});

test("the page behind Settings hears of a saved default and of Settings closing, not of a refusal", () => {
  const named = (result) => result.effects.filter((e) => e.name === "asr.settings-changed").length;
  const base = { ...initialState, asr: { ...initialState.asr, status: "ready", models: ASR.asr_models, open: true } };
  assert.equal(named(reduce(base, { type: "provider/dialog-closed" })), 1);
  const { state: chosen } = reduce(base, { type: "provider/asr-default-chosen", value: "whisper-large-v3" });
  const meta = { mutation: chosen.asr.defaultMutation };
  assert.equal(named(reduce(chosen, { type: "provider/asr-default-saved", meta })), 1);
  assert.equal(named(reduce(chosen, { type: "provider/asr-default-refused", meta, error: { body: { detail: { code: "not_prepared" } } } })), 0);
});

test("ChatGPT: failed cancel releases callback submission and rejects stale replies", () => {
  let state = { ...initialState, chatgpt: { ...initialState.chatgpt, login: { id: "s1", expiresAt: SOON }, loginGen: 1 } };
  const send = (type, extra = {}) => reduce(state, { type: `provider/${type}`, provider: "chatgpt", ...extra });
  const first = send("login-callback-submitted", { value: "http://127.0.0.1:8765/auth/chatgpt/callback?code=fake&state=fake" });
  state = first.state;
  const stale = first.effects.find((effect) => effect.meta?.op === "callback").meta;
  const cancel = send("login-cancel-requested");
  state = cancel.state;
  assert.equal(state.chatgpt.callbackPending, false);
  assert.ok(cancel.effects.some((effect) => effect.type === "cancel" && effect.key === "chatgpt/callback"));
  assert.equal(send("login-callback-submitted", { value: "corrected" }).effects.length, 0);
  state = send("request-failed", { meta: { provider: "chatgpt", op: "cancel", gen: state.chatgpt.loginGen }, error: { status: 500, body: {} } }).state;
  state = send("request-failed", { meta: stale, error: { status: 400, body: {} } }).state;
  state = send("response", { meta: { provider: "chatgpt", op: "poll", gen: state.chatgpt.loginGen }, response: { body: { status: "pending" } } }).state;
  assert.equal(state.chatgpt.callbackPending, false);
  const retry = send("login-callback-submitted", { value: "corrected" });
  assert.equal(retry.effects.filter((effect) => effect.meta?.op === "callback").length, 1);
  assert.equal(retry.state.chatgpt.callbackPending, true);
});

test("ChatGPT: closing Settings clears an unsubmitted callback without cancelling sign-in", () => {
  const state = { ...initialState, chatgpt: { ...initialState.chatgpt, login: { id: "s1", expiresAt: SOON } } };
  const closed = reduce(state, { type: "provider/dialog-closed" });
  assert.equal(closed.state.chatgpt.ui, "clear-callback-input");
  assert.equal(closed.state.chatgpt.login.id, "s1");
});

for (const method of ["POST", "DELETE"]) {
  for (const ackFirst of [false, true]) {
    test(`an outstanding ASR ${method === "POST" ? "install" : "cancel"} survives an Automation refresh (ACK first=${ackFirst})`, async () => {
      const creation = method === "POST";
      const stale = creation ? catalog() : catalog({ pho: { install: { state: "running", phase: "downloading" } } });
      const confirmed = creation
        ? { state: "queued" }
        : { state: "cancelling" };
      const requestType = creation ? "provider/asr-install-requested" : "provider/asr-cancel-requested";
      const env = await openedWith(stale);
      env.store.dispatch({ type: requestType, id: PHO });
      const writeKey = env.is(method, "/install");
      const writes = () => env.calls.filter(call => writeKey(call)).length;
      assert.equal(writes(), 1);
      env.store.dispatch({ type: "provider/settings-section-selected", section: "processing", previousSection: "asr" });
      const firstRead = env.pending(env.is("GET", "/api/asr-models"))[0];
      assert.ok(firstRead);
      const readId = env.state().asr.request;

      if (ackFirst) {
        await env.answer(writeKey, 202, { install: confirmed });
        // Deliver the recorded callback even if the keyed runner canceled its old HTTP effect.
        env.store.dispatch({ type: "provider/asr-loaded", response: { body: stale }, meta: { id: readId } });
        await env.answer(env.is("GET", "/api/asr-models"), 200, stale);
      } else {
        await env.answer(env.is("GET", "/api/asr-models"), 200, stale);
      }

      env.store.dispatch({ type: "provider/settings-section-selected", section: "asr", previousSection: "processing" });
      const row = phoRow(env);
      env.store.dispatch({ type: requestType, id: PHO });
      assert.equal(writes(), 1, "stale catalog read cannot emit a duplicate mutation");
      assert.equal(row.install?.kind, "progress");
      assert.equal(row.install.cancelDisabled, !(creation && ackFirst));

      if (!ackFirst) await env.answer(writeKey, 202, { install: confirmed });
      assert.equal(phoRow(env).install.phase.text, creation ? "Đang chờ cài đặt…" : "Đang hủy…");
      const after = creation ? catalog({ pho: { install: { state: "running", phase: "downloading" } } }) : catalog();
      const readKey = env.is("GET", "/api/asr-models");
      if (!env.pending(readKey).length) env.fire(1000);
      await env.answer(readKey, 200, after);
      assert.equal(phoRow(env).install?.kind, creation ? "progress" : "offer");
      env.store.dispatch({ type: creation ? "provider/asr-cancel-requested" : "provider/asr-install-requested", id: PHO });
      assert.equal(env.pending(env.is(creation ? "DELETE" : "POST", "/install")).length, 1, "genuine next action works after reconciliation");
    });
  }
}

for (const method of ["POST", "DELETE"]) {
  test(`conductor R8 ${method} acknowledgement supersedes a poll already reading the old catalog`, async () => {
    const creating = method === "POST";
    const stale = creating ? catalog() : catalog({ pho: { install: { state: "running", phase: "downloading" } } });
    const installed = creating ? { state: "queued" } : { state: "cancelling" };
    const type = creating ? "provider/asr-install-requested" : "provider/asr-cancel-requested";
    const env = await openedWith(stale);
    const writeKey = env.is(method, "/install");
    const readKey = env.is("GET", "/api/asr-models");
    env.store.dispatch({ type, id: PHO });
    env.store.dispatch({ type: "provider/settings-section-selected", section: "processing", previousSection: "asr" });
    await env.answer(readKey, 200, stale);
    assert.equal(env.state().asr.summaryStatus, null);
    assert.equal(phoRow(env).install.cancelDisabled, true);

    env.fire(1000);
    assert.equal(env.pending(readKey).length, 1);
    await env.answer(writeKey, 202, { install: installed });
    await env.answer(readKey, 200, stale);
    env.store.dispatch({ type: "provider/settings-section-selected", section: "asr", previousSection: "processing" });

    const visibleInstall = phoRow(env).install;
    env.store.dispatch({ type, id: PHO });
    assert.equal(env.calls.filter(writeKey).length, 1);
    assert.equal(visibleInstall.kind, "progress");
    assert.equal(visibleInstall.cancelDisabled, !creating);
    assert.equal(visibleInstall.phase.text, creating ? "Đang chờ cài đặt…" : "Đang hủy…");

    env.fire(1000);
    const fresh = creating ? catalog({ pho: { install: { state: "running", phase: "downloading" } } }) : catalog();
    await env.answer(readKey, 200, fresh);
    assert.equal(phoRow(env).install.kind, creating ? "progress" : "offer");
    if (creating) assert.equal(phoRow(env).install.cancelDisabled, false);
  });
}

test("conductor R9 terminal cancel acknowledges while a reopened catalog is loading", async () => {
  const running = catalog({ pho: { install: { state: "running", phase: "downloading" } } });
  const env = await openedWith(running);
  const readKey = env.is("GET", "/api/asr-models");
  env.store.dispatch({ type: "provider/asr-cancel-requested", id: PHO });
  env.store.dispatch({ type: "provider/dialog-closed" });
  assert.deepEqual(env.live(), []);
  env.store.dispatch({ type: "provider/dialog-opened", launcher: null });
  const oldRequest = env.state().asr.request;
  assert.equal(env.state().asr.status, "loading");
  assert.equal(env.pending(readKey).length, 1);

  await env.answer(env.is("DELETE", "/install"), 202, { install: { state: "idle" } });
  assert.ok(env.state().asr.request > oldRequest);
  env.store.dispatch({ type: "provider/asr-loaded", response: { body: running }, meta: { id: oldRequest } });
  await env.answer(readKey, 200, running);
  assert.equal(env.state().asr.status, "loading");
  assert.equal(env.pending(readKey).length, 1, "an open catalog must have a replacement read after the ACK invalidates the old one");
  const pending = env.pending(readKey)[0];

  env.store.dispatch({ type: "provider/settings-section-selected", section: "processing", previousSection: "ai" });
  assert.equal(env.pending(readKey).length, 1);
  assert.equal(env.pending(readKey)[0], pending, "first Automation visit shares the replacement read");
  await env.answer(readKey, 200, catalog());
  assert.equal(env.state().asr.status, "ready");
  assert.equal(env.state().asr.summaryStatus, null);
  assert.equal(selectAsr(env.state().asr).text, null);
  assert.equal(phoRow(env).install.kind, "offer");
});

test("conductor R10 terminal POST replaces a stale readiness poll with one current read", async () => {
  const stale = catalog();
  const ready = catalog({ pho: { ready: true, reason: null, prepare_command: null, install: { state: "idle" } } });
  const env = await openedWith(stale);
  const read = env.is("GET", "/api/asr-models");
  env.store.dispatch({ type: "provider/asr-install-requested", id: PHO });
  env.store.dispatch({ type: "provider/settings-section-selected", section: "processing", previousSection: "asr" });
  await env.answer(read, 200, stale);
  env.fire(1000);
  await env.answer(env.is("POST", "/install"), 202, { install: { state: "idle" } });
  await env.answer(read, 200, ready); // started before the ACK, now fenced
  assert.equal(phoRow(env).state, "not_prepared");
  assert.deepEqual(env.live(), [1000]);
  env.fire(1000);
  await env.answer(read, 200, ready);
  assert.equal(phoRow(env).state, "ready");
  assert.equal(phoRow(env).install, null);
  assert.deepEqual(env.live(), []);
});

for (const failed of [false, true]) {
  test(`conductor R10 Automation waits for default save read, error=${failed}`, async () => {
    const env = await openedWith(catalog());
    const read = env.is("GET", "/api/asr-models");
    env.store.dispatch({ type: "provider/asr-default-chosen", value: "whisper-large-v3" });
    env.store.dispatch({ type: "provider/settings-section-selected", section: "processing", previousSection: "asr" });
    assert.equal(env.pending(read).length, 0);
    assert.equal(env.state().asr.summaryStatus, "loading");
    await env.answer(env.is("PUT", "/api/asr-models/default"), 200, { default_model: "whisper-large-v3" });
    assert.equal(env.pending(read).length, 1);
    await env.answer(read, failed ? 503 : 200, failed ? { detail: { code: "worker_unavailable" } } : {
      ...catalog(), default_model: "whisper-large-v3",
    });
    assert.equal(env.state().asr.summaryStatus, failed ? "error" : null);
    assert.equal(env.state().asr.status, "ready");
    assert.equal(env.state().asr.defaultModel, "whisper-large-v3");
    assert.ok(phoRow(env));
  });
}

for (const enterAfterAck of [false, true]) {
  for (const response of ["loaded", "malformed", "failed"]) {
    test(`conductor R11 default follow-up owns the install poll, enter after ACK=${enterAfterAck}, response=${response}`, async () => {
      const running = catalog({ pho: { install: { state: "running", phase: "downloading" } } });
      const env = await openedWith(running);
      const read = env.is("GET", "/api/asr-models");
      const before = catalogCalls(env).length;
      env.store.dispatch({ type: "provider/asr-default-chosen", value: "whisper-large-v3" });
      if (!enterAfterAck) {
        env.store.dispatch({ type: "provider/settings-section-selected", section: "processing", previousSection: "asr" });
        assert.equal(env.state().asr.summaryStatus, "loading");
      }
      assert.deepEqual(env.live(), [1000]);

      await env.answer(env.is("PUT", "/api/asr-models/default"), 200, { default_model: "whisper-large-v3" });
      assert.equal(catalogCalls(env).length, before + 1, "the ACK starts exactly one catalog follow-up");
      assert.equal(env.pending(read).length, 1);
      assert.deepEqual(env.live(), [], "the ordinary poll timer is suspended while the follow-up is pending");
      if (enterAfterAck) {
        env.store.dispatch({ type: "provider/settings-section-selected", section: "processing", previousSection: "asr" });
        assert.equal(env.state().asr.summaryStatus, "loading");
        assert.equal(catalogCalls(env).length, before + 1, "Automation joins the current follow-up");
      }

      env.store.dispatch({ type: "provider/asr-poll" });
      assert.equal(catalogCalls(env).length, before + 1, "a stale poll tick cannot replace the follow-up");

      if (response === "loaded") await env.answer(read, 200, { ...running, default_model: "whisper-large-v3" });
      else if (response === "malformed") await env.answer(read, 200, {});
      else await env.fail(read);
      assert.equal(env.state().asr.summaryStatus, response === "failed" ? "error" : null);
      assert.deepEqual(env.live(), [1000], "settling the follow-up resumes active-install polling");

      env.fire(1000);
      assert.equal(catalogCalls(env).length, before + 2, "the resumed poll starts one later catalog read");
      await env.answer(read, 200, running);
    });
  }
}

for (const response of ["loaded", "malformed", "failed"]) {
  test(`conductor R10 pending default keeps Automation loading through an ongoing install ${response}`, async () => {
    const running = catalog({ pho: { install: { state: "running", phase: "downloading", bytes_done: 1, bytes_total: 2 } } });
    const env = await openedWith(running);
    const read = env.is("GET", "/api/asr-models");
    env.store.dispatch({ type: "provider/asr-default-chosen", value: "whisper-large-v3" });
    env.store.dispatch({ type: "provider/settings-section-selected", section: "processing", previousSection: "asr" });
    assert.equal(env.pending(read).length, 0);
    assert.equal(env.state().asr.summaryStatus, "loading");

    env.fire(1000);
    if (response === "loaded") await env.answer(read, 200, running);
    else if (response === "malformed") await env.answer(read, 200, {});
    else await env.fail(read);
    assert.equal(env.state().asr.summaryStatus, "loading");

    await env.answer(env.is("PUT", "/api/asr-models/default"), 200, { default_model: "whisper-large-v3" });
    assert.equal(env.pending(read).length, 1);
    await env.answer(read, 200, { ...catalog({ pho: { install: { state: "running", phase: "downloading" } } }), default_model: "whisper-large-v3" });
    assert.equal(env.state().asr.summaryStatus, null);
    assert.equal(env.state().asr.defaultPending, undefined);
    assert.equal(env.state().asr.defaultModel, "whisper-large-v3");
    assert.ok(phoRow(env));
  });
}

for (const { d, other, save } of CASES) {
  test(`conductor R10 ${d.id} partial ACK preserves the confirmed owner and draft`, async () => {
    const cases = d === CHATGPT
      ? [{}, { models: { chatgpt: other } }, { reasoning_efforts: { chatgpt: "high" } }]
      : [{}, { provider: d.id, model: other }, { provider: d.id, reasoning_effort: "high" }];
    for (const payload of cases) {
      const env = setup();
      await loaded(env);
      const before = own(env, d);
      dispatch(env, d, "choice-edited", { field: "model", value: other });
      dispatch(env, d, "save-requested");
      await env.answer(env.is(...save), 200, payload);
      const after = own(env, d);
      assert.equal(after.ownerModel, before.ownerModel);
      assert.equal(after.ownerEffort, before.ownerEffort);
      assert.equal(after.ownerFence, before.ownerFence);
      assert.equal(after.savedModel, before.savedModel);
      assert.equal(after.selectedModel, other);
      assert.equal(after.pending.save, false);
      assert.deepEqual(after.modelStatus, { state: "error", text: null });
      assert.equal(after.error.code, "provider_invalid_response");
      assert.deepEqual(after.error.text, {
        text: "{provider} trả về phản hồi không hợp lệ.",
        params: { provider: d === CHATGPT ? "ChatGPT" : "Google Antigravity" },
      });
      assert.equal(after.error.retryPoll, false);
      assert.deepEqual(env.events, []);
    }
  });
}

const r14SavePath = (d) => d === CHATGPT ? "/api/notes-preferences" : "/api/providers/antigravity/preference";
const r14SaveReply = (d, model, effort) => d === CHATGPT
  ? { models: { chatgpt: model }, reasoning_effort: effort, reasoning_efforts: { chatgpt: effort } }
  : { provider: d.id, model, reasoning_effort: effort };

const r14InvalidModelAcks = [
  { id: "antigravity-space", d: ANTIGRAVITY, model: "bad model", effort: "medium" },
  { id: "antigravity-241", d: ANTIGRAVITY, model: "g".repeat(241), effort: "medium" },
  { id: "antigravity-newline", d: ANTIGRAVITY, model: "g2\n", effort: "medium" },
  { id: "chatgpt-201", d: CHATGPT, model: "g".repeat(201), effort: "default" },
  { id: "chatgpt-201-codepoints", d: CHATGPT, model: "😀".repeat(201), effort: "default" },
];

const r14ValidModelControls = [
  { id: "antigravity-240", d: ANTIGRAVITY, model: "model/" + "g".repeat(234), effort: "medium" },
  { id: "chatgpt-200-codepoints", d: CHATGPT, model: "😀".repeat(200), effort: "default" },
];

const r15VisibleModelControls = [
  { id: "antigravity-240-visible", d: ANTIGRAVITY, model: "model/" + "g".repeat(234), effort: "medium" },
  { id: "chatgpt-200-codepoints-visible", d: CHATGPT, model: "😀".repeat(200), effort: "high" },
];

for (const { id, d, model: returnedModel, effort: returnedEffort } of r14InvalidModelAcks) {
  test(`R14 ${id} rejects the returned model, preserves the draft, and commits a valid retry`, async () => {
    const env = setup();
    await loaded(env);
    const before = own(env, d);
    const draft = d === CHATGPT ? "m2" : "g2";
    const draftEffort = d === CHATGPT ? "default" : "medium";
    dispatch(env, d, "choice-edited", { field: "model", value: draft });
    dispatch(env, d, "save-requested");
    await env.answer(env.is("PUT", r14SavePath(d)), 200, r14SaveReply(d, returnedModel, returnedEffort));

    let current = own(env, d);
    assert.equal(current.ownerModel, before.ownerModel);
    assert.equal(current.ownerEffort, before.ownerEffort);
    assert.equal(current.savedModel, before.savedModel);
    assert.equal(current.savedEffort, before.savedEffort);
    assert.equal(current.ownerFence, before.ownerFence);
    assert.equal(current.selectedModel, draft);
    assert.equal(current.selectedEffort, draftEffort);
    assert.deepEqual(current.preferences, before.preferences);
    assert.equal(current.pending.save, false);
    assert.equal(current.error.code, "provider_invalid_response");
    assert.equal(current.error.operation, "save");
    assert.equal(current.modelStatus.state, "error");
    assert.deepEqual(env.events, []);

    const validModel = r14ValidModelControls.find((control) => control.d === d).model;
    dispatch(env, d, "save-requested");
    const validEffort = draftEffort;
    await env.answer(env.is("PUT", r14SavePath(d)), 200, r14SaveReply(d, validModel, validEffort));
    current = own(env, d);
    assert.equal(current.ownerModel, validModel);
    assert.equal(current.ownerEffort, validEffort);
    assert.equal(current.savedModel, validModel);
    assert.equal(current.savedEffort, validEffort);
    assert.equal(current.selectedModel, validModel);
    assert.equal(current.ownerFence, before.ownerFence + 1);
    assert.equal(current.error, null);
    assert.equal(current.modelStatus.state, "saved");
    assert.deepEqual(env.events, ["provider.choice-changed"]);
  });
}

for (const { id, d, model: returnedModel, effort: returnedEffort } of r14ValidModelControls) {
  test(`R14 ${id} accepts a supported returned model different from the draft`, async () => {
    const env = setup();
    await loaded(env);
    const before = own(env, d);
    const draft = d === CHATGPT ? "m2" : "g2";
    dispatch(env, d, "choice-edited", { field: "model", value: draft });
    dispatch(env, d, "save-requested");
    await env.answer(env.is("PUT", r14SavePath(d)), 200, r14SaveReply(d, returnedModel, returnedEffort));
    const current = own(env, d);
    assert.notEqual(returnedModel, draft);
    assert.equal(current.ownerModel, returnedModel);
    assert.equal(current.savedModel, returnedModel);
    assert.equal(current.selectedModel, returnedModel);
    assert.equal(current.ownerEffort, returnedEffort);
    assert.equal(current.savedEffort, returnedEffort);
    assert.equal(current.ownerFence, before.ownerFence + 1);
    assert.equal(current.error, null);
    assert.equal(current.modelStatus.state, "saved");
    assert.deepEqual(env.events, ["provider.choice-changed"]);
  });
}

for (const { id, d, model: returnedModel, effort: returnedEffort } of r15VisibleModelControls) {
  test(`R15 ${id} projects model and effort after a valid retry`, async () => {
    const env = setup();
    await loaded(env);
    const draft = d === CHATGPT ? "m2" : "g2";
    const invalidModel = d === CHATGPT ? "g".repeat(201) : "bad model";
    const catalogReads = env.calls.filter((call) => call.method === "GET" && call.url.includes("/models")).length;
    const initial = own(env, d);
    const initialView = selectView(d, initial);
    assert.equal(initial.modelOptions.find((item) => item.value === initial.selectedModel)?.disabled, false);
    assert.equal(initialView.effortValue, initial.savedEffort);
    dispatch(env, d, "choice-edited", { field: "model", value: draft });
    dispatch(env, d, "save-requested");
    await env.answer(env.is("PUT", r14SavePath(d)), 200, d === CHATGPT
      ? { models: { chatgpt: invalidModel }, reasoning_effort: returnedEffort, reasoning_efforts: { chatgpt: returnedEffort } }
      : { provider: d.id, model: invalidModel, reasoning_effort: returnedEffort });
    assert.equal(own(env, d).error.code, "provider_invalid_response");
    assert.equal(own(env, d).modelStatus.state, "error");

    dispatch(env, d, "save-requested");
    await env.answer(env.is("PUT", r14SavePath(d)), 200, r14SaveReply(d, returnedModel, returnedEffort));
    const current = own(env, d);
    const option = current.modelOptions.find((item) => item.value === returnedModel);
    const view = selectView(d, current);
    assert.equal(current.selectedModel, returnedModel);
    assert.equal(option?.value, returnedModel);
    assert.equal(option?.disabled, true);
    assert.deepEqual(option?.label.params, { model: returnedModel });
    assert.equal(current.savedEffort, returnedEffort);
    assert.equal(view.effortValue, returnedEffort);
    assert.equal(view.saveDisabled, true);
    assert.equal(view.verifyDisabled, true);
    if (d === CHATGPT) {
      const effortOption = view.effortOptions.find((item) => item.value === returnedEffort);
      assert.equal(effortOption?.disabled, true);
    }
    assert.equal(current.modelStatus.state, "saved");
    assert.equal(current.error, null);
    dispatch(env, d, "choice-edited", { field: "model", value: draft });
    const selected = own(env, d);
    const selectedView = selectView(d, selected);
    assert.equal(selected.modelOptions.find((item) => item.value === draft)?.disabled, false);
    assert.equal(selectedView.saveDisabled, false);
    assert.equal(selectedView.verifyDisabled, false);
    assert.equal(env.calls.filter((call) => call.method === "GET" && call.url.includes("/models")).length, catalogReads);
    assert.equal(env.calls.filter((call) => call.method === "PUT" && call.url.includes("preference")).length, 2);
    assert.deepEqual(env.events, ["provider.choice-changed"]);
  });
}

for (const { d, other, save } of CASES) {
  for (const failure of ["malformed", "server"]) {
    test(`conductor R11 ${d.id} clears a ${failure} Save alert after a valid retry`, async () => {
      const env = setup();
      await loaded(env);
      dispatch(env, d, "choice-edited", { field: "model", value: other });
      dispatch(env, d, "save-requested");
      if (failure === "malformed") {
        await env.answer(env.is(...save), 200, d === CHATGPT
          ? { models: { chatgpt: other } }
          : { provider: d.id, model: other });
      } else {
        await env.answer(env.is(...save), 503, { detail: { code: "provider_unavailable", message: "The provider is offline." } });
      }
      assert.equal(own(env, d).error.code, failure === "malformed" ? "provider_invalid_response" : "provider_unavailable");
      assert.equal(own(env, d).error.operation, "save");

      dispatch(env, d, "save-requested");
      await env.answer(env.is(...save), 200, d === CHATGPT
        ? { models: { chatgpt: other }, reasoning_effort: "high", reasoning_efforts: { chatgpt: "high" } }
        : { provider: d.id, model: other, reasoning_effort: "medium" });
      assert.equal(own(env, d).error, null);
      assert.equal(own(env, d).modelStatus.state, "saved");
      assert.equal(own(env, d).ownerModel, other);
    });
  }
}

test("Antigravity rejects an impossible effort acknowledgement and accepts a valid retry", async () => {
  const env = setup();
  await loaded(env);
  const before = own(env, ANTIGRAVITY);
  dispatch(env, ANTIGRAVITY, "choice-edited", { field: "model", value: "g2" });
  dispatch(env, ANTIGRAVITY, "choice-edited", { field: "effort", value: "high" });
  dispatch(env, ANTIGRAVITY, "save-requested");
  assert.deepEqual(env.pending(env.is("PUT", "/api/providers/antigravity/preference"))[0].body, {
    model: "g2",
    reasoning_effort: "high",
  });

  await env.answer(env.is("PUT", "/api/providers/antigravity/preference"), 200, {
    provider: "antigravity",
    model: "g2",
    reasoning_effort: "low",
  });
  let current = own(env, ANTIGRAVITY);
  assert.equal(current.ownerModel, before.ownerModel);
  assert.equal(current.ownerEffort, before.ownerEffort);
  assert.equal(current.ownerFence, before.ownerFence);
  assert.equal(current.savedModel, before.savedModel);
  assert.equal(current.savedEffort, before.savedEffort);
  assert.equal(current.selectedModel, "g2");
  assert.equal(current.selectedEffort, "high");
  assert.equal(current.pending.save, false);
  assert.equal(current.error.code, "provider_invalid_response");
  assert.equal(current.error.operation, "save");
  assert.deepEqual(current.error.text, {
    text: "{provider} trả về phản hồi không hợp lệ.",
    params: { provider: "Google Antigravity" },
  });
  assert.deepEqual(env.events, []);

  dispatch(env, ANTIGRAVITY, "save-requested");
  assert.deepEqual(env.pending(env.is("PUT", "/api/providers/antigravity/preference"))[0].body, {
    model: "g2",
    reasoning_effort: "high",
  });
  await env.answer(env.is("PUT", "/api/providers/antigravity/preference"), 200, {
    provider: "antigravity",
    model: "g2",
    reasoning_effort: "medium",
  });
  current = own(env, ANTIGRAVITY);
  assert.equal(current.ownerModel, "g2");
  assert.equal(current.ownerEffort, "medium");
  assert.equal(current.ownerFence, before.ownerFence + 1);
  assert.equal(current.error, null);
  assert.equal(current.modelStatus.state, "saved");
  assert.deepEqual(env.events, ["provider.choice-changed"]);
});

test("OpenAI rejects a known-model effort absent from its current catalog and accepts a valid retry", async () => {
  const env = setup();
  await loaded(env);
  const before = own(env, CHATGPT);
  dispatch(env, CHATGPT, "choice-edited", { field: "effort", value: "high" });
  dispatch(env, CHATGPT, "save-requested");
  await env.answer(env.is("PUT", "/api/notes-preferences"), 200, {
    models: { chatgpt: "m1" },
    reasoning_effort: "xhigh",
    reasoning_efforts: { chatgpt: "xhigh" },
  });
  let current = own(env, CHATGPT);
  assert.equal(current.ownerModel, before.ownerModel);
  assert.equal(current.ownerEffort, before.ownerEffort);
  assert.equal(current.ownerFence, before.ownerFence);
  assert.equal(current.pending.save, false);
  assert.equal(current.selectedEffort, "high");
  assert.equal(current.error.code, "provider_invalid_response");
  assert.equal(current.error.operation, "save");
  assert.deepEqual(env.events, []);

  dispatch(env, CHATGPT, "save-requested");
  await env.answer(env.is("PUT", "/api/notes-preferences"), 200, {
    models: { chatgpt: "m1" },
    reasoning_effort: "high",
    reasoning_efforts: { chatgpt: "high" },
  });
  current = own(env, CHATGPT);
  assert.equal(current.ownerModel, "m1");
  assert.equal(current.ownerEffort, "high");
  assert.equal(current.error, null);
  assert.equal(current.modelStatus.state, "saved");
  assert.deepEqual(env.events, ["provider.choice-changed"]);
});

test("OpenAI accepts global efforts for legacy or concurrent models but rejects unknown efforts", async () => {
  const cases = [
    { model: "m2", effort: "xhigh", accepted: true },
    { model: "future-model", effort: "xhigh", accepted: true },
    { model: "future-model", effort: "unlisted", accepted: false },
  ];
  for (const { model, effort, accepted } of cases) {
    const env = setup();
    await loaded(env);
    const before = own(env, CHATGPT);
    dispatch(env, CHATGPT, "choice-edited", { field: "effort", value: "high" });
    dispatch(env, CHATGPT, "save-requested");
    await env.answer(env.is("PUT", "/api/notes-preferences"), 200, {
      models: { chatgpt: model },
      reasoning_effort: effort,
      reasoning_efforts: { chatgpt: effort },
    });
    const current = own(env, CHATGPT);
    if (accepted) {
      assert.equal(current.ownerModel, model);
      assert.equal(current.ownerEffort, effort);
      assert.equal(current.error, null);
      assert.deepEqual(env.events, ["provider.choice-changed"]);
    } else {
      assert.equal(current.ownerModel, before.ownerModel);
      assert.equal(current.ownerEffort, before.ownerEffort);
      assert.equal(current.ownerFence, before.ownerFence);
      assert.equal(current.error.code, "provider_invalid_response");
      assert.equal(current.error.operation, "save");
      assert.deepEqual(env.events, []);
    }
  }
});

for (const unrelated of ["verify", "login"]) {
  test(`conductor R11 keeps an unrelated Antigravity ${unrelated} error after a valid Save`, async () => {
    const env = setup();
    await loaded(env);
    if (unrelated === "verify") {
      dispatch(env, ANTIGRAVITY, "verify-requested");
      await env.answer(env.is("POST", "/api/providers/antigravity/verify"), 503, {
        detail: { code: "provider_unavailable", message: "The provider is offline." },
      });
    } else {
      dispatch(env, ANTIGRAVITY, "login-requested");
      await env.answer(env.is("POST", "/api/providers/antigravity/login-sessions"), 503, {
        detail: { code: "provider_unavailable", message: "The provider is offline." },
      });
    }
    assert.equal(own(env, ANTIGRAVITY).error.operation, undefined);
    dispatch(env, ANTIGRAVITY, "choice-edited", { field: "model", value: "g2" });
    dispatch(env, ANTIGRAVITY, "save-requested");
    await env.answer(env.is("PUT", "/api/providers/antigravity/preference"), 200, {
      provider: "antigravity", model: "g2", reasoning_effort: "medium",
    });
    assert.equal(own(env, ANTIGRAVITY).error.code, "provider_unavailable");
    assert.equal(own(env, ANTIGRAVITY).error.operation, undefined);
    assert.equal(own(env, ANTIGRAVITY).modelStatus.state, "saved");
  });
}

test("conductor R9 terminal cancel stays settled when its acknowledgement arrives after closing Settings", async () => {
  const running = catalog({ pho: { install: { state: "running", phase: "downloading" } } });
  const env = await openedWith(running);
  const readKey = env.is("GET", "/api/asr-models");
  env.store.dispatch({ type: "provider/asr-cancel-requested", id: PHO });
  env.store.dispatch({ type: "provider/settings-section-selected", section: "processing", previousSection: "asr" });
  const beforeClose = catalogCalls(env).length;
  env.store.dispatch({ type: "provider/dialog-closed" });
  await env.answer(env.is("DELETE", "/install"), 202, { install: { state: "idle" } });
  assert.equal(catalogCalls(env).length, beforeClose, "closing Settings cancels background polling and starts no replacement read");
  await env.answer(readKey, 200, running);
  assert.equal(env.state().asr.open, false);
  assert.deepEqual(env.live(), []);
  assert.equal(phoRow(env).install.kind, "offer");
});

test("selectLauncherVisibility shows only connected providers and never Local AI", () => {
  const withStatus = (chatgpt, antigravity) => ({
    ...initialState,
    chatgpt: { ...initialState.chatgpt, launcher: chatgpt && { status: chatgpt, account: "" } },
    antigravity: { ...initialState.antigravity, launcher: antigravity && { status: antigravity, account: "" } },
  });
  assert.deepEqual(selectLauncherVisibility(initialState), { chatgpt: false, antigravity: false, local: false, count: 0 });
  for (const status of ["disconnected", "loading", "reconnect_required", "error"]) {
    assert.equal(selectLauncherVisibility(withStatus(status, status)).count, 0, status);
  }
  assert.deepEqual(selectLauncherVisibility(withStatus("connected", "disconnected")), { chatgpt: true, antigravity: false, local: false, count: 1 });
  assert.deepEqual(selectLauncherVisibility(withStatus("error", "connected")), { chatgpt: false, antigravity: true, local: false, count: 1 });
  assert.deepEqual(selectLauncherVisibility(withStatus("connected", "connected")), { chatgpt: true, antigravity: true, local: false, count: 2 });
});

test("selectLauncherVisibility keeps a connected provider visible while Settings reloads it", () => {
  const connected = { ...initialState, chatgpt: { ...initialState.chatgpt, info: { status: "connected" }, launcher: { status: "connected", account: "a" } } };
  const reopened = reduce(connected, { type: "provider/dialog-opened", launcher: "chatgpt" }).state;
  assert.equal(reopened.chatgpt.launcher.status, "loading");
  assert.equal(selectLauncherVisibility(reopened).chatgpt, true);
  assert.equal(selectLauncherVisibility(reopened).count, 1);
  const cold = reduce(initialState, { type: "provider/dialog-opened", launcher: "chatgpt" }).state;
  assert.equal(selectLauncherVisibility(cold).chatgpt, false, "no prior connected state: stays hidden");
});

test("selectLauncherVisibility keeps Local AI hidden while it is disabled", () => {
  assert.equal(selectProviderOverview(initialState).find((row) => row.id === "local").disabled, true);
  assert.equal(selectLauncherVisibility({ ...initialState, local: { launcher: { status: "connected" } } }).local, false);
});
