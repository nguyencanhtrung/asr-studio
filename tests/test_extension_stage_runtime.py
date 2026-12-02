from __future__ import annotations

import json
import sqlite3
import threading
from contextlib import contextmanager, nullcontext
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

import asr_studio.processing as processing_module
from asr_studio import notes_runner
from asr_studio.chatgpt import ChatGPTError
from asr_studio.cli import main as cli_main
from asr_studio.config import Settings
from asr_studio.extension_auth import ExtensionSessionIdentity
from asr_studio.extension_ingest import (
    ExtensionIngestError,
    create_recording_session,
    get_recording_session,
    publish_ready_derivative,
)
from asr_studio.processing import (
    AutomaticProcessingScheduler,
    ProcessingError,
    _connect,
    admit_automatic_notes,
    admit_automatic_transcription,
    apply_current_settings,
    cancel_workflow,
    processing_preferences,
    processing_stage_policy,
    processing_stage_policy_status,
    processing_state,
    reconcile_stage_policy_gate,
    retry_notes,
    save_processing_preferences,
    set_processing_stage_gate,
    use_current_source,
)
from asr_studio.processing_routes import install_processing_routes
from asr_studio.storage import database_path, initialize
from asr_studio.tasks import (
    accept_transcription_task,
    claim_next_task,
    fail_task,
    finish_canceled_task,
    finish_interrupted_task,
    publish_complete_generation,
    recover_abandoned_tasks,
)

_MISSING = object()


def _identity(owner: str) -> ExtensionSessionIdentity:
    return ExtensionSessionIdentity(
        device_record_id=f"device-{owner}",
        owner_id=owner,
        device_id=f"extension-{owner}",
        server_url="http://127.0.0.1:8765",
        generation=1,
        scope="ingest",
    )


def _payload(client_id: str, *, stage_policy: object = _MISSING) -> dict[str, object]:
    payload: dict[str, object] = {
        "client_recording_id": client_id,
        "capture_epoch": f"capture-{client_id}",
        "mime_type": "audio/webm;codecs=opus",
        "title": "Stage policy capture",
        "metadata": {},
    }
    if stage_policy is not _MISSING:
        payload["stage_policy"] = stage_policy
    return payload


def test_capable_create_pins_only_format_intent_and_keeps_replay_fingerprint(settings):
    initialize(settings.data_dir)
    owner = _identity("owner-stage-policy-0001")
    legacy, legacy_status = create_recording_session(
        settings.data_dir,
        identity=_identity("owner-stage-policy-legacy"),
        payload=_payload("legacy-shape"),
        backend_id="b" * 32,
        settings=settings,
    )
    assert legacy_status == 201
    assert "stage_policy" not in legacy
    created, status = create_recording_session(
        settings.data_dir,
        identity=owner,
        payload=_payload("capable-1", stage_policy={"format_version": 1}),
        backend_id="b" * 32,
        settings=settings,
    )
    assert status == 201
    assert created["stage_policy"] == {"format_version": 1, "intent": {"format_version": 1}}

    replay, replay_status = create_recording_session(
        settings.data_dir,
        identity=owner,
        payload=_payload("capable-1", stage_policy={"format_version": 1}),
        backend_id="b" * 32,
        settings=settings,
    )
    assert replay_status == 200
    assert replay["id"] == created["id"]

    with sqlite3.connect(database_path(settings.data_dir)) as connection:
        assert connection.execute(
            "SELECT stage_policy_format, stage_policy_intent_json "
            "FROM extension_recording_sessions WHERE id = ?",
            (created["id"],),
        ).fetchone() == (1, json.dumps({"format_version": 1}, separators=(",", ":")))


def test_unknown_or_malformed_create_intent_never_downgrades_to_legacy(settings):
    initialize(settings.data_dir)
    owner = _identity("owner-stage-policy-0002")
    for value, code in (
        ({"format_version": 99}, "unsupported_stage_policy_format"),
        ({"format_version": 1, "asr": True}, "invalid_stage_policy_intent"),
        (None, "invalid_stage_policy_intent"),
    ):
        with pytest.raises(ExtensionIngestError) as raised:
            create_recording_session(
                settings.data_dir,
                identity=owner,
                payload=_payload(f"invalid-{code}", stage_policy=value),
                backend_id="b" * 32,
                settings=settings,
            )
        assert raised.value.code == code


def _ready_capable_workflow(
    tmp_path,
    *,
    asr: bool,
    diarization: bool,
    notes: bool,
    finalize_capture_complete: bool = True,
    source_changed: bool = False,
    gate_admission: str | None = "enabled",
    preference_format: int = 1,
    session_format: int = 1,
    session_intent: object = _MISSING,
):
    data_dir = tmp_path / f"data-{int(asr)}-{int(diarization)}-{int(notes)}"
    initialize(data_dir)
    meeting_id = f"meeting-stage-{int(asr)}{int(diarization)}{int(notes)}"
    session_id = (f"{int(asr)}{int(diarization)}{int(notes)}" * 32)[:32]
    recording_id = f"recording-stage-{int(asr)}{int(diarization)}{int(notes)}".ljust(32, "r")
    with sqlite3.connect(database_path(data_dir)) as connection:
        connection.execute(
            "UPDATE processing_preferences SET stage_policy_format = ?, "
            "stage_asr_enabled = ?, stage_diarization_enabled = ?, stage_notes_enabled = ? "
            "WHERE id = 1",
            (preference_format, int(asr), int(diarization), int(notes)),
        )
        if gate_admission is not None:  # None keeps the migration default
            connection.execute(
                "UPDATE processing_cutover_gate SET admission = ?, reason = ? WHERE id = 1",
                (gate_admission, None if gate_admission == "enabled" else "maintenance"),
            )
        connection.execute(
            "INSERT INTO meetings(id, title, meeting_date, language_hint) "
            "VALUES (?, 'Stage fixture', '2026-01-15', 'vi')",
            (meeting_id,),
        )
        if source_changed:
            connection.execute(
                "UPDATE meetings SET metadata_version = 2, notes_source_version = 2 WHERE id = ?",
                (meeting_id,),
            )
        connection.execute(
            "INSERT INTO extension_recording_sessions("
            "id, owner_id, client_recording_id, capture_epoch, payload_fingerprint, language_hint, "
            "language_hint_omitted, mime_type, state, epoch, next_sequence, next_offset, "
            "stage_policy_format, stage_policy_intent_json) "
            "VALUES (?, ?, ?, ?, ?, 'vi', 1, 'audio/webm;codecs=opus', 'archived', 1, 0, 0, ?, ?)",
            (
                session_id,
                "o" * 16,
                f"client-{session_id}",
                f"capture-{session_id}",
                "f" * 64,
                session_format,
                (
                    session_intent
                    if session_intent is not _MISSING
                    else (
                        None
                        if session_format == 0
                        else json.dumps({"format_version": 1}, separators=(",", ":"))
                    )
                ),
            ),
        )
        connection.execute(
            "UPDATE extension_recording_sessions SET finalize_capture_complete = ? WHERE id = ?",
            (int(finalize_capture_complete), session_id),
        )
        connection.execute(
            "INSERT INTO recordings(id, meeting_id, extension_session_id, storage_key, "
            "content_type, duration_seconds) "
            "VALUES (?, ?, ?, NULL, NULL, NULL)",
            (recording_id, meeting_id, session_id),
        )
        connection.commit()
    with _connect(data_dir) as connection, connection:
        connection.execute("BEGIN IMMEDIATE")
        assert publish_ready_derivative(
            connection,
            session_id,
            derivative_key=f"recordings/{session_id}.m4a",
            duration_seconds=12.0,
        )
    return data_dir, meeting_id


def _processing_storage_snapshot(data_dir, meeting_id):
    with sqlite3.connect(database_path(data_dir)) as connection:
        workflow = connection.execute(
            "SELECT id, state, epoch, last_error_code, last_error_message, updated_at "
            "FROM processing_workflows WHERE meeting_id = ?",
            (meeting_id,),
        ).fetchone()
        assert workflow is not None
        workflow_id = workflow[0]
        steps = connection.execute(
            "SELECT kind, state, waiting_reason, task_id, current_attempt_id, "
            "source_snapshot_id, source_generation_id, source_version, "
            "notes_source_version, metadata_version, recipe_version, updated_at "
            "FROM processing_steps WHERE workflow_id = ? ORDER BY kind",
            (workflow_id,),
        ).fetchall()
        attempts = connection.execute(
            "SELECT step_id, attempt_number, state, task_id, error_code, updated_at "
            "FROM processing_attempts WHERE step_id IN "
            "(SELECT id FROM processing_steps WHERE workflow_id = ?) "
            "ORDER BY step_id, attempt_number",
            (workflow_id,),
        ).fetchall()
        outbox = connection.execute(
            "SELECT event_key, event_type, payload_json, processed_at "
            "FROM processing_outbox WHERE workflow_id = ? ORDER BY event_key",
            (workflow_id,),
        ).fetchall()
        notes_sources = connection.execute(
            "SELECT id, generation_id, source_version, notes_source_version, snapshot_json "
            "FROM notes_sources WHERE meeting_id = ? ORDER BY id",
            (meeting_id,),
        ).fetchall()
    return workflow, steps, attempts, outbox, notes_sources


def _add_notes_source_marker(data_dir, meeting_id):
    source_snapshot_id = "s" * 32
    with sqlite3.connect(database_path(data_dir)) as connection:
        connection.execute(
            "UPDATE processing_steps SET source_snapshot_id = ?, recipe_version = 1 "
            "WHERE workflow_id = (SELECT id FROM processing_workflows WHERE meeting_id = ?) "
            "AND kind = 'notes'",
            (source_snapshot_id, meeting_id),
        )
        connection.commit()
    return source_snapshot_id


def _ready_capable_notes_workflow(tmp_path):
    """Create a format-1 workflow with one real frozen Notes source."""
    data_dir, meeting_id = _ready_capable_workflow(
        tmp_path, asr=True, diarization=False, notes=True
    )
    state = processing_state(data_dir, meeting_id)
    assert state is not None
    transcription = next(step for step in state["steps"] if step["kind"] == "transcription")
    transcription_attempt = next(
        attempt for attempt in state["attempts"] if attempt["step_id"] == transcription["id"]
    )
    with _connect(data_dir) as connection, connection:
        connection.execute("BEGIN IMMEDIATE")
        admitted = admit_automatic_transcription(
            connection,
            workflow_id=state["id"],
            epoch=state["epoch"],
            request_id=transcription_attempt["request_id"],
            request_hash="t" * 64,
            model_path=Path("/models/whisper-small"),
            asr_model="whisper-small",
            language_hint="vi",
            device="cpu",
            compute_type="int8",
            diarization_model_path=Path("/missing/community-1"),
            duration_seconds=12.0,
        )
    assert admitted is not None
    claimed = claim_next_task(data_dir, owner_id="stage-notes-transcription", role="transcription")
    assert claimed is not None and claimed["id"] == admitted["task_id"]
    with sqlite3.connect(database_path(data_dir)) as connection:
        connection.execute("UPDATE tasks SET stage = 'publishing' WHERE id = ?", (claimed["id"],))
    assert publish_complete_generation(
        data_dir,
        claimed["id"],
        owner_id="stage-notes-transcription",
        segments=[{"id": "a" * 32, "start_seconds": 0, "end_seconds": 1, "text": "Notes source."}],
        alignment_policy=None,
        diarization_model_name=None,
        language_probability=None,
        elapsed_seconds=0.1,
    )

    preferences = save_processing_preferences(
        data_dir,
        asr_choice="auto",
        asr_language="vi",
        notes_provider="chatgpt",
        notes_model="stub-model",
        notes_reasoning_effort="high",
        notes_output_language="en",
    )
    adopted = apply_current_settings(
        data_dir,
        meeting_id,
        expected_epoch=1,
        expected_preferences_version=preferences["version"],
        confirmed_pin={
            "provider": "chatgpt",
            "connection_version": 7,
            "model": "stub-model",
            "reasoning_effort": "high",
        },
    )
    notes = next(step for step in adopted["steps"] if step["kind"] == "notes")
    assert notes["source_snapshot_id"]
    assert notes["waiting_reason"] is None
    return data_dir, meeting_id, adopted


def _admit_capable_notes(data_dir, meeting_id):
    state = processing_state(data_dir, meeting_id)
    assert state is not None
    notes = next(step for step in state["steps"] if step["kind"] == "notes")
    attempt = next(item for item in state["attempts"] if item["step_id"] == notes["id"])
    pin = {
        "provider": "chatgpt",
        "connection_version": 7,
        "model": "stub-model",
        "reasoning_effort": "high",
    }
    with _connect(data_dir) as connection, connection:
        connection.execute("BEGIN IMMEDIATE")
        return admit_automatic_notes(
            connection,
            workflow_id=state["id"],
            epoch=state["epoch"],
            request_id=attempt["request_id"],
            request_hash="n" * 64,
            pin=pin,
        )


def _notes_scheduler(data_dir, tmp_path, monkeypatch):
    class AdmissionProvider:
        def __init__(self):
            self.store = SimpleNamespace(operation=lambda: nullcontext())

        def assert_notes_acceptable(self):
            return None

        def notes_task_pin(self):
            return {
                "provider": "chatgpt",
                "connection_version": 7,
                "model": "stub-model",
                "reasoning_effort": "high",
            }

    monkeypatch.setattr("asr_studio.processing.notes_service.is_ready", lambda _path: True)
    provider = AdmissionProvider()
    return AutomaticProcessingScheduler(
        Settings(data_dir=data_dir, auth_dir=tmp_path / "auth"),
        provider,
        provider,
        clock=lambda: 0.0,
        sleep=lambda _seconds: None,
    )


