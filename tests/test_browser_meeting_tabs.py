"""The meeting page is two WAI-ARIA tabs, Meeting notes and Transcript & bản ghi (real browser).

Each test names the acceptance criterion of issue #46 it proves. Data is seeded straight into the
temporary database, so the page reads it through the real endpoints.
"""

from __future__ import annotations

import json
import os
import re
import sqlite3
import time
import uuid
from datetime import datetime, timedelta
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import pytest
from notes_helpers import rerun_transcript, seed_completed_transcript
from playwright.sync_api import expect
from seeding import seed_meeting
from test_browser_history import FIXED_NOW, hold_first, open_calendar, settle
from test_browser_history import live as live
from test_browser_history import signed_in as browser_signed_in  # noqa: F401
from test_browser_notes import _seed_saved_notes, _task_source_id, _write_test_recording
from test_browser_notes import fake_notes_provider as fake_notes_provider
from test_browser_notes import signed_in as signed_in
from test_browser_notes_provider import accept
from test_browser_task_progress import end_notes_run, running_notes, running_transcription

from asr_studio.notes import get_notes_source
from asr_studio.storage import database_path
from asr_studio.transcript_edits import (
    read_transcript_edit_history,
    set_transcript_segment_checked,
)
from asr_studio.transcript_history import track_baseline

pytestmark = pytest.mark.browser

TABS = ("notes", "transcript")
NOTES_TAB = "#meeting-tab-notes"
TRANSCRIPT_TAB = "#meeting-tab-transcript"
DESKTOP = {"width": 1280, "height": 900}
PHONE = {"width": 390, "height": 844}
NARROW = {"width": 360, "height": 740}


def seed_speaker_merge_transcript(data_dir):
    meeting_id, generation_id, segment_ids = seed_completed_transcript(
        data_dir, title="Speaker merge"
    )
    with sqlite3.connect(database_path(data_dir)) as connection:
        track_baseline(connection, generation_id, 1, generated=True)
        connection.execute(
            "INSERT INTO generation_speakers(generation_id, speaker_id, display_name, "
            "first_seen_seconds, last_seen_seconds) VALUES (?, 'SPEAKER_01', 'Taylor', 4.0, 5.0)",
            (generation_id,),
        )
        connection.execute(
            "UPDATE transcript_segments SET speaker_id = 'SPEAKER_01' WHERE id = ?",
            (segment_ids[1],),
        )
    return meeting_id, generation_id, segment_ids


def save_frontend_evidence(page, name):
    capture_dir = os.environ.get("ASR_ISSUE_266_SCREENSHOT_DIR")
    if not capture_dir:
        return
    evidence_dir = Path(capture_dir)
    evidence_dir.mkdir(parents=True, exist_ok=True)
    page.screenshot(path=str(evidence_dir / name), full_page=True, animations="disabled")


MINIMUM = {"width": 320, "height": 640}
OVERFLOW = "document.documentElement.scrollWidth - document.documentElement.clientWidth"


def seed_review_transcript(data_dir, *, title="Review counts"):
    """A completed transcript of three segments, two of which show the "Cần kiểm tra" cue.

    One is flagged uncertain with no reasons, one carries a review reason only, one is plain.
    """
    meeting_id, generation_id, segment_ids = seed_completed_transcript(data_dir, title=title)
    third = uuid.uuid4().hex
    with sqlite3.connect(database_path(data_dir)) as connection:
        connection.execute("PRAGMA foreign_keys = ON")
        connection.execute(
            "UPDATE transcript_segments SET uncertain = 1 WHERE id = ?", (segment_ids[0],)
        )
        connection.execute(
            "UPDATE transcript_segments SET review_reasons = ? WHERE id = ?",
            (json.dumps(["overlap"]), segment_ids[1]),
        )
        connection.execute(
            "INSERT INTO transcript_segments(id, generation_id, sequence, start_seconds, "
            "end_seconds, text, original_speaker_id, speaker_id, avg_logprob, no_speech_prob, "
            "compression_ratio, uncertain, review_reasons, overlap, speaker_dominance, "
            "assignment_version) VALUES (?, ?, 2, 8.0, 9.0, 'A plain closing line.', "
            "'SPEAKER_00', 'SPEAKER_00', -0.2, 0.05, 1.0, 0, '[]', 0, 1.0, 1)",
            (third, generation_id),
        )
        connection.execute(
            "UPDATE transcript_generations SET segment_count = 3 WHERE id = ?", (generation_id,)
        )
    return meeting_id


def seed_failed_notes(live):
    """A meeting with a transcript whose only notes run failed: no saved notes, none running."""
    meeting_id, task_id, owner_id = running_notes(live)
    end_notes_run(live, task_id, owner_id, "failed")
    return meeting_id, task_id


def seed_accepted_notes(live):
    """A transcript with a notes task a worker has accepted but not yet claimed."""
    meeting_id, generation_id, _segments = seed_completed_transcript(live.settings.data_dir)
    accept(live.settings.data_dir, meeting_id, generation_id, request_id="tabs-accepted")
    return meeting_id


SCENARIOS = {
    "no-transcript": (lambda live: seed_meeting(live.settings.data_dir, "Fresh"), "transcript"),
    "transcribing": (lambda live: running_transcription(live)[0], "transcript"),
    "transcript-only": (
        lambda live: seed_completed_transcript(live.settings.data_dir)[0],
        "transcript",
    ),
    "notes-failed": (lambda live: seed_failed_notes(live)[0], "transcript"),
    "notes-saved": (lambda live: _seed_saved_notes(live.settings.data_dir)[0], "notes"),
    "notes-running": (lambda live: running_notes(live)[0], "notes"),
    "notes-accepted": (seed_accepted_notes, "notes"),
}


def open_meeting(page, live, meeting_id, suffix=""):
    page.goto(f"{live.url}/meetings/{meeting_id}{suffix}")
    expect(page.locator('#meeting-tabs [role="tab"][aria-selected="true"]')).to_have_count(
        1, timeout=10_000
    )


def expect_tab(page, name):
    """The named tab is the one selected, and only its panel shows."""
    other = "transcript" if name == "notes" else "notes"
    expect(page.locator(f"#meeting-tab-{name}")).to_have_attribute("aria-selected", "true")
    expect(page.locator(f"#meeting-tab-{other}")).to_have_attribute("aria-selected", "false")
    expect(page.locator(f"#meeting-panel-{name}")).to_be_visible()
    expect(page.locator(f"#meeting-panel-{other}")).to_be_hidden()


def wait_for(page, condition, timeout=10.0):
    """Poll a Python condition while the page's events (routes, requests) keep being served."""
    deadline = time.monotonic() + timeout
    while not condition():
        assert time.monotonic() < deadline, "timed out"
        page.wait_for_timeout(25)


def fragment(page):
    return urlsplit(page.url).fragment


def focused_id(page):
    return page.evaluate("document.activeElement.id")


def rgb(token):
    return "rgb({}, {}, {})".format(*(int(token[i : i + 2], 16) for i in (1, 3, 5)))


# ---- AC 1: WAI-ARIA tablist under the header, arrows / Home / End, one tab stop ----


def test_the_meeting_page_has_a_wai_aria_tablist_under_the_header(live, signed_in):
    _context, page = signed_in()
    meeting_id, *_ = seed_completed_transcript(live.settings.data_dir)
    open_meeting(page, live, meeting_id)

    tablist = page.get_by_role("tablist")
    expect(tablist).to_have_count(1)
    tabs = tablist.get_by_role("tab")
    expect(tabs).to_have_count(2)
    expect(tabs.nth(0)).to_have_text("Meeting notes")
    expect(tabs.nth(1)).to_contain_text("Transcript & bản ghi")
    expect(page.get_by_role("tab", name="Meeting notes", exact=True)).to_have_count(1)
    expect(page.get_by_role("tab", name=re.compile(r"^Transcript & bản ghi"))).to_have_count(1)

    for name in TABS:
        tab = page.locator(f"#meeting-tab-{name}")
        panel = page.locator(f"#meeting-panel-{name}")
        assert tab.get_attribute("role") == "tab"
        assert tab.get_attribute("aria-controls") == f"meeting-panel-{name}"
        assert panel.get_attribute("role") == "tabpanel"
        assert panel.get_attribute("aria-labelledby") == f"meeting-tab-{name}"
    assert page.locator('#meeting-tabs [role="tab"][aria-selected="true"]').count() == 1
    expect_tab(page, "transcript")
    # The visible panel is named by its tab, as assistive technology reads it.
    expect(page.get_by_role("tabpanel", name=re.compile("^Transcript & bản ghi"))).to_be_visible()

    # The tablist sits under the header (title, metadata, status strip) and above both panels.
    order = page.evaluate(
        """() => {
          const top = selector => document.querySelector(selector).getBoundingClientRect().top;
          return [
            top("#meeting-title"), top("#meeting-status-strip"), top("#meeting-tabs"),
            top("#meeting-panel-transcript"),
          ];
        }"""
    )
    assert order == sorted(order) and len(set(order)) == 4, order


def test_only_the_selected_tab_is_in_the_tab_order(live, signed_in):
    _context, page = signed_in()
    meeting_id, *_ = seed_completed_transcript(live.settings.data_dir)
    open_meeting(page, live, meeting_id)

    for selected, other in (("transcript", "notes"), ("notes", "transcript")):
        expect_tab(page, selected)
        assert page.locator(f"#meeting-tab-{selected}").get_attribute("tabindex") == "0"
        assert page.locator(f"#meeting-tab-{other}").get_attribute("tabindex") == "-1"
        page.locator("#meeting-actions").focus()
        page.keyboard.press("Tab")  # the closed actions menu holds no tab stops
        assert focused_id(page) == f"meeting-tab-{selected}"
        page.keyboard.press("Tab")  # the next stop is inside the panel, never the other tab
        assert focused_id(page) != f"meeting-tab-{other}"
        assert (
            page.evaluate("document.activeElement.closest('[role=tabpanel]')?.id")
            == f"meeting-panel-{selected}"
        )
        page.keyboard.press("Shift+Tab")
        page.keyboard.press("Shift+Tab")
        assert focused_id(page) == "meeting-actions"
        page.locator(f"#meeting-tab-{other}").click()


def test_arrow_home_and_end_keys_change_the_tab(live, signed_in):
    _context, page = signed_in()
    meeting_id, *_ = seed_completed_transcript(live.settings.data_dir)
    open_meeting(page, live, meeting_id)
    expect_tab(page, "transcript")
    page.locator(TRANSCRIPT_TAB).focus()

    for key, expected in (
        ("ArrowRight", "notes"),  # past the last tab wraps to the first
        ("ArrowRight", "transcript"),
        ("ArrowLeft", "notes"),
        ("ArrowLeft", "transcript"),  # before the first tab wraps to the last
        ("Home", "notes"),
        ("End", "transcript"),
    ):
        page.keyboard.press(key)
        expect_tab(page, expected)
        assert focused_id(page) == f"meeting-tab-{expected}", key  # focus follows the selection
        assert fragment(page) == expected, key


def test_other_keys_and_modified_arrows_leave_the_tab_alone(live, signed_in):
    _context, page = signed_in()
    meeting_id, *_ = seed_completed_transcript(live.settings.data_dir)
    open_meeting(page, live, meeting_id)
    page.locator(TRANSCRIPT_TAB).focus()
    for key in ("ArrowDown", "ArrowUp", "a", "Alt+ArrowLeft", "Control+ArrowRight", "Shift+Home"):
        page.keyboard.press(key)
    expect_tab(page, "transcript")
    assert fragment(page) == ""


# ---- AC 2: the Transcript tab holds the recording, player, transcription, speakers, segments ----


