"""One readable type scale: rem tokens, a 12px floor and 16px reading prose (#156)."""

from __future__ import annotations

import re
from pathlib import Path

import pytest
from playwright.sync_api import expect
from seeding import seed_meeting
from test_browser_connections import (
    MockProviderApi,
    browser_runtime,  # noqa: F401  (fixture)
    open_account_details,
    open_connection_dialog,
    route_providers_online,
    signed_in_page,
)
from test_browser_history import _publish_browser_generation, save_over_another_clients_edit
from test_browser_history import browser_context as browser_context
from test_browser_history import live as live
from test_browser_history import signed_in as signed_in
from test_browser_notes import _seed_saved_notes
from test_browser_notes_citations import (
    CHIP,
    _write_test_recording,
    open_notes,
    seed_cited_notes,
    seed_long_cited_notes,
)

WEB = Path(__file__).resolve().parents[1] / "src/asr_studio/web"

VISIBLE_TEXT_JS = """() => {
  const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  const sizes = {};
  while (walker.nextNode()) {
    const element = walker.currentNode.parentElement;
    if (!walker.currentNode.textContent.trim() || !element.getClientRects().length) continue;
    const style = getComputedStyle(element);
    if (style.visibility === "hidden") continue;
    const size = parseFloat(style.fontSize);
    (sizes[size] ||= new Set()).add(element.tagName + "." + element.className);
  }
  return Object.fromEntries(Object.entries(sizes).map(([size, set]) => [size, [...set]]));
}"""

SMALL_CONTROLS_JS = """(minimum) =>
  [...document.querySelectorAll(
    "button, summary, select, textarea, [role=tab], "
    + "input:not([type=radio], [type=checkbox], [type=file])"
  )]
    .filter((element) => element.getClientRects().length
      && parseFloat(getComputedStyle(element).fontSize) < minimum)
    .map((element) => element.tagName + "." + element.className)"""

FONT_SIZES_JS = "items => items.map(e => parseFloat(getComputedStyle(e).fontSize))"

# Text that no longer fits its box, in either axis, whether it is clipped or spills.
# A native select is exempt: it truncates a long value and opens the whole option.
CUT_TEXT_JS = """() => [...document.querySelectorAll("body *")]
  .filter((element) => {
    const text = element.value || [...element.childNodes].some(
      (node) => node.nodeType === Node.TEXT_NODE && node.textContent.trim());
    if (!text || !element.getClientRects().length) return false;
    // Assistive-only headings remain in the accessibility tree, not the visible layout.
    if (element.closest(".visually-hidden")) return false;
    const style = getComputedStyle(element);
    if (style.display === "inline" || style.visibility === "hidden") return false;
    // A closed disclosure hides its body, but its direct summary stays visible.
    for (let closed = element.closest("details:not([open])"); closed;
         closed = closed.parentElement?.closest("details:not([open])")) {
      const summary = closed.querySelector(":scope > summary");
      if (!summary || !summary.contains(element)) return false;
    }
    if (element.matches("select")) return false;
    if (style.textOverflow === "ellipsis" || style.clipPath !== "none") return false;
    return element.scrollWidth - element.clientWidth > 1
      || element.scrollHeight - element.clientHeight > 2;
  })
  .map((element) => element.tagName + "." + element.className + " " + element.textContent.trim())"""


# A large-calendar day whose meeting count sits on top of its number.
CROWDED_DAYS_JS = """() => {
  const days = [...document.querySelectorAll("#large-calendar .cal-day.has-meetings")];
  if (!days.length) return ["no seeded day on screen"];
  return days.filter((day) => {
    const number = day.querySelector(".cal-number").getBoundingClientRect();
    const count = day.querySelector(".cal-count").getBoundingClientRect();
    return number.left < count.right && count.left < number.right
      && number.top < count.bottom && count.top < number.bottom;
  }).map((day) => day.dataset.date);
}"""


def open_phone_drawer(page):
    """On a phone the footer launchers live in the off-canvas sidebar drawer."""
    toggle = page.locator("#sidebar-toggle")
    if toggle.is_visible() and toggle.get_attribute("aria-expanded") != "true":
        toggle.click()
        expect(page.locator(".sidebar")).to_be_visible()


_SETTINGS_11PX = re.compile(
    r"\.(stage-policy-row|connection-help|field-help|device-help|diarization-model-help)|^SMALL\."
)


def _screens(live, page, meeting_id):
    """Yield once per screen a person reads, with that screen open."""
    page.goto(f"{live.url}/")
    expect(page.locator(".header-create")).to_be_visible()
    yield "home"
    page.locator(".header-create").click()
    expect(page.locator("dialog[open]")).to_be_visible()
    yield "new meeting dialog"
    page.locator("#close-dialog").click()
    page.locator("#open-calendar:visible, #mini-calendar .cal-day.is-today:visible").first.click()
    expect(page.locator("#large-calendar .cal-day").first).to_be_visible()
    yield "calendar"
    page.goto(f"{live.url}/meetings/{meeting_id}")
    expect(page.locator("#notes-saved-work")).to_be_visible(timeout=10_000)
    yield "notes tab"
    page.locator("#meeting-tab-transcript").click()
    expect(page.locator(".segment-text").first).to_be_visible()
    yield "transcript tab"
    page.locator("#settings-open").click()  # the gear sits in the top bar on phones
    expect(page.locator("dialog[open]")).to_be_visible()
    yield "connections dialog"
    settings_sections = (
        ("ASR Model", "Giao diện", "Giới thiệu")
        if page.locator("html").get_attribute("lang") == "vi"
        else ("ASR Model", "Theme", "About")
    )
    for section in settings_sections:
        page.get_by_role("tab", name=section).click()
        expect(page.get_by_role("heading", name=section, level=3)).to_be_visible()
        yield f"settings {section}"


