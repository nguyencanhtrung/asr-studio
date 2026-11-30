import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";

import { interruptionCodeFor, ownerLostPatch, recorderFailure, stoppingPatch } from "../capture-core.js";
import {
  awaitsRecoveryChoice,
  canRetryUpload,
  CANCEL_RETRY_BACKOFF_MS,
  cancelTooLateOutcome,
  classifyUploadFailure,
  decideDiscard,
  decideRecoveryChoice,
  decideUpload,
  isCancelRetryableError,
  holdsRemoteSession,
  isCancelSettledError,
  UPLOAD_RETRY_BACKOFF_MS
} from "../upload-core.js";
import {
  recheckUploadPass,
  runCreateWithAttempt,
  runBoundedDiscardCancel,
  runLockedUploadPass,
  runReconcileCreateThenCancel
} from "../upload-runner.js";
import { createCaptureIntent, createPayloadForSession, validateCreateResponseForSession } from "../intent-core.js";
import { validateSessionResponse } from "../protocol.js";
import { uploadStateForError } from "../recovery-core.js";

const NOW = 10_000;

// The server create contract, read from src/asr_studio/extension_ingest.py
// (_normalized_create_payload and _ALLOWED_METADATA) so a fake ACK can only
// answer a body the real server would accept.
const INGEST_SOURCE = readFileSync(new URL("../../../src/asr_studio/extension_ingest.py", import.meta.url), "utf8");
const pythonStrings = (text) => [...text.matchAll(/"([^"]+)"/g)].map((match) => match[1]);
const SERVER_CREATE_REQUIRED = pythonStrings(INGEST_SOURCE.match(/required = \{([^}]*)\}/)[1]);
const SERVER_CREATE_OPTIONAL = pythonStrings(INGEST_SOURCE.match(/set\(payload\) - \(required \| \{([^}]*)\}\)/)[1]);
const SERVER_METADATA = new Set(pythonStrings(INGEST_SOURCE.match(/_ALLOWED_METADATA = frozenset\(\s*\{([^}]*)\}/)[1]));

function assertServerAcceptsCreate(body) {
  for (const key of SERVER_CREATE_REQUIRED) assert.ok(Object.hasOwn(body, key), `create body lacks ${key}`);
  for (const key of Object.keys(body)) {
    assert.ok(SERVER_CREATE_REQUIRED.includes(key) || SERVER_CREATE_OPTIONAL.includes(key), `create body has unknown ${key}`);
  }
  assert.equal(body.mime_type, "audio/webm;codecs=opus");
  assert.equal(typeof body.title, "string");
  for (const key of Object.keys(body.metadata)) {
    assert.ok(SERVER_METADATA.has(key), `metadata.${key} is outside the server allowlist`);
  }
  if (Object.hasOwn(body, "language_hint")) assert.ok(["en", "vi"].includes(body.language_hint));
}

test("the create contract mirror is read from the server source", () => {
  assert.deepEqual(SERVER_CREATE_REQUIRED.slice().sort(), ["capture_epoch", "client_recording_id", "metadata", "mime_type", "title"]);
  assert.deepEqual(SERVER_CREATE_OPTIONAL.slice().sort(), ["language_hint", "stage_policy"]);
  assert.ok(SERVER_METADATA.has("sources") && SERVER_METADATA.has("local_byte_cap"));
  assert.equal(SERVER_METADATA.has("language"), false);
});

const deferred = () => {
  let resolve;
  let reject;
  const promise = new Promise((resolvePromise, rejectPromise) => {
    resolve = resolvePromise;
    reject = rejectPromise;
  });
  return { promise, resolve, reject };
};

const session = (overrides = {}) => ({
  capture: {
    status: "recording",
    createPayload: { client_recording_id: "client-1" },
    chunkCount: 3,
    captureComplete: false,
    interrupted: false,
    ...overrides.capture
  },
  upload: {
    state: "receiving",
    createAttempted: false,
    serverSessionId: "server-1",
    serverEpoch: 1,
    nextSequence: 2,
    finalizeSubmitted: false,
    cleaned: false,
    receipt: null,
    ...overrides.upload
  }
});

test("a Stop race re-reads completion and chooses finalize after the last streamed chunk", () => {
  const streaming = session();
  assert.deepEqual(decideUpload(streaming, NOW), {
    action: "upload_chunks",
    fromSequence: 2,
    throughSequence: 3
  });

  const stopped = session({
    capture: { status: "complete", captureComplete: true },
    upload: { nextSequence: 3 }
  });
  assert.equal(decideUpload(session({ upload: { nextSequence: 3 } }), NOW).action, "wait");
  assert.equal(decideUpload(stopped, NOW).action, "finalize");
});

test("upload decisions require an explicit time value", () => {
  assert.throws(() => decideUpload(session()), /finite time value/);
});

test("failure classification requires an explicit time value", () => {
  assert.throws(() => classifyUploadFailure(session(), "upload_chunks", { retryable: true }), /finite time value/);
});

test("a settled pass rechecks fresh completion and starts the follow-up pass", async () => {
  const stale = session({ upload: { nextSequence: 3 } });
  assert.equal(decideUpload(stale, NOW).action, "wait");
  const fresh = session({
    capture: { status: "complete", captureComplete: true },
    upload: { nextSequence: 3 }
  });
  let starts = 0;
  const result = await recheckUploadPass({
    sessionId: "client-1",
    getSession: async () => fresh,
    startUpload: async (sessionId, source) => {
      starts += 1;
      return { sessionId, source };
    },
    now: NOW
  });
  assert.equal(starts, 1);
  assert.deepEqual(result, { sessionId: "client-1", source: "recovery" });
});

test("retryable upload failure waits for a backoff instead of retrying on status chatter", () => {
  assert.ok(UPLOAD_RETRY_BACKOFF_MS >= 5000);
  const retryAt = 10_000;
  const waiting = session({ upload: { retryAt } });
  assert.deepEqual(decideUpload(waiting, retryAt - 1), {
    action: "wait",
    reason: "upload_backoff",
    retryAt
  });
  assert.equal(decideUpload(waiting, retryAt).action, "upload_chunks");
});

