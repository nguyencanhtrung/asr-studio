from __future__ import annotations

import threading
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from pathlib import Path

import pytest

from asr_studio.antigravity import (
    ANTIGRAVITY_PROVIDER_ID,
    AgyCliAdapter,
    AntigravityError,
    AntigravityProvider,
    LoginInteraction,
)


def test_agy_notes_usage_is_isolated_per_fresh_call_thread():
    adapter = AgyCliAdapter()
    barrier = threading.Barrier(2)

    def observe(value):
        adapter.last_notes_usage = {"output_tokens": value}
        barrier.wait()
        return dict(adapter.last_notes_usage)

    with ThreadPoolExecutor(max_workers=2) as executor:
        observed = list(executor.map(observe, (11, 22)))

    assert observed == [{"output_tokens": 11}, {"output_tokens": 22}]


class FakeAntigravityAdapter:
    def __init__(self, *, needs_input: bool = False) -> None:
        self.needs_input = needs_input
        self.answers: list[str] = []
        self.verify_calls: list[str] = []
        self.logout_calls = 0
        self.login_release = threading.Event()
        self.models = [
            {
                "provider": ANTIGRAVITY_PROVIDER_ID,
                "id": "gemini-3-pro-high",
                "name": "Gemini 3 Pro High",
            },
            {"provider": "google", "id": "gemini-api", "name": "Wrong provider"},
        ]

    def login(self, interaction: LoginInteraction) -> None:
        interaction.publish(
            {
                "authorization_url": "https://accounts.google.com/o/oauth2/auth?state=test",
                "instructions": "Continue in your browser.",
            }
        )
        if self.needs_input:
            interaction.publish({"input_request_id": "ui-1", "input_prompt": "Paste code"})
            self.answers.append(interaction.wait_for_answer(5))
        while not self.login_release.wait(0.01):
            if interaction.cancel_event.is_set():
                raise AntigravityError(409, "login_cancelled", "cancelled")

    def list_models(self):
        return self.models

    def verify(self, model: str, thinking_level: str = "high"):
        self.verify_calls.append(model)
        return {"ok": True}

    def logout(self):
        self.logout_calls += 1
        return True


def wait_for_status(provider: AntigravityProvider, session_id: str, expected: str) -> dict:
    deadline = time.monotonic() + 2
    while time.monotonic() < deadline:
        session = provider.login_session(session_id)
        if session["status"] == expected:
            return session
        time.sleep(0.01)
    raise AssertionError(f"session did not become {expected}")


def test_login_catalog_preference_verification_restart_and_disconnect(tmp_path):
    adapter = FakeAntigravityAdapter()
    provider = AntigravityProvider(tmp_path / "provider", adapter=adapter)
    provider.ensure()

    started = provider.start_login()
    assert started["status"] in {"pending", "connected"}
    assert started.get("authorization_url") == (
        "https://accounts.google.com/o/oauth2/auth?state=test"
    )
    adapter.login_release.set()
    wait_for_status(provider, started["id"], "connected")
    assert provider.provider_view() == {
        "id": "antigravity",
        "status": "connected",
        "account": {"label": "Google Antigravity"},
        "connection_version": 1,
        "verification": None,
        "saved_model": None,
        "reasoning_effort": "high",
    }

    catalog = provider.list_models()
    assert catalog == {
        "models": [{"id": "gemini-3-pro-high", "display_name": "Gemini 3 Pro High"}],
        "selected_model": None,
        "reasoning_effort": "high",
    }
    assert provider.set_preference("gemini-3-pro-high") == {
        "provider": "antigravity",
        "model": "gemini-3-pro-high",
        "reasoning_effort": "high",
    }
    verified = provider.verify("gemini-3-pro-high")
    assert verified["output"] == {"ok": True}
    assert adapter.verify_calls == ["gemini-3-pro-high"]

    restarted = AntigravityProvider(tmp_path / "provider", adapter=adapter)
    restarted.ensure()
    assert restarted.provider_view()["status"] == "connected"
    assert restarted.list_models()["selected_model"] == "gemini-3-pro-high"

    assert restarted.disconnect() == {
        "status": "disconnected",
        "remote_revocation_confirmed": False,
    }
    assert adapter.logout_calls == 1
    assert restarted.provider_view()["status"] == "disconnected"


