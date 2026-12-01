from __future__ import annotations

import os
import re
from pathlib import Path

import pytest
from playwright.sync_api import expect
from seeding import seed_meeting
from test_browser_history import (
    READING_SEGMENTS,
    READING_SPEAKERS,
    _publish_browser_generation,
    hold_first,
)
from test_browser_history import live as live
from test_browser_history import signed_in as signed_in
from test_browser_notes import _write_test_recording

pytestmark = pytest.mark.browser


def _open_transcript(
    live,
    page,
    tmp_path,
    *,
    title="Transcript layout",
    language="vi",
    segments=READING_SEGMENTS,
    speakers=READING_SPEAKERS,
):
    meeting_id = seed_meeting(
        live.settings.data_dir,
        title,
        "2026-10-14",
        duration_seconds=30,
    )
    _publish_browser_generation(
        live,
        meeting_id,
        segments=segments,
        speakers=speakers,
    )
    _write_test_recording(live.settings.data_dir, meeting_id, tmp_path)
    page.evaluate("language => localStorage.setItem('asr-studio:lang', language)", language)
    page.goto(f"{live.url}/meetings/{meeting_id}#transcript", wait_until="networkidle")
    page.evaluate("document.fonts.ready")
    expect(page.locator("#transcript-generation")).to_be_visible(timeout=10_000)
    expect(page.locator("#transcript-search")).to_be_visible()
    page.wait_for_function(
        "() => document.querySelector('#meeting-audio').readyState >= 1",
        timeout=10_000,
    )
    return meeting_id


def _long_review_segments():
    flagged = {10, 15}
    segments = []
    for index in range(18):
        start = 1 + index * 3
        needs_review = index in flagged
        segments.append(
            {
                "id": f"{index + 1:032x}",
                "start_seconds": start,
                "end_seconds": start + 2,
                "text": f"Long transcript line {index + 1} remains below the fold.",
                "original_speaker_id": None if needs_review else "SPEAKER_00",
                "speaker_id": None if needs_review else "SPEAKER_00",
                "review_reasons": ["unidentified_speaker"] if needs_review else [],
            }
        )
    return segments


def _tall_context_segments():
    return [
        {
            "id": f"{index + 1:032x}",
            "start_seconds": index + 1,
            "end_seconds": index + 1.8,
            "text": f"Transcript passage {index + 1} keeps the page long enough to scroll.",
            "original_speaker_id": "SPEAKER_00",
            "speaker_id": "SPEAKER_00",
            "review_reasons": [],
        }
        for index in range(18)
    ]


def _tall_context_speakers():
    return [
        {
            "speaker_id": f"SPEAKER_{index:02}",
            "display_name": f"Speaker {index:02} with a long catalog name",
            "first_seen_seconds": index + 1,
            "last_seen_seconds": index + 2,
        }
        for index in range(24)
    ]