test("upload failure on an interrupted session records no cancel error and rechecks", () => {
  const interrupted = session({
    capture: { status: "interrupted", interrupted: true },
    upload: { recoveryChoice: "cancel", cancelRetryAt: null, cancelError: null, cancelSettled: false }
  });
  assert.deepEqual(classifyUploadFailure(interrupted, "upload_chunks", {
    retryable: false,
    cancelRetryable: false,
    uploadState: "failed"
  }, NOW), {
    patch: { state: "failed", retryAt: null, cancelRetryAt: null },
    recordCancelError: false,
    alarmDelay: null,
    recheck: true
  });
});

test("retryable cancellation records cancel error and schedules cancel retry", () => {
  const interrupted = session({
    capture: { status: "interrupted", interrupted: true },
    upload: { recoveryChoice: "cancel", cancelRetryAt: null, cancelError: null, cancelSettled: false }
  });
  assert.deepEqual(classifyUploadFailure(interrupted, "cancel", {
    retryable: true,
    cancelRetryable: true,
    uploadState: "retryable"
  }, NOW), {
    patch: {
      state: "cancel_retryable",
      retryAt: null,
      cancelRetryAt: NOW + CANCEL_RETRY_BACKOFF_MS
    },
    recordCancelError: true,
    alarmDelay: CANCEL_RETRY_BACKOFF_MS,
    recheck: false
  });
});

test("non-retryable cancellation records cancel error without an alarm", () => {
  const interrupted = session({
    capture: { status: "interrupted", interrupted: true },
    upload: { recoveryChoice: "cancel", cancelRetryAt: null, cancelError: null, cancelSettled: false }
  });
  assert.deepEqual(classifyUploadFailure(interrupted, "cancel", {
    retryable: false,
    cancelRetryable: false,
    uploadState: "failed"
  }, NOW), {
    patch: { state: "cancel_failed", retryAt: null, cancelRetryAt: null },
    recordCancelError: true,
    alarmDelay: null,
    recheck: false
  });
});

test("retryable upload failure on a healthy session records an upload retry", () => {
  assert.deepEqual(classifyUploadFailure(session(), "upload_chunks", {
    retryable: true,
    cancelRetryable: false,
    uploadState: "retryable"
  }, NOW), {
    patch: {
      state: "retryable",
      retryAt: NOW + UPLOAD_RETRY_BACKOFF_MS,
      cancelRetryAt: null
    },
    recordCancelError: false,
    alarmDelay: UPLOAD_RETRY_BACKOFF_MS,
    recheck: false
  });
});

test("non-retryable upload failure has no retry timestamp or alarm", () => {
  assert.deepEqual(classifyUploadFailure(session(), "upload_chunks", {
    retryable: false,
    cancelRetryable: false,
    uploadState: "failed"
  }, NOW), {
    patch: { state: "failed", retryAt: null, cancelRetryAt: null },
    recordCancelError: false,
    alarmDelay: null,
    recheck: false
  });
});

test("a retry wait exposes its exact wake time for alarm re-arming", async () => {
  const retryAt = 10_000;
  const waiting = session({ upload: { retryAt } });
  let wake;
  const result = await recheckUploadPass({
    sessionId: "client-1",
    getSession: async () => waiting,
    startUpload: () => assert.fail("a backoff wait must not start an upload"),
    onWait: async (decision) => {
      wake = decision;
    },
    now: retryAt - 1
  });
  assert.equal(result, waiting);
  assert.equal(wake?.retryAt, retryAt);
});

test("status chatter does not retry non-retryable upload states, but recovery does", () => {
  for (const state of ["failed", "needs_reconnect", "auth_required", "receipt_mismatch", "server_failed"]) {
    const blocked = session({ upload: { state, nextSequence: 2 } });
    assert.deepEqual(decideUpload(blocked, NOW, { source: "status" }), {
      action: "idle",
      reason: "non_retryable_status"
    });
    assert.equal(decideUpload(blocked, NOW, { source: "recovery" }).action, "upload_chunks");
    assert.equal(decideUpload(blocked, NOW, { source: "manual" }).action, "upload_chunks");
  }
});

test("Cancel on an interrupted capture with a server session cancels and keeps local bytes", () => {
  const interrupted = session({
    capture: { status: "interrupted", interrupted: true, captureComplete: false },
    upload: { recoveryChoice: "cancel", cancelRetryAt: null }
  });
  assert.deepEqual(decideUpload(interrupted, NOW), {
    action: "cancel",
    serverSessionId: "server-1",
    epoch: 1
  });
  assert.equal(decideUpload(session({
    capture: { status: "interrupted", interrupted: true },
    upload: { recoveryChoice: "cancel", cancelRetryAt: 20_000 }
  }), 19_999).action, "wait");
  assert.ok(CANCEL_RETRY_BACKOFF_MS >= 5000);
  assert.equal(isCancelSettledError({ status: 404 }), true);
  assert.equal(isCancelSettledError({ status: 409, remoteCode: "too_late" }), true);
  // Explicit Cancel: a 404 may be another device's owner, so it is not settled.
  assert.equal(isCancelSettledError({ status: 404, remoteCode: "recording_not_found" }, { explicit: true }), false);
  assert.equal(isCancelSettledError({ status: 404 }, { explicit: true }), false);
  assert.equal(isCancelSettledError({ status: 409, remoteCode: "already_canceled" }, { explicit: true }), true);
  assert.equal(isCancelSettledError({ status: 409, remoteCode: "writer_epoch_conflict" }), false);
});

test("Cancel on an uncertain interrupted create reconciles by source, honors backoff, and cancels once identified", () => {
  const uncertain = session({
    capture: { status: "interrupted", interrupted: true, captureComplete: false },
    upload: { recoveryChoice: "cancel", createAttempted: true, serverSessionId: null, retryAt: null, cancelSettled: false }
  });
  for (const source of ["status", "recovery", "manual"]) {
    assert.deepEqual(decideUpload(uncertain, NOW, { source }), { action: "reconcile_session" });
  }

  const waiting = session({
    capture: { status: "interrupted", interrupted: true },
    upload: { recoveryChoice: "cancel", createAttempted: true, serverSessionId: null, retryAt: NOW + 1000 }
  });
  assert.deepEqual(decideUpload(waiting, NOW, { source: "recovery" }), {
    action: "wait",
    reason: "upload_backoff",
    retryAt: NOW + 1000
  });

  const unmarked = session({
    capture: { status: "interrupted", interrupted: true },
    upload: { recoveryChoice: "cancel", createAttempted: false, serverSessionId: null }
  });
  assert.deepEqual(decideUpload(unmarked, NOW), {
    action: "idle",
    reason: "interrupted_without_server"
  });

  const identified = session({
    capture: { status: "interrupted", interrupted: true },
    upload: { recoveryChoice: "cancel", createAttempted: true, serverSessionId: "server-1", serverEpoch: 1 }
  });
  assert.deepEqual(decideUpload(identified, NOW), {
    action: "cancel",
    serverSessionId: "server-1",
    epoch: 1
  });
});

