"""Real-browser checks for the Settings dialog opened from the sidebar gear (#158)."""

from __future__ import annotations

import os
import re
import threading

import pytest
from notes_helpers import seed_completed_transcript
from playwright.sync_api import TimeoutError as PlaywrightTimeoutError
from playwright.sync_api import expect
from test_browser_connections import (
    MockProviderApi,
    click_launcher,
    route_providers_online,
    signed_in_page,
)  # noqa: F401
from test_browser_connections import browser_runtime as browser_runtime
from test_browser_history import _prepare_browser_asr_model, _prepare_browser_qwen_model
from test_browser_history import live as live
from test_browser_history import signed_in as signed_in
from test_browser_notes_provider import (
    ANTIGRAVITY_MODEL,
    CHATGPT_MODEL,
    accept,
    claim,
    mock_providers,
    save_preference,
)
from visual.capture_settings import wait_for_processing_capture_ready

from asr_studio import __version__, processing_routes
from asr_studio.runtime import RuntimeProfile, write_runtime_profile
from asr_studio.tasks import get_task
from asr_studio.worker import acquire_worker_lock, write_heartbeat

pytestmark = pytest.mark.browser
VIETNAMESE = re.compile(r"[À-ỹ]")


def start_worker(live, device):
    """A healthy worker on this device whose default model is prepared, as the server sees it."""
    data_dir = live.settings.data_dir
    qwen = data_dir.parent / "qwen3-asr-1.7b"
    small = data_dir.parent / "whisper-small"
    object.__setattr__(live.settings, "asr_gpu_model_path", qwen)
    object.__setattr__(live.settings, "asr_cpu_model_path", small)
    object.__setattr__(live.settings, "asr_qwen_model_path", qwen)
    default_model = (
        _prepare_browser_qwen_model(qwen) if device == "cuda" else _prepare_browser_asr_model(small)
    )
    lock = acquire_worker_lock(data_dir)
    assert lock is not None
    write_runtime_profile(data_dir, RuntimeProfile(device, "float16", default_model))
    write_heartbeat(data_dir, "idle")
    return lock


@pytest.fixture
def gpu_worker(live):
    lock = start_worker(live, "cuda")
    yield
    os.close(lock)


@pytest.fixture
def cpu_worker(live):
    lock = start_worker(live, "cpu")
    yield
    os.close(lock)


def overflow(page):
    return page.evaluate("document.documentElement.scrollWidth - innerWidth")


SECTIONS = [
    "Tổng quan",
    "Xử lý tự động",
    "ASR Model",
    "Diarization",
    "Thiết bị",
    "Chrome Extension",
    "Giao diện",
    "Giới thiệu",
]


def open_section(page, name, gear="Cài đặt"):
    page.get_by_role("button", name=gear).click()
    page.get_by_role("tab", name=name).click()


@pytest.mark.parametrize("width", [1440, 390], ids=["1440", "390"])
def test_gear_opens_settings_and_escape_returns_focus(live, signed_in, width):
    _context, page = signed_in(viewport={"width": width, "height": 800})
    page.goto(f"{live.url}/")
    gear = page.get_by_role("button", name="Cài đặt")
    dialog = page.locator("#connections-dialog")
    expect(gear).to_be_visible()
    expect(gear).to_have_attribute("aria-haspopup", "dialog")
    assert gear.evaluate("element => getComputedStyle(element).borderTopStyle") == "none"
    if width > 680:
        # Beside GitHub in the sidebar footer, on the same line, before it and the same size.
        github = page.locator(".sidebar-footer-meta .github-link")
        gear_box, github_box = gear.bounding_box(), github.bounding_box()
        assert gear_box["width"] == github_box["width"]
        # Icons and Version share one centre line, the footer's own.
        version_centre = page.evaluate(
            """() => {
              const range = document.createRange();
              range.selectNodeContents(document.querySelector(".version-link"));
              const { left, right } = range.getBoundingClientRect();
              return (left + right) / 2;
            }"""
        )
        footer = page.locator(".sidebar-footer-meta").bounding_box()
        icons_centre = (gear_box["x"] + github_box["x"] + github_box["width"]) / 2
        assert abs(icons_centre - version_centre) <= 0.5, (icons_centre, version_centre)
        assert abs(version_centre - (footer["x"] + footer["width"] / 2)) <= 0.5
        assert github_box["x"] - gear_box["x"] - gear_box["width"] <= 10  # a pair, not two far ends
        assert (
            abs(gear_box["y"] + gear_box["height"] / 2 - github_box["y"] - github_box["height"] / 2)
            <= 1
        )
        assert gear_box["x"] + gear_box["width"] <= github_box["x"] + 0.5

    # Mouse.
    gear.click()
    expect(dialog).to_be_visible()
    expect(page.get_by_role("heading", name="Cài đặt", level=2)).to_be_visible()
    page.keyboard.press("Escape")
    expect(dialog).to_be_hidden()
    expect(gear).to_be_focused()

    # Keyboard: Tab reaches the gear with a visible focus ring, Enter opens, Esc returns.
    page.locator("body").click(position={"x": 1, "y": 1})
    gear.focus()
    page.keyboard.press("Shift+Tab")
    page.keyboard.press("Tab")
    expect(gear).to_be_focused()
    assert page.evaluate("getComputedStyle(document.activeElement).outlineStyle") == "solid"
    page.keyboard.press("Enter")
    expect(dialog).to_be_visible()
    page.keyboard.press("Escape")
    expect(dialog).to_be_hidden()
    expect(gear).to_be_focused()


def test_provider_buttons_still_open_the_same_dialog_at_their_section(live, signed_in):
    _context, page = signed_in(viewport={"width": 1280, "height": 700})
    route_providers_online(page, live)  # online providers are the ones with a sidebar launcher
    page.goto(f"{live.url}/")
    expect(page.locator("#launcher-antigravity")).to_be_visible()
    click_launcher(page, "#launcher-antigravity", online=True)
    expect(page.locator("#connections-dialog")).to_be_visible()
    expect(page.locator("#antigravity-title")).to_be_focused()
    page.keyboard.press("Escape")
    page.get_by_role("button", name="Cài đặt").click()
    body = page.locator(".connections-body")
    assert body.evaluate("element => element.scrollTop") == 0


def test_settings_edits_follow_the_sidebar_and_notes_panel_without_reload(live, signed_in):
    _context, page = signed_in(viewport={"width": 1280, "height": 900})
    meeting_id, _generation, _ = seed_completed_transcript(live.settings.data_dir)
    save_preference(page, live, "chatgpt", CHATGPT_MODEL, "high")
    mock_providers(page, live)
    page.goto(f"{live.url}/meetings/{meeting_id}#notes")
    start = page.locator("#notes-start")
    expect(start).to_have_text("Tạo notes · English · ChatGPT GPT 6.1 Sol")
    expect(page.locator("#launcher-chatgpt")).to_have_attribute("data-state", "connected")

    page.get_by_role("button", name="Cài đặt").click()
    page.get_by_role("button", name=re.compile(r"^OpenAI:")).click()
    expect(page.locator("#connection-status")).to_have_text("Đã kết nối")
    expect(page.locator("#connection-status")).to_be_hidden()
    page.locator("#connection-model").select_option("gpt-6-luna")
    page.locator("#connection-effort").select_option("low")
    page.locator("#connection-model-save").click()
    expect(page.locator("#connection-model-status")).to_contain_text("Đã lưu GPT 6 Luna")
    page.keyboard.press("Escape")
    expect(start).to_have_text("Tạo notes · English · ChatGPT GPT 6 Luna")
    expect(page.locator("#notes-run-plan")).to_contain_text("effort low")
    expect(page.locator("#launcher-chatgpt")).to_have_attribute("data-state", "connected")