def test_transcript_tab_holds_the_recording_block_and_the_transcript_with_counts(live, signed_in):
    _context, page = signed_in()
    meeting_id = seed_review_transcript(live.settings.data_dir)
    open_meeting(page, live, meeting_id)
    expect_tab(page, "transcript")

    panel = page.locator("#meeting-panel-transcript")
    for selector in (
        "#audio-heading",
        "#audio-transport",
        "#audio-native-options > summary",
        "#transcription-panel",
        "#start-transcription",
        "#transcript-generation",
        "#transcript-segments > li",
    ):
        expect(panel.locator(selector).first).to_be_visible()
    # The compact transport and native options share the original real media element.
    audio = panel.locator(".player-bar #meeting-audio")
    expect(audio).to_have_count(1)
    expect(audio).to_have_attribute("src", f"/api/meetings/{meeting_id}/audio")
    expect(audio).to_have_attribute("controls", "")
    assert audio.evaluate("element => element.paused && !element.autoplay")
    panel.locator("#audio-native-options > summary").click()
    expect(audio).to_be_visible()
    expect(panel.locator("#audio-transport")).to_be_hidden()
    panel.locator("#audio-native-options > summary").click()
    expect(panel.locator("#audio-transport")).to_be_visible()
    expect(panel.locator("#transcript-segments > li")).to_have_count(3)
    panel.locator("#context-mode-speakers").click()
    expect(panel.locator("#speaker-catalog")).to_be_visible()
    expect(panel.locator("#speaker-catalog-list .speaker-chip").first).to_be_visible()

    expect(panel.locator("#notes-panel")).to_have_count(0)

    # The label counts the segments and those that show the "Cần kiểm tra" cue. A literal space sets
    # the counts off from the name, so the text and the accessible name read the same in any engine.
    label = page.locator(TRANSCRIPT_TAB)
    expect(label).to_have_text("Transcript & bản ghi 3")
    expect(label).to_have_accessible_name("Transcript & bản ghi 3 đoạn · 2 cần kiểm tra")
    # The status bar keeps the review count pill when needed and removes #count-segments.
    assert page.locator("#count-segments").count() == 0
    expect(page.locator("#count-review")).to_have_text("2 đoạn cần rà soát")
    expect(page.locator(".meeting-head-eyebrow")).to_be_visible()
    expect(page.locator("#meeting-subtitle")).to_contain_text("Upload thủ công")
    expect(page.locator("#metadata-source")).to_be_visible()
    # The calendar button opens the full calendar from the meeting header.
    page.locator("#meeting-open-calendar").click()
    expect(page.locator("#calendar-view")).to_be_visible()
    # Both kinds of cue count: one with a reason, and an uncertain one that only says to listen.
    cues = panel.locator(".segment-review-cue")
    expect(cues).to_have_count(2)
    expect(cues.filter(has_text="Cần kiểm tra · Có lời nói chồng lấn")).to_have_count(1)
    expect(cues.filter(has_text="Nên nghe lại")).to_have_count(1)


def test_transcript_edit_history_and_manual_review_controls_use_saved_state(live, signed_in):
    """The current transcript shows server-backed history and an independent review mark."""
    _context, page = signed_in()
    meeting_id, generation_id, _ = seed_completed_transcript(
        live.settings.data_dir, title="History controls"
    )
    with sqlite3.connect(database_path(live.settings.data_dir)) as connection:
        track_baseline(connection, generation_id, 1, generated=True)
    open_meeting(page, live, meeting_id)
    expect(page.locator("#transcript-edit-history")).to_be_visible()
    record = page.locator("#transcript-edit-history-list li")
    expect(record).to_have_count(1)
    expect(record).to_be_hidden()
    page.locator("#transcript-edit-history-title").press("Enter")
    expect(record).to_be_visible()
    record.get_by_role("button", name="Xem bản này").click()
    expect(record.get_by_role("button", name="Đang xem")).to_have_attribute("aria-current", "true")
    expect(page.locator("#transcript-edit-history-title")).to_be_focused()
    page.locator("#transcript-edit-history-latest").click()
    expect(page.locator("#transcript-edit-history-title")).to_be_focused()
    review = page.locator("input[data-segment-review]").first
    expect(review).not_to_be_checked()
    review.click()
    expect(review).to_have_attribute("data-review-version", "1")
    expect(review).to_be_checked()


@pytest.mark.parametrize(
    ("width", "scheme", "language"),
    [
        (1440, "light", "vi"),
        (1440, "dark", "en"),
        (390, "light", "en"),
        (390, "dark", "vi"),
    ],
)
def test_edit_history_actions_keep_words_readable_and_keyboard_order(
    live, signed_in, width, scheme, language
):
    """Action labels must not split words inside the narrow transcript context."""
    _context, page = signed_in(viewport={"width": width, "height": 900}, color_scheme=scheme)
    if language == "en":
        if width < 1000:  # the language toggle sits in the off-canvas drawer on phones
            page.locator("#sidebar-toggle").click()
        with page.expect_navigation(wait_until="domcontentloaded"):
            page.locator(".sidebar-masthead [data-lang-toggle]").click()
    meeting, generation, segments = seed_completed_transcript(
        live.settings.data_dir, title="Readable edit history"
    )
    with sqlite3.connect(database_path(live.settings.data_dir)) as connection:
        track_baseline(connection, generation, 1, generated=True)
    set_transcript_segment_checked(
        live.settings.data_dir,
        meeting,
        generation,
        segments[0],
        checked=True,
        expected_review_version=0,
    )
    open_meeting(page, live, meeting)
    page.locator("#meeting-tab-transcript").click()
    page.locator("#transcript-edit-history-title").click()
    actions = page.locator("#transcript-edit-history-list [data-read-edit-version]")
    expect(actions).to_have_count(2)
    expect(actions.first).to_be_visible()
    page.evaluate("() => document.fonts.ready.then(() => true)")
    broken_words = actions.evaluate_all(
        r"""buttons => buttons.flatMap(button => {
            const broken = [];
            const walker = document.createTreeWalker(button, NodeFilter.SHOW_TEXT);
            for (let node = walker.nextNode(); node; node = walker.nextNode()) {
                for (const match of node.data.matchAll(/\S+/gu)) {
                    const range = document.createRange();
                    range.setStart(node, match.index);
                    range.setEnd(node, match.index + match[0].length);
                    const tops = new Set([...range.getClientRects()]
                        .filter(rect => rect.width > 0)
                        .map(rect => Math.round(rect.top * 10) / 10));
                    if (tops.size > 1) {
                        broken.push({word: match[0], lines: tops.size});
                    }
                }
            }
            return broken;
        })"""
    )
    assert broken_words == []
    assert page.evaluate(OVERFLOW) <= 1
    page.locator("#transcript-edit-history-reload").focus()
    page.keyboard.press("Tab")
    expect(actions.first).to_be_focused()


def refresh_transcript_meeting(page, meeting_id):
    assert page.evaluate(
        """async (meetingId) => {
            const { meetingHistory } = await import("/assets/history.js");
            return meetingHistory.refreshMeeting(meetingId);
        }""",
        meeting_id,
    )


def test_native_fixed_revision_keeps_text_and_keyboard_position_through_refresh(live, signed_in):
    _context, page = signed_in()
    meeting, generation, segments = seed_speaker_merge_transcript(live.settings.data_dir)
    open_meeting(page, live, meeting)
    page.locator("#transcript-edit-history-title").press("Enter")
    page.locator("[data-read-edit-version='1']").press("Enter")
    expect(page.locator("[data-read-edit-version='1']")).to_have_attribute("aria-current", "true")
    row = page.locator(".transcript-segment").first
    text = row.locator(".segment-text")
    timestamp = row.locator(".segment-timestamp")
    tab_to(page, ".transcript-segment:first-child .segment-timestamp")
    expect(text).to_have_text("We need a launch plan.")
    assert page.evaluate(
        """async ({ url, generation }) => {
            const response = await fetch(url, {
                method: "PATCH",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({
                    expected_generation_id: generation,
                    expected_source_version: 1,
                    text: "An edit arrived from another tab.",
                }),
            });
            return response.ok;
        }""",
        {
            "url": f"/api/meetings/{meeting}/transcript-segments/{segments[0]}/text",
            "generation": generation,
        },
    )
    refresh_transcript_meeting(page, meeting)
    expect(page.locator("[data-read-edit-version='2']")).to_be_visible()
    expect(page.locator("[data-read-edit-version='1']")).to_have_attribute("aria-current", "true")
    expect(text).to_have_text("We need a launch plan.")
    expect(timestamp).to_be_focused()
    expect(row.locator(".segment-edit-button")).to_have_count(0)
    expect(row.locator("input[data-segment-review]")).to_be_disabled()
    expect(page.locator("#generation-mode")).to_contain_text("Chỉ đọc")
    save_frontend_evidence(page, "fixed-revision-after-refresh.png")
    reload = page.locator("#transcript-edit-history-reload")
    tab_to(page, "#transcript-edit-history-reload")
    refresh_transcript_meeting(page, meeting)
    expect(reload).to_be_enabled()
    expect(reload).to_be_focused()
    page.locator("#transcript-edit-history-latest").press("Enter")
    expect(text).to_have_text("An edit arrived from another tab.")
    expect(row.locator(".segment-edit-button")).to_be_enabled()


def tab_to(page, selector):
    for _ in range(120):
        page.keyboard.press("Tab")
        if page.evaluate("(selector) => document.activeElement.matches(selector)", selector):
            return
    pytest.fail(f"Tab did not reach {selector}")


@pytest.mark.parametrize("move_focus", [False, True])
def test_native_review_rapid_toggle_keeps_one_saved_event(live, signed_in, move_focus):
    _context, page = signed_in()
    data = live.settings.data_dir
    meeting, generation, segments = seed_speaker_merge_transcript(data)
    open_meeting(page, live, meeting)
    page.locator("#transcript-edit-history-title").press("Enter")
    selector = f"input[data-segment-review][data-segment-id='{segments[0]}']"
    review = page.locator(selector)
    expect(review).not_to_be_checked()
    expect(review).to_be_enabled()
    requests = []
    page.route("**/segments/review", lambda route: requests.append(route))
    tab_to(page, selector)
    with page.expect_request("**/segments/review"):
        page.keyboard.press("Space")
    refresh_transcript_meeting(page, meeting)
    expect(review).to_be_focused()
    expect(review).to_have_attribute("aria-disabled", "true")
    page.keyboard.press("Space")
    expect(review).not_to_be_checked()
    if move_focus:
        page.keyboard.press("Tab")
        other_focus = page.evaluate_handle("document.activeElement")
    requests[0].continue_()
    expect(review).to_have_attribute("data-review-version", "1")
    expect(review).to_be_checked()
    expect(page.locator("#transcript-edit-history-list li").first).to_have_attribute(
        "data-edit-version", "2"
    )
    expect(page.locator("#transcript-edit-history-list li")).to_have_count(2)
    if move_focus:
        assert page.evaluate("(previous) => document.activeElement === previous", other_focus)
    else:
        expect(review).to_be_focused()
    history = read_transcript_edit_history(data, meeting, generation)
    assert history["reviews"][segments[0]] == {"checked": True, "review_version": 1}
    assert [row["kind"] for row in history["revisions"]] == ["segment_review", "generated"]
    assert len(requests) == 1