@pytest.mark.parametrize("scheme", ["light", "dark"])
@pytest.mark.parametrize("width", [1440, 390])
@pytest.mark.parametrize("language", ["vi", "en"])
def test_transcript_layout_and_real_audio_transport(
    live, signed_in, tmp_path, scheme, width, language
):
    _context, page = signed_in(
        color_scheme=scheme,
        viewport={"width": width, "height": 900},
        reduced_motion="reduce",
    )
    meeting_id = _open_transcript(
        live,
        page,
        tmp_path,
        title=f"Transcript {scheme} {width} {language}",
        language=language,
    )

    expect(page.locator("#audio-transport")).to_be_visible()
    expect(page.locator("#audio-play-toggle")).to_be_visible()
    expect(page.locator("#audio-seek")).to_be_visible()
    expect(page.locator("#audio-rate")).to_be_visible()
    expect(page.locator("#audio-volume")).to_be_visible()
    expect(page.locator("#transcript-review-only")).to_be_visible()
    expect(page.locator("#transcript-review-prev")).to_be_visible()
    expect(page.locator("#transcript-review-next")).to_be_visible()
    accessible_names = {
        "#transcript-review-prev": "Đoạn cần kiểm tra trước"
        if language == "vi"
        else "Previous segment needing review",
        "#transcript-review-next": "Đoạn cần kiểm tra tiếp"
        if language == "vi"
        else "Next segment needing review",
    }
    for selector, name in accessible_names.items():
        control = page.locator(selector)
        expect(control).to_have_accessible_name(name)
        expect(control).to_have_attribute("title", name)
        expect(control.locator("svg")).to_have_attribute("aria-hidden", "true")
        compact = control.evaluate(
            """button => {
              const icon = button.querySelector('svg').getBoundingClientRect();
              const label = document.createRange();
              label.selectNodeContents(button.querySelector('span'));
              return {width: icon.width, height: icon.height,
                labelLines: label.getClientRects().length};
            }"""
        )
        assert 0 < compact["width"] <= 24, compact
        assert 0 < compact["height"] <= 24, compact
        assert compact["labelLines"] == 1, compact

    ownership = page.evaluate(
        """() => ({
          audioMeetingId: document.querySelector('#meeting-audio').dataset.meetingId,
          audioKey: document.querySelector('#meeting-audio').dataset.audioKey,
          generationId: document.querySelector(
            '#transcript-segments [data-generation-id]'
          )?.dataset.generationId,
          renderKey: document.querySelector('#transcript-generation').dataset.renderKey,
        })"""
    )
    assert ownership["audioMeetingId"] == meeting_id, ownership
    assert ownership["audioKey"].startswith(f"{meeting_id}:"), ownership
    assert ownership["generationId"], ownership
    assert ownership["renderKey"].startswith(f"{ownership['generationId']}:")

    geometry = page.evaluate(
        """() => {
          const box = selector => {
            const rect = document.querySelector(selector).getBoundingClientRect();
            return {x: rect.x, y: rect.y, width: rect.width, height: rect.height,
              right: rect.right, bottom: rect.bottom};
          };
          const panel = document.querySelector('#transcription-panel');
          const player = document.querySelector('#meeting-panel-transcript .player-bar');
          const audio = document.querySelector('#meeting-audio');
          return {
            reading: box('.transcript-reading-column'),
            context: box('#transcript-context'),
            player: box('#meeting-panel-transcript .player-bar'),
            playerPosition: getComputedStyle(player).position,
            panelBackground: getComputedStyle(panel).backgroundColor,
            panelBorder: getComputedStyle(panel).borderTopStyle,
            overflow: document.documentElement.scrollWidth - document.documentElement.clientWidth,
            autoplay: audio.autoplay,
            paused: audio.paused,
          };
        }"""
    )
    assert geometry["overflow"] <= 0, geometry
    assert geometry["playerPosition"] == "fixed", geometry
    assert geometry["panelBackground"] in {"rgba(0, 0, 0, 0)", "transparent"}, geometry
    assert geometry["panelBorder"] == "none", geometry
    assert geometry["autoplay"] is False and geometry["paused"] is True, geometry
    assert geometry["player"]["bottom"] <= page.viewport_size["height"] + 1, geometry
    if width >= 1100:
        toolbar = page.evaluate(
            """() => {
              const box = selector => {
                const rect = document.querySelector(selector).getBoundingClientRect();
                return {top: rect.top, bottom: rect.bottom, left: rect.left, right: rect.right};
              };
              const controls = [
                box('#transcript-search'),
                box('#transcript-filters .transcript-review-filter'),
              ];
              return {
                controls,
                topDelta: Math.max(...controls.map(item => item.top))
                  - Math.min(...controls.map(item => item.top)),
                rowBottom: Math.max(...controls.map(item => item.bottom)),
                status: box('#transcript-filter-status'),
                overflow: document.documentElement.scrollWidth - innerWidth,
              };
            }"""
        )
        # Search and the review segments share the top row; the wrapping navigation follows.
        assert toolbar["topDelta"] <= 8, toolbar
        assert toolbar["status"]["top"] >= toolbar["rowBottom"] - 1, toolbar
        assert toolbar["overflow"] <= 0, toolbar
        expect(page.locator("#transcript-filter-status")).to_contain_text("3/3")

        # A real query reveals the clear action; it remains reachable and inside the reading
        # toolbar rather than being clipped by the one-row default navigation treatment.
        page.locator("#transcript-search").fill("Costs look high")
        clear = page.locator("#transcript-clear-filters")
        expect(clear).to_be_visible()
        assert clear.evaluate(
            """element => {
              const box = element.getBoundingClientRect();
              const column = document.querySelector('#transcript-filters')
                .getBoundingClientRect();
              return box.left >= column.left && box.right <= column.right
                && box.top >= 0 && box.bottom <= innerHeight;
            }"""
        )
        page.locator("#transcript-clear-filters").click()
        assert geometry["context"]["x"] >= geometry["reading"]["right"] - 1, geometry
        assert geometry["reading"]["width"] / geometry["context"]["width"] >= 1.6, geometry
        expect(page.locator("#context-mode-detail")).to_have_attribute("aria-pressed", "true")
    else:
        assert geometry["context"]["width"] <= width, geometry
        page.locator("#context-mode-speakers").click()
        expect(page.locator("#speaker-catalog-title")).to_be_visible()
        assert page.evaluate("() => document.documentElement.scrollWidth <= innerWidth")

    audio = page.locator("#meeting-audio")
    play_icon = page.locator(".audio-play-icon")
    pause_icon = page.locator(".audio-pause-icon")
    expect(play_icon).to_be_visible()
    expect(pause_icon).to_be_hidden()
    duration = audio.evaluate("element => element.duration")
    assert duration > 0, duration

    page.locator("#audio-play-toggle").click()
    page.wait_for_function("() => !document.querySelector('#meeting-audio').paused")
    expect(play_icon).to_be_hidden()
    expect(pause_icon).to_be_visible()
    expect(page.locator("#audio-play-toggle")).to_have_attribute("aria-pressed", "true")
    page.locator("#audio-play-toggle").click()
    page.wait_for_function("() => document.querySelector('#meeting-audio').paused")
    expect(play_icon).to_be_visible()
    expect(pause_icon).to_be_hidden()
    expect(page.locator("#audio-play-toggle")).to_have_attribute("aria-pressed", "false")

    page.locator("#audio-seek").evaluate(
        """(element) => {
          element.value = '2';
          element.dispatchEvent(new Event('input', {bubbles: true}));
        }"""
    )
    page.wait_for_function("() => document.querySelector('#meeting-audio').currentTime >= 1.8")
    page.locator("#audio-rate").select_option("1.5")
    page.locator("#audio-volume").evaluate(
        """(element) => {
          element.value = '0.35';
          element.dispatchEvent(new Event('input', {bubbles: true}));
        }"""
    )
    assert audio.evaluate("element => element.playbackRate") == 1.5
    assert abs(audio.evaluate("element => element.volume") - 0.35) < 0.02
    assert audio.evaluate("element => element.dataset.meetingId") == meeting_id
    assert audio.evaluate("element => element.dataset.audioKey").startswith(f"{meeting_id}:")
    screenshot_dir = os.environ.get("ASR_TRANSCRIPT_SCREENSHOT_DIR")
    if screenshot_dir:
        destination = Path(screenshot_dir)
        destination.mkdir(parents=True, exist_ok=True)
        page.screenshot(
            path=str(destination / f"transcript-{language}-{scheme}-{width}.png"),
            full_page=False,
        )