def test_settings_runs_login_model_effort_verify_and_disconnect(browser_runtime):
    live, browser = browser_runtime
    context, page, api = signed_in_page(browser, live, viewport={"width": 1280, "height": 900})
    api.preferences = {"provider": None, "models": {"chatgpt": "gpt-6.1-sol"}}
    api.poll_statuses = ["pending", "connected"]
    dialog = page.locator("#connections-dialog")
    launcher = page.locator("#launcher-chatgpt")

    page.get_by_role("button", name="Cài đặt").click()
    page.get_by_role("button", name=re.compile(r"^OpenAI:")).click()
    page.get_by_role("button", name="Continue with ChatGPT").click()
    expect(page.locator("#connection-status")).to_have_text("Đã kết nối", timeout=8000)
    expect(launcher).to_have_attribute("data-state", "connected")

    page.locator("#connection-model").select_option("gpt-6-luna")
    page.locator("#connection-effort").select_option("low")
    page.locator("#connection-model-save").click()
    expect(page.locator("#connection-model-status")).to_contain_text("Đã lưu GPT 6 Luna")
    assert api.preferences["models"] == {"chatgpt": "gpt-6-luna"}
    assert api.preferences["reasoning_effort"] == "low"

    page.get_by_role("button", name="Kiểm tra").click()
    expect(page.locator("#connection-verification-result")).to_contain_text(
        "Đã xác minh GPT 6 Luna"
    )

    page.locator("#connection-account-details > summary").click()
    page.get_by_role("button", name="Ngắt kết nối").click()
    page.get_by_role("button", name="Ngắt kết nối", exact=True).click()
    expect(page.locator("#connection-status")).to_have_text("Chưa kết nối")
    expect(launcher).to_have_attribute("aria-label", "Kết nối OpenAI: chưa kết nối")
    expect(dialog).to_be_visible()
    context.close()


def test_a_busy_provider_keeps_its_message_and_the_running_task_keeps_its_model(live, signed_in):
    _context, page = signed_in(viewport={"width": 1280, "height": 900})
    meeting_id, generation_id, _ = seed_completed_transcript(live.settings.data_dir)
    save_preference(page, live, "chatgpt", CHATGPT_MODEL, "high")
    running = accept(
        live.settings.data_dir,
        meeting_id,
        generation_id,
        request_id="settings-running",
        provider="antigravity",
    )
    claim(live.settings.data_dir, running["id"])
    mock_providers(page, live)
    providers = [
        {"id": "chatgpt", "status": "connected", "connection_version": 7},
        {
            "id": "antigravity",
            "status": "connected",
            "connection_version": 3,
            "in_use": True,
            "in_use_reason": "notes",
        },
    ]
    page.route(
        f"{live.url}/api/providers", lambda route: route.fulfill(json={"providers": providers})
    )
    page.goto(f"{live.url}/")

    page.get_by_role("button", name="Cài đặt").click()
    page.get_by_role("button", name=re.compile(r"^Google Antigravity:")).click()
    # The provider in use shows the existing message and cannot be changed from here.
    reason = page.locator("#antigravity-mutation-reason")
    expect(reason).to_contain_text("đang được một tác vụ notes khác sử dụng")
    expect(page.locator("#antigravity-model")).to_be_disabled()
    expect(page.locator("#antigravity-model-save")).to_be_disabled()
    page.locator("#antigravity-account-details > summary").click()
    expect(page.locator("#antigravity-disconnect")).to_be_disabled()

    # The other provider is free; changing it leaves the running task as it was accepted.
    page.get_by_role("tab", name="Tổng quan").click()
    page.get_by_role("button", name=re.compile(r"^OpenAI:")).click()
    page.locator("#connection-model").select_option("gpt-6-luna")
    page.locator("#connection-model-save").click()
    expect(page.locator("#connection-model-status")).to_contain_text("Đã lưu GPT 6 Luna")
    task = get_task(live.settings.data_dir, running["id"])
    assert task["status"] == "running"
    assert task["model"] == ANTIGRAVITY_MODEL == running["model"]
    assert task["reasoning_effort"] == running["reasoning_effort"]


def asr_rows(page):
    return page.locator("#asr-models > li")


def test_asr_section_shows_real_readiness_and_a_copyable_prepare_command(
    live, signed_in, gpu_worker
):
    context, page = signed_in(viewport={"width": 1280, "height": 900})
    context.grant_permissions(["clipboard-read", "clipboard-write"])
    object.__setattr__(
        live.settings,
        "asr_phowhisper_model_path",
        _prepare_browser_asr_model(live.settings.data_dir.parent / "pho-whisper-large"),
    )
    page.goto(f"{live.url}/")
    catalog = page.request.get(f"{live.url}/api/asr-models").json()["asr_models"]
    large_model = next(model for model in catalog if model["id"] == "whisper-large-v3")

    open_section(page, "ASR Model")
    expect(asr_rows(page)).to_have_count(4)
    names = [row.locator("strong").inner_text() for row in asr_rows(page).all()]
    assert names == ["Whisper large-v3", "Whisper small", "PhoWhisper-large", "Qwen3-ASR-1.7B"]
    whisper, small, pho, qwen_row = asr_rows(page).all()
    expect(small.locator('.asr-badge[data-kind="default"]')).to_have_count(0)
    expect(page.locator("#asr-default")).to_contain_text("qwen3-asr-1.7b")
    expect(qwen_row.locator('.asr-badge[data-kind="default"]')).to_have_text("Mặc định")
    expect(pho.locator('.asr-badge[data-kind="default"]')).to_have_count(0)
    expect(whisper.locator('.asr-badge[data-kind="status"]')).to_have_text("Chưa chuẩn bị")
    expect(whisper).to_contain_text("Dịch vụ cài model chưa chạy. Dùng lệnh chuẩn bị model.")
    expect(pho.locator('.asr-badge[data-kind="status"]')).to_have_text("Sẵn sàng")
    command = whisper.get_by_label("Lệnh chuẩn bị model")
    expect(command).to_be_visible()
    assert command.input_value() == large_model["prepare_command"]
    assert "--asr-model whisper-large-v3" in large_model["prepare_command"]
    assert command.evaluate(
        "e => e.scrollHeight <= e.clientHeight && e.scrollWidth <= e.clientWidth"
    )
    whisper.get_by_role("button", name="Sao chép").click()
    expect(whisper.locator(".asr-command-result")).to_have_text("Đã sao chép lệnh.")
    assert page.evaluate("navigator.clipboard.readText()") == large_model["prepare_command"]

    expect(qwen_row.locator('.asr-badge[data-kind="status"]')).to_have_text("Sẵn sàng")


def test_asr_copy_refused_selects_the_command_and_says_so(live, signed_in, gpu_worker):
    _context, page = signed_in(viewport={"width": 1280, "height": 900})
    page.add_init_script(
        "Object.defineProperty(navigator, 'clipboard', "
        "{value: {writeText: () => Promise.reject(new Error('denied'))}});"
    )
    page.goto(f"{live.url}/")
    open_section(page, "ASR Model")
    expect(asr_rows(page)).to_have_count(4)
    large_row = asr_rows(page).nth(0)
    large_row.get_by_role("button", name="Sao chép").click()
    expect(large_row.locator(".asr-command-result")).to_have_text(
        "Không sao chép được. Lệnh đã được chọn; nhấn Ctrl+C."
    )
    assert page.evaluate("document.activeElement.id") == "asr-command-whisper-large-v3"
    selected = page.evaluate(
        "document.activeElement.value.slice("
        "document.activeElement.selectionStart, document.activeElement.selectionEnd)"
    )
    assert selected == page.locator("#asr-command-whisper-large-v3").input_value()


@pytest.mark.parametrize("models", [[], [None, 5, {"id": "../model"}]], ids=["empty", "unusable"])
def test_asr_section_says_so_when_the_catalog_has_no_usable_model(live, signed_in, models):
    _context, page = signed_in(viewport={"width": 1280, "height": 900})
    page.route(
        f"{live.url}/api/asr-models", lambda route: route.fulfill(json={"asr_models": models})
    )
    page.goto(f"{live.url}/")
    open_section(page, "ASR Model")
    expect(page.locator("#asr-status")).to_have_text(
        "Máy chủ không trả về model nào. Mở lại Cài đặt để thử lại."
    )
    expect(asr_rows(page)).to_have_count(0)


def test_qwen_says_plainly_that_it_needs_a_gpu_when_the_worker_is_on_cpu(
    live, signed_in, cpu_worker
):
    _context, page = signed_in(viewport={"width": 1280, "height": 900})
    page.goto(f"{live.url}/")
    open_section(page, "ASR Model")
    expect(asr_rows(page)).to_have_count(4)
    qwen = asr_rows(page).nth(3)
    expect(qwen.locator('.asr-badge[data-kind="status"]')).to_have_text("Cần GPU NVIDIA")
    expect(qwen).to_contain_text("Model này chỉ chạy trên GPU NVIDIA, còn worker đang chạy CPU.")
    expect(qwen.locator("input")).to_have_count(0)


def test_asr_section_says_so_when_no_worker_can_report_readiness(live, signed_in):
    _context, page = signed_in(viewport={"width": 1280, "height": 900})
    page.goto(f"{live.url}/")
    open_section(page, "ASR Model")
    expect(asr_rows(page)).to_have_count(4)
    expect(page.locator("#asr-status")).to_contain_text("Worker chép lời chưa sẵn sàng")
    expect(page.locator("#asr-default")).to_be_hidden()
    for row in asr_rows(page).all():
        expect(row.locator('.asr-badge[data-kind="status"]')).to_have_text("Chưa kiểm tra được")
        expect(row).not_to_contain_text("Worker chép lời chưa sẵn sàng")  # said once, above


