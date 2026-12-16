"""Native Chrome client against a disposable production ASR Studio server.

Synthetic tab and microphone tones exercise browser capture, not physical devices.
The optional permission dialog is approved only in this test's disposable Xvfb.
"""

from __future__ import annotations

import asyncio
import base64
import ctypes
import hashlib
import json
import math
import os
import socket
import sqlite3
import subprocess
import sys
import threading
import time
import uuid
import wave
from contextlib import nullcontext, suppress
from itertools import product
from pathlib import Path
from zipfile import ZipFile

import numpy as np
import pytest
import uvicorn
from fake_chatgpt import FakeChatGPTAdapter
from fastapi.responses import JSONResponse
from native_processing_helpers import (
    hold_derivative_normalization,
    processing_settings,
    synthetic_processing_worker,
)
from playwright.sync_api import expect, sync_playwright

from asr_studio.app import create_app
from asr_studio.auth import AuthStore
from asr_studio.config import Settings
from asr_studio.extension_auth import EXTENSION_ID
from asr_studio.notes_document import PROMPT_VERSION, SCHEMA_VERSION
from asr_studio.processing import set_processing_stage_gate
from asr_studio.storage import database_path, initialize

pytestmark = pytest.mark.browser
ROOT = Path(__file__).parents[1]


class RequestLog(list):
    fail_create_responses = False
    cancel_not_found = False
    reject_recording_requests = False
    hide_stage_policy = False

    def __init__(self):
        super().__init__()
        self.capabilities_web_url = None
        self.create_bodies = []
        self.create_capability_reads = []
        self.hidden_stage_policy_reads = 0
        self.stall_capabilities = 0
        self.release_capabilities = threading.Event()


def _approve_host_permission(page, server_url: str) -> None:
    """Accept Chrome's host-permission prompt, retrying presses that reached the page."""
    assert os.environ.get("ASR_EXTENSION_DISPOSABLE_XVFB") == "1"
    # A press sent before the prompt opens reaches the page; Tab then Return can activate a
    # page button and dismiss the prompt. The page swallows such presses and they are resent.
    page.evaluate("""() => {
        window.__promptKeys = 0;
        window.__swallowKey = (event) => {
            window.__promptKeys += 1;
            event.preventDefault();
            event.stopImmediatePropagation();
        };
        addEventListener('keydown', window.__swallowKey, true);
    }""")
    granted = "origin => chrome.permissions.contains({origins: [origin + '/*']})"
    try:
        for _ in range(10):
            time.sleep(1)
            seen = page.evaluate("window.__promptKeys")
            _press_tab_return()
            if page.evaluate("window.__promptKeys") == seen:
                break
        for _ in range(50):
            if page.evaluate(granted, server_url):
                return
            time.sleep(0.1)
        raise AssertionError(f"host permission for {server_url} was not granted")
    finally:
        page.evaluate("removeEventListener('keydown', window.__swallowKey, true)")


def _press_tab_return() -> None:
    x11 = ctypes.CDLL("libX11.so.6")
    xtst = ctypes.CDLL("libXtst.so.6")
    x11.XOpenDisplay.restype = ctypes.c_void_p
    x11.XOpenDisplay.argtypes = [ctypes.c_char_p]
    x11.XStringToKeysym.restype = ctypes.c_ulong
    x11.XStringToKeysym.argtypes = [ctypes.c_char_p]
    x11.XKeysymToKeycode.restype = ctypes.c_uint
    x11.XKeysymToKeycode.argtypes = [ctypes.c_void_p, ctypes.c_ulong]
    xtst.XTestFakeKeyEvent.argtypes = [ctypes.c_void_p, ctypes.c_uint, ctypes.c_int, ctypes.c_ulong]
    x11.XFlush.argtypes = [ctypes.c_void_p]
    x11.XCloseDisplay.argtypes = [ctypes.c_void_p]
    display = x11.XOpenDisplay(os.environ["DISPLAY"].encode())
    assert display
    try:
        for key in (b"Tab", b"Return"):
            code = x11.XKeysymToKeycode(display, x11.XStringToKeysym(key))
            xtst.XTestFakeKeyEvent(display, code, 1, 0)
            xtst.XTestFakeKeyEvent(display, code, 0, 0)
            x11.XFlush(display)
            time.sleep(0.2)
    finally:
        x11.XCloseDisplay(display)


def _tone(path):
    rate = 48000
    samples = (np.sin(np.arange(rate * 30) * (2 * math.pi * 440 / rate)) * 7200).astype("<i2")
    with wave.open(str(path), "wb") as audio:
        audio.setnchannels(1)
        audio.setsampwidth(2)
        audio.setframerate(rate)
        audio.writeframes(samples.tobytes())


@pytest.fixture(scope="module")
def capture_client(tmp_path_factory):
    if os.environ.get("ASR_RUN_EXTENSION_TESTS") != "1":
        pytest.skip("set ASR_RUN_EXTENSION_TESTS=1 for native extension capture")
    directory = tmp_path_factory.mktemp("production-client")
    bundle = directory / "client.zip"
    subprocess.run(
        [sys.executable, str(ROOT / "scripts/bundle-extension.py"), "--output", str(bundle)],
        check=True,
        capture_output=True,
        timeout=20,
    )
    client = directory / "unpacked"
    with ZipFile(bundle) as archive:
        archive.extractall(client)
    return client


@pytest.fixture(params=["loopback", "https"])
def capture_server(tmp_path, request):
    if os.environ.get("ASR_RUN_EXTENSION_TESTS") != "1":
        pytest.skip("set ASR_RUN_EXTENSION_TESTS=1 for native extension capture")
    assert os.environ.get("ASR_EXTENSION_DISPOSABLE_XVFB") == "1", "use disposable xvfb-run"
    assert os.environ.get("DISPLAY"), "native extension test requires Xvfb"
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    sock.listen()
    port = sock.getsockname()[1]
    tls = request.param == "https"
    url = f"https://asr-native.test:{port}" if tls else f"http://127.0.0.1:{port}"
    failure = getattr(request.node, "callspec", None)
    quota = 128 * 1024 if failure and failure.params.get("failure") == "quota" else 512 * 1024**2
    settings = Settings(
        data_dir=tmp_path / "data",
        auth_dir=tmp_path / "auth",
        public_url=url,
        extension_max_staging_bytes=quota,
    )
    adapter = FakeChatGPTAdapter()
    if request.node.name.startswith(
        ("test_native_capture_runs_transcript_and_notes", "test_native_stage_matrix")
    ):
        settings = processing_settings(settings, tmp_path, adapter)
    app = create_app(settings, chatgpt_adapter=adapter)
    requests = RequestLog()
    transient_status = failure.params.get("transient_status") if failure else None
    activation_status = failure.params.get("activation_status") if failure else None
    activation_after = failure.params.get("activation_after", 0) if failure else 0
    activation_requests = 0
    # Chromium can transparently retry the first HTTP 408 before fetch sees it.
    transient_remaining = 2 if transient_status == 408 else 1

    @app.middleware("http")
    async def record_requests(request, call_next):
        nonlocal transient_remaining, activation_requests
        requests.append((request.method, request.url.path))
        if request.method == "POST" and request.url.path == "/api/extension/v1/recording-sessions":
            requests.create_bodies.append(json.loads((await request.body()).decode("utf-8")))
            requests.create_capability_reads.append(requests.hidden_stage_policy_reads)
        if request.url.path == "/api/extension/v1/session":
            activation_requests += 1
            if activation_status and activation_requests > activation_after:
                return JSONResponse({"error": {"code": "temporary"}}, status_code=activation_status)
        if request.url.path == "/api/extension/v1/capabilities" and requests.stall_capabilities:
            requests.stall_capabilities -= 1
            await asyncio.to_thread(requests.release_capabilities.wait)
        if (
            transient_status
            and transient_remaining > 0
            and request.method == "PUT"
            and "/chunks/" in request.url.path
        ):
            transient_remaining -= 1
            return JSONResponse({"error": {"code": "temporary"}}, status_code=transient_status)
        if requests.reject_recording_requests and request.url.path.startswith(
            "/api/extension/v1/recording-sessions"
        ):
            return JSONResponse({"error": {"code": "conflict"}}, status_code=409)
        if requests.cancel_not_found and request.url.path.endswith("/cancel"):
            # The server hides a session from another device's owner behind this 404.
            return JSONResponse({"error": {"code": "recording_not_found"}}, status_code=404)
        response = await call_next(request)
        if request.url.path == "/api/extension/v1/capabilities" and (
            requests.hide_stage_policy or requests.capabilities_web_url is not None
        ):
            # Keep the API/backend/bearer identity fixed while allowing native
            # tests to emulate a changed public web URL in a fresh capability reply.
            payload = json.loads(b"".join([part async for part in response.body_iterator]))
            if requests.capabilities_web_url is not None:
                payload["web_url"] = requests.capabilities_web_url
            if requests.hide_stage_policy:
                payload["features"].pop("stage_policy")
                requests.hidden_stage_policy_reads += 1
            return JSONResponse(payload, status_code=response.status_code)
        if (
            requests.fail_create_responses
            and request.method == "POST"
            and request.url.path == "/api/extension/v1/recording-sessions"
        ):
            return JSONResponse({"error": {"code": "temporary"}}, status_code=503)
        return response

    ssl = {}
    if tls:
        key, cert = tmp_path / "key.pem", tmp_path / "cert.pem"
        subprocess.run(
            [
                "openssl",
                "req",
                "-x509",
                "-newkey",
                "rsa:2048",
                "-nodes",
                "-days",
                "1",
                "-subj",
                "/CN=asr-native.test",
                "-addext",
                "subjectAltName=DNS:asr-native.test",
                "-keyout",
                str(key),
                "-out",
                str(cert),
            ],
            check=True,
            capture_output=True,
            timeout=20,
        )
        ssl = {"ssl_keyfile": str(key), "ssl_certfile": str(cert)}
    server = uvicorn.Server(uvicorn.Config(app, log_config=None, log_level="warning", **ssl))
    thread = threading.Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
    thread.start()
    deadline = time.monotonic() + 10
    while not server.started and time.monotonic() < deadline:
        time.sleep(0.025)
    assert server.started
    try:
        yield settings, url, requests, tls
    finally:
        server.should_exit = True
        thread.join(timeout=10)
        sock.close()
        assert not thread.is_alive()


def _status(page):
    return page.evaluate(
        "async () => (await chrome.runtime.sendMessage({target:'worker',type:'GET_STATUS'})).status"
    )


def _local_capture_row(page, recording_id):
    return page.evaluate(
        """async id => {
        const db = await new Promise((resolve, reject) => {
            const request = indexedDB.open('asr-extension-production-v1');
            request.onsuccess = () => resolve(request.result);
            request.onerror = () => reject(request.error);
        });
        return await new Promise((resolve, reject) => {
            const request = db.transaction('sessions').objectStore('sessions').get(id);
            request.onsuccess = () => { db.close(); resolve(request.result); };
            request.onerror = () => { db.close(); reject(request.error); };
        });
    }""",
        recording_id,
    )


def _native_processing(page, meeting_id):
    return page.evaluate(
        """async id => {
            const response = await fetch(`/api/meetings/${id}/processing`);
            if (response.status === 404) return null;
            if (!response.ok) throw new Error(await response.text());
            return await response.json();
        }""",
        meeting_id,
    )


def _configure_native_recipe(operator, recipe):
    asr, diarization, notes = recipe
    operator.evaluate(
        """async ({asr, diarization, notes}) => {
            const preferences = await fetch('/api/processing-preferences', {
                method: 'PUT', headers: {'Content-Type': 'application/json'},
                body: JSON.stringify({
                    asr_choice: 'auto', asr_language: 'vi', notes_provider: 'chatgpt',
                    notes_model: 'gpt-6.1-sol', notes_reasoning_effort: 'high',
                    notes_output_language: 'en'
                })
            });
            if (!preferences.ok) throw new Error(await preferences.text());
            return true;
        }""",
        {"asr": asr, "diarization": diarization, "notes": notes},
    )
    return _set_native_stage_policy(operator, recipe)


def _set_native_stage_policy(operator, recipe):
    asr, diarization, notes = recipe
    return operator.evaluate(
        """async ({asr, diarization, notes}) => {
            const current = await fetch('/api/processing-stage-policy/v1');
            if (!current.ok) throw new Error(await current.text());
            const saved = await current.json();
            const stage = await fetch('/api/processing-stage-policy/v1', {
                method: 'PUT',
                headers: {'Content-Type': 'application/json'},
                body: JSON.stringify({
                    expected_preference_version: saved.preference_version,
                    format_version: 1, asr, diarization, notes
                })
            });
            if (!stage.ok) throw new Error(await stage.text());
            return await stage.json();
        }""",
        {"asr": asr, "diarization": diarization, "notes": notes},
    )