@pytest.mark.parametrize("fail_reload", [False, True])
def test_native_review_rejected_uncheck_reconciles_saved_checkbox(live, signed_in, fail_reload):
    _context, page = signed_in()
    data = live.settings.data_dir
    meeting, generation, segments = seed_speaker_merge_transcript(data)
    open_meeting(page, live, meeting)
    selector = f"input[data-segment-review][data-segment-id='{segments[0]}']"
    review = page.locator(selector)
    tab_to(page, selector)
    page.keyboard.press("Space")
    expect(review).to_have_attribute("data-review-version", "1")
    expect(review).to_be_enabled()
    page.route(
        "**/segments/review",
        lambda route: route.fulfill(
            status=409, json={"detail": {"code": "segment_review_changed", "message": "Changed"}}
        ),
    )
    if fail_reload:
        page.route("**/edit-history", lambda route: route.fulfill(status=503))
    review.focus()
    with page.expect_response("**/edit-history", timeout=5_000):
        page.keyboard.press("Space")
    status = review.locator("xpath=../..").locator("[data-review-status]")
    if fail_reload:
        expect(status).to_contain_text("Chưa xác minh")
        assert review.evaluate("(input) => input.indeterminate")
        page.unroute("**/edit-history")
        reload_button = review.locator("xpath=../..").locator("[data-review-reload]")
        tab_to(page, "[data-review-reload]:not([hidden])")
        expect(reload_button).to_be_focused()
        page.keyboard.press("Enter")
    expect(review).to_be_checked()
    expect(status).to_contain_text("đã tải lại")
    assert not review.evaluate("(input) => input.indeterminate")
    expect(review).to_be_focused()
    expect(page.locator("#transcript-edit-history-list")).to_be_hidden()
    history = read_transcript_edit_history(data, meeting, generation)
    assert history["reviews"][segments[0]]["checked"]
    assert len(history["revisions"]) == 2


@pytest.mark.parametrize("lost_operation", ["merge", "undo"])
def test_native_merge_and_undo_verify_original_receipts(live, signed_in, lost_operation):
    _context, page = signed_in()
    data = live.settings.data_dir
    meeting, generation, _segments = seed_speaker_merge_transcript(data)
    open_meeting(page, live, meeting)
    page.on("dialog", lambda dialog: dialog.accept())
    requests = []

    def lose_first_receipt(route):
        if route.request.method != "POST":
            route.continue_()
            return
        request = (route.request.url, route.request.post_data)
        response = route.fetch()
        assert response.ok
        payload = response.json()
        route.fulfill(json={} if request not in requests else payload)
        requests.append(request)

    pattern = "**/speaker-merge" if lost_operation == "merge" else "**/speaker-merge/*/undo"
    page.route(pattern, lose_first_receipt)
    page.locator("#context-mode-speakers").click()
    tab_to(page, "#speaker-merge summary")
    page.keyboard.press("Enter")
    tab_to(page, "#speaker-merge-preview")
    page.keyboard.press("Enter")
    expect(page.locator("#speaker-merge-confirm")).to_be_enabled()
    tab_to(page, "#speaker-merge-confirm")
    page.keyboard.press("Enter")
    if lost_operation == "merge":
        expect(page.locator("#speaker-merge-preview-status")).to_contain_text("chưa xác nhận")
        assert read_transcript_edit_history(data, meeting, generation)["revisions"][0]["kind"] == (
            "speakers_merged"
        )
        tab_to(page, "#speaker-merge-retry")
        page.keyboard.press("Enter")
        expect(page.locator("#speaker-merge-retry")).to_be_hidden()
    expect(page.locator(".segment-speaker").first).to_have_text("Taylor")

    tab_to(page, "#transcript-edit-history-title")
    page.keyboard.press("Enter")
    expect(page.locator("[data-undo-edit-version='2']")).to_be_enabled()
    tab_to(page, "[data-undo-edit-version='2']")
    page.keyboard.press("Enter")
    if lost_operation == "undo":
        expect(page.locator("#transcript-edit-history-status")).to_contain_text("chưa xác nhận")
        assert read_transcript_edit_history(data, meeting, generation)["revisions"][0]["kind"] == (
            "speaker_merge_undone"
        )
        tab_to(page, "#transcript-edit-history-retry")
        page.keyboard.press("Enter")
    expect(page.locator(".segment-speaker").first).to_have_text("Morgan")
    expect(page.locator("#transcript-edit-history-list li")).to_have_count(3)
    expect(page.locator("[data-undo-edit-version='2']")).to_be_disabled()
    assert len(requests) == 2
    assert requests[0] == requests[1]
    history = read_transcript_edit_history(data, meeting, generation)
    assert [row["kind"] for row in history["revisions"]] == [
        "speaker_merge_undone",
        "speakers_merged",
        "generated",
    ]
    assert history["revisions"][0]["undo_of_version"] == 2


@pytest.mark.parametrize(
    ("operation", "committed"), [("merge", True), ("undo", True), ("undo", False)]
)
def test_native_old_generation_receipt_recovery_is_scoped(live, signed_in, operation, committed):
    _context, page = signed_in()
    data = live.settings.data_dir
    meeting, generation, _segments = seed_speaker_merge_transcript(data)
    open_meeting(page, live, meeting)
    page.on("dialog", lambda dialog: dialog.accept())
    page.locator("#context-mode-speakers").click()
    page.locator("#speaker-merge summary").press("Enter")

    def merge():
        page.locator("#speaker-merge-preview").press("Enter")
        expect(page.locator("#speaker-merge-confirm")).to_be_enabled()
        page.locator("#speaker-merge-confirm").press("Enter")

    if operation == "undo":
        merge()
        expect(page.locator(".segment-speaker").first).to_have_text("Taylor")
    page.locator("#transcript-edit-history-title").press("Enter")
    requests = []
    original_receipts = []
    pattern = "**/speaker-merge" if operation == "merge" else "**/speaker-merge/*/undo"

    def hold_first_receipt(route):
        if route.request.method != "POST":
            route.continue_()
            return
        requests.append((route.request.url, route.request.post_data_buffer))
        if len(requests) > 1:
            route.continue_()
            return
        if committed:
            response = route.fetch()
            assert response.ok
            original_receipts.append(response.json())
        held.append(route)
        page.evaluate("document.documentElement.dataset.fixtureReceiptHeld = 'true'")

    held = []
    page.route(pattern, hold_first_receipt)
    if operation == "merge":
        merge()
    else:
        page.locator("[data-undo-edit-version='2']").press("Enter")
    expect(page.locator("#transcript-generation")).to_have_attribute("aria-busy", "true")
    focus = page.locator(
        "#speaker-merge summary" if operation == "merge" else "#transcript-edit-history-title"
    )
    expect(focus).to_be_focused()
    refresh_transcript_meeting(page, meeting)
    expect(page.locator("#transcript-generation")).to_have_attribute("aria-busy", "true")
    expect(focus).to_be_focused()
    expect(page.locator("html")).to_have_attribute("data-fixture-receipt-held", "true")
    before = read_transcript_edit_history(data, meeting, generation)

    rerun_transcript(data, meeting)
    with sqlite3.connect(database_path(data)) as connection:
        latest = connection.execute(
            "SELECT current_generation_id FROM meetings WHERE id = ?", (meeting,)
        ).fetchone()[0]
        connection.execute(
            "INSERT INTO generation_speakers(generation_id, speaker_id, display_name, "
            "first_seen_seconds, last_seen_seconds) VALUES (?, 'SPEAKER_01', 'Taylor', 4.0, 5.0)",
            (latest,),
        )
    refresh_transcript_meeting(page, meeting)
    expect(page.locator("#generation-selector")).to_have_value(latest)
    expect(page.locator(".segment-text").first).to_have_text("A fresh pass heard the opening.")
    expect(page.locator(".segment-edit-button").first).to_be_enabled()
    expect(page.locator("#speaker-merge-preview")).to_be_enabled()
    latest_review = page.locator("input[data-segment-review]").first
    expect(latest_review).to_have_attribute("aria-disabled", "false")
    held[0].fulfill(json={})
    latest_review.click()
    expect(latest_review).to_be_checked()
    expect(page.locator("#transcript-edit-history-retry")).to_be_hidden()
    expect(page.locator("#speaker-merge-retry")).to_be_hidden()

    page.locator("#generation-selector").select_option(generation)
    page.locator("[data-read-edit-version='1']").press("Enter")
    expect(page.locator("[data-read-edit-version='1']")).to_have_attribute("aria-current", "true")
    expect(page.locator(".segment-text").first).to_have_text("We need a launch plan.")
    expect(page.locator(".segment-speaker").first).to_have_text("Morgan")
    expect(page.locator("#generation-mode")).to_contain_text("Chỉ đọc")
    expect(page.locator(".segment-edit-button")).to_have_count(0)
    expect(page.locator("#speaker-merge")).to_be_hidden()
    retry = page.locator("#transcript-edit-history-retry")
    expect(retry).to_be_enabled()
    with page.expect_response(
        lambda response: response.request.method == "POST" and response.url == requests[0][0]
    ) as replay:
        retry.press("Enter")
    assert replay.value.status == (200 if committed else 409)
    if committed:
        assert replay.value.json() == original_receipts[0]
    else:
        assert replay.value.json()["detail"]["code"] == "current_generation_changed"
        expect(page.locator("#transcript-edit-history-status")).to_contain_text("đã đổi")
    expect(retry).to_be_hidden()
    expect(page.locator("#transcript-edit-history-title")).to_be_focused()
    expect(page.locator("[data-read-edit-version='1']")).to_have_attribute("aria-current", "true")
    expect(page.locator(".segment-speaker").first).to_have_text("Morgan")
    assert requests[0] == requests[1]
    changed = json.loads(requests[0][1])
    changed["expected_source_version"] += 1
    assert page.evaluate(
        """async ({ url, body }) => {
            const response = await fetch(url, {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify(body),
            });
            return [response.status, (await response.json()).detail.code];
        }""",
        {"url": requests[0][0], "body": changed},
    ) == [409, "request_conflict" if committed else "current_generation_changed"]
    assert read_transcript_edit_history(data, meeting, generation) == before
    save_frontend_evidence(page, f"older-{operation}-{'replayed' if committed else 'terminal'}.png")

    page.locator("#generation-selector").select_option(latest)
    expect(latest_review).to_be_checked()
    expect(page.locator(".segment-edit-button").first).to_be_enabled()
    expect(page.locator("#speaker-merge-preview")).to_be_enabled()