def test_asr_section_reports_a_failed_read(live, signed_in):
    _context, page = signed_in(viewport={"width": 1280, "height": 900})
    page.route(f"{live.url}/api/asr-models", lambda route: route.fulfill(status=500, json={}))
    page.goto(f"{live.url}/")
    open_section(page, "ASR Model")
    expect(page.locator("#asr-status")).to_contain_text("Không tải được danh sách model")
    expect(asr_rows(page)).to_have_count(0)


@pytest.mark.parametrize("width", [390, 360, 320], ids=["390", "360", "320"])
def test_phone_settings_open_from_the_top_bar_and_the_dialog_scrolls(
    live, signed_in, gpu_worker, width
):
    _context, page = signed_in(viewport={"width": width, "height": 600})
    mock_providers(page, live)
    page.goto(f"{live.url}/")
    gear = page.get_by_role("button", name="Cài đặt")
    # On phones the gear moves into the slim top bar, beside the drawer button.
    expect(gear).to_be_visible()
    box = gear.bounding_box()
    header_box = page.locator(".workspace-header").bounding_box()
    assert (
        header_box["y"] <= box["y"]
        and box["y"] + box["height"] <= header_box["y"] + header_box["height"]
    )
    assert 30 <= box["width"] <= 40 and abs(box["width"] - box["height"]) <= 0.5
    assert overflow(page) <= 0
    expect(page.locator("#sidebar-toggle")).to_be_visible()  # the brand is in the drawer

    page.locator("#sidebar-toggle").click()
    page.locator("#launcher-chatgpt").focus()
    expect(page.locator("#launcher-chatgpt")).to_be_focused()
    for expected in (
        "#launcher-antigravity",
        ".github-link",
        ".version-link",
    ):
        page.keyboard.press("Tab")
        expect(page.locator(expected)).to_be_focused()
    page.keyboard.press("Escape")  # back from the drawer; the page is usable again

    open_section(page, "ASR Model")
    dialog = page.locator("#connections-dialog")
    expect(dialog).to_be_visible()
    expect(asr_rows(page)).to_have_count(4)
    assert overflow(page) <= 0
    body = page.locator(".connections-body")
    assert body.evaluate("element => element.scrollHeight > element.clientHeight")
    body.evaluate("element => { element.scrollTop = element.scrollHeight; }")
    last, shell = (
        asr_rows(page).last.bounding_box(),
        page.locator(".connections-shell").bounding_box(),
    )
    assert last["y"] + last["height"] <= shell["y"] + shell["height"] + 0.5
    assert shell["x"] >= 0 and shell["x"] + shell["width"] <= width
    assert overflow(page) <= 0


def test_mobile_history_lives_in_a_drawer_opened_by_the_top_bar_button(live, signed_in):
    _context, page = signed_in(viewport={"width": 390, "height": 700})
    page.goto(f"{live.url}/")
    toggle = page.locator("#sidebar-toggle")
    expect(page.locator("#sidebar-history")).to_have_attribute("open", "")
    expect(page.locator("#sidebar-history > summary")).to_be_hidden()
    expect(page.locator("#sidebar")).to_be_hidden()
    toggle.focus()
    page.keyboard.press("Enter")
    expect(toggle).to_have_attribute("aria-expanded", "true")
    expect(page.locator("#history-search")).to_be_focused()
    page.keyboard.press("Escape")
    expect(toggle).to_have_attribute("aria-expanded", "false")
    expect(toggle).to_be_focused()


def test_phone_drawer_closes_when_the_large_calendar_opens(live, signed_in):
    _context, page = signed_in(viewport={"width": 390, "height": 700})
    page.goto(f"{live.url}/")
    page.locator("#sidebar-toggle").click()
    expect(page.locator("#sidebar")).to_be_visible()
    page.locator("#open-calendar-large").click()
    expect(page.locator("#large-calendar")).to_be_visible()
    expect(page.locator("#sidebar")).to_be_hidden()
    expect(page.locator("#sidebar-toggle")).to_have_attribute("aria-expanded", "false")
    expect(page.locator("#workspace")).not_to_have_attribute("inert", "")
    expect(page.locator("#calendar-title")).to_be_focused()


def test_extension_choice_opens_settings_on_the_selected_devices_tab(live, signed_in, gpu_worker):
    _context, page = signed_in(viewport={"width": 1280, "height": 800})
    mock_providers(page, live)
    page.goto(f"{live.url}/")
    page.get_by_role("button", name="Cuộc họp mới").first.click()
    page.locator("#new-meeting-extension").click()
    devices = page.get_by_role("tab", name="Thiết bị")
    expect(devices).to_have_attribute("aria-selected", "true")
    expect(devices).to_be_focused()
    expect(page.locator("#settings-panel-devices")).to_be_visible()


def test_settings_is_complete_in_english(live, signed_in, gpu_worker):
    context, page = signed_in(viewport={"width": 1280, "height": 900})
    page.evaluate("localStorage.setItem('asr-studio:lang', 'en')")
    mock_providers(page, live)
    page.goto(f"{live.url}/")
    page.get_by_role("button", name="Settings").click()
    expect(page.get_by_role("heading", name="Settings", level=2)).to_be_visible()
    text = page.locator("#connections-dialog").inner_text()
    assert VIETNAMESE.findall(text) == [], text
    for name in ("Devices", "Theme", "About"):
        page.get_by_role("tab", name=name).click()
        expect(page.get_by_role("heading", name=name, level=3)).to_be_visible()
        text = page.locator("#connections-dialog").inner_text()
        assert VIETNAMESE.findall(text) == [], text
    expect(page.locator("#settings-panel-about")).to_contain_text("Trung Nguyen")
    page.get_by_role("tab", name="ASR Model").click()
    expect(asr_rows(page)).to_have_count(4)
    expect(asr_rows(page).nth(0)).to_contain_text("Not prepared")
    expect(asr_rows(page).nth(3).locator('.asr-badge[data-kind="default"]')).to_have_text("Default")
    text = page.locator("#connections-dialog").inner_text()
    assert VIETNAMESE.findall(text) == [], text
    context.close()


@pytest.mark.parametrize("lang", ["vi", "en"])
def test_every_kicker_reads_nav_group_slash_item(live, signed_in, lang):
    _context, page = signed_in(viewport={"width": 1280, "height": 900})
    page.evaluate("lang => localStorage.setItem('asr-studio:lang', lang)", lang)
    mock_providers(page, live)
    page.goto(f"{live.url}/")
    page.get_by_role("button", name="Cài đặt" if lang == "vi" else "Settings").click()
    pairs = page.evaluate(
        """() => {
          const label = tab => [...tab.childNodes]
            .find(node => node.nodeType === Node.TEXT_NODE && node.data.trim()).data.trim();
          const key = kicker => {
            const page = kicker.closest("[data-settings-page]");
            if (page) return page.dataset.settingsPage;
            return kicker.closest(".settings-panel").id.replace("settings-panel-", "");
          };
          const kickers = document.querySelectorAll("#connections-dialog .settings-kicker");
          return [...kickers].map(kicker => {
            const tab = document.getElementById("settings-tab-" + key(kicker));
            let group = tab;
            while (group && !group.matches(".settings-nav-group")) {
              group = group.previousElementSibling;
            }
            return [
              kicker.textContent.trim(),
              group.textContent.trim() + " / " + label(tab),
              getComputedStyle(kicker).textTransform,
            ];
          });
        }"""
    )
    # Ten pages, one per nav item except the disabled Local AI; each has its own kicker.
    assert len(pairs) == 10, pairs
    assert len({actual for actual, _expected, _case in pairs}) == 10, pairs
    for actual, expected, case in pairs:
        assert actual == expected, pairs
        assert case == "uppercase", pairs
    if lang == "en":
        assert VIETNAMESE.findall(" ".join(actual for actual, *_ in pairs)) == []