def _assert_gate_rejected_actions(data_dir, meeting_id, state, source_snapshot_id, expected_reason):
    with pytest.raises(ProcessingError) as retry_error:
        retry_notes(
            data_dir,
            meeting_id,
            request_id="retry-gate-projection-01",
            expected_epoch=state["epoch"],
            source_snapshot_id=source_snapshot_id,
            confirmed_recipe_version=1,
        )
    assert retry_error.value.code == expected_reason

    with pytest.raises(ProcessingError) as settings_error:
        apply_current_settings(
            data_dir,
            meeting_id,
            expected_epoch=state["epoch"],
            expected_preferences_version=state["preferences_version"],
        )
    assert settings_error.value.code == expected_reason

    with pytest.raises(ProcessingError) as source_error:
        use_current_source(
            data_dir,
            meeting_id,
            expected_epoch=state["epoch"],
            expected_generation_id=None,
            expected_source_version=None,
            expected_metadata_version=1,
            expected_notes_source_version=1,
        )
    assert source_error.value.code == expected_reason


def test_disabled_gate_projection_reports_hold_and_fences_three_mutation_actions(tmp_path):
    data_dir, meeting_id = _ready_capable_workflow(
        tmp_path,
        asr=True,
        diarization=False,
        notes=True,
        gate_admission="disabled",
    )
    source_snapshot_id = _add_notes_source_marker(data_dir, meeting_id)
    state = processing_state(data_dir, meeting_id)
    assert state is not None
    assert state["state"] == "needs_attention"
    assert state["action_blocked_reason"] == "stage_policy_admission_disabled"
    assert state["actions"] == {
        "cancel": True,
        "retry_notes": False,
        "apply_current_settings": False,
        "use_current_source": False,
    }

    before = _processing_storage_snapshot(data_dir, meeting_id)
    _assert_gate_rejected_actions(
        data_dir,
        meeting_id,
        state,
        source_snapshot_id,
        "stage_policy_admission_disabled",
    )
    assert _processing_storage_snapshot(data_dir, meeting_id) == before


def test_fresh_install_admits_capable_recording_without_operator_enable(tmp_path):
    data_dir, meeting_id = _ready_capable_workflow(
        tmp_path, asr=True, diarization=False, notes=True, gate_admission=None
    )
    state = processing_state(data_dir, meeting_id)
    assert state is not None
    assert state["action_blocked_reason"] is None
    assert state["state"] != "needs_attention"


def test_live_gate_projection_overrides_stale_source_reason_without_get_mutation(tmp_path):
    data_dir, meeting_id = _ready_capable_workflow(
        tmp_path,
        asr=True,
        diarization=False,
        notes=True,
        source_changed=True,
    )
    _add_notes_source_marker(data_dir, meeting_id)
    initial = processing_state(data_dir, meeting_id)
    assert initial is not None
    assert initial["action_blocked_reason"] is None
    assert initial["actions"] == {
        "cancel": True,
        "retry_notes": True,
        "apply_current_settings": True,
        "use_current_source": True,
    }
    assert all(
        step["waiting_reason"] == "source_confirmation_required" for step in initial["steps"]
    )

    with sqlite3.connect(database_path(data_dir)) as connection:
        connection.execute(
            "UPDATE processing_cutover_gate SET admission = 'disabled', reason = 'maintenance' "
            "WHERE id = 1"
        )
        connection.commit()
    before = _processing_storage_snapshot(data_dir, meeting_id)

    held = processing_state(data_dir, meeting_id)
    assert held is not None
    assert held["state"] == "needs_attention"
    assert held["action_blocked_reason"] == "stage_policy_admission_disabled"
    assert held["actions"] == {
        "cancel": True,
        "retry_notes": False,
        "apply_current_settings": False,
        "use_current_source": False,
    }
    assert all(step["waiting_reason"] == "source_confirmation_required" for step in held["steps"])
    assert _processing_storage_snapshot(data_dir, meeting_id) == before


@pytest.mark.parametrize(
    ("quarantine_format", "expected_reason"),
    [(1, "unknown_stage_policy"), (99, "unknown_stage_policy_format")],
)
def test_quarantined_policy_projection_uses_specific_reason_and_blocks_actions(
    tmp_path, quarantine_format, expected_reason
):
    data_dir, meeting_id = _ready_capable_workflow(
        tmp_path,
        asr=True,
        diarization=False,
        notes=True,
        source_changed=True,
    )
    _add_notes_source_marker(data_dir, meeting_id)
    with sqlite3.connect(database_path(data_dir)) as connection:
        connection.execute(
            "UPDATE processing_workflows SET stage_policy_quarantine_format = ? "
            "WHERE meeting_id = ?",
            (quarantine_format, meeting_id),
        )
        connection.commit()

    held = processing_state(data_dir, meeting_id)
    assert held is not None
    assert held["action_blocked_reason"] == expected_reason
    assert held["actions"] == {
        "cancel": True,
        "retry_notes": False,
        "apply_current_settings": False,
        "use_current_source": False,
    }
    assert all(step["waiting_reason"] == "source_confirmation_required" for step in held["steps"])


def test_unknown_gate_projection_uses_guard_reason_and_preserves_cancel(tmp_path):
    data_dir, meeting_id = _ready_capable_workflow(
        tmp_path,
        asr=True,
        diarization=False,
        notes=True,
        source_changed=True,
    )
    source_snapshot_id = _add_notes_source_marker(data_dir, meeting_id)
    with sqlite3.connect(database_path(data_dir)) as connection:
        connection.execute("UPDATE processing_cutover_gate SET format_version = 99 WHERE id = 1")
        connection.commit()

    held = processing_state(data_dir, meeting_id)
    assert held is not None
    assert held["action_blocked_reason"] == "unknown_stage_policy_gate"
    assert held["actions"] == {
        "cancel": True,
        "retry_notes": False,
        "apply_current_settings": False,
        "use_current_source": False,
    }
    _assert_gate_rejected_actions(
        data_dir, meeting_id, held, source_snapshot_id, "unknown_stage_policy_gate"
    )


def test_legacy_format_zero_keeps_actions_when_capable_gate_is_disabled(tmp_path):
    data_dir, meeting_id = _ready_capable_workflow(
        tmp_path,
        asr=True,
        diarization=True,
        notes=True,
        gate_admission="disabled",
        session_format=0,
    )
    state = processing_state(data_dir, meeting_id)
    assert state is not None
    assert state["state"] == "waiting"
    assert state["stage_policy"] == {
        "format_version": 0,
        "asr": True,
        "diarization": True,
        "notes": True,
    }
    assert state["action_blocked_reason"] is None
    assert state["actions"] == {
        "cancel": True,
        "retry_notes": False,
        "apply_current_settings": True,
        "use_current_source": False,
    }


@pytest.mark.parametrize(
    "stored_intent",
    [
        '{"format_version":1}',
        '{"format_version":99}',
        "null",
        "",
    ],
    ids=["capable", "unsupported", "json-null", "empty"],
)
def test_nonnull_format_zero_intent_is_quarantined_across_runtime_boundaries(
    tmp_path, stored_intent
):
    data_dir, meeting_id = _ready_capable_workflow(
        tmp_path,
        asr=True,
        diarization=True,
        notes=True,
        gate_admission="disabled",
        session_format=0,
        session_intent=stored_intent,
    )
    with sqlite3.connect(database_path(data_dir)) as connection:
        session_id = connection.execute(
            "SELECT extension_session_id FROM recordings WHERE meeting_id = ?", (meeting_id,)
        ).fetchone()[0]
    summary = get_recording_session(
        data_dir,
        identity=_identity("o" * 16),
        session_id=session_id,
        backend_id="b" * 32,
        settings=Settings(data_dir=data_dir, auth_dir=tmp_path / "auth"),
    )
    assert summary["stage_policy"]["format_version"] == 0

    state = processing_state(data_dir, meeting_id)
    assert state is not None
    assert state["state"] == "needs_attention"
    assert state["stage_policy"]["known"] is False
    assert state["action_blocked_reason"] == "unknown_stage_policy"
    assert all(step["waiting_reason"] == "unknown_stage_policy" for step in state["steps"])
    assert reconcile_stage_policy_gate(data_dir) == 1
    with sqlite3.connect(database_path(data_dir)) as connection:
        assert connection.execute("SELECT COUNT(*) FROM tasks").fetchone() == (0,)

    set_processing_stage_gate(data_dir, admission="enabled")
    state = processing_state(data_dir, meeting_id)
    assert state is not None
    assert state["state"] == "needs_attention"
    assert state["attempts"] == []
    with _connect(data_dir) as connection, connection:
        connection.execute("BEGIN IMMEDIATE")
        with pytest.raises(ProcessingError) as raised:
            admit_automatic_transcription(
                connection,
                workflow_id=state["id"],
                epoch=state["epoch"],
                request_id="quarantine-attempt",
                request_hash="x" * 64,
                model_path=Path("/models/whisper-small"),
                asr_model="whisper-small",
                language_hint="vi",
                device="cpu",
                compute_type="int8",
                diarization_model_path=Path("/models/community"),
                duration_seconds=12.0,
            )
    assert raised.value.code == "unknown_stage_policy"
    assert claim_next_task(data_dir, owner_id="contradictory-claim", role="transcription") is None
    with sqlite3.connect(database_path(data_dir)) as connection:
        assert connection.execute("SELECT COUNT(*) FROM tasks").fetchone() == (0,)


def test_terminal_skipped_projection_keeps_state_when_gate_changes(tmp_path):
    data_dir, meeting_id = _ready_capable_workflow(
        tmp_path,
        asr=False,
        diarization=False,
        notes=True,
    )
    initial = processing_state(data_dir, meeting_id)
    assert initial is not None
    assert initial["state"] == "succeeded"
    assert all(step["state"] == "skipped" for step in initial["steps"])

    with sqlite3.connect(database_path(data_dir)) as connection:
        connection.execute(
            "UPDATE processing_cutover_gate SET admission = 'disabled', reason = 'maintenance' "
            "WHERE id = 1"
        )
        connection.commit()

    terminal = processing_state(data_dir, meeting_id)
    assert terminal is not None
    assert terminal["state"] == "succeeded"
    assert terminal["action_blocked_reason"] == "stage_policy_admission_disabled"
    assert all(step["state"] == "skipped" for step in terminal["steps"])
    assert terminal["actions"] == {
        "cancel": False,
        "retry_notes": False,
        "apply_current_settings": False,
        "use_current_source": False,
    }


def test_diarization_rollback_fence_does_not_block_notes_or_source_actions(tmp_path):
    data_dir, meeting_id = _ready_capable_workflow(
        tmp_path,
        asr=True,
        diarization=False,
        notes=True,
    )
    _add_notes_source_marker(data_dir, meeting_id)
    with sqlite3.connect(database_path(data_dir)) as connection:
        workflow_id = connection.execute(
            "SELECT id FROM processing_workflows WHERE meeting_id = ?", (meeting_id,)
        ).fetchone()[0]
        connection.execute(
            "UPDATE processing_workflows SET state = 'needs_attention', "
            "last_error_code = 'diarization_rollback_fence' WHERE id = ?",
            (workflow_id,),
        )
        connection.execute(
            "UPDATE processing_steps SET state = 'needs_attention', "
            "waiting_reason = 'diarization_rollback_fence' "
            "WHERE workflow_id = ? AND kind = 'transcription'",
            (workflow_id,),
        )
        connection.execute(
            "UPDATE processing_steps SET state = 'needs_attention', "
            "waiting_reason = 'provider_unavailable' "
            "WHERE workflow_id = ? AND kind = 'notes'",
            (workflow_id,),
        )
        connection.commit()

    state = processing_state(data_dir, meeting_id)
    assert state is not None
    assert state["action_blocked_reason"] is None
    assert state["actions"] == {
        "cancel": True,
        "retry_notes": True,
        "apply_current_settings": True,
        "use_current_source": True,
    }
    assert (
        next(step for step in state["steps"] if step["kind"] == "transcription")["waiting_reason"]
        == "diarization_rollback_fence"
    )


def test_claim_next_task_preserves_specific_unknown_format_quarantine_reason(tmp_path):
    data_dir, meeting_id = _ready_capable_workflow(
        tmp_path,
        asr=True,
        diarization=False,
        notes=False,
    )
    state = processing_state(data_dir, meeting_id)
    assert state is not None
    transcription = next(step for step in state["steps"] if step["kind"] == "transcription")
    attempt = next(item for item in state["attempts"] if item["step_id"] == transcription["id"])
    with _connect(data_dir) as connection, connection:
        connection.execute("BEGIN IMMEDIATE")
        admitted = admit_automatic_transcription(
            connection,
            workflow_id=state["id"],
            epoch=state["epoch"],
            request_id=attempt["request_id"],
            request_hash="q" * 64,
            model_path=Path("/models/whisper-small"),
            asr_model="whisper-small",
            language_hint="vi",
            device="cpu",
            compute_type="int8",
            diarization_model_path=Path("/missing/community-1"),
            duration_seconds=12.0,
        )
    assert admitted is not None
    with sqlite3.connect(database_path(data_dir)) as connection:
        connection.execute(
            "UPDATE processing_workflows SET stage_policy_quarantine_format = 99 WHERE id = ?",
            (state["id"],),
        )
        connection.commit()

    assert (
        claim_next_task(data_dir, owner_id="quarantine-specific-owner", role="transcription")
        is None
    )
    with sqlite3.connect(database_path(data_dir)) as connection:
        assert connection.execute(
            "SELECT status, error_code FROM tasks WHERE id = ?", (admitted["task_id"],)
        ).fetchone() == ("canceled", "unknown_stage_policy_format")