def test_speaker_merge_undo_refreshes_navigation_and_preserves_unrelated_assignment(
    live, signed_in
):
    """Confirmed merge and Undo install the server copy while leaving an unrelated edit intact."""
    _context, page = signed_in()
    meeting_id, _generation_id, segment_ids = seed_speaker_merge_transcript(live.settings.data_dir)
    open_meeting(page, live, meeting_id)
    page.on("dialog", lambda dialog: dialog.accept())
    page.locator("#context-mode-speakers").click()
    page.locator("#speaker-merge summary").click()
    page.locator("#speaker-merge-source").select_option("SPEAKER_00")
    page.locator("#speaker-merge-target").select_option("SPEAKER_01")
    page.locator("#speaker-merge-preview").click()
    status = page.locator("#speaker-merge-preview-status")
    confirm = page.locator("#speaker-merge-confirm")
    expect(status).to_contain_text("1 đoạn")
    expect(confirm).to_be_enabled()
    page.locator("#speaker-merge-target").select_option("SPEAKER_00")
    expect(confirm).to_be_disabled()
    expect(status).to_be_empty()
    page.locator("#speaker-merge-target").select_option("SPEAKER_01")
    expect(confirm).to_be_disabled()
    page.locator("#speaker-merge-preview").click()
    expect(status).to_contain_text("1 đoạn")
    confirm.click()
    rows = page.locator(".transcript-segment")
    expect(rows.nth(0).locator(".segment-speaker")).to_have_text("Taylor")

    page.locator("#transcript-edit-history-title").click()
    # The unrelated segment was already on the target speaker. Change it after the merge.
    page.locator(f"[data-segment-id='{segment_ids[1]}'] [data-edit-segment]").click()
    unrelated = page.locator(f"[data-segment-id='{segment_ids[1]}'] .segment-speaker-select")
    unrelated.select_option("SPEAKER_00")
    expect(unrelated).to_have_value("SPEAKER_00")
    expect(page.locator("#transcript-mutation-status")).to_contain_text("Đã lưu lựa chọn người nói")

    expect(page.locator("#transcript-edit-history-list li").first).to_have_attribute(
        "data-edit-version", "3"
    )
    page.locator("[data-undo-edit-version='2']").click()
    expect(page.locator(f"[data-segment-id='{segment_ids[0]}'] .segment-speaker")).to_have_text(
        "Morgan"
    )
    expect(
        page.locator(f"[data-segment-id='{segment_ids[1]}'] .segment-speaker-select")
    ).to_have_value("SPEAKER_00")
    review = page.locator("input[data-segment-review]").first
    review.click()
    expect(review).to_have_attribute("data-review-version", "1")
    expect(review).to_be_checked()
    page.reload()
    expect(page.locator("input[data-segment-review]").first).to_be_checked()
    page.set_viewport_size({"width": 1440, "height": 1000})
    page.locator("#transcript-edit-history-title").click()
    page.locator("[data-read-edit-version='1']").click()
    expect(page.locator("[data-read-edit-version='1']")).to_have_attribute("aria-current", "true")
    expect(page.locator("input[data-segment-review]").first).to_be_disabled()
    expect(page.locator("input[data-segment-review]").first).not_to_be_checked()
    page.locator("#transcript-edit-history-latest").click()
    expect(page.locator("input[data-segment-review]").first).to_be_checked()
    save_frontend_evidence(page, "merge-undo-1440-light.png")
    page.locator("[data-theme-toggle]").click()
    save_frontend_evidence(page, "merge-undo-1440-dark.png")
    page.set_viewport_size(PHONE)
    save_frontend_evidence(page, "merge-undo-390-dark.png")


@pytest.mark.parametrize("operation", ["merge", "undo", "review"])
def test_confirmed_transcript_history_write_refreshes_peer(
    live,
    browser_signed_in,  # noqa: F811
    operation,
):
    context, writer = browser_signed_in()
    data = live.settings.data_dir
    meeting, generation, segments = seed_speaker_merge_transcript(data)
    if operation == "review":
        destination = seed_meeting(data, "Away from the transcript", "2026-10-13")
    open_meeting(writer, live, meeting)
    speaker_selector = ".segment-speaker"
    review_selector = "input[data-segment-review]"
    writer.locator("#context-mode-speakers").click()
    confirm = writer.locator("#speaker-merge-confirm")
    history_title = "#transcript-edit-history-title"
    history_latest = "#transcript-edit-history-list li"
    accept_confirmation = operation == "undo"
    writer.on("dialog", lambda dialog: dialog.accept() if accept_confirmation else dialog.dismiss())

    if operation in ("merge", "undo"):
        writer.locator("#speaker-merge summary").click()
        writer.locator("#speaker-merge-preview").click()
        expect(confirm).to_be_enabled()
    if operation == "undo":
        confirm.click()
        expect(writer.locator(speaker_selector).first).to_have_text("Taylor")
        writer.locator(history_title).click()

    peer = context.new_page()
    open_meeting(peer, live, meeting)
    peer_speaker = peer.locator(speaker_selector).first
    peer_review = peer.locator(review_selector).first
    expect(peer_speaker).to_have_text("Taylor" if operation == "undo" else "Morgan")
    expect(peer_review).not_to_be_checked()
    peer.locator(history_title).click()
    expect(peer.locator(history_latest).first).to_have_attribute(
        "data-edit-version", "2" if operation == "undo" else "1"
    )
    peer.evaluate(
        """() => {
            window.meetingChanges = [];
            window.meetingChangeObserver = new BroadcastChannel('asr-studio:meeting-changes');
            window.meetingChangeObserver.onmessage = event =>
                window.meetingChanges.push(event.data);
        }"""
    )
    meeting_url = f"{live.url}/api/meetings/{meeting}"
    history_url = f"{meeting_url}/transcript-generations/{generation}/edit-history"
    peer_reads = []
    peer.on(
        "request",
        lambda request: (
            peer_reads.append(request.url)
            if request.method == "GET" and request.url in (meeting_url, history_url)
            else None
        ),
    )

    if operation == "merge":
        writes = []
        writer.on(
            "request",
            lambda request: writes.append(request.url) if request.method == "POST" else None,
        )
        confirm.click()
        settle(peer)
        assert writes == []
        assert peer.evaluate("window.meetingChanges") == []
        accept_confirmation = True

        def lose_receipt(route):
            assert route.fetch().ok
            route.fulfill(json={})

        writer.route("**/speaker-merge", lose_receipt, times=1)
        confirm.click()
        retry = writer.locator("#speaker-merge-retry")
        expect(retry).to_be_visible()
        settle(peer)
        assert peer.evaluate("window.meetingChanges") == []
        expect(peer_speaker).to_have_text("Morgan")
        retry.click()
        expect(writer.locator(speaker_selector).first).to_have_text("Taylor")
        expect(peer_speaker).to_have_text("Taylor", timeout=3_000)
    elif operation == "undo":
        pinned = context.new_page()
        open_meeting(pinned, live, meeting)
        pinned.locator(history_title).click()
        fixed = pinned.locator("[data-read-edit-version='2']")
        fixed.click()
        expect(fixed).to_have_attribute("aria-current", "true")
        pinned_review = pinned.locator(review_selector).first
        timestamp = pinned.locator(".segment-timestamp").first
        timestamp.focus()

        writer.locator("[data-undo-edit-version='2']").click()
        expect(writer.locator(speaker_selector).first).to_have_text("Morgan")
        expect(peer_speaker).to_have_text("Morgan", timeout=3_000)
        expect(pinned.locator(history_latest).first).to_have_attribute("data-edit-version", "3")
        expect(fixed).to_have_attribute("aria-current", "true")
        expect(pinned.locator(speaker_selector).first).to_have_text("Taylor")
        expect(pinned_review).to_be_disabled()
        expect(timestamp).to_be_focused()
    else:
        review = writer.locator(review_selector).first
        writer.route(
            "**/segments/review",
            lambda route: route.fulfill(
                status=409,
                json={"detail": {"code": "segment_review_changed", "message": "Changed"}},
            ),
        )
        review.click()
        expect(review.locator("xpath=../..").locator("[data-review-status]")).to_contain_text(
            "đã tải lại"
        )
        settle(peer)
        assert peer.evaluate("window.meetingChanges") == []
        writer.unroute("**/segments/review")

        peer.locator(".segment-edit-button").nth(1).click()
        draft = peer.locator(".segment-text-editor")
        draft.fill("Keep this unsaved peer draft")
        source_version = context.request.get(meeting_url).json()["transcription"]["generation"][
            "source_version"
        ]
        held = hold_first(writer, r"/segments/review$", "PATCH")
        with writer.expect_request("**/segments/review"):
            review.click()
        expect(review).to_have_attribute("aria-disabled", "true")
        assert held
        writer.locator("#recent-list a").filter(has_text="Away from the transcript").click()
        writer.wait_for_url(f"{live.url}/meetings/{destination}")
        expect(writer.locator("#meeting-title")).to_have_text("Away from the transcript")
        assert peer.evaluate("window.meetingChanges") == []
        with writer.expect_response("**/segments/review") as reply:
            held[0].continue_()
        assert reply.value.ok
        expect(peer_review).to_have_attribute("data-review-version", "1", timeout=3_000)
        expect(peer_review).to_be_checked()
        expect(draft).to_have_value("Keep this unsaved peer draft")
        expect(draft).to_be_focused()
        expect(writer.locator("#meeting-title")).to_have_text("Away from the transcript")
        assert (
            context.request.get(meeting_url).json()["transcription"]["generation"]["source_version"]
            == source_version
        )
        history = read_transcript_edit_history(data, meeting, generation)
        assert history["reviews"][segments[0]] == {"checked": True, "review_version": 1}

    expected_version = "3" if operation == "undo" else "2"
    expect(peer.locator(history_latest).first).to_have_attribute(
        "data-edit-version", expected_version
    )
    settle(peer)
    assert peer_reads == [meeting_url, history_url]
    messages = peer.evaluate("window.meetingChanges")
    assert len(messages) == 1, "expected one notification without a receiver echo"
    assert messages[0]["meetingId"] == meeting
    assert messages[0]["reason"] == "transcript"


def test_stale_two_tab_merge_announces_fresh_count_and_cancel_keeps_assignments(live, signed_in):
    _context, page = signed_in()
    # A separate context represents another signed-in window that missed the broadcast.
    _editor_context, editor = signed_in()
    data = live.settings.data_dir
    meeting, generation, segments = seed_speaker_merge_transcript(data)
    open_meeting(page, live, meeting)
    open_meeting(editor, live, meeting)

    messages = []

    def answer(dialog):
        assert dialog.type == "confirm"
        messages.append(dialog.message)
        if len(messages) == 1:
            dialog.accept()
        else:
            dialog.dismiss()

    page.on("dialog", answer)
    page.locator("#context-mode-speakers").click()
    page.locator("#speaker-merge summary").click()
    page.locator("#speaker-merge-source").select_option("SPEAKER_00")
    page.locator("#speaker-merge-target").select_option("SPEAKER_01")
    preview = page.locator("#speaker-merge-preview")
    status = page.locator("#speaker-merge-preview-status")
    confirm = page.locator("#speaker-merge-confirm")
    preview.click()
    expect(status).to_contain_text("1 đoạn")
    expect(confirm).to_be_enabled()

    second_row = editor.locator(f".transcript-segment[data-segment-id='{segments[1]}']")
    second_row.locator("[data-edit-segment]").click()
    second_row.locator(".segment-speaker-select").select_option("SPEAKER_00")
    expect(editor.locator("#transcript-mutation-status")).to_contain_text(
        "Đã lưu lựa chọn người nói"
    )

    with page.expect_response("**/speaker-merge") as stale:
        confirm.click()
    assert stale.value.status == 409
    assert stale.value.json()["detail"]["code"] == "source_version_changed"
    expect(status).to_contain_text("Transcript đã đổi")
    expect(page.locator(".segment-speaker").nth(1)).to_have_text("Morgan")

    before = read_transcript_edit_history(data, meeting, generation)
    preview.click()
    expect(confirm).to_be_enabled()
    fresh_status = status.inner_text()
    save_frontend_evidence(page, "merge-fresh-count-two.png")
    posts = []
    page.on("request", lambda request: posts.append(request) if request.method == "POST" else None)
    tab_to(page, "#speaker-merge-confirm")
    page.keyboard.press("Enter")
    expect(confirm).to_be_focused()
    expect(page.locator(".segment-speaker")).to_have_text(["Morgan", "Morgan"])
    assert not posts
    assert read_transcript_edit_history(data, meeting, generation) == before
    assert len(messages) == 2
    assert ("2 đoạn" in fresh_status, "1 đoạn" in messages[0], "2 đoạn" in messages[1]) == (
        True,
        True,
        True,
    ), (fresh_status, messages)