@pytest.mark.parametrize("width", [1440, 1024, 768, 681], ids=str)
def test_sections_sit_left_of_the_content_and_each_shows_alone(live, signed_in, gpu_worker, width):
    _context, page = signed_in(viewport={"width": width, "height": 800})
    mock_providers(page, live)
    page.goto(f"{live.url}/")
    page.get_by_role("button", name="Cài đặt").click()
    tabs = page.locator("#settings-tabs [role=tab]:visible")
    assert [re.sub(r"\s+", " ", tab.inner_text()).strip() for tab in tabs.all()] == [
        "Tổng quan",
        "OpenAI",
        "Google Antigravity",
        "Local AI Sắp hỗ trợ",
        "Xử lý tự động",
        "ASR Model",
        "Diarization",
        "Thiết bị",
        "Chrome Extension",
        "Giao diện",
        "Giới thiệu",
    ]
    shell = page.locator(".connections-shell")
    size = shell.bounding_box()
    body = page.locator(".connections-body")
    headings = {
        "Tổng quan": ("Tổng quan", 3),
        "OpenAI": ("OpenAI", 4),
        "Google Antigravity": ("Google Antigravity", 4),
        "Xử lý tự động": ("Xử lý tự động", 3),
        "ASR Model": ("ASR Model", 3),
        "Diarization": ("Diarization", 3),
        "Thiết bị": ("Thiết bị", 3),
        "Chrome Extension": ("Chrome Extension", 3),
        "Giao diện": ("Giao diện", 3),
        "Giới thiệu": ("Giới thiệu", 3),
    }
    local = page.get_by_role("tab", name="Local AI Sắp hỗ trợ")
    expect(local).to_have_attribute("aria-disabled", "true")
    expect(local).to_be_disabled()
    if width > 680:
        page.get_by_role("tab", name="OpenAI").click()
        expect(page.locator("#settings-page-openai")).to_be_visible()
        expect(page.get_by_role("link", name="← Tổng quan")).to_be_hidden()
    for name, (heading, level) in headings.items():
        tab = page.get_by_role("tab", name=name)
        tab.click()
        expect(tab).to_have_attribute("aria-selected", "true")
        panels = page.locator("[role=tabpanel]:visible")
        expect(panels).to_have_count(1)
        expect(panels.get_by_role("heading", name=heading, level=level)).to_be_visible()
        assert shell.bounding_box() == size, name  # moving between sections never resizes it
        tab_box, content = tab.bounding_box(), body.bounding_box()
        assert tab_box["x"] + tab_box["width"] <= content["x"] + 0.5, name
        assert content["y"] <= tab_box["y"] <= content["y"] + content["height"], name
        assert overflow(page) <= 0, name

    # Only the content column scrolls.
    page.get_by_role("tab", name="ASR Model").click()
    assert body.evaluate("element => element.scrollHeight > element.clientHeight")
    assert shell.evaluate("element => element.scrollHeight <= element.clientHeight")


def test_sections_move_with_the_keyboard_and_tab_goes_into_the_content(live, signed_in):
    _context, page = signed_in(viewport={"width": 1280, "height": 800})
    page.goto(f"{live.url}/")
    page.get_by_role("button", name="Cài đặt").click()
    page.get_by_role("tab", name="Tổng quan").focus()
    for key, name in (
        ("ArrowDown", "OpenAI"),
        ("ArrowDown", "Google Antigravity"),
        ("ArrowDown", "Xử lý tự động"),
        ("ArrowDown", "ASR Model"),
        ("ArrowDown", "Diarization"),
        ("ArrowRight", "Thiết bị"),
        ("ArrowDown", "Chrome Extension"),
        ("End", "Giới thiệu"),
        ("ArrowDown", "Tổng quan"),
        ("ArrowUp", "Giới thiệu"),
        ("Home", "Tổng quan"),
        ("ArrowLeft", "Giới thiệu"),
        ("ArrowUp", "Giao diện"),
    ):
        page.keyboard.press(key)
        tab = page.get_by_role("tab", name=name)
        expect(tab).to_be_focused()
        expect(tab).to_have_attribute("aria-selected", "true")
        assert page.evaluate("getComputedStyle(document.activeElement).outlineStyle") == "solid"
    assert page.locator('#settings-tabs [role=tab][tabindex="0"]').count() == 1
    page.keyboard.press("Tab")
    expect(page.locator("#settings-panel-theme")).to_be_focused()
    assert page.evaluate("getComputedStyle(document.activeElement).outlineStyle") == "solid"
    page.keyboard.press("Tab")
    assert page.evaluate("document.activeElement.name") == "settings-language"


def test_tab_reaches_a_section_that_holds_no_control(live, signed_in):
    _context, page = signed_in(viewport={"width": 1280, "height": 800})
    page.route(f"{live.url}/api/asr-models", lambda route: route.fulfill(json={"asr_models": []}))
    page.goto(f"{live.url}/")
    page.get_by_role("button", name="Cài đặt").click()
    page.get_by_role("tab", name="ASR Model").click()
    expect(page.locator("#asr-status")).to_contain_text("Máy chủ không trả về model nào")
    page.keyboard.press("Tab")
    expect(page.locator("#settings-panel-asr")).to_be_focused()
    assert page.evaluate("getComputedStyle(document.activeElement).outlineStyle") == "solid"


def test_in_forced_colors_only_the_selected_section_draws_a_border(live, signed_in):
    _context, page = signed_in(viewport={"width": 1280, "height": 800})
    page.emulate_media(forced_colors="active")
    page.goto(f"{live.url}/")
    page.get_by_role("button", name="Cài đặt").click()
    color = "element => getComputedStyle(element).borderTopColor"
    selected = page.get_by_role("tab", name="Tổng quan").evaluate(color)
    canvas = page.locator(".connections-shell").evaluate("e => getComputedStyle(e).backgroundColor")
    for name in ("ASR Model", "Thiết bị", "Giao diện", "Giới thiệu"):
        assert page.get_by_role("tab", name=name).evaluate(color) == canvas, name
    assert selected != canvas


def test_a_disconnected_provider_hides_what_only_an_account_can_use(live, signed_in):
    _context, page = signed_in(viewport={"width": 1280, "height": 800})
    page.goto(f"{live.url}/")
    click_launcher(page, "#launcher-chatgpt", online=False)
    expect(page.locator("#connection-state-badge")).to_have_text("Chưa kết nối")
    expect(page.locator("#antigravity-badge")).to_have_text("Chưa kết nối")
    expect(page.get_by_role("heading", name="OpenAI", level=4)).to_be_visible()
    expect(page.locator("#connection-account-details")).to_have_attribute("open", "")
    expect(page.locator("#connection-ledger")).to_be_hidden()
    # The native disclosure marker hangs left of the content edge; the summary draws its own.
    summary = page.locator("#connection-account-details > summary")
    assert summary.evaluate("e => getComputedStyle(e).listStyleType") == "none"
    expect(page.locator("#connection-verification-section")).to_be_hidden()
    expect(page.locator("#connection-sign-in")).to_be_visible()
    page.keyboard.press("Escape")
    click_launcher(page, "#launcher-antigravity", online=False)
    expect(page.locator("#antigravity-account-details")).to_have_attribute("open", "")
    expect(page.locator("#antigravity-ledger")).to_be_hidden()
    expect(page.locator("#antigravity-verification-section")).to_be_hidden()
    expect(page.locator("#antigravity-sign-in")).to_be_visible()
    # A disconnect whose remote revocation is unconfirmed sends the user to this page.
    page.keyboard.press("Escape")
    click_launcher(page, "#launcher-chatgpt", online=False)
    expect(page.locator(".connection-usage-link")).to_be_visible()


def test_the_open_section_has_focus_so_arrows_work_at_once(live, signed_in):
    _context, page = signed_in(viewport={"width": 1280, "height": 800})
    page.goto(f"{live.url}/")
    page.get_by_role("button", name="Cài đặt").focus()
    page.keyboard.press("Enter")
    expect(page.get_by_role("tab", name="Tổng quan")).to_be_focused()
    page.keyboard.press("ArrowDown")
    expect(page.get_by_role("tab", name="OpenAI")).to_be_focused()
    orientation = page.locator("#settings-tabs")
    expect(orientation).to_have_attribute("aria-orientation", "vertical")
    page.set_viewport_size({"width": 390, "height": 700})
    expect(orientation).to_have_attribute("aria-orientation", "horizontal")