@pytest.mark.parametrize(
    ("finalize_capture_complete", "source_changed", "attention_reason"),
    [
        (False, False, "interrupted_recording"),
        (True, True, "source_confirmation_required"),
    ],
)
def test_gate_toggle_preserves_non_gate_attention_holds(
    tmp_path, finalize_capture_complete, source_changed, attention_reason
):
    data_dir, meeting_id = _ready_capable_workflow(
        tmp_path,
        asr=True,
        diarization=False,
        notes=True,
        finalize_capture_complete=finalize_capture_complete,
        source_changed=source_changed,
    )
    initial = processing_state(data_dir, meeting_id)
    assert initial is not None
    assert initial["state"] == "needs_attention"
    assert all(step["waiting_reason"] == attention_reason for step in initial["steps"])
    initial_step_ids = {step["kind"]: step["id"] for step in initial["steps"]}
    initial_attempt_ids = {attempt["step_id"]: attempt["id"] for attempt in initial["attempts"]}

    with sqlite3.connect(database_path(data_dir)) as connection:
        connection.execute(
            "UPDATE processing_cutover_gate SET admission = 'disabled', reason = 'maintenance' "
            "WHERE id = 1"
        )
        connection.commit()

    for _ in range(2):
        assert reconcile_stage_policy_gate(data_dir) == 1
        held = processing_state(data_dir, meeting_id)
        assert held is not None
        assert held["state"] == "needs_attention"
        assert all(step["waiting_reason"] == attention_reason for step in held["steps"])

    with sqlite3.connect(database_path(data_dir)) as connection:
        connection.execute(
            "UPDATE processing_cutover_gate SET admission = 'enabled', reason = NULL WHERE id = 1"
        )
        connection.commit()

    reconcile_stage_policy_gate(data_dir)
    reopened = processing_state(data_dir, meeting_id)
    assert reopened is not None
    assert reopened["state"] == "needs_attention"
    assert all(step["waiting_reason"] == attention_reason for step in reopened["steps"])
    assert {step["kind"]: step["id"] for step in reopened["steps"]} == initial_step_ids
    assert {
        attempt["step_id"]: attempt["id"] for attempt in reopened["attempts"]
    } == initial_attempt_ids


@pytest.mark.parametrize("preference_format", [0, 99])
def test_invalid_preference_format_remains_quarantined_across_gate_and_actions(
    tmp_path, preference_format
):
    data_dir, meeting_id = _ready_capable_workflow(
        tmp_path,
        asr=False,
        diarization=False,
        notes=False,
        preference_format=preference_format,
    )
    stage_api = processing_stage_policy(data_dir)
    assert stage_api["admission"] == {
        "state": "disabled",
        "reason": "unknown_stage_policy_format",
        "format_version": preference_format,
    }
    initial = processing_state(data_dir, meeting_id)
    assert initial is not None
    assert initial["state"] == "needs_attention"
    assert initial["stage_policy"] == {
        "format_version": 1,
        "known": False,
        "quarantined_format": preference_format,
    }
    assert all(step["waiting_reason"] == "unknown_stage_policy_format" for step in initial["steps"])
    assert initial["attempts"] == []
    with sqlite3.connect(database_path(data_dir)) as connection:
        assert connection.execute(
            "SELECT stage_policy_format, stage_policy_quarantine_format "
            "FROM processing_workflows WHERE meeting_id = ?",
            (meeting_id,),
        ).fetchone() == (1, preference_format)

    with sqlite3.connect(database_path(data_dir)) as connection:
        connection.execute(
            "UPDATE processing_cutover_gate SET admission = 'disabled', reason = 'maintenance' "
            "WHERE id = 1"
        )
        connection.commit()
    reconcile_stage_policy_gate(data_dir)
    with sqlite3.connect(database_path(data_dir)) as connection:
        connection.execute(
            "UPDATE processing_cutover_gate SET admission = 'enabled', reason = NULL WHERE id = 1"
        )
        connection.commit()
    reconcile_stage_policy_gate(data_dir)

    held = processing_state(data_dir, meeting_id)
    assert held is not None
    assert held["state"] == "needs_attention"
    assert held["stage_policy"] == initial["stage_policy"]
    assert all(step["waiting_reason"] == "unknown_stage_policy_format" for step in held["steps"])
    assert held["attempts"] == []

    with pytest.raises(ProcessingError) as retry_error:
        retry_notes(
            data_dir,
            meeting_id,
            request_id="quarantine-retry-01",
            expected_epoch=held["epoch"],
            source_snapshot_id="s" * 32,
            confirmed_recipe_version=1,
        )
    assert retry_error.value.code == "unknown_stage_policy_format"
    with pytest.raises(ProcessingError) as settings_error:
        apply_current_settings(
            data_dir,
            meeting_id,
            expected_epoch=held["epoch"],
            expected_preferences_version=held["preferences_version"],
        )
    assert settings_error.value.code == "unknown_stage_policy_format"
    with pytest.raises(ProcessingError) as source_error:
        use_current_source(
            data_dir,
            meeting_id,
            expected_epoch=held["epoch"],
            expected_generation_id=None,
            expected_source_version=None,
            expected_metadata_version=1,
            expected_notes_source_version=1,
        )
    assert source_error.value.code == "unknown_stage_policy_format"
    assert claim_next_task(data_dir, owner_id="quarantine-owner", role="transcription") is None
    assert recover_abandoned_tasks(data_dir, role="transcription") == []
    with sqlite3.connect(database_path(data_dir)) as connection:
        assert connection.execute("SELECT COUNT(*) FROM tasks").fetchone() == (0,)


def test_stage_policy_status_reports_drained_after_atomic_disable_of_accepted_work(tmp_path):
    data_dir, meeting_id = _ready_capable_workflow(
        tmp_path, asr=True, diarization=False, notes=False
    )
    state = processing_state(data_dir, meeting_id)
    assert state is not None
    transcription = next(step for step in state["steps"] if step["kind"] == "transcription")
    attempt = next(item for item in state["attempts"] if item["step_id"] == transcription["id"])
    with _connect(data_dir) as connection, connection:
        connection.execute("BEGIN IMMEDIATE")
        admitted = admit_automatic_transcription(
            connection,
            workflow_id=state["id"],
            epoch=state["epoch"],
            request_id=attempt["request_id"],
            request_hash="s" * 64,
            model_path=Path("/models/whisper-small"),
            asr_model="whisper-small",
            language_hint="vi",
            device="cpu",
            compute_type="int8",
            diarization_model_path=Path("/missing/community-1"),
            duration_seconds=12.0,
        )
    assert admitted is not None
    accepted = processing_stage_policy_status(data_dir)
    assert accepted["active"]["accepted"] == 1
    assert accepted["active"]["running"] == 0
    assert accepted["active"]["stopping"] == 0
    assert accepted["slot"]["active_task_id"] == admitted["task_id"]
    assert accepted["slot"]["owned_by_stage_policy"] is True
    assert accepted["drained"] is False

    persisted = set_processing_stage_gate(data_dir, admission="disabled", reason="operator-drain")
    assert persisted["admission"]["state"] == "disabled"
    # Disable persists the gate and fences accepted work in one transaction.
    assert persisted["drained"] is True
    assert persisted["active"] == {"accepted": 0, "running": 0, "stopping": 0, "tasks": []}

    assert reconcile_stage_policy_gate(data_dir) == 1
    drained = processing_stage_policy_status(data_dir)
    assert drained["active"] == {"accepted": 0, "running": 0, "stopping": 0, "tasks": []}
    assert drained["slot"] == {
        "active_task_id": None,
        "free": True,
        "owned_by_stage_policy": False,
    }
    assert drained["drained"] is True


@pytest.mark.parametrize(
    ("diarization", "notes"),
    [(False, False), (False, True), (True, False), (True, True)],
)
def test_disabled_gate_fences_asr_off_and_reenable_is_truthful_media_only(
    tmp_path, diarization, notes
):
    data_dir, meeting_id = _ready_capable_workflow(
        tmp_path,
        asr=False,
        diarization=diarization,
        notes=notes,
        gate_admission="disabled",
    )
    fenced = processing_state(data_dir, meeting_id)
    assert fenced is not None
    assert fenced["state"] == "needs_attention"
    assert all(
        step["state"] == "skipped" and step["waiting_reason"].startswith("skipped_")
        for step in fenced["steps"]
    )
    with sqlite3.connect(database_path(data_dir)) as connection:
        recording = connection.execute(
            "SELECT storage_key, content_type, duration_seconds "
            "FROM recordings WHERE meeting_id = ?",
            (meeting_id,),
        ).fetchone()
        assert recording[0] is not None and recording[1] is not None and recording[2] == 12.0
        assert connection.execute("SELECT COUNT(*) FROM tasks").fetchone() == (0,)
        connection.execute(
            "UPDATE processing_cutover_gate SET admission = 'enabled', reason = NULL WHERE id = 1"
        )
        connection.commit()

    reconcile_stage_policy_gate(data_dir)
    enabled = processing_state(data_dir, meeting_id)
    assert enabled is not None
    assert enabled["state"] == "succeeded"
    assert all(step["state"] == "skipped" for step in enabled["steps"])
    with sqlite3.connect(database_path(data_dir)) as connection:
        assert connection.execute("SELECT COUNT(*) FROM tasks").fetchone() == (0,)


@pytest.mark.parametrize(
    "asr,diarization,notes",
    [
        (False, False, False),
        (False, False, True),
        (False, True, False),
        (False, True, True),
        (True, False, False),
        (True, False, True),
        (True, True, False),
        (True, True, True),
    ],
)
def test_ready_handoff_pins_all_eight_stage_combinations(tmp_path, asr, diarization, notes):
    data_dir, meeting_id = _ready_capable_workflow(
        tmp_path, asr=asr, diarization=diarization, notes=notes
    )
    state = processing_state(data_dir, meeting_id)
    assert state is not None
    assert state["stage_policy"] == {
        "format_version": 1,
        "asr": asr,
        "diarization": diarization,
        "notes": notes,
    }
    steps = {step["kind"]: step for step in state["steps"]}
    if not asr:
        assert state["state"] == "succeeded"
        assert steps["transcription"]["state"] == "skipped"
        assert steps["notes"]["state"] == "skipped"
        assert state["attempts"] == []
    else:
        assert steps["transcription"]["state"] == "waiting"
        if notes:
            assert steps["notes"]["state"] == "waiting"
            assert len(state["attempts"]) == 2
        else:
            assert steps["notes"]["state"] == "skipped"
            assert len(state["attempts"]) == 1


def test_automatic_diarization_off_pins_asr_only_task_without_community_dependency(tmp_path):
    data_dir, meeting_id = _ready_capable_workflow(
        tmp_path, asr=True, diarization=False, notes=False
    )
    state = processing_state(data_dir, meeting_id)
    assert state is not None
    transcription = next(step for step in state["steps"] if step["kind"] == "transcription")
    attempt = next(
        attempt for attempt in state["attempts"] if attempt["step_id"] == transcription["id"]
    )
    with _connect(data_dir) as connection, connection:
        connection.execute("BEGIN IMMEDIATE")
        result = admit_automatic_transcription(
            connection,
            workflow_id=state["id"],
            epoch=state["epoch"],
            request_id=attempt["request_id"],
            request_hash="h" * 64,
            model_path=Path("/models/whisper-small"),
            asr_model="whisper-small",
            language_hint="vi",
            device="cpu",
            compute_type="int8",
            diarization_model_path=Path("/missing/community-1"),
            duration_seconds=12.0,
        )
    assert result is not None
    with sqlite3.connect(database_path(data_dir)) as connection:
        assert connection.execute(
            "SELECT diarization_mode, diarization_model_path FROM tasks WHERE id = ?",
            (result["task_id"],),
        ).fetchone() == ("off", "")


def test_automatic_diarization_off_waits_for_rollback_fence_without_claiming_slot(
    tmp_path, monkeypatch
):
    data_dir, meeting_id = _ready_capable_workflow(
        tmp_path, asr=True, diarization=False, notes=False
    )
    state = processing_state(data_dir, meeting_id)
    assert state is not None
    transcription = next(step for step in state["steps"] if step["kind"] == "transcription")
    attempt = next(
        attempt for attempt in state["attempts"] if attempt["step_id"] == transcription["id"]
    )
    monkeypatch.setenv("ASR_DIARIZATION_ROLLBACK_FENCE", "1")

    with _connect(data_dir) as connection, connection:
        connection.execute("BEGIN IMMEDIATE")
        result = admit_automatic_transcription(
            connection,
            workflow_id=state["id"],
            epoch=state["epoch"],
            request_id=attempt["request_id"],
            request_hash="r" * 64,
            model_path=Path("/models/whisper-small"),
            asr_model="whisper-small",
            language_hint="vi",
            device="cpu",
            compute_type="int8",
            diarization_model_path=Path("/missing/community-1"),
            duration_seconds=12.0,
        )
    assert result is None

    waiting = processing_state(data_dir, meeting_id)
    assert waiting is not None
    transcription = next(step for step in waiting["steps"] if step["kind"] == "transcription")
    assert transcription["state"] == "waiting"
    assert transcription["waiting_reason"] == "diarization_rollback_fence"
    with sqlite3.connect(database_path(data_dir)) as connection:
        assert connection.execute("SELECT COUNT(*) FROM tasks").fetchone() == (0,)
        assert connection.execute(
            "SELECT active_task_id FROM processing_slot WHERE slot_id = 1"
        ).fetchone() == (None,)


