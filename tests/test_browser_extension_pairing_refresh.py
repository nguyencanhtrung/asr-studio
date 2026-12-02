"""Native Chrome regressions for late extension capability probes."""

from __future__ import annotations

import time
from contextlib import suppress

import pytest
from playwright.sync_api import expect
from test_browser_extension_capture import (
    NativePopup,
    _local_capture_row,
    _pair_again_code,
    _status,
)

from asr_studio import extension_routes
from asr_studio.processing import set_processing_stage_gate
from asr_studio.storage import initialize

pytest_plugins = ("test_browser_extension_capture",)
pytestmark = pytest.mark.browser

TRUSTED_CONTEXTS = "asr-extension-production-v1:trusted-contexts"
ACTIVE_CONTEXT = "asr-extension-production-v1:active-context"
CONFIGURED_SERVER_URL = "asr-extension-production-v1:configured-server-url"


def _storage(page):
    return page.evaluate(
        """async keys => chrome.storage.local.get(keys)""",
        [TRUSTED_CONTEXTS, ACTIVE_CONTEXT, CONFIGURED_SERVER_URL],
    )


def _close_worker(context, worker):
    cdp = context.browser.new_browser_cdp_session()
    try:
        target = next(
            item
            for item in cdp.send("Target.getTargets")["targetInfos"]
            if item["type"] == "service_worker" and item["url"] == worker.url
        )
        cdp.send("Target.closeTarget", {"targetId": target["targetId"]})
    finally:
        cdp.detach()


def _hold_startup_probe(context, worker, control, requests, *, expected_admission=None):
    requests.release_capabilities.clear()
    requests.stall_capabilities = 1
    before = sum(path.endswith("/capabilities") for _method, path in requests)
    _close_worker(context, worker)
    control.reload()
    deadline = time.monotonic() + 10
    while time.monotonic() < deadline:
        current = sum(path.endswith("/capabilities") for _method, path in requests)
        if current > before:
            active = next(item for item in context.service_workers if item.url == worker.url)
            active.evaluate(
                """expectedAdmission => {
                    const observed = {bodyRead: false, pending: 0, operations: 0};
                    globalThis.__pairingProbeObservation = observed;
                    const readText = Response.prototype.text;
                    Response.prototype.text = function (...args) {
                        const result = Reflect.apply(readText, this, args);
                        if (!new URL(this.url).pathname.endsWith('/capabilities')) return result;
                        return result.then(text => {
                            const body = JSON.parse(text);
                            if (
                                expectedAdmission === null ||
                                body?.features?.stage_policy?.admission?.state === expectedAdmission
                            ) {
                                observed.bodyRead = true;
                            }
                            return text;
                        });
                    };
                    for (const name of ['get', 'set']) {
                        const original = chrome.storage.local[name];
                        chrome.storage.local[name] = function (...args) {
                            observed.pending += 1;
                            observed.operations += 1;
                            try {
                                return Reflect.apply(original, chrome.storage.local, args)
                                    .finally(() => { observed.pending -= 1; });
                            } catch (error) {
                                observed.pending -= 1;
                                throw error;
                            }
                        };
                    }
                }""",
                expected_admission,
            )
            return active
        control.wait_for_timeout(50)
    raise AssertionError(f"startup capability probe was not held: {requests}")


def _settle_startup_probe(worker):
    # Observe the real response consumption and actual Chrome storage promises.
    # A fixed delay could assert before the late writer reached durable storage.
    receipt = worker.evaluate(
        """async () => {
            const state = globalThis.__pairingProbeObservation;
            const deadline = Date.now() + 10000;
            while (Date.now() < deadline) {
                if (state.bodyRead && state.pending === 0) return {...state};
                await new Promise(resolve => setTimeout(resolve, 10));
            }
            throw new Error('Startup probe did not settle: ' + JSON.stringify(state));
        }"""
    )
    assert receipt["bodyRead"] and receipt["pending"] == 0
    assert receipt["operations"] > 0


def _local_chunk_count(page, recording_id):
    return page.evaluate(
        """async id => {
        const db = await new Promise((resolve, reject) => {
            const request = indexedDB.open('asr-extension-production-v1');
            request.onsuccess = () => resolve(request.result);
            request.onerror = () => reject(request.error);
        });
        return await new Promise((resolve, reject) => {
            const range = IDBKeyRange.bound([id, 0], [id, Number.MAX_SAFE_INTEGER]);
            const request = db.transaction('chunks').objectStore('chunks')
                .index('bySessionSequence').count(range);
            request.onsuccess = () => { db.close(); resolve(request.result); };
            request.onerror = () => { db.close(); reject(request.error); };
        });
    }""",
        recording_id,
    )


def _assert_unpaired(page, server_url):
    storage = _storage(page)
    assert storage[TRUSTED_CONTEXTS] in (None, {})
    assert storage[ACTIVE_CONTEXT] is None
    status = _status(page)
    assert status["connection"]
    assert status["connection"]["serverUrl"] == server_url
    assert status["connection"]["paired"] is False
    return storage, status