def test_fixed_revision_blocks_keyboard_speaker_draft_reapply_until_current(live, signed_in):
    _context, page = signed_in()
    data = live.settings.data_dir
    meeting, generation, _segments = seed_speaker_merge_transcript(data)
    open_meeting(page, live, meeting)

    pattern = "**/speakers"
    page.route(pattern, lambda route: route.fulfill(status=503))
    page.locator("#context-mode-speakers").click()
    name = page.locator("#speaker-add-name")
    name.fill("Draft speaker")
    name.press("Enter")
    reapply = page.locator("[data-reapply-speaker-add-draft]")
    expect(reapply).to_be_enabled()
    page.unroute(pattern)

    page.locator("#transcript-edit-history-title").press("Enter")
    fixed = page.locator("[data-read-edit-version='1']")
    fixed.press("Enter")
    expect(fixed).to_have_attribute("aria-current", "true")
    draft = page.locator(".transcript-speaker-add-draft-review")
    expect(draft).to_contain_text("Draft speaker")
    before = read_transcript_edit_history(data, meeting, generation)
    posts = []
    page.on("request", lambda request: posts.append(request) if request.method == "POST" else None)

    # Enter stays on the search input when the disabled button cannot take focus.
    page.locator("#transcript-search").focus()
    reapply.press("Enter")
    expect(reapply).to_be_disabled()
    expect(reapply).not_to_be_focused()
    assert not posts
    assert read_transcript_edit_history(data, meeting, generation) == before
    save_frontend_evidence(page, "fixed-speaker-draft-read-only.png")

    page.locator("#transcript-edit-history-latest").press("Enter")
    expect(reapply).to_be_enabled()
    tab_to(page, "[data-reapply-speaker-add-draft]")
    with page.expect_response(pattern) as added:
        page.keyboard.press("Enter")
    assert added.value.ok
    expect(reapply).to_have_count(0)
    assert len(posts) == 1
    latest = read_transcript_edit_history(data, meeting, generation, edit_version=2)
    assert any(speaker["display_name"] == "Draft speaker" for speaker in latest["speakers"])
    save_frontend_evidence(page, "current-speaker-draft-reapplied.png")


def test_stale_speaker_merge_undo_reports_conflict_and_keeps_history_readable(live, signed_in):
    """Undo reports a changed affected assignment and keeps the saved history visible."""
    _context, page = signed_in()
    meeting_id, generation_id, segment_ids = seed_speaker_merge_transcript(live.settings.data_dir)
    open_meeting(page, live, meeting_id)
    page.on("dialog", lambda dialog: dialog.accept())
    page.locator("#context-mode-speakers").click()
    page.locator("#speaker-merge summary").click()
    page.locator("#speaker-merge-source").select_option("SPEAKER_00")
    page.locator("#speaker-merge-target").select_option("SPEAKER_01")
    page.locator("#speaker-merge-preview").click()
    page.locator("#speaker-merge-confirm").click()
    page.locator("#transcript-edit-history-title").click()
    expect(page.locator("[data-undo-edit-version='2']")).to_be_visible()
    with sqlite3.connect(database_path(live.settings.data_dir)) as connection:
        connection.execute(
            "UPDATE transcript_segments SET assignment_version = assignment_version + 1 "
            "WHERE id = ?",
            (segment_ids[0],),
        )
    page.locator("[data-undo-edit-version='2']").click()
    expect(page.locator("#transcript-edit-history-status")).to_contain_text("đổi")
    expect(page.locator("[data-edit-version='2']")).to_be_visible()


def test_the_transcript_label_has_no_counts_until_there_is_a_transcript(live, signed_in):
    _context, page = signed_in()
    meeting_id = seed_meeting(live.settings.data_dir, "No transcript yet")
    open_meeting(page, live, meeting_id)
    expect(page.locator(TRANSCRIPT_TAB)).to_have_text("Transcript & bản ghi")
    expect(page.locator("#meeting-tab-count")).to_have_text("")


def test_the_transcript_tab_drops_its_title_and_label_when_the_transcript_goes_away(
    live, signed_in
):
    _context, page = signed_in()
    meeting_id, _generation_id, _segments = seed_completed_transcript(live.settings.data_dir)
    empty_id = seed_meeting(live.settings.data_dir, "Empty after")
    open_meeting(page, live, meeting_id)
    expect(page.locator(TRANSCRIPT_TAB)).to_have_attribute("title", re.compile("cần kiểm tra"))
    page.locator("#history-search").fill("Empty after")
    page.locator(f'#recent-list a[data-meeting-link="{empty_id}"]').click()
    expect(page.locator("#meeting-title")).to_have_text("Empty after")
    expect(page.locator("#meeting-tab-count")).to_have_text("")
    expect(page.locator(TRANSCRIPT_TAB)).not_to_have_attribute("title", re.compile(".*"))
    expect(page.locator(TRANSCRIPT_TAB)).not_to_have_attribute("aria-label", re.compile(".*"))


def test_the_counts_follow_the_transcript_that_is_shown(live, signed_in):
    """Switching to a past transcript shows its own counts, the same ones its rows show."""
    _context, page = signed_in()
    meeting_id, generation_id, _segments = seed_completed_transcript(live.settings.data_dir)
    # A newer complete generation with one segment, so the first one becomes history.
    with sqlite3.connect(database_path(live.settings.data_dir)) as connection:
        connection.execute("PRAGMA foreign_keys = ON")
        new_task = uuid.uuid4().hex
        connection.execute(
            "INSERT INTO tasks(id, request_id, request_hash, meeting_id, kind, model_path, "
            "model_name, device, compute_type, language_hint, status, stage, result_scope, "
            "audio_duration_seconds, transcript_end_seconds, segment_count) "
            "VALUES (?, ?, ?, ?, 'transcription', '/models/whisper-small', 'whisper-small', "
            "'cpu', 'int8', 'en', 'succeeded', 'complete', 'transcript_only', 30.0, 5.0, 1)",
            (new_task, f"seed-{new_task}", f"hash-{new_task}", meeting_id),
        )
        newer = uuid.uuid4().hex
        connection.execute(
            "INSERT INTO transcript_generations(id, meeting_id, task_id, generation_number, "
            "status, language_hint, model_name, language_probability, uncertainty_policy, "
            "segment_count, diarization_model_name, regular_turn_count, exclusive_turn_count, "
            "alignment_policy) VALUES (?, ?, ?, 2, 'complete', 'en', 'whisper-small', 0.9, "
            "'test-policy', 1, 'community-1', 1, 0, 'test-alignment')",
            (newer, meeting_id, new_task),
        )
        connection.execute(
            "INSERT INTO generation_speakers(generation_id, speaker_id, display_name, "
            "first_seen_seconds, last_seen_seconds) VALUES (?, 'SPEAKER_00', 'Morgan', 1.0, 5.0)",
            (newer,),
        )
        connection.execute(
            "INSERT INTO transcript_segments(id, generation_id, sequence, start_seconds, "
            "end_seconds, text, original_speaker_id, speaker_id, avg_logprob, no_speech_prob, "
            "compression_ratio, uncertain, review_reasons, overlap, speaker_dominance, "
            "assignment_version) VALUES (?, ?, 0, 1.0, 2.0, 'Only line.', 'SPEAKER_00', "
            "'SPEAKER_00', -0.2, 0.05, 1.0, 1, '[]', 0, 1.0, 1)",
            (uuid.uuid4().hex, newer),
        )
        connection.execute(
            "UPDATE meetings SET current_generation_id = ? WHERE id = ?", (newer, meeting_id)
        )
    open_meeting(page, live, meeting_id)
    expect(page.locator(TRANSCRIPT_TAB)).to_have_attribute("title", "1 đoạn · 1 cần kiểm tra")
    page.locator("#generation-selector").select_option(generation_id)
    expect(page.locator("#transcript-segments > li")).to_have_count(2)
    expect(page.locator(TRANSCRIPT_TAB)).to_have_attribute("title", "2 đoạn · 0 cần kiểm tra")


# ---- AC 3: the Notes tab holds all of the notes ----


def test_notes_tab_holds_the_whole_notes_part(live, signed_in):
    _context, page = signed_in()
    meeting_id, *_ = _seed_saved_notes(live.settings.data_dir)
    open_meeting(page, live, meeting_id)
    expect_tab(page, "notes")

    panel = page.locator("#meeting-panel-notes")
    in_panel = (
        "#notes-panel",
        "#notes-change",
        "#notes-output-language",
        "#notes-provider",
        "#notes-model",
        "#notes-start",
        "#notes-cancel",
        "#notes-status",
        "#notes-error",
        "#notes-saved-work",
        "#notes-revision-selector",
        "#notes-mode-view",
        "#notes-mode-write",
        "#notes-save",
        "#notes-copy",
        "#notes-export",
    )
    for selector in in_panel:
        assert panel.locator(selector).count() == 1, selector
        assert page.locator(f"#meeting-panel-transcript {selector}").count() == 0, selector
    # Processing belongs to a meeting-level context between status and tab content.
    processing = page.locator("#meeting-processing")
    for selector in (
        "#processing-attention",
        "#processing-details-toggle",
        "#processing-summary",
        "#processing-details",
        "#notes-task-details",
    ):
        assert processing.locator(selector).count() == 1
    assert page.evaluate(
        """() => {
            const status = document.querySelector('#meeting-status-bar');
            const processing = document.querySelector('#meeting-processing');
            const tabs = document.querySelector('#meeting-tabs');
            return Boolean(status.compareDocumentPosition(processing)
                & Node.DOCUMENT_POSITION_FOLLOWING)
              && Boolean(processing.compareDocumentPosition(tabs)
                & Node.DOCUMENT_POSITION_FOLLOWING);
        }"""
    )
    assert page.locator("#notes-task-details #notes-steps").count() == 1
    assert page.locator("#meeting-panel-transcript #notes-task-details").count() == 0
    # The saved source is not part of the notes: its card sits in the Transcript tab.
    assert panel.locator("#notes-source-view").count() == 0
    assert page.locator("#meeting-panel-transcript > #notes-source-view").count() == 1
    # The three selects sit behind "Đổi…".
    expect(panel.locator("#notes-change")).to_be_visible()
    panel.locator("#notes-change").click()
    for selector in (
        "#notes-output-language",
        "#notes-provider",
        "#notes-model",
        "#notes-start",
        "#notes-revision-selector",
        "#notes-mode-view",
        "#notes-mode-write",
        "#notes-copy",
        "#notes-export",
        "#notes-preview",
    ):
        expect(panel.locator(selector)).to_be_visible()
    # Save and Cancel are editing controls: the read view keeps them out of the
    # toolbar, then exposes both when Write is selected.
    expect(panel.locator("#notes-save")).to_be_hidden()
    expect(panel.locator("#notes-edit-cancel")).to_be_hidden()
    panel.locator("#notes-mode-write").click()
    expect(panel.locator("#notes-save")).to_be_visible()
    expect(panel.locator("#notes-edit-cancel")).to_be_visible()
    panel.locator("#notes-mode-view").click()
    expect(panel.locator("#notes-save")).to_be_hidden()
    # Nothing of the transcript or the recording is in this tab.
    for selector in (
        "#transcription-panel",
        ".player-bar",
        "#meeting-audio",
        "#transcript-segments",
    ):
        assert panel.locator(selector).count() == 0, selector
        expect(page.locator(selector)).to_be_hidden()


def test_notes_progress_and_errors_show_in_the_notes_tab(live, signed_in):
    _context, page = signed_in()
    meeting_id, task_id, owner_id = running_notes(live)
    open_meeting(page, live, meeting_id)
    expect_tab(page, "notes")
    expect(page.locator("#processing-details")).to_be_hidden()
    expect(page.locator("#processing-summary")).to_be_visible()
    page.locator("#processing-details-toggle").click()
    expect(page.locator("#notes-steps")).to_be_visible()
    expect(page.locator("#notes-cancel")).to_be_visible()
    end_notes_run(live, task_id, owner_id, "failed")
    # A failed run reads in the status line of the tab that is open.
    expect(page.locator("#notes-status")).to_contain_text("tạm thời không khả dụng", timeout=10_000)
    expect(page.locator("#notes-status")).to_be_visible()


