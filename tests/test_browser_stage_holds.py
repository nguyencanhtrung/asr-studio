"""Real-app proof for a default-disabled stage-policy hold."""

from __future__ import annotations

import hashlib
import os
import sqlite3
import threading
import uuid
from itertools import product
from pathlib import Path

import pytest
from playwright.sync_api import expect
from test_browser_automatic_processing import _processing_request
from test_browser_history import live as live
from test_browser_history import open_page
from test_browser_history import signed_in as signed_in

from asr_studio.extension_auth import ExtensionSessionIdentity
from asr_studio.extension_ingest import (
    _process_archive_session,
    begin_chunk,
    create_recording_session,
    finalize_recording_session,
    publish_ready_derivative,
    record_recording_interruption,
)
from asr_studio.processing import (
    cancel_workflow,
    processing_stage_policy,
    save_processing_stage_policy,
    set_processing_stage_gate,
)
from asr_studio.recordings import update_meeting
from asr_studio.storage import database_path, initialize

pytestmark = pytest.mark.browser
RUN_RENDERED = Path(os.environ.get("ASR_STAGE_HOLDS_RENDERED", "/tmp/asr-stage-holds-rendered"))


def _manifest(content: bytes, *, interrupted: bool = False) -> dict[str, object]:
    digest = hashlib.sha256(content).hexdigest()
    lines = f"v1\n0:0:{len(content)}:{digest}\n".encode()
    return {
        "finalize_id": "stage-hold-finalize",
        "capture_epoch": "stage-hold-capture",
        "epoch": 1,
        "capture_complete": not interrupted,
        **({"interruption_code": "source_ended"} if interrupted else {}),
        "total_bytes": len(content),
        "chunk_count": 1,
        "manifest_hash": hashlib.sha256(lines).hexdigest(),
        "chunks": [{"sequence": 0, "offset": 0, "length": len(content), "sha256": digest}],
    }


def _create_ready_format1_workflow(
    live,
    client_id: str,
    *,
    interrupted: bool = False,
    policy: tuple[bool, bool, bool] | None = None,
    admission: str | None = None,
) -> str:
    """Use the real extension receipt/handoff boundary with disposable test bytes.

    ``policy`` (ASR, diarization, Notes) and ``admission`` are committed through the real
    operator/preference functions before the ready handoff reads them.
    """
    data_dir = live.settings.data_dir
    initialize(data_dir)
    if admission is not None:
        set_processing_stage_gate(data_dir, admission=admission)
    if policy is not None:
        asr, diarization, notes = policy
        save_processing_stage_policy(
            data_dir,
            expected_preference_version=processing_stage_policy(data_dir)["preference_version"],
            format_version=1,
            asr=asr,
            diarization=diarization,
            notes=notes,
        )
    identity = ExtensionSessionIdentity(
        device_record_id=f"device-{client_id}",
        owner_id=f"owner-{client_id}",
        device_id=f"extension-{client_id}",
        server_url=live.url,
        generation=1,
        scope="ingest",
    )
    payload = {
        "client_recording_id": client_id,
        "capture_epoch": "stage-hold-capture",
        "mime_type": "audio/webm;codecs=opus",
        "title": f"Stage hold {client_id}",
        "metadata": {"channels": 1, "sample_rate": 48000},
        "stage_policy": {"format_version": 1},
    }
    created, status = create_recording_session(
        data_dir,
        identity=identity,
        payload=payload,
        backend_id="s" * 32,
        settings=live.settings,
    )
    assert status == 201, created
    session_id = str(created["id"])
    content = f"disposable-stage-hold-{client_id}".encode()
    digest = hashlib.sha256(content).hexdigest()
    lease = begin_chunk(
        data_dir,
        identity=identity,
        session_id=session_id,
        sequence=0,
        offset=0,
        sha256=digest,
        epoch=1,
        declared_length=len(content),
        settings=live.settings,
    )
    lease.write(content)
    assert lease.commit()["next_offset"] == len(content)
    if interrupted:
        record_recording_interruption(
            data_dir,
            identity=identity,
            session_id=session_id,
            epoch=1,
            interruption_code="source_ended",
            backend_id="s" * 32,
            settings=live.settings,
        )
    finalized = finalize_recording_session(
        data_dir,
        identity=identity,
        session_id=session_id,
        payload=_manifest(content, interrupted=interrupted),
        backend_id="s" * 32,
        settings=live.settings,
    )
    assert finalized["state"] == "finalizing"
    _process_archive_session(
        data_dir,
        session_id,
        settings=live.settings,
        stop_event=threading.Event(),
    )
    with sqlite3.connect(database_path(data_dir)) as connection:
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        connection.execute("BEGIN IMMEDIATE")
        assert publish_ready_derivative(
            connection,
            session_id,
            derivative_key=f"extension-derivatives/{session_id}.m4a",
            duration_seconds=1.0,
        )
        connection.commit()
        meeting_id = connection.execute(
            "SELECT meeting_id FROM recordings WHERE extension_session_id = ?", (session_id,)
        ).fetchone()[0]
    return str(meeting_id)