def test_explicit_notes_recipe_uses_live_catalog_without_saved_model_or_preference_writes(tmp_path):
    adapter = FakeAntigravityAdapter()
    provider = AntigravityProvider(tmp_path / "provider", adapter=adapter)
    provider.ensure()
    with provider.store.locked(write=True) as state:
        state["connection_status"] = "connected"
        state["connection_version"] = 4
        state["selected_model"] = None
        state["reasoning_effort"] = "medium"
    with provider.store.locked() as state:
        before = dict(state)

    with provider.notes_task_pin_for_run(
        model="gemini-3-pro-high", reasoning_effort="default"
    ) as pin:
        assert pin == {
            "provider": "antigravity",
            "connection_version": 4,
            "model": "gemini-3-pro-high",
            "reasoning_effort": "high",
        }

    with provider.store.locked() as state:
        after = dict(state)
    assert after["selected_model"] == before["selected_model"] is None
    assert after["reasoning_effort"] == before["reasoning_effort"] == "medium"

    with (
        pytest.raises(AntigravityError) as unavailable,
        provider.notes_task_pin_for_run(model="gemini-not-listed", reasoning_effort="high"),
    ):
        pass
    assert (unavailable.value.status_code, unavailable.value.code) == (422, "model_unavailable")

    with (
        pytest.raises(AntigravityError) as invalid_effort,
        provider.notes_task_pin_for_run(model="gemini-3-pro-high", reasoning_effort="low"),
    ):
        pass
    assert invalid_effort.value.code == "invalid_reasoning_effort"

    with provider.store.locked(write=True) as state:
        state["connection_status"] = "disconnected"
    with (
        pytest.raises(AntigravityError) as disconnected,
        provider.notes_task_pin_for_run(model="gemini-3-pro-high", reasoning_effort="high"),
    ):
        pass
    assert disconnected.value.code == "provider_disconnected"


def test_login_can_request_non_secret_code_and_be_cancelled(tmp_path):
    adapter = FakeAntigravityAdapter(needs_input=True)
    provider = AntigravityProvider(tmp_path / "provider", adapter=adapter)
    provider.ensure()

    started = provider.start_login()
    deadline = time.monotonic() + 2
    while not provider.login_session(started["id"])["input_prompt"]:
        assert time.monotonic() < deadline
        time.sleep(0.01)
    provider.submit_login_input(started["id"], "redirect-code")
    adapter.login_release.set()
    wait_for_status(provider, started["id"], "connected")
    assert adapter.answers == ["redirect-code"]

    adapter.login_release.clear()
    pending = provider.start_login()
    cancelled = provider.cancel_login(pending["id"])
    assert cancelled["status"] == "cancelled"


def test_login_persists_connection_before_publishing_connected_session(tmp_path, monkeypatch):
    adapter = FakeAntigravityAdapter()
    provider = AntigravityProvider(tmp_path / "provider", adapter=adapter)
    provider.ensure()
    original_write = provider.store._write
    statuses_at_write: list[str] = []

    def record_session_status_before_write(state):
        statuses_at_write.extend(session.status for session in provider._sessions.values())
        original_write(state)

    monkeypatch.setattr(provider.store, "_write", record_session_status_before_write)
    started = provider.start_login()
    adapter.login_release.set()

    connected = wait_for_status(provider, started["id"], "connected")

    assert statuses_at_write == ["pending"]
    assert connected["status"] == "connected"
    assert provider.provider_view()["status"] == "connected"


def test_login_store_failure_becomes_failed_session(tmp_path, monkeypatch):
    adapter = FakeAntigravityAdapter()
    provider = AntigravityProvider(tmp_path / "provider", adapter=adapter)
    provider.ensure()

    def fail_write(state):
        raise OSError("private storage failure")

    monkeypatch.setattr(provider.store, "_write", fail_write)
    started = provider.start_login()
    adapter.login_release.set()

    failed = wait_for_status(provider, started["id"], "failed")

    assert failed["error"] == {
        "code": "provider_unavailable",
        "message": "Google Antigravity could not be reached.",
    }
    assert "private storage failure" not in str(failed)
    assert provider.provider_view()["status"] == "disconnected"