# ---- AC 4: no hash, the tab follows the meeting's state ----


@pytest.mark.parametrize("scenario", sorted(SCENARIOS))
def test_the_default_tab_follows_the_state_of_the_meeting(live, signed_in, scenario):
    seed, expected = SCENARIOS[scenario]
    _context, page = signed_in()
    meeting_id = seed(live)
    open_meeting(page, live, meeting_id)
    expect_tab(page, expected)
    # Choosing the default does not rewrite the address.
    assert page.url == f"{live.url}/meetings/{meeting_id}"


def test_the_default_tab_waits_for_the_notes_answer_and_never_shows_the_wrong_tab(live, signed_in):
    _context, page = signed_in()
    meeting_id, *_ = _seed_saved_notes(live.settings.data_dir)
    held = []
    page.route(f"{live.url}/api/meetings/{meeting_id}/notes", lambda route: held.append(route))
    page.goto(f"{live.url}/meetings/{meeting_id}")
    expect(page.locator("#meeting-title")).to_be_visible()
    expect(page.locator("#meeting-tabs")).to_be_visible()
    wait_for(page, lambda: held)
    # Tabs are there, none chosen, nothing painted: no flash of either panel. The transcript panel
    # is in place but transparent, so its controls work already if it turns out to be the one.
    expect(page.locator('#meeting-tabs [role="tab"][aria-selected="true"]')).to_have_count(0)
    expect(page.locator("#meeting-panel-notes")).to_be_hidden()
    assert (
        page.locator("#meeting-panel-transcript").evaluate(
            "element => getComputedStyle(element).opacity"
        )
        == "0"
    )
    # Before a tab is chosen, the first tab is still reachable with Tab.
    assert page.locator(NOTES_TAB).get_attribute("tabindex") == "0"
    assert page.locator(TRANSCRIPT_TAB).get_attribute("tabindex") == "-1"
    for route in held:
        route.continue_()
    expect_tab(page, "notes")


def test_the_transcript_controls_work_while_the_default_waits(live, signed_in):
    """Nothing is hidden from the keyboard or the pointer while the notes read is out."""
    _context, page = signed_in()
    meeting_id, *_ = seed_completed_transcript(live.settings.data_dir)
    held = []
    page.route(f"{live.url}/api/meetings/{meeting_id}/notes", lambda route: held.append(route))
    page.goto(f"{live.url}/meetings/{meeting_id}")
    wait_for(page, lambda: held)
    expect(page.locator('#meeting-tabs [role="tab"][aria-selected="true"]')).to_have_count(0)
    edit = page.locator(".segment-edit-button").first
    expect(edit).to_be_enabled()
    edit.focus()
    expect(edit).to_be_focused()
    for route in held:
        route.continue_()
    expect_tab(page, "transcript")
    expect(edit).to_be_focused()  # the answer changed nothing visible, so it moved nothing


def test_a_failed_notes_read_falls_back_to_the_transcript_tab(live, signed_in):
    _context, page = signed_in()
    meeting_id, *_ = _seed_saved_notes(live.settings.data_dir)
    page.route(
        f"{live.url}/api/meetings/{meeting_id}/notes",
        lambda route: route.fulfill(status=503, json={"detail": "Seeded failure"}),
    )
    open_meeting(page, live, meeting_id)
    expect_tab(page, "transcript")


def test_without_a_notes_answer_the_page_falls_back_to_the_transcript_after_a_while(
    live, signed_in
):
    _context, page = signed_in()
    meeting_id, *_ = _seed_saved_notes(live.settings.data_dir)
    start = datetime.fromisoformat(FIXED_NOW)
    page.clock.install(time=start)
    page.clock.pause_at(start + timedelta(minutes=1))  # from here only run_for moves time
    held = []
    page.route(f"{live.url}/api/meetings/{meeting_id}/notes", lambda route: held.append(route))
    page.goto(f"{live.url}/meetings/{meeting_id}")
    expect(page.locator("#meeting-tabs")).to_be_visible()
    wait_for(page, lambda: held)
    expect(page.locator('#meeting-tabs [role="tab"][aria-selected="true"]')).to_have_count(0)
    page.clock.run_for(3_000)
    expect(page.locator('#meeting-tabs [role="tab"][aria-selected="true"]')).to_have_count(0)
    page.clock.run_for(1_500)  # 4 s without an answer: the transcript is the safe place to be
    expect_tab(page, "transcript")
    assert (
        page.locator("#meeting-panel-transcript").evaluate(
            "element => getComputedStyle(element).opacity"
        )
        == "1"
    )


# ---- AC 5: #notes / #transcript, pushState, Back, reload, routes ----


def test_a_hash_selects_its_tab_over_the_default(live, signed_in):
    _context, page = signed_in()
    saved_id, *_ = _seed_saved_notes(live.settings.data_dir)
    plain_id, *_ = seed_completed_transcript(live.settings.data_dir, title="No notes yet")

    open_meeting(page, live, saved_id, "#transcript")
    expect_tab(page, "transcript")
    open_meeting(page, live, saved_id, "#notes")
    expect_tab(page, "notes")
    open_meeting(page, live, plain_id, "#notes")
    expect_tab(page, "notes")
    expect(page.locator("#notes-start")).to_be_visible()
    open_meeting(page, live, plain_id, "#transcript")
    expect_tab(page, "transcript")
    # A hash that names no tab changes nothing.
    open_meeting(page, live, saved_id, "#elsewhere")
    expect_tab(page, "notes")


def test_changing_tab_pushes_a_hash_entry_and_back_and_forward_restore_it(live, signed_in):
    _context, page = signed_in()
    meeting_id, *_ = seed_completed_transcript(live.settings.data_dir)
    open_meeting(page, live, meeting_id)
    expect_tab(page, "transcript")
    entries = page.evaluate("history.length")

    page.locator(NOTES_TAB).click()
    expect_tab(page, "notes")
    assert fragment(page) == "notes"
    assert page.evaluate("history.length") == entries + 1  # pushState, not replaceState
    page.locator(TRANSCRIPT_TAB).click()
    expect_tab(page, "transcript")
    assert fragment(page) == "transcript"
    assert page.evaluate("history.length") == entries + 2
    # Clicking the tab that is already selected adds nothing.
    page.locator(TRANSCRIPT_TAB).click()
    assert page.evaluate("history.length") == entries + 2

    page.go_back()
    expect_tab(page, "notes")
    assert fragment(page) == "notes"
    page.go_back()
    expect_tab(page, "transcript")
    assert page.url == f"{live.url}/meetings/{meeting_id}"
    page.go_forward()
    expect_tab(page, "notes")
    page.go_forward()
    expect_tab(page, "transcript")


def test_reload_keeps_the_chosen_tab_and_the_route_still_serves_the_page(live, signed_in):
    _context, page = signed_in()
    meeting_id, *_ = _seed_saved_notes(live.settings.data_dir)
    open_meeting(page, live, meeting_id)
    expect_tab(page, "notes")
    page.locator(TRANSCRIPT_TAB).click()
    expect_tab(page, "transcript")
    page.reload()
    expect_tab(page, "transcript")
    assert fragment(page) == "transcript"
    page.locator(NOTES_TAB).click()
    page.reload()
    expect_tab(page, "notes")

    # The routes are unchanged: the meeting path and a saved-source link still serve the page.
    for path in (
        f"/meetings/{meeting_id}",
        f"/meetings/{meeting_id}?notes_source=a&segment=b",
    ):
        response = page.context.request.get(f"{live.url}{path}")
        assert response.status == 200, path
        assert 'id="meeting-tabs"' in response.text(), path


def test_back_returns_to_the_tab_that_was_shown_even_after_the_default_changed(
    live, signed_in, fake_notes_provider
):
    """Opened on the transcript (no notes), then notes start: the default would now be Notes.

    The entry Back returns to remembers the tab it showed, whatever the default says by then.
    """
    _context, page = signed_in()
    meeting_id, *_ = seed_completed_transcript(live.settings.data_dir)
    open_meeting(page, live, meeting_id)
    expect_tab(page, "transcript")
    page.locator(NOTES_TAB).click()
    expect(page.locator("#notes-start")).to_be_enabled()
    page.locator("#notes-start").click()
    expect(page.locator("#notes-cancel")).to_be_visible(timeout=10_000)
    page.go_back()
    expect_tab(page, "transcript")
    page.go_forward()
    expect_tab(page, "notes")


def test_a_hash_typed_in_the_address_bar_changes_the_tab(live, signed_in):
    _context, page = signed_in()
    meeting_id, *_ = seed_completed_transcript(live.settings.data_dir)
    open_meeting(page, live, meeting_id)
    expect_tab(page, "transcript")
    page.evaluate("location.hash = '#notes'")
    expect_tab(page, "notes")
    page.evaluate("location.hash = '#transcript'")
    expect_tab(page, "transcript")


def test_the_tab_survives_a_trip_to_the_calendar_and_back(live, signed_in):
    _context, page = signed_in()
    meeting_id, *_ = _seed_saved_notes(live.settings.data_dir)
    open_meeting(page, live, meeting_id)
    page.locator(TRANSCRIPT_TAB).click()
    expect_tab(page, "transcript")
    open_calendar(page)
    expect(page.locator("#calendar-view")).to_be_visible()
    page.locator("#calendar-back").click()
    expect_tab(page, "transcript")
    assert page.url == f"{live.url}/meetings/{meeting_id}#transcript"


def test_a_meeting_opened_from_the_sidebar_picks_its_own_default(live, signed_in):
    _context, page = signed_in()
    with_notes, *_ = _seed_saved_notes(live.settings.data_dir, title="Has notes")
    seed_completed_transcript(live.settings.data_dir, title="Has none")
    open_meeting(page, live, with_notes)
    expect_tab(page, "notes")
    page.locator("#recent-list a").filter(has_text="Has none").click()
    expect(page.locator("#meeting-title")).to_have_text("Has none")
    expect_tab(page, "transcript")
    page.locator("#recent-list a").filter(has_text="Has notes").click()
    expect(page.locator("#meeting-title")).to_have_text("Has notes")
    expect_tab(page, "notes")


def failed_notes_source(live):
    """A saved notes source (snapshot) of a meeting that has no saved notes and none running."""
    meeting_id, task_id = seed_failed_notes(live)
    snapshot = get_notes_source(
        live.settings.data_dir, _task_source_id(live.settings.data_dir, task_id)
    )
    return (
        meeting_id,
        snapshot["id"],
        snapshot["segments"][0]["id"],
        snapshot["segments"][0]["text"],
    )


def test_a_saved_source_link_opens_the_transcript_tab_unless_a_hash_says_otherwise(live, signed_in):
    _context, page = signed_in()
    meeting_id, _revision, snapshot, segment_ids = _seed_saved_notes(live.settings.data_dir)
    link = f"?notes_source={snapshot['id']}&segment={segment_ids[0]}"
    text = snapshot["segments"][0]["text"]

    # With no hash the default would be notes (it has saved notes); the link wins: the transcript,
    # where the card sits under the player.
    open_meeting(page, live, meeting_id, link)
    expect_tab(page, "transcript")
    expect(page.locator("#notes-source-view")).to_be_visible(timeout=10_000)
    expect(page.locator("#notes-source-text")).to_have_text(text)
    assert parse_qs(urlsplit(page.url).query) == {
        "notes_source": [snapshot["id"]],
        "segment": [segment_ids[0]],
    }

    # A hash wins over the link: the source stays loaded in the transcript tab, which is not shown.
    open_meeting(page, live, meeting_id, f"{link}#notes")
    expect_tab(page, "notes")
    expect(page.locator("#notes-source-view")).to_be_hidden()
    expect(page.locator("#notes-source-text")).to_have_text(text, timeout=10_000)
    page.locator(TRANSCRIPT_TAB).click()
    expect(page.locator("#notes-source-view")).to_be_visible()
    # The query stays when the tab changes.
    assert parse_qs(urlsplit(page.url).query) == {
        "notes_source": [snapshot["id"]],
        "segment": [segment_ids[0]],
    }
    assert fragment(page) == "transcript"