def _wait_native_processing(operator, meeting_id, predicate, timeout=90):
    deadline = time.monotonic() + timeout
    state = None
    while time.monotonic() < deadline:
        state = _native_processing(operator, meeting_id)
        if state is not None and predicate(state):
            return state
        operator.wait_for_timeout(150)
    raise AssertionError(f"processing did not reach the expected state: {state}")


def _pair_again_code(operator, record_id):
    return operator.evaluate(
        """async recordId => {
            const response = await fetch('/api/extension/pairing-codes', {
                method: 'POST',
                headers: {'Content-Type': 'application/json'},
                body: JSON.stringify({device_lifetime: 'never', device_record_id: recordId})
            });
            if (!response.ok) throw new Error(`pair-again ${response.status}`);
            return (await response.json()).code;
        }""",
        record_id,
    )


class NativePopup:
    """Attach to Chrome's action popup, which Playwright does not expose as a Page."""

    def __init__(self, context, tab):
        self.tab = tab
        tab.bring_to_front()
        self.cdp = context.browser.new_browser_cdp_session()
        targets = self.cdp.send(
            "Target.getTargets", {"filter": [{"type": "tab", "exclude": False}]}
        )["targetInfos"]
        target = next(item for item in targets if item["type"] == "tab" and item["url"] == tab.url)
        self.cdp.send(
            "Extensions.triggerAction", {"id": EXTENSION_ID, "targetId": target["targetId"]}
        )
        deadline = time.monotonic() + 10
        popup = None
        while popup is None and time.monotonic() < deadline:
            popup = next(
                (
                    item
                    for item in self.cdp.send("Target.getTargets")["targetInfos"]
                    if item["url"] == f"chrome-extension://{EXTENSION_ID}/popup.html"
                ),
                None,
            )
            tab.wait_for_timeout(50)
        assert popup is not None, "native action popup did not open"
        self.target_id = popup["targetId"]
        self.session_id = self.cdp.send(
            "Target.attachToTarget", {"targetId": self.target_id, "flatten": False}
        )["sessionId"]
        self.responses = {}
        self.sequence = 0
        self.cdp.on("Target.receivedMessageFromTarget", self._receive)

    def _receive(self, event):
        if event["sessionId"] == self.session_id:
            message = json.loads(event["message"])
            if "id" in message:
                self.responses[message["id"]] = message

    def send(self, method, params):
        self.sequence += 1
        sequence = self.sequence
        self.cdp.send(
            "Target.sendMessageToTarget",
            {
                "sessionId": self.session_id,
                "message": json.dumps({"id": sequence, "method": method, "params": params}),
            },
        )
        deadline = time.monotonic() + 10
        while sequence not in self.responses and time.monotonic() < deadline:
            self.tab.wait_for_timeout(25)
        response = self.responses.pop(sequence)
        assert "error" not in response, response
        return response["result"]

    def evaluate(self, expression):
        result = self.send("Runtime.evaluate", {"expression": expression, "returnByValue": True})
        assert "exceptionDetails" not in result, result
        return result["result"].get("value")

    def wait_text(self, selector, text):
        deadline = time.monotonic() + 20
        expression = f"document.querySelector({json.dumps(selector)})?.textContent.trim()"
        while time.monotonic() < deadline:
            if self.evaluate(expression) == text:
                return
            self.tab.wait_for_timeout(50)
        raise AssertionError(self.evaluate("document.body.innerText"))

    def click(self, selector):
        rect = self.evaluate(f"""(() => {{
            const r = document.querySelector({json.dumps(selector)}).getBoundingClientRect();
            return {{x:r.x+r.width/2,y:r.y+r.height/2}};
        }})()""")
        for event in ("mousePressed", "mouseReleased"):
            self.send(
                "Input.dispatchMouseEvent",
                {"type": event, "button": "left", "clickCount": 1, **rect},
            )

    def screenshot(self, path):
        image = self.send("Page.captureScreenshot", {"format": "png"})
        path.write_bytes(base64.b64decode(image["data"]))

    def close(self):
        self.cdp.send("Target.closeTarget", {"targetId": self.target_id})
        self.cdp.detach()


def _inject_offscreen_intent_write_failure(context, worker, tab):
    worker.evaluate(
        """async () => {
            if (!await chrome.offscreen.hasDocument()) {
                await chrome.offscreen.createDocument({
                    url: 'offscreen.html', reasons: ['USER_MEDIA'],
                    justification: 'Test the durable capture-intent write boundary.'
                });
            }
            return true;
        }"""
    )
    cdp = context.browser.new_browser_cdp_session()
    try:
        deadline = time.monotonic() + 10
        target = None
        while time.monotonic() < deadline and target is None:
            target = next(
                (
                    item
                    for item in cdp.send("Target.getTargets")["targetInfos"]
                    if item["url"] == f"chrome-extension://{EXTENSION_ID}/offscreen.html"
                ),
                None,
            )
            if target is None:
                tab.wait_for_timeout(50)
        assert target is not None, cdp.send("Target.getTargets")
        session_id = cdp.send(
            "Target.attachToTarget", {"targetId": target["targetId"], "flatten": False}
        )["sessionId"]
        expression = """(() => {
            const originalPut = IDBObjectStore.prototype.put;
            IDBObjectStore.prototype.put = function(value, ...args) {
                if (value?.capture?.createIntent && value?.capture?.createPayload) {
                    throw new DOMException(
                        'Injected durable intent write failure', 'QuotaExceededError'
                    );
                }
                return originalPut.call(this, value, ...args);
            };
            return true;
        })()"""
        response = {}

        def receive(event):
            if event["sessionId"] == session_id:
                message = json.loads(event["message"])
                if message.get("id") == 1:
                    response.update(message)

        cdp.on("Target.receivedMessageFromTarget", receive)
        cdp.send(
            "Target.sendMessageToTarget",
            {
                "sessionId": session_id,
                "message": json.dumps(
                    {"id": 1, "method": "Runtime.evaluate", "params": {"expression": expression}}
                ),
            },
        )
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline and not response:
            tab.wait_for_timeout(50)
        assert response.get("result", {}).get("result", {}).get("value") is True, response
    finally:
        cdp.detach()


@pytest.fixture
def paired_capture(capture_server, capture_client, tmp_path, request):
    settings, url, requests, tls = capture_server
    mic = tmp_path / "mic.wav"
    _tone(mic)
    extension = capture_client
    args = [
        f"--disable-extensions-except={extension}",
        f"--load-extension={extension}",
        "--enable-unsafe-extension-debugging",
        "--use-fake-device-for-media-stream",
        f"--use-file-for-fake-audio-capture={mic}",
        "--auto-accept-camera-and-microphone-capture",
        "--disable-background-networking",
        "--disable-component-update",
        "--disable-sync",
        "--no-first-run",
        "--no-default-browser-check",
        "--no-proxy-server",
    ]
    if tls:
        # Disposable profile and fixture certificate only; no product TLS exception.
        args += [
            "--host-resolver-rules=MAP asr-native.test 127.0.0.1",
            "--ignore-certificate-errors",
        ]
    with sync_playwright() as playwright:
        context = playwright.chromium.launch_persistent_context(
            tmp_path / "profile",
            channel="chromium",
            headless=False,
            args=args,
            viewport={"width": 1280, "height": 900},
        )
        try:
            worker = (
                context.service_workers[0]
                if context.service_workers
                else context.wait_for_event("serviceworker")
            )
            assert worker.url == f"chrome-extension://{EXTENSION_ID}/sw.js"
            operator = context.new_page()
            operator.goto(f"{url}/access#{AuthStore(settings.auth_dir).load().token}")
            operator.wait_for_url(f"{url}/")
            code = operator.evaluate("""async () => {
                const response = await fetch('/api/extension/pairing-codes', {
                    method:'POST', headers:{'Content-Type':'application/json'},
                    body:JSON.stringify({device_lifetime:'never'})});
                if (!response.ok) throw new Error(`pairing ${response.status}`);
                return (await response.json()).code;
            }""")
            control = context.new_page()
            control.goto(f"chrome-extension://{EXTENSION_ID}/control.html")
            control.evaluate("localStorage.setItem('asr-extension-production-v1:lang','en')")
            control.reload()
            control.locator("#mic-button").click()
            expect(control.locator("#mic-state")).to_contain_text("Permission granted")
            control.locator("#server-url").fill(url)
            control.locator("#pair-code").fill(code)
            control.locator("#pair-button").click()
            _approve_host_permission(control, url)
            callspec = getattr(request.node, "callspec", None)
            if (
                callspec
                and callspec.params.get("activation_status")
                and not callspec.params.get("activation_after", 0)
            ):
                expect(control.locator("#global-error")).to_have_text(
                    "The server is temporarily unavailable.", timeout=20000
                )
            else:
                expect(control.locator("#connection-dot")).to_have_class(
                    "status-dot is-ready", timeout=20000
                )
                expect(control.locator("#connection-label")).to_have_text(url)
            tab = context.new_page()
            tab.goto(url + "?synthetic-tab=1")
            tab.set_content('<button id="tone">Synthetic tab</button>')
            tab.evaluate("""() => {
                document.querySelector('#tone').onclick = () => {
                    const context = new AudioContext(), oscillator = context.createOscillator();
                    const gain = context.createGain(); oscillator.frequency.value = 880;
                    gain.gain.value = .18; oscillator.connect(gain).connect(context.destination);
                    oscillator.start(); window.audio = {context,oscillator,gain};
                };
            }""")
            tab.locator("#tone").click()
            assert tab.evaluate("window.audio.context.state") == "running"
            yield context, worker, operator, control, tab
        finally:
            context.close()


def test_native_capture_starts_while_capabilities_probe_is_stalled(capture_server, paired_capture):
    _settings, _url, requests, _tls = capture_server
    context, _worker, _operator, control, tab = paired_capture
    requests.stall_capabilities = 2
    popup = None
    try:
        popup = NativePopup(context, tab)
        started = time.monotonic()
        popup.click("#start-button")
        state = ""
        deadline = started + 3
        while time.monotonic() < deadline:
            state = popup.evaluate("document.querySelector('#capture-state')?.textContent.trim()")
            if state == "Recording":
                break
            tab.wait_for_timeout(50)
        elapsed = time.monotonic() - started
        assert state == "Recording", popup.evaluate("document.body.innerText")
        assert elapsed <= 3, f"capture start waited {elapsed:.3f}s"
        popup.close()
        popup = None

        session = _status(control)["sessions"][0]
        row = _local_capture_row(control, session["id"])
        assert row["endpoint"]["stagePolicy"]["knowledge"] == "unknown"
        assert row["upload"]["createAttempted"] is False
        assert requests.create_bodies == []

        deadline = time.monotonic() + 15
        while time.monotonic() < deadline:
            session = next(
                (item for item in _status(control)["sessions"] if item["id"] == session["id"]),
                session,
            )
            if session["capture"]["chunkCount"] > 0:
                break
            control.wait_for_timeout(100)
        assert session["capture"]["chunkCount"] > 0, session

        requests.release_capabilities.set()
        requests.stall_capabilities = 0
        deadline = time.monotonic() + 20
        while time.monotonic() < deadline:
            session = next(
                (item for item in _status(control)["sessions"] if item["id"] == session["id"]),
                session,
            )
            if requests.create_bodies:
                break
            control.wait_for_timeout(100)
        assert len(requests.create_bodies) == 1
        create_index = next(
            index
            for index, (method, path) in enumerate(requests)
            if method == "POST" and path == "/api/extension/v1/recording-sessions"
        )
        capability_reads_before_create = sum(
            path == "/api/extension/v1/capabilities" for _method, path in requests[:create_index]
        )
        assert capability_reads_before_create >= 3
        assert requests.create_bodies[0] == {
            **row["capture"]["createPayload"],
            "stage_policy": {"format_version": 1},
        }

        control.locator("#stop-button").click()
        deadline = time.monotonic() + 30
        while time.monotonic() < deadline:
            session = next(
                (item for item in _status(control)["sessions"] if item["id"] == session["id"]),
                session,
            )
            if session["upload"]["cleaned"]:
                break
            control.wait_for_timeout(100)
        assert session["capture"]["captureComplete"]
        assert session["capture"]["chunkCount"] > 0
        assert session["upload"]["receipt"]
    finally:
        requests.release_capabilities.set()
        requests.stall_capabilities = 0
        if popup is not None:
            with suppress(Exception):
                popup.close()
        try:
            stop = control.locator("#stop-button")
            if stop.is_visible(timeout=1000):
                stop.click(timeout=1000)
        except Exception:
            pass


