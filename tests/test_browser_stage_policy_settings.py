"""Real-browser coverage for the Settings stage-policy form (#277).

The operator gate command changes admission without bumping the shared
preference version, so entering Automatic processing must revalidate it. The
unset-provider copy must follow the committed stage policy.
"""

from __future__ import annotations

import os
import re
import threading
from pathlib import Path

import pytest
from playwright.sync_api import expect
from test_browser_history import live as live  # noqa: F401
from test_browser_history import signed_in as signed_in

from asr_studio import processing_routes
from asr_studio.processing import set_processing_stage_gate

pytestmark = pytest.mark.browser

SHOTS = Path(os.environ.get("ASR_STAGE_POLICY_SHOTS", "/tmp/asr-277-batch/settings-ui"))
STAGE_URL = "/api/processing-stage-policy/v1"
STATUS = {
    ("vi", "enabled"): "Đã tải công tắc xử lý từ máy chủ.",
    ("en", "enabled"): "Processing switches loaded from the server.",
    ("vi", "disabled"): "Máy chủ chưa cho phép chạy stage. Bản ghi không được xem là đã xử lý.",
    ("en", "disabled"): (
        "The server does not allow stages to run. Do not treat the recording as processed."
    ),
    ("vi", "error"): "Không xác minh được công tắc xử lý.",
    ("en", "error"): "The processing switches could not be verified.",
}


def _request(page, path, method="GET", payload=None):
    outcome = page.evaluate(
        """async ({path, method, payload}) => {
            const options = {method};
            if (payload !== null) {
                options.headers = {'Content-Type': 'application/json'};
                options.body = JSON.stringify(payload);
            }
            const response = await fetch(path, options);
            return [response.status, await response.json()];
        }""",
        {"path": path, "method": method, "payload": payload},
    )
    assert outcome[0] == 200, outcome
    return outcome[1]


def _page(signed_in, language, width):
    context, page = signed_in(viewport={"width": width, "height": 860})
    page.evaluate("(lang) => localStorage.setItem('asr-studio:lang', lang)", language)
    page.reload(wait_until="domcontentloaded")
    return context, page


def _enter_processing(page, width):
    """Enter the section through its own top-level settings tab."""
    page.locator("#settings-tab-processing").click()
    expect(page.locator("#settings-panel-processing")).to_be_visible()


def _hold_stage_read(monkeypatch, *, fail=False):
    entered, release = threading.Event(), threading.Event()
    read_policy = processing_routes.processing_stage_policy

    def held(*args, **kwargs):
        entered.set()
        assert release.wait(timeout=15), "test did not release the stage-policy GET"
        if fail:
            raise RuntimeError("held stage-policy read failed")
        return read_policy(*args, **kwargs)

    monkeypatch.setattr(processing_routes, "processing_stage_policy", held)
    return entered, release


def _shot(page, locator, name):
    SHOTS.mkdir(parents=True, exist_ok=True)
    locator.scroll_into_view_if_needed()
    page.screenshot(path=str(SHOTS / name))


def _settled_form(page):
    expect(page.locator("#processing-stage-policy-form")).to_have_attribute("aria-busy", "false")
    expect(page.locator("#automatic-preferences-form")).to_have_attribute("aria-busy", "false")


