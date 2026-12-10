"""Rendered regression coverage for compact execution and document controls."""

from __future__ import annotations

import os
import re
import sqlite3
from pathlib import Path

import pytest
from notes_helpers import rerun_transcript, seed_completed_transcript
from playwright.sync_api import expect
from seeding import seed_meeting
from test_browser_asr_model import open_processing_details
from test_browser_asr_model import worker as worker  # noqa: F401
from test_browser_automatic_processing import _seed_ready_processing_meeting
from test_browser_history import live as live  # noqa: F401
from test_browser_history import signed_in as browser_signed_in  # noqa: F401
from test_browser_notes import _seed_saved_notes
from test_browser_notes import signed_in as signed_in  # noqa: F401

from asr_studio.runtime import RuntimeProfile, write_runtime_profile
from asr_studio.storage import database_path

pytestmark = pytest.mark.browser


def _qwen_generation(live, generation_id):
    with sqlite3.connect(database_path(live.settings.data_dir)) as connection:
        connection.execute(
            "UPDATE transcript_generations SET model_name = 'qwen3-asr-1.7b', "
            "device = 'cuda', compute_type = 'bfloat16' WHERE id = ?",
            (generation_id,),
        )
    write_runtime_profile(
        live.settings.data_dir,
        RuntimeProfile("cuda", "float16", Path("/models/whisper-large-v3")),
    )


def _assert_runtime_cells_fill_card(page, *, cells):
    """Visible runtime cells share the card: one fills it, two sit side by side."""
    boxes = page.locator("#runtime-profile > div:visible").evaluate_all(
        "els => els.map(el => { const r = el.getBoundingClientRect();"
        " return [r.left, r.top, r.width]; })"
    )
    card = page.locator("#runtime-profile").bounding_box()
    assert len(boxes) == cells, boxes
    if cells == 1:
        assert boxes[0][2] >= card["width"] - 2, (boxes, card)
    else:
        assert abs(boxes[0][1] - boxes[1][1]) < 1 and boxes[1][0] > boxes[0][0]
        assert sum(box[2] for box in boxes) >= card["width"] - 4, (boxes, card)


def _screenshot(page, selector, name):
    directory = os.environ.get("ASR_LAYOUT_EVIDENCE")
    if directory:
        output = Path(directory)
        output.mkdir(parents=True, exist_ok=True)
        page.locator(selector).screenshot(path=str(output / f"{name}.png"))
        if name.startswith("asr-390"):
            page.locator("#transcript-processing").evaluate(
                "el => window.scrollTo(0, window.scrollY + el.getBoundingClientRect().top - 75)"
            )
            page.screenshot(path=str(output / f"{name}-viewport.png"))
            page.locator(".transcription-heading").screenshot(
                path=str(output / f"{name}-controls.png")
            )