def _place_context_at_sticky_edge(page):
    # Set up a mid-page scroll, not the document end where sticky elements are
    # constrained by their parent's lower edge. Leave native Tab behavior intact.
    page.evaluate(
        """async () => {
          const context = document.querySelector('#transcript-context');
          const top = parseFloat(getComputedStyle(context).top);
          window.scrollTo({
            top: scrollY + context.getBoundingClientRect().top - top,
            behavior: 'instant',
          });
          context.scrollTop = 0;
          context.querySelector('#context-mode-detail').focus({preventScroll: true});
          await new Promise(requestAnimationFrame);
          await new Promise(requestAnimationFrame);
        }"""
    )


def _tab_to_context_control(page, selector):
    for _ in range(100):
        if page.locator(selector).evaluate("el => el === document.activeElement"):
            return
        page.keyboard.press("Tab")
    raise AssertionError(f"Tab did not reach {selector}")


def _assert_context_and_focused_control_clear_of_dock(page):
    page.wait_for_function(
        """() => {
          const context = document.querySelector('#transcript-context').getBoundingClientRect();
          const dock = document.querySelector('.player-bar').getBoundingClientRect();
          return context.top >= 0 && context.bottom <= dock.top - 11;
        }""",
        timeout=3_000,
    )
    geometry = page.evaluate(
        """() => {
          const context = document.querySelector('#transcript-context');
          const player = document.querySelector('#meeting-panel-transcript .player-bar');
          const active = document.activeElement;
          const contextBox = context.getBoundingClientRect();
          const playerBox = player.getBoundingClientRect();
          const activeBox = active.getBoundingClientRect();
          const style = getComputedStyle(active);
          const focusReach = Math.max(0, (parseFloat(style.outlineWidth) || 0)
            + (parseFloat(style.outlineOffset) || 0));
          const hit = document.elementFromPoint(
            activeBox.left + activeBox.width / 2,
            activeBox.top + activeBox.height / 2,
          );
          return {
            contextTop: contextBox.top, contextBottom: contextBox.bottom,
            maxHeight: getComputedStyle(context).maxHeight,
            viewportHeight: innerHeight,
            visualViewportHeight: window.visualViewport?.height,
            contextScrollHeight: context.scrollHeight,
            contextClientHeight: context.clientHeight,
            contextScrollTop: context.scrollTop,
            dockTop: playerBox.top,
            activeTop: activeBox.top, activeBottom: activeBox.bottom,
            focusBottom: activeBox.bottom + focusReach,
            inContext: context.contains(active),
            hit: hit === active || active.contains(hit),
          };
        }"""
    )
    assert geometry["contextTop"] >= 0, geometry
    assert geometry["contextBottom"] <= geometry["dockTop"] - 12 + 1, geometry
    assert geometry["contextScrollHeight"] > geometry["contextClientHeight"], geometry
    assert geometry["inContext"] and geometry["hit"], geometry
    assert geometry["activeTop"] >= geometry["contextTop"] - 1, geometry
    assert geometry["activeBottom"] <= geometry["contextBottom"] + 1, geometry
    assert geometry["focusBottom"] <= geometry["dockTop"] - 12 + 1, geometry
    return geometry


@pytest.mark.parametrize(
    ("height", "native_open"),
    [(900, False), (540, False), (540, True)],
    ids=["desktop-normal", "desktop-short", "desktop-short-native-details"],
)
def test_desktop_context_keyboard_controls_clear_of_actual_audio_dock(
    live, signed_in, tmp_path, height, native_open
):
    _context, page = signed_in(viewport={"width": 1440, "height": height}, reduced_motion="reduce")
    _open_transcript(
        live,
        page,
        tmp_path,
        title=f"Tall context {height} {native_open}",
        segments=_tall_context_segments(),
        speakers=_tall_context_speakers(),
    )
    expect(page.locator("#speaker-catalog-list > li")).to_have_count(24)
    if native_open:
        page.locator("#audio-native-options > summary").focus()
        page.keyboard.press("Enter")
        expect(page.locator("#meeting-audio")).to_be_visible()
    else:
        expect(page.locator("#meeting-audio")).to_be_hidden()

    page.locator("#context-mode-speakers").click()
    _place_context_at_sticky_edge(page)
    _assert_context_and_focused_control_clear_of_dock(page)
    # Travel through the real native tab order to the controls below a long
    # catalog. Do not invoke any private focus/scroll production helper.
    _tab_to_context_control(page, "#speaker-add-name")
    _assert_context_and_focused_control_clear_of_dock(page)
    page.keyboard.press("Tab")
    expect(page.locator('#speaker-add-form button[type="submit"]')).to_be_focused()
    assert _assert_context_and_focused_control_clear_of_dock(page)["contextScrollTop"] > 0

    # Merge controls are even farther down the same scroller. Opening the real
    # disclosure and selecting both speakers enables Preview without sending it.
    page.keyboard.press("Tab")
    expect(page.locator("#speaker-merge > summary")).to_be_focused()
    page.keyboard.press("Enter")
    page.keyboard.press("Tab")
    expect(page.locator("#speaker-merge-source")).to_be_focused()
    page.locator("#speaker-merge-source").select_option("SPEAKER_00")
    page.keyboard.press("Tab")
    expect(page.locator("#speaker-merge-target")).to_be_focused()
    page.locator("#speaker-merge-target").select_option("SPEAKER_01")
    page.keyboard.press("Tab")
    expect(page.locator("#speaker-merge-preview")).to_be_focused()
    _assert_context_and_focused_control_clear_of_dock(page)

    for width in (1440, 1280):
        page.set_viewport_size({"width": width, "height": height - 60})
        _place_context_at_sticky_edge(page)
        _tab_to_context_control(page, "#speaker-merge-preview")
        _assert_context_and_focused_control_clear_of_dock(page)