def test_settings_breakpoint_change_reconciles_tabs_selection_and_arrows(live, signed_in):
    _context, page = signed_in(viewport={"width": 1280, "height": 800})
    page.goto(f"{live.url}/")
    page.get_by_role("button", name="Cài đặt").click()
    page.get_by_role("tab", name="OpenAI").click()
    expect(page.get_by_role("tab", name="OpenAI")).to_have_attribute("aria-selected", "true")

    page.set_viewport_size({"width": 390, "height": 700})
    expect(page.locator("#settings-tabs")).to_have_attribute("aria-orientation", "horizontal")
    page.wait_for_timeout(100)
    visible = page.locator("#settings-tabs [role=tab]:visible")
    assert [re.sub(r"\s+", " ", tab.inner_text()).strip() for tab in visible.all()] == [
        "Tổng quan",
        "Xử lý tự động",
        "ASR Model",
        "Diarization",
        "Thiết bị",
        "Chrome Extension",
        "Giao diện",
        "Giới thiệu",
    ]
    ai = page.get_by_role("tab", name="Tổng quan")
    expect(ai).to_have_attribute("aria-selected", "true")
    expect(ai).to_have_attribute("tabindex", "0")
    expect(ai).to_have_attribute("aria-controls", "settings-panel-ai")
    expect(page.locator("#settings-panel-ai")).to_have_attribute(
        "aria-labelledby", "settings-tab-ai"
    )
    ai.focus()
    page.keyboard.press("ArrowRight")
    expect(page.get_by_role("tab", name="Xử lý tự động")).to_be_focused()
    expect(page.get_by_role("tab", name="Xử lý tự động")).to_have_attribute("aria-selected", "true")
    page.keyboard.press("ArrowRight")
    expect(page.get_by_role("tab", name="ASR Model")).to_be_focused()

    page.set_viewport_size({"width": 1280, "height": 800})
    expect(page.locator("#settings-tabs")).to_have_attribute("aria-orientation", "vertical")
    page.wait_for_timeout(100)
    visible = page.locator("#settings-tabs [role=tab]:visible")
    assert [re.sub(r"\s+", " ", tab.inner_text()).strip() for tab in visible.all()] == [
        "Tổng quan",
        "OpenAI",
        "Google Antigravity",
        "Local AI Sắp hỗ trợ",
        "Xử lý tự động",
        "ASR Model",
        "Diarization",
        "Thiết bị",
        "Chrome Extension",
        "Giao diện",
        "Giới thiệu",
    ]
    asr = page.get_by_role("tab", name="ASR Model")
    expect(asr).to_have_attribute("aria-selected", "true")
    expect(asr).to_have_attribute("aria-controls", "settings-panel-asr")
    expect(page.locator("#settings-panel-asr")).to_have_attribute(
        "aria-labelledby", "settings-tab-asr"
    )
    asr.focus()
    page.keyboard.press("ArrowLeft")
    expect(page.get_by_role("tab", name="Xử lý tự động")).to_be_focused()
    expect(page.get_by_role("tab", name="Xử lý tự động")).to_have_attribute("aria-selected", "true")


def test_settings_breakpoint_reconciles_focus_for_layout_only_controls(live, signed_in):
    _context, page = signed_in(viewport={"width": 390, "height": 700})
    page.goto(f"{live.url}/")
    page.get_by_role("button", name="Cài đặt").click()
    page.get_by_role("tab", name="Tổng quan").click()
    page.get_by_role("button", name=re.compile(r"^OpenAI:")).click()

    back_link = page.get_by_role("link", name="← Tổng quan")
    expect(back_link).to_be_visible()
    back_link.focus()
    expect(back_link).to_be_focused()
    page.set_viewport_size({"width": 1280, "height": 700})
    expect(page.get_by_role("tab", name="OpenAI")).to_be_focused()

    openai_tab = page.get_by_role("tab", name="OpenAI")
    openai_tab.focus()
    page.set_viewport_size({"width": 390, "height": 700})
    expect(page.get_by_role("tab", name="Tổng quan")).to_be_focused()

    sign_in = page.locator("#connection-sign-in")
    sign_in.focus()
    expect(sign_in).to_be_focused()
    page.set_viewport_size({"width": 1280, "height": 700})
    expect(sign_in).to_be_focused()


def test_provider_overview_keeps_focused_destination_during_status_read(browser_runtime):
    live, browser = browser_runtime
    context, page, api = signed_in_page(browser, live, viewport={"width": 1280, "height": 800})
    held = []

    def hold_first_provider_read(route):
        if held or route.request.method != "GET":
            route.fallback()
        else:
            held.append(route)

    page.context.route(f"{live.url}/api/providers", hold_first_provider_read)
    page.get_by_role("button", name="Cài đặt").click()
    for _ in range(100):
        if held:
            break
        page.wait_for_timeout(20)
    assert held, "the dialog never started a provider status read"

    destination = page.get_by_role("button", name=re.compile(r"^OpenAI:"))
    destination.focus()
    expect(destination).to_be_focused()
    api.preferences = {
        "provider": "chatgpt",
        "models": {"chatgpt": "gpt-6.1-sol"},
        "reasoning_effort": "high",
    }
    held[0].fulfill(
        json={
            "providers": [
                {
                    "id": "chatgpt",
                    "status": "connected",
                    "account": {"label": "Tài khoản kiểm thử"},
                    "connection_version": 2,
                    "verification": None,
                },
                {
                    "id": "antigravity",
                    "status": "disconnected",
                    "account": None,
                    "connection_version": 0,
                    "verification": None,
                },
            ]
        }
    )
    expect(destination).to_contain_text("Đã kết nối", timeout=5000)
    expect(destination).to_be_focused()
    expect(destination).to_have_attribute("aria-label", re.compile("Đã kết nối"))
    context.close()


def test_selected_choices_differ_by_more_than_colour_and_columns_are_even(live, signed_in):
    _context, page = signed_in(viewport={"width": 1280, "height": 800})
    page.emulate_media(reduced_motion="reduce")  # reads final colours, not a 150ms transition
    page.goto(f"{live.url}/")
    open_section(page, "Giao diện")
    border = "e => getComputedStyle(e).borderTopColor"
    weight = "e => getComputedStyle(e).fontWeight"
    selected = page.get_by_role("tab", name="Giao diện")
    plain = page.get_by_role("tab", name="Giới thiệu")
    page.wait_for_timeout(50)  # even a reduced transition settles only on the next frame
    assert selected.evaluate(border) != plain.evaluate(border)
    assert int(selected.evaluate(weight)) >= int(plain.evaluate(weight)) + 100
    modes = page.locator("#settings-panel-theme fieldset").nth(1).locator("label")
    widths = {round(label.bounding_box()["width"]) for label in modes.all()}
    assert len(widths) == 1, widths
    checked = modes.first
    other = modes.nth(1)
    assert checked.evaluate(border) != other.evaluate(border)
    page.get_by_role("radio", name="Theo hệ thống").focus()
    page.keyboard.press("ArrowRight")
    ring = "e => getComputedStyle(e).outlineStyle"
    assert other.evaluate(ring) == "solid"


def test_display_mode_options_match_the_language_options_with_the_icon_beside_the_label(
    live, signed_in
):
    _context, page = signed_in(viewport={"width": 1280, "height": 800})
    page.goto(f"{live.url}/")
    open_section(page, "Giao diện")
    fieldsets = page.locator("#settings-panel-theme fieldset")
    language = fieldsets.nth(0).locator("label").all()
    modes = fieldsets.nth(1).locator("label").all()
    assert len(modes) == 3
    reference = language[0].bounding_box()
    boxes = [mode.bounding_box() for mode in modes]
    heights = {round(box["height"]) for box in boxes}
    assert heights == {round(reference["height"])}, (boxes, reference)
    assert len({round(box["width"]) for box in boxes}) == 1, boxes
    assert len({round(box["y"]) for box in boxes}) == 1, boxes  # three equal columns
    style = """e => {
      const c = getComputedStyle(e);
      return [c.paddingLeft, c.borderTopWidth, c.borderTopLeftRadius];
    }"""
    assert modes[0].evaluate(style) == language[0].evaluate(style)
    for mode in modes:
        icon = mode.locator("svg").bounding_box()
        text = mode.locator("span").bounding_box()
        box = mode.bounding_box()
        assert icon["x"] + icon["width"] <= text["x"], (icon, text)  # icon left of label
        assert abs(icon["y"] + icon["height"] / 2 - (box["y"] + box["height"] / 2)) <= 1.5
        assert 15 <= icon["width"] <= 18
        assert 7 <= text["x"] - (icon["x"] + icon["width"]) <= 11  # 8-10px gap
        assert mode.locator("input").bounding_box()["x"] < icon["x"]  # visible radio, like Language