def test_automatic_diarization_off_claim_releases_its_slot_when_fence_appears(
    tmp_path, monkeypatch
):
    data_dir, meeting_id = _ready_capable_workflow(
        tmp_path, asr=True, diarization=False, notes=False
    )
    state = processing_state(data_dir, meeting_id)
    assert state is not None
    transcription = next(step for step in state["steps"] if step["kind"] == "transcription")
    attempt = next(
        attempt for attempt in state["attempts"] if attempt["step_id"] == transcription["id"]
    )
    with _connect(data_dir) as connection, connection:
        connection.execute("BEGIN IMMEDIATE")
        admitted = admit_automatic_transcription(
            connection,
            workflow_id=state["id"],
            epoch=state["epoch"],
            request_id=attempt["request_id"],
            request_hash="c" * 64,
            model_path=Path("/models/whisper-small"),
            asr_model="whisper-small",
            language_hint="vi",
            device="cpu",
            compute_type="int8",
            diarization_model_path=Path("/missing/community-1"),
            duration_seconds=12.0,
        )
    assert admitted is not None
    task_id = admitted["task_id"]
    monkeypatch.setenv("ASR_DIARIZATION_ROLLBACK_FENCE", "1")

    assert claim_next_task(data_dir, owner_id="rollback-owner", role="transcription") is None

    with sqlite3.connect(database_path(data_dir)) as connection:
        assert connection.execute(
            "SELECT status, error_code FROM tasks WHERE id = ?", (task_id,)
        ).fetchone() == ("canceled", "diarization_rollback_fence")
        assert connection.execute(
            "SELECT active_task_id FROM processing_slot WHERE slot_id = 1"
        ).fetchone() == (None,)
    settled = processing_state(data_dir, meeting_id)
    assert settled is not None
    transcription = next(step for step in settled["steps"] if step["kind"] == "transcription")
    assert transcription["state"] == "waiting"
    assert transcription["waiting_reason"] == "diarization_rollback_fence"
    assert settled["state"] == "waiting"
    assert any(
        attempt["state"] == "waiting" and attempt["attempt_number"] == 2
        for attempt in settled["attempts"]
    )


def test_ready_fence_retains_b_snapshot_until_gate_reopens_and_later_defaults_are_future_only(
    settings,
):
    initialize(settings.data_dir)
    set_processing_stage_gate(settings.data_dir, admission="disabled", reason="maintenance")
    owner = _identity("owner-stage-policy-0003")
    payload = _payload("fenced-1", stage_policy={"format_version": 1})
    created, status = create_recording_session(
        settings.data_dir,
        identity=owner,
        payload=payload,
        backend_id="b" * 32,
        settings=settings,
    )
    assert status == 201
    with sqlite3.connect(database_path(settings.data_dir)) as connection:
        session = connection.execute(
            "SELECT meeting_id FROM recordings WHERE extension_session_id = ?",
            (created["id"],),
        ).fetchone()
        assert session is not None
        meeting_id = session[0]
        connection.execute(
            "UPDATE processing_preferences SET stage_policy_format = 1, "
            "stage_asr_enabled = 1, stage_diarization_enabled = 0, stage_notes_enabled = 1 "
            "WHERE id = 1"
        )
        connection.execute(
            "UPDATE extension_recording_sessions SET state = 'archived' WHERE id = ?",
            (created["id"],),
        )
        connection.execute(
            "UPDATE recordings SET storage_key = ?, content_type = 'audio/mp4', "
            "duration_seconds = 12 "
            "WHERE extension_session_id = ?",
            (f"recordings/{created['id']}.m4a", created["id"]),
        )
        connection.execute(
            "UPDATE extension_recording_sessions SET state = 'ready' WHERE id = ?",
            (created["id"],),
        )
        connection.commit()
    # Use the real ready handoff helper so receipt/derivative/workflow are one transaction.
    with _connect(settings.data_dir) as connection, connection:
        connection.execute("BEGIN IMMEDIATE")
        from asr_studio.processing import ready_handoff_tx

        assert ready_handoff_tx(connection, created["id"]) is not None
    state = processing_state(settings.data_dir, meeting_id)
    assert state is not None
    assert state["state"] == "needs_attention"
    assert state["stage_policy"] == {
        "format_version": 1,
        "asr": True,
        "diarization": False,
        "notes": True,
    }
    assert (
        next(step for step in state["steps"] if step["kind"] == "transcription")["waiting_reason"]
        == "stage_policy_admission_disabled"
    )
    with sqlite3.connect(database_path(settings.data_dir)) as connection:
        assert connection.execute("SELECT COUNT(*) FROM tasks").fetchone() == (0,)
        connection.execute(
            "UPDATE processing_preferences SET stage_asr_enabled = 0, "
            "stage_diarization_enabled = 0, stage_notes_enabled = 0 WHERE id = 1"
        )
        connection.commit()
    unchanged = processing_state(settings.data_dir, meeting_id)
    assert unchanged is not None
    assert unchanged["stage_policy"] == state["stage_policy"]

    with sqlite3.connect(database_path(settings.data_dir)) as connection:
        connection.execute(
            "UPDATE processing_cutover_gate SET admission = 'enabled', reason = NULL WHERE id = 1"
        )
        connection.commit()
    assert reconcile_stage_policy_gate(settings.data_dir) == 1
    reopened = processing_state(settings.data_dir, meeting_id)
    assert reopened is not None
    assert reopened["state"] == "waiting"
    assert reopened["stage_policy"] == state["stage_policy"]


def test_notes_off_keeps_transcript_and_never_admits_automatic_notes(tmp_path):
    data_dir, meeting_id = _ready_capable_workflow(
        tmp_path, asr=True, diarization=False, notes=False
    )
    state = processing_state(data_dir, meeting_id)
    assert state is not None
    transcription = next(step for step in state["steps"] if step["kind"] == "transcription")
    attempt = next(
        attempt for attempt in state["attempts"] if attempt["step_id"] == transcription["id"]
    )
    with _connect(data_dir) as connection, connection:
        connection.execute("BEGIN IMMEDIATE")
        admitted = admit_automatic_transcription(
            connection,
            workflow_id=state["id"],
            epoch=state["epoch"],
            request_id=attempt["request_id"],
            request_hash="n" * 64,
            model_path=Path("/models/whisper-small"),
            asr_model="whisper-small",
            language_hint="vi",
            device="cpu",
            compute_type="int8",
            diarization_model_path=Path("/missing/community-1"),
            duration_seconds=12.0,
        )
    assert admitted is not None
    claimed = claim_next_task(data_dir, owner_id="stage-off-owner", role="transcription")
    assert claimed is not None
    with sqlite3.connect(database_path(data_dir)) as connection:
        connection.execute("UPDATE tasks SET stage = 'publishing' WHERE id = ?", (claimed["id"],))
    generation = publish_complete_generation(
        data_dir,
        claimed["id"],
        owner_id="stage-off-owner",
        segments=[{"id": "a" * 32, "start_seconds": 0, "end_seconds": 1, "text": "Transcript."}],
        alignment_policy=None,
        diarization_model_name=None,
        language_probability=None,
        elapsed_seconds=0.1,
    )
    assert generation is not None
    final_state = processing_state(data_dir, meeting_id)
    assert final_state is not None
    assert final_state["state"] == "succeeded"
    assert (
        next(step for step in final_state["steps"] if step["kind"] == "notes")["state"] == "skipped"
    )
    with sqlite3.connect(database_path(data_dir)) as connection:
        assert connection.execute(
            "SELECT COUNT(*) FROM tasks WHERE processing_workflow_id = ? AND kind = 'notes'",
            (state["id"],),
        ).fetchone() == (0,)
        assert connection.execute(
            "SELECT COUNT(*) FROM notes_sources WHERE meeting_id = ?", (meeting_id,)
        ).fetchone() == (0,)


def test_gate_toggle_preserves_completed_transcript_and_notes_waiting(tmp_path):
    data_dir, meeting_id = _ready_capable_workflow(
        tmp_path, asr=True, diarization=False, notes=True
    )
    state = processing_state(data_dir, meeting_id)
    assert state is not None
    transcription = next(step for step in state["steps"] if step["kind"] == "transcription")
    transcription_attempt = next(
        attempt for attempt in state["attempts"] if attempt["step_id"] == transcription["id"]
    )
    with _connect(data_dir) as connection, connection:
        connection.execute("BEGIN IMMEDIATE")
        admitted = admit_automatic_transcription(
            connection,
            workflow_id=state["id"],
            epoch=state["epoch"],
            request_id=transcription_attempt["request_id"],
            request_hash="c" * 64,
            model_path=Path("/models/whisper-small"),
            asr_model="whisper-small",
            language_hint="vi",
            device="cpu",
            compute_type="int8",
            diarization_model_path=Path("/missing/community-1"),
            duration_seconds=12.0,
        )
    assert admitted is not None
    claimed = claim_next_task(data_dir, owner_id="gate-complete-owner", role="transcription")
    assert claimed is not None
    with sqlite3.connect(database_path(data_dir)) as connection:
        connection.execute("UPDATE tasks SET stage = 'publishing' WHERE id = ?", (claimed["id"],))
    assert publish_complete_generation(
        data_dir,
        claimed["id"],
        owner_id="gate-complete-owner",
        segments=[{"id": "d" * 32, "start_seconds": 0, "end_seconds": 1, "text": "Complete."}],
        alignment_policy=None,
        diarization_model_name=None,
        language_probability=None,
        elapsed_seconds=0.1,
    )
    complete = processing_state(data_dir, meeting_id)
    assert complete is not None
    notes = next(step for step in complete["steps"] if step["kind"] == "notes")
    assert complete["state"] == "waiting"
    assert next(step for step in complete["steps"] if step["kind"] == "transcription")["state"] == (
        "succeeded"
    )
    assert notes["state"] == "waiting"
    assert notes["waiting_reason"] == "provider_unconfigured"
    attempt_ids = {attempt["step_id"]: attempt["id"] for attempt in complete["attempts"]}

    with sqlite3.connect(database_path(data_dir)) as connection:
        connection.execute(
            "UPDATE processing_cutover_gate SET admission = 'disabled', reason = 'maintenance' "
            "WHERE id = 1"
        )
        connection.commit()
    assert reconcile_stage_policy_gate(data_dir) == 1
    disabled = processing_state(data_dir, meeting_id)
    assert disabled is not None
    assert disabled["state"] == "needs_attention"
    assert next(step for step in disabled["steps"] if step["kind"] == "transcription")["state"] == (
        "succeeded"
    )
    disabled_notes = next(step for step in disabled["steps"] if step["kind"] == "notes")
    assert disabled_notes["waiting_reason"] == "provider_unconfigured"

    with sqlite3.connect(database_path(data_dir)) as connection:
        connection.execute(
            "UPDATE processing_cutover_gate SET admission = 'enabled', reason = NULL WHERE id = 1"
        )
        connection.commit()
    assert reconcile_stage_policy_gate(data_dir) == 1
    reopened = processing_state(data_dir, meeting_id)
    assert reopened is not None
    assert reopened["state"] == "waiting"
    assert next(step for step in reopened["steps"] if step["kind"] == "transcription")["state"] == (
        "succeeded"
    )
    reopened_notes = next(step for step in reopened["steps"] if step["kind"] == "notes")
    assert reopened_notes["waiting_reason"] == "provider_unconfigured"
    assert {attempt["step_id"]: attempt["id"] for attempt in reopened["attempts"]} == attempt_ids


def test_asr_off_preserves_skipped_workflow_after_later_manual_transcript(tmp_path, monkeypatch):
    data_dir, meeting_id = _ready_capable_workflow(
        tmp_path, asr=False, diarization=False, notes=True
    )
    monkeypatch.setattr("asr_studio.tasks.prepared_engine_directory", lambda *_args: None)
    monkeypatch.setattr(
        "asr_studio.tasks.prepared_diarization_directory",
        lambda path: path,
    )
    accepted = accept_transcription_task(
        data_dir,
        meeting_id=meeting_id,
        request_id="manual-after-off-01",
        model_path=Path("/models/whisper-small"),
        language_hint="vi",
        device="cpu",
        compute_type="int8",
        worker_ready=True,
        asr_model="whisper-small",
        asr_choice="whisper-small",
    )
    claimed = claim_next_task(data_dir, owner_id="manual-after-off-owner", role="transcription")
    assert claimed is not None and claimed["id"] == accepted["id"]
    with sqlite3.connect(database_path(data_dir)) as connection:
        connection.execute("UPDATE tasks SET stage = 'publishing' WHERE id = ?", (claimed["id"],))
    assert publish_complete_generation(
        data_dir,
        claimed["id"],
        owner_id="manual-after-off-owner",
        segments=[{"id": "c" * 32, "start_seconds": 0, "end_seconds": 1, "text": "Manual."}],
        language_probability=None,
        elapsed_seconds=0.1,
    )
    state = processing_state(data_dir, meeting_id)
    assert state is not None
    assert state["state"] == "succeeded"
    assert all(step["state"] == "skipped" for step in state["steps"])