test("reconcile create failures schedule retryable wakeups and suppress non-retryable status retries", () => {
  const uncertain = session({
    capture: { status: "interrupted", interrupted: true },
    upload: { recoveryChoice: "cancel", createAttempted: true, serverSessionId: null, retryAt: null }
  });
  assert.deepEqual(classifyUploadFailure(uncertain, "reconcile_session", {
    retryable: true,
    cancelRetryable: false,
    uploadState: "retryable"
  }, NOW), {
    patch: { state: "retryable", retryAt: NOW + UPLOAD_RETRY_BACKOFF_MS, cancelRetryAt: null },
    recordCancelError: false,
    alarmDelay: UPLOAD_RETRY_BACKOFF_MS,
    recheck: false
  });

  const failed = {
    ...uncertain,
    upload: {
      ...uncertain.upload,
      state: "failed",
      retryAt: null
    }
  };
  assert.deepEqual(decideUpload(failed, NOW, { source: "status" }), {
    action: "idle",
    reason: "non_retryable_status"
  });
  assert.deepEqual(decideUpload(failed, NOW, { source: "recovery" }), {
    action: "reconcile_session"
  });
});

test("non-retryable cancellation stops status retries but leaves recovery and discard paths", () => {
  assert.equal(isCancelRetryableError({ code: "network_error" }), true);
  assert.equal(isCancelRetryableError({ code: "timeout" }), true);
  assert.equal(isCancelRetryableError({ code: "backend_unavailable" }), true);
  assert.equal(isCancelRetryableError({ status: 503 }), true);
  assert.equal(isCancelRetryableError({ code: "auth_expired", status: 401 }), false);
  assert.equal(isCancelRetryableError({ status: 409, remoteCode: "writer_epoch_conflict" }), false);

  const failed = session({
    capture: { status: "interrupted", interrupted: true, captureComplete: false },
    upload: { recoveryChoice: "cancel", cancelRetryAt: null, cancelError: { code: "auth_expired" }, cancelSettled: false }
  });
  assert.equal(decideUpload(failed, NOW, { source: "status" }).action, "idle");
  assert.equal(decideUpload(failed, NOW, { source: "recovery" }).action, "cancel");
  assert.equal(decideUpload(failed, NOW, { source: "manual" }).action, "cancel");
  assert.equal(failed.upload.cancelSettled, false);
});

test("discard cancels a remote session once but always proceeds with local discard", () => {
  assert.deepEqual(decideDiscard(session()), {
    action: "cancel_once_then_discard",
    serverSessionId: "server-1",
    epoch: 1
  });
  assert.deepEqual(decideDiscard(session({ upload: { serverSessionId: null } })), {
    action: "discard_local"
  });
  assert.deepEqual(decideDiscard(session({
    capture: { status: "interrupted", interrupted: true },
    upload: { createAttempted: true, serverSessionId: null }
  })), {
    action: "reconcile_then_cancel_once_then_discard"
  });
});

test("reconcile persists the create marker before POST, then cancels without upload or finalize", async () => {
  const events = [];
  const original = session({
    capture: { status: "interrupted", interrupted: true },
    upload: {
      createAttempted: false,
      serverSessionId: null,
      nextSequence: 0,
      finalizeSubmitted: false
    }
  });
  const result = await runReconcileCreateThenCancel({
    session: original,
    create: (current) => runCreateWithAttempt({
      session: current,
      persistAttempt: async (attempt) => {
        events.push("persist-marker");
        return { ...attempt, upload: { ...attempt.upload, createAttempted: true } };
      },
      postCreate: async (attempt) => {
        events.push("create");
        assert.equal(attempt.upload.createAttempted, true);
        assert.deepEqual(attempt.capture.createPayload, { client_recording_id: "client-1" });
        return { id: "server-1", epoch: 1 };
      },
      persistResult: async (attempt, remote) => {
        events.push("persist-id-epoch");
        return {
          ...attempt,
          upload: {
            ...attempt.upload,
            serverSessionId: remote.id,
            serverEpoch: remote.epoch
          }
        };
      }
    }),
    cancel: async (resolved) => {
      events.push("cancel");
      assert.equal(resolved.upload.serverSessionId, "server-1");
      assert.equal(resolved.upload.serverEpoch, 1);
      assert.equal(resolved.upload.nextSequence, 0);
      assert.equal(resolved.upload.finalizeSubmitted, false);
      return { ...resolved, upload: { ...resolved.upload, cancelSettled: true } };
    }
  });
  assert.deepEqual(events, ["persist-marker", "create", "persist-id-epoch", "cancel"]);
  assert.equal(result.upload.cancelSettled, true);
  assert.equal(events.includes("upload"), false);
  assert.equal(events.includes("finalize"), false);
});

// The predecessor offscreen.js wrote this body: every key is on the server
// allowlist, and capture.captureEpoch was stored beside it.
const predecessorBody = (clientRecordingId, captureEpoch) => ({
  client_recording_id: clientRecordingId,
  capture_epoch: captureEpoch,
  mime_type: "audio/webm;codecs=opus",
  title: "ASR Studio capture",
  metadata: {
    sources: ["tab", "microphone"],
    mix: "mono",
    channels: 1,
    sample_rate: 48000,
    tab_monitor: true,
    microphone_monitor: false,
    mime_type: "audio/webm;codecs=opus",
    local_byte_cap: 268435456,
    echo_cancellation: true,
    noise_suppression: true,
    auto_gain_control: true,
  },
});