@pytest.mark.parametrize("width", [1366, 390])
@pytest.mark.parametrize("scheme", ["light", "dark"])
@pytest.mark.parametrize("language", ["vi", "en"])
def test_saved_workspace_controls_remain_compact_and_show_execution_model(
    live, signed_in, worker, width, scheme, language
):
    _context, page = signed_in(viewport={"width": width, "height": 1000}, color_scheme=scheme)
    page.evaluate("lang => localStorage.setItem('asr-studio:lang', lang)", language)
    meeting, _revision, snapshot, _segments = _seed_saved_notes(live.settings.data_dir)
    _qwen_generation(live, snapshot["generation_id"])
    page.goto(f"{live.url}/meetings/{meeting}#notes")
    picker = page.locator("#notes-revision-selector")
    expect(page.locator("#notes-preview > *").first).to_be_visible(timeout=15_000)
    expect(picker).to_be_visible(timeout=15_000)
    page.evaluate("document.fonts.ready")
    expected_label = "Bản 1" if language == "vi" else "Version 1"
    expect(picker.locator("option:checked")).to_have_text(expected_label)
    provenance_title = picker.get_attribute("title")
    assert provenance_title and expected_label in provenance_title
    assert provenance_title != expected_label  # full provenance stays discoverable
    page.evaluate("document.fonts.ready")
    picker_box = picker.bounding_box()
    assert picker_box["width"] <= 120
    if width > 1000:
        # At this viewport the reading workspace is about 1030px wide.
        actions = page.locator(".notes-toolbar-actions button:visible")
        for action in actions.all():
            box = action.bounding_box()
            assert (
                abs(box["y"] + box["height"] / 2 - picker_box["y"] - picker_box["height"] / 2) < 2
            )
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    _screenshot(page, "#notes-toolbar", f"notes-{width}-{scheme}-{language}")

    toggle = page.locator("#processing-details-toggle")
    expect(toggle).to_be_visible()
    assert toggle.evaluate(
        "el => !el.closest('#meeting-status-bar') && !!el.closest('#meeting-processing')"
    )
    toggle.focus()
    toggle.press("Enter")
    expect(toggle).to_be_focused()
    expect(toggle).to_have_attribute("aria-expanded", "true")
    details = page.locator("#notes-task-details")
    expect(details).to_have_attribute("open", "")
    toggle_box = toggle.bounding_box()
    assert details.bounding_box()["y"] >= toggle_box["y"] + toggle_box["height"]
    toggle.press("Enter")
    expect(toggle).to_have_attribute("aria-expanded", "false")
    tabs_y = page.locator("#meeting-tabs").evaluate(
        "el => el.getBoundingClientRect().top + window.scrollY"
    )
    page.locator("#meeting-tab-transcript").click()
    expect(toggle).to_be_visible()
    assert page.locator("#meeting-tabs").evaluate(
        "el => el.getBoundingClientRect().top + window.scrollY"
    ) == pytest.approx(tabs_y, abs=0.1)
    open_processing_details(page)
    meeting_name = "Meeting processing details" if language == "en" else "Chi tiết xử lý cuộc họp"
    names = {
        toggle.evaluate("el => el.getAttribute('aria-label')"),
        page.locator("details.processing-details > summary").inner_text().strip(),
    }
    assert len(names) == 2 and meeting_name in names
    expect(page.get_by_role("button", name=meeting_name)).to_have_count(1)
    runtime = page.locator("details.processing-details")
    runtime.locator("summary").click()
    # With a transcript selected the model is shown once, in the run metadata group.
    expect(page.locator("#asr-run-model")).to_have_text("qwen3-asr-1.7b")
    expect(page.locator("#runtime-model")).to_be_hidden()
    expect(page.get_by_text("qwen3-asr-1.7b", exact=True).locator("visible=true")).to_have_count(1)
    expect(page.locator("#runtime-backend")).to_have_text("GPU · CUDA · bfloat16")
    if width > 1000:
        _assert_runtime_cells_fill_card(page, cells=1)
        _screenshot(page, "#runtime-profile", f"runtime-profile-{width}-{scheme}-{language}")
    language_box = page.locator("#transcription-language").bounding_box()
    model_box = page.locator("#transcription-model").bounding_box()
    if width > 1000:
        assert abs(language_box["y"] - model_box["y"]) < 1
        assert abs(language_box["width"] - model_box["width"]) < 1
    else:
        assert model_box["y"] >= language_box["y"] + language_box["height"]
        tools = page.locator(".transcript-processing-tools").bounding_box()
        details = page.locator("#transcript-processing").bounding_box()
        assert details["width"] >= tools["width"] - 32
        rerun = page.locator("#start-transcription").bounding_box()
        assert rerun["y"] >= details["y"] + details["height"]
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    _screenshot(page, "#transcript-processing", f"asr-{width}-{scheme}-{language}")


def test_runtime_provenance_changes_with_history_and_keeps_legacy_backend_unknown(
    live, signed_in, worker
):
    _context, page = signed_in(viewport={"width": 1366, "height": 1000})
    meeting, old_generation, _segments = seed_completed_transcript(live.settings.data_dir)
    _qwen_generation(live, old_generation)
    rerun_transcript(live.settings.data_dir, meeting)
    page.goto(f"{live.url}/meetings/{meeting}#transcript")
    open_processing_details(page)
    page.locator("details.processing-details > summary").click()
    expect(page.locator("#asr-run-model")).to_have_text("whisper-small")
    expect(page.locator("#runtime-model")).to_be_hidden()
    expect(page.locator("#runtime-backend")).to_have_text("Chưa xác định")
    _assert_runtime_cells_fill_card(page, cells=1)
    page.locator("#generation-selector").select_option(old_generation)
    expect(page.locator("#asr-run-model")).to_have_text("qwen3-asr-1.7b")
    expect(page.locator("#runtime-model")).to_be_hidden()
    expect(page.locator("#runtime-backend")).to_have_text("GPU · CUDA · bfloat16")
    _assert_runtime_cells_fill_card(page, cells=1)
    _screenshot(page, "#runtime-profile", "runtime-profile-1366-transcript")