def test_disabled_gate_fences_retry_settings_and_source_adoption_before_rearming(tmp_path):
    data_dir, meeting_id = _ready_capable_workflow(
        tmp_path, asr=True, diarization=False, notes=True
    )
    state = processing_state(data_dir, meeting_id)
    assert state is not None
    notes_step = next(step for step in state["steps"] if step["kind"] == "notes")
    source_snapshot_id = "s" * 32
    with sqlite3.connect(database_path(data_dir)) as connection:
        connection.execute(
            "UPDATE processing_cutover_gate SET admission = 'disabled', reason = 'maintenance' "
            "WHERE id = 1"
        )
        connection.execute(
            "UPDATE processing_steps SET state = 'failed', "
            "waiting_reason = 'provider_unavailable', "
            "source_snapshot_id = ?, recipe_version = 1 WHERE id = ?",
            (source_snapshot_id, notes_step["id"]),
        )
        connection.commit()

    with pytest.raises(ProcessingError) as retry_error:
        retry_notes(
            data_dir,
            meeting_id,
            request_id="retry-gate-fence-01",
            expected_epoch=state["epoch"],
            source_snapshot_id=source_snapshot_id,
            confirmed_recipe_version=1,
        )
    assert retry_error.value.code == "stage_policy_admission_disabled"

    with pytest.raises(ProcessingError) as settings_error:
        apply_current_settings(
            data_dir,
            meeting_id,
            expected_epoch=state["epoch"],
            expected_preferences_version=state["preferences_version"],
        )
    assert settings_error.value.code == "stage_policy_admission_disabled"

    current_source = state["current_source"]
    assert current_source is not None
    with pytest.raises(ProcessingError) as source_error:
        use_current_source(
            data_dir,
            meeting_id,
            expected_epoch=state["epoch"],
            expected_generation_id=current_source["generation_id"],
            expected_source_version=current_source["source_version"],
            expected_metadata_version=current_source["metadata_version"],
            expected_notes_source_version=current_source["notes_source_version"],
        )
    assert source_error.value.code == "stage_policy_admission_disabled"

    after = processing_state(data_dir, meeting_id)
    assert after is not None
    assert after["epoch"] == state["epoch"]
    assert len(after["attempts"]) == len(state["attempts"])


@pytest.mark.parametrize("claim_running", [False, True])
def test_gate_reconcile_drains_accepted_or_running_capable_task(tmp_path, claim_running):
    data_dir, meeting_id = _ready_capable_workflow(
        tmp_path, asr=True, diarization=False, notes=False
    )
    state = processing_state(data_dir, meeting_id)
    assert state is not None
    transcription = next(step for step in state["steps"] if step["kind"] == "transcription")
    attempt = next(
        attempt for attempt in state["attempts"] if attempt["step_id"] == transcription["id"]
    )
    with _connect(data_dir) as connection, connection:
        connection.execute("BEGIN IMMEDIATE")
        admitted = admit_automatic_transcription(
            connection,
            workflow_id=state["id"],
            epoch=state["epoch"],
            request_id=attempt["request_id"],
            request_hash="g" * 64,
            model_path=Path("/models/whisper-small"),
            asr_model="whisper-small",
            language_hint="vi",
            device="cpu",
            compute_type="int8",
            diarization_model_path=Path("/missing/community-1"),
            duration_seconds=12.0,
        )
    assert admitted is not None
    task_id = admitted["task_id"]
    owner_id = "gate-drain-owner"
    if claim_running:
        claimed = claim_next_task(data_dir, owner_id=owner_id, role="transcription")
        assert claimed is not None and claimed["id"] == task_id
    with sqlite3.connect(database_path(data_dir)) as connection:
        connection.execute(
            "UPDATE processing_cutover_gate SET admission = 'disabled', reason = 'maintenance' "
            "WHERE id = 1"
        )
        connection.commit()

    assert reconcile_stage_policy_gate(data_dir) == 1
    with sqlite3.connect(database_path(data_dir)) as connection:
        task = connection.execute("SELECT status FROM tasks WHERE id = ?", (task_id,)).fetchone()
        slot = connection.execute(
            "SELECT active_task_id FROM processing_slot WHERE slot_id = 1"
        ).fetchone()
    assert task == (("stopping" if claim_running else "canceled"),)
    assert slot == ((task_id if claim_running else None),)
    fenced_state = processing_state(data_dir, meeting_id)
    assert fenced_state is not None
    assert (
        next(step for step in fenced_state["steps"] if step["kind"] == "notes")["state"]
        == "skipped"
    )

    if claim_running:
        assert finish_interrupted_task(
            data_dir,
            task_id,
            owner_id=owner_id,
            elapsed_seconds=0.1,
            message="Stage policy gate disabled.",
        )
        with sqlite3.connect(database_path(data_dir)) as connection:
            assert connection.execute(
                "SELECT status FROM tasks WHERE id = ?", (task_id,)
            ).fetchone() == ("canceled",)
            assert connection.execute(
                "SELECT active_task_id FROM processing_slot WHERE slot_id = 1"
            ).fetchone() == (None,)


@pytest.mark.parametrize("reopen_before_settlement", [False, True])
def test_started_notes_cutover_holds_for_explicit_retry_after_worker_settles(
    tmp_path, monkeypatch, reopen_before_settlement
):
    data_dir, meeting_id, before = _ready_capable_notes_workflow(tmp_path)
    admitted = _admit_capable_notes(data_dir, meeting_id)
    assert admitted is not None
    task = claim_next_task(data_dir, owner_id="stage-notes-owner", role="notes")
    assert task is not None and task["id"] == admitted["task_id"]

    requests: list[dict[str, object]] = []
    request_started = threading.Event()
    release_request = threading.Event()

    class RequestCountingProvider:
        def __init__(self, _directory, *, callback_url):
            assert callback_url == ""

        def generate_notes_document(self, **kwargs):
            requests.append(kwargs)
            request_started.set()
            assert release_request.wait(5)
            raise ChatGPTError(503, "provider_unavailable", "Synthetic provider failure.")

    monkeypatch.setenv("ASR_PROVIDER_DIR", str(tmp_path / "provider"))
    monkeypatch.setattr(notes_runner, "ChatGPTProvider", RequestCountingProvider)
    result: dict[str, int] = {}

    def run_provider_request():
        result["code"] = notes_runner.run_notes_task(data_dir, task["id"], "stage-notes-owner")

    provider_thread = threading.Thread(target=run_provider_request)
    provider_thread.start()
    assert request_started.wait(5), "the provider request did not start"

    set_processing_stage_gate(data_dir, admission="disabled", reason="notes-cutover")
    # The setter itself fences an in-flight task before the historical second
    # reconciliation call can run.
    fenced = processing_state(data_dir, meeting_id)
    assert fenced is not None
    fenced_notes = next(step for step in fenced["steps"] if step["kind"] == "notes")
    assert fenced_notes["state"] == "needs_attention"
    assert fenced_notes["waiting_reason"] == "stage_policy_admission_disabled"
    with sqlite3.connect(database_path(data_dir)) as connection:
        assert (
            connection.execute(
                "SELECT started_at, status FROM tasks WHERE id = ?", (task["id"],)
            ).fetchone()[0]
            is not None
        )
        assert connection.execute(
            "SELECT status FROM tasks WHERE id = ?", (task["id"],)
        ).fetchone() == ("stopping",)

    if reopen_before_settlement:
        set_processing_stage_gate(data_dir, admission="enabled")
        assert reconcile_stage_policy_gate(data_dir) == 0

    release_request.set()
    provider_thread.join(timeout=5)
    assert not provider_thread.is_alive()
    assert result["code"] == 1
    assert finish_canceled_task(
        data_dir, task["id"], owner_id="stage-notes-owner", elapsed_seconds=0.1
    )
    assert processing_stage_policy_status(data_dir)["drained"] is True

    if not reopen_before_settlement:
        set_processing_stage_gate(data_dir, admission="enabled")
    assert reconcile_stage_policy_gate(data_dir) == 1
    held = processing_state(data_dir, meeting_id)
    assert held is not None
    held_notes = next(step for step in held["steps"] if step["kind"] == "notes")
    assert held["state"] == "needs_attention"
    assert held_notes["state"] == "needs_attention"
    assert held_notes["waiting_reason"] == "canceled_by_operator"
    assert (
        held_notes["source_snapshot_id"]
        == next(step for step in before["steps"] if step["kind"] == "notes")["source_snapshot_id"]
    )
    assert len(held["attempts"]) == len(before["attempts"])
    assert held["actions"]["retry_notes"] is True

    scheduler = _notes_scheduler(data_dir, tmp_path, monkeypatch)
    assert scheduler.reconcile_once() == 0
    with sqlite3.connect(database_path(data_dir)) as connection:
        assert connection.execute(
            "SELECT COUNT(*) FROM tasks WHERE processing_workflow_id = ? AND kind = 'notes'",
            (held["id"],),
        ).fetchone() == (1,)

    source_snapshot_id = held_notes["source_snapshot_id"]
    with pytest.raises(ProcessingError) as source_error:
        retry_notes(
            data_dir,
            meeting_id,
            request_id="notes-retry-wrong-source",
            expected_epoch=held["epoch"],
            source_snapshot_id="x" * 32,
            confirmed_recipe_version=held_notes["recipe_version"],
        )
    assert source_error.value.code == "source_confirmation_required"
    retried = retry_notes(
        data_dir,
        meeting_id,
        request_id="notes-retry-after-cutover",
        expected_epoch=held["epoch"],
        source_snapshot_id=source_snapshot_id,
        confirmed_recipe_version=held_notes["recipe_version"],
    )
    assert retried["epoch"] == held["epoch"] + 1
    assert len(retried["attempts"]) == len(held["attempts"]) + 1
    assert scheduler.reconcile_once() == 1
    retry_task = claim_next_task(data_dir, owner_id="stage-notes-retry-owner", role="notes")
    assert retry_task is not None
    assert retry_task["id"] != task["id"]

    # A second provider request exists only after the explicit retry admitted a new task.
    assert notes_runner.run_notes_task(data_dir, retry_task["id"], "stage-notes-retry-owner") == 1
    assert len(requests) == 2
    assert fail_task(
        data_dir,
        retry_task["id"],
        owner_id="stage-notes-retry-owner",
        error_code="provider_unavailable",
        message="Synthetic provider failure.",
        elapsed_seconds=0.1,
    )


@pytest.mark.parametrize("settlement", ["failed", "interrupted"])
def test_started_notes_terminal_attempts_remain_held_after_gate_reopens(tmp_path, settlement):
    data_dir, meeting_id, before = _ready_capable_notes_workflow(tmp_path)
    admitted = _admit_capable_notes(data_dir, meeting_id)
    assert admitted is not None
    task = claim_next_task(data_dir, owner_id="stage-notes-terminal-owner", role="notes")
    assert task is not None and task["id"] == admitted["task_id"]
    with sqlite3.connect(database_path(data_dir)) as connection:
        connection.execute(
            "UPDATE processing_cutover_gate SET admission = 'disabled', reason = 'notes-cutover' "
            "WHERE id = 1"
        )
        connection.commit()

    if settlement == "failed":
        assert fail_task(
            data_dir,
            task["id"],
            owner_id="stage-notes-terminal-owner",
            error_code="provider_unavailable",
            message="Synthetic provider failure.",
            elapsed_seconds=0.1,
        )
    else:
        assert recover_abandoned_tasks(data_dir, role="notes") == [task["id"]]

    fenced = processing_state(data_dir, meeting_id)
    assert fenced is not None
    assert next(step for step in fenced["steps"] if step["kind"] == "notes")["waiting_reason"] == (
        "stage_policy_admission_disabled"
    )
    set_processing_stage_gate(data_dir, admission="enabled")
    assert reconcile_stage_policy_gate(data_dir) == 1
    held = processing_state(data_dir, meeting_id)
    assert held is not None
    notes = next(step for step in held["steps"] if step["kind"] == "notes")
    assert held["state"] == "needs_attention"
    assert notes["state"] == "needs_attention"
    assert notes["waiting_reason"] == "canceled_by_operator"
    assert (
        notes["source_snapshot_id"]
        == next(step for step in before["steps"] if step["kind"] == "notes")["source_snapshot_id"]
    )
    assert len(held["attempts"]) == len(before["attempts"])


@pytest.mark.parametrize("admit_before_cutover", [False, True])
def test_never_started_notes_reopen_after_cutover(tmp_path, monkeypatch, admit_before_cutover):
    data_dir, meeting_id, _before = _ready_capable_notes_workflow(tmp_path)
    if admit_before_cutover:
        admitted = _admit_capable_notes(data_dir, meeting_id)
        assert admitted is not None
    set_processing_stage_gate(data_dir, admission="disabled", reason="notes-cutover")
    assert reconcile_stage_policy_gate(data_dir) == 1
    set_processing_stage_gate(data_dir, admission="enabled")
    reopened = processing_state(data_dir, meeting_id)
    assert reopened is not None
    assert reconcile_stage_policy_gate(data_dir) == 1
    reopened = processing_state(data_dir, meeting_id)
    assert reopened is not None
    notes = next(step for step in reopened["steps"] if step["kind"] == "notes")
    assert reopened["state"] == "waiting"
    assert notes["state"] == "waiting"
    assert notes["waiting_reason"] is None
    with sqlite3.connect(database_path(data_dir)) as connection:
        task_rows = connection.execute(
            "SELECT status, started_at FROM tasks "
            "WHERE processing_workflow_id = ? AND kind = 'notes'",
            (reopened["id"],),
        ).fetchall()
    assert all(started_at is None for _status, started_at in task_rows)

    scheduler = _notes_scheduler(data_dir, tmp_path, monkeypatch)
    assert scheduler.reconcile_once() == 1
    with sqlite3.connect(database_path(data_dir)) as connection:
        assert connection.execute(
            "SELECT COUNT(*) FROM tasks WHERE processing_workflow_id = ? AND kind = 'notes'",
            (reopened["id"],),
        ).fetchone() == (2 if admit_before_cutover else 1,)