const predecessorRow = (body, { clientRecordingId = body.client_recording_id, capture = { captureEpoch: body.capture_epoch }, createAttempted = false } = {}) => ({
  clientRecordingId,
  endpoint: {
    serverUrl: "https://asr.example.test",
    webUrl: "https://asr.example.test",
    backendId: "backend-a",
  },
  capture: { ...capture, createPayload: body },
  upload: { state: "pending", createAttempted, serverSessionId: null, serverEpoch: null, nextSequence: 0, nextOffset: 0, error: null },
});

// The server's _session_summary for a new receiving session
// (src/asr_studio/extension_ingest.py). A body without stage_policy stores
// format 0, so that summary carries no stage_policy key.
const serverCreateAck = (id, extra = {}) => ({
  id,
  backend_id: "backend-a",
  state: "receiving",
  epoch: 1,
  next_sequence: 0,
  next_offset: 0,
  limits: {
    max_chunk_bytes: 4194304,
    max_recording_bytes: 1073741824,
    max_local_bytes: 1073741824,
    max_chunks: 4096,
    max_duration_seconds: 14400,
    max_finalize_body_bytes: 524288,
    max_active_sessions: 4,
    max_global_staging_bytes: 1073741824,
    media_wall_seconds: 600,
    media_output_bytes: 1073741824,
    disk_reserve_bytes: 268435456,
  },
  receipt: null,
  meeting_url: null,
  processing: { transcript: "waiting", notes: "waiting", waiting_reason: "artifact_not_ready" },
  error: null,
  recording: { id: null, state: "receiving", duration_seconds: null, content_type: null, audio_url: null },
  ...extra,
});

// Mirrors the worker's create persistResult in sw.js.
const persistLikeWorker = async (current, response) => {
  const remote = validateSessionResponse(response.body, current.endpoint);
  validateCreateResponseForSession(response.body, current);
  return {
    ...current,
    upload: {
      ...current.upload,
      state: "receiving",
      serverSessionId: remote.id,
      serverEpoch: remote.epoch,
      nextSequence: remote.next_sequence,
      nextOffset: remote.next_offset,
      error: null,
    },
  };
};

const markAttempted = async (current) => current.upload.createAttempted
  ? current
  : { ...current, upload: { ...current.upload, createAttempted: true } };

test("the create and persist runner retains an old local row after a legacy ACK", async () => {
  const body = predecessorBody("legacy-client-1", "legacy-epoch-1");
  const original = predecessorRow(body);
  const before = structuredClone(original);
  const sent = [];
  const result = await runCreateWithAttempt({
    session: original,
    persistAttempt: markAttempted,
    postCreate: async (current) => {
      const wire = createPayloadForSession(current);
      assertServerAcceptsCreate(wire);
      sent.push(JSON.stringify(wire));
      return { body: serverCreateAck("0123456789abcdef0123456789abcdef") };
    },
    persistResult: persistLikeWorker,
  });
  assert.deepEqual(sent, [JSON.stringify(before.capture.createPayload)]);
  assert.equal(result.clientRecordingId, "legacy-client-1");
  assert.deepEqual(result.capture, before.capture);
  assert.equal(Object.hasOwn(result.capture, "createIntent"), false);
  assert.deepEqual(result.upload, {
    ...before.upload,
    state: "receiving",
    createAttempted: true,
    serverSessionId: "0123456789abcdef0123456789abcdef",
    serverEpoch: 1,
    nextSequence: 0,
    nextOffset: 0,
  });

  // An older row without an independently stored epoch still replays its body.
  const epochless = predecessorRow(body, { capture: {}, createAttempted: true });
  assert.equal(JSON.stringify(createPayloadForSession(epochless)), JSON.stringify(body));
  assert.equal(validateCreateResponseForSession(serverCreateAck("0123456789abcdef0123456789abcdef"), epochless), null);
});

test("a legacy row whose stored body names another recording fails closed before any POST", async () => {
  const cases = [
    ["both identities", predecessorBody("record-b", "capture-b"), { clientRecordingId: "record-a", capture: { captureEpoch: "capture-a" } }],
    ["capture epoch", predecessorBody("record-a", "capture-b"), { clientRecordingId: "record-a", capture: { captureEpoch: "capture-a" } }],
    ["client id without a stored epoch", predecessorBody("record-b", "capture-b"), { clientRecordingId: "record-a", capture: {} }],
  ];
  for (const [label, body, identity] of cases) {
    for (const createAttempted of [true, false]) {
      const row = predecessorRow(body, { ...identity, createAttempted });
      const before = structuredClone(row);
      assert.throws(() => createPayloadForSession(row), { code: "invalid_create_intent" }, label);
      assert.throws(
        () => validateCreateResponseForSession(serverCreateAck("0123456789abcdef0123456789abcdef"), row),
        { code: "invalid_create_intent" },
        label,
      );
      const sent = [];
      await assert.rejects(runCreateWithAttempt({
        session: row,
        persistAttempt: async (current) => current,
        postCreate: async (current) => {
          sent.push(createPayloadForSession(current));
          return { body: serverCreateAck("0123456789abcdef0123456789abcdef") };
        },
        persistResult: persistLikeWorker,
      }), (error) => {
        assert.equal(error.code, "invalid_create_intent", label);
        assert.equal(uploadStateForError(error, false), "needs_attention", label);
        return true;
      });
      assert.deepEqual(sent, [], label);
      // The stored body and identities stay exactly as recorded.
      assert.deepEqual(row, before, label);
    }
  }
});