@pytest.mark.parametrize("language", ["vi", "en"])
def test_recorded_device_without_precision_reads_precision_unknown(
    live, signed_in, worker, language
):
    _context, page = signed_in(viewport={"width": 1366, "height": 1000})
    page.evaluate("lang => localStorage.setItem('asr-studio:lang', lang)", language)
    meeting, generation, _segments = seed_completed_transcript(live.settings.data_dir)
    _qwen_generation(live, generation)
    with sqlite3.connect(database_path(live.settings.data_dir)) as connection:
        connection.execute(
            "UPDATE transcript_generations SET compute_type = '' WHERE id = ?", (generation,)
        )
    page.goto(f"{live.url}/meetings/{meeting}#transcript")
    open_processing_details(page)
    page.locator("details.processing-details > summary").click()
    expect(page.locator("#runtime-backend")).to_have_text(
        "GPU · CUDA · "
        + ("Precision unknown" if language == "en" else "Chưa xác định độ chính xác")
    )


@pytest.mark.parametrize("width", [1366, 390])
@pytest.mark.parametrize("scheme", ["light", "dark"])
def test_automatic_processing_disclosure_and_step_labels_belong_to_processing(
    live, signed_in, width, scheme
):
    meeting = _seed_ready_processing_meeting(live, "Completed processing")
    with sqlite3.connect(database_path(live.settings.data_dir)) as connection:
        connection.execute(
            "UPDATE processing_workflows SET state = 'succeeded' WHERE meeting_id = ?", (meeting,)
        )
        connection.execute(
            "UPDATE processing_steps SET state = 'succeeded', waiting_reason = NULL "
            "WHERE workflow_id IN (SELECT id FROM processing_workflows WHERE meeting_id = ?)",
            (meeting,),
        )
    _context, page = signed_in(viewport={"width": width, "height": 1000}, color_scheme=scheme)
    page.goto(f"{live.url}/meetings/{meeting}")
    toggle = page.locator("#processing-details-toggle")
    expect(toggle).to_be_visible()
    expect(page.locator("#automatic-processing-panel")).to_be_hidden()
    toggle.press("Enter")
    expect(toggle).to_be_focused()
    expect(page.locator("#automatic-processing-panel")).to_be_visible()
    labels = page.locator(".automatic-processing-step-label")
    expect(labels).to_have_text(["Transcript", "Notes"])
    for label in labels.all():
        expect(label).to_have_css("font-family", re.compile("Inter"))
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    _screenshot(page, "#meeting-processing", f"processing-{width}-{scheme}")


def _tabs_top(page):
    """Tab row offset once late meeting content (status, counts) stopped reflowing."""
    read = "el => el.getBoundingClientRect().top + window.scrollY"
    tabs = page.locator("#meeting-tabs")
    previous = tabs.evaluate(read)
    for _ in range(20):
        page.wait_for_timeout(100)
        current = tabs.evaluate(read)
        if current == previous:
            return current
        previous = current
    return previous


@pytest.mark.parametrize("width", [1366, 390])
def test_notes_task_details_toggle_from_every_tab_without_moving_the_tab_row(
    live, signed_in, width
):
    _context, page = signed_in(viewport={"width": width, "height": 1000})
    meeting, _revision, _snapshot, _segments = _seed_saved_notes(live.settings.data_dir)
    page.goto(f"{live.url}/meetings/{meeting}#notes")
    expect(page.locator("#meeting-tab-notes")).to_be_visible(timeout=20_000)
    toggle = page.locator("#processing-details-toggle")
    details = page.locator("#notes-task-details")
    page.evaluate("document.fonts.ready")
    for state in ("closed", "open"):
        tops = []
        for tab in ("notes", "transcript", "notes", "transcript"):
            page.locator(f"#meeting-tab-{tab}").click()
            expect(page.locator(f"#meeting-tab-{tab}")).to_have_attribute("aria-selected", "true")
            expect(toggle).to_be_visible()
            expect(toggle).to_have_attribute(
                "aria-expanded", "true" if state == "open" else "false"
            )
            tops.append(_tabs_top(page))
            if state == "open":
                expect(details).to_be_visible()
            else:
                expect(details).to_be_hidden()
        assert max(tops) - min(tops) < 0.5, (state, tops)
        if state == "closed":
            closed_top = tops[0]
            page.locator("#meeting-tab-transcript").click()  # open from a non-Notes tab
            toggle.click()
            expect(details).to_be_visible()
    # Closing from the other tab restores the closed position exactly.
    page.locator("#meeting-tab-notes").click()
    toggle.click()
    expect(details).to_be_hidden()
    assert _tabs_top(page) == pytest.approx(closed_top, abs=0.5)