def test_failed_notes_before_cutover_stays_held_across_requeue_and_restart(tmp_path, monkeypatch):
    """A started failed attempt in the current epoch cannot be resent by gate reopen."""
    data_dir, meeting_id, _before = _ready_capable_notes_workflow(tmp_path)
    admitted = _admit_capable_notes(data_dir, meeting_id)
    assert admitted is not None
    task = claim_next_task(data_dir, owner_id="stage-notes-before-cutover", role="notes")
    assert task is not None and task["id"] == admitted["task_id"]

    requests: list[dict[str, object]] = []

    class RequestCountingProvider:
        def __init__(self, _directory, *, callback_url):
            assert callback_url == ""

        def generate_notes_document(self, **kwargs):
            requests.append(kwargs)
            raise ChatGPTError(503, "provider_unavailable", "Synthetic provider failure.")

    monkeypatch.setenv("ASR_PROVIDER_DIR", str(tmp_path / "provider"))
    monkeypatch.setattr(notes_runner, "ChatGPTProvider", RequestCountingProvider)
    assert notes_runner.run_notes_task(data_dir, task["id"], "stage-notes-before-cutover") == 1
    assert len(requests) == 1
    assert fail_task(
        data_dir,
        task["id"],
        owner_id="stage-notes-before-cutover",
        error_code="provider_unavailable",
        message="Synthetic provider failure.",
        elapsed_seconds=0.1,
    )

    # The automatic retry is already queued with a backoff before maintenance starts.
    scheduler = _notes_scheduler(data_dir, tmp_path, monkeypatch)
    scheduler._requeue_failed_steps()
    queued = processing_state(data_dir, meeting_id)
    assert queued is not None
    queued_notes = next(step for step in queued["steps"] if step["kind"] == "notes")
    assert queued_notes["state"] == "waiting"
    assert queued_notes["waiting_reason"] == "provider_unavailable"
    assert queued_notes["attempt_number"] == 2

    set_processing_stage_gate(data_dir, admission="disabled", reason="notes-cutover")
    # Simulate the CLI process stopping after the setter returns, before its
    # historical second reconciliation call.  Disable must already have
    # fenced the queued retry durably.
    fenced = processing_state(data_dir, meeting_id)
    assert fenced is not None
    fenced_notes = next(step for step in fenced["steps"] if step["kind"] == "notes")
    assert fenced_notes["state"] == "needs_attention"
    assert fenced_notes["waiting_reason"] == "stage_policy_admission_disabled"

    # Reconciliation in a fresh scheduler process and time beyond the retry backoff still holds it.
    set_processing_stage_gate(data_dir, admission="enabled")
    restarted = _notes_scheduler(data_dir, tmp_path, monkeypatch)
    restarted.clock = lambda: 100.0
    assert reconcile_stage_policy_gate(data_dir) == 1
    held = processing_state(data_dir, meeting_id)
    assert held is not None
    held_notes = next(step for step in held["steps"] if step["kind"] == "notes")
    assert held_notes["state"] == "needs_attention"
    assert held_notes["waiting_reason"] == "canceled_by_operator"
    assert restarted.reconcile_once() == 0
    assert len(requests) == 1

    # Only the existing explicit source/recipe-confirmed action creates a new epoch and request.
    retried = retry_notes(
        data_dir,
        meeting_id,
        request_id="notes-before-cutover-explicit-retry",
        expected_epoch=held["epoch"],
        source_snapshot_id=held_notes["source_snapshot_id"],
        confirmed_recipe_version=held_notes["recipe_version"],
    )
    assert retried["epoch"] == held["epoch"] + 1
    assert restarted.reconcile_once() == 1
    retry_task = claim_next_task(data_dir, owner_id="stage-notes-after-retry", role="notes")
    assert retry_task is not None and retry_task["id"] != task["id"]
    assert notes_runner.run_notes_task(data_dir, retry_task["id"], "stage-notes-after-retry") == 1
    assert len(requests) == 2


def test_late_notes_provider_diagnostic_cannot_overwrite_explicit_new_epoch(tmp_path, monkeypatch):
    data_dir, meeting_id, _before = _ready_capable_notes_workflow(tmp_path)
    initial = processing_state(data_dir, meeting_id)
    assert initial is not None
    initial_notes = next(step for step in initial["steps"] if step["kind"] == "notes")

    entered = threading.Event()
    release = threading.Event()

    class PausedProvider:
        def __init__(self):
            self.store = SimpleNamespace(operation=lambda: nullcontext())

        def assert_notes_acceptable(self):
            entered.set()
            assert release.wait(5)
            raise RuntimeError("late synthetic provider failure")

        def notes_task_pin(self):
            return {
                "provider": "chatgpt",
                "connection_version": 7,
                "model": "stub-model",
                "reasoning_effort": "high",
            }

    monkeypatch.setattr("asr_studio.processing.notes_service.is_ready", lambda _path: True)
    provider = PausedProvider()
    scheduler = AutomaticProcessingScheduler(
        Settings(data_dir=data_dir, auth_dir=tmp_path / "auth"),
        provider,
        provider,
        clock=lambda: 0.0,
        sleep=lambda _seconds: None,
    )
    result: dict[str, int] = {}

    def run_scheduler():
        result["admitted"] = scheduler._admit_notes()

    scheduler_thread = threading.Thread(target=run_scheduler)
    scheduler_thread.start()
    assert entered.wait(5), "the provider prerequisite check did not pause"

    retried = retry_notes(
        data_dir,
        meeting_id,
        request_id="notes-late-diagnostic-retry",
        expected_epoch=initial["epoch"],
        source_snapshot_id=initial_notes["source_snapshot_id"],
        confirmed_recipe_version=initial_notes["recipe_version"],
    )
    release.set()
    scheduler_thread.join(timeout=5)
    assert not scheduler_thread.is_alive()
    assert result["admitted"] == 0

    current = processing_state(data_dir, meeting_id)
    assert current is not None
    current_notes = next(step for step in current["steps"] if step["kind"] == "notes")
    assert current["epoch"] == retried["epoch"] == initial["epoch"] + 1
    assert current_notes["attempt_number"] == initial_notes["attempt_number"] + 1
    assert current_notes["state"] == "waiting"
    assert current_notes["waiting_reason"] is None


def test_late_notes_readiness_diagnostic_preserves_cutover_hold_and_recovers(tmp_path, monkeypatch):
    data_dir, meeting_id, _before = _ready_capable_notes_workflow(tmp_path)
    entered = threading.Event()
    release = threading.Event()

    def paused_readiness(_path):
        entered.set()
        assert release.wait(5)
        return False

    scheduler = _notes_scheduler(data_dir, tmp_path, monkeypatch)
    monkeypatch.setattr("asr_studio.processing.notes_service.is_ready", paused_readiness)
    result: dict[str, int] = {}

    def run_scheduler():
        result["admitted"] = scheduler._admit_notes()

    scheduler_thread = threading.Thread(target=run_scheduler)
    scheduler_thread.start()
    assert entered.wait(5), "the Notes readiness check did not pause"

    set_processing_stage_gate(data_dir, admission="disabled", reason="notes-cutover")
    fenced = processing_state(data_dir, meeting_id)
    assert fenced is not None
    fenced_notes = next(step for step in fenced["steps"] if step["kind"] == "notes")
    assert fenced_notes["state"] == "needs_attention"
    assert fenced_notes["waiting_reason"] == "stage_policy_admission_disabled"

    release.set()
    scheduler_thread.join(timeout=5)
    assert not scheduler_thread.is_alive()
    assert result["admitted"] == 0

    still_fenced = processing_state(data_dir, meeting_id)
    assert still_fenced is not None
    still_fenced_notes = next(step for step in still_fenced["steps"] if step["kind"] == "notes")
    assert still_fenced_notes["waiting_reason"] == "stage_policy_admission_disabled"

    set_processing_stage_gate(data_dir, admission="enabled")
    assert reconcile_stage_policy_gate(data_dir) == 1
    monkeypatch.setattr("asr_studio.processing.notes_service.is_ready", lambda _path: True)
    assert scheduler.reconcile_once() == 1
    with sqlite3.connect(database_path(data_dir)) as connection:
        assert connection.execute(
            "SELECT COUNT(*) FROM tasks WHERE processing_workflow_id = ? AND kind = 'notes'",
            (still_fenced["id"],),
        ).fetchone() == (1,)


def _malformed_persisted_session(tmp_path, marker):
    data_dir = tmp_path / "malformed-session"
    initialize(data_dir)
    settings = Settings(data_dir=data_dir, auth_dir=tmp_path / "auth")
    owner = _identity("o" * 16)
    created, status = create_recording_session(
        data_dir,
        identity=owner,
        payload=_payload("malformed-session", stage_policy={"format_version": 1}),
        backend_id="b" * 32,
        settings=settings,
    )
    assert status == 201
    with sqlite3.connect(database_path(data_dir)) as connection:
        connection.execute(
            "UPDATE extension_recording_sessions SET stage_policy_format = ?, state = 'archived' "
            "WHERE id = ?",
            (marker, created["id"]),
        )
        connection.execute(
            "UPDATE processing_cutover_gate SET admission = 'enabled', reason = NULL WHERE id = 1"
        )
        connection.commit()
    return data_dir, settings, owner, created["id"]


@pytest.mark.parametrize(
    "marker",
    [0.5, 1.5, "not-an-integer", float("inf"), sqlite3.Binary(b"raw-marker")],
    ids=["fractional-legacy", "fractional-capable", "text", "infinity", "blob"],
)
def test_malformed_persisted_session_format_is_safe_and_quarantined(tmp_path, marker):
    data_dir, settings, owner, session_id = _malformed_persisted_session(tmp_path, marker)
    summary = get_recording_session(
        data_dir,
        identity=owner,
        session_id=session_id,
        backend_id="b" * 32,
        settings=settings,
    )
    assert "stage_policy" in summary
    assert summary["stage_policy"]["format_version"] not in {0, 1}
    # The authenticated response must remain strict JSON even for SQLite REAL/BLOB values.
    json.dumps(summary, allow_nan=False)

    with _connect(data_dir) as connection, connection:
        connection.execute("BEGIN IMMEDIATE")
        assert publish_ready_derivative(
            connection,
            session_id,
            derivative_key=f"recordings/{session_id}.m4a",
            duration_seconds=12.0,
        )
    with sqlite3.connect(database_path(data_dir)) as connection:
        meeting_id = connection.execute(
            "SELECT meeting_id FROM recordings WHERE extension_session_id = ?", (session_id,)
        ).fetchone()[0]
    state = processing_state(data_dir, meeting_id)
    assert state is not None
    assert state["state"] == "needs_attention"
    assert state["stage_policy"]["known"] is False
    assert state["stage_policy"]["quarantined_format"] not in {0, 1}
    assert reconcile_stage_policy_gate(data_dir) == 1
    reconciled = processing_state(data_dir, meeting_id)
    assert reconciled is not None
    assert reconciled["state"] == "needs_attention"
    assert json.dumps(reconciled, allow_nan=False)
    with sqlite3.connect(database_path(data_dir)) as connection:
        assert connection.execute("SELECT COUNT(*) FROM tasks").fetchone() == (0,)


@pytest.mark.parametrize(
    "marker",
    [0.5, 1.5, "not-an-integer", float("inf"), sqlite3.Binary(b"raw-marker")],
    ids=["fractional-legacy", "fractional-capable", "text", "infinity", "blob"],
)
def test_malformed_persisted_preference_format_fails_closed_without_coercion(tmp_path, marker):
    data_dir = tmp_path / "malformed-preferences"
    initialize(data_dir)
    with sqlite3.connect(database_path(data_dir)) as connection:
        connection.execute(
            "UPDATE processing_preferences SET stage_policy_format = ? WHERE id = 1", (marker,)
        )
        connection.execute(
            "UPDATE processing_cutover_gate SET admission = 'enabled', reason = NULL WHERE id = 1"
        )
        connection.commit()
    projection = processing_stage_policy(data_dir)
    assert projection["format_version"] not in {0, 1}
    assert projection["admission"]["state"] == "disabled"
    assert projection["admission"]["reason"] == "unknown_stage_policy_format"
    assert projection["admission"]["format_version"] not in {0, 1}
    json.dumps(projection, allow_nan=False)


@pytest.mark.parametrize(
    "stored_intent",
    [
        '{"format_version":1e309}',
        '{"format_version":-1e309}',
        '{"format_version":NaN}',
        '{"format_version":Infinity}',
        '{"format_version":-Infinity}',
        '{"format_version":1,"extra":1e309}',
        '{"format_version":1.0}',
        '{"format_version":99}',
        '{"nested":' * 10000 + "null" + "}" * 10000,
    ],
    ids=[
        "overflow-positive",
        "overflow-negative",
        "nan",
        "infinity",
        "negative-infinity",
        "extra-overflow",
        "fractional",
        "unsupported",
        "deep-nesting",
    ],
)
def test_persisted_stage_intent_nonfinite_json_is_quarantined_without_response_nan(
    tmp_path, stored_intent
):
    data_dir, settings, owner, session_id = _malformed_persisted_session(tmp_path, 1)
    with sqlite3.connect(database_path(data_dir)) as connection:
        connection.execute(
            "UPDATE extension_recording_sessions SET stage_policy_intent_json = ? WHERE id = ?",
            (stored_intent, session_id),
        )
        connection.commit()

    summary = get_recording_session(
        data_dir,
        identity=owner,
        session_id=session_id,
        backend_id="b" * 32,
        settings=settings,
    )
    assert summary["stage_policy"]["intent"] is None
    json.dumps(summary, allow_nan=False)

    with _connect(data_dir) as connection, connection:
        connection.execute("BEGIN IMMEDIATE")
        assert publish_ready_derivative(
            connection,
            session_id,
            derivative_key=f"recordings/{session_id}.m4a",
            duration_seconds=12.0,
        )
    with sqlite3.connect(database_path(data_dir)) as connection:
        meeting_id = connection.execute(
            "SELECT meeting_id FROM recordings WHERE extension_session_id = ?", (session_id,)
        ).fetchone()[0]
    state = processing_state(data_dir, meeting_id)
    assert state is not None
    assert state["state"] == "needs_attention"
    assert state["action_blocked_reason"] == "unknown_stage_policy"