def test_stylesheets_take_every_font_size_from_the_rem_scale():
    declared = {
        sheet.name: re.findall(r"font-size:\s*([^;]+);", sheet.read_text())
        for sheet in WEB.glob("*.css")
    }
    assert sum(map(len, declared.values())) > 100
    assert {name: [v for v in values if "px" in v] for name, values in declared.items()} == {
        name: [] for name in declared
    }

    tokens = dict(
        re.findall(r"--(text-[a-z-]+):\s*([\d.]+)rem;", (WEB / "design-system.css").read_text())
    )
    assert min(map(float, tokens.values())) == 0.75
    used = {
        name
        for values in declared.values()
        for v in values
        for name in re.findall(r"--(text-[a-z-]+)", v)
    }
    assert used == set(tokens)


@pytest.mark.browser
@pytest.mark.parametrize("width", [1440, 390])
def test_every_screen_keeps_the_type_floor(live, signed_in, width):
    context, page = signed_in(viewport={"width": width, "height": 900})
    meeting_id, *_ = _seed_saved_notes(live.settings.data_dir)
    for screen in _screens(live, page, meeting_id):
        sizes = page.evaluate(VISIBLE_TEXT_JS)
        if screen.startswith(("connections dialog", "settings")):
            # Settings reproduces the prototype's type roles (user decision): 12px controls
            # and body, an 11px mono kicker and 10px uppercase mono nav group titles.
            # Those two roles are the only text below 12px; nothing else may be.
            # The prototype's row descriptions and help text are 11px too (measured live).
            allowed = {"SPAN.settings-nav-group": 10.0, "P.settings-kicker": 11.0}
            below = {
                size: [
                    e
                    for e in elements
                    if allowed.get(e) != float(size)
                    and not (float(size) == 11.0 and _SETTINGS_11PX.search(e))
                ]
                for size, elements in sizes.items()
                if float(size) < 12
            }
            assert {size: e for size, e in below.items() if e} == {}, screen
            assert page.evaluate(SMALL_CONTROLS_JS, 12) == [], screen
            continue
        assert {s: e for s, e in sizes.items() if float(s) < 12} == {}, screen
        assert page.evaluate(SMALL_CONTROLS_JS, 14) == [], screen

    context.clear_cookies()
    page.goto(f"{live.url}/")
    expect(page.locator(".access-header")).to_be_visible()
    sizes = page.evaluate(VISIBLE_TEXT_JS)
    assert {s: e for s, e in sizes.items() if float(s) < 12} == {}, "access"
    assert page.evaluate(SMALL_CONTROLS_JS, 14) == [], "access"


@pytest.mark.browser
def test_reading_prose_is_16px_and_the_markdown_editor_15px(live, signed_in):
    _context, page = signed_in(viewport={"width": 1440, "height": 900})
    meeting_id, *_ = _seed_saved_notes(live.settings.data_dir)
    page.goto(f"{live.url}/meetings/{meeting_id}")
    size = "element => parseFloat(getComputedStyle(element).fontSize)"
    prose = page.locator("#notes-preview").locator("p, li")
    expect(prose.first).to_be_visible(timeout=10_000)
    assert min(prose.evaluate_all(f"items => items.map({size})")) >= 16
    page.locator("#notes-mode-write").click()
    assert page.locator("#notes-markdown").evaluate(size) >= 15
    page.locator("#meeting-tab-transcript").click()
    assert page.locator(".segment-text").first.evaluate(size) >= 16