test("an attempted new row replays the exact durable first body", async () => {
  const body = predecessorBody("new-client-1", "new-epoch-1");
  const intent = createCaptureIntent({
    clientRecordingId: body.client_recording_id,
    captureEpoch: body.capture_epoch,
    stagePolicy: { knowledge: "known", admission: "enabled", formatVersion: 1, contractVersion: 1 },
    createJson: body,
  });
  const row = {
    clientRecordingId: body.client_recording_id,
    endpoint: {
      serverUrl: "https://asr.example.test",
      webUrl: "https://asr.example.test",
      backendId: "backend-a",
      stagePolicy: { knowledge: "known", admission: "enabled", formatVersion: 1 },
    },
    capture: { captureEpoch: body.capture_epoch, createPayload: body, createIntent: intent },
    upload: { state: "retryable", createAttempted: true, serverSessionId: null, serverEpoch: null, nextSequence: 0, nextOffset: 0, error: null },
  };
  const before = structuredClone(row);
  const sent = [];
  const result = await runCreateWithAttempt({
    session: row,
    persistAttempt: markAttempted,
    postCreate: async (current) => {
      const wire = createPayloadForSession(current);
      assertServerAcceptsCreate(wire);
      sent.push(JSON.stringify(wire));
      return { body: serverCreateAck("fedcba9876543210fedcba9876543210", {
        stage_policy: { format_version: 1, intent: { format_version: 1 } },
      }) };
    },
    persistResult: persistLikeWorker,
  });
  assert.deepEqual(sent, [JSON.stringify({ ...body, stage_policy: { format_version: 1 } })]);
  assert.deepEqual(sent, [JSON.stringify(before.capture.createIntent.create_json)]);
  assert.equal(result.clientRecordingId, "new-client-1");
  assert.deepEqual(result.capture, before.capture);
  assert.deepEqual(result.upload, {
    ...before.upload,
    state: "receiving",
    serverSessionId: "fedcba9876543210fedcba9876543210",
    serverEpoch: 1,
  });
});

test("an attempted new row with a missing intent cannot downgrade to legacy", () => {
  const payload = {
    client_recording_id: "new-client-2",
    capture_epoch: "new-epoch-2",
    mime_type: "audio/webm;codecs=opus",
  };
  const row = {
    clientRecordingId: payload.client_recording_id,
    endpoint: { backendId: "backend-a", stagePolicy: { knowledge: "unknown", admission: "unknown" } },
    capture: { captureEpoch: payload.capture_epoch, createPayload: payload, createIntent: null },
    upload: { createAttempted: true },
  };
  assert.throws(() => createPayloadForSession(row), { code: "intent_missing" });
  assert.throws(() => validateCreateResponseForSession({}, row), { code: "stage_policy_not_ready" });
});

test("a self-consistent intent for another recording cannot cross the session identity fence", () => {
  const intent = createCaptureIntent({
    clientRecordingId: "recording-a",
    captureEpoch: "epoch-a",
    stagePolicy: { knowledge: "known", admission: "enabled", formatVersion: 1, contractVersion: 1 },
    createJson: {
      client_recording_id: "recording-a",
      capture_epoch: "epoch-a",
      mime_type: "audio/webm;codecs=opus",
    },
  });
  const row = {
    clientRecordingId: "recording-b",
    endpoint: { backendId: "backend-a", stagePolicy: { knowledge: "known", admission: "enabled", formatVersion: 1 } },
    capture: { captureEpoch: "epoch-b", createPayload: intent.create_json, createIntent: intent },
    upload: { createAttempted: true },
  };
  assert.throws(() => createPayloadForSession(row), { code: "invalid_create_intent" });
  assert.throws(() => validateCreateResponseForSession({}, row), { code: "invalid_create_intent" });
});

test("discard releases local deletion when authorization stalls and fences the late cancel", async () => {
  let release;
  const authorization = new Promise((resolve) => { release = resolve; });
  const events = [];
  let lateCommit = 0;
  const resultPromise = runBoundedDiscardCancel({
    timeoutMs: 10,
    now: () => 0,
    cancel: async ({ isActive }) => {
      events.push("authorize");
      await authorization;
      events.push("cancel-response");
      if (isActive()) lateCommit += 1;
    },
    discard: async () => events.push("discard")
  });

  const result = await resultPromise;
  assert.equal(result.timedOut, true);
  assert.deepEqual(events, ["authorize", "discard"]);
  release();
  await new Promise((resolve) => setTimeout(resolve, 0));
  assert.deepEqual(events, ["authorize", "discard", "cancel-response"]);
  assert.equal(lateCommit, 0);
});

test("discard makes one cancel attempt after a 401 and then deletes local audio", async () => {
  const events = [];
  let attempts = 0;
  const result = await runBoundedDiscardCancel({
    timeoutMs: 50,
    now: () => 0,
    cancel: async () => {
      attempts += 1;
      events.push("cancel");
      throw Object.assign(new Error("expired"), { status: 401 });
    },
    discard: async () => events.push("discard")
  });
  assert.equal(result.cancelFinished, true);
  assert.equal(attempts, 1);
  assert.deepEqual(events, ["cancel", "discard"]);
});

test("a recovery joiner rechecks completion after a deferred PUT fails non-retryably", async () => {
  const put = deferred();
  const putStarted = deferred();
  const locks = new Map();
  const initial = session({
    capture: { status: "recording", captureComplete: false },
    upload: { state: "receiving", nextSequence: 2 }
  });
  let current = initial;
  const starts = [];
  const getSession = async () => current;
  const startUpload = async (sessionId, source) => {
    starts.push({ sessionId, source });
    return { sessionId, source };
  };
  const owner = runLockedUploadPass({
    sessionId: "client-1",
    source: "status",
    locks,
    getSession,
    startUpload,
    now: () => NOW,
    operation: async () => {
      const stale = await getSession();
      assert.equal(decideUpload(stale, NOW, { source: "status" }).action, "upload_chunks");
      putStarted.resolve();
      try {
        await put.promise;
      } catch {
        const failureSnapshot = await getSession();
        const failure = classifyUploadFailure(failureSnapshot, "upload_chunks", {
          retryable: false,
          cancelRetryable: false,
          uploadState: "failed"
        }, NOW);
        current = {
          ...failureSnapshot,
          upload: { ...failureSnapshot.upload, ...failure.patch }
        };
        assert.equal(failure.recheck, false);
        return { session: current, recheck: failure.recheck };
      }
      return { session: stale, recheck: false };
    }
  });
  await putStarted.promise;
  const joiner = runLockedUploadPass({
    sessionId: "client-1",
    source: "recovery",
    locks,
    getSession,
    startUpload,
    now: () => NOW,
    operation: () => assert.fail("the recovery caller must join the owner pass")
  });

  current = session({
    capture: { status: "complete", captureComplete: true },
    upload: { state: "receiving", nextSequence: 2 }
  });
  put.reject(new Error("409"));
  await Promise.all([owner, joiner]);

  assert.deepEqual(starts, [{ sessionId: "client-1", source: "recovery" }]);
});