def _capability_state(admission):
    return {
        "contract_version": 1,
        "format_version": 1,
        "supported": True,
        "admission": {
            "state": admission,
            "reason": None if admission == "enabled" else "late-refresh-test",
            "format_version": 1,
        },
    }


@pytest.mark.parametrize("failed_probe", [False, True], ids=["success", "rejected"])
def test_late_startup_probe_cannot_restore_cleared_pairing(
    capture_server, paired_capture, monkeypatch, failed_probe
):
    _settings, url, requests, _tls = capture_server
    context, worker, _operator, control, _tab = paired_capture

    probe = _hold_startup_probe(context, worker, control, requests)
    if failed_probe:
        monkeypatch.setattr(
            extension_routes,
            "EXTENSION_API_VERSION",
            extension_routes.EXTENSION_API_VERSION + 1,
        )
    try:
        response = control.evaluate(
            """async () => chrome.runtime.sendMessage({target:'worker',type:'CLEAR_PAIRING'})"""
        )
        assert response == {"ok": True, "connection": {"paired": False}}
        _assert_unpaired(control, url)

        requests.release_capabilities.set()
        requests.stall_capabilities = 0
        _settle_startup_probe(probe)
        _assert_unpaired(control, url)
    finally:
        requests.release_capabilities.set()
        requests.stall_capabilities = 0


def test_unapplied_capability_refresh_blocks_first_create_and_keeps_credential(
    capture_server, paired_capture
):
    settings, url, requests, _tls = capture_server
    context, _worker, operator, control, tab = paired_capture
    # A fresh install is enabled; model the upgrade state that waits for the operator.
    initialize(settings.data_dir)
    set_processing_stage_gate(settings.data_dir, admission="disabled", reason="execution_not_ready")
    before = _storage(control)
    active = before[ACTIVE_CONTEXT]
    old_context = before[TRUSTED_CONTEXTS][active]
    old_token = old_context["deviceToken"]
    old_backend = old_context["binding"]["backendId"]
    old_server = old_context["binding"]["serverUrl"]

    # Emulate a valid paired predecessor that did not advertise stage_policy.
    control.evaluate(
        """async ({contextsKey, activeKey}) => {
            const stored = await chrome.storage.local.get([contextsKey]);
            const contexts = {...(stored[contextsKey] || {})};
            contexts[activeKey] = {
                ...contexts[activeKey],
                binding: {
                    ...contexts[activeKey].binding,
                    stagePolicy: {
                        knowledge: 'absent', admission: 'legacy',
                        contractVersion: null, formatVersion: null, reason: 'feature_absent'
                    }
                }
            };
            await chrome.storage.local.set({[contextsKey]: contexts});
            return contexts[activeKey];
        }""",
        {"contextsKey": TRUSTED_CONTEXTS, "activeKey": active},
    )
    predecessor = _storage(control)[TRUSTED_CONTEXTS][active]
    assert predecessor["deviceToken"] == old_token
    assert predecessor["binding"]["stagePolicy"]["knowledge"] == "absent"

    replacement_web_url = f"{url}/upgraded-web"
    requests.capabilities_web_url = replacement_web_url
    advertised = operator.evaluate(
        """async () => (await (await fetch('/api/extension/v1/capabilities')).json())"""
    )
    assert advertised["web_url"] == replacement_web_url
    assert advertised["features"]["stage_policy"]["format_version"] == 1
    assert advertised["features"]["stage_policy"]["admission"]["state"] == "disabled"

    popup = NativePopup(context, tab)
    try:
        popup.click("#start-button")
        popup.wait_text("#capture-state", "Recording")
        popup.close()
        popup = None

        session = None
        deadline = time.monotonic() + 15
        while time.monotonic() < deadline:
            sessions = _status(control)["sessions"]
            session = sessions[0] if sessions else None
            if session and session["capture"]["chunkCount"] > 0:
                break
            control.wait_for_timeout(100)
        assert session and session["capture"]["chunkCount"] > 0, session
        # Observe the upload attempt's own durable result: its pre-create
        # capability refresh ran and rejected the first create locally.
        row = None
        deadline = time.monotonic() + 30
        while time.monotonic() < deadline:
            row = _local_capture_row(control, session["id"])
            if row["upload"].get("state") == "needs_attention":
                break
            control.wait_for_timeout(100)
        assert row["upload"]["state"] == "needs_attention", row["upload"]
        assert row["upload"]["error"]["code"] == "stage_policy_not_ready", row["upload"]
        assert row["upload"]["createAttempted"] is False
        assert requests.create_bodies == []
        assert not any(
            method == "POST" and path == "/api/extension/v1/recording-sessions"
            for method, path in requests
        )
        # The captured bytes stay on this device.
        assert row["capture"]["chunkCount"] > 0 and row["capture"]["totalBytes"] > 0
        assert _local_chunk_count(control, session["id"]) >= row["capture"]["chunkCount"]
        expect(control.locator(f'[data-session-id="{session["id"]}"] .error')).to_contain_text(
            "ask the server administrator to enable it"
        )

        after = _storage(control)
        current = after[TRUSTED_CONTEXTS][after[ACTIVE_CONTEXT]]
        assert current["deviceToken"] == old_token
        assert current["binding"]["backendId"] == old_backend
        assert current["binding"]["serverUrl"] == old_server
        assert current["binding"]["webUrl"] == old_context["binding"]["webUrl"]
    finally:
        if popup is not None:
            with suppress(Exception):
                popup.close()
        try:
            stop = control.locator("#stop-button")
            if stop.is_visible(timeout=1000):
                stop.click(timeout=1000)
        except Exception:
            pass