@pytest.mark.parametrize("height", [900, 540])
@pytest.mark.parametrize("native_open", [False, True])
def test_desktop_context_natural_tab_entry_stays_above_dock(
    live, signed_in, tmp_path, height, native_open
):
    _context, page = signed_in(viewport={"width": 1440, "height": height}, reduced_motion="reduce")
    _open_transcript(
        live,
        page,
        tmp_path,
        title="Natural context entry",
        segments=_tall_context_segments(),
        speakers=_tall_context_speakers(),
    )
    if native_open:
        page.locator("#audio-native-options > summary").focus()
        page.keyboard.press("Enter")
        expect(page.locator("#meeting-audio")).to_be_visible()
    page.evaluate(
        "async () => { await new Promise(requestAnimationFrame); "
        "await new Promise(requestAnimationFrame); }"
    )
    # No explicit page scroll or sticky-position setup: enter the real context
    # where the browser puts it, then check every native Tab stop in the catalog.
    page.locator("#context-mode-speakers").click()
    page.locator("#context-mode-detail").focus()
    for _ in range(100):
        geometry = page.evaluate(
            """() => {
              const active = document.activeElement;
              const context = document.querySelector('#transcript-context');
              if (!context.contains(active)) return {inside: false};
              const box = active.getBoundingClientRect();
              const dock = document.querySelector('.player-bar').getBoundingClientRect();
              const style = getComputedStyle(active);
              const ring = Math.max(0, (parseFloat(style.outlineWidth) || 0)
                + (parseFloat(style.outlineOffset) || 0));
              const hit = document.elementFromPoint(
                box.left + box.width / 2, box.top + box.height / 2,
              );
              return {
                inside: true, id: active.id, top: box.top, bottom: box.bottom,
                focusBottom: box.bottom + ring, dockTop: dock.top,
                hit: hit === active || active.contains(hit),
              };
            }"""
        )
        assert geometry["inside"], geometry
        assert geometry["top"] >= 0, geometry
        assert geometry["focusBottom"] <= geometry["dockTop"] - 1, geometry
        assert geometry["hit"], geometry
        if geometry["id"] == "speaker-add-name":
            break
        page.keyboard.press("Tab")
    else:
        raise AssertionError("Tab did not reach the final speaker-catalog field")


@pytest.mark.parametrize(
    ("language", "width"),
    [("vi", 390), ("en", 390), ("vi", 360), ("en", 320)],
    ids=["vi-phone", "en-phone", "vi-narrow", "en-minimum"],
)
def test_phone_transcript_rows_keep_controls_above_full_width_text(
    live, signed_in, tmp_path, language, width
):
    _context, page = signed_in(
        viewport={"width": width, "height": 844},
        reduced_motion="reduce",
    )
    _open_transcript(
        live,
        page,
        tmp_path,
        title=f"Phone transcript {language} {width}",
        language=language,
    )
    row = page.locator(".transcript-segment").first
    geometry = row.evaluate(
        """row => {
          const rect = element => {
            const box = element.getBoundingClientRect();
            return {
              left: box.left, right: box.right, top: box.top, bottom: box.bottom,
              width: box.width, height: box.height,
            };
          };
          const timestamp = rect(row.querySelector(':scope > .segment-timestamp'));
          const head = rect(row.querySelector(':scope > .segment-head .segment-speaker'));
          const speaker = rect(row.querySelector(':scope > .segment-head .segment-speaker'));
          const edit = rect(row.querySelector(':scope > .segment-head .segment-edit-button'));
          const reviewGroup = row.querySelector(':scope > .segment-review-group');
          const review = rect(reviewGroup.querySelector('.segment-review-control'));
          const checkbox = rect(reviewGroup.querySelector('input[data-segment-review]'));
          const selectButton = row.querySelector(
            ':scope > .segment-head .segment-select-button');
          const select = selectButton && selectButton.getClientRects().length
            ? rect(selectButton) : null;
          const topControls = [timestamp, head, edit, review, select].filter(Boolean);
          const text = rect(row.querySelector(':scope > .segment-text'));
          const overlaps = (left, right) => left.left < right.right - 0.5
            && right.left < left.right - 0.5
            && left.top < right.bottom - 0.5
            && right.top < left.bottom - 0.5;
          return {
            row: rect(row),
            text,
            timestamp,
            head,
            speaker,
            edit,
            review,
            checkbox,
            select,
            topControls,
            overlap: topControls.some((left, index) =>
              topControls.slice(index + 1).some(right => overlaps(left, right))),
            overflow: document.documentElement.scrollWidth - innerWidth,
          };
        }"""
    )
    assert geometry["overflow"] <= 0, geometry
    assert not geometry["overlap"], geometry
    for name in ("timestamp", "head", "speaker", "edit", "review", "checkbox"):
        control = geometry[name]
        assert control["width"] > 0 and control["height"] > 0, geometry
        assert control["left"] >= geometry["row"]["left"] - 1, geometry
        assert control["right"] <= geometry["row"]["right"] + 1, geometry
    assert geometry["text"]["left"] >= geometry["row"]["left"] + 1, geometry
    assert geometry["text"]["right"] <= geometry["row"]["right"] - 1, geometry
    assert geometry["text"]["width"] >= geometry["row"]["width"] - 28, geometry
    assert geometry["text"]["top"] >= max(item["bottom"] for item in geometry["topControls"]) - 1, (
        geometry
    )