def test_native_capture_keeps_recording_without_controls_and_finishes_at_raw_receipt(
    capture_server, paired_capture, tmp_path
):
    settings, url, requests, _tls = capture_server
    context, worker, operator, control, tab = paired_capture
    popup = NativePopup(context, tab)
    popup.click("#start-button")
    popup.wait_text("#capture-state", "Recording")
    assert popup.evaluate("document.documentElement.scrollWidth") <= 400
    assert popup.evaluate('document.getElementById("release-panel").hidden')
    popup.screenshot(tmp_path / "popup-recording.png")
    popup.close()
    control.close()
    # No control page remains; the native offscreen owner continues persisting audio.
    tab.wait_for_timeout(7500)
    popup = NativePopup(context, tab)
    popup.wait_text("#capture-state", "Recording")
    with sqlite3.connect(database_path(settings.data_dir)) as db:
        server_row = db.execute("SELECT next_sequence FROM extension_recording_sessions").fetchone()
        assert server_row and server_row[0] > 0, server_row
    requests_before_stop = list(requests)
    assert any(method == "PUT" and "/chunks/" in path for method, path in requests_before_stop)
    popup.click("#stop-button")
    # The popup-core Node test pins the transient stopping wording. Native coverage
    # waits for durable stop, receipt, cleanup and rendered-row outcomes instead of
    # racing a paint that may finish before the browser can sample it.
    popup.close()
    control = context.new_page()
    control.goto(f"chrome-extension://{EXTENSION_ID}/control.html")
    deadline = time.monotonic() + 45
    while time.monotonic() < deadline:
        status = _status(control)
        if status["sessions"] and status["sessions"][0]["upload"]["receipt"] is None:
            row = control.locator(".session-row").first
            if row.count():
                row_text = row.inner_text()
                assert "Uploaded" not in row_text
                assert "Saved" not in row_text
        if status["sessions"] and status["sessions"][0]["upload"]["cleaned"]:
            break
        control.wait_for_timeout(150)
    assert status["sessions"][0]["upload"]["cleaned"], status
    (tmp_path / "status.json").write_text(json.dumps(status, indent=2))
    assert len(status["sessions"]) == 1
    session = status["sessions"][0]
    assert session["capture"]["captureComplete"]
    assert session["upload"]["receipt"]["recording_id"] == session["summary"]["recordingId"]
    receipt_row = control.locator(".session-row").first
    expect(receipt_row.locator(".session-title")).to_have_text("Server saved the raw audio")
    expect(receipt_row).to_contain_text("View processing status in ASR Studio.")
    expect(receipt_row).not_to_contain_text("Uploaded")
    assert (
        sum(method == "PUT" and "/chunks/" in path for method, path in requests)
        == session["capture"]["chunkCount"]
    )
    chunks = control.evaluate("""async () => {
        const db = await new Promise((resolve,reject) => {
            const req=indexedDB.open('asr-extension-production-v1');
            req.onsuccess=()=>resolve(req.result); req.onerror=()=>reject(req.error);
        });
        return new Promise(resolve => {
            const req=db.transaction('chunks').objectStore('chunks').count();
            req.onsuccess=()=>{ db.close(); resolve(req.result); };
        });
    }""")
    assert chunks == 0
    extension_requests = [item for item in requests if item[1].startswith("/api/extension/v1/")]
    control.wait_for_timeout(2500)
    assert [
        item for item in requests if item[1].startswith("/api/extension/v1/")
    ] == extension_requests
    with sqlite3.connect(database_path(settings.data_dir)) as db:
        row = db.execute("SELECT raw_key, receipt_at FROM extension_recording_sessions").fetchone()
        assert row and row[1]
        assert db.execute("SELECT count(*) FROM meetings").fetchone()[0] == 1
    raw = settings.data_dir / row[0]
    samples = subprocess.run(
        [
            "ffmpeg",
            "-v",
            "error",
            "-fflags",
            "+noparse",
            "-i",
            str(raw),
            "-f",
            "f32le",
            "-ac",
            "1",
            "-ar",
            "16000",
            "-",
        ],
        check=True,
        capture_output=True,
        timeout=20,
    ).stdout
    values = np.frombuffer(samples, dtype="<f4")
    frequencies = np.fft.rfftfreq(len(values), 1 / 16000)
    spectrum = np.abs(np.fft.rfft(values))
    peaks = {
        frequency: float(spectrum[np.abs(frequencies - frequency) < 5].max())
        for frequency in (440, 880)
    }
    assert min(peaks.values()) > float(np.median(spectrum)) * 100, peaks
    (tmp_path / "signals.json").write_text(json.dumps(peaks))
    control.screenshot(path=str(tmp_path / "receipt.png"))
    with context.expect_page() as opened:
        control.locator('[data-action="result"]').click()
    meeting = opened.value
    meeting.wait_for_url(session["upload"]["meetingUrl"])
    assert meeting.url.startswith(url + "/meetings/")
    meeting.close()

    # A second capture has real retained bytes when server authority is revoked.
    popup = NativePopup(context, tab)
    popup.click("#start-button")
    popup.wait_text("#capture-state", "Recording")
    popup.close()
    tab.wait_for_timeout(1500)
    operator.evaluate("""async () => {
        const {devices} = await (await fetch('/api/extension/devices')).json();
        const path = `/api/extension/devices/${devices[0].id}/revoke`;
        const response = await fetch(path, {method:'POST'});
        if (!response.ok) throw new Error(`revoke ${response.status}`);
    }""")
    control.locator("#stop-button").click()
    deadline = time.monotonic() + 15
    while time.monotonic() < deadline:
        failed = next((s for s in _status(control)["sessions"] if not s["upload"]["cleaned"]), None)
        if failed and failed["upload"]["error"]:
            break
        control.wait_for_timeout(100)
    assert failed and failed["capture"]["captureComplete"] and failed["upload"]["error"], failed
    assert failed["capture"]["chunkCount"] > 0
    assert failed["upload"]["receipt"] is None
    create_requests_before_repair = sum(
        method == "POST" and path == "/api/extension/v1/recording-sessions"
        for method, path in requests
    )
    record_id = operator.evaluate(
        "async () => (await (await fetch('/api/extension/devices')).json()).devices[0].id"
    )
    repair_code = _pair_again_code(operator, record_id)
    cdp = context.browser.new_browser_cdp_session()
    try:
        worker_target = next(
            item
            for item in cdp.send("Target.getTargets")["targetInfos"]
            if item["type"] == "service_worker" and item["url"] == worker.url
        )
        cdp.send("Target.closeTarget", {"targetId": worker_target["targetId"]})
    finally:
        cdp.detach()
    control.reload()
    expect(control.locator(".session-row")).to_have_count(2)
    recovered = next(s for s in _status(control)["sessions"] if s["id"] == failed["id"])
    assert recovered["capture"]["totalBytes"] == failed["capture"]["totalBytes"]
    assert not recovered["upload"]["cleaned"] and recovered["upload"]["receipt"] is None
    first = control.locator(".session-row").first
    expect(first).to_have_attribute("data-session-id", failed["id"])
    for language in ("en", "vi"):
        for theme in ("light", "dark"):
            control.evaluate(
                """([lang, theme]) => {
                localStorage.setItem('asr-extension-production-v1:lang',lang);
                localStorage.setItem('asr-extension-production-v1:theme',theme);
            }""",
                [language, theme],
            )
            control.reload()
            expect(control.locator("html")).to_have_attribute("lang", language)
            expect(control.locator("html")).to_have_attribute("data-theme", theme)
            retry = control.locator('[data-action="retry"]').first
            retry.focus()
            control.keyboard.press("Enter")
            expect(retry).to_be_enabled()
            assert control.evaluate("document.activeElement.dataset.action") == "retry"
            expect(first.locator(".error")).not_to_be_empty()
            control.screenshot(path=str(tmp_path / f"revoked-{language}-{theme}.png"))

    control.locator("#setup-toggle").click()
    control.locator("#pair-code").fill(repair_code)
    control.locator("#pair-button").click()
    expect(control.locator("#setup-panel")).to_be_hidden(timeout=20000)
    deadline = time.monotonic() + 45
    recovered = None
    while time.monotonic() < deadline:
        recovered = next(
            (item for item in _status(control)["sessions"] if item["id"] == failed["id"]),
            None,
        )
        if recovered and recovered["upload"]["cleaned"]:
            break
        control.wait_for_timeout(150)
    assert recovered and recovered["upload"]["cleaned"] and recovered["upload"]["receipt"], (
        recovered
    )
    with sqlite3.connect(database_path(settings.data_dir)) as db:
        assert db.execute("SELECT count(*) FROM meetings").fetchone()[0] == 2
    assert (
        sum(
            method == "POST" and path == "/api/extension/v1/recording-sessions"
            for method, path in requests
        )
        == create_requests_before_repair
    )
    assert len(_status(control)["sessions"]) == 2


@pytest.mark.parametrize("failure", ["permission", "quota"])
def test_native_failures_retain_audio(capture_server, paired_capture, failure):
    _settings, url, requests, _tls = capture_server
    context, _worker, operator, control, tab = paired_capture
    popup = NativePopup(context, tab)
    popup.click("#start-button")
    popup.wait_text("#capture-state", "Recording")
    popup.close()
    tab.wait_for_timeout(1500)
    if failure == "permission":
        assert control.evaluate("origin => chrome.permissions.remove({origins:[origin+'/*']})", url)
        control.locator("#stop-button").click()
    deadline = time.monotonic() + 15
    session = None
    while time.monotonic() < deadline:
        sessions = _status(control)["sessions"]
        session = sessions[0] if sessions else None
        if session and (session["upload"]["error"] or session["capture"]["interrupted"]):
            break
        control.wait_for_timeout(100)
    assert session and session["capture"]["chunkCount"] > 0, session
    assert not session["upload"]["cleaned"] and session["upload"]["receipt"] is None
    if failure == "quota":
        assert session["capture"]["interrupted"] and not session["capture"]["captureComplete"]
        assert any(path == "/api/extension/v1/recording-sessions" for _method, path in requests)
        # An interruption waits for the user's Save/Cancel choice; it never auto-cancels.
        assert session["upload"]["awaitingChoice"]
        assert not any(path.endswith("/cancel") for _method, path in requests)
        record_id = operator.evaluate(
            "async () => (await (await fetch('/api/extension/devices')).json()).devices[0].id"
        )
        repair_code = _pair_again_code(operator, record_id)
        control.locator("#setup-toggle").click()
        control.locator("#pair-code").fill(repair_code)
        control.locator("#pair-button").click()
        expect(control.locator("#setup-panel")).to_be_hidden(timeout=20000)
        retained_after_repair = next(
            item for item in _status(control)["sessions"] if item["id"] == session["id"]
        )
        assert retained_after_repair["capture"]["interrupted"]
        assert retained_after_repair["capture"]["totalBytes"] == session["capture"]["totalBytes"]
    else:
        assert session["capture"]["captureComplete"] and session["upload"]["error"]
        assert session["upload"]["error"]["code"] == "host_permission"
        assert any(path == "/api/extension/v1/recording-sessions" for _method, path in requests)
        retry = control.locator('[data-action="retry"]')
        retry.focus()
        control.keyboard.press("Enter")
        _approve_host_permission(control, url)
        deadline = time.monotonic() + 15
        while time.monotonic() < deadline:
            restored = _status(control)["sessions"][0]
            if restored["upload"]["cleaned"]:
                break
            control.wait_for_timeout(100)
        assert restored["upload"]["cleaned"] and restored["upload"]["receipt"]
        expect(control.locator('[data-action="result"]')).to_be_focused()
        return
    control.once("dialog", lambda dialog: dialog.accept())
    control.locator('[data-action="discard"]').click()
    expect(control.locator(".session-row")).to_have_count(0)