def test_each_opener_lands_on_its_provider_page_and_a_new_section_starts_at_its_top(
    live, signed_in
):
    _context, page = signed_in(viewport={"width": 1280, "height": 700})
    mock_providers(page, live)  # both online: only online providers have a launcher
    page.goto(f"{live.url}/")
    gear = page.get_by_role("button", name="Cài đặt")
    ai = page.get_by_role("tab", name="Tổng quan")
    body = page.locator(".connections-body")

    open_section(page, "Giới thiệu")
    page.keyboard.press("Escape")
    gear.click()
    expect(ai).to_have_attribute("aria-selected", "true")
    body.evaluate("element => { element.scrollTop = element.scrollHeight; }")
    page.get_by_role("tab", name="ASR Model").click()
    assert body.evaluate("element => element.scrollTop") == 0
    page.get_by_role("tab", name="Giới thiệu").click()
    page.keyboard.press("Escape")

    # From another section, Google lands on its own provider sub-item.
    page.locator("#launcher-antigravity").click()
    expect(page.get_by_role("tab", name="Google Antigravity")).to_have_attribute(
        "aria-selected", "true"
    )
    expect(page.locator("#antigravity-title")).to_be_focused()
    expect(page.locator("#antigravity-title")).to_be_in_viewport()
    page.keyboard.press("Escape")
    expect(page.locator("#launcher-antigravity")).to_be_focused()
    page.locator("#launcher-chatgpt").click()
    expect(page.get_by_role("tab", name="OpenAI")).to_have_attribute("aria-selected", "true")
    expect(page.locator("#connection-section-title")).to_be_focused()
    assert body.evaluate("element => element.scrollTop") == 0


def test_display_mode_shows_what_is_in_use_and_follows_every_other_way_of_changing_it(
    live, signed_in
):
    context, page = signed_in(viewport={"width": 1280, "height": 800})
    page.emulate_media(color_scheme="light")
    page.goto(f"{live.url}/")
    root = page.locator("html")
    stored = "localStorage.getItem('asr-studio:theme')"
    system = page.get_by_role("radio", name="Theo hệ thống")
    light = page.get_by_role("radio", name="Sáng")
    dark = page.get_by_role("radio", name="Tối")

    open_section(page, "Giao diện")
    expect(system).to_be_checked()
    expect(root).to_have_attribute("data-theme", "light")

    dark.check()
    expect(root).to_have_attribute("data-theme", "dark")
    assert page.evaluate(stored) == "dark"

    page.reload()
    expect(page.locator("#connections-dialog")).to_be_hidden()  # only a language change reopens it
    expect(root).to_have_attribute("data-theme", "dark")

    # The sidebar toggle changes it from outside the dialog.
    page.locator(".sidebar-masthead [data-theme-toggle]").click()
    expect(root).to_have_attribute("data-theme", "light")
    open_section(page, "Giao diện")
    expect(light).to_be_checked()

    # Back to the system default: nothing stored, and it follows the OS again.
    system.check()
    assert page.evaluate(stored) is None
    page.emulate_media(color_scheme="dark")
    expect(root).to_have_attribute("data-theme", "dark")
    expect(system).to_be_checked()

    # Another tab of the same browser.
    other = context.new_page()
    other.goto(f"{live.url}/")
    open_section(other, "Giao diện")
    other.get_by_role("radio", name="Sáng").check()
    expect(light).to_be_checked()
    expect(root).to_have_attribute("data-theme", "light")
    other.close()


def test_language_choice_reloads_into_settings_at_theme_once(live, signed_in):
    _context, page = signed_in(viewport={"width": 1280, "height": 800})
    page.goto(f"{live.url}/")
    dialog = page.locator("#connections-dialog")
    root = page.locator("html")
    open_section(page, "Giao diện")
    expect(page.get_by_role("radio", name="Tiếng Việt")).to_be_checked()

    with page.expect_navigation():
        page.get_by_role("radio", name="English").check()
    expect(root).to_have_attribute("lang", "en")
    expect(dialog).to_be_visible()
    expect(page.get_by_role("tab", name="Theme")).to_have_attribute("aria-selected", "true")
    english = page.get_by_role("radio", name="English")
    expect(english).to_be_checked()
    expect(english).to_be_focused()
    expect(page.get_by_role("radio", name="Vietnamese")).not_to_be_checked()
    page.keyboard.press("Escape")
    expect(dialog).to_be_hidden()
    expect(page.get_by_role("button", name="Settings")).to_be_focused()

    # It reopens once: a later reload is an ordinary page load.
    assert page.evaluate("sessionStorage.getItem('asr-studio:settings-section')") is None
    page.reload()
    expect(root).to_have_attribute("lang", "en")
    expect(dialog).to_be_hidden()

    # The sidebar toggle changes it from outside, and does not open Settings.
    with page.expect_navigation():
        page.locator(".sidebar-masthead [data-lang-toggle]").click()
    expect(root).to_have_attribute("lang", "vi")
    expect(dialog).to_be_hidden()
    open_section(page, "Giao diện")
    expect(page.get_by_role("radio", name="Tiếng Việt")).to_be_checked()


def test_language_choice_keeps_the_page_language_when_it_cannot_be_stored(live, signed_in):
    _context, page = signed_in(viewport={"width": 1280, "height": 800})
    page.add_init_script(
        "const setItem = Storage.prototype.setItem;"
        "Storage.prototype.setItem = function (key, value) {"
        "  if (key === 'asr-studio:lang') throw new Error('blocked');"
        "  return setItem.call(this, key, value);"
        "};"
    )
    page.goto(f"{live.url}/")
    open_section(page, "Giao diện")
    page.evaluate("window.notReloaded = true")
    page.get_by_role("radio", name="English").click()
    expect(page.get_by_role("radio", name="Tiếng Việt")).to_be_checked()
    assert page.evaluate("window.notReloaded") is True
    assert page.evaluate("sessionStorage.getItem('asr-studio:settings-section')") is None
    expect(page.locator("html")).to_have_attribute("lang", "vi")


def test_language_still_applies_when_the_return_to_settings_cannot_be_stored(live, signed_in):
    _context, page = signed_in(viewport={"width": 1280, "height": 800})
    page.add_init_script(
        "const setItem = Storage.prototype.setItem;"
        "Storage.prototype.setItem = function (key, value) {"
        "  if (key === 'asr-studio:settings-section') throw new Error('blocked');"
        "  return setItem.call(this, key, value);"
        "};"
    )
    page.goto(f"{live.url}/")
    open_section(page, "Giao diện")
    with page.expect_navigation():
        page.get_by_role("radio", name="English").click()  # check() would wait on the closed dialog
    expect(page.locator("html")).to_have_attribute("lang", "en")
    expect(page.locator("#connections-dialog")).to_be_hidden()


def test_about_names_the_software_its_real_version_and_the_developer(live, signed_in):
    context, page = signed_in(viewport={"width": 375, "height": 800})
    page.goto(f"{live.url}/")
    repository_url = "https://github.com/nguyencanhtrung/asr-studio"
    page.locator("#sidebar-toggle").click()  # the footer links live in the phone drawer
    footer_repo = page.get_by_role("link", name="Mã nguồn ASR Studio trên GitHub")
    expect(footer_repo).to_be_visible()
    expect(footer_repo).to_have_attribute("href", repository_url)
    footer_version = page.get_by_role("link", name=f"Version {__version__}")
    expect(footer_version).to_be_visible()
    expect(footer_version).to_have_attribute("href", f"{repository_url}/releases")
    page.keyboard.press("Escape")
    open_section(page, "Giới thiệu")
    panel = page.locator("#settings-panel-about")
    expect(panel).to_contain_text("ASR Studio chép lời và tạo notes riêng tư")
    assert "Mô hình" not in panel.text_content()
    assert "ghi chú cuộc họp" not in panel.text_content()
    expect(panel).to_contain_text("Nguyễn Cảnh Trung")
    expect(page.locator("#settings-version")).to_have_text(__version__)
    expect(page.locator("#settings-version")).to_have_attribute(
        "href", f"{repository_url}/releases"
    )
    expect(panel.get_by_role("link", name="nguyencanhtrung/asr-studio")).to_have_attribute(
        "href", repository_url
    )
    link = panel.get_by_role("link", name="bibo.id.vn")
    assert link.get_attribute("href") == "https://bibo.id.vn"
    assert link.get_attribute("target") == "_blank"
    assert {"noopener", "noreferrer"} <= set(link.get_attribute("rel").split())

    context.route("https://bibo.id.vn/**", lambda route: route.fulfill(body="site"))
    with context.expect_page() as opened:
        link.click()
    assert opened.value.url.rstrip("/") == "https://bibo.id.vn"
    expect(page.locator("#connections-dialog")).to_be_visible()