@pytest.mark.parametrize("width", [1366, 390])
def test_automatic_processing_panel_toggles_from_every_tab_without_moving_the_tab_row(
    live, signed_in, width
):
    meeting = _seed_ready_processing_meeting(live, "Completed processing")
    with sqlite3.connect(database_path(live.settings.data_dir)) as connection:
        connection.execute(
            "UPDATE processing_workflows SET state = 'succeeded' WHERE meeting_id = ?", (meeting,)
        )
        connection.execute(
            "UPDATE processing_steps SET state = 'succeeded', waiting_reason = NULL "
            "WHERE workflow_id IN (SELECT id FROM processing_workflows WHERE meeting_id = ?)",
            (meeting,),
        )
    _context, page = signed_in(viewport={"width": width, "height": 1000})
    page.goto(f"{live.url}/meetings/{meeting}")
    toggle = page.locator("#processing-details-toggle")
    panel = page.locator("#automatic-processing-panel")
    expect(toggle).to_be_visible()
    page.evaluate("document.fonts.ready")
    closed = []
    for tab in ("notes", "transcript", "notes"):
        page.locator(f"#meeting-tab-{tab}").click()
        expect(toggle).to_be_visible()
        expect(panel).to_be_hidden()
        closed.append(_tabs_top(page))
    assert max(closed) - min(closed) < 0.5, closed
    opened = []
    toggle.click()
    expect(panel).to_be_visible()
    for tab in ("transcript", "notes", "transcript"):
        page.locator(f"#meeting-tab-{tab}").click()
        expect(panel).to_be_visible()
        expect(toggle).to_have_attribute("aria-expanded", "true")
        opened.append(_tabs_top(page))
    assert max(opened) - min(opened) < 0.5, opened
    toggle.click()
    expect(panel).to_be_hidden()
    assert _tabs_top(page) == pytest.approx(closed[0], abs=0.5)


def test_toggle_controls_every_region_it_opens(live, signed_in):
    meeting = _seed_ready_processing_meeting(live, "Completed processing")
    with sqlite3.connect(database_path(live.settings.data_dir)) as connection:
        connection.execute(
            "UPDATE processing_workflows SET state = 'succeeded' WHERE meeting_id = ?", (meeting,)
        )
        connection.execute(
            "UPDATE processing_steps SET state = 'succeeded', waiting_reason = NULL "
            "WHERE workflow_id IN (SELECT id FROM processing_workflows WHERE meeting_id = ?)",
            (meeting,),
        )
    _context, page = signed_in(viewport={"width": 1366, "height": 1000})
    page.goto(f"{live.url}/meetings/{meeting}")
    toggle = page.locator("#processing-details-toggle")
    expect(toggle).to_be_visible(timeout=15_000)
    # Only the quiet automatic workflow exists: the toggle controls just its panel.
    expect(toggle).to_have_attribute("aria-controls", "automatic-processing-panel")
    # Notes task details appear beside it. Drive it in one task so an app re-render
    # cannot hide the details between the steps.
    seen = page.evaluate(
        """async () => {
            const details = document.querySelector('#notes-task-details');
            const button = document.querySelector('#processing-details-toggle');
            const settle = () => new Promise((resolve) => queueMicrotask(resolve));
            details.hidden = false;
            await settle();
            const both = button.getAttribute('aria-controls');
            button.click();
            const opened = [details.open, button.getAttribute('aria-expanded')];
            details.hidden = true;
            await settle();
            return { both, opened, after: button.getAttribute('aria-controls') };
        }"""
    )
    assert seen["both"] == "notes-task-details automatic-processing-panel"
    assert seen["opened"] == [True, "true"]
    assert seen["after"] == "automatic-processing-panel"


@pytest.mark.parametrize("scheme", ["light", "dark"])
def test_runtime_profile_without_a_transcript_shows_both_cells_side_by_side(
    live, signed_in, worker, scheme
):
    _context, page = signed_in(viewport={"width": 1366, "height": 1000}, color_scheme=scheme)
    meeting = seed_meeting(live.settings.data_dir, "No transcript")
    write_runtime_profile(
        live.settings.data_dir,
        RuntimeProfile("cuda", "float16", Path("/models/whisper-large-v3")),
    )
    page.goto(f"{live.url}/meetings/{meeting}#transcript")
    page.locator("details.processing-details > summary").click()
    expect(page.locator("#runtime-model")).to_be_visible()
    expect(page.locator("#runtime-model-label")).to_have_text("Model mặc định của worker")
    _assert_runtime_cells_fill_card(page, cells=2)
    _screenshot(page, "#runtime-profile", f"runtime-profile-1366-{scheme}-no-transcript")