def test_native_uncertain_create_waits_for_choice_then_cancel_reconciles(
    capture_server, paired_capture
):
    settings, url, requests, _tls = capture_server
    context, _worker, _operator, control, tab = paired_capture
    requests.fail_create_responses = True

    popup = NativePopup(context, tab)
    popup.click("#start-button")
    popup.wait_text("#capture-state", "Recording")
    popup.close()

    session = None
    deadline = time.monotonic() + 20
    while time.monotonic() < deadline:
        sessions = _status(control)["sessions"]
        session = sessions[0] if sessions else None
        with sqlite3.connect(database_path(settings.data_dir)) as db:
            server_row = db.execute(
                "SELECT client_recording_id, state FROM extension_recording_sessions"
            ).fetchone()
        if session and session["capture"]["chunkCount"] > 0 and server_row:
            break
        control.wait_for_timeout(150)
    assert session and session["capture"]["chunkCount"] > 0, session
    assert server_row == (session["id"], "receiving"), server_row
    assert session["upload"]["receipt"] is None
    assert any(
        method == "POST" and path == "/api/extension/v1/recording-sessions"
        for method, path in requests
    )

    assert _local_capture_row(control, session["id"])["upload"]["createAttempted"]
    assert requests.create_bodies[0]["stage_policy"] == {"format_version": 1}
    requests.hide_stage_policy = True
    cdp = context.browser.new_browser_cdp_session()
    try:
        targets = cdp.send("Target.getTargets")["targetInfos"]
        offscreen = next(
            (
                item
                for item in targets
                if item["url"] == f"chrome-extension://{EXTENSION_ID}/offscreen.html"
            ),
            None,
        )
        assert offscreen, targets
        cdp.send("Target.closeTarget", {"targetId": offscreen["targetId"]})
        targets = cdp.send("Target.getTargets")["targetInfos"]
        service_worker = next(
            (item for item in targets if item["type"] == "service_worker"),
            None,
        )
        if service_worker:
            cdp.send("Target.closeTarget", {"targetId": service_worker["targetId"]})
    finally:
        cdp.detach()

    control.reload()
    recovered = None
    deadline = time.monotonic() + 30
    while time.monotonic() < deadline:
        sessions = _status(control)["sessions"]
        recovered = next((item for item in sessions if item["id"] == session["id"]), None)
        if recovered and recovered["upload"]["awaitingChoice"]:
            break
        control.wait_for_timeout(200)
    assert recovered and recovered["upload"]["awaitingChoice"], recovered
    assert recovered["capture"]["interruptionCode"] == "owner_restarted"
    with sqlite3.connect(database_path(settings.data_dir)) as db:
        assert db.execute(
            "SELECT client_recording_id, state FROM extension_recording_sessions"
        ).fetchall() == [(session["id"], "receiving")]
    assert not any(path.endswith("/cancel") for _method, path in requests)

    requests.fail_create_responses = False
    control.once("dialog", lambda dialog: dialog.accept())
    control.locator('[data-action="cancel-remote"]').click()
    deadline = time.monotonic() + 30
    while time.monotonic() < deadline:
        sessions = _status(control)["sessions"]
        recovered = next((item for item in sessions if item["id"] == session["id"]), None)
        with sqlite3.connect(database_path(settings.data_dir)) as db:
            server_rows = db.execute(
                "SELECT client_recording_id, state FROM extension_recording_sessions"
            ).fetchall()
        if recovered and server_rows == [(session["id"], "canceled")]:
            break
        control.wait_for_timeout(200)

    assert recovered and recovered["capture"]["interrupted"], recovered
    assert recovered["capture"]["chunkCount"] > 0
    assert recovered["capture"]["totalBytes"] > 0
    assert not recovered["upload"]["cleaned"] and recovered["upload"]["receipt"] is None
    assert server_rows == [(session["id"], "canceled")]
    local_chunks = control.evaluate("""async () => {
        const db = await new Promise((resolve, reject) => {
            const req = indexedDB.open('asr-extension-production-v1');
            req.onsuccess = () => resolve(req.result);
            req.onerror = () => reject(req.error);
        });
        return new Promise((resolve, reject) => {
            const req = db.transaction('chunks').objectStore('chunks').count();
            req.onsuccess = () => { db.close(); resolve(req.result); };
            req.onerror = () => { db.close(); reject(req.error); };
        });
    }""")
    assert local_chunks == recovered["capture"]["chunkCount"]
    assert (
        sum(
            method == "POST" and path == "/api/extension/v1/recording-sessions"
            for method, path in requests
        )
        >= 2
    )
    assert len(requests.create_bodies) >= 2
    assert all(body == requests.create_bodies[0] for body in requests.create_bodies)
    assert requests.hidden_stage_policy_reads > 0
    assert any(reads > 0 for reads in requests.create_capability_reads)
    assert any(path.endswith("/cancel") for _method, path in requests)
    assert not any(path.endswith("/finalize") for _method, path in requests)


def test_native_stage_intent_write_failure_keeps_create_at_zero(capture_server, paired_capture):
    settings, _url, requests, _tls = capture_server
    context, worker, _operator, control, tab = paired_capture
    _inject_offscreen_intent_write_failure(context, worker, tab)

    popup = NativePopup(context, tab)
    popup.click("#start-button")
    tab.wait_for_timeout(1500)
    popup.close()

    session = None
    deadline = time.monotonic() + 20
    while time.monotonic() < deadline:
        sessions = _status(control)["sessions"]
        session = sessions[0] if sessions else None
        if session and session["capture"]["interrupted"]:
            break
        control.wait_for_timeout(100)
    assert session and session["capture"]["interrupted"], session
    assert session["capture"]["error"]
    assert not any(
        method == "POST" and path == "/api/extension/v1/recording-sessions"
        for method, path in requests
    )
    with sqlite3.connect(database_path(settings.data_dir)) as db:
        assert db.execute("SELECT count(*) FROM extension_recording_sessions").fetchone() == (0,)
        assert db.execute("SELECT count(*) FROM recordings").fetchone() == (0,)


def test_native_stage_old_unposted_row_survives_refresh_as_legacy(
    capture_server, paired_capture, monkeypatch
):
    from asr_studio import extension_routes

    settings, _url, requests, _tls = capture_server
    context, _worker, _operator, control, tab = paired_capture
    version = extension_routes.EXTENSION_API_VERSION
    monkeypatch.setattr(extension_routes, "EXTENSION_API_VERSION", version + 1)
    popup = NativePopup(context, tab)
    popup.click("#start-button")
    popup.wait_text("#capture-state", "Recording")
    popup.close()
    deadline = time.monotonic() + 20
    while time.monotonic() < deadline:
        session = _status(control)["sessions"][0]
        if session["capture"]["chunkCount"] > 0:
            break
        control.wait_for_timeout(100)
    assert session["capture"]["chunkCount"] > 0, session
    control.locator("#stop-button").click()
    deadline = time.monotonic() + 15
    while time.monotonic() < deadline:
        session = _status(control)["sessions"][0]
        if session["capture"]["captureComplete"]:
            break
        control.wait_for_timeout(100)
    assert session["capture"]["captureComplete"]
    local = _local_capture_row(control, session["id"])
    assert local["upload"]["createAttempted"] is False
    assert local["upload"]["serverSessionId"] is None
    assert requests.create_bodies == []

    # The incompatible preflight let the production recorder retain real local
    # chunks without a create attempt. Seed only the pre-intent row shape; never
    # reset an attempt marker or rewrite an already attempted request.
    legacy_body = control.evaluate("""async () => {
        const db = await new Promise((resolve, reject) => {
            const request = indexedDB.open('asr-extension-production-v1');
            request.onsuccess = () => resolve(request.result);
            request.onerror = () => reject(request.error);
        });
        return await new Promise((resolve, reject) => {
            const transaction = db.transaction('sessions', 'readwrite');
            const store = transaction.objectStore('sessions');
            const request = store.getAll();
            let payload;
            request.onsuccess = () => {
                const [row] = request.result;
                if (row.upload.createAttempted) throw new Error('unexpected create attempt');
                const endpoint = {...row.endpoint};
                delete endpoint.stagePolicy;
                const capture = {...row.capture};
                delete capture.createIntent;
                payload = capture.createPayload;
                store.put({...row, endpoint, capture});
            };
            transaction.oncomplete = () => { db.close(); resolve(payload); };
            transaction.onerror = () => { db.close(); reject(transaction.error); };
        });
    }""")
    monkeypatch.setattr(extension_routes, "EXTENSION_API_VERSION", version)
    control.reload()
    expect(control.locator("#global-error")).to_have_text("", timeout=20000)
    deadline = time.monotonic() + 60
    saved = None
    while time.monotonic() < deadline:
        saved = _status(control)["sessions"][0]
        if saved["upload"]["cleaned"]:
            break
        control.wait_for_timeout(150)
    assert saved and saved["upload"]["cleaned"], saved
    assert requests.create_bodies == [legacy_body]
    assert "stage_policy" not in legacy_body
    assert legacy_body["client_recording_id"] == session["id"] == saved["id"]
    assert saved["upload"]["receipt"]["recording_id"]
    with sqlite3.connect(database_path(settings.data_dir)) as db:
        assert db.execute("SELECT count(*) FROM recordings").fetchone() == (1,)
        assert db.execute(
            "SELECT stage_policy_format, stage_policy_intent_json FROM extension_recording_sessions"
        ).fetchall() == [(0, None)]


def _record_then_close_source_tab(settings, context, control, tab):
    popup = NativePopup(context, tab)
    popup.click("#start-button")
    popup.wait_text("#capture-state", "Recording")
    popup.close()
    deadline = time.monotonic() + 30
    while time.monotonic() < deadline:
        with sqlite3.connect(database_path(settings.data_dir)) as db:
            row = db.execute("SELECT next_sequence FROM extension_recording_sessions").fetchone()
        if row and row[0] >= 2:
            break
        control.wait_for_timeout(200)
    assert row and row[0] >= 2, row
    # Closing the meeting tab ends the tab audio track before any Stop.
    tab.close()
    session = None
    deadline = time.monotonic() + 30
    while time.monotonic() < deadline:
        sessions = _status(control)["sessions"]
        session = sessions[0] if sessions else None
        if session and session["upload"]["awaitingChoice"]:
            break
        control.wait_for_timeout(200)
    assert session and session["upload"]["awaitingChoice"], session
    assert session["capture"]["interrupted"] and not session["capture"]["captureComplete"]
    assert session["capture"]["interruptionCode"] in {"source_ended", "source_inactive"}
    return session


def test_native_source_end_then_save_creates_labeled_meeting(
    capture_server, paired_capture, tmp_path
):
    settings, _url, requests, _tls = capture_server
    context, _worker, operator, control, tab = paired_capture
    # A fresh install is enabled; model the upgrade state that waits for the operator.
    initialize(settings.data_dir)
    set_processing_stage_gate(settings.data_dir, admission="disabled", reason="execution_not_ready")
    session = _record_then_close_source_tab(settings, context, control, tab)
    labels = {"en": "Save recorded part", "vi": "Lưu phần đã ghi"}
    for language in ("vi", "en"):
        for theme in ("light", "dark"):
            control.evaluate(
                """([lang, theme]) => {
                localStorage.setItem('asr-extension-production-v1:lang',lang);
                localStorage.setItem('asr-extension-production-v1:theme',theme);
            }""",
                [language, theme],
            )
            control.reload()
            expect(control.locator("html")).to_have_attribute("lang", language)
            expect(control.locator("html")).to_have_attribute("data-theme", theme)
            save = control.locator('[data-action="save-partial"]')
            expect(save).to_have_text(labels[language])
            save.focus()
            expect(save).to_be_focused()
            control.screenshot(path=str(tmp_path / f"interrupted-{language}-{theme}.png"))
    popup = NativePopup(context, control)
    popup.wait_text("#save-partial-button", "Save recorded part")
    assert popup.evaluate("document.querySelector('#recovery-panel').hidden") is False
    assert popup.evaluate("document.documentElement.scrollWidth") <= 400
    popup.screenshot(tmp_path / "popup-interrupted.png")
    popup.close()
    with sqlite3.connect(database_path(settings.data_dir)) as db:
        assert db.execute("SELECT state FROM extension_recording_sessions").fetchone() == (
            "receiving",
        )
    assert not any(path.endswith("/cancel") for _method, path in requests)
    # The server recorded the interruption before the user chose; Save depends on it.
    assert any(path.endswith("/interrupt") for _method, path in requests)
    with sqlite3.connect(database_path(settings.data_dir)) as db:
        assert db.execute(
            "SELECT capture_interruption_code FROM extension_recording_sessions"
        ).fetchone() == (session["capture"]["interruptionCode"],)
    expect(control.locator('[data-action="save-partial"]')).to_be_visible()
    expect(control.locator('[data-role="interruption"]')).to_contain_text("recorded")

    control.locator('[data-action="save-partial"]').click()
    saved = None
    deadline = time.monotonic() + 60
    while time.monotonic() < deadline:
        saved = next(
            (item for item in _status(control)["sessions"] if item["id"] == session["id"]), None
        )
        if saved and saved["upload"]["cleaned"]:
            break
        control.wait_for_timeout(200)
    assert saved and saved["upload"]["cleaned"] and saved["upload"]["receipt"], saved
    assert saved["upload"]["receipt"]["chunk_count"] == session["capture"]["chunkCount"]
    control.reload()
    partial_row = control.locator(".session-row").first
    expect(partial_row.locator(".session-title")).to_have_text("Server saved the partial recording")
    expect(partial_row).to_contain_text("raw audio saved")
    # The receipt follows the raw archive; media normalization finishes afterwards.
    deadline = time.monotonic() + 60
    while time.monotonic() < deadline:
        with sqlite3.connect(database_path(settings.data_dir)) as db:
            row = db.execute(
                "SELECT state, finalize_capture_complete, capture_interruption_code "
                "FROM extension_recording_sessions"
            ).fetchone()
            workflow = db.execute("SELECT state FROM processing_workflows").fetchone()
        if row[0] in {"ready", "failed"}:
            break
        control.wait_for_timeout(200)
    assert row == ("ready", 0, session["capture"]["interruptionCode"]), row
    assert workflow == ("needs_attention",)
    meetings = operator.evaluate(
        "async () => (await (await fetch('/api/meetings')).json()).meetings"
    )
    assert meetings[0]["recording_interruption_code"] == session["capture"]["interruptionCode"]
    detail = operator.evaluate(
        "async id => (await (await fetch('/api/meetings/' + id)).json())", meetings[0]["id"]
    )
    assert detail["recording"]["interrupted"] == {"code": session["capture"]["interruptionCode"]}
    # The gate was disabled above (upgrade state). Saving raw audio still succeeds, but
    # source confirmation must agree with the server's admission guard.
    assert detail["processing"]["action_blocked_reason"] == "stage_policy_admission_disabled"
    assert detail["processing"]["actions"]["use_current_source"] is False
    enabled = subprocess.run(
        [
            sys.executable,
            "-m",
            "asr_studio.cli",
            "stage-policy",
            "enable",
            "--acknowledge-compatible-processes-stopped",
            "--json",
        ],
        env={
            **os.environ,
            "ASR_DATA_DIR": str(settings.data_dir),
            "ASR_AUTH_DIR": str(settings.auth_dir),
        },
        capture_output=True,
        text=True,
        timeout=30,
        check=True,
    )
    assert json.loads(enabled.stdout)["admission"]["state"] == "enabled"
    detail = operator.evaluate(
        "async id => (await (await fetch('/api/meetings/' + id)).json())", meetings[0]["id"]
    )
    assert detail["processing"]["action_blocked_reason"] is None
    assert detail["processing"]["actions"]["use_current_source"] is True
    finalize = [path for method, path in requests if path.endswith("/finalize")]
    assert len(finalize) == 1
    operator.goto(f"{_url}/meetings/{meetings[0]['id']}")
    expect(operator.locator("#recording-status")).to_contain_text("gián đoạn", timeout=20000)
    expect(operator.locator("#processing-attention")).to_be_visible()
    start = operator.locator("#processing-attention-primary")
    expect(start).to_be_visible()
    expect(start).to_have_text("Chép lời phần đã ghi")