test("a status joiner does not cancel an interruption after a deferred PUT failure snapshot", async () => {
  const put = deferred();
  const putStarted = deferred();
  const failureClassified = deferred();
  const releaseOwner = deferred();
  const locks = new Map();
  const initial = session({
    capture: { status: "recording", captureComplete: false, interrupted: false },
    upload: { state: "receiving", nextSequence: 2, cancelError: null, cancelSettled: false }
  });
  let current = initial;
  let classifiedFailure;
  const starts = [];
  let followUpDecision;
  const getSession = async () => current;
  const startUpload = async (sessionId, source) => {
    followUpDecision = decideUpload(current, NOW, { source });
    starts.push({ sessionId, source });
    return { sessionId, source };
  };
  const owner = runLockedUploadPass({
    sessionId: "client-1",
    source: "status",
    locks,
    getSession,
    startUpload,
    now: () => NOW,
    operation: async () => {
      const stale = await getSession();
      assert.equal(decideUpload(stale, NOW, { source: "status" }).action, "upload_chunks");
      putStarted.resolve();
      try {
        await put.promise;
      } catch {
        const failureSnapshot = await getSession();
        classifiedFailure = classifyUploadFailure(failureSnapshot, "upload_chunks", {
          retryable: false,
          cancelRetryable: false,
          uploadState: "failed"
        }, NOW);
        current = {
          ...failureSnapshot,
          upload: { ...failureSnapshot.upload, ...classifiedFailure.patch }
        };
        failureClassified.resolve();
        await releaseOwner.promise;
        return { session: current, recheck: classifiedFailure.recheck };
      }
      return { session: stale, recheck: false };
    }
  });
  await putStarted.promise;
  const joiner = runLockedUploadPass({
    sessionId: "client-1",
    source: "status",
    locks,
    getSession,
    startUpload,
    now: () => NOW,
    operation: () => assert.fail("the status caller must join the owner pass")
  });

  put.reject(new Error("409"));
  await failureClassified.promise;
  assert.equal(classifiedFailure.recheck, false);
  current = {
    ...current,
    capture: { ...current.capture, status: "interrupted", interrupted: true }
  };
  releaseOwner.resolve();
  await Promise.all([owner, joiner]);

  // An interruption never cancels by itself; the failed chunk waits for recovery
  // or an explicit Save/Cancel choice.
  assert.equal(followUpDecision, undefined);
  assert.deepEqual(starts, []);
  assert.equal(decideUpload(current, NOW, { source: "recovery" }).action, "record_interruption");
  current = { ...current, upload: { ...current.upload, interruptionRecorded: true } };
  assert.equal(decideUpload(current, NOW, { source: "recovery" }).action, "upload_chunks");
});

test("several status joiners do not retry a non-retryable healthy failure", async () => {
  const put = deferred();
  const putStarted = deferred();
  const locks = new Map();
  const initial = session({
    capture: { status: "recording", captureComplete: false },
    upload: { state: "receiving", nextSequence: 2 }
  });
  let current = initial;
  const starts = [];
  let wakeRequests = 0;
  const getSession = async () => current;
  const startUpload = async (sessionId, source) => {
    starts.push({ sessionId, source });
    return { sessionId, source };
  };
  const pass = {
    sessionId: "client-1",
    source: "status",
    locks,
    getSession,
    startUpload,
    onWait: async () => { wakeRequests += 1; },
    now: () => NOW,
    operation: async () => {
      const stale = await getSession();
      assert.equal(decideUpload(stale, NOW, { source: "status" }).action, "upload_chunks");
      putStarted.resolve();
      try {
        await put.promise;
      } catch {
        const failureSnapshot = await getSession();
        const failure = classifyUploadFailure(failureSnapshot, "upload_chunks", {
          retryable: false,
          cancelRetryable: false,
          uploadState: "failed"
        }, NOW);
        current = {
          ...failureSnapshot,
          upload: { ...failureSnapshot.upload, ...failure.patch }
        };
        return { session: current, recheck: failure.recheck };
      }
      return { session: stale, recheck: false };
    }
  };
  const owner = runLockedUploadPass(pass);
  await putStarted.promise;
  const joiners = [1, 2, 3].map(() => runLockedUploadPass({ ...pass, operation: () => assert.fail("status caller must join the owner pass") }));
  put.reject(new Error("409"));
  await Promise.all([owner, ...joiners]);

  assert.deepEqual(starts, []);
  assert.equal(wakeRequests, 0);
});

test("status joiners request a wake alarm instead of retrying before a future backoff", async () => {
  const put = deferred();
  const putStarted = deferred();
  const locks = new Map();
  const initial = session({
    capture: { status: "recording", captureComplete: false },
    upload: { state: "receiving", nextSequence: 2 }
  });
  let current = initial;
  const starts = [];
  const wakeRequests = [];
  const getSession = async () => current;
  const startUpload = async (sessionId, source) => {
    starts.push({ sessionId, source });
    return { sessionId, source };
  };
  const pass = {
    sessionId: "client-1",
    source: "status",
    locks,
    getSession,
    startUpload,
    onWait: async (decision) => { wakeRequests.push(decision); },
    now: () => NOW,
    operation: async () => {
      const stale = await getSession();
      assert.equal(decideUpload(stale, NOW, { source: "status" }).action, "upload_chunks");
      putStarted.resolve();
      try {
        await put.promise;
      } catch {
        const failureSnapshot = await getSession();
        const failure = classifyUploadFailure(failureSnapshot, "upload_chunks", {
          retryable: true,
          cancelRetryable: false,
          uploadState: "retryable"
        }, NOW);
        current = {
          ...failureSnapshot,
          upload: { ...failureSnapshot.upload, ...failure.patch }
        };
        return { session: current, recheck: failure.recheck };
      }
      return { session: stale, recheck: false };
    }
  };
  const owner = runLockedUploadPass(pass);
  await putStarted.promise;
  const joiners = [1, 2, 3].map(() => runLockedUploadPass({ ...pass, operation: () => assert.fail("status caller must join the owner pass") }));
  put.reject(new Error("503"));
  await Promise.all([owner, ...joiners]);

  assert.deepEqual(starts, []);
  assert.ok(wakeRequests.length > 0);
  assert.ok(wakeRequests.every((decision) => decision.retryAt === NOW + UPLOAD_RETRY_BACKOFF_MS));
});