def _running_stage_for_cutover_settlement(tmp_path, stage):
    if stage == "notes":
        data_dir, meeting_id, before = _ready_capable_notes_workflow(tmp_path)
        admitted = _admit_capable_notes(data_dir, meeting_id)
    else:
        data_dir, meeting_id = _ready_capable_workflow(
            tmp_path, asr=True, diarization=False, notes=False
        )
        before = processing_state(data_dir, meeting_id)
        assert before is not None
        step = next(step for step in before["steps"] if step["kind"] == stage)
        attempt = next(a for a in before["attempts"] if a["step_id"] == step["id"])
        with _connect(data_dir) as connection, connection:
            connection.execute("BEGIN IMMEDIATE")
            admitted = admit_automatic_transcription(
                connection,
                workflow_id=before["id"],
                epoch=before["epoch"],
                request_id=attempt["request_id"],
                request_hash="h" * 64,
                model_path=Path("/models/whisper-small"),
                asr_model="whisper-small",
                language_hint="vi",
                device="cpu",
                compute_type="int8",
                diarization_model_path=Path("/missing/community-1"),
                duration_seconds=12.0,
            )
    assert admitted is not None
    task = claim_next_task(data_dir, owner_id="settlement-owner", role=stage)
    assert task is not None and task["id"] == admitted["task_id"]
    return data_dir, meeting_id, before, task


@pytest.mark.parametrize("stage", ["notes", "transcription"])
@pytest.mark.parametrize("settlement", ["canceled", "interrupted", "failed", "restarted"])
def test_cutover_settlement_after_reenable_preserves_workflow(tmp_path, stage, settlement):
    data_dir, meeting_id, before, task = _running_stage_for_cutover_settlement(tmp_path, stage)
    with sqlite3.connect(database_path(data_dir)) as connection:
        original_task_count = connection.execute("SELECT COUNT(*) FROM tasks").fetchone()[0]
    set_processing_stage_gate(data_dir, admission="disabled", reason="maintenance")
    set_processing_stage_gate(data_dir, admission="enabled")
    assert reconcile_stage_policy_gate(data_dir) == 0
    if settlement == "canceled":
        assert finish_canceled_task(
            data_dir, task["id"], owner_id="settlement-owner", elapsed_seconds=0.1
        )
    elif settlement == "interrupted":
        assert finish_interrupted_task(
            data_dir, task["id"], owner_id="settlement-owner", elapsed_seconds=0.1
        )
    elif settlement == "failed":
        assert fail_task(
            data_dir,
            task["id"],
            owner_id="settlement-owner",
            error_code="synthetic_failure",
            message="Synthetic runner failure.",
            elapsed_seconds=0.1,
        )
    else:
        assert recover_abandoned_tasks(data_dir, role=stage) == [task["id"]]
    settled = processing_state(data_dir, meeting_id)
    assert settled is not None
    assert settled["epoch"] == before["epoch"]
    assert settled["state"] == "needs_attention"
    assert processing_stage_policy_status(data_dir)["drained"] is True
    assert reconcile_stage_policy_gate(data_dir) == 1
    held = processing_state(data_dir, meeting_id)
    assert held is not None and held["epoch"] == before["epoch"]
    current = next(step for step in held["steps"] if step["kind"] == stage)
    if stage == "notes":
        pinned = next(step for step in before["steps"] if step["kind"] == "notes")
        assert current["source_snapshot_id"] == pinned["source_snapshot_id"]
        assert held["state"] == current["state"] == "needs_attention"
        assert current["waiting_reason"] == "canceled_by_operator"
        assert held["actions"]["retry_notes"] is True
    else:
        assert held["state"] == current["state"] == "waiting"
        assert current["waiting_reason"] is None
    with sqlite3.connect(database_path(data_dir)) as connection:
        assert connection.execute("SELECT COUNT(*) FROM tasks").fetchone() == (original_task_count,)


@pytest.mark.parametrize("stage", ["notes", "transcription"])
@pytest.mark.parametrize("reenable", [False, True])
def test_explicit_workflow_cancel_wins_over_cutover_settlement(tmp_path, stage, reenable):
    data_dir, meeting_id, before, task = _running_stage_for_cutover_settlement(tmp_path, stage)
    set_processing_stage_gate(data_dir, admission="disabled", reason="maintenance")
    if reenable:
        set_processing_stage_gate(data_dir, admission="enabled")
    canceled = cancel_workflow(
        data_dir,
        meeting_id,
        request_id="explicit-cancel-during-cutover",
        expected_epoch=before["epoch"],
    )
    assert canceled["state"] == "canceled"
    assert finish_canceled_task(
        data_dir, task["id"], owner_id="settlement-owner", elapsed_seconds=0.1
    )
    after = processing_state(data_dir, meeting_id)
    assert after is not None
    assert after["state"] == "canceled" and after["epoch"] == canceled["epoch"]
    step = next(step for step in after["steps"] if step["kind"] == stage)
    assert step["state"] == "canceled" and step["waiting_reason"] == "canceled_by_operator"
    assert not any(after["actions"].values())
    assert reconcile_stage_policy_gate(data_dir) == 0


@pytest.mark.parametrize("stage", ["notes", "transcription"])
@pytest.mark.parametrize("settlement", ["canceled", "interrupted", "failed", "restarted"])
def test_normal_cancel_settles_running_step_without_changing_completed_stages(
    tmp_path, stage, settlement
):
    data_dir, meeting_id, before, task = _running_stage_for_cutover_settlement(tmp_path, stage)
    assert processing_stage_policy_status(data_dir)["admission"]["state"] == "enabled"
    running = processing_state(data_dir, meeting_id)
    assert running is not None
    step_before = next(step for step in running["steps"] if step["kind"] == stage)
    assert step_before["state"] == "running"
    completed_before = {
        step["id"]: step["state"]
        for step in running["steps"]
        if step["state"] in {"succeeded", "skipped"}
    }
    canceled = cancel_workflow(
        data_dir,
        meeting_id,
        request_id="ordinary-cancel-no-cutover",
        expected_epoch=before["epoch"],
    )
    if settlement == "canceled":
        assert finish_canceled_task(
            data_dir, task["id"], owner_id="settlement-owner", elapsed_seconds=0.1
        )
    elif settlement == "interrupted":
        assert finish_interrupted_task(
            data_dir, task["id"], owner_id="settlement-owner", elapsed_seconds=0.1
        )
    elif settlement == "failed":
        assert fail_task(
            data_dir,
            task["id"],
            owner_id="settlement-owner",
            error_code="synthetic_failure",
            message="Synthetic runner failure.",
            elapsed_seconds=0.1,
        )
    else:
        assert recover_abandoned_tasks(data_dir, role=stage) == [task["id"]]
    after = processing_state(data_dir, meeting_id)
    assert after is not None
    assert after["state"] == "canceled" and after["epoch"] == canceled["epoch"]
    step = next(step for step in after["steps"] if step["kind"] == stage)
    assert step["state"] == "canceled" and step["waiting_reason"] == "canceled_by_operator"
    assert step["source_snapshot_id"] == step_before["source_snapshot_id"]
    assert {
        s["id"]: s["state"] for s in after["steps"] if s["id"] in completed_before
    } == completed_before
    assert not any(after["actions"].values())
    assert processing_stage_policy_status(data_dir)["drained"] is True
    assert reconcile_stage_policy_gate(data_dir) == 0
    assert recover_abandoned_tasks(data_dir, role=stage) == []
    reloaded = processing_state(data_dir, meeting_id)
    assert reloaded is not None
    assert next(s for s in reloaded["steps"] if s["kind"] == stage)["state"] == "canceled"


class _DisconnectedNotesProvider:
    """Offline provider whose pin read fails like a disconnected ChatGPT account."""

    def __init__(self):
        self.store = SimpleNamespace(operation=lambda: nullcontext())
        self.pin_reads = 0

    def notes_task_pin(self):
        self.pin_reads += 1
        raise ChatGPTError(409, "provider_disconnected", "Connect ChatGPT before creating notes.")


def _apply_settings_client(data_dir, tmp_path, provider):
    app = FastAPI()
    install_processing_routes(
        app, Settings(data_dir=data_dir, auth_dir=tmp_path / "auth"), provider, provider
    )
    return TestClient(app, raise_server_exceptions=False)


@pytest.mark.parametrize("diarization", [False, True])
def test_notes_off_apply_settings_does_not_need_a_connected_notes_provider(tmp_path, diarization):
    data_dir, meeting_id = _ready_capable_workflow(
        tmp_path, asr=True, diarization=diarization, notes=False
    )
    preferences = save_processing_preferences(
        data_dir,
        asr_choice="auto",
        asr_language="en",
        notes_provider="chatgpt",
        notes_model="offline",
        notes_reasoning_effort="high",
        notes_output_language="vi",
    )
    provider = _DisconnectedNotesProvider()
    response = _apply_settings_client(data_dir, tmp_path, provider).post(
        f"/api/meetings/{meeting_id}/processing/apply-current-settings",
        json={
            "expected_pipeline_epoch": 1,
            "expected_preferences_version": preferences["version"],
        },
    )

    assert response.status_code == 200, response.text
    assert provider.pin_reads == 0
    applied = response.json()
    assert applied["epoch"] == 2
    assert applied["pinned"]["asr_language"] == "en"
    assert applied["preferences_version"] == preferences["version"]
    assert next(s for s in applied["steps"] if s["kind"] == "notes")["state"] == "skipped"


def test_notes_on_apply_settings_maps_disconnected_provider_to_its_safe_error(tmp_path):
    data_dir, meeting_id = _ready_capable_workflow(
        tmp_path, asr=True, diarization=False, notes=True
    )
    preferences = save_processing_preferences(
        data_dir,
        asr_choice="auto",
        asr_language="en",
        notes_provider="chatgpt",
        notes_model="offline",
        notes_reasoning_effort="high",
        notes_output_language="vi",
    )
    provider = _DisconnectedNotesProvider()
    response = _apply_settings_client(data_dir, tmp_path, provider).post(
        f"/api/meetings/{meeting_id}/processing/apply-current-settings",
        json={
            "expected_pipeline_epoch": 1,
            "expected_preferences_version": preferences["version"],
        },
    )

    assert response.status_code == 409, response.text
    assert response.json()["detail"]["code"] == "provider_disconnected"
    assert provider.pin_reads == 1
    unchanged = processing_state(data_dir, meeting_id)
    assert unchanged is not None
    assert unchanged["epoch"] == 1 and unchanged["pinned"]["asr_language"] == "vi"


def test_apply_in_reopen_interval_keeps_media_only_gate_hold_until_reconcile(tmp_path):
    data_dir, meeting_id = _ready_capable_workflow(
        tmp_path, asr=False, diarization=True, notes=True, gate_admission="disabled"
    )
    set_processing_stage_gate(data_dir, admission="enabled")
    reopened = processing_state(data_dir, meeting_id)
    assert reopened is not None
    assert reopened["state"] == "needs_attention"
    assert reopened["actions"]["apply_current_settings"] is True

    applied = apply_current_settings(
        data_dir,
        meeting_id,
        expected_epoch=reopened["epoch"],
        expected_preferences_version=processing_preferences(data_dir)["version"],
    )
    assert applied["state"] == "needs_attention"

    reconcile_stage_policy_gate(data_dir)
    settled = processing_state(data_dir, meeting_id)
    assert settled is not None
    assert settled["state"] == "succeeded"
    assert [(s["kind"], s["state"], s["waiting_reason"]) for s in settled["steps"]] == [
        ("notes", "skipped", "skipped_asr_disabled"),
        ("transcription", "skipped", "skipped_asr_disabled"),
    ]
    assert applied["attention_reason"] == "stage_policy_admission_disabled"
    assert settled["attention_reason"] is None


def test_apply_in_reopen_interval_keeps_asr_gate_hold_until_reconcile_reopens(tmp_path):
    data_dir, meeting_id = _ready_capable_workflow(
        tmp_path, asr=True, diarization=False, notes=False, gate_admission="disabled"
    )
    set_processing_stage_gate(data_dir, admission="enabled")
    reopened = processing_state(data_dir, meeting_id)
    assert reopened is not None and reopened["state"] == "needs_attention"

    applied = apply_current_settings(
        data_dir,
        meeting_id,
        expected_epoch=reopened["epoch"],
        expected_preferences_version=processing_preferences(data_dir)["version"],
    )

    reconcile_stage_policy_gate(data_dir)
    settled = processing_state(data_dir, meeting_id)
    assert settled is not None
    transcription = next(s for s in settled["steps"] if s["kind"] == "transcription")
    assert transcription["state"] == "waiting" and transcription["waiting_reason"] is None
    assert settled["state"] == "waiting"
    assert applied["attention_reason"] == "stage_policy_admission_disabled"
    assert settled["attention_reason"] is None


def test_interrupted_asr_off_projects_its_attention_reason(tmp_path):
    data_dir, meeting_id = _ready_capable_workflow(
        tmp_path, asr=False, diarization=False, notes=True, finalize_capture_complete=False
    )
    held = processing_state(data_dir, meeting_id)
    assert held is not None
    assert held["state"] == "needs_attention"
    assert held["action_blocked_reason"] is None
    assert [s["waiting_reason"] for s in held["steps"]] == ["skipped_asr_disabled"] * 2
    assert held["attention_reason"] == "interrupted_recording"


