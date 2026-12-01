from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

import pytest
from playwright.sync_api import expect
from seeding import seed_meeting
from test_browser_history import live as live
from test_browser_history import signed_in as signed_in

ROOT = Path(__file__).parents[1]
SCRIPT = ROOT / "scripts" / "offline-smoke.py"
SPEC = importlib.util.spec_from_file_location("offline_smoke_browser_harness", SCRIPT)
assert SPEC is not None and SPEC.loader is not None
offline_smoke = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = offline_smoke
SPEC.loader.exec_module(offline_smoke)

pytestmark = pytest.mark.browser


def test_history_fixture_supports_title_edit_and_save(live, signed_in):
    meeting_title = "Offline smoke history target"
    meeting_id = seed_meeting(live.settings.data_dir, meeting_title)
    _context, page = signed_in()
    page.set_default_timeout(5_000)
    assert page.url == f"{live.url}/"

    stages: list[str] = []
    offline_smoke.open_history_meeting(page, meeting_id, on_stage=stages.append)

    assert stages == ["open_recent_list_link", "wait_for_meeting_view"]
    expect(page.locator("#meeting-title")).to_have_text(meeting_title, timeout=5_000)

    edited_title = "Offline smoke title edit saved"
    offline_smoke.edit_meeting_title(page, edited_title)
    polled_title = offline_smoke.wait_for_locator_value(
        page,
        page.locator("#meeting-title"),
        "element => element.textContent",
        predicate=lambda value: value == edited_title,
        timeout_ms=1_000,
        failure_message="Browser title locator did not return the rendered title.",
    )
    assert polled_title == edited_title
    persisted = _context.request.get(f"{live.url}/api/meetings/{meeting_id}")
    assert persisted.status == 200
    assert persisted.json()["title"] == edited_title