test("a joiner rechecks durable state with its own source when the joined pass rejects", async () => {
  const gate = deferred();
  const started = deferred();
  const locks = new Map();
  let current = session({
    capture: { status: "recording", captureComplete: false },
    upload: { state: "receiving", nextSequence: 2 }
  });
  const starts = [];
  const getSession = async () => current;
  const startUpload = async (sessionId, source) => {
    starts.push({ sessionId, source });
    return { sessionId, source };
  };
  const pass = {
    sessionId: "client-1",
    source: "status",
    locks,
    getSession,
    startUpload,
    onWait: async () => {},
    now: () => NOW
  };
  const owner = runLockedUploadPass({
    ...pass,
    operation: async () => {
      started.resolve();
      await gate.promise;
    }
  });
  await started.promise;
  const joiner = runLockedUploadPass({
    ...pass,
    source: "recovery",
    operation: () => assert.fail("recovery caller must join the owner pass")
  });
  current = session({
    capture: { status: "complete", captureComplete: true },
    upload: { state: "receiving", nextSequence: 2 }
  });
  gate.reject(new Error("storage unavailable"));

  await assert.rejects(owner, /storage unavailable/);
  assert.deepEqual(await joiner, { sessionId: "client-1", source: "recovery" });
  assert.deepEqual(starts, [{ sessionId: "client-1", source: "recovery" }]);
  assert.equal(locks.size, 0);
});

const interrupted = (upload = {}, capture = {}) => session({
  capture: { status: "interrupted", interrupted: true, captureComplete: false, ...capture },
  upload
});

test("an interrupted capture without a choice keeps the server session open and only delivers persisted chunks", () => {
  for (const source of ["status", "recovery", "manual"]) {
    assert.deepEqual(decideUpload(interrupted({ interruptionRecorded: true }), NOW, { source }), {
      action: "upload_chunks",
      fromSequence: 2,
      throughSequence: 3
    });
    assert.deepEqual(decideUpload(interrupted({ nextSequence: 3, interruptionRecorded: true }), NOW, { source }), {
      action: "idle",
      reason: "interrupted_choice_required"
    });
    assert.deepEqual(decideUpload(interrupted({ serverSessionId: null, createAttempted: true }), NOW, { source }), {
      action: "idle",
      reason: "interrupted_choice_required"
    });
  }
  assert.equal(awaitsRecoveryChoice(interrupted()), true);
});

test("an interrupted capture records the interruption on the server before any chunk or finalize", () => {
  for (const choice of [undefined, "save"]) {
    assert.deepEqual(decideUpload(interrupted({ recoveryChoice: choice }), NOW), {
      action: "record_interruption",
      serverSessionId: "server-1",
      epoch: 1
    });
  }
  // An empty prefix has nothing to save, so it records nothing; a complete capture never does.
  assert.equal(decideUpload(interrupted({}, { chunkCount: 0 }), NOW).action, "idle");
  assert.equal(decideUpload(session({ capture: { captureComplete: true, status: "complete" } }), NOW).action, "upload_chunks");
  // Recording happens before the finalize that depends on it.
  assert.equal(decideUpload(interrupted({ recoveryChoice: "save", nextSequence: 3 }), NOW).action, "record_interruption");
  assert.equal(decideUpload(interrupted({ recoveryChoice: "save", nextSequence: 3, interruptionRecorded: true }), NOW).action, "finalize");
});

test("Save finalizes the interrupted prefix without waiting for Stop", () => {
  const recorded = { interruptionRecorded: true };
  assert.equal(decideUpload(interrupted({ recoveryChoice: "save", ...recorded }), NOW).action, "upload_chunks");
  assert.equal(decideUpload(interrupted({ recoveryChoice: "save", nextSequence: 3, ...recorded }), NOW).action, "finalize");
  assert.equal(decideUpload(interrupted({ recoveryChoice: "save", nextSequence: 3, finalizeSubmitted: true, ...recorded }), NOW).action, "poll_receipt");
  assert.deepEqual(decideUpload(interrupted({ recoveryChoice: "save", serverSessionId: null, createAttempted: true }), NOW), {
    action: "create_session"
  });
  assert.equal(decideUpload(interrupted({ recoveryChoice: "save", nextSequence: 3, retryAt: NOW + 1, ...recorded }), NOW).action, "wait");
  assert.deepEqual(decideUpload(interrupted({ recoveryChoice: "save" }, { chunkCount: 0 }), NOW), {
    action: "idle",
    reason: "nothing_to_save"
  });
  assert.equal(awaitsRecoveryChoice(interrupted({ recoveryChoice: "save" })), false);
});

test("Save upload failures retry as uploads, not as cancellations", () => {
  const failure = classifyUploadFailure(interrupted({ recoveryChoice: "save" }), "finalize", {
    retryable: true,
    cancelRetryable: true,
    uploadState: "retryable"
  }, NOW);
  assert.deepEqual(failure, {
    patch: { state: "retryable", retryAt: NOW + UPLOAD_RETRY_BACKOFF_MS, cancelRetryAt: null },
    recordCancelError: false,
    alarmDelay: UPLOAD_RETRY_BACKOFF_MS,
    recheck: false
  });
});

test("recovery choices are validated against the retained capture", () => {
  assert.deepEqual(decideRecoveryChoice(interrupted(), "save"), { ok: true });
  assert.deepEqual(decideRecoveryChoice(interrupted(), "cancel"), { ok: true });
  // The first committed choice wins: repeating it is allowed, the other one is refused.
  assert.deepEqual(decideRecoveryChoice(interrupted({ recoveryChoice: "cancel" }), "cancel"), { ok: true });
  assert.deepEqual(decideRecoveryChoice(interrupted({ recoveryChoice: "save" }), "save"), { ok: true });
  assert.deepEqual(decideRecoveryChoice(interrupted({ recoveryChoice: "cancel" }), "save"), { ok: false, code: "already_canceling" });
  assert.deepEqual(decideRecoveryChoice(interrupted(), "delete"), { ok: false, code: "invalid_choice" });
  assert.deepEqual(decideRecoveryChoice(session(), "save"), { ok: false, code: "not_interrupted" });
  assert.deepEqual(decideRecoveryChoice(interrupted({ cancelSettled: true }), "save"), { ok: false, code: "already_canceled" });
  assert.deepEqual(decideRecoveryChoice(interrupted({ cleaned: true }), "cancel"), { ok: false, code: "already_saved" });
  assert.deepEqual(decideRecoveryChoice(interrupted({}, { chunkCount: 0 }), "save"), { ok: false, code: "nothing_to_save" });
  // Cancel never overrides a committed Save, before or after the finalize is sent.
  for (const finalizeSubmitted of [false, true]) {
    assert.deepEqual(decideRecoveryChoice(interrupted({ recoveryChoice: "save", finalizeSubmitted }), "cancel"), {
      ok: false,
      code: "already_saving"
    });
  }
  assert.equal(awaitsRecoveryChoice(interrupted({ cancelSettled: true })), false);
  assert.equal(awaitsRecoveryChoice(interrupted({ recoveryChoice: "cancel" })), false);
});