@pytest.mark.parametrize("width", [390, 320], ids=["phone", "minimum"])
def test_phone_review_status_keeps_controls_and_live_actions_reachable(
    live, signed_in, tmp_path, width
):
    _context, page = signed_in(
        viewport={"width": width, "height": 844},
        reduced_motion="reduce",
    )
    _open_transcript(
        live,
        page,
        tmp_path,
        title=f"Phone review status {width}",
    )
    row = page.locator(".transcript-segment").first
    review = row.locator("input[data-segment-review]")
    expect(review).to_be_enabled()
    status = row.locator("[data-review-status]")
    expect(status).to_have_attribute("role", "status")
    expect(review).to_have_attribute("aria-describedby", status.get_attribute("id"))

    def assert_review_geometry():
        geometry = row.evaluate(
            """row => {
              const rect = element => {
                const box = element.getBoundingClientRect();
                return {
                  left: box.left, right: box.right, top: box.top, bottom: box.bottom,
                  width: box.width, height: box.height,
                };
              };
              const visible = element => element && !element.hidden
                && element.getClientRects().length ? rect(element) : null;
              const timestamp = rect(row.querySelector(':scope > .segment-timestamp'));
              const head = rect(row.querySelector(':scope > .segment-head .segment-speaker'));
              const speaker = rect(row.querySelector(':scope > .segment-head .segment-speaker'));
              const edit = rect(row.querySelector(':scope > .segment-head .segment-edit-button'));
              const reviewGroup = row.querySelector(':scope > .segment-review-group');
              const review = rect(reviewGroup.querySelector('.segment-review-control'));
              const checkbox = rect(reviewGroup.querySelector('input[data-segment-review]'));
              const status = rect(reviewGroup.querySelector('[data-review-status]'));
              const reload = visible(reviewGroup.querySelector('[data-review-reload]'));
              const text = rect(row.querySelector(':scope > .segment-text'));
              const overlaps = (left, right) => left.left < right.right - 0.5
                && right.left < left.right - 0.5
                && left.top < right.bottom - 0.5
                && right.top < left.bottom - 0.5;
              const selectButton = row.querySelector(
                ':scope > .segment-head .segment-select-button');
              const select = selectButton && selectButton.getClientRects().length
                ? rect(selectButton) : null;
              const metadata = [timestamp, head, edit, review, select].filter(Boolean);
              const actions = [status, reload].filter(Boolean);
              return {
                row: rect(row), timestamp, head, speaker, edit, review, checkbox, select,
                status, reload, text,
                metadataOverlap: metadata.some((left, index) =>
                  metadata.slice(index + 1).some(right => overlaps(left, right))),
                actionsOverlap: actions.some((left, index) =>
                  actions.slice(index + 1).some(right => overlaps(left, right))),
                overflow: document.documentElement.scrollWidth - innerWidth,
              };
            }"""
        )
        assert geometry["overflow"] <= 0, geometry
        assert not geometry["metadataOverlap"] and not geometry["actionsOverlap"], geometry
        for name in ("timestamp", "head", "speaker", "edit", "review", "checkbox", "status"):
            control = geometry[name]
            assert control["width"] > 0 and control["height"] > 0, geometry
            assert control["left"] >= geometry["row"]["left"] - 1, geometry
            assert control["right"] <= geometry["row"]["right"] + 1, geometry
        if geometry["reload"]:
            assert geometry["reload"]["width"] > 0, geometry
            assert geometry["reload"]["left"] >= geometry["row"]["left"] - 1, geometry
            assert geometry["reload"]["right"] <= geometry["row"]["right"] + 1, geometry
        assert geometry["text"]["width"] >= geometry["row"]["width"] - 28, geometry
        assert (
            geometry["text"]["top"]
            >= max(
                geometry["timestamp"]["bottom"],
                geometry["head"]["bottom"],
                geometry["review"]["bottom"],
                geometry["edit"]["bottom"],
                geometry["checkbox"]["bottom"],
                geometry["select"]["bottom"] if geometry["select"] else geometry["edit"]["bottom"],
                geometry["status"]["bottom"],
                geometry["reload"]["bottom"]
                if geometry["reload"]
                else geometry["status"]["bottom"],
            )
            - 1
        ), geometry
        return geometry

    held = hold_first(page, r"/segments/review$", "PATCH")
    review.click()
    for _ in range(100):
        if held:
            break
        page.wait_for_timeout(25)
    assert held, "review PATCH was not held"
    expect(status).to_contain_text("Đang lưu")
    expect(review).to_be_focused()
    pending = assert_review_geometry()
    assert pending["reload"] is None, pending

    history_pattern = re.compile(r"/edit-history(?:\?.*)?$")

    def fail_history(route):
        route.fulfill(status=503)

    page.route(history_pattern, fail_history)
    held[0].fulfill(
        status=409,
        json={"detail": {"code": "segment_review_changed", "message": "Changed"}},
    )
    expect(status).to_contain_text("Chưa xác minh")
    expect(review).to_be_focused()
    reload = row.locator("[data-review-reload]")
    expect(reload).to_be_visible()
    uncertain = assert_review_geometry()
    assert uncertain["reload"] is not None, uncertain
    assert review.evaluate("input => input.indeterminate")

    page.unroute(history_pattern, fail_history)
    reload.click()
    expect(status).to_contain_text("đã tải lại")
    expect(review).to_be_focused()
    expect(reload).to_be_hidden()
    assert not review.evaluate("input => input.indeterminate")
    assert_review_geometry()