@pytest.mark.browser
def test_settings_uses_the_intentional_type_roles(live, signed_in):
    _context, page = signed_in(viewport={"width": 1280, "height": 900})
    page.goto(f"{live.url}/")
    page.get_by_role("button", name="Cài đặt").click()
    page.get_by_role("tab", name="OpenAI").click()
    page.get_by_role("tab", name="Thiết bị").click()
    page.locator("#extension-device-code-button").click()
    expect(page.locator("#extension-device-code-output")).to_be_visible()
    typography = page.evaluate(
        """() => {
          const style = selector => {
            const element = document.querySelector(selector);
            if (!element) return {missing: selector};
            const value = getComputedStyle(element);
            return {
              family: value.fontFamily,
              size: value.fontSize,
              weight: value.fontWeight,
              color: value.color,
              spacing: value.letterSpacing,
            };
          };
          return {
            title: style("#connections-title"),
            group: style("#settings-panel-devices > h3"),
            openaiPage: {
              kicker: style("#settings-page-openai .settings-kicker"),
              title: style("#settings-page-openai .settings-page-header h3"),
              lede: style("#settings-page-openai .settings-page-header .connections-intro"),
            },
            antigravityTitle: style("#settings-page-antigravity .settings-page-header h3"),
            navItem: style("#settings-tab-devices"),
            navGroup: style(".settings-nav-group"),
            navAlign: (() => {
              const textLeft = element => {
                const walker = document.createTreeWalker(element, NodeFilter.SHOW_TEXT);
                let node;
                while ((node = walker.nextNode()) && !node.textContent.trim());
                const range = document.createRange();
                range.selectNodeContents(node);
                return Math.round(range.getBoundingClientRect().left);
              };
              const tabs = [...document.querySelectorAll(".settings-tab")];
              return {
                groups: [...document.querySelectorAll(".settings-nav-group")].map(textLeft),
                groupSvgs: document.querySelectorAll(".settings-nav-group svg").length,
                icons: tabs.map(tab => Math.round(
                  tab.querySelector(":scope > svg").getBoundingClientRect().left)),
                tabSvgs: tabs.map(tab => [
                  tab.querySelectorAll("svg").length,
                  tab.firstElementChild.matches("svg[aria-hidden='true']"),
                ]),
                gaps: tabs.map(tab => {
                  const icon = tab.querySelector(":scope > svg").getBoundingClientRect();
                  const range = document.createRange();
                  range.selectNodeContents(
                    [...tab.childNodes].find(n => n.nodeType === 3 && n.data.trim()));
                  const text = range.getBoundingClientRect();
                  const centred = Math.abs(
                    (text.top + text.bottom) / 2 - (icon.top + icon.bottom) / 2) < 2;
                  return [
                    Math.round(text.left - icon.right),
                    centred || tab.querySelector(".settings-tab-state") !== null,
                  ];
                }),
              };
            })(),
            button: style("#extension-device-code-button"),
            buttonHeight: document.querySelector("#extension-device-code-button").offsetHeight,
            section: style("#connection-section-title"),
            subsection: style("#connection-verification-title"),
            label: style("label[for='connection-model']"),
            fieldLabels: {
              openai: style("label[for='connection-model']"),
              processing: style("label[for='automatic-preferences-asr-language']"),
              asr: style("label[for='asr-default-select']"),
              deviceExpiry: style("label[for='extension-device-lifetime']"),
              pairingCode: style("#extension-device-code-output label"),
              archive: style("#extension-device-show-revoked + span"),
              theme: style("#settings-panel-theme legend"),
            },
            intro: style("#settings-provider-overview > .connections-intro"),
            badge: style("#connection-state-badge"),
            weights: [...document.querySelectorAll("#connections-dialog *")]
              .map(element => getComputedStyle(element).fontWeight),
            headings: [...document.querySelectorAll(
              "#connections-dialog h3, #connections-dialog h4, "
              + "#connections-dialog h5, #connections-dialog h6"
            )]
              .map(element => getComputedStyle(element).letterSpacing),
          };
        }"""
    )
    # The modal title stays 24px; the panels inside use the prototype's page-header roles.
    assert "Newsreader" in typography["title"]["family"]
    assert typography["title"]["size"] == "24px"
    assert typography["title"]["weight"] == "500"
    assert float(typography["title"]["spacing"].removesuffix("px")) >= -0.36
    for page_title in (typography["group"], typography["openaiPage"]["title"]):
        assert "Newsreader" in page_title["family"]
        assert page_title["size"] == "38px"  # clamp(29px, 3vw, 38px) at this width
        assert page_title["weight"] == "500"
        assert round(float(page_title["spacing"].removesuffix("px")) / 38, 3) == -0.027
    assert typography["antigravityTitle"]["size"] == "38px"
    assert "IBM Plex Mono" in typography["openaiPage"]["kicker"]["family"]
    assert typography["openaiPage"]["kicker"]["size"] == "11px"
    assert typography["openaiPage"]["lede"]["size"] == "13px"
    assert typography["navItem"]["size"] == "12px"
    assert "IBM Plex Mono" in typography["navGroup"]["family"]
    assert typography["navGroup"]["size"] == "10px"  # the one 10px role: uppercase mono nav groups
    # Group titles are plain text; each item's one leading icon starts at the title text.
    align = typography["navAlign"]
    assert align["groupSvgs"] == 0
    assert len(align["tabSvgs"]) == 11 and all(pair == [1, True] for pair in align["tabSvgs"])
    assert set(align["icons"]) == set(align["groups"]) and len(set(align["groups"])) == 1, align
    assert all(gap == [10, True] for gap in align["gaps"]), align["gaps"]
    assert typography["button"]["size"] == "12px"
    assert typography["button"]["weight"] == "600"
    assert typography["buttonHeight"] == 36
    assert "Inter Variable" in typography["section"]["family"]
    assert typography["section"]["size"] == "14px"
    assert typography["section"]["weight"] == "700"
    assert typography["subsection"]["size"] == "14px"
    assert typography["subsection"]["weight"] == "700"
    for role in ("section", "subsection"):
        assert typography[role]["spacing"] in {"normal", "0px"}, role
    assert typography["label"]["weight"] == "600"
    reference = typography["fieldLabels"]["openai"]
    assert reference["size"] == "12px"
    assert reference["weight"] == "600"
    for role, label in typography["fieldLabels"].items():
        assert label["size"] == reference["size"], role
        assert label["weight"] == reference["weight"], role
        assert label["color"] == reference["color"], role
    assert typography["intro"]["size"] == "13px"
    assert "Inter Variable" in typography["badge"]["family"]
    assert typography["badge"]["weight"] == "600"
    assert set(typography["weights"]) <= {"400", "500", "600", "700"}
    # Page titles carry the prototype's -0.027em; card headings stay untracked.
    assert {spacing for spacing in typography["headings"] if spacing not in {"normal", "0px"}} <= {
        "-1.026px"
    }


@pytest.mark.browser
def test_the_conflict_reload_button_is_a_control_size(live, browser_context):
    """State-only: it exists only after a save meets another client's edit (a real 409)."""
    context, page = browser_context
    save_over_another_clients_edit(context, live, page, "My draft, typed before the other save.")
    reload_button = page.locator("[data-reload-latest]")
    expect(reload_button).to_be_visible()
    assert reload_button.evaluate("e => parseFloat(getComputedStyle(e).fontSize)") >= 14


@pytest.mark.browser
def test_the_conflict_panel_values_are_reading_size_and_chi_tiet_is_a_control_size(
    live, browser_context
):
    """State-only: the draft and the other client's value exist after a real 409."""
    context, page = browser_context
    save_over_another_clients_edit(context, live, page, "My draft, typed before the other save.")
    disclosure = page.locator("details.segment-details summary:visible")
    assert disclosure.count() > 0
    assert min(disclosure.evaluate_all(FONT_SIZES_JS)) >= 14

    # Reopened after the 409, the row reviews the draft against the latest saved text.
    first = page.locator(".transcript-segment").nth(0)
    first.locator(".segment-text-editor").press("Escape")
    first.locator(".segment-edit-button").click()
    values = first.locator(".transcript-draft-review p:visible")
    expect(values).to_have_count(2)
    assert min(values.evaluate_all(FONT_SIZES_JS)) >= 16