def test_late_startup_probe_cannot_restore_after_server_url_change(capture_server, paired_capture):
    _settings, url, requests, _tls = capture_server
    context, worker, _operator, control, _tab = paired_capture
    replacement_url = f"{url}/replacement"

    probe = _hold_startup_probe(context, worker, control, requests)
    try:
        response = control.evaluate(
            """async serverUrl => chrome.runtime.sendMessage({
                target:'worker', type:'SET_SERVER_URL', serverUrl
            })""",
            replacement_url,
        )
        assert response == {
            "ok": True,
            "connection": {"serverUrl": replacement_url, "paired": False},
        }
        storage = _storage(control)
        assert storage[TRUSTED_CONTEXTS] in (None, {})
        assert storage[ACTIVE_CONTEXT] is None
        assert storage[CONFIGURED_SERVER_URL] == replacement_url
        status = _status(control)
        assert status["connection"] == {
            "serverUrl": replacement_url,
            "paired": False,
            "prototype": False,
        }

        requests.release_capabilities.set()
        requests.stall_capabilities = 0
        _settle_startup_probe(probe)
        storage = _storage(control)
        assert storage[TRUSTED_CONTEXTS] in (None, {})
        assert storage[ACTIVE_CONTEXT] is None
        assert _status(control)["connection"] == {
            "serverUrl": replacement_url,
            "paired": False,
            "prototype": False,
        }
    finally:
        requests.release_capabilities.set()
        requests.stall_capabilities = 0


@pytest.mark.parametrize("failed_probe", [False, True], ids=["success", "rejected"])
def test_late_same_endpoint_probe_cannot_update_repaired_context(
    capture_server, paired_capture, monkeypatch, failed_probe
):
    _settings, url, requests, _tls = capture_server
    context, worker, operator, control, _tab = paired_capture
    before = _storage(control)
    active = before[ACTIVE_CONTEXT]
    old_context = before[TRUSTED_CONTEXTS][active]
    baseline_admission = old_context["binding"]["stagePolicy"]["admission"]
    replacement_admission = "disabled" if baseline_admission == "enabled" else "enabled"
    capability_state = {"admission": baseline_admission}

    monkeypatch.setattr(
        extension_routes,
        "processing_stage_capabilities",
        lambda _data_dir: _capability_state(capability_state["admission"]),
    )
    probe = _hold_startup_probe(
        context, worker, control, requests, expected_admission=replacement_admission
    )
    try:
        record_id = operator.evaluate(
            "async () => (await (await fetch('/api/extension/devices')).json()).devices[0].id"
        )
        code = _pair_again_code(operator, record_id)
        response = control.evaluate(
            """async ({serverUrl, code}) => chrome.runtime.sendMessage({
                target:'worker', type:'PAIR', serverUrl, code
            })""",
            {"serverUrl": url, "code": code},
        )
        assert response["ok"] is True
        assert response["connection"]["paired"] is True

        paired = _storage(control)
        paired_context = paired[TRUSTED_CONTEXTS][paired[ACTIVE_CONTEXT]]
        replacement_token = paired_context["deviceToken"]
        assert replacement_token != old_context["deviceToken"]
        assert paired_context["binding"]["stagePolicy"]["admission"] == baseline_admission

        # The held request was issued by the old credential. Give it a visibly
        # different capability state before allowing its response to settle.
        capability_state["admission"] = replacement_admission
        api_version = extension_routes.EXTENSION_API_VERSION
        if failed_probe:
            monkeypatch.setattr(extension_routes, "EXTENSION_API_VERSION", api_version + 1)
        requests.release_capabilities.set()
        requests.stall_capabilities = 0
        _settle_startup_probe(probe)
        if failed_probe:
            monkeypatch.setattr(extension_routes, "EXTENSION_API_VERSION", api_version)

        after = _storage(control)
        current = after[TRUSTED_CONTEXTS][after[ACTIVE_CONTEXT]]
        assert current["deviceToken"] == replacement_token
        assert current["binding"]["stagePolicy"]["admission"] == baseline_admission
        status = _status(control)
        assert status["connection"]["paired"] is True
        assert status["compatibilityError"] is None
    finally:
        requests.release_capabilities.set()
        requests.stall_capabilities = 0
