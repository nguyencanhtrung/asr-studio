from __future__ import annotations

import pytest
from playwright.sync_api import expect
from test_browser_history import live as live
from test_browser_history import signed_in as browser_signed_in  # noqa: F401
from test_browser_notes import _seed_saved_notes
from test_browser_notes import signed_in as signed_in
from test_browser_notes_provider import accept, claim

from asr_studio.tasks import fail_task, update_task_progress

pytestmark = pytest.mark.browser


def test_notes_and_transcript_tabs_keep_header_position_when_switching(live, signed_in):
    _context, page = signed_in(viewport={"width": 1440, "height": 900})
    meeting, _revision, _snapshot, _segments = _seed_saved_notes(live.settings.data_dir)
    page.goto(f"{live.url}/meetings/{meeting}#notes")

    tabs = page.locator("#meeting-tabs")
    notes_tab = page.locator("#meeting-tab-notes")
    transcript_tab = page.locator("#meeting-tab-transcript")
    notes_panel = page.locator("#meeting-panel-notes")
    transcript_panel = page.locator("#meeting-panel-transcript")

    notes_tab.click()
    expect(notes_tab).to_have_attribute("aria-selected", "true")
    expect(notes_tab).to_be_focused()
    expect(notes_panel).to_be_visible()
    expect(page.locator("#notes-preview > *").first).to_be_visible()
    expect(page.locator("#notes-status")).not_to_be_empty()
    page.evaluate("document.fonts.ready")
    notes_y = tabs.bounding_box()["y"]

    transcript_tab.click()
    expect(transcript_tab).to_have_attribute("aria-selected", "true")
    expect(transcript_tab).to_be_focused()
    expect(transcript_panel).to_be_visible()
    expect(page.locator("#transcript-segments > li").first).to_be_visible()
    expect(page.locator("#status-transcript")).to_contain_text("Transcript")
    transcript_y = tabs.bounding_box()["y"]

    notes_tab.click()
    expect(notes_tab).to_have_attribute("aria-selected", "true")
    expect(notes_tab).to_be_focused()
    expect(notes_panel).to_be_visible()
    expect(page.locator("#notes-preview > *").first).to_be_visible()
    assert tabs.bounding_box()["y"] == pytest.approx(notes_y, abs=0.01)
    assert transcript_y == pytest.approx(notes_y, abs=0.01)


@pytest.mark.parametrize("width", [1440, 390])
def test_processing_details_are_closed_until_the_strip_button_opens_them(live, signed_in, width):
    _context, page = signed_in(viewport={"width": width, "height": 900})
    meeting, _revision, _snapshot, _segments = _seed_saved_notes(live.settings.data_dir)
    page.goto(f"{live.url}/meetings/{meeting}#notes")
    toggle = page.locator("#processing-details-toggle")
    details = page.locator("#processing-details")
    steps = page.locator("#notes-steps")
    expect(toggle).to_be_visible()
    expect(toggle).to_have_attribute("aria-controls", "processing-details")
    expect(toggle).to_have_attribute("aria-expanded", "false")
    expect(details).to_be_hidden()
    expect(steps).to_be_hidden()
    assert details.evaluate("el => el.tagName === 'DIV' && !el.hasAttribute('open')")
    toggle.click()
    expect(toggle).to_have_attribute("aria-expanded", "true")
    expect(details).to_be_visible()
    expect(steps).to_be_visible()
    strip = page.locator("#meeting-status-bar").bounding_box()
    box = details.bounding_box()
    assert box["y"] >= strip["y"] + strip["height"] - 11
    assert box["y"] + box["height"] <= page.locator("#meeting-tabs").bounding_box()["y"] + 1
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    toggle.click()
    expect(toggle).to_have_attribute("aria-expanded", "false")
    expect(steps).to_be_hidden()
    expect(details).to_be_hidden()
    page.locator("#meeting-tab-transcript").click()
    expect(toggle).to_be_visible()
    expect(toggle).to_have_attribute("aria-controls", "processing-details")