def test_transcript_edit_search_and_speaker_controls_remain_usable(live, signed_in, tmp_path):
    _context, page = signed_in(viewport={"width": 1440, "height": 900})
    _open_transcript(live, page, tmp_path, title="Transcript editing")

    first = page.locator(".transcript-segment").first
    original = first.locator(".segment-text").inner_text()
    first.locator(".segment-edit-button").click()
    editor = first.locator(".segment-text-editor")
    expect(editor).to_be_focused()
    editor.fill("Draft that is cancelled")
    editor.press("Escape")
    expect(first.locator(".segment-text")).to_have_text(original)

    page.locator("#transcript-search").fill("Costs look high")
    expect(page.locator(".transcript-segment").nth(0)).to_be_hidden()
    expect(page.locator(".transcript-segment").nth(1)).to_be_visible()
    page.locator("#transcript-clear-filters").click()
    expect(page.locator(".transcript-segment").first).to_be_visible()

    page.locator("#context-mode-speakers").click()
    speaker = page.locator("#speaker-catalog-list > li").first
    speaker.locator(".speaker-chip").click()
    name_input = speaker.locator("input")
    expect(name_input).to_be_focused()
    name_input.fill("Renamed then cancelled")
    name_input.press("Escape")
    expect(speaker.locator(".speaker-chip")).to_be_visible()


@pytest.mark.parametrize(
    ("width", "height"),
    [(1440, 900), (390, 844)],
    ids=["desktop", "phone-footer"],
)
def test_unplayable_recording_keeps_explicit_error_and_reveals_transcript_targets(
    live, signed_in, width, height
):
    _context, page = signed_in(
        viewport={"width": width, "height": height},
        reduced_motion="reduce",
    )
    segments = _long_review_segments()
    meeting_id = seed_meeting(
        live.settings.data_dir,
        "Transcript missing recording",
        "2026-10-14",
        duration_seconds=60,
    )
    _publish_browser_generation(
        live,
        meeting_id,
        segments=segments,
        speakers=READING_SPEAKERS,
    )

    def fail_recording(route):
        response = route.fetch()
        payload = response.json()
        payload["recording"] = {
            **payload["recording"],
            "state": "failed",
            "duration_seconds": None,
            "audio_url": None,
            "error": {"code": "media_processing_failed", "message": "private detail"},
        }
        route.fulfill(response=response, json=payload)

    page.route(re.compile(rf"/api/meetings/{meeting_id}/?$"), fail_recording)
    page.goto(f"{live.url}/meetings/{meeting_id}#transcript", wait_until="networkidle")
    expect(page.locator("#transcript-generation")).to_be_visible(timeout=10_000)
    expect(page.locator("#recording-status")).to_be_visible()
    expect(page.locator("#recording-status")).to_contain_text("media_processing_failed")
    expect(page.locator("#recording-status")).not_to_contain_text("private detail")
    expect(page.locator("#audio-transport")).to_be_hidden()
    expect(page.locator("#meeting-panel-transcript .player-bar")).to_be_hidden()
    assert page.locator("#meeting-audio").evaluate(
        """audio => ({
          controls: audio.controls,
          src: audio.currentSrc,
          autoplay: audio.autoplay,
          meetingId: audio.dataset.meetingId,
          audioKey: audio.dataset.audioKey,
        })"""
    ) == {
        "controls": False,
        "src": "",
        "autoplay": False,
        "meetingId": meeting_id,
        "audioKey": f"{meeting_id}:unavailable",
    }

    first_review_id = segments[10]["id"]
    second_review_id = segments[15]["id"]
    review_rows = page.locator(".transcript-segment:has(.segment-review-cue)")
    expect(review_rows).to_have_count(2)
    expect(page.locator("#transcript-review-next")).to_be_enabled()

    def assert_row_safe(row):
        geometry = row.evaluate(
            """row => {
              const box = row.getBoundingClientRect();
              const player = document.querySelector('.player-bar');
              const footer = document.querySelector('.sidebar-footer');
              const floors = [innerHeight];
              if (player && player.getClientRects().length) {
                floors.push(player.getBoundingClientRect().top - 12);
              }
              if (footer && getComputedStyle(footer).position === 'fixed'
                  && footer.getClientRects().length) {
                floors.push(footer.getBoundingClientRect().top - 8);
              }
              const ceiling = parseFloat(getComputedStyle(document.documentElement)
                .scrollPaddingTop) || 0;
              const margin = parseFloat(getComputedStyle(row).scrollMarginTop) || 0;
              return {
                top: box.top, bottom: box.bottom,
                ceiling: ceiling + margin, floor: Math.min(...floors),
                playerRects: player?.getClientRects().length || 0,
              };
            }"""
        )
        assert geometry["top"] >= geometry["ceiling"] - 1, geometry
        assert geometry["bottom"] <= geometry["floor"] + 1, geometry
        return geometry

    next_button = page.locator("#transcript-review-next")
    next_button.click()
    first_review = page.locator(f'.transcript-segment[data-segment-id="{first_review_id}"]')
    expect(first_review).to_be_focused()
    assert_row_safe(first_review)

    next_button.click()
    second_review = page.locator(f'.transcript-segment[data-segment-id="{second_review_id}"]')
    expect(second_review).to_be_focused()
    assert_row_safe(second_review)

    page.locator("#transcript-review-prev").click()
    expect(first_review).to_be_focused()
    assert_row_safe(first_review)

    page.locator("#transcript-search").fill("no matching transcript line")
    page.locator("#transcript-clear-filters").click()
    expect(page.locator("#transcript-search")).to_have_value("")
    expect(first_review).to_be_visible()

    page.locator("#transcript-search").fill("no matching citation line")
    found = page.evaluate(
        """async ([segmentId, seconds]) => {
          const { meetingHistory } = await import('/assets/history.js');
          return meetingHistory.markNotesSource(segmentId, seconds);
        }""",
        [second_review_id, segments[15]["start_seconds"]],
    )
    assert found is True
    reveal = page.locator("#transcript-reveal-target")
    expect(reveal).to_be_visible()
    expect(reveal).to_have_attribute("data-segment-id", second_review_id)
    reveal.click()
    expect(second_review).to_be_focused()
    assert_row_safe(second_review)