@pytest.mark.parametrize(
    ("width", "theme", "language"),
    list(product((1440, 390), ("light", "dark"), ("vi", "en"))),
    ids=[
        f"{'desktop' if width == 1440 else 'mobile'}-{language}-{theme}"
        for width, theme, language in product((1440, 390), ("light", "dark"), ("vi", "en"))
    ],
)
def test_disabled_format1_hold_has_guidance_and_only_cancel_is_keyboard_action(
    live, signed_in, width, theme, language
):
    context, bootstrap = signed_in(
        color_scheme=theme,
        viewport={"width": width, "height": 900},
    )
    try:
        context.add_init_script(f"localStorage.setItem('asr-studio:lang', {language!r})")
        meeting_id = _create_ready_format1_workflow(
            live, f"{language}-{width}-{uuid.uuid4().hex}", admission="disabled"
        )
        gate = _processing_request(bootstrap, "/api/processing-stage-policy/v1")
        assert gate["admission"]["state"] == "disabled"
        page = open_page(context, live, f"/meetings/{meeting_id}")

        workflow = _processing_request(page, f"/api/meetings/{meeting_id}/processing")
        assert workflow["state"] == "needs_attention"
        assert workflow["steps"][0]["waiting_reason"] == "stage_policy_admission_disabled"
        expect(page.locator("#automatic-processing-panel")).to_be_visible()
        expect(page.locator("#automatic-processing-message")).to_contain_text(
            (
                "Máy chủ chưa cho phép tự động xử lý. Kiểm tra cấu hình rồi tải lại trạng thái; "
                "ứng dụng không tự thử lại."
            )
            if language == "vi"
            else (
                "The server has not enabled automatic processing. Check the configuration "
                "and reload the status; "
                "the app will not retry automatically."
            )
        )
        expect(page.locator("#automatic-processing-state")).to_contain_text(
            "Cần xử lý" if language == "vi" else "Needs attention"
        )
        expect(page.locator("#automatic-processing-state")).not_to_contain_text(
            "Cần xác nhận" if language == "vi" else "Confirmation needed"
        )
        expect(page.locator("#automatic-processing-message")).not_to_contain_text("Confirm")
        expect(page.locator("#automatic-processing-source")).to_contain_text(
            "Nguồn hiện tại được giữ nguyên"
            if language == "vi"
            else "The current source is preserved"
        )
        expect(page.locator("#automatic-processing-source")).not_to_contain_text("Xác nhận")
        for selector in (
            "#automatic-processing-retry-notes",
            "#automatic-processing-apply-settings",
            "#automatic-processing-use-source",
        ):
            expect(page.locator(selector)).to_be_hidden()
        expect(page.locator("#automatic-processing-error")).to_be_hidden()
        RUN_RENDERED.mkdir(parents=True, exist_ok=True)
        page.locator("#automatic-processing-panel").screenshot(
            path=str(RUN_RENDERED / f"stage-hold-{width}-{theme}-{language}.png")
        )

        cancel = page.locator("#automatic-processing-cancel")
        expect(cancel).to_be_visible()
        cancel.focus()
        expect(cancel).to_be_focused()
        cancel.press("Enter")
        expect(page.locator("#automatic-processing-message")).to_contain_text(
            "Đã hủy xử lý tự động" if language == "vi" else "Automatic processing was canceled"
        )
    finally:
        context.close()


def _track_mutation_posts(page) -> list[str]:
    posts: list[str] = []
    page.on(
        "request",
        lambda request: (
            posts.append(request.url)
            if request.method == "POST" and "/processing/" in request.url
            else None
        ),
    )
    return posts


@pytest.mark.parametrize("language", ["vi", "en"])
def test_asr_off_interrupted_prefix_explains_interruption_and_confirms_recorded_part(
    live, signed_in, language
):
    context, _bootstrap = signed_in(viewport={"width": 1024, "height": 900})
    try:
        context.add_init_script(f"localStorage.setItem('asr-studio:lang', {language!r})")
        meeting_id = _create_ready_format1_workflow(
            live,
            f"asr-off-{language}-{uuid.uuid4().hex}",
            interrupted=True,
            policy=(False, False, True),
            admission="enabled",
        )
        page = open_page(context, live, f"/meetings/{meeting_id}")
        workflow = _processing_request(page, f"/api/meetings/{meeting_id}/processing")
        assert workflow["state"] == "needs_attention"
        assert workflow["attention_reason"] == "interrupted_recording"
        assert {step["waiting_reason"] for step in workflow["steps"]} == {"skipped_asr_disabled"}
        posts = _track_mutation_posts(page)
        vi = language == "vi"
        expect(page.locator("#automatic-processing-message")).to_have_text(
            "Bản ghi bị gián đoạn. ASR và Notes đang tắt cho workflow này; "
            "xác nhận để giữ phần đã ghi."
            if vi
            else "The recording was interrupted. ASR and Notes are off for this workflow; "
            "confirm to keep the recorded part."
        )
        steps = page.locator("#automatic-processing-steps .automatic-processing-step-reason")
        expect(steps.nth(0)).to_have_text(
            "ASR đang tắt trong recipe của workflow nên không chép lời."
            if vi
            else "ASR is off in the workflow recipe, so no transcription runs."
        )
        expect(steps.nth(1)).to_have_text(
            "Notes cần transcript từ ASR, nhưng ASR đang tắt trong recipe của workflow."
            if vi
            else "Notes needs a transcript from ASR, but ASR is off in the workflow recipe."
        )
        source = page.locator("#automatic-processing-use-source")
        expect(source).to_have_text("Xác nhận phần đã ghi" if vi else "Confirm recorded part")
        source.focus()
        source.press("Enter")
        expect(page.locator("#automatic-processing-notice")).to_have_text(
            "Đã xác nhận thông tin cuộc họp. ASR và Notes đang tắt; bản ghi sẽ giữ nguyên."
            if vi
            else "Meeting information confirmed. ASR and Notes are off; "
            "the recording will stay unchanged."
        )
        expect(page.locator("#automatic-processing-title")).to_be_focused()
        expect(page.locator("#automatic-processing-panel")).to_have_attribute("aria-busy", "false")
        assert [url.rsplit("/", 1)[-1] for url in posts] == ["use-current-source"]
    finally:
        context.close()