def test_invalid_model_and_disconnected_catalog_fail_without_calling_adapter(tmp_path):
    adapter = FakeAntigravityAdapter()
    provider = AntigravityProvider(tmp_path / "provider", adapter=adapter)
    provider.ensure()

    with pytest.raises(AntigravityError) as disconnected:
        provider.list_models()
    assert disconnected.value.code == "provider_disconnected"
    with pytest.raises(AntigravityError) as invalid:
        provider.verify("bad model with spaces")
    assert invalid.value.code == "invalid_model"


def test_antigravity_owner_id_boundary_is_shared_by_preference_saves(tmp_path):
    model = "g" * 240
    adapter = FakeAntigravityAdapter()
    adapter.models[0]["id"] = model
    adapter.models[0]["name"] = "Long Antigravity model"
    provider = AntigravityProvider(tmp_path / "provider", adapter=adapter)
    provider.ensure()
    with provider.store.locked(write=True) as state:
        state["connection_status"] = "connected"

    assert provider.set_preference(model)["model"] == model
    provider.save_notes_preference(model, "medium")
    assert provider.saved_notes_model() == model

    for save in (
        lambda: provider.set_preference("g" * 241),
        lambda: provider.save_notes_preference("g" * 241, "medium"),
    ):
        with pytest.raises(AntigravityError) as invalid:
            save()
        assert invalid.value.code == "invalid_model"


def test_connection_ui_exposes_antigravity_login_model_and_verification_controls():
    root = Path(__file__).parents[1]
    markup = (root / "src/asr_studio/web/shell.html").read_text(encoding="utf-8")
    view = (root / "src/asr_studio/web/antigravity.js").read_text(encoding="utf-8")
    core = (root / "src/asr_studio/web/provider-core.js").read_text(encoding="utf-8")

    for element_id in (
        "antigravity-sign-in",
        "antigravity-login-link",
        "antigravity-input-form",
        "antigravity-model",
        "antigravity-verify",
        "antigravity-disconnect",
    ):
        assert f'id="{element_id}"' in markup
        assert f"#{element_id}" in view
    assert "/api/providers/antigravity/login-sessions" in core
    assert "/api/providers/antigravity/models" in core
    assert "/api/providers/antigravity/verify" in core


def test_antigravity_effort_is_saved_with_the_model_and_legacy_default_reads_high(tmp_path):
    provider = AntigravityProvider(tmp_path / "provider", adapter=FakeAntigravityAdapter())
    provider.ensure()
    with provider.store.locked(write=True) as state:
        state["connection_status"] = "connected"
        state["selected_model"] = "gemini-test"
        state["reasoning_effort"] = "default"  # legacy value
    assert provider.notes_task_pin()["reasoning_effort"] == "high"

    provider.save_notes_preference("gemini-test", "medium")
    assert provider.notes_task_pin()["reasoning_effort"] == "medium"
    assert provider.provider_view()["reasoning_effort"] == "medium"
    provider.save_notes_preference("gemini-test", "default")
    assert provider.saved_notes_effort() == "high"

    for bad in ("low", "xhigh", ""):
        with pytest.raises(AntigravityError) as failure:
            provider.save_notes_preference("gemini-test", bad)
        assert failure.value.code == "invalid_reasoning_effort"
    assert provider.saved_notes_effort() == "high"


def test_saved_notes_settings_returns_one_committed_owner_pair_during_interleaved_write(
    tmp_path, monkeypatch
):
    provider = AntigravityProvider(tmp_path / "provider", adapter=FakeAntigravityAdapter())
    provider.ensure()
    committed = {"selected_model": "pair-a", "reasoning_effort": "medium"}
    reader_entered = threading.Event()
    writer_finished = threading.Event()
    first_read = True

    @contextmanager
    def interleaved_locked(*, write=False):
        nonlocal first_read
        snapshot = dict(committed)
        if first_read and not write:
            first_read = False
            reader_entered.set()
            assert writer_finished.wait(5)
        yield snapshot

    monkeypatch.setattr(provider.store, "locked", interleaved_locked)
    with ThreadPoolExecutor(max_workers=1) as pool:
        read = pool.submit(provider.saved_notes_settings)
        assert reader_entered.wait(5)
        committed.update(selected_model="pair-b", reasoning_effort="high")
        writer_finished.set()
        assert read.result(timeout=5) == ("pair-a", "medium")
    view = provider.provider_view()
    assert (view["saved_model"], view["reasoning_effort"]) == ("pair-b", "high")