def test_native_stop_overlapping_source_end_keeps_the_reason_and_save_reaches_ready(
    capture_server, paired_capture
):
    settings, _url, requests, _tls = capture_server
    context, _worker, _operator, control, tab = paired_capture
    session = _record_then_close_source_tab(settings, context, control, tab)
    reason = session["capture"]["interruptionCode"]
    # Stop's late write used to turn the interrupted row back into `stopping`.
    control.evaluate(
        """async () => {
        const db = await new Promise((resolve, reject) => {
            const req = indexedDB.open('asr-extension-production-v1');
            req.onsuccess = () => resolve(req.result);
            req.onerror = () => reject(req.error);
        });
        await new Promise((resolve, reject) => {
            const tx = db.transaction('sessions', 'readwrite');
            const store = tx.objectStore('sessions');
            const req = store.getAll();
            req.onsuccess = () => {
                for (const row of req.result) store.put({
                    ...row, capture: { ...row.capture, status: 'stopping' }
                });
            };
            tx.oncomplete = resolve;
            tx.onerror = () => reject(tx.error);
        });
        db.close();
    }"""
    )
    # A status read reconciles the row with no capture owner; the reason must survive.
    reconciled = None
    deadline = time.monotonic() + 20
    while time.monotonic() < deadline:
        reconciled = _status(control)["sessions"][0]
        if reconciled["capture"]["status"] == "interrupted":
            break
        control.wait_for_timeout(200)
    assert reconciled["capture"]["status"] == "interrupted", reconciled["capture"]
    assert reconciled["capture"]["interruptionCode"] == reason
    control.locator('[data-action="save-partial"]').click()
    deadline = time.monotonic() + 60
    row = None
    while time.monotonic() < deadline:
        with sqlite3.connect(database_path(settings.data_dir)) as db:
            row = db.execute(
                "SELECT state, capture_interruption_code FROM extension_recording_sessions"
            ).fetchone()
        if row[0] in {"ready", "failed"}:
            break
        control.wait_for_timeout(200)
    assert row == ("ready", reason), row
    assert len([path for _method, path in requests if path.endswith("/finalize")]) == 1


@pytest.mark.parametrize("activation_status,activation_after", [(503, 1)])
def test_native_popup_keeps_recovery_after_failed_same_server_repair(
    capture_server, paired_capture, activation_status, activation_after
):
    settings, url, _requests, _tls = capture_server
    context, _worker, operator, control, tab = paired_capture
    assert (activation_status, activation_after) == (503, 1)
    _record_then_close_source_tab(settings, context, control, tab)
    devices = operator.evaluate(
        "async () => (await (await fetch('/api/extension/devices')).json()).devices"
    )
    code = _pair_again_code(operator, devices[0]["id"])
    control.locator("#setup-toggle").click()
    control.locator("#pair-code").fill(code)
    control.locator("#pair-button").click()
    expect(control.locator("#global-error")).to_have_text(
        "The server is temporarily unavailable.", timeout=20000
    )
    connection = _status(control)["connection"]
    assert not connection.get("paired") and not connection.get("backendId")
    page = context.new_page()
    page.goto(url + "?popup-after-failed-repair=1")
    popup = NativePopup(context, page)
    popup.wait_text("#save-partial-button", "Save recorded part")
    assert popup.evaluate("document.querySelector('#recovery-panel').hidden") is False
    assert popup.evaluate("document.querySelector('#recovery-duration').textContent").strip()
    assert popup.evaluate("document.querySelector('#recovery-reason').textContent").strip()
    assert popup.evaluate("document.querySelector('#save-partial-button').disabled") is False
    assert popup.evaluate("document.querySelector('#cancel-remote-button').disabled") is False
    popup.close()


def test_native_source_end_then_cancel_keeps_local_audio(capture_server, paired_capture):
    settings, _url, requests, _tls = capture_server
    context, _worker, _operator, control, tab = paired_capture
    session = _record_then_close_source_tab(settings, context, control, tab)
    control.once("dialog", lambda dialog: dialog.accept())
    control.locator('[data-action="cancel-remote"]').click()
    canceled = None
    deadline = time.monotonic() + 30
    while time.monotonic() < deadline:
        canceled = next(
            (item for item in _status(control)["sessions"] if item["id"] == session["id"]), None
        )
        if canceled and canceled["upload"]["cancelSettled"]:
            break
        control.wait_for_timeout(200)
    assert canceled and canceled["upload"]["cancelSettled"], canceled
    assert not canceled["upload"]["awaitingChoice"] and not canceled["upload"]["cleaned"]
    assert canceled["capture"]["chunkCount"] == session["capture"]["chunkCount"]
    with sqlite3.connect(database_path(settings.data_dir)) as db:
        assert db.execute("SELECT state FROM extension_recording_sessions").fetchone() == (
            "canceled",
        )
        assert db.execute("SELECT count(*) FROM processing_workflows").fetchone() == (0,)
    assert any(path.endswith("/cancel") for _method, path in requests)
    assert not any(path.endswith("/finalize") for _method, path in requests)
    expect(control.locator('[data-action="save-partial"]')).to_have_count(0)


def test_native_stale_cancel_cannot_override_a_committed_save(capture_server, paired_capture):
    settings, _url, requests, _tls = capture_server
    context, _worker, _operator, control, tab = paired_capture
    session = _record_then_close_source_tab(settings, context, control, tab)
    # Two stale views choose in the same instant: the first choice wins, the other is refused.
    results = control.evaluate(
        """async id => {
            const send = type => chrome.runtime.sendMessage({target:'worker', type, sessionId:id});
            const save = send('SAVE_INTERRUPTED');
            const cancel = send('CANCEL_INTERRUPTED');
            return Promise.all([save, cancel]);
        }""",
        session["id"],
    )
    assert results[0]["ok"] is True, results
    assert results[1]["ok"] is False and results[1]["error"]["code"] == "already_saving", results
    saved = None
    deadline = time.monotonic() + 60
    while time.monotonic() < deadline:
        saved = next(
            (item for item in _status(control)["sessions"] if item["id"] == session["id"]), None
        )
        if saved and saved["upload"]["cleaned"]:
            break
        control.wait_for_timeout(200)
    assert saved and saved["upload"]["receipt"] and not saved["upload"]["cancelSettled"], saved
    assert not any(path.endswith("/cancel") for _method, path in requests)
    assert sum(path.endswith("/finalize") for _method, path in requests) == 1


def _interrupt_before_first_chunk(settings, context, control, tab):
    popup = NativePopup(context, tab)
    popup.click("#start-button")
    popup.wait_text("#capture-state", "Recording")
    popup.close()
    deadline = time.monotonic() + 20
    row = None
    while time.monotonic() < deadline:
        with sqlite3.connect(database_path(settings.data_dir)) as db:
            row = db.execute(
                "SELECT state, next_sequence FROM extension_recording_sessions"
            ).fetchone()
        if row:
            break
        control.wait_for_timeout(50)
    # The first chunk arrives one timeslice (5 s) after start; close the source before it.
    assert row == ("receiving", 0), row
    tab.close()
    session = None
    deadline = time.monotonic() + 30
    while time.monotonic() < deadline:
        sessions = _status(control)["sessions"]
        session = sessions[0] if sessions else None
        if session and session["capture"]["interrupted"]:
            break
        control.wait_for_timeout(200)
    assert session and session["capture"]["interrupted"], session
    assert session["capture"]["chunkCount"] == 0
    assert session["upload"]["awaitingChoice"] is True, session
    return session


def test_native_interruption_before_the_first_chunk_still_offers_cancel(
    capture_server, paired_capture
):
    settings, _url, requests, _tls = capture_server
    context, _worker, _operator, control, tab = paired_capture
    _interrupt_before_first_chunk(settings, context, control, tab)
    control.reload()
    expect(control.locator('[data-role="interruption"]')).to_contain_text("00:00")
    expect(control.locator('[data-action="save-partial"]')).to_be_disabled()
    cancel = control.locator('[data-action="cancel-remote"]')
    expect(cancel).to_be_enabled()
    control.once("dialog", lambda dialog: dialog.accept())
    cancel.click()
    deadline = time.monotonic() + 30
    while time.monotonic() < deadline:
        with sqlite3.connect(database_path(settings.data_dir)) as db:
            state = db.execute("SELECT state FROM extension_recording_sessions").fetchone()
        if state == ("canceled",):
            break
        control.wait_for_timeout(200)
    assert state == ("canceled",), state


def test_native_server_url_is_locked_while_an_empty_interrupted_session_awaits_cancel(
    capture_server, paired_capture
):
    settings, url, requests, _tls = capture_server
    context, _worker, _operator, control, tab = paired_capture
    session = _interrupt_before_first_chunk(settings, context, control, tab)
    other = "http://127.0.0.1:9" if url.startswith("https") else "https://asr-other.test"
    refused = control.evaluate(
        """async serverUrl => chrome.runtime.sendMessage(
            {target:'worker', type:'SET_SERVER_URL', serverUrl})""",
        other,
    )
    assert refused["ok"] is False and refused["error"]["code"] == "url_locked", refused
    # The original context survives, so Cancel still reaches the receiving server session.
    control.reload()
    control.once("dialog", lambda dialog: dialog.accept())
    control.locator('[data-action="cancel-remote"]').click()
    deadline = time.monotonic() + 30
    state = None
    while time.monotonic() < deadline:
        with sqlite3.connect(database_path(settings.data_dir)) as db:
            state = db.execute("SELECT state FROM extension_recording_sessions").fetchone()
        if state == ("canceled",):
            break
        control.wait_for_timeout(200)
    assert state == ("canceled",), (state, session)
    assert any(path.endswith("/cancel") for _method, path in requests)


def test_native_cancel_404_stays_unresolved_until_the_original_device_returns(
    capture_server, paired_capture
):
    settings, _url, requests, _tls = capture_server
    context, _worker, _operator, control, tab = paired_capture
    session = _interrupt_before_first_chunk(settings, context, control, tab)
    requests.cancel_not_found = True
    control.reload()
    control.once("dialog", lambda dialog: dialog.accept())
    control.locator('[data-action="cancel-remote"]').click()
    deadline = time.monotonic() + 30
    row = None
    while time.monotonic() < deadline:
        row = next(
            (item for item in _status(control)["sessions"] if item["id"] == session["id"]), None
        )
        if row and row["upload"]["error"]:
            break
        control.wait_for_timeout(200)
    assert row and row["upload"]["error"]["code"] == "not_found", row
    assert not row["upload"]["cancelSettled"], row
    expect(control.locator(".session-row")).to_contain_text("Pair again")
    with sqlite3.connect(database_path(settings.data_dir)) as db:
        assert db.execute("SELECT state FROM extension_recording_sessions").fetchone() == (
            "receiving",
        )
    # Restoring the original device lets the same Cancel go through.
    requests.cancel_not_found = False
    retried = control.evaluate(
        """async id => chrome.runtime.sendMessage(
            {target:'worker', type:'RETRY_UPLOAD', sessionId:id})""",
        session["id"],
    )
    assert retried["ok"] is True, retried
    deadline = time.monotonic() + 30
    state = None
    while time.monotonic() < deadline:
        with sqlite3.connect(database_path(settings.data_dir)) as db:
            state = db.execute("SELECT state FROM extension_recording_sessions").fetchone()
        if state == ("canceled",):
            break
        control.wait_for_timeout(200)
    assert state == ("canceled",), state


