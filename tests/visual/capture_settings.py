"""Capture the Settings surface with synthetic fixtures to an external directory."""

import argparse
import os
import re
from pathlib import Path
from tempfile import TemporaryDirectory

from playwright.sync_api import expect, sync_playwright
from test_browser_connections import MockProviderApi, signed_in_page
from test_browser_history import LiveServer, _prepare_browser_qwen_model

from asr_studio.processing import save_processing_preferences
from asr_studio.runtime import RuntimeProfile, write_runtime_profile
from asr_studio.worker import acquire_worker_lock, write_heartbeat


def wait_for_processing_capture_ready(page, *, timeout: float = 10_000) -> None:
    """Wait for a settled Automatic processing form before capturing it."""
    page.wait_for_function(
        """() => {
          const form = document.querySelector("#automatic-preferences-form");
          const owners = [document.querySelector("#automatic-preferences-asr-owner")];
          const provider = document.querySelector("#automatic-preferences-provider");
          if (provider?.value) {
            owners.push(document.querySelector("#automatic-preferences-notes-owner"));
          }
          const controls = [...(form?.querySelectorAll("select") ?? [])];
          return form?.getAttribute("aria-busy") === "false"
            && owners.every((owner) => owner?.dataset.state
              && owner.dataset.state !== "loading"
              && owner.textContent.trim().length > 0)
            && controls.length === 3
            && controls.every((control) => !control.disabled);
        }""",
        timeout=timeout,
    )
    form = page.locator("#automatic-preferences-form")
    expect(form).to_have_attribute("aria-busy", "false")
    owner_ids = ["#automatic-preferences-asr-owner"]
    if page.locator("#automatic-preferences-provider").input_value():
        owner_ids.append("#automatic-preferences-notes-owner")
    for owner_id in owner_ids:
        owner = page.locator(owner_id)
        expect(owner).to_have_attribute("data-state", re.compile(r"^(?!loading$)\S+"))
        expect(owner).to_contain_text(re.compile(r"\S"))
    controls = form.get_by_role("combobox")
    expect(controls).to_have_count(3)
    for control in controls.all():
        expect(control).to_be_enabled()
    # The capture fixture is clean; a screenshot must never imply a pending edit.
    expect(page.locator("#automatic-preferences-save")).to_be_disabled()


def capture_settings(out: Path) -> None:
    checkout = Path(__file__).resolve().parents[2]
    if out == checkout or checkout in out.parents:
        raise ValueError("Evidence output must be outside the checkout")
    out.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix="visual-settings-") as tmp:
        live = LiveServer(Path(tmp))
        live.start()
        lock = None
        try:
            model = _prepare_browser_qwen_model(Path(tmp) / "qwen3-asr-1.7b")
            object.__setattr__(live.settings, "asr_gpu_model_path", model)
            object.__setattr__(live.settings, "asr_qwen_model_path", model)
            lock = acquire_worker_lock(live.settings.data_dir)
            assert lock is not None
            write_runtime_profile(live.settings.data_dir, RuntimeProfile("cuda", "float16", model))
            write_heartbeat(live.settings.data_dir, "idle")
            # Keep the real workflow row consistent with the provider-owner response below.
            save_processing_preferences(
                live.settings.data_dir,
                asr_choice="auto",
                asr_language="vi",
                notes_provider="chatgpt",
                notes_model="gpt-6.1-sol",
                notes_reasoning_effort="high",
                notes_output_language="en",
            )
            with sync_playwright() as pw:
                browser = pw.chromium.launch(executable_path="/usr/bin/google-chrome")
                for width, scheme, lang in (
                    (1440, "light", "vi"),
                    (1440, "dark", "en"),
                    (390, "dark", "vi"),
                    (390, "light", "en"),
                ):
                    api = MockProviderApi()
                    api.status = "connected"
                    api.antigravity_status = "connected"
                    api.preferences = {
                        "provider": "chatgpt",
                        "models": {"chatgpt": "gpt-6.1-sol"},
                        "reasoning_effort": "high",
                        "reasoning_efforts": {"chatgpt": "high", "antigravity": "high"},
                    }
                    context, page, _ = signed_in_page(
                        browser,
                        live,
                        api=api,
                        color_scheme=scheme,
                        viewport={"width": width, "height": 900},
                    )
                    page.evaluate('(lang) => localStorage.setItem("asr-studio:lang",lang)', lang)
                    page.reload()
                    page.locator("#settings-open").click()
                    for section in (
                        "ai",
                        "openai",
                        "antigravity",
                        "processing",
                        "asr",
                        "devices",
                        "theme",
                        "about",
                    ):
                        if section in ("openai", "antigravity", "processing"):
                            page.locator("#settings-tab-ai").click()
                            page.locator(
                                f"#provider-overview-list button[data-settings-tab={section}]"
                            ).click()
                        else:
                            page.locator(f"#settings-tab-{section}").click()
                        panel = "ai" if section in ("ai", "openai", "antigravity") else section
                        expect(page.locator(f"#settings-panel-{panel}")).to_be_visible()
                        if section in ("openai", "antigravity"):
                            selector = (
                                "#connection-model" if section == "openai" else "#antigravity-model"
                            )
                            expect(page.locator(selector)).to_be_enabled()
                        page.evaluate("document.fonts.ready")
                        page.wait_for_load_state("networkidle", timeout=10_000)
                        if section == "processing":
                            wait_for_processing_capture_ready(page)
                        page.screenshot(
                            path=str(out / f"{section}-{scheme}-{width}-{lang}.png"),
                            animations="disabled",
                        )
                    context.close()
                browser.close()
        finally:
            if lock is not None:
                os.close(lock)
            live.stop()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="Evidence directory outside the checkout")
    args = parser.parse_args()
    try:
        capture_settings(args.output.expanduser().resolve())
    except ValueError as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