@pytest.mark.parametrize("scheme", ["light", "dark"])
@pytest.mark.parametrize("width", [1440, 390])
@pytest.mark.parametrize("language", ["vi", "en"])
def test_saved_notes_prioritize_content_and_keep_processing_details(
    live, signed_in, width, scheme, language
):
    _context, page = signed_in(viewport={"width": width, "height": 900})
    page.emulate_media(color_scheme=scheme)
    page.evaluate("lang => localStorage.setItem('asr-studio:lang', lang)", language)
    meeting, _revision, _snapshot, _segments = _seed_saved_notes(live.settings.data_dir)
    page.goto(f"{live.url}/meetings/{meeting}#notes")
    preview = page.locator("#notes-preview")
    expect(preview.locator(":scope > *").first).to_be_visible()
    expect(page.locator("#notes-panel")).to_have_accessible_name("Meeting notes")
    if width == 1440:
        assert preview.bounding_box()["y"] < 650
        first_paragraph = preview.locator("li, p").first.bounding_box()
        assert first_paragraph["y"] + first_paragraph["height"] < 900
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    details = page.locator("#processing-details")
    expect(details).to_be_hidden()
    toggle = page.locator("#processing-details-toggle")
    expect(toggle).to_have_attribute("aria-expanded", "false")
    toggle.press("Enter")
    expect(toggle).to_be_focused()
    expect(toggle).to_have_attribute("aria-expanded", "true")
    expect(details).to_be_visible()
    expect(page.locator("#notes-steps")).to_be_visible()
    # An ordinary refresh must respect the reader's expanded disclosure.
    page.evaluate(
        "async id => (await import('/assets/history.js')).meetingHistory.refreshMeeting(id)",
        meeting,
    )
    expect(details).to_be_visible()
    expect(toggle).to_have_attribute("aria-expanded", "true")
    toggle.press("Enter")
    expect(details).to_be_hidden()
    expect(toggle).to_have_attribute("aria-expanded", "false")
    expect(page.locator("#notes-export")).to_be_visible()
    expect(page.locator("#notes-copy-email")).to_be_visible()


@pytest.mark.parametrize("width", [1440, 390])
def test_running_and_failed_details_and_controls_precede_saved_document(live, signed_in, width):
    _context, page = signed_in(viewport={"width": width, "height": 900})
    meeting, _revision, snapshot, _segments = _seed_saved_notes(live.settings.data_dir)
    task = accept(
        live.settings.data_dir,
        meeting,
        snapshot["generation_id"],
        request_id="layout-progress",
    )
    owner = claim(live.settings.data_dir, task["id"])
    assert update_task_progress(
        live.settings.data_dir,
        task["id"],
        owner_id=owner,
        stage="chunking",
        elapsed_seconds=12,
        transcript_end_seconds=0,
        segment_count=0,
        progress_current=1,
        progress_total=3,
        progress_unit="chunks",
    )
    page.goto(f"{live.url}/meetings/{meeting}#notes")
    details = page.locator("#processing-details")
    toggle = page.locator("#processing-details-toggle")
    summary = page.locator("#processing-summary")
    expect(toggle).to_be_visible()
    expect(toggle).to_have_attribute("aria-expanded", "false")
    expect(details).to_be_hidden()
    expect(summary).to_be_visible()
    expect(summary).to_have_attribute("role", "status")
    toggle.click()
    expect(toggle).to_have_attribute("aria-expanded", "true")
    expect(details).to_be_visible()
    expect(page.locator("#notes-task-progress")).to_contain_text("1/3")
    cancel = page.locator("#notes-cancel")
    expect(cancel).to_be_enabled()
    cancel.focus()
    expect(cancel).to_be_focused()
    for selector in ("#notes-run", "#processing-details"):
        assert (
            page.locator(selector).bounding_box()["y"]
            < page.locator("#notes-preview").bounding_box()["y"]
        )
    toggle.click()
    expect(details).to_be_hidden()
    assert fail_task(
        live.settings.data_dir,
        task["id"],
        owner_id=owner,
        error_code="provider_quota",
        message="Private provider error must not be rendered.",
        elapsed_seconds=12,
    )
    page.evaluate(
        "async id => (await import('/assets/history.js')).meetingHistory.refreshMeeting(id)",
        meeting,
    )
    expect(page.locator("#notes-status")).to_contain_text("hạn mức", timeout=10_000)
    expect(page.locator("#processing-attention")).to_be_visible()
    expect(page.locator("#processing-attention")).to_contain_text("hạn mức")
    expect(summary).to_have_text("Thất bại")
    expect(details).to_be_hidden()
    expect(toggle).to_have_attribute("aria-expanded", "false")
    toggle.click()
    expect(page.locator("#notes-steps")).to_be_visible()
    expect(details).to_be_visible()
    expect(page.locator("#notes-start")).to_be_enabled()
    expect(cancel).to_be_hidden()
    expect(page.locator("#notes-panel")).not_to_contain_text("Private provider error")
    assert (
        page.locator("#notes-run").bounding_box()["y"]
        < page.locator("#notes-preview").bounding_box()["y"]
    )