test("an empty interrupted capture still waits for a choice that can only cancel", () => {
  const empty = (upload = {}) => interrupted(upload, { chunkCount: 0 });
  // A known or uncertain server session keeps Cancel available; Save is refused.
  assert.equal(awaitsRecoveryChoice(empty()), true);
  assert.equal(awaitsRecoveryChoice(empty({ serverSessionId: null, createAttempted: true })), true);
  assert.deepEqual(decideRecoveryChoice(empty(), "cancel"), { ok: true });
  assert.deepEqual(decideRecoveryChoice(empty(), "save"), { ok: false, code: "nothing_to_save" });
  // With nothing on the server and nothing recorded there is no choice to make.
  assert.equal(awaitsRecoveryChoice(empty({ serverSessionId: null, createAttempted: false })), false);
  // The chosen Cancel is sent for an empty prefix.
  assert.equal(decideUpload(empty({ recoveryChoice: "cancel" }), NOW).action, "cancel");
});

test("Retry stays available for a chosen Cancel that has not settled", () => {
  const view = (capture, upload) => ({ capture, upload });
  const waiting = { status: "interrupted", interrupted: true, captureComplete: false };
  assert.equal(canRetryUpload(view(waiting, { recoveryChoice: "cancel", cancelSettled: false, cleaned: false })), true);
  assert.equal(canRetryUpload(view(waiting, { recoveryChoice: "cancel", cancelSettled: true, cleaned: false })), false);
  assert.equal(canRetryUpload(view(waiting, { recoveryChoice: "save", cleaned: false })), true);
  assert.equal(canRetryUpload(view(waiting, { recoveryChoice: null, cleaned: false })), false);
  assert.equal(canRetryUpload(view({ status: "complete", captureComplete: true }, { cleaned: false })), true);
  assert.equal(canRetryUpload(view({ status: "complete", captureComplete: true }, { cleaned: true })), false);
});

test("a too_late cancel settles only when the server session is canceled", () => {
  assert.equal(cancelTooLateOutcome({ state: "canceled" }), "settled");
  for (const state of ["finalizing", "archived", "ready"]) {
    assert.equal(cancelTooLateOutcome({ state }), "saved_remotely");
  }
  assert.equal(cancelTooLateOutcome(null), "saved_remotely");
});

test("interruption codes are limited to the server-accepted set", () => {
  assert.equal(interruptionCodeFor({ code: "source_ended" }), "source_ended");
  assert.equal(interruptionCodeFor({ code: "owner_restarted" }), "owner_restarted");
  assert.equal(interruptionCodeFor({ code: "local_quota" }), "local_quota");
  assert.equal(interruptionCodeFor({ code: "quota_exceeded" }), "unknown");
  // A recorder error event carries a DOMException with a numeric legacy code.
  assert.equal(interruptionCodeFor(new DOMException("boom", "EncodingError")), "unknown");
  assert.equal(interruptionCodeFor(recorderFailure(new DOMException("boom", "EncodingError"))), "recorder_error");
  assert.equal(interruptionCodeFor(recorderFailure(undefined)), "recorder_error");
  assert.equal(interruptionCodeFor(new DOMException("boom", "NotSupportedError")), "unknown");
  assert.equal(interruptionCodeFor(null), "unknown");
});

test("an interrupted capture holds its server context until Cancel settles, even with zero bytes", () => {
  const interrupted = (upload) => session({ capture: { status: "interrupted", interrupted: true, chunkCount: 0 }, upload });
  assert.equal(holdsRemoteSession(interrupted({ serverSessionId: "rec-1" })), true);
  assert.equal(holdsRemoteSession(interrupted({ serverSessionId: null, createAttempted: true })), true);
  assert.equal(holdsRemoteSession(interrupted({ serverSessionId: "rec-1", recoveryChoice: "cancel" })), true);
  assert.equal(holdsRemoteSession(interrupted({ serverSessionId: "rec-1", cancelSettled: true })), false);
  assert.equal(holdsRemoteSession(interrupted({ serverSessionId: "rec-1", receipt: { id: "r" }, cleaned: true })), false);
  assert.equal(holdsRemoteSession(interrupted({ serverSessionId: null, createAttempted: false })), false);
  assert.equal(holdsRemoteSession(session({ capture: { status: "complete", chunkCount: 0 }, upload: { serverSessionId: "rec-1" } })), false);
});

test("Stop never overwrites a source loss committed between its read and its write", () => {
  assert.deepEqual(stoppingPatch({ status: "recording", interrupted: false }), { status: "stopping" });
  // The write transaction sees the row the source-end write already changed.
  const lost = { status: "interrupted", interrupted: true, interruptionCode: "source_ended" };
  assert.equal(stoppingPatch(lost), null);
  assert.equal(stoppingPatch({ ...lost, status: "recording" }), null);
  assert.equal(stoppingPatch({ status: "complete", interrupted: false }), null);
});

test("owner loss keeps the interruption reason that is already recorded", () => {
  const kept = ownerLostPatch(
    { status: "stopping", interrupted: true, interruptionCode: "source_ended", persistenceError: "tab closed" },
    "owner gone"
  );
  assert.equal(kept.interruptionCode, "source_ended");
  assert.equal(kept.persistenceError, "tab closed");
  assert.equal(kept.status, "interrupted");
  assert.equal(kept.interrupted, true);
  const fresh = ownerLostPatch({ status: "recording", interrupted: false }, "owner gone");
  assert.equal(fresh.interruptionCode, "owner_restarted");
  assert.equal(fresh.persistenceError, "owner gone");
});