def test_interrupted_asr_off_manual_adoption_keeps_asr_dependency(tmp_path, monkeypatch):
    data_dir, meeting_id = _ready_capable_workflow(
        tmp_path, asr=False, diarization=False, notes=True, finalize_capture_complete=False
    )
    monkeypatch.setattr("asr_studio.tasks.prepared_engine_directory", lambda *_args: None)
    monkeypatch.setattr("asr_studio.tasks.prepared_diarization_directory", lambda path: path)
    accepted = accept_transcription_task(
        data_dir,
        meeting_id=meeting_id,
        request_id="manual-after-off-01",
        model_path=Path("/models/whisper-small"),
        language_hint="vi",
        device="cpu",
        compute_type="int8",
        worker_ready=True,
        asr_model="whisper-small",
        asr_choice="whisper-small",
    )
    claimed = claim_next_task(data_dir, owner_id="manual-owner", role="transcription")
    assert claimed is not None and claimed["id"] == accepted["id"]
    with sqlite3.connect(database_path(data_dir)) as connection:
        connection.execute("UPDATE tasks SET stage = 'publishing' WHERE id = ?", (claimed["id"],))
    assert publish_complete_generation(
        data_dir,
        claimed["id"],
        owner_id="manual-owner",
        segments=[{"id": "c" * 32, "start_seconds": 0, "end_seconds": 1, "text": "Manual."}],
        language_probability=None,
        elapsed_seconds=0.1,
    )
    current = processing_state(data_dir, meeting_id)
    assert current is not None
    adopted = use_current_source(
        data_dir,
        meeting_id,
        expected_epoch=current["epoch"],
        **{f"expected_{key}": value for key, value in current["current_source"].items()},
    )
    assert adopted["state"] == "succeeded"
    assert [(s["kind"], s["state"], s["waiting_reason"]) for s in adopted["steps"]] == [
        ("notes", "skipped", "skipped_asr_disabled"),
        ("transcription", "skipped", "skipped_asr_disabled"),
    ]
    assert adopted["attention_reason"] is None


def test_diarization_rollback_fence_does_not_starve_later_community_work(tmp_path, monkeypatch):
    data_dir, first_meeting = _ready_capable_workflow(
        tmp_path, asr=True, diarization=False, notes=False
    )
    with _connect(data_dir) as connection, connection:
        connection.execute("BEGIN IMMEDIATE")
        for index in range(2, 34):
            meeting_id = f"fence-meeting-{index}"
            session_id = f"{index:032x}"
            connection.execute(
                "INSERT INTO meetings(id, title, meeting_date, language_hint) "
                "VALUES (?, 'Fence', '2026-01-15', 'vi')",
                (meeting_id,),
            )
            connection.execute(
                "INSERT INTO extension_recording_sessions(id, owner_id, client_recording_id, "
                "capture_epoch, payload_fingerprint, language_hint, language_hint_omitted, "
                "mime_type, state, epoch, next_sequence, next_offset, stage_policy_format, "
                "stage_policy_intent_json, finalize_capture_complete) "
                "VALUES (?, ?, ?, ?, ?, 'vi', 1, 'audio/webm;codecs=opus', 'archived', 1, 0, 0, "
                "1, '{\"format_version\":1}', 1)",
                (session_id, "o" * 16, f"client-{session_id}", f"capture-{session_id}", "f" * 64),
            )
            connection.execute(
                "INSERT INTO recordings(id, meeting_id, extension_session_id, storage_key, "
                "content_type, duration_seconds) VALUES (?, ?, ?, NULL, NULL, NULL)",
                (f"recording-{session_id}", meeting_id, session_id),
            )
            if index == 33:
                connection.execute(
                    "UPDATE processing_preferences SET stage_diarization_enabled = 1 WHERE id = 1"
                )
            assert publish_ready_derivative(
                connection,
                session_id,
                derivative_key=f"recordings/{session_id}.m4a",
                duration_seconds=12.0,
            )
    community_meeting = "fence-meeting-33"
    monkeypatch.setenv("ASR_DIARIZATION_ROLLBACK_FENCE", "1")
    monkeypatch.setattr("asr_studio.worker.is_healthy", lambda *_args, **_kwargs: True)
    monkeypatch.setattr("asr_studio.runtime.read_runtime_profile", lambda *_args: object())
    monkeypatch.setattr(
        "asr_studio.processing.resolve_run",
        lambda *_args: {
            "asr_model": "whisper-small",
            "model_path": "/models/whisper-small",
            "device": "cpu",
            "compute_type": "int8",
        },
    )
    monkeypatch.setattr("asr_studio.processing.prepared_engine_directory", lambda *_args: None)
    monkeypatch.setattr("asr_studio.processing.prepared_diarization_directory", lambda path: path)
    scheduler = AutomaticProcessingScheduler(
        Settings(data_dir=data_dir, auth_dir=tmp_path / "auth"),
        None,
        None,
        sleep=lambda _seconds: None,
    )

    assert scheduler.reconcile_once() == 1
    community = processing_state(data_dir, community_meeting)
    assert community is not None
    transcription = next(s for s in community["steps"] if s["kind"] == "transcription")
    assert transcription["task_id"] is not None
    for meeting_id in [first_meeting, *(f"fence-meeting-{i}" for i in range(2, 33))]:
        fenced = processing_state(data_dir, meeting_id)
        assert fenced is not None
        step = next(s for s in fenced["steps"] if s["kind"] == "transcription")
        assert step["state"] == "waiting" and step["task_id"] is None
        assert step["waiting_reason"] == "diarization_rollback_fence"


def _admit_current_transcription(data_dir, meeting_id):
    state = processing_state(data_dir, meeting_id)
    assert state is not None
    step = next(s for s in state["steps"] if s["kind"] == "transcription")
    attempt = next(
        a
        for a in state["attempts"]
        if a["step_id"] == step["id"] and a["attempt_number"] == step["attempt_number"]
    )
    with _connect(data_dir) as connection, connection:
        connection.execute("BEGIN IMMEDIATE")
        admitted = admit_automatic_transcription(
            connection,
            workflow_id=state["id"],
            epoch=state["epoch"],
            request_id=attempt["request_id"],
            request_hash="r" * 64,
            model_path=Path("/models/whisper-small"),
            asr_model="whisper-small",
            language_hint="vi",
            device="cpu",
            compute_type="int8",
            diarization_model_path=Path("/missing/community-1"),
            duration_seconds=12.0,
        )
    assert admitted is not None
    return admitted


def _fail_claimed_transcription(data_dir, admitted):
    claimed = claim_next_task(data_dir, owner_id="retry-owner", role="transcription")
    assert claimed is not None and claimed["id"] == admitted["task_id"]
    assert fail_task(
        data_dir,
        claimed["id"],
        owner_id="retry-owner",
        error_code="transient_model",
        message="Synthetic transient failure.",
        elapsed_seconds=0.1,
    )


def _retry_scheduler(data_dir, tmp_path):
    return AutomaticProcessingScheduler(
        Settings(data_dir=data_dir, auth_dir=tmp_path / "auth"),
        None,
        None,
        clock=lambda: 0.0,
        sleep=lambda _seconds: None,
    )


def test_never_started_cutover_cancellations_do_not_consume_failure_budget(tmp_path):
    data_dir, meeting_id = _ready_capable_workflow(
        tmp_path, asr=True, diarization=False, notes=False
    )
    for _ in range(5):
        _admit_current_transcription(data_dir, meeting_id)
        set_processing_stage_gate(data_dir, admission="disabled")
        set_processing_stage_gate(data_dir, admission="enabled")
        reconcile_stage_policy_gate(data_dir)
    _fail_claimed_transcription(data_dir, _admit_current_transcription(data_dir, meeting_id))

    _retry_scheduler(data_dir, tmp_path)._requeue_failed_steps()
    state = processing_state(data_dir, meeting_id)
    assert state is not None
    transcription = next(s for s in state["steps"] if s["kind"] == "transcription")
    assert transcription["state"] == "waiting"
    assert [(a["attempt_number"], a["state"]) for a in state["attempts"]] == [
        *((number, "canceled") for number in range(1, 6)),
        (6, "failed"),
        (7, "waiting"),
    ]


def test_genuine_failures_still_exhaust_the_failure_budget(tmp_path):
    data_dir, meeting_id = _ready_capable_workflow(
        tmp_path, asr=True, diarization=False, notes=False
    )
    scheduler = _retry_scheduler(data_dir, tmp_path)
    for _ in range(6):
        _fail_claimed_transcription(data_dir, _admit_current_transcription(data_dir, meeting_id))
        scheduler._requeue_failed_steps()
    state = processing_state(data_dir, meeting_id)
    assert state is not None
    transcription = next(s for s in state["steps"] if s["kind"] == "transcription")
    assert transcription["state"] == "failed"
    assert [(a["attempt_number"], a["state"]) for a in state["attempts"]] == [
        (number, "failed") for number in range(1, 7)
    ]


@pytest.mark.parametrize("stage", ["notes", "transcription"])
def test_reopened_gate_withholds_mutation_actions_until_worker_settles(tmp_path, stage):
    data_dir, meeting_id, _before, task = _running_stage_for_cutover_settlement(tmp_path, stage)
    set_processing_stage_gate(data_dir, admission="disabled")
    set_processing_stage_gate(data_dir, admission="enabled")
    draining = processing_state(data_dir, meeting_id)
    assert draining is not None
    assert draining["actions"] == {
        "cancel": True,
        "retry_notes": False,
        "apply_current_settings": False,
        "use_current_source": False,
    }

    assert finish_canceled_task(
        data_dir, task["id"], owner_id="settlement-owner", elapsed_seconds=0.1
    )
    settled = processing_state(data_dir, meeting_id)
    assert settled is not None
    assert settled["actions"]["cancel"] is True
    assert any(
        settled["actions"][name]
        for name in ("retry_notes", "apply_current_settings", "use_current_source")
    )


def test_stage_policy_status_reads_gate_tasks_and_slot_from_one_snapshot(tmp_path, monkeypatch):
    data_dir, _meeting_id, _before, task = _running_stage_for_cutover_settlement(
        tmp_path, "transcription"
    )
    set_processing_stage_gate(data_dir, admission="disabled")
    before = processing_stage_policy_status(data_dir)
    assert (before["admission"]["state"], before["drained"]) == ("disabled", False)
    original = processing_module._connect_read_only

    class InterleavingConnection:
        def __init__(self, connection):
            self._connection = connection
            self._interleaved = False

        def __getattr__(self, name):
            return getattr(self._connection, name)

        def execute(self, sql, *args):
            # Commit the other writers after the gate read, before the first task read.
            if "FROM tasks" in sql and not self._interleaved:
                self._interleaved = True
                set_processing_stage_gate(data_dir, admission="enabled")
                assert finish_canceled_task(
                    data_dir, task["id"], owner_id="settlement-owner", elapsed_seconds=0.1
                )
            return self._connection.execute(sql, *args)

    @contextmanager
    def interleaving(path):
        with original(path) as connection:
            yield InterleavingConnection(connection)

    monkeypatch.setattr(processing_module, "_connect_read_only", interleaving)
    reported = processing_stage_policy_status(data_dir)
    monkeypatch.setattr(processing_module, "_connect_read_only", original)
    after = processing_stage_policy_status(data_dir)

    assert (after["admission"]["state"], after["drained"]) == ("enabled", True)
    # Committed sequence: disabled/busy -> enabled/busy -> enabled/drained.
    assert (reported["admission"]["state"], reported["drained"]) == ("disabled", False)
    assert reported["slot"]["active_task_id"] == task["id"]


def test_stage_policy_status_does_not_claim_genuine_legacy_work(tmp_path, monkeypatch, capsys):
    data_dir, meeting_id = _ready_capable_workflow(
        tmp_path, asr=True, diarization=True, notes=True, session_format=0
    )
    admitted = _admit_current_transcription(data_dir, meeting_id)
    status = set_processing_stage_gate(data_dir, admission="disabled")
    assert status["active"]["accepted"] == 1
    assert status["active"]["tasks"][0]["id"] == admitted["task_id"]
    assert status["active"]["tasks"][0]["stage_policy_owned"] is False
    assert status["slot"]["active_task_id"] == admitted["task_id"]
    assert status["slot"]["owned_by_stage_policy"] is False
    assert status["drained"] is False

    monkeypatch.setenv("ASR_DATA_DIR", str(data_dir))
    assert cli_main(["stage-policy", "status"]) == 0
    output = capsys.readouterr().out
    assert "Own slot: no" in output
    assert f"Task {admitted['task_id']}: transcription accepted stage_policy_owned=no" in output


def test_stage_policy_status_marks_capable_work_as_stage_policy_owned(
    tmp_path, monkeypatch, capsys
):
    data_dir, meeting_id = _ready_capable_workflow(
        tmp_path, asr=True, diarization=False, notes=False
    )
    admitted = _admit_current_transcription(data_dir, meeting_id)
    status = processing_stage_policy_status(data_dir)
    assert status["active"]["tasks"][0]["stage_policy_owned"] is True
    assert status["slot"]["owned_by_stage_policy"] is True

    monkeypatch.setenv("ASR_DATA_DIR", str(data_dir))
    assert cli_main(["stage-policy", "status"]) == 0
    output = capsys.readouterr().out
    assert "Own slot: yes" in output
    assert f"Task {admitted['task_id']}: transcription accepted stage_policy_owned=yes" in output