def test_native_offscreen_loss_with_a_live_worker_is_reported_as_interrupted(
    capture_server, paired_capture
):
    settings, _url, _requests, _tls = capture_server
    context, _worker, _operator, control, tab = paired_capture
    popup = NativePopup(context, tab)
    popup.click("#start-button")
    popup.wait_text("#capture-state", "Recording")
    popup.close()
    deadline = time.monotonic() + 30
    chunks = 0
    while time.monotonic() < deadline:
        sessions = _status(control)["sessions"]
        chunks = sessions[0]["capture"]["chunkCount"] if sessions else 0
        if chunks > 0:
            break
        control.wait_for_timeout(200)
    assert chunks > 0
    cdp = context.browser.new_browser_cdp_session()
    try:
        targets = cdp.send("Target.getTargets")["targetInfos"]
        offscreen = next(
            item
            for item in targets
            if item["url"] == f"chrome-extension://{EXTENSION_ID}/offscreen.html"
        )
        # Only the offscreen owner closes; the service worker keeps running.
        cdp.send("Target.closeTarget", {"targetId": offscreen["targetId"]})
    finally:
        cdp.detach()
    status = None
    deadline = time.monotonic() + 20
    while time.monotonic() < deadline:
        status = _status(control)
        if status["capture"] and status["capture"]["status"] == "interrupted":
            break
        control.wait_for_timeout(200)
    assert status["capture"]["status"] == "interrupted", status["capture"]
    # Closing the owner may end its tracks first; the first committed reason wins.
    assert status["capture"]["interruptionCode"] in {"owner_restarted", "source_ended"}
    session = status["sessions"][0]
    assert session["upload"]["awaitingChoice"] is True, session
    # The same worker can start a new capture; the lost owner no longer blocks Start.
    popup = NativePopup(context, tab)
    popup.click("#start-button")
    popup.wait_text("#capture-state", "Recording")
    popup.close()


@pytest.mark.parametrize("transient_status", [408, 429])
def test_native_temporary_http_failure_retries_retained_audio(
    capture_server, paired_capture, transient_status
):
    settings, _url, requests, _tls = capture_server
    context, _worker, _operator, control, tab = paired_capture
    popup = NativePopup(context, tab)
    popup.click("#start-button")
    popup.wait_text("#capture-state", "Recording")
    popup.close()
    tab.wait_for_timeout(1500)
    deadline = time.monotonic() + 15
    session = None
    while time.monotonic() < deadline:
        sessions = _status(control)["sessions"]
        session = sessions[0] if sessions else None
        if session and session["upload"]["error"]:
            break
        control.wait_for_timeout(100)
    assert session and session["capture"]["status"] in {"recording", "stopping"}, session
    control.locator("#stop-button").click()
    deadline = time.monotonic() + 15
    while time.monotonic() < deadline:
        session = _status(control)["sessions"][0]
        if session["upload"]["error"] and session["capture"]["captureComplete"]:
            break
        control.wait_for_timeout(100)
    assert session and session["upload"]["state"] == "retryable", session
    assert not session["upload"]["cleaned"] and session["upload"]["receipt"] is None
    assert session["capture"]["captureComplete"] and session["capture"]["chunkCount"] > 0
    deadline = time.monotonic() + 45
    while time.monotonic() < deadline:
        session = _status(control)["sessions"][0]
        if session["upload"]["cleaned"]:
            break
        control.wait_for_timeout(100)
    assert session["upload"]["cleaned"] and session["upload"]["receipt"], session
    assert sum(method == "PUT" and "/chunks/" in path for method, path in requests) >= 2
    with sqlite3.connect(database_path(settings.data_dir)) as db:
        assert db.execute("SELECT count(*) FROM meetings").fetchone()[0] == 1


def test_paired_extension_retains_and_retries_audio_after_server_api_change(
    capture_server, paired_capture, monkeypatch
):
    from asr_studio import extension_routes

    settings, _url, requests, _tls = capture_server
    context, _worker, _operator, control, tab = paired_capture
    connection = _status(control)["connection"]
    assert connection["paired"]
    version = extension_routes.EXTENSION_API_VERSION
    monkeypatch.setattr(extension_routes, "EXTENSION_API_VERSION", version + 1)
    requests.reject_recording_requests = True

    popup = NativePopup(context, tab)
    popup.click("#start-button")
    popup.wait_text("#capture-state", "Recording")
    # The fresh preflight rejects the incompatible API before any create POST,
    # even though pairing had already minted a cached session token.
    warning = "Incompatible API. Check the extension and server versions."
    popup.wait_text("#error-copy", warning)
    assert popup.evaluate("!document.querySelector('#error-copy').parentElement.hidden")
    tab.wait_for_timeout(1500)
    popup.click("#stop-button")
    popup.close()

    expect(control.locator("#global-error")).to_have_text(warning)
    deadline = time.monotonic() + 15
    while time.monotonic() < deadline:
        status = _status(control)
        session = status["sessions"][0]
        if session["capture"]["captureComplete"] and session["upload"]["error"]:
            break
        control.wait_for_timeout(100)
    assert status["connection"] == connection
    assert session["capture"]["captureComplete"] and session["capture"]["chunkCount"] > 0
    assert session["upload"]["state"] == "retryable"
    assert session["upload"]["error"]["code"] == "api_version_mismatch"
    assert not session["upload"]["cleaned"] and not session["upload"]["receipt"]
    assert sum(path.endswith("/capabilities") for _method, path in requests) >= 2
    assert not any(
        method == "POST" and path == "/api/extension/v1/recording-sessions"
        for method, path in requests
    )
    assert not any(path.endswith("/finalize") for _method, path in requests)

    monkeypatch.setattr(extension_routes, "EXTENSION_API_VERSION", version)
    requests.reject_recording_requests = False
    expect(control.locator("#global-error")).to_have_text("", timeout=20000)
    deadline = time.monotonic() + 35
    while time.monotonic() < deadline:
        status = _status(control)
        session = status["sessions"][0]
        if session["upload"]["cleaned"]:
            break
        control.wait_for_timeout(100)
    assert session["upload"]["cleaned"] and session["upload"]["receipt"]["recording_id"]
    assert status["connection"] == connection
    assert sum(path.endswith("/finalize") for _method, path in requests) == 1
    with sqlite3.connect(database_path(settings.data_dir)) as db:
        assert db.execute("SELECT count(*) FROM recordings").fetchone()[0] == 1


def _assert_native_processing_provenance(db, meeting_id, state):
    steps = {step["kind"]: step for step in state["steps"]}
    assert db.execute(
        "SELECT kind, count(*) FROM tasks GROUP BY kind ORDER BY kind"
    ).fetchall() == [
        ("notes", 1),
        ("transcription", 1),
    ]
    [(generation_id, source_version)] = db.execute(
        "SELECT id, source_version FROM transcript_generations"
    ).fetchall()
    assert state["current_source"]["generation_id"] == generation_id
    assert state["current_source"]["source_version"] == source_version == 1
    assert db.execute(
        "SELECT meeting_id, task_id, generation_number, status, language_hint, model_name, device, "
        "compute_type, language_probability, segment_count, diarization_mode, "
        "diarization_model_name, regular_turn_count, exclusive_turn_count, alignment_policy "
        "FROM transcript_generations WHERE id = ?",
        (generation_id,),
    ).fetchone() == (
        meeting_id,
        steps["transcription"]["task_id"],
        1,
        "complete",
        "vi",
        "whisper-small",
        "cpu",
        "int8",
        0.99,
        1,
        "community-1",
        "Community-1",
        1,
        1,
        "community-1-exclusive-max-overlap-v1",
    )
    [(segment_id, start, end, text, original_speaker_id, speaker_id)] = db.execute(
        "SELECT id, start_seconds, end_seconds, text, original_speaker_id, speaker_id "
        "FROM transcript_segments WHERE generation_id = ?",
        (generation_id,),
    ).fetchall()
    assert (start, end, text, original_speaker_id, speaker_id) == (
        1.1,
        1.5,
        "Synthetic meeting transcript.",
        "SPEAKER_00",
        "SPEAKER_00",
    )

    [(snapshot_id, citations_json)] = db.execute(
        "SELECT source_snapshot_id, citations_json FROM notes_revisions"
    ).fetchall()
    notes = steps["notes"]
    assert notes["source_snapshot_id"] == snapshot_id
    assert notes["source_generation_id"] == generation_id
    assert db.execute(
        "SELECT meeting_id, task_id, edit_version, provider, model, reasoning_effort, "
        "output_language, connection_version, prompt_version, schema_version "
        "FROM notes_revisions WHERE source_snapshot_id = ?",
        (snapshot_id,),
    ).fetchone() == (
        meeting_id,
        notes["task_id"],
        1,
        "chatgpt",
        "gpt-6.1-sol",
        "high",
        "en",
        1,
        PROMPT_VERSION,
        SCHEMA_VERSION,
    )
    [(source_meeting, source_generation, saved_source_version, snapshot_json)] = db.execute(
        "SELECT meeting_id, generation_id, source_version, snapshot_json FROM notes_sources "
        "WHERE id = ?",
        (snapshot_id,),
    ).fetchall()
    assert (source_meeting, source_generation, saved_source_version) == (
        meeting_id,
        generation_id,
        source_version,
    )
    snapshot = json.loads(snapshot_json)
    assert snapshot["id"] == snapshot_id
    assert snapshot["generation_id"] == generation_id
    assert snapshot["source_version"] == source_version
    assert snapshot["segments"] == [
        {
            "id": segment_id,
            "sequence": 0,
            "start_seconds": start,
            "end_seconds": end,
            "text": text,
            "original_speaker_id": original_speaker_id,
            "speaker_id": speaker_id,
            "speaker_name": "Speaker 1",
        }
    ]
    assert json.loads(citations_json) == [
        {
            "section": "Overview",
            "text": "Synthetic meeting notes.",
            "sources": [{"id": segment_id, "start_seconds": start}],
        }
    ]
    return snapshot_id, segment_id