def test_provider_settings_use_model_and_notes_copy(live, signed_in):
    _context, page = signed_in(viewport={"width": 1280, "height": 800})
    page.goto(f"{live.url}/")
    page.get_by_role("button", name="Cài đặt").click()

    page.get_by_role("button", name=re.compile(r"^OpenAI:")).click()
    model_section = page.locator("#connection-model-section")
    assert model_section.get_attribute("aria-label") == "Model notes"
    expect(page.locator("#connection-model-section label[for='connection-model']")).to_have_text(
        "Model dùng cho notes"
    )
    # One label per field: no heading repeats it.
    expect(model_section.get_by_role("heading", include_hidden=True)).to_have_count(0)
    # The default provider is disconnected. Wait for that settled state before checking its
    # placeholder instead of observing the transient DOM loading option.
    expect(page.locator("#connection-state-badge")).to_have_text("Chưa kết nối")
    expect(page.locator("#connection-model")).to_contain_text("Kết nối ChatGPT để tải model")
    expect(page.locator("#connection-effort")).to_contain_text("Mặc định của model")
    expect(page.locator("#connection-model-section label[for='connection-effort']")).to_have_text(
        "Mức suy luận"
    )

    page.get_by_role("tab", name="Tổng quan").click()
    page.get_by_role("button", name=re.compile(r"^Google Antigravity:")).click()
    model_section = page.locator("#antigravity-model-section")
    assert model_section.get_attribute("aria-label") == "Model notes"
    expect(model_section.get_by_role("heading", include_hidden=True)).to_have_count(0)
    expect(page.locator("#antigravity-model-section label[for='antigravity-model']")).to_have_text(
        "Model dùng cho notes"
    )
    expect(page.locator("#antigravity-model-section label[for='antigravity-effort']")).to_have_text(
        "Mức suy luận"
    )
    assert "Mô hình" not in page.locator("#settings-page-openai").text_content()
    assert "ghi chú cuộc họp" not in page.locator("#settings-page-openai").text_content()


def test_settings_heading_levels_and_provider_titles_use_the_two_sans_roles(live, signed_in):
    _context, page = signed_in(viewport={"width": 1280, "height": 800})
    page.goto(f"{live.url}/")
    page.get_by_role("button", name="Cài đặt").click()

    page.get_by_role("tab", name="Thiết bị").click()
    page_title = page.get_by_role("heading", name="Thiết bị", level=3)
    group_titles = page.locator("#settings-panel-devices").get_by_role("heading", level=4)
    assert page_title.evaluate(
        "e => [getComputedStyle(e).fontSize, getComputedStyle(e).fontWeight]"
    ) == [
        "38px",  # prototype page title: clamp(29px, 3vw, 38px)
        "500",
    ]
    assert {
        tuple(values)
        for values in group_titles.evaluate_all(
            "items => items.map("
            "e => [getComputedStyle(e).fontSize, getComputedStyle(e).fontWeight])"
        )
    } == {("14px", "700")}  # prototype card title

    # Every panel starts with its mono kicker above the serif title.
    title_top = page.locator("#settings-panel-devices .settings-kicker").evaluate(
        "e => e.getBoundingClientRect().top"
    )
    page.get_by_role("tab", name="Tổng quan").click()
    page.get_by_role("button", name=re.compile(r"^OpenAI:")).click()
    provider_title = page.locator("#connection-section-title")
    # Provider pages open with the page header (kicker, title, lede), then the bordered
    # card; keep the heading inside the card's padding rather than flush with the edge.
    header_bottom = page.locator("#settings-page-openai .settings-page-header").evaluate(
        "e => e.getBoundingClientRect().bottom"
    )
    assert page.locator("#settings-page-openai .settings-page-header h3").inner_text() == "OpenAI"
    card = provider_title.evaluate(
        """title => {
          const card = title.closest('.connection-section');
          const box = card.getBoundingClientRect();
          const heading = title.getBoundingClientRect();
          const style = getComputedStyle(card);
          return {
            top: box.top, bottom: box.bottom,
            titleTop: heading.top, titleBottom: heading.bottom,
            paddingTop: parseFloat(style.paddingTop),
            paddingBottom: parseFloat(style.paddingBottom),
            borders: ['Top', 'Right', 'Bottom', 'Left'].map(
              side => parseFloat(style[`border${side}Width`])
            ),
          };
        }"""
    )
    assert title_top < header_bottom <= card["top"] <= header_bottom + 32, card
    assert all(width > 0 for width in card["borders"]), card
    assert card["paddingTop"] > 0, card
    assert card["titleTop"] >= card["top"] + card["borders"][0] + card["paddingTop"] - 1, card
    assert card["titleBottom"] <= card["bottom"] - card["borders"][2] - card["paddingBottom"] + 1, (
        card
    )
    assert provider_title.evaluate(
        "e => [getComputedStyle(e).fontSize, getComputedStyle(e).fontWeight]"
    ) == [
        "14px",
        "700",
    ]


def test_automatic_processing_provider_status_is_not_repeated(live, signed_in):
    _context, page = signed_in(viewport={"width": 1280, "height": 800})
    page.goto(f"{live.url}/")
    open_section(page, "Xử lý tự động")
    sentence = (
        "Không chọn provider notes. Transcript có thể hoàn tất; notes sẽ chờ đến khi "
        "bạn chọn provider."
    )
    expect(page.locator("#automatic-preferences-provider-help")).to_have_text(sentence)
    expect(page.locator("#automatic-preferences-notice")).to_have_text("")
    assert page.locator("#automatic-preferences-form").inner_text().count(sentence) == 1


def test_visual_capture_rejects_the_existing_loading_processing_fixture(
    browser_runtime, monkeypatch
):
    """Network idle and visible chrome are insufficient while the workflow read is pending."""
    live, browser = browser_runtime
    api = MockProviderApi()
    api.status = "connected"
    api.antigravity_status = "connected"
    api.preferences = {
        "provider": "chatgpt",
        "models": {"chatgpt": "gpt-6.1-sol"},
        "reasoning_effort": "high",
    }
    workflow_read_entered = threading.Event()
    workflow_read_released = threading.Event()
    original_processing_preferences = processing_routes.processing_preferences

    def hold_workflow_read(*args, **kwargs):
        workflow_read_entered.set()
        if not workflow_read_released.wait(timeout=30):
            raise AssertionError("controlled workflow read barrier was not released")
        return original_processing_preferences(*args, **kwargs)

    context, page, _ = signed_in_page(
        browser, live, api=api, color_scheme="light", viewport={"width": 1440, "height": 900}
    )
    try:
        page.evaluate('(lang) => localStorage.setItem("asr-studio:lang",lang)', "vi")
        page.reload()
        page.wait_for_load_state("networkidle", timeout=10_000)
        # The initial workflow read owns the form's loading state. Hold it before
        # Settings opens so no draft can settle before the old capture prerequisites.
        monkeypatch.setattr(processing_routes, "processing_preferences", hold_workflow_read)
        page.locator("#settings-open").click()
        for section in ("ai", "openai", "antigravity", "processing"):
            if section in ("openai", "antigravity"):
                page.locator("#settings-tab-ai").click()
                page.locator(f"#provider-overview-list button[data-settings-tab={section}]").click()
            else:
                page.locator(f"#settings-tab-{section}").click()
            panel = "ai" if section in ("ai", "openai", "antigravity") else section
            expect(page.locator(f"#settings-panel-{panel}")).to_be_visible()
            page.evaluate("document.fonts.ready")
            page.wait_for_load_state("networkidle", timeout=10_000)
            if section != "processing":
                continue
            assert workflow_read_entered.wait(timeout=5), (
                "processing workflow read did not enter barrier"
            )
            form = page.locator("#automatic-preferences-form")
            # These are exactly the old capture prerequisites: the panel is visible,
            # fonts are ready and network idle has been observed, but the real workflow
            # read has not yet supplied a draft.
            expect(form).to_have_attribute("aria-busy", "true")
            expect(page.locator("#automatic-preferences-asr-owner")).to_have_attribute(
                "data-state", "loading"
            )
            expect(form.get_by_role("combobox")).to_have_count(3)
            for control in form.get_by_role("combobox").all():
                expect(control).to_be_disabled()
            with pytest.raises(PlaywrightTimeoutError):
                wait_for_processing_capture_ready(page, timeout=1)
            with page.expect_response(
                lambda response: (
                    response.url.endswith("/api/processing-preferences")
                    and response.request.method == "GET"
                )
            ) as released_response:
                workflow_read_released.set()
            assert released_response.value.status == 200
            # A successful real response, rather than a timeout/error, settles the
            # clean form. Its unavailable-worker warning is an explicit terminal state.
            wait_for_processing_capture_ready(page)
            expect(page.locator("#automatic-preferences-version")).to_have_attribute(
                "data-state", "ready"
            )
            expect(page.locator("#automatic-preferences-asr-owner")).to_have_attribute(
                "data-state", "warning"
            )
            expect(page.locator("#automatic-preferences-asr-owner")).to_contain_text(
                "worker chưa sẵn sàng"
            )
            expect(page.locator("#automatic-preferences-error")).to_be_hidden()
            # The same predicate also accepts the already-settled state.
            wait_for_processing_capture_ready(page)
            break
    finally:
        workflow_read_released.set()
        context.close()