@pytest.mark.browser
@pytest.mark.parametrize("width", [1280, 390, 360])
def test_citation_chips_including_range_chips_are_a_control_size(live, signed_in, tmp_path, width):
    _context, page = signed_in(viewport={"width": width, "height": 900})
    meeting_id, *_ = seed_cited_notes(live.settings.data_dir, segment_starts=[1.0, 2.0])
    _write_test_recording(live.settings.data_dir, meeting_id, tmp_path)
    open_notes(live, page, meeting_id)
    expect(page.locator(CHIP).filter(has_text="2 đoạn")).to_be_visible()  # a real range chip
    assert page.locator(CHIP).count() >= 2
    assert min(page.locator(CHIP).evaluate_all(FONT_SIZES_JS)) >= 14
    assert page.evaluate("document.documentElement.scrollWidth - innerWidth") <= 0
    assert page.evaluate(CUT_TEXT_JS) == []


@pytest.mark.browser
@pytest.mark.parametrize("width", [1280, 390, 320])
def test_the_chatgpt_usage_link_is_a_control_size(browser_runtime, width):  # noqa: F811
    live, browser = browser_runtime
    api = MockProviderApi()
    api.status = "connected"
    context, page, _ = signed_in_page(
        browser, live, api=api, viewport={"width": width, "height": 900}
    )
    open_connection_dialog(page, online=True)
    open_account_details(page)
    link = page.get_by_role("link", name="Xem mức sử dụng ChatGPT")
    expect(link).to_be_visible()
    link.scroll_into_view_if_needed()
    # Settings controls and links use the prototype's 12px role.
    assert link.evaluate("e => parseFloat(getComputedStyle(e).fontSize)") >= 12
    assert page.evaluate("document.documentElement.scrollWidth - innerWidth") <= 0
    context.close()


@pytest.mark.browser
def test_the_saved_source_text_opened_from_a_citation_is_reading_size(live, signed_in, tmp_path):
    _context, page = signed_in(viewport={"width": 1280, "height": 900})
    meeting_id, *_ = seed_long_cited_notes(live, tmp_path)
    open_notes(live, page, meeting_id)
    page.locator(CHIP).first.click()
    source = page.locator("#notes-source-text")
    expect(source).to_be_visible()
    assert source.evaluate("e => parseFloat(getComputedStyle(e).fontSize)") >= 16


@pytest.mark.browser
def test_open_generation_details_wrap_at_the_minimum_width(live, signed_in):
    _context, page = signed_in(viewport={"width": 320, "height": 900})
    meeting_id, *_ = _seed_saved_notes(live.settings.data_dir)
    page.goto(f"{live.url}/meetings/{meeting_id}")
    page.locator("#meeting-tab-transcript").click()
    processing = page.locator("#transcript-processing")
    processing.locator(":scope > summary").focus()
    processing.locator(":scope > summary").press("Enter")
    expect(processing).to_have_attribute("open", "")
    details = page.locator("#generation-details")
    expect(details).to_be_visible()
    details.locator(":scope > summary").focus()
    details.locator(":scope > summary").press("Enter")
    expect(details).to_have_js_property("open", True)
    assert page.evaluate("document.documentElement.scrollWidth - innerWidth") <= 0
    assert page.evaluate(CUT_TEXT_JS) == []


@pytest.mark.browser
def test_browser_font_preference_scales_the_interface(live, signed_in):
    _context, page = signed_in(viewport={"width": 1440, "height": 900})
    meeting_id, *_ = _seed_saved_notes(live.settings.data_dir)
    page.goto(f"{live.url}/meetings/{meeting_id}")
    page.locator("#meeting-tab-transcript").click()
    text = page.locator(".segment-text").first
    expect(text).to_be_visible(timeout=10_000)
    size = "element => parseFloat(getComputedStyle(element).fontSize)"
    assert text.evaluate(size) == 16

    page.evaluate("document.documentElement.style.fontSize = '20px'")
    assert text.evaluate(size) == 20
    assert min(map(float, page.evaluate(VISIBLE_TEXT_JS))) >= 15
    assert page.evaluate("document.documentElement.scrollWidth - innerWidth") <= 0


@pytest.mark.browser
@pytest.mark.parametrize("language", ["vi", "en"])
@pytest.mark.parametrize("width", [1440, 1024, 768, 681, 390, 360, 320])
def test_larger_type_does_not_break_any_layout(live, signed_in, width, language):
    _context, page = signed_in(viewport={"width": width, "height": 900})
    meeting_id, *_ = _seed_saved_notes(live.settings.data_dir)
    page.evaluate("language => localStorage.setItem('asr-studio:lang', language)", language)
    for screen in _screens(live, page, meeting_id):
        where = f"{screen} {width} {language}"
        assert page.evaluate("document.documentElement.lang") == language, where
        assert page.evaluate("document.documentElement.scrollWidth - innerWidth") <= 0, where
        assert page.evaluate(CUT_TEXT_JS) == [], where
        if screen == "calendar":
            assert page.evaluate(CROWDED_DAYS_JS) == [], where


@pytest.mark.browser
@pytest.mark.parametrize("size", [(1366, 768), (1024, 700)])
def test_the_rail_footer_covers_the_scrolling_calendar_to_the_viewport_edge(live, signed_in, size):
    for title in ("Alpha", "Beta", "Gamma"):
        seed_meeting(live.settings.data_dir, title, "2026-10-14")
    _context, page = signed_in(viewport={"width": size[0], "height": size[1]})
    page.goto(f"{live.url}/")
    expect(page.locator("#recent-list .recent-link")).to_have_count(3)
    rail = "document.querySelector('.sidebar')"
    assert page.evaluate(f"{rail}.scrollHeight > {rail}.clientHeight")
    bottom = page.locator(".sidebar-footer").evaluate("el => el.getBoundingClientRect().bottom")
    assert bottom >= size[1] - 0.5