@pytest.mark.parametrize(
    ("language", "width"), [("vi", 1440), ("en", 390)], ids=["vi-1440", "en-390"]
)
@pytest.mark.parametrize(
    ("start", "end"), [("enabled", "disabled"), ("disabled", "enabled")], ids=["disable", "enable"]
)
def test_section_entry_revalidates_operator_gate_and_keeps_draft_and_focus(
    live, signed_in, monkeypatch, language, width, start, end
):
    data_dir = live.settings.data_dir
    set_processing_stage_gate(data_dir, admission=start)
    context, page = _page(signed_in, language, width)
    try:
        page.locator("#settings-open").click()
        _enter_processing(page, width)
        _settled_form(page)
        status = page.locator("#processing-stage-policy-status")
        admission = page.locator("#processing-stage-policy-admission")
        diarization = page.locator("#processing-stage-policy-diarization")
        notes = page.locator("#processing-stage-policy-notes")
        expect(status).to_have_text(STATUS[(language, start)])
        expect(admission).to_contain_text(start, use_inner_text=False)
        diarization.uncheck()  # a dirty edit that must survive leaving and re-entering
        version = _request(page, STAGE_URL)["preference_version"]

        page.locator("#settings-tab-asr").click()
        expect(page.locator("#settings-panel-processing")).to_be_hidden()
        set_processing_stage_gate(data_dir, admission=end)
        assert _request(page, STAGE_URL)["preference_version"] == version

        entered, release = _hold_stage_read(monkeypatch)
        _enter_processing(page, width)
        assert entered.wait(timeout=5), "entering the section did not GET the stage policy"
        # The read is in the background: the user can keep editing a focused switch.
        expect(notes).to_be_enabled()
        notes.focus()
        page.keyboard.press("Space")
        expect(notes).not_to_be_checked()
        expect(status).to_have_text(STATUS[(language, start)])
        release.set()

        expect(status).to_have_text(STATUS[(language, end)])
        expect(admission).to_contain_text(end, use_inner_text=False)
        assert page.evaluate("document.activeElement?.id") == "processing-stage-policy-notes"
        expect(diarization).not_to_be_checked()
        expect(notes).not_to_be_checked()
        expect(page.locator("#processing-stage-policy-asr")).to_be_checked()
        expect(page.locator("#processing-stage-policy-save")).to_be_enabled()
        expect(page.locator("#processing-stage-policy-error")).to_be_hidden()
        expect(page.locator("#processing-stage-policy-version")).to_have_text(
            f"v{version}", use_inner_text=False
        )
        assert page.evaluate(
            "document.documentElement.scrollWidth <= document.documentElement.clientWidth"
        )
        # Evidence only, after the focus assertion: show the refreshed admission.
        page.locator(".stage-policy-advanced summary").click()
        _shot(page, admission, f"revalidate-{start}-to-{end}-{language}-{width}.png")
    finally:
        context.close()


@pytest.mark.parametrize(
    ("language", "width"), [("vi", 1440), ("en", 390)], ids=["vi-1440", "en-390"]
)
def test_failed_section_entry_read_keeps_draft_focus_and_reports_unverified(
    live, signed_in, monkeypatch, language, width
):
    context, page = _page(signed_in, language, width)
    try:
        page.locator("#settings-open").click()
        _enter_processing(page, width)
        _settled_form(page)
        notes = page.locator("#processing-stage-policy-notes")
        status = page.locator("#processing-stage-policy-status")
        page.locator("#settings-tab-asr").click()

        entered, release = _hold_stage_read(monkeypatch, fail=True)
        _enter_processing(page, width)
        assert entered.wait(timeout=5), "entering the section did not GET the stage policy"
        notes.focus()
        page.keyboard.press("Space")
        expect(notes).not_to_be_checked()
        release.set()

        expect(status).to_have_text(STATUS[(language, "error")])
        expect(page.locator("#processing-stage-policy-error")).to_be_visible()
        assert page.evaluate("document.activeElement?.id") == "processing-stage-policy-notes"
        expect(notes).not_to_be_checked()
        expect(page.locator("#processing-stage-policy-save")).to_be_disabled()
        expect(page.locator("#processing-stage-policy-reload")).to_be_enabled()
        _shot(page, status, f"revalidate-failed-{language}-{width}.png")
    finally:
        context.close()