def test_closing_the_source_view_keeps_the_tab_in_the_address(live, signed_in):
    _context, page = signed_in()
    meeting_id, snapshot_id, segment_id, _text = failed_notes_source(live)
    link = f"?notes_source={snapshot_id}&segment={segment_id}#transcript"
    open_meeting(page, live, meeting_id, link)
    expect(page.locator("#notes-source-view")).to_be_visible(timeout=10_000)
    page.locator("#notes-source-close").click()
    expect(page.locator("#notes-source-view")).to_be_hidden()
    assert page.url == f"{live.url}/meetings/{meeting_id}#transcript"
    page.reload()
    expect_tab(page, "transcript")


def test_the_seek_button_moves_the_player_that_sits_in_the_same_tab(live, signed_in, tmp_path):
    _context, page = signed_in()
    meeting_id, revision, _snapshot, segment_ids = _seed_saved_notes(live.settings.data_dir)
    _write_test_recording(live.settings.data_dir, meeting_id, tmp_path)
    link = f"?notes_source={revision['source_snapshot_id']}&segment={segment_ids[0]}"
    open_meeting(page, live, meeting_id, link)
    expect_tab(page, "transcript")  # the card and the player it moves are in the same tab
    expect(page.locator("#notes-source-status")).to_contain_text("Đã tua bản ghi", timeout=10_000)
    audio = page.locator("#meeting-audio")
    expect(page.locator("#audio-transport")).to_be_visible()
    page.locator("#audio-native-options > summary").click()
    expect(audio).to_be_visible()
    page.evaluate("document.querySelector('#meeting-audio').pause()")
    page.evaluate("document.querySelector('#meeting-audio').currentTime = 20")
    address, entries = page.url, page.evaluate("history.length")

    page.locator("#notes-source-seek").click()
    wait_for(
        page,
        lambda: page.evaluate(
            "Math.abs(document.querySelector('#meeting-audio').currentTime - 1) < 0.1"
        ),
    )
    expect_tab(page, "transcript")  # nothing to switch to
    assert focused_id(page) == "notes-source-seek"
    assert (page.url, page.evaluate("history.length")) == (address, entries)  # no new entry
    assert audio.evaluate("element => element.paused")  # the button seeks; a chip click also plays


# ---- AC 6: no transcript yet, the Notes tab says so and offers the way to the transcript ----


def test_notes_tab_without_a_transcript_says_so_and_offers_the_transcript_tab(live, signed_in):
    _context, page = signed_in()
    meeting_id = seed_meeting(live.settings.data_dir, "No transcript", "2026-10-19")
    open_meeting(page, live, meeting_id, "#notes")
    expect_tab(page, "notes")

    empty = page.locator("#notes-empty")
    expect(empty).to_be_visible()
    expect(empty.get_by_role("heading", name="Cần transcript trước")).to_be_visible()
    # No picker and no disabled create button: the one control is the way to the transcript.
    panel = page.locator("#meeting-panel-notes")
    expect(panel.locator("select:visible")).to_have_count(0)
    expect(panel.locator("button:visible")).to_have_count(1)
    for selector in (
        "#notes-start",
        "#notes-change",
        "#notes-output-language",
        "#notes-provider",
        "#notes-model",
    ):
        expect(page.locator(selector)).to_be_hidden()
    expect(panel.get_by_role("button", name="Mở transcript")).to_be_visible()

    panel.get_by_role("button", name="Mở transcript").click()
    expect_tab(page, "transcript")
    assert fragment(page) == "transcript"
    assert focused_id(page) == "meeting-tab-transcript"
    expect(page.locator("#start-transcription")).to_be_visible()
    page.go_back()
    expect_tab(page, "notes")


def test_the_empty_state_says_when_the_transcript_is_being_made(live, signed_in):
    _context, page = signed_in()
    meeting_id, *_ = running_transcription(live)
    open_meeting(page, live, meeting_id, "#notes")
    expect(page.locator("#notes-empty")).to_be_visible()
    expect(page.locator("#notes-empty-copy")).to_contain_text("Đang chép lời")
    expect(page.locator("#notes-start")).to_be_hidden()
    expect(page.locator("#notes-empty-open-transcript")).to_be_visible()


def test_the_empty_state_gives_way_to_the_controls_once_there_is_a_transcript(live, signed_in):
    _context, page = signed_in()
    meeting_id, *_ = seed_completed_transcript(live.settings.data_dir)
    open_meeting(page, live, meeting_id, "#notes")
    expect(page.locator("#notes-empty")).to_be_hidden()
    for selector in ("#notes-start", "#notes-change"):
        expect(page.locator(selector)).to_be_visible()
    page.locator("#notes-change").click()
    for selector in ("#notes-output-language", "#notes-provider", "#notes-model"):
        expect(page.locator(selector)).to_be_visible()
    expect(page.locator("#notes-start")).to_be_enabled()


# ---- AC 7: starting notes from anywhere shows the Notes tab ----


def test_starting_notes_from_the_transcript_tab_selects_the_notes_tab(
    live, signed_in, fake_notes_provider
):
    _context, page = signed_in()
    meeting_id, *_ = seed_completed_transcript(live.settings.data_dir)
    open_meeting(page, live, meeting_id)
    expect_tab(page, "transcript")
    expect(page.locator("#notes-start")).to_be_enabled()
    # Nothing in the transcript tab starts notes today, so press the start control from where
    # a future one would be: the tab must still follow the run.
    with page.expect_response(
        lambda response: response.url.endswith("/notes-runs") and response.request.method == "POST"
    ) as accepted:
        page.evaluate("document.querySelector('#notes-start').click()")
    assert accepted.value.status == 202
    expect_tab(page, "notes")
    assert fragment(page) == "notes"
    expect(page.locator("#processing-details")).to_be_hidden()
    page.locator("#processing-details-toggle").click()
    expect(page.locator("#notes-steps")).to_be_visible()
    expect(page.locator("#notes-cancel")).to_be_visible()
    page.go_back()
    expect_tab(page, "transcript")


def test_a_refused_start_does_not_move_the_tab(live, signed_in):
    _context, page = signed_in()
    meeting_id = seed_meeting(live.settings.data_dir, "Nothing to start")
    open_meeting(page, live, meeting_id)
    expect_tab(page, "transcript")
    page.evaluate("document.querySelector('#notes-start').click()")  # no transcript: refused
    expect_tab(page, "transcript")


# ---- AC 8: the name once, and the status strip ----


def test_the_meeting_name_shows_once_on_the_meeting_page(live, signed_in):
    _context, page = signed_in()
    title = "Quarterly planning"
    meeting_id, *_ = _seed_saved_notes(live.settings.data_dir, title=title)
    open_meeting(page, live, meeting_id)

    def shown(name):
        return page.evaluate(
            """name => [...document.querySelectorAll("#workspace *")].filter(element =>
              element.getClientRects().length > 0
              && [...element.childNodes].some(node =>
                node.nodeType === Node.TEXT_NODE && node.textContent.includes(name))).length""",
            name,
        )

    for tab in TABS:
        page.locator(f"#meeting-tab-{tab}").click()
        assert shown(title) == 1
    expect(page.locator("#meeting-title")).to_have_text(title)
    expect(page.locator("#page-title")).to_have_text("Cuộc họp")
    assert page.title() == f"{title} · ASR Studio"
    # The one place is the focus target of the page.
    assert page.locator("#meeting-title").get_attribute("tabindex") == "-1"

    page.locator("#meeting-actions").click()

    page.locator("#edit-meeting").click()
    page.locator("#edit-title").fill("Renamed planning")
    page.get_by_role("button", name="Lưu thay đổi").click()
    expect(page.locator("#meeting-title")).to_have_text("Renamed planning")
    expect(page.locator("#page-title")).to_have_text("Cuộc họp")
    assert shown("Renamed planning") == 1
    assert page.title() == "Renamed planning · ASR Studio"


@pytest.mark.parametrize(
    ("scenario", "recording", "transcript", "notes"),
    [
        (
            "no-transcript",
            "Bản ghi · Đã lưu · 1 giây",
            "Transcript · Chưa chép lời",
            "Notes · Chưa có",
        ),
        (
            "transcribing",
            "Bản ghi · Đã lưu · 2 phút",
            "Transcript · Đang chép lời",
            "Notes · Chưa có",
        ),
        (
            "transcript-only",
            "Bản ghi · Đã lưu · 30 giây",
            "Transcript · Hoàn tất",
            "Notes · Chưa có",
        ),
        ("notes-saved", "Bản ghi · Đã lưu · 30 giây", "Transcript · Hoàn tất", "Notes · 1 bản"),
        (
            "notes-running",
            "Bản ghi · Đã lưu · 30 giây",
            "Transcript · Hoàn tất",
            "Notes · Đang tạo",
        ),
        ("notes-failed", "Bản ghi · Đã lưu · 30 giây", "Transcript · Hoàn tất", "Notes · Thất bại"),
    ],
)
def test_the_header_has_a_short_status_strip_of_recording_transcript_and_notes(
    live, signed_in, scenario, recording, transcript, notes
):
    _context, page = signed_in()
    meeting_id = SCENARIOS[scenario][0](live)
    open_meeting(page, live, meeting_id)
    strip = page.locator("#meeting-status-strip")
    expect(strip).to_be_visible()
    items = strip.locator("li")
    expect(items).to_have_count(3)
    # Recording, transcript, notes: in that order, each one short line, also while it loads.
    expect(items.nth(0)).to_have_text(recording)
    expect(items.nth(1)).to_have_text(transcript)
    expect(items.nth(2)).to_have_text(notes)
    assert page.evaluate(
        "[...document.querySelectorAll('#meeting-status-strip li')]"
        ".every(item => item.getBoundingClientRect().height < 60)"
    )


def test_the_status_strip_follows_a_run_that_ends(live, signed_in):
    _context, page = signed_in()
    meeting_id, task_id, owner_id = running_notes(live)
    open_meeting(page, live, meeting_id)
    expect(page.locator("#status-notes")).to_have_text("Notes · Đang tạo")
    expect(page.locator("#status-notes")).to_have_attribute("data-state", "active")
    end_notes_run(live, task_id, owner_id, "failed")
    expect(page.locator("#status-notes")).to_have_text("Notes · Thất bại", timeout=10_000)
    expect(page.locator("#status-notes")).to_have_attribute("data-state", "problem")


# ---- AC 9: phone tablist stays under the header; provider launchers stay ----