@pytest.mark.browser
@pytest.mark.parametrize("width", [360, 320])
def test_long_speaker_names_fit_the_narrow_transcript_forms(live, signed_in, width):
    name = "Alexandria Montgomery-Featherstonehaugh"
    meeting_id = seed_meeting(live.settings.data_dir, "Long", "2026-10-14", duration_seconds=4000)
    _publish_browser_generation(
        live,
        meeting_id,
        segments=[
            {
                "id": "a" * 32,
                "start_seconds": 3662.5,
                "end_seconds": 3670,
                "text": "An hour into the meeting.",
                "original_speaker_id": "SPEAKER_00",
                "speaker_id": "SPEAKER_00",
            }
        ],
        speakers=[
            {
                "speaker_id": "SPEAKER_00",
                "display_name": name,
                "first_seen_seconds": 3662.5,
                "last_seen_seconds": 3670,
            }
        ],
    )
    _context, page = signed_in(viewport={"width": width, "height": 800})
    page.evaluate("localStorage.setItem('asr-studio:lang', 'en')")
    page.goto(f"{live.url}/meetings/{meeting_id}")
    page.locator("#meeting-tab-transcript").click()
    overflow = "document.documentElement.scrollWidth - innerWidth"

    page.locator(".segment-edit-button").first.click()
    select = page.locator(".segment-speaker-select").first
    expect(select).to_be_visible()
    assert page.evaluate(overflow) <= 0
    row = select.locator("xpath=ancestor::li[contains(@class, 'transcript-segment')]")
    assert select.bounding_box()["x"] + select.bounding_box()["width"] <= (
        row.bounding_box()["x"] + row.bounding_box()["width"] + 0.5
    )
    page.keyboard.press("Escape")

    mode = page.locator("#context-mode-speakers")
    mode.focus()
    mode.press("Enter")
    expect(mode).to_be_focused()
    expect(mode).to_have_attribute("aria-pressed", "true")
    page.locator(".speaker-chip").first.click()
    form = page.locator(".speaker-name-form")
    expect(form).to_be_visible()
    field, save = form.locator("input").first, form.locator("button[type=submit]")
    assert field.bounding_box()["width"] >= 120
    field_box, save_box = field.bounding_box(), save.bounding_box()
    assert (
        field_box["y"] + field_box["height"] <= save_box["y"]
        or field_box["x"] + field_box["width"] <= save_box["x"]
    )
    assert page.evaluate(overflow) <= 0


@pytest.mark.browser
@pytest.mark.parametrize("width", [1440, 1280, 1024, 760, 390, 360, 320])
def test_transcript_controls_keep_optional_model_layout_readable(live, signed_in, width):
    _context, page = signed_in(viewport={"width": width, "height": 900})
    meeting_id, *_ = _seed_saved_notes(live.settings.data_dir, title="Transcript controls")
    page.goto(f"{live.url}/meetings/{meeting_id}#transcript")
    page.locator("#meeting-tab-transcript").click()
    expect(page.locator("#transcription-panel")).to_be_visible(timeout=10_000)
    expect(page.get_by_role("button", name="Chạy lại")).to_be_visible()
    expect(page.locator("#transcription-model-control")).to_be_hidden()
    summary = page.locator("#transcript-processing > summary")
    summary.focus()
    summary.press("Enter")
    expect(page.locator("#transcription-language")).to_be_visible()

    # Test-only route override: expose the conditional field to exercise its layout without
    # changing readiness-driven visibility or inventing model data in the product.
    page.evaluate(
        """() => {
          document.querySelector("#transcription-model-control").hidden = false;
          document.querySelector("#transcription-model-help").textContent =
            "Một mô tả dài để kiểm tra rằng hàng trợ giúp dùng cùng một điểm bắt đầu " +
            "dù chỉ một cột xuống dòng.";
        }"""
    )
    rects = page.evaluate(
        """() => {
          const language = ".transcription-actions > " +
            ".transcription-language-control:not(#transcription-model-control)";
          const box = selector => {
            const value = document.querySelector(selector).getBoundingClientRect();
            return {top: value.top, bottom: value.bottom, left: value.left, right: value.right};
          };
          return {
            languageLabel: box(`${language} label`),
            modelLabel: box("#transcription-model-control label"),
            languageSelect: box(`${language} select`),
            modelSelect: box("#transcription-model-control select"),
            languageHelp: box("#transcription-language-help"),
            modelHelp: box("#transcription-model-help"),
            rerun: box("#start-transcription"),
            overflow: document.documentElement.scrollWidth - innerWidth,
          };
        }"""
    )
    assert rects["overflow"] <= 0
    if width > 760:
        for row in ("Label", "Select", "Help"):
            first, second = rects[f"language{row}"], rects[f"model{row}"]
            assert abs(first["top"] - second["top"]) <= 0.5, (width, row, rects)
    else:
        assert rects["modelLabel"]["top"] >= rects["languageHelp"]["bottom"] - 0.5, rects
        assert rects["modelSelect"]["top"] >= rects["modelLabel"]["bottom"] - 0.5, rects
        assert rects["modelHelp"]["top"] >= rects["modelSelect"]["bottom"] - 0.5, rects

    summary.focus()
    summary.press("Enter")
    expect(summary).to_be_focused()
    expect(page.locator("#transcription-language")).to_be_hidden()
    expect(page.locator("#transcription-model")).to_be_hidden()
    expect(page.get_by_role("button", name="Chạy lại")).to_be_visible()