@pytest.mark.parametrize("width", [320, 700, 800, 1440])
def test_audio_native_controls_and_muted_volume_keep_the_same_recording(
    live, signed_in, tmp_path, width
):
    _context, page = signed_in(viewport={"width": width, "height": 844})
    meeting_id = _open_transcript(live, page, tmp_path)
    audio = page.locator("#meeting-audio")
    key = audio.get_attribute("data-audio-key")
    audio.evaluate(
        "audio => { window.__originalAudio = audio; audio.currentTime = 2; audio.muted = true; }"
    )
    expect(page.locator("#audio-volume")).to_have_value("0")
    page.locator("#audio-volume").evaluate(
        "e => { e.value = '0.4'; e.dispatchEvent(new Event('input', {bubbles:true})); }"
    )
    assert audio.evaluate("audio => !audio.muted && Math.abs(audio.volume - 0.4) < 0.01")
    page.locator("#audio-native-options > summary").click()
    expect(audio).to_be_visible()
    expect(page.locator("#audio-transport")).to_be_hidden()
    assert audio.evaluate(
        "audio => audio === window.__originalAudio && audio.controls && !audio.autoplay"
    )
    assert audio.get_attribute("aria-hidden") is None
    assert audio.get_attribute("data-audio-key") == key
    assert audio.get_attribute("data-meeting-id") == meeting_id
    page.locator("#audio-native-options > summary").click()
    expect(page.locator("#audio-transport")).to_be_visible()
    assert audio.evaluate(
        "audio => audio === window.__originalAudio && audio.currentTime >= 1.9 && audio.paused"
    )
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    for selector in ("#audio-play-toggle", "#audio-seek", "#audio-rate", "#audio-volume"):
        assert page.locator(selector).evaluate(
            """e => {
              const r = e.getBoundingClientRect();
              return r.left >= 0 && r.right <= innerWidth && r.width > 0;
            }"""
        )


def test_late_play_error_cannot_mark_a_different_meeting(live, signed_in, tmp_path):
    _context, page = signed_in(viewport={"width": 1440, "height": 900})
    first = _open_transcript(live, page, tmp_path, title="First recording")
    page.locator("#meeting-audio").evaluate(
        """audio => {
          audio.play = () => new Promise((resolve, reject) => { window.__rejectOldPlay = reject; });
        }"""
    )
    page.locator("#audio-play-toggle").click()
    other = seed_meeting(live.settings.data_dir, "Other meeting", "2026-10-14")
    _write_test_recording(live.settings.data_dir, other, tmp_path)
    page.evaluate(
        """id => {
          history.pushState({}, '', '/meetings/' + id + '#transcript');
          dispatchEvent(new PopStateEvent('popstate'));
        }""",
        other,
    )
    expect(page.locator("#meeting-title")).to_have_text("Other meeting")
    assert page.locator("#meeting-audio").get_attribute("data-meeting-id") == other
    assert first != other
    page.wait_for_function("() => document.querySelector('#meeting-audio').readyState >= 1")
    expect(page.locator("#audio-transport-error")).to_be_hidden()
    page.evaluate(
        "window.__rejectOldPlay(new DOMException('old recording failed', 'NotSupportedError'))"
    )
    expect(page.locator("#audio-transport-error")).to_be_hidden()
    assert page.locator("#meeting-audio").get_attribute("data-audio-key").startswith(other + ":")


@pytest.mark.parametrize("name", ["AbortError", "NotSupportedError"])
def test_current_play_failure_distinguishes_user_abort_from_media_error(
    live, signed_in, tmp_path, name
):
    _context, page = signed_in()
    _open_transcript(live, page, tmp_path)
    page.locator("#meeting-audio").evaluate(
        """(audio, name) => {
          audio.play = () => Promise.reject(new DOMException('test playback failure', name));
        }""",
        name,
    )
    page.locator("#audio-play-toggle").click()
    expect(page.locator("#audio-play-toggle")).to_be_focused()
    error = page.locator("#audio-transport-error")
    if name == "AbortError":
        expect(error).to_be_hidden()
    else:
        expect(error).to_be_visible()
        expect(error).to_have_text("Không phát được bản ghi này.")
    assert page.locator("#meeting-audio").evaluate("audio => audio.paused && !audio.autoplay")