def test_native_capture_runs_transcript_and_notes_after_client_receipt(
    capture_server, paired_capture, tmp_path, monkeypatch
):
    settings, _url, requests, _tls = capture_server
    context, _worker, operator, control, tab = paired_capture
    db_path = database_path(settings.data_dir)

    def processing(meeting_id):
        return operator.evaluate(
            """async id => {
                const response = await fetch(`/api/meetings/${id}`);
                if (!response.ok) throw new Error(await response.text());
                return (await response.json()).processing;
            }""",
            meeting_id,
        )

    with synthetic_processing_worker(settings, tmp_path, monkeypatch):
        with hold_derivative_normalization(monkeypatch) as normalizing:
            popup = NativePopup(context, tab)
            popup.click("#start-button")
            popup.wait_text("#capture-state", "Recording")
            popup.close()
            # Wait for a full capture chunk to cover the fixture's citation at 1.1 seconds.
            deadline = time.monotonic() + 20
            while time.monotonic() < deadline:
                sessions = _status(control)["sessions"]
                if sessions and sessions[0]["capture"]["chunkCount"] > 0:
                    break
                control.wait_for_timeout(100)
            else:
                pytest.fail("Chrome did not persist an audio chunk while recording")
            control.locator("#stop-button").click()
            assert normalizing.wait(timeout=30), "derivative normalization never started"
            expect(control.locator(".session-title")).to_have_text(
                "Server saved the raw audio", timeout=20000
            )
            [session] = _status(control)["sessions"]
            assert session["capture"]["captureComplete"]
            assert session["upload"]["cleaned"]
            receipt = session["upload"]["receipt"]
            assert receipt and receipt["chunk_count"] == session["capture"]["chunkCount"]
            session_id = receipt["recording_id"]

            # The scheduler and worker are running while real normalization is held.
            with sqlite3.connect(db_path) as db:
                raw = db.execute(
                    "SELECT sessions.state, sessions.receipt_at, sessions.raw_key, "
                    "sessions.raw_bytes, sessions.archive_sha256, sessions.manifest_hash, "
                    "recordings.meeting_id, recordings.storage_key "
                    "FROM extension_recording_sessions AS sessions "
                    "JOIN recordings ON recordings.extension_session_id = sessions.id "
                    "WHERE sessions.id = ?",
                    (session_id,),
                ).fetchone()
                assert db.execute("SELECT COUNT(*) FROM processing_workflows").fetchone() == (0,)
                assert db.execute("SELECT COUNT(*) FROM tasks").fetchone() == (0,)
            assert raw is not None, receipt
            phase, receipt_at, raw_key, size, digest, manifest, meeting_id, storage_key = raw
            assert phase in {"archived", "finalizing"} and storage_key is None, raw
            assert receipt_at and raw_key
            raw_audio = (settings.data_dir / raw_key).read_bytes()
            assert 0 < len(raw_audio) == size == receipt["total_bytes"]
            assert hashlib.sha256(raw_audio).hexdigest() == digest == receipt["archive_sha256"]
            assert manifest == receipt["manifest_hash"]
            assert processing(meeting_id) is None
            extension_requests = [
                item for item in requests if item[1].startswith("/api/extension/v1/")
            ]

        deadline = time.monotonic() + 30
        while time.monotonic() < deadline:
            state = processing(meeting_id)
            if state and any(
                s["kind"] == "transcription" and s["state"] == "succeeded" for s in state["steps"]
            ):
                break
            operator.wait_for_timeout(100)
        assert state, "ready ingest never created processing workflow"
        assert (
            next(s for s in state["steps"] if s["kind"] == "transcription")["state"] == "succeeded"
        ), state
        assert (
            next(s for s in state["steps"] if s["kind"] == "notes")["waiting_reason"]
            == "provider_unconfigured"
        ), state
        with sqlite3.connect(db_path) as db:
            ready = db.execute(
                "SELECT sessions.state, sessions.receipt_at, sessions.raw_key, "
                "recordings.storage_key, recordings.duration_seconds "
                "FROM extension_recording_sessions AS sessions "
                "JOIN recordings ON recordings.extension_session_id = sessions.id "
                "WHERE sessions.id = ?",
                (session_id,),
            ).fetchone()
            assert db.execute("SELECT kind FROM tasks").fetchall() == [("transcription",)]
        assert ready is not None and ready[:3] == ("ready", receipt_at, raw_key), ready
        derivative_key, duration = ready[3:]
        assert derivative_key and derivative_key != raw_key and duration and duration >= 1.5, ready
        assert (settings.data_dir / derivative_key).stat().st_size > 0

        preferences = operator.evaluate("""async () => {
            const response = await fetch('/api/processing-preferences', {method:'PUT',
              headers:{'Content-Type':'application/json'}, body:JSON.stringify({
                asr_choice:'auto', asr_language:'vi', notes_provider:'chatgpt',
                notes_model:'gpt-6.1-sol', notes_reasoning_effort:'high',
                notes_output_language:'en'})});
            if (!response.ok) throw new Error(await response.text());
            return await response.json();
        }""")
        operator.evaluate(
            """async ({id, epoch, version}) => {
            const response = await fetch(`/api/meetings/${id}/processing/apply-current-settings`, {
              method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify({
                expected_pipeline_epoch:epoch, expected_preferences_version:version})});
            if (!response.ok) throw new Error(await response.text());
        }""",
            {"id": meeting_id, "epoch": state["epoch"], "version": preferences["version"]},
        )
        deadline = time.monotonic() + 30
        while time.monotonic() < deadline:
            state = processing(meeting_id)
            if state and state["state"] == "succeeded":
                break
            operator.wait_for_timeout(100)
        (tmp_path / "processing.json").write_text(json.dumps(state, indent=2))
        assert state and state["state"] == "succeeded", state
        assert {s["kind"]: s["state"] for s in state["steps"]} == {
            "transcription": "succeeded",
            "notes": "succeeded",
        }, state
        with sqlite3.connect(db_path) as db:
            snapshot_id, segment_id = _assert_native_processing_provenance(db, meeting_id, state)
        assert [
            item for item in requests if item[1].startswith("/api/extension/v1/")
        ] == extension_requests
        with context.expect_page() as opened:
            control.locator('[data-action="result"]').click()
        meeting = opened.value
        meeting.wait_for_url(session["upload"]["meetingUrl"])
        meeting.locator("#meeting-tab-transcript").click()
        expect(
            meeting.get_by_text("Synthetic meeting transcript.", exact=True).first
        ).to_be_visible()
        meeting.locator("#meeting-tab-notes").click()
        preview = meeting.locator("#notes-preview")
        expect(preview).to_contain_text("Synthetic meeting notes.")
        expect(preview).to_be_visible()
        citation = preview.locator("a[data-notes-source-link]")
        expect(citation).to_have_text("00:01")
        expect(citation).to_have_attribute(
            "href",
            f"/meetings/{meeting_id}?notes_source={snapshot_id}&segment={segment_id}#transcript",
        )
        meeting.screenshot(path=str(tmp_path / "transcript-and-notes.png"))
        audio = meeting.locator("#meeting-audio")
        audio.evaluate("""element => {
            element.addEventListener('seeked', () => {
                window.citationSeekTime = element.currentTime;
            }, {once: true});
        }""")
        citation.click()
        expect(meeting.locator("#notes-source-view")).to_be_visible()
        expect(meeting.locator("#notes-source-text")).to_have_text("Synthetic meeting transcript.")
        expect(meeting.locator("#notes-source-time")).to_have_text("00:00:01")
        expect(meeting.locator("#notes-source-status")).to_contain_text(
            "Đã tua bản ghi cuộc họp tới 00:00:01", timeout=10000
        )
        seek_time = meeting.wait_for_function("() => window.citationSeekTime").json_value()
        assert seek_time == pytest.approx(1.1, abs=0.1)


def test_native_pairing_success_activates_device_before_any_recording(
    capture_server, paired_capture
):
    _settings, _url, requests, _tls = capture_server
    _context, _worker, operator, control, _tab = paired_capture
    devices = operator.evaluate(
        "async () => (await (await fetch('/api/extension/devices')).json()).devices"
    )
    assert len(devices) == 1
    assert devices[0]["status"] == "active", (
        "Extension reports connected but server still reports pending"
    )
    assert devices[0]["last_seen_at"] is not None
    assert not any(path == "/api/extension/v1/recording-sessions" for _method, path in requests)
    assert not _status(control)["sessions"]


@pytest.mark.parametrize("activation_status", [503])
def test_native_pairing_session_failure_does_not_report_connected(
    capture_server, paired_capture, activation_status
):
    _settings, _url, requests, _tls = capture_server
    _context, _worker, operator, control, _tab = paired_capture
    assert activation_status == 503
    expect(control.locator("#connection-dot")).not_to_have_class("status-dot is-ready")
    expect(control.locator("#pair-button")).to_be_enabled()
    assert not _status(control)["connection"].get("paired")
    devices = operator.evaluate(
        "async () => (await (await fetch('/api/extension/devices')).json()).devices"
    )
    assert devices[0]["status"] == "pending"
    assert devices[0]["last_seen_at"] is None
    assert ("POST", "/api/extension/v1/session") in requests


@pytest.mark.parametrize("activation_status,activation_after", [(503, 1)])
def test_native_repair_session_failure_clears_previous_connected_state(
    capture_server, paired_capture, activation_status, activation_after
):
    _settings, _url, _requests, _tls = capture_server
    _context, _worker, operator, control, _tab = paired_capture
    assert (activation_status, activation_after) == (503, 1)
    devices = operator.evaluate(
        "async () => (await (await fetch('/api/extension/devices')).json()).devices"
    )
    code = _pair_again_code(operator, devices[0]["id"])
    control.locator("#setup-toggle").click()
    control.locator("#pair-code").fill(code)
    control.locator("#pair-button").click()
    expect(control.locator("#global-error")).to_have_text(
        "The server is temporarily unavailable.", timeout=20000
    )
    expect(control.locator("#pair-button")).to_be_enabled()
    assert not _status(control)["connection"].get("paired")
    expect(control.locator("#connection-dot")).not_to_have_class("status-dot is-ready")


def test_release_opt_in_checks_only_github_and_disabling_clears_the_notice(paired_capture):
    # REST fixture follows https://docs.github.com/en/rest/releases/assets#list-release-assets.
    context, worker, _, _, _ = paired_capture
    # The real Chrome permission dialog and alarms use a disposable Xvfb profile.
    # Stub only the external release feed, inside its calling service worker.
    worker.evaluate("""() => {
        const original = self.fetch;
        self.releaseCalls = [];
        self.fetch = (resource, init) => {
            if (!String(resource).startsWith('https://api.github.com/')) {
                return original(resource, init);
            }
            self.releaseCalls.push({url:String(resource), credentials:init.credentials});
            const name = 'asr-studio-extension-v99.0.0.zip';
            const base = 'https://github.com/nguyencanhtrung/asr-studio/releases/download/v99.0.0/';
            const assets = ['', '.sha256', '.metadata.json'].map(suffix => ({
                name:name+suffix, browser_download_url:base+name+suffix, state:'uploaded', size:32
            }));
            return Promise.resolve(Response.json({tag_name:'v99.0.0',draft:false,
                prerelease:false,assets}));
        };
    }""")
    popup = context.new_page()
    popup.goto(f"chrome-extension://{EXTENSION_ID}/popup.html")
    toggle = popup.locator("#release-checks")
    expect(toggle).to_be_visible()
    expect(toggle).not_to_be_checked()
    expect(popup.locator("#release-links")).to_be_hidden()
    assert worker.evaluate("self.releaseCalls.length") == 0
    toggle.click()
    _approve_host_permission(popup, "https://api.github.com")
    expect(toggle).to_be_checked()
    expect(popup.locator("#release-zip")).to_have_text("ZIP v99.0.0")
    popup.wait_for_function("async () => await chrome.action.getBadgeText({}) === 'NEW'")
    assert worker.evaluate("self.releaseCalls") == [
        {
            "url": "https://api.github.com/repos/nguyencanhtrung/asr-studio/releases/latest",
            "credentials": "omit",
        }
    ]
    alarm_name = "asr-extension-production-v1:release-check"
    alarm = worker.evaluate("name => chrome.alarms.get(name)", alarm_name)
    assert alarm["periodInMinutes"] == 1440
    toggle.click()
    expect(toggle).not_to_be_checked()
    expect(popup.locator("#release-links")).to_be_hidden()
    popup.wait_for_function("async () => await chrome.action.getBadgeText({}) === ''")
    assert worker.evaluate("name => chrome.alarms.get(name)", alarm_name) is None
    toggle.click()
    expect(toggle).to_be_checked()
    expect(popup.locator("#release-links")).to_be_visible()
    # Removing host access in Chrome must revoke the preference and its daily alarm.
    assert popup.evaluate("chrome.permissions.remove({origins:['https://api.github.com/*']})")
    expect(toggle).not_to_be_checked()
    expect(popup.locator("#release-links")).to_be_hidden()
    popup.wait_for_function("async name => !(await chrome.alarms.get(name))", arg=alarm_name)


def test_capture_survives_release_permission_denial_and_failed_daily_check(paired_capture):
    context, worker, _, control, tab = paired_capture
    options = context.new_page()
    options.goto(f"chrome-extension://{EXTENSION_ID}/popup.html")
    toggle = options.locator("#release-checks")
    expect(toggle).to_be_visible()
    # Simulate the user's denial at the browser permission boundary.
    options.evaluate("chrome.permissions.request = async () => false")
    toggle.click()
    expect(options.locator("#release-permission")).to_be_visible()
    expect(toggle).not_to_be_checked()
    assert not _status(control)["checksEnabled"]
    options.reload()
    worker.evaluate("""() => {
        const original = self.fetch;
        self.failedReleaseChecks = 0;
        self.fetch = (url, init) => {
            if (String(url).startsWith('https://api.github.com/')) {
                self.failedReleaseChecks++;
                return Promise.reject(new TypeError('network unavailable'));
            }
            return original(url, init);
        };
    }""")
    toggle.click()
    _approve_host_permission(options, "https://api.github.com")
    expect(toggle).to_be_checked()
    assert worker.evaluate("self.failedReleaseChecks") == 1
    options.close()
    popup = NativePopup(context, tab)
    popup.click("#start-button")
    popup.wait_text("#capture-state", "Recording")
    assert popup.evaluate("!document.querySelector('#release-panel').hidden")
    assert popup.evaluate("document.querySelector('#release-links').hidden")
    tab.wait_for_timeout(2200)
    popup.click("#stop-button")
    popup.close()
    deadline = time.monotonic() + 40
    while time.monotonic() < deadline:
        sessions = _status(control)["sessions"]
        if sessions and sessions[0]["upload"]["cleaned"]:
            break
        control.wait_for_timeout(150)
    assert sessions[0]["upload"]["cleaned"]
    assert sessions[0]["upload"]["receipt"]["recording_id"]

    # Chrome may clear an alarm at startup. Remove the now-unused server permission
    # to invoke the same reconciliation function, leaving the GitHub grant in place.
    alarm = "asr-extension-production-v1:release-check"
    server = _status(control)["connection"]["serverUrl"]
    assert control.evaluate(
        """async ([name, server]) => {
        await chrome.alarms.clear(name);
        await chrome.storage.local.set({'asr-extension-production-v1:release-last-attempt': 1});
        return chrome.permissions.remove({origins: [server + '/*']});
    }""",
        [alarm, server],
    )
    deadline = time.monotonic() + 10
    while time.monotonic() < deadline and worker.evaluate("self.failedReleaseChecks") < 2:
        control.wait_for_timeout(100)
    assert worker.evaluate("self.failedReleaseChecks") == 2
    assert worker.evaluate("name => chrome.alarms.get(name)", alarm)["periodInMinutes"] == 1440