UNSET_PROVIDER = {
    ("vi", "on"): (
        "Không chọn provider notes. Transcript có thể hoàn tất; notes sẽ chờ đến khi bạn "
        "chọn provider."
    ),
    ("en", "on"): (
        "No notes provider is selected. The transcript can finish; notes will wait until "
        "you choose a provider."
    ),
    ("vi", "notes_off"): (
        "Không chọn provider notes. Notes đang tắt trong công tắc đã lưu nên sẽ bị bỏ "
        "qua, không chờ provider; transcript vẫn có thể hoàn tất."
    ),
    ("en", "notes_off"): (
        "No notes provider is selected. Notes is off in the saved switches, so it is "
        "skipped instead of waiting for a provider; the transcript can still finish."
    ),
    ("vi", "asr_off"): (
        "Không chọn provider notes. ASR đang tắt trong công tắc đã lưu nên bản ghi mới "
        "không có transcript và Notes sẽ bị bỏ qua, không chờ provider."
    ),
    ("en", "asr_off"): (
        "No notes provider is selected. ASR is off in the saved switches, so new "
        "recordings get no transcript and Notes is skipped instead of waiting for a "
        "provider."
    ),
}
INTRO = {
    "vi": (
        "Khi ASR và Notes đều bật trong công tắc đã lưu, không chọn provider nghĩa là "
        "transcript vẫn có thể hoàn tất nhưng notes sẽ chờ. Khi một trong hai tắt, Notes "
        "bị bỏ qua thay vì chờ."
    ),
    "en": (
        "When ASR and Notes are both on in the saved switches, a missing provider lets "
        "the transcript finish while notes wait. When either is off, Notes is skipped "
        "instead of waiting."
    ),
}


@pytest.mark.parametrize(
    ("language", "width"), [("vi", 1440), ("en", 390)], ids=["vi-1440", "en-390"]
)
@pytest.mark.parametrize("policy", ["notes_off", "asr_off"])
def test_unset_provider_copy_follows_committed_stage_policy(
    live, signed_in, language, width, policy
):
    context, page = _page(signed_in, language, width)
    try:
        page.locator("#settings-open").click()
        _enter_processing(page, width)
        _settled_form(page)
        help_text = page.locator("#automatic-preferences-provider-help")
        intro = page.locator("#settings-panel-processing .connections-intro")
        expect(intro).to_contain_text(INTRO[language])
        expect(help_text).to_have_text(UNSET_PROVIDER[(language, "on")])

        # Commit through the form so the copy follows the acknowledged save.
        switch = "notes" if policy == "notes_off" else "asr"
        page.locator(f"#processing-stage-policy-{switch}").uncheck()
        # An unsaved switch does not change what the server will do.
        expect(help_text).to_have_text(UNSET_PROVIDER[(language, "on")])
        page.locator("#processing-stage-policy-save").click()
        expect(page.locator("#processing-stage-policy-notice")).not_to_be_empty()
        expect(help_text).to_have_text(UNSET_PROVIDER[(language, policy)])
        assert _request(page, "/api/processing-preferences")["notes"]["provider"] is None

        # Reopening Settings reads the committed policy again; the copy stays truthful.
        page.keyboard.press("Escape")
        page.locator("#settings-open").click()
        _enter_processing(page, width)
        _settled_form(page)
        expect(help_text).to_have_text(UNSET_PROVIDER[(language, policy)])
        assert page.evaluate(
            "document.documentElement.scrollWidth <= document.documentElement.clientWidth"
        )
        _shot(page, help_text, f"unset-provider-{policy}-{language}-{width}.png")
    finally:
        context.close()