def test_preflight_with_changed_source_sends_nothing_until_a_new_click(live, signed_in):
    context, _bootstrap = signed_in(viewport={"width": 1024, "height": 900})
    try:
        meeting_id = _create_ready_format1_workflow(
            live,
            f"changed-{uuid.uuid4().hex}",
            interrupted=True,
            policy=(True, False, True),
            admission="enabled",
        )
        page = open_page(context, live, f"/meetings/{meeting_id}")
        posts = _track_mutation_posts(page)
        source = page.locator("#automatic-processing-use-source")
        expect(source).to_have_text("Chép lời phần đã ghi")
        expect(page.locator("#automatic-processing-source")).to_contain_text("phiên bản 1")
        # The change lands on the server between the click and its preflight read. Polls
        # (1 s) use the same URL, so arm only immediately before the click.
        armed = {"value": False}

        def change_metadata_before_read(route):
            if armed["value"] and route.request.method == "GET":
                armed["value"] = False
                update_meeting(
                    live.settings.data_dir,
                    meeting_id,
                    expected_version=1,
                    fields={"title": "Renamed after the click"},
                )
            route.continue_()

        page.route(f"{live.url}/api/meetings/{meeting_id}/processing", change_metadata_before_read)
        source.focus()
        armed["value"] = True
        source.click()
        expect(page.locator("#automatic-processing-error")).to_have_text(
            "Nguồn đang hiển thị đã thay đổi sau khi bạn bấm nên chưa gửi yêu cầu. "
            "Hãy xem nguồn mới rồi bấm lại."
        )
        expect(page.locator("#automatic-processing-source")).to_contain_text("phiên bản 2")
        expect(source).to_be_focused()
        expect(page.locator("#automatic-processing-panel")).to_have_attribute("aria-busy", "false")
        assert posts == []

        source.click()
        expect(page.locator("#automatic-processing-notice")).to_have_text(
            "Đã xác nhận thông tin cuộc họp. ASR tự động sẽ chép lời bản ghi gốc."
        )
        expect(page.locator("#automatic-processing-error")).to_be_hidden()
        assert [url.rsplit("/", 1)[-1] for url in posts] == ["use-current-source"]
    finally:
        context.close()


def test_preflight_that_revokes_the_action_sends_nothing_and_moves_focus(live, signed_in):
    context, _bootstrap = signed_in(viewport={"width": 1024, "height": 900})
    try:
        meeting_id = _create_ready_format1_workflow(
            live,
            f"revoked-{uuid.uuid4().hex}",
            interrupted=True,
            policy=(True, False, True),
            admission="enabled",
        )
        page = open_page(context, live, f"/meetings/{meeting_id}")
        posts = _track_mutation_posts(page)
        source = page.locator("#automatic-processing-use-source")
        expect(source).to_have_text("Chép lời phần đã ghi")
        armed = {"value": False}

        def cancel_before_read(route):
            if armed["value"] and route.request.method == "GET":
                armed["value"] = False
                cancel_workflow(
                    live.settings.data_dir,
                    meeting_id,
                    request_id="browser-revoke-cancel",
                    expected_epoch=1,
                )
            route.continue_()

        page.route(f"{live.url}/api/meetings/{meeting_id}/processing", cancel_before_read)
        source.focus()
        armed["value"] = True
        source.click()
        expect(page.locator("#automatic-processing-error")).to_have_text(
            "Workflow đã thay đổi nên thao tác này không còn khả dụng; chưa gửi yêu cầu. "
            "Hãy xem trạng thái mới."
        )
        expect(page.locator("#automatic-processing-state")).to_have_text("Đã hủy")
        expect(source).to_be_hidden()
        expect(page.locator("#automatic-processing-title")).to_be_focused()
        expect(page.locator("#automatic-processing-panel")).to_have_attribute("aria-busy", "false")
        assert posts == []
    finally:
        context.close()