@pytest.mark.browser
@pytest.mark.parametrize(
    ("language", "labels"),
    [("vi", ("Gợi ý ngôn ngữ", "Model ASR")), ("en", ("Language hint", "ASR model"))],
)
@pytest.mark.parametrize("width", [1280, 390])
def test_transcript_row_labels_are_short_and_clear_of_their_selects(
    live, signed_in, width, language, labels
):
    _context, page = signed_in(viewport={"width": width, "height": 900})
    page.evaluate("language => localStorage.setItem('asr-studio:lang', language)", language)
    meeting_id, *_ = _seed_saved_notes(live.settings.data_dir, title="Transcript labels")
    page.goto(f"{live.url}/meetings/{meeting_id}#transcript")
    page.locator("#meeting-tab-transcript").click()
    expect(page.locator("#transcription-panel")).to_be_visible(timeout=10_000)
    summary = page.locator("#transcript-processing > summary")
    summary.focus()
    summary.press("Enter")
    expect(page.locator("#transcription-language")).to_be_visible()
    page.evaluate(
        '() => { document.querySelector("#transcription-model-control").hidden = false; }'
    )
    for select, text in zip(
        ("#transcription-language", "#transcription-model"), labels, strict=True
    ):
        name = page.locator(f"label[for='{select[1:]}']")
        expect(name).to_have_text(text)
        page.evaluate("document.fonts.ready")
        # Read both rectangles in one frame; scroll/font reflow between separate
        # browser calls can create a negative gap even when the controls do not overlap.
        gap = page.evaluate(
            """selector => {
                const control = document.querySelector(selector).getBoundingClientRect();
                const label = document.querySelector(`label[for="${selector.slice(1)}"]`)
                    .getBoundingClientRect();
                return control.top - label.bottom;
            }""",
            select,
        )
        assert 6 <= gap <= 9, (select, gap)
    if width >= 1100:
        expect(page.locator("#start-transcription")).to_be_visible()


@pytest.mark.browser
@pytest.mark.parametrize("width", [1280, 390])
def test_create_dialog_date_and_language_controls_share_a_top_edge(live, signed_in, width):
    _context, page = signed_in(viewport={"width": width, "height": 900})
    page.locator("[data-open-meeting-dialog]:visible").first.click()
    expect(page.locator("#recording-file")).to_be_enabled(timeout=10_000)
    page.wait_for_function("() => document.getAnimations().every((a) => a.playState !== 'running')")
    date = page.locator("#meeting-date-input").bounding_box()
    options = page.locator("#meeting-form .language-options").bounding_box()
    if width >= 1100:
        assert abs(date["y"] - options["y"]) <= 1, (date, options)
    for label, box in (
        ("label[for='meeting-date-input']", date),
        ("#meeting-form .language-field legend", options),
    ):
        name = page.locator(label).bounding_box()
        assert 6 <= box["y"] - (name["y"] + name["height"]) <= 9, label


@pytest.mark.browser
@pytest.mark.parametrize("width", [1920, 1440])
def test_header_right_edge_matches_the_content_column_on_every_view(live, signed_in, width):
    meeting_id = seed_meeting(live.settings.data_dir, "Edge", "2026-10-14")
    _context, page = signed_in(viewport={"width": width, "height": 900})
    edges = {}

    def measure(view):
        edges[view] = page.evaluate(
            """() => {
              // The meeting page reads in a narrower centred column; its top bar stays full width.
              const column = document.querySelector(
                "#home-view:not([hidden]), #calendar-view:not([hidden]), "
                + "#meeting-view:not([hidden])");
              const workspace = document.querySelector(".workspace");
              const edge = column.matches("#meeting-view")
                ? workspace.getBoundingClientRect().right
                  - parseFloat(getComputedStyle(workspace).paddingRight)
                : column.getBoundingClientRect().right;
              return [
                document.querySelector(".workspace-header > .header-actions")
                  .getBoundingClientRect().right,
                edge,
              ];
            }"""
        )

    page.goto(f"{live.url}/")
    expect(page.locator("#home-view")).to_be_visible()
    measure("home")
    page.locator("#open-calendar:visible, #mini-calendar .cal-day.is-today:visible").first.click()
    expect(page.locator("#large-calendar .cal-day").first).to_be_visible()
    measure("calendar")
    page.goto(f"{live.url}/meetings/{meeting_id}")
    expect(page.locator("#meeting-view")).to_be_visible()
    measure("meeting")
    for view, (header, column) in edges.items():
        assert abs(header - column) <= 1, (view, header, column)


@pytest.mark.browser
def test_meeting_title_stays_at_the_top_when_tabs_change(live, signed_in):
    _context, page = signed_in(viewport={"width": 1440, "height": 900})
    meeting_id, *_ = _seed_saved_notes(live.settings.data_dir, title="A meeting with saved notes")
    page.goto(f"{live.url}/meetings/{meeting_id}")
    tops = []
    for tab in ("notes", "transcript", "notes"):
        page.locator(f"#meeting-tab-{tab}").click()
        expect(page.locator(f"#meeting-panel-{tab}")).to_be_visible(timeout=10_000)
        tops.append(page.locator("#meeting-title").bounding_box()["y"])
    assert max(tops) - min(tops) <= 0.5, tops