@pytest.mark.parametrize(
    "recipe",
    list(product((False, True), repeat=3)),
    ids=lambda value: "native" + "".join("1" if item else "0" for item in value),
)
def test_native_stage_matrix(recipe, capture_server, paired_capture, tmp_path, monkeypatch):
    asr, diarization, notes = recipe
    settings, url, requests, _tls = capture_server
    context, _worker, operator, control, tab = paired_capture
    db_path = database_path(settings.data_dir)
    saved_policy = _configure_native_recipe(operator, recipe)
    assert saved_policy["policy"] == {
        "asr": asr,
        "diarization": diarization,
        "notes": notes,
    }
    expected_pinned = {
        "asr_choice": "auto",
        "asr_language": "vi",
        "notes_provider": "chatgpt",
        "notes_model": "gpt-6.1-sol",
        "notes_reasoning_effort": "high",
        "notes_output_language": "en",
    }

    hidden_models = []
    unavailable = []
    if not asr:
        unavailable.append(settings.asr_model_path)
    if not asr or not diarization:
        unavailable.append(settings.diarization_model_path)
    for path in unavailable:
        assert path.is_relative_to(tmp_path) and path.is_dir()
        hidden = path.with_name(path.name + "-fixture-hidden")
        path.rename(hidden)
        hidden_models.append((path, hidden))
        assert not path.exists()

    worker_scope = (
        synthetic_processing_worker(settings, tmp_path, monkeypatch) if asr else nullcontext()
    )
    with worker_scope:
        if not asr:
            catalog = operator.evaluate("async () => (await fetch('/api/asr-models')).json()")
            assert catalog["asr_models"] and all(
                not model["ready"] for model in catalog["asr_models"]
            )
        if not asr or not diarization:
            capability = operator.evaluate(
                "async () => (await fetch('/api/diarization-capability')).json()"
            )
            assert capability["community_1"]["operator_prepared"] is False
            assert capability["community_1"]["reason"] == "model_unavailable"
            if asr:
                assert capability["off"]["ready"] is True
        with hold_derivative_normalization(monkeypatch) as normalizing:
            popup = NativePopup(context, tab)
            popup.click("#start-button")
            popup.wait_text("#capture-state", "Recording")
            popup.close()
            deadline = time.monotonic() + 20
            session = None
            while time.monotonic() < deadline:
                sessions = _status(control)["sessions"]
                session = sessions[0] if sessions else None
                if session and session["capture"]["chunkCount"] > 0:
                    break
                control.wait_for_timeout(100)
            assert session and session["capture"]["chunkCount"] > 0, session
            control.locator("#stop-button").click()
            assert normalizing.wait(timeout=30), "derivative normalization never started"
            expect(control.locator(".session-title")).to_have_text(
                "Server saved the raw audio", timeout=20000
            )
            [session] = _status(control)["sessions"]
            receipt = session["upload"]["receipt"]
            assert session["capture"]["captureComplete"]
            assert session["upload"]["cleaned"]
            assert receipt and receipt["chunk_count"] == session["capture"]["chunkCount"]
            session_id = receipt["recording_id"]
            with sqlite3.connect(db_path) as db:
                raw = db.execute(
                    "SELECT sessions.state, sessions.receipt_at, sessions.raw_key, "
                    "recordings.meeting_id, recordings.storage_key "
                    "FROM extension_recording_sessions AS sessions "
                    "JOIN recordings ON recordings.extension_session_id = sessions.id "
                    "WHERE sessions.id = ?",
                    (session_id,),
                ).fetchone()
                assert db.execute("SELECT count(*) FROM processing_workflows").fetchone() == (0,)
                assert db.execute("SELECT count(*) FROM tasks").fetchone() == (0,)
            assert raw and raw[0] in {"archived", "finalizing"} and raw[1] and raw[2]
            assert raw[4] is None
            raw_audio = settings.data_dir / raw[2]
            assert raw_audio.is_file() and raw_audio.stat().st_size == receipt["total_bytes"]
            meeting_id = raw[3]

        deadline = time.monotonic() + 60
        ready = None
        while time.monotonic() < deadline:
            with sqlite3.connect(db_path) as db:
                ready = db.execute(
                    "SELECT sessions.state, sessions.raw_key, recordings.storage_key "
                    "FROM extension_recording_sessions AS sessions "
                    "JOIN recordings ON recordings.extension_session_id = sessions.id "
                    "WHERE sessions.id = ?",
                    (session_id,),
                ).fetchone()
                workflow_count = db.execute("SELECT count(*) FROM processing_workflows").fetchone()[
                    0
                ]
            if ready and ready[0] == "ready" and ready[2] and workflow_count == 1:
                break
            operator.wait_for_timeout(150)
        assert ready and ready[0] == "ready" and ready[2] and workflow_count == 1, ready
        assert ready[1] != ready[2]
        assert (settings.data_dir / ready[1]).is_file()
        assert (settings.data_dir / ready[2]).is_file()

        state = _wait_native_processing(
            operator,
            meeting_id,
            lambda value: (
                value["state"] == "succeeded"
                and all(step["state"] in {"succeeded", "skipped"} for step in value["steps"])
            ),
        )
        assert state["stage_policy"] == {"format_version": 1, **saved_policy["policy"]}
        assert state["pinned"] == expected_pinned
        steps = {step["kind"]: step for step in state["steps"]}
        if asr:
            assert steps["transcription"]["state"] == "succeeded"
            assert steps["notes"]["state"] == ("succeeded" if notes else "skipped")
            expected_kinds = ["notes", "transcription"] if notes else ["transcription"]
        else:
            assert steps["transcription"]["state"] == "skipped"
            assert steps["notes"]["state"] == "skipped"
            expected_kinds = []

        with sqlite3.connect(db_path) as db:
            assert db.execute("SELECT kind FROM tasks ORDER BY kind").fetchall() == [
                (kind,) for kind in expected_kinds
            ]
            generations = db.execute(
                "SELECT id, diarization_mode, diarization_model_name, regular_turn_count, "
                "exclusive_turn_count, alignment_policy FROM transcript_generations"
            ).fetchall()
            notes_rows = db.execute(
                "SELECT revisions.source_snapshot_id, sources.generation_id "
                "FROM notes_revisions AS revisions "
                "JOIN notes_sources AS sources ON sources.id = revisions.source_snapshot_id"
            ).fetchall()
            assert db.execute("SELECT count(*) FROM processing_workflows").fetchone() == (1,)
            if asr:
                assert len(generations) == 1
                generation = generations[0]
                assert generation[1:] == (
                    "community-1" if diarization else "off",
                    "Community-1" if diarization else None,
                    1 if diarization else 0,
                    1 if diarization else 0,
                    "community-1-exclusive-max-overlap-v1" if diarization else None,
                )
                segment = db.execute(
                    "SELECT start_seconds, end_seconds, text, original_speaker_id, speaker_id "
                    "FROM transcript_segments WHERE generation_id = ?",
                    (generation[0],),
                ).fetchone()
                assert segment[:3] == (1.1, 1.5, "Synthetic meeting transcript.")
                if diarization:
                    assert segment[3:] == ("SPEAKER_00", "SPEAKER_00")
                else:
                    assert segment[3:] == (None, None)
            else:
                assert generations == []
            if asr and notes:
                assert len(notes_rows) == 1
                assert steps["notes"]["source_snapshot_id"] == notes_rows[0][0]
                assert steps["notes"]["source_generation_id"] == notes_rows[0][1]
                source_row = db.execute(
                    "SELECT generation_id, source_version, snapshot_json "
                    "FROM notes_sources WHERE id = ?",
                    (notes_rows[0][0],),
                ).fetchone()
                assert source_row[:2] == (generation[0], 1)
                source = json.loads(source_row[2])
                assert source["generation_id"] == generation[0] and source["source_version"] == 1
                segment_id = db.execute(
                    "SELECT id FROM transcript_segments WHERE generation_id = ?", (generation[0],)
                ).fetchone()[0]
                expected_speaker = "SPEAKER_00" if diarization else None
                assert source["segments"] == [
                    {
                        "id": segment_id,
                        "sequence": 0,
                        "start_seconds": 1.1,
                        "end_seconds": 1.5,
                        "text": "Synthetic meeting transcript.",
                        "original_speaker_id": expected_speaker,
                        "speaker_id": expected_speaker,
                        "speaker_name": "Speaker 1" if diarization else None,
                    }
                ]
            else:
                assert notes_rows == []

        # Matrix 001 proves that a later manual transcript does not auto-create
        # Notes even though the pinned Notes switch was on.
        if recipe == (False, False, True):
            for path, hidden in hidden_models:
                hidden.rename(path)
            with synthetic_processing_worker(settings, tmp_path, monkeypatch):
                accepted = operator.evaluate(
                    """async ({meetingId, requestId}) => {
                        const response = await fetch('/api/tasks', {
                            method: 'POST', headers: {'Content-Type': 'application/json'},
                            body: JSON.stringify({meeting_id: meetingId, request_id: requestId,
                                language_hint: 'vi', asr_model: 'auto'})
                        });
                        if (response.status !== 202) throw new Error(await response.text());
                        return await response.json();
                    }""",
                    {"meetingId": meeting_id, "requestId": f"manual-native-{uuid.uuid4().hex}"},
                )
                assert accepted["status"] == "accepted"
                task_id = accepted["id"]
                deadline = time.monotonic() + 45
                task_status = None
                while time.monotonic() < deadline:
                    with sqlite3.connect(db_path) as db:
                        task_status = db.execute(
                            "SELECT status FROM tasks WHERE id = ?", (task_id,)
                        ).fetchone()
                    if task_status == ("succeeded",):
                        break
                    operator.wait_for_timeout(150)
                assert task_status == ("succeeded",)
            state = _native_processing(operator, meeting_id)
            assert {step["kind"]: step for step in state["steps"]}["notes"]["state"] == "skipped"
            with sqlite3.connect(db_path) as db:
                assert db.execute("SELECT kind FROM tasks ORDER BY kind").fetchall() == [
                    ("transcription",)
                ]
                assert db.execute("SELECT count(*) FROM notes_revisions").fetchone() == (0,)

        # Rendered stage guards use the actual meeting page and never promote a
        # skipped stage to generated-output-complete.
        skipped = {
            "transcription": not asr,
            "notes": not asr or not notes,
        }
        if any(skipped.values()):
            meeting_page = context.new_page()
            try:
                meeting_page.goto(f"{url}/meetings/{meeting_id}")
                expect(meeting_page.locator("#processing-details-toggle")).to_be_visible(
                    timeout=20000
                )
                expect(meeting_page.locator("#processing-details")).to_be_hidden()
                meeting_page.locator("#processing-details-toggle").click()
                expect(meeting_page.locator("#processing-details")).to_be_visible()
                rendered = meeting_page.locator(".automatic-processing-step").evaluate_all(
                    """elements => elements.map(element => ({
                        kind: element.dataset.kind,
                        state: element.dataset.state,
                        text: element.innerText
                    }))"""
                )
                for index, item in enumerate(rendered):
                    kind = ("transcription", "notes")[index]
                    if skipped[kind]:
                        assert item["state"] == "skipped", item
                        assert "Đã bỏ qua" in item["text"] or "Skipped" in item["text"], item
                        assert "Complete" not in item["text"] and "Hoàn tất" not in item["text"], (
                            item
                        )
            finally:
                meeting_page.close()

        before_default_change = _native_processing(operator, meeting_id)
        _set_native_stage_policy(operator, tuple(not value for value in recipe))
        after_default_change = _native_processing(operator, meeting_id)
        assert after_default_change["stage_policy"] == before_default_change["stage_policy"]
        assert after_default_change["pinned"] == before_default_change["pinned"] == expected_pinned
        assert after_default_change["current_source"] == before_default_change["current_source"]
        with sqlite3.connect(db_path) as db:
            assert db.execute("SELECT count(*) FROM processing_workflows").fetchone() == (1,)