def test_generate_notes_document_runs_with_the_pinned_level(tmp_path):
    class Recorder(FakeAntigravityAdapter):
        levels: list[str] = []

        def generate(self, model, prompt, thinking_level="high"):
            self.levels.append(thinking_level)
            raise AntigravityError(502, "provider_invalid_response", "stop")

    adapter = Recorder()
    provider = AntigravityProvider(tmp_path / "provider", adapter=adapter)
    provider.ensure()
    with provider.store.locked(write=True) as state:
        state["connection_status"] = "connected"
    with pytest.raises(AntigravityError):
        provider.generate_notes_document(
            snapshot={"segments": []},
            connection_version=0,
            model="gemini-test",
            reasoning_effort="medium",
        )
    assert adapter.levels[:1] == ["medium"]


def test_ensure_removes_legacy_omp_credential_store(tmp_path):
    provider_dir = tmp_path / "p"
    (provider_dir / "omp" / "agent").mkdir(parents=True)
    (provider_dir / "omp" / "agent" / "agent.db").write_text("secret")
    AntigravityProvider(provider_dir).ensure()
    assert not (provider_dir / "omp").exists()


def test_ensure_unlinks_a_symlinked_omp_dir_without_following_it(tmp_path):
    provider_dir = tmp_path / "p"
    provider_dir.mkdir()
    target = tmp_path / "elsewhere"
    target.mkdir()
    (target / "keep").write_text("data")
    (provider_dir / "omp").symlink_to(target, target_is_directory=True)
    AntigravityProvider(provider_dir).ensure()
    assert not (provider_dir / "omp").is_symlink()
    assert (target / "keep").read_text() == "data"


def test_ensure_without_omp_dir_is_a_no_op(tmp_path):
    AntigravityProvider(tmp_path / "p").ensure()
    assert not (tmp_path / "p" / "omp").exists()


def test_store_rejects_symlinked_directory_and_corrupt_state(tmp_path):
    real = tmp_path / "real"
    real.mkdir()
    link = tmp_path / "link"
    link.symlink_to(real, target_is_directory=True)
    with pytest.raises(AntigravityError) as failure:
        AntigravityProvider(link).ensure()
    assert failure.value.code == "provider_state_invalid"

    provider = AntigravityProvider(tmp_path / "p")
    provider.ensure()
    provider.store.state_path.write_text("{not json")
    with pytest.raises(AntigravityError) as failure, provider.store.locked():
        pass
    assert failure.value.code == "provider_state_invalid"


@pytest.mark.parametrize("error", [FileNotFoundError, PermissionError])
def test_ensure_survives_legacy_symlink_unlink_failure(tmp_path, monkeypatch, error):
    provider_dir = tmp_path / "p"
    provider_dir.mkdir()
    (provider_dir / "omp").symlink_to(tmp_path, target_is_directory=True)

    def fail(self, missing_ok=False):
        raise error()

    monkeypatch.setattr(Path, "unlink", fail)
    AntigravityProvider(provider_dir).ensure()


def test_leftover_legacy_omp_dir_logs_a_warning(tmp_path, monkeypatch, caplog):
    provider_dir = tmp_path / "p"
    (provider_dir / "omp").mkdir(parents=True)
    monkeypatch.setattr("shutil.rmtree", lambda *a, **k: None)
    with caplog.at_level("WARNING"):
        AntigravityProvider(provider_dir).ensure()
    assert "could not be fully removed" in caplog.text


def test_release_inventory_agy_version_matches_dockerfile():
    import re

    root = Path(__file__).parents[1]
    pinned = re.search(r"ARG AGY_VERSION=(\d+\.\d+\.\d+)", (root / "Dockerfile").read_text())
    script = (root / "scripts/release-inventory.py").read_text()
    assert pinned and f'"version": "{pinned.group(1)}"' in script