@pytest.mark.browser
@pytest.mark.parametrize("width", [1440, 1024, 900], ids=["1440", "1024", "900"])
@pytest.mark.parametrize("signed_in", [True], indirect=True)
def test_provider_launchers_stay_in_the_sticky_footer(live, signed_in, width):
    for index in range(8):
        seed_meeting(live.settings.data_dir, f"Footer overflow {index}", "2026-10-14")
    meeting_id = seed_meeting(live.settings.data_dir, "Footer focus meeting", "2026-10-14")
    _context, page = signed_in(viewport={"width": width, "height": 560})
    route_providers_online(page, live)
    page.goto(f"{live.url}/meetings/{meeting_id}")
    expect(page.locator("#meeting-title")).to_be_visible(timeout=10_000)

    launchers = page.locator(".sidebar-footer .connection-launcher:visible")
    expect(launchers).to_have_count(2)
    expect(launchers.nth(0)).to_have_attribute("aria-label", re.compile("^Kết nối OpenAI"))
    expect(launchers.nth(1)).to_have_attribute("aria-label", re.compile("^Kết nối Google"))
    expect(page.locator(".workspace-header .connection-launchers")).to_have_count(0)
    expect(page.locator(".header-create")).to_be_visible()
    expect(page.locator("#open-calendar")).to_be_hidden()

    metrics = page.evaluate(
        """() => {
          const rect = selector => {
            const box = document.querySelector(selector).getBoundingClientRect();
            return {top: box.top, right: box.right, bottom: box.bottom, width: box.width};
          };
          const elementRect = element => {
            const box = element.getBoundingClientRect();
            return {top: box.top, right: box.right, bottom: box.bottom, width: box.width};
          };
          const workspace = document.querySelector(".workspace");
          const style = getComputedStyle(workspace);
          const workspaceBox = workspace.getBoundingClientRect();
          const footer = document.querySelector(".sidebar-footer");
          const sidebar = document.querySelector(".sidebar");
          return {
            buttons: [...document.querySelectorAll(".sidebar-footer .connection-launcher")]
              .map(elementRect),
            footer: rect(".sidebar-footer"),
            sidebar: rect(".sidebar"),
            header: rect(".workspace-header > .header-actions"),
            meeting: rect(".meeting-view"),
            footerPosition: getComputedStyle(footer).position,
            railScrollRange: sidebar.scrollHeight - sidebar.clientHeight,
            overflow: document.documentElement.scrollWidth - innerWidth,
            workspaceContentRight: workspaceBox.right - parseFloat(style.paddingRight),
            footerHeightToken: getComputedStyle(document.documentElement)
              .getPropertyValue("--sidebar-footer-height").trim(),
          };
        }"""
    )
    assert metrics["buttons"][0]["top"] == metrics["buttons"][1]["top"]
    assert metrics["buttons"][0]["width"] == metrics["buttons"][1]["width"]
    assert metrics["buttons"][1]["right"] <= metrics["sidebar"]["right"] + 0.5
    assert metrics["footer"]["bottom"] >= 559.5
    assert metrics["footerPosition"] == "sticky"
    assert metrics["railScrollRange"] > 0
    assert metrics["overflow"] <= 0
    assert metrics["header"]["right"] >= metrics["meeting"]["right"] - 0.5
    assert metrics["header"]["right"] <= metrics["workspaceContentRight"] + 0.5
    assert metrics["footerHeightToken"].endswith("rem")

    launchers.nth(0).focus()
    page.keyboard.press("Tab")
    expect(launchers.nth(1)).to_be_focused()
    launchers.nth(0).click()
    expect(page.locator("#connections-dialog")).to_be_visible()
    page.locator("#connections-close").click()
    launchers.nth(1).click()
    expect(page.locator("#connections-dialog")).to_be_visible()


@pytest.mark.browser
@pytest.mark.parametrize("width", [390, 360, 320], ids=["390", "360", "320"])
def test_phone_footer_keeps_accessible_launchers_and_product_links(live, signed_in, width):
    _context, page = signed_in(viewport={"width": width, "height": 844})
    route_providers_online(page, live)
    page.goto(f"{live.url}/")
    toggle = page.locator("#sidebar-toggle")
    expect(toggle).to_have_accessible_name("Menu điều hướng")
    expect(page.locator(".sidebar-footer .connection-launcher").first).to_be_hidden()
    open_phone_drawer(page)
    sidebar = page.locator(".sidebar")
    drawer = sidebar.bounding_box()
    launchers = page.locator(".sidebar-footer .connection-launcher:visible")
    expect(launchers).to_have_count(2)
    expect(launchers.nth(0)).to_have_attribute("aria-label", re.compile("^Kết nối OpenAI"))
    expect(launchers.nth(1)).to_have_attribute("aria-label", re.compile("^Kết nối Google"))
    for index in range(2):
        button = launchers.nth(index)
        expect(button).to_be_visible()
        expect(button.locator(".connection-launcher-logo")).to_be_hidden()
        expect(button.locator(".connection-launcher-name")).to_be_visible()
        expect(button.locator(".connection-launcher-dot")).to_be_visible()
        box = button.bounding_box()
        assert box["height"] >= 32 and box["width"] >= 44
        assert box["x"] >= drawer["x"] and box["x"] + box["width"] <= drawer["width"] + 0.5
    assert launchers.nth(0).bounding_box()["y"] == launchers.nth(1).bounding_box()["y"]

    gear = page.get_by_role("button", name="Cài đặt")
    github = page.get_by_role("link", name="Mã nguồn ASR Studio trên GitHub")
    version = page.locator(".version-link")
    for control in (gear, github, version):
        expect(control).to_be_visible()
        expect(control).to_be_in_viewport()
    # The gear stays in the slim top bar; GitHub and the version close the drawer footer.
    assert gear.bounding_box()["y"] < 58
    github_box, version_box = github.bounding_box(), version.bounding_box()
    assert github_box["x"] + github_box["width"] <= drawer["width"] + 0.5
    assert version_box["y"] >= github_box["y"] + github_box["height"]
    assert version_box["x"] + version_box["width"] <= drawer["width"] + 0.5
    assert page.evaluate("document.documentElement.scrollWidth - innerWidth") <= 0

    launchers.nth(0).focus()
    for control in (launchers.nth(1), github, version):
        page.keyboard.press("Tab")
        expect(control).to_be_focused()

    launchers.nth(1).press("Enter")
    expect(page.locator("#connections-dialog")).to_be_visible()
    page.keyboard.press("Escape")
    expect(page.locator("#connections-dialog")).to_be_hidden()
    expect(launchers.nth(1)).to_be_focused()
    expect(page.locator(".brand")).to_have_accessible_name("ASR Studio — về workspace")


@pytest.mark.browser
def test_desktop_launchers_keep_the_dot_and_name_without_the_logo(live, signed_in):
    _context, page = signed_in(viewport={"width": 1024, "height": 760})
    route_providers_online(page, live)
    page.goto(f"{live.url}/")
    for index in range(2):
        button = page.locator(".sidebar-footer .connection-launcher:visible").nth(index)
        expect(button.locator(".connection-launcher-logo")).to_be_hidden()
        expect(button.locator(".connection-launcher-dot")).to_be_visible()
        expect(button.locator(".connection-launcher-name")).to_be_visible()