@pytest.mark.parametrize("play_result", ["reject", "resolve"])
@pytest.mark.parametrize("language", ["vi", "en"])
def test_audio_error_is_not_announced_as_playing(live, signed_in, tmp_path, language, play_result):
    _context, page = signed_in(viewport={"width": 1440, "height": 900})
    _open_transcript(live, page, tmp_path, language=language)
    source = page.locator("#meeting-audio").get_attribute("src")
    key = page.locator("#meeting-audio").get_attribute("data-audio-key")
    # Firefox can report a real output failure with paused=false. Reproduce those
    # observed media facts without playing sound or changing the saved recording.
    page.evaluate(
        """outcome => {
          const audio = document.querySelector('#meeting-audio');
          Object.defineProperty(audio, 'paused', {configurable: true, value: false});
          Object.defineProperty(audio, 'error', {configurable: true,
            value: {code: 3, message: 'Fixture audio output unavailable'}});
          window.audioRetryProbe = {play: 0, pause: 0};
          audio.play = () => {
            window.audioRetryProbe.play += 1;
            return outcome === 'reject'
              ? Promise.reject(new Error('Fixture output still unavailable'))
              : Promise.resolve();
          };
          audio.pause = () => { window.audioRetryProbe.pause += 1; };
          audio.dispatchEvent(new Event('error'));
        }"""
    )
    play = page.locator("#audio-play-toggle")
    expect(play).to_have_attribute("aria-pressed", "false")
    expect(play).to_have_accessible_name("Phát bản ghi" if language == "vi" else "Play recording")
    expect(page.locator("#audio-transport-error")).to_have_text(
        "Không phát được bản ghi này." if language == "vi" else "This recording cannot be played."
    )
    play.click()
    expect(play).to_be_focused()
    page.wait_for_function("() => window.audioRetryProbe.play === 1", timeout=5000)
    assert page.evaluate("window.audioRetryProbe") == {"play": 1, "pause": 0}
    expect(page.locator("#audio-transport-error")).to_be_visible()
    page.locator("#audio-native-options > summary").click()
    expect(page.locator("#meeting-audio")).to_be_visible()
    expect(page.locator("#meeting-audio")).to_have_attribute("src", source)
    expect(page.locator("#meeting-audio")).to_have_attribute("data-audio-key", key)
    expect(play).to_have_attribute("aria-pressed", "false")


@pytest.mark.parametrize(("width", "height"), [(1440, 900), (390, 640)])
def test_review_reveal_preserves_focus_start_for_oversized_segment(live, signed_in, width, height):
    _context, page = signed_in(viewport={"width": width, "height": height}, reduced_motion="reduce")
    meeting_id = seed_meeting(
        live.settings.data_dir,
        "Long corrected review target",
        "2026-10-14",
        duration_seconds=60,
    )
    segments = _long_review_segments()
    segments[10]["text"] = "A longer manually corrected paragraph remains readable. " * 80
    _publish_browser_generation(
        live,
        meeting_id,
        segments=segments,
        speakers=READING_SPEAKERS,
    )

    def unavailable(route):
        response = route.fetch()
        payload = response.json()
        payload["recording"]["state"] = "archived"
        route.fulfill(response=response, json=payload)

    page.route(re.compile(rf"/api/meetings/{meeting_id}/?$"), unavailable)
    page.goto(f"{live.url}/meetings/{meeting_id}#transcript", wait_until="networkidle")
    page.evaluate("document.fonts.ready")
    expect(page.locator(".player-bar")).to_be_hidden()
    page.locator("#transcript-review-next").focus()
    page.keyboard.press("Enter")
    row = page.locator(f'.transcript-segment[data-segment-id="{segments[10]["id"]}"]')
    expect(row).to_be_focused()
    geometry = row.evaluate("""row => {
      const box = row.getBoundingClientRect();
      const footer = document.querySelector('.sidebar-footer');
      const fixedFooter = getComputedStyle(footer).position === 'fixed';
      const timestamp = row.querySelector('.segment-timestamp').getBoundingClientRect();
      return {top:box.top,bottom:box.bottom,height:box.height,
        timestampTop:timestamp.top,timestampBottom:timestamp.bottom,
        ceiling:parseFloat(getComputedStyle(document.documentElement).scrollPaddingTop)||0,
        floor:fixedFooter ? footer.getBoundingClientRect().top-8 : innerHeight};
    }""")
    assert geometry["height"] > geometry["floor"] - geometry["ceiling"], geometry
    assert geometry["top"] >= geometry["ceiling"] - 1, geometry
    assert geometry["top"] < geometry["floor"] - 24, geometry
    assert geometry["timestampTop"] >= geometry["ceiling"] - 1, geometry
    assert geometry["timestampBottom"] <= geometry["floor"] + 1, geometry


def test_toolbar_review_segments_and_speaker_filter_narrow_the_rows(live, signed_in, tmp_path):
    _context, page = signed_in(viewport={"width": 1440, "height": 900}, reduced_motion="reduce")
    segments = _tall_context_segments()
    segments[1]["speaker_id"] = segments[1]["original_speaker_id"] = "SPEAKER_01"
    segments[2]["review_reasons"] = ["overlap"]
    _open_transcript(
        live,
        page,
        tmp_path,
        title="Toolbar filters",
        segments=segments,
        speakers=_tall_context_speakers(),
    )
    rows = page.locator(".transcript-segment:not([hidden])")
    expect(page.locator("#transcript-review-all")).to_be_checked()
    expect(rows).to_have_count(18)
    # Radios keep keyboard semantics: focus the group, arrow to the next mode.
    page.locator("#transcript-review-all").focus()
    page.keyboard.press("ArrowRight")
    expect(page.locator("#transcript-review-only")).to_be_checked()
    expect(rows).to_have_count(1)
    page.locator("#transcript-review-reviewed").check()
    expect(rows).to_have_count(0)
    page.locator("#transcript-review-all").check()
    page.locator("#transcript-speaker-filter").select_option("SPEAKER_01")
    expect(rows).to_have_count(1)
    expect(page.locator("#transcript-clear-filters")).to_be_visible()
    page.locator("#transcript-clear-filters").click()
    expect(rows).to_have_count(18)
    expect(page.locator("#transcript-speaker-filter")).to_have_value("")
    expect(page.locator("#transcript-review-all")).to_be_checked()