def test_provider_overview_secondary_lines_share_one_line_height(live, signed_in):
    _context, page = signed_in(viewport={"width": 390, "height": 640})
    page.goto(f"{live.url}/")
    open_section(page, "Tổng quan")
    overview = page.get_by_role("list", name="Các nhà cung cấp AI")
    antigravity = overview.get_by_role("button", name=re.compile(r"^Google Antigravity:")).locator(
        ".provider-overview-status"
    )
    openai = overview.get_by_role("button", name=re.compile(r"^OpenAI:"))
    model = openai.locator(".provider-overview-model")
    status = openai.locator(".provider-overview-status")
    expect(antigravity).to_be_visible()
    expect(model).to_be_visible()
    expect(status).to_be_visible()
    line_box_height = """element => {
      const range = document.createRange();
      range.selectNodeContents(element);
      return range.getClientRects()[0].height;
    }"""
    # Status chips share one line height; the model line is its own mono line under them.
    assert abs(antigravity.evaluate(line_box_height) - status.evaluate(line_box_height)) <= 0.5
    assert model.evaluate(line_box_height) >= antigravity.evaluate(line_box_height) - 0.5


@pytest.mark.parametrize("width", [390, 360, 320], ids=str)
def test_phone_sections_become_a_row_above_the_content(live, signed_in, gpu_worker, width):
    _context, page = signed_in(viewport={"width": width, "height": 640})
    mock_providers(page, live)
    page.goto(f"{live.url}/")
    page.get_by_role("button", name="Cài đặt").click()
    shell = page.locator(".connections-shell").bounding_box()
    body = page.locator(".connections-body")

    visible_tabs = page.locator("#settings-tabs [role=tab]:visible")
    assert [re.sub(r"\s+", " ", tab.inner_text()).strip() for tab in visible_tabs.all()] == SECTIONS
    expect(page.locator("#settings-tab-local")).to_be_hidden()
    page.get_by_role("tab", name="Tổng quan").click()
    expect(page.locator("#provider-overview-list").get_by_role("button")).to_have_count(2)
    expect(page.locator("#provider-overview-list [aria-disabled=true]")).to_have_count(1)
    page.get_by_role("button", name=re.compile(r"^OpenAI:")).click()
    expect(page.get_by_role("tab", name="Tổng quan")).to_have_attribute("aria-selected", "true")
    expect(page.locator("#settings-page-openai")).to_be_visible()
    expect(page.get_by_role("link", name="← Tổng quan")).to_be_visible()
    expect(page.locator("#connection-section-title")).to_be_focused()
    assert overflow(page) <= 0
    page.get_by_role("link", name="← Tổng quan").click()
    expect(page.locator("#settings-provider-overview")).to_be_visible()

    # Both sections are longer than the column here, so a kept scroll would really show.
    page.get_by_role("tab", name="ASR Model").click()
    expect(asr_rows(page)).to_have_count(4)
    body.evaluate("element => { element.scrollTop = element.scrollHeight; }")
    assert body.evaluate("element => element.scrollTop") > 0
    page.get_by_role("tab", name="Tổng quan").click()
    assert body.evaluate("element => element.scrollTop") == 0

    for name in SECTIONS:
        tab = page.get_by_role("tab", name=name)
        tab.click()
        box, content = tab.bounding_box(), body.bounding_box()
        assert box["y"] + box["height"] <= content["y"] + 0.5, name
        assert shell["x"] <= box["x"] and box["x"] + box["width"] <= shell["x"] + shell["width"], (
            name,
            box,
            shell,
        )
        assert box["height"] >= 44, name
        assert tab.evaluate("element => element.scrollWidth <= element.clientWidth"), name
        assert body.evaluate("element => element.scrollWidth <= element.clientWidth"), name
        assert overflow(page) <= 0, name
    # The prepare command takes the full width with Copy under it, styled like other buttons.
    page.get_by_role("tab", name="ASR Model").click()
    large = asr_rows(page).nth(0)
    command, copy = large.locator("textarea"), large.get_by_role("button", name="Sao chép")
    assert command.evaluate(
        "e => e.scrollHeight <= e.clientHeight && e.scrollWidth <= e.clientWidth"
    )
    area, button = command.bounding_box(), copy.bounding_box()
    assert area["y"] + area["height"] <= button["y"], (area, button)
    assert copy.evaluate("e => getComputedStyle(e).fontWeight") == "600"

    # Every section is one pill in a single row that scrolls sideways.
    rows = {
        round(tab.bounding_box()["y"])
        for tab in page.locator("#settings-tabs [role=tab]:visible").all()
    }
    assert len(rows) == 1, rows
    assert page.locator("#settings-tabs").evaluate("e => e.scrollWidth > e.clientWidth")
    page.get_by_role("tab", name="Giao diện").click()
    for radio in page.locator("#settings-panel-theme label").all():
        label = radio.bounding_box()
        assert label["x"] + label["width"] <= shell["x"] + shell["width"]


def test_cached_update_shows_host_command_and_offline_hides_it(signed_in, tmp_path, monkeypatch):
    _, page = signed_in()
    monkeypatch.setenv("ASR_UPDATE_DIR", str(tmp_path))
    (tmp_path / "release.json").write_text('{"tag":"v99.0.0"}')
    (tmp_path / "mode").write_text("online")
    page.reload()
    banner = page.locator("#server-update")
    expect(banner).to_be_visible()
    expect(banner).to_contain_text("v99.0.0")
    expect(banner).to_contain_text("./scripts/update.sh --apply")
    (tmp_path / "mode").write_text("offline")
    page.reload()
    expect(banner).to_be_hidden()


def test_provider_tab_keeps_no_stuck_focus_ring_and_phone_row_lists_every_section(
    live, signed_in, gpu_worker
):
    _context, page = signed_in(viewport={"width": 1440, "height": 800})
    mock_providers(page, live)
    page.goto(f"{live.url}/")
    page.get_by_role("button", name="Cài đặt").click()
    page.get_by_role("tab", name="Chrome Extension").click()
    expect(page.locator("#settings-panel-extension .extension-steps li")).to_have_count(5)
    page.locator("#settings-panel-extension").get_by_role("button", name="Mở mục Thiết bị").click()
    expect(page.get_by_role("tab", name="Thiết bị")).to_have_attribute("aria-selected", "true")
    # Selecting by mouse leaves no ring on an unselected tab.
    assert page.evaluate(
        "document.activeElement.getAttribute('role') !== 'tab'"
        " || document.activeElement.getAttribute('aria-selected') === 'true'"
    )
    expect(page.get_by_role("tab", name="Diarization")).to_be_visible()
    page.set_viewport_size({"width": 390, "height": 700})
    expect(page.locator("#settings-tabs")).to_have_attribute("aria-orientation", "horizontal")
    expect(page.locator("#settings-tabs [role=tab]:visible")).to_have_count(len(SECTIONS))
    tabs = page.locator("#settings-tabs [role=tab]:visible")
    assert [re.sub(r"\s+", " ", tab.inner_text()).strip() for tab in tabs.all()] == SECTIONS
    assert page.locator("#settings-tabs").evaluate(
        "el => el.scrollWidth > el.clientWidth && getComputedStyle(el).overflowX !== 'visible'"
    )
    assert overflow(page) <= 0


@pytest.mark.parametrize("width", [768, 700, 390, 320])
def test_display_mode_options_stay_one_line_at_phone_widths(live, signed_in, width):
    _context, page = signed_in(viewport={"width": width, "height": 800})
    page.goto(f"{live.url}/")
    open_section(page, "Giao diện")
    fieldsets = page.locator("#settings-panel-theme fieldset")
    language = fieldsets.nth(0).locator("label").all()
    modes = fieldsets.nth(1).locator("label").all()
    assert len(modes) == 3
    line = "e => parseFloat(getComputedStyle(e).fontSize)"
    reference = round(language[0].bounding_box()["height"])
    for label in [*language, *modes]:
        span = label.locator("span")
        assert span.bounding_box()["height"] <= span.evaluate(line) * 1.8, label.inner_text()
        assert round(label.bounding_box()["height"]) == reference, label.inner_text()
    assert page.evaluate("document.documentElement.scrollWidth - innerWidth") <= 0