@pytest.mark.parametrize("viewport", [PHONE, NARROW, MINIMUM], ids=["390", "360", "320"])
def test_on_a_phone_the_tablist_is_right_under_the_header_and_the_provider_launchers_stay(
    live, signed_in, viewport
):
    _context, page = signed_in(viewport=viewport)
    meeting_id, *_ = seed_completed_transcript(live.settings.data_dir)
    open_meeting(page, live, meeting_id)
    geometry = page.evaluate(
        """() => {
          const box = selector => document.querySelector(selector).getBoundingClientRect();
          const tabs = document.querySelector("#meeting-tabs");
          let before = tabs.previousElementSibling;
          while (
            before
            && (before.id === "processing-details" || before.id === "processing-attention"
              || (before.id === "meeting-processing" && !before.getClientRects().length))
          ) {
            before = before.previousElementSibling;
          }
          return {
            before: before ? before.id : null,
            gap: box("#meeting-tabs").top - box("#meeting-status-bar").bottom,
            panel: box("#meeting-panel-transcript").top - box("#meeting-tabs").bottom,
            footerTop: box(".sidebar-footer").top,
            footerBottom: box(".sidebar-footer").bottom,
            footerHeight: box(".sidebar-footer").height,
            footerPosition: getComputedStyle(document.querySelector(".sidebar-footer")).position,
            launcherTop: box(".connection-launchers").top,
            launcherBottom: box(".connection-launchers").bottom,
            workspaceClearance: parseFloat(
              getComputedStyle(document.querySelector(".workspace")).paddingBottom),
            viewportHeight: innerHeight,
          };
        }"""
    )
    assert geometry["before"] == "meeting-status-bar"  # the strip now sits inside the status bar
    assert 0 <= geometry["gap"] <= 32, geometry  # nothing sits between the header and the tabs
    assert 0 <= geometry["panel"] <= 32, geometry
    # The provider launchers live in the off-canvas drawer: nothing is fixed to the page bottom
    # and the drawer button opens them.
    assert geometry["footerPosition"] != "fixed", geometry
    page.locator("#sidebar-toggle").click()
    expect(page.locator("#sidebar")).to_be_visible()
    reopened = page.evaluate(
        """() => {
          const box = selector => document.querySelector(selector).getBoundingClientRect();
          const launchers = box(".connection-launchers");
          return { top: launchers.top, bottom: launchers.bottom, viewportHeight: innerHeight };
        }"""
    )
    assert 0 <= reopened["top"] < reopened["bottom"] <= reopened["viewportHeight"], reopened

    expect(page.locator(".workspace-header .connection-launchers")).to_have_count(0)
    launchers = page.locator(".sidebar-footer .connection-launcher:visible")
    expect(launchers).to_have_count(2)
    expect(launchers.nth(0)).to_contain_text("OpenAI")
    expect(launchers.nth(1)).to_contain_text("Google")
    expect(page.locator("#launcher-chatgpt")).to_have_attribute(
        "aria-label", re.compile("^Kết nối OpenAI")
    )
    expect(page.locator("#launcher-antigravity")).to_have_attribute(
        "aria-label", re.compile("^Kết nối Google")
    )
    for selector in ("#launcher-chatgpt", "#launcher-antigravity"):
        expect(page.locator(selector)).to_be_visible()
        assert page.evaluate(OVERFLOW) <= 0
    page.locator("#launcher-chatgpt").click()
    expect(page.locator("#connections-dialog")).to_be_visible()


# ---- AC 11: 360 px, both themes, keyboard focus, reduced motion ----


@pytest.mark.parametrize("scheme", ["light", "dark"])
@pytest.mark.parametrize("viewport", [NARROW, MINIMUM], ids=["360", "320"])
def test_neither_tab_overflows_the_page_sideways(live, signed_in, viewport, scheme):
    _context, page = signed_in(viewport=viewport, color_scheme=scheme)
    meeting_id = seed_review_transcript(
        live.settings.data_dir, title="A meeting with a rather long name to wrap on a narrow screen"
    )
    open_meeting(page, live, meeting_id)
    assert page.evaluate("document.documentElement.dataset.theme") == scheme
    for tab in ("transcript", "notes", "transcript"):
        page.locator(f"#meeting-tab-{tab}").click()
        expect_tab(page, tab)
        assert page.evaluate(OVERFLOW) <= 0, tab
        bar = page.locator("#meeting-tabs").bounding_box()
        assert bar is not None and bar["x"] >= 0 and bar["x"] + bar["width"] <= viewport["width"]
        for name in TABS:  # a label that wraps still fits inside its own tab
            box = page.locator(f"#meeting-tab-{name}").bounding_box()
            assert (
                box is not None and box["x"] >= 0 and box["x"] + box["width"] <= viewport["width"]
            )


@pytest.mark.parametrize("scheme", ["light", "dark"])
def test_tab_focus_is_visible_and_the_selected_tab_is_marked_by_more_than_colour(
    live, signed_in, scheme
):
    _context, page = signed_in(color_scheme=scheme, reduced_motion="reduce")  # no colour mid-fade
    meeting_id, *_ = seed_completed_transcript(live.settings.data_dir)
    open_meeting(page, live, meeting_id)
    tokens = page.evaluate(
        """() => Object.fromEntries(["--accent", "--ink-2"].map(name => [
          name, getComputedStyle(document.documentElement).getPropertyValue(name).trim()]))"""
    )
    accent, muted = rgb(tokens["--accent"]), rgb(tokens["--ink-2"])

    page.locator("#meeting-actions").focus()
    page.keyboard.press("Tab")  # keyboard focus, so :focus-visible applies
    assert focused_id(page) == "meeting-tab-transcript"
    ring = page.locator(TRANSCRIPT_TAB).evaluate(
        """element => {
          const style = getComputedStyle(element);
          return { style: style.outlineStyle, width: parseFloat(style.outlineWidth),
                   color: style.outlineColor };
        }"""
    )
    assert ring["style"] == "solid" and ring["width"] >= 2 and ring["color"] == accent, ring

    def look(name):
        return page.locator(f"#meeting-tab-{name}").evaluate(
            """element => {
              const style = getComputedStyle(element);
              return { color: style.color, underline: style.borderBottomColor,
                       underlineWidth: parseFloat(style.borderBottomWidth),
                       weight: Number(style.fontWeight) };
            }"""
        )

    # A style change settles on the next frame, so wait for the selection's colours to arrive.
    wait_for(page, lambda: look("transcript")["underline"] == accent)
    selected, other = look("transcript"), look("notes")
    assert selected["color"] == accent and selected["underline"] == accent
    assert selected["underlineWidth"] >= 2
    assert other["color"] == muted and other["underline"] == "rgba(0, 0, 0, 0)"
    assert selected["weight"] > other["weight"]  # not colour alone
    # Selecting the other tab moves the marks with it.
    page.keyboard.press("ArrowLeft")
    wait_for(page, lambda: look("notes")["underline"] == accent)
    assert look("transcript")["underline"] != accent


@pytest.mark.parametrize("scheme", ["light", "dark"])
def test_tab_labels_keep_readable_contrast(live, signed_in, scheme):
    _context, page = signed_in(color_scheme=scheme)
    meeting_id = seed_review_transcript(live.settings.data_dir)
    open_meeting(page, live, meeting_id)
    ratios = page.evaluate(
        r"""() => {
          const channels = value => value.match(/[\d.]+/g).map(Number);
          const linear = c => (c /= 255) <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4;
          const luminance = ([r, g, b]) =>
            0.2126 * linear(r) + 0.7152 * linear(g) + 0.0722 * linear(b);
          const backdrop = element => {
            for (let node = element; node; node = node.parentElement) {
              const [r, g, b, a = 1] = channels(getComputedStyle(node).backgroundColor);
              if (a > 0) return [r, g, b];
            }
            return [255, 255, 255];
          };
          return ["#meeting-tab-notes", "#meeting-tab-transcript", "#meeting-tab-count",
                  ".meeting-status-item"].map(selector => {
            const element = document.querySelector(selector);
            const [high, low] = [luminance(channels(getComputedStyle(element).color)),
                                 luminance(backdrop(element))].sort((a, b) => b - a);
            return [selector, (high + 0.05) / (low + 0.05)];
          });
        }"""
    )
    for selector, ratio in ratios:
        assert ratio >= 4.5, (selector, ratio)


@pytest.mark.parametrize("scheme", ["light", "dark"])
def test_in_forced_colors_only_the_selected_tab_draws_an_underline(live, signed_in, scheme):
    _context, page = signed_in(color_scheme=scheme)
    page.emulate_media(forced_colors="active")
    meeting_id, *_ = seed_completed_transcript(live.settings.data_dir)
    open_meeting(page, live, meeting_id)
    expect_tab(page, "transcript")
    marks = page.evaluate(
        """() => {
          const list = document.querySelector("#meeting-tabs");
          const floor = list.getBoundingClientRect().bottom
            - parseFloat(getComputedStyle(list).borderBottomWidth);
          const look = name => {
            const element = document.querySelector(`#meeting-tab-${name}`);
            return { underline: getComputedStyle(element).borderBottomColor,
                     overlap: element.getBoundingClientRect().bottom - floor };
          };
          return { canvas: getComputedStyle(document.body).backgroundColor,
                   notes: look("notes"), transcript: look("transcript") };
        }"""
    )
    # The browser paints a transparent border CanvasText here, which would underline both tabs. The
    # unselected one hides its underline in the canvas colour and stays off the tablist hairline.
    assert marks["notes"]["underline"] == marks["canvas"], marks
    assert marks["transcript"]["underline"] != marks["canvas"], marks
    assert marks["notes"]["overlap"] <= 0.5 and marks["transcript"]["overlap"] <= 0.5, marks


def test_the_tab_transition_follows_reduced_motion(live, signed_in):
    meeting_id, *_ = seed_completed_transcript(live.settings.data_dir)
    for preference in ("no-preference", "reduce"):
        _context, page = signed_in(reduced_motion=preference)
        open_meeting(page, live, meeting_id)
        duration = page.locator(TRANSCRIPT_TAB).evaluate(
            "element => parseFloat(getComputedStyle(element).transitionDuration)"
        )
        if preference == "reduce":
            assert duration <= 0.001, duration
        else:
            assert duration > 0.05, duration
        page.context.close()


def test_the_pinned_player_and_its_clearance_belong_to_the_transcript_tab(live, signed_in):
    _context, page = signed_in(viewport=DESKTOP)
    meeting_id, *_ = seed_completed_transcript(live.settings.data_dir)
    open_meeting(page, live, meeting_id)
    padding = "parseFloat(getComputedStyle(document.documentElement).scrollPaddingBottom) || 0"
    expect_tab(page, "transcript")
    bar = page.locator(".player-bar")
    expect(bar).to_be_visible()
    assert bar.evaluate("e => getComputedStyle(e).position") == "fixed"
    bounds = bar.bounding_box()
    height = page.evaluate("innerHeight")
    assert bounds and 0 < bounds["y"] < bounds["y"] + bounds["height"] <= height
    reserved = page.evaluate(padding)
    assert reserved >= height - bounds["y"]
    page.locator(NOTES_TAB).click()
    expect_tab(page, "notes")
    expect(bar).to_be_hidden()
    assert page.evaluate(padding) < reserved  # no invisible dock reserves document space
    open_calendar(page)
    expect(page.locator("#calendar-view")).to_be_visible()
    expect(bar).to_be_hidden()
    assert page.evaluate(padding) < reserved


def test_changing_tab_is_a_view_change_and_makes_no_request(live, signed_in):
    _context, page = signed_in()
    meeting_id, *_ = _seed_saved_notes(live.settings.data_dir)
    open_meeting(page, live, meeting_id)
    page.wait_for_load_state("networkidle")
    requests = []
    page.on("request", lambda request: requests.append(request.url))
    for tab in ("transcript", "notes", "transcript"):
        page.locator(f"#meeting-tab-{tab}").click()
        expect_tab(page, tab)
    page.keyboard.press("ArrowLeft")
    expect_tab(page, "notes")
    assert requests == []