@pytest.mark.browser
@pytest.mark.parametrize("width", [1440, 390, 320], ids=["1440", "390", "320"])
def test_workspace_language_toggle_stays_beside_theme_and_access_is_unchanged(
    live, signed_in, width
):
    context, page = signed_in(viewport={"width": width, "height": 844})
    page.goto(f"{live.url}/")
    open_phone_drawer(page)
    expect(page.locator(".sidebar-masthead .lang-toggle")).to_be_visible()
    expect(page.locator(".workspace-header .lang-toggle")).to_have_count(0)
    controls = page.evaluate(
        """() => {
          const rect = selector => {
            const box = document.querySelector(selector).getBoundingClientRect();
            return {top: box.top, right: box.right, width: box.width};
          };
          const theme = rect(".sidebar-masthead .theme-toggle");
          const language = rect(".sidebar-masthead .lang-toggle");
          const brand = rect(".brand-wordmark");
          const sidebar = rect(".sidebar");
          return {
            theme, language, brand, sidebar,
            overflow: document.documentElement.scrollWidth - innerWidth,
          };
        }"""
    )
    assert abs(controls["theme"]["top"] - controls["language"]["top"]) <= 0.5
    assert controls["brand"]["right"] <= controls["sidebar"]["right"] + 0.5
    assert controls["overflow"] <= 0
    page.locator(".sidebar-masthead .lang-toggle").click()
    expect(page.locator("html")).to_have_attribute("lang", "en")
    expect(page.locator(".sidebar-masthead .lang-toggle")).to_have_text("VI")

    context.clear_cookies()
    page.goto(f"{live.url}/access")
    expect(page.locator(".access-header .lang-toggle")).to_be_visible()
    expect(page.locator(".sidebar-masthead")).to_have_count(0)


@pytest.mark.browser
def test_provider_launchers_keep_control_typography(live, signed_in):
    _context, page = signed_in(viewport={"width": 1024, "height": 760})
    route_providers_online(page, live)
    page.goto(f"{live.url}/")
    launcher = page.locator("#launcher-chatgpt")
    expect(launcher).to_be_visible()
    typography = launcher.evaluate(
        """element => {
          const style = getComputedStyle(element);
          return {family: style.fontFamily, weight: style.fontWeight};
        }"""
    )
    assert "Inter Variable" in typography["family"], typography
    assert typography["weight"] == page.locator(".header-create").evaluate(
        "element => getComputedStyle(element).fontWeight"
    ), typography


@pytest.mark.browser
def test_transcript_controls_drop_below_title_at_medium_width(live, signed_in):
    _context, page = signed_in(viewport={"width": 1024, "height": 900})
    meeting_id, *_ = _seed_saved_notes(live.settings.data_dir, title="Medium transcript layout")
    page.goto(f"{live.url}/meetings/{meeting_id}#transcript")
    page.locator("#meeting-tab-transcript").click()
    expect(page.locator("#transcription-panel")).to_be_visible(timeout=10_000)
    page.evaluate(
        """() => {
          const control = document.querySelector("#transcription-model-control");
          const select = document.querySelector("#transcription-model");
          control.hidden = false;
          select.replaceChildren(new Option("Tự động · chưa sẵn sàng", "auto"));
          select.value = "auto";
        }"""
    )
    geometry = page.evaluate(
        """() => {
          const title = document.querySelector("#transcription-heading").getBoundingClientRect();
          const controls = document.querySelector(".transcription-actions").getBoundingClientRect();
          const select = document.querySelector("#transcription-model");
          return {
            titleBottom: title.bottom,
            controlsTop: controls.top,
            selectClientWidth: select.clientWidth,
            selectScrollWidth: select.scrollWidth,
          };
        }"""
    )
    assert geometry["controlsTop"] >= geometry["titleBottom"] - 0.5, geometry


@pytest.mark.browser
def test_clipping_probe_ignores_assistive_text_and_closed_disclosures(live, signed_in):
    _context, page = signed_in(viewport={"width": 1440, "height": 900})
    page.goto(f"{live.url}/")
    page.evaluate(
        """() => {
          const hidden = document.createElement("div");
          hidden.className = "visually-hidden";
          const heading = document.createElement("h3");
          heading.textContent = "Assistive heading probe";
          hidden.append(heading);
          const clipped = document.createElement("p");
          clipped.style.cssText = "width:10px;white-space:nowrap;overflow:hidden";
          clipped.textContent = "Visible text that must be detected.";
          const ariaHidden = clipped.cloneNode(true);
          ariaHidden.setAttribute("aria-hidden", "true");
          ariaHidden.textContent = "Visible pixels remain checked with aria-hidden.";
          const details = document.createElement("details");
          details.id = "clipping-details";
          const summary = document.createElement("summary");
          summary.style.cssText = "width:10px;white-space:nowrap;overflow:hidden";
          summary.textContent = "Visible summary must be detected while closed.";
          const collapsed = document.createElement("p");
          collapsed.style.cssText = "width:10px;white-space:nowrap;overflow:hidden";
          collapsed.textContent = "Collapsed text is checked only after opening.";
          details.append(summary, collapsed);
          document.body.append(hidden, clipped, ariaHidden, details);
        }"""
    )
    expect(page.get_by_role("heading", name="Assistive heading probe")).to_have_count(1)
    visible_clipping = [
        "P. Visible text that must be detected.",
        "P. Visible pixels remain checked with aria-hidden.",
        "SUMMARY. Visible summary must be detected while closed.",
    ]
    assert page.evaluate(CUT_TEXT_JS) == visible_clipping
    probe = page.locator("#clipping-details")
    probe.locator(":scope > summary").focus()
    probe.locator(":scope > summary").press("Enter")
    expect(probe).to_have_attribute("open", "")
    expect(probe.locator(":scope > summary")).to_be_focused()
    assert page.evaluate(CUT_TEXT_JS) == [
        *visible_clipping,
        "P. Collapsed text is checked only after opening.",
    ]