def test_stage_switches_are_switches_and_rail_follows_saved_policy_not_draft(live, signed_in):
    context, page = _page(signed_in, "en", 1440)
    try:
        page.locator("#settings-open").click()
        _enter_processing(page, 1440)
        _settled_form(page)
        asr = page.locator("#processing-stage-policy-asr")
        notes = page.locator("#processing-stage-policy-notes")
        rail = page.locator("#processing-stage-pipeline-steps li")
        for stage in (asr, notes):
            expect(stage).to_have_attribute("role", "switch")
        # The saved default has every stage on: five steps from the recording to the notes.
        expect(rail).to_have_text(
            [
                "Extension recording",
                "Server stored the audio",
                "ASR",
                "Speaker diarization",
                "Notes",
            ]
        )
        notes.focus()
        page.keyboard.press("Space")  # a draft edit: the switch moves, the saved rail does not
        expect(notes).not_to_be_checked()
        expect(rail).to_have_count(5)
        assert (
            page.evaluate(
                "getComputedStyle(document.querySelector('#processing-stage-policy-asr')).appearance"
            )
            == "none"
        )
        expect(asr).to_have_js_property("offsetWidth", 39)
    finally:
        context.close()


@pytest.mark.parametrize("language", ["vi", "en"])
def test_settings_show_gate_state_and_copyable_enable_command_without_gui_enable_button(
    live, signed_in, language
):
    context, page = _page(signed_in, language, 1280)
    try:
        cmd = (
            "docker compose exec -T app python -m asr_studio.cli "
            "stage-policy enable --acknowledge-old-processes-stopped --json"
        )
        page.locator("#settings-open").click()
        _enter_processing(page, 1280)
        _settled_form(page)
        gate = page.locator("#processing-stage-policy-gate")
        expect(gate).to_be_visible()
        expect(page.locator("#processing-stage-policy-gate-state")).to_have_text(
            "Enabled" if language == "en" else "Bật"
        )
        expect(page.locator("#processing-stage-policy-command")).to_have_text(cmd)
        assert page.locator("#processing-stage-policy-enable").count() == 0
        assert gate.get_by_role("button", name=re.compile(r"Bật|Enable", re.I)).count() == 0

        # Disabled admission state shows Tạm dừng/Paused + reason + copyable CLI command.
        page.locator("#settings-tab-asr").click()
        expect(page.locator("#settings-panel-processing")).to_be_hidden()
        set_processing_stage_gate(live.settings.data_dir, admission="disabled")
        _enter_processing(page, 1280)
        _settled_form(page)
        expect(page.locator("#processing-stage-policy-gate-state")).to_have_text(
            "Paused" if language == "en" else "Tạm dừng"
        )
        expect(page.locator("#processing-stage-policy-gate-reason")).not_to_be_empty()
        context.grant_permissions(["clipboard-read", "clipboard-write"], origin=live.url)
        page.locator("#processing-stage-policy-command-copy").click()
        expect(page.locator("#processing-stage-policy-command-status")).to_have_text(
            "Command copied." if language == "en" else "Đã sao chép lệnh."
        )
        assert page.evaluate("navigator.clipboard.readText()") == cmd

        # When clipboard access is denied, fallback selects the command textarea for Ctrl+C.
        page.evaluate(
            """() => Object.defineProperty(navigator, 'clipboard', {
                configurable: true,
                value: { writeText: async () => { throw new Error('clipboard denied'); } },
            })"""
        )
        page.locator("#processing-stage-policy-command-copy").click()
        expect(page.locator("#processing-stage-policy-command-status")).to_have_text(
            "Command selected. Press Ctrl+C or ⌘C to copy."
            if language == "en"
            else "Lệnh đã được chọn. Nhấn Ctrl+C hoặc ⌘C để sao chép."
        )
        selection = page.evaluate(
            """() => {
                const el = document.getElementById('processing-stage-policy-command');
                return {
                    activeId: document.activeElement?.id,
                    start: el.selectionStart,
                    end: el.selectionEnd,
                    selected: el.value.slice(el.selectionStart, el.selectionEnd),
                };
            }"""
        )
        assert selection == {
            "activeId": "processing-stage-policy-command",
            "start": 0,
            "end": len(cmd),
            "selected": cmd,
        }
    finally:
        set_processing_stage_gate(live.settings.data_dir, admission="enabled")
        context.close()
