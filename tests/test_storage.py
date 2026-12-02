from __future__ import annotations

import hashlib
import json
import os
import sqlite3

import pytest

from asr_studio import storage as storage_module
from asr_studio.extension_auth import ExtensionSessionIdentity
from asr_studio.extension_ingest import ExtensionIngestError, create_recording_session
from asr_studio.notes import get_note, notes_state
from asr_studio.processing import (
    processing_stage_capabilities,
    processing_state,
    ready_handoff_tx,
    set_processing_stage_gate,
)
from asr_studio.storage import (
    SCHEMA_VERSION,
    _migrate_v2,
    _migrate_v3,
    _migrate_v4,
    _migrate_v5,
    _migrate_v6,
    _migrate_v7,
    _migrate_v8,
    _migrate_v9,
    _migrate_v10,
    initialize,
)


def _create_legacy_database(database, *, version: int) -> None:
    """Build a real v4/v5 schema with transcript rows before testing migration."""
    with sqlite3.connect(database) as connection:
        connection.execute("PRAGMA foreign_keys = ON")
        connection.execute(
            "CREATE TABLE schema_migrations ("
            "version INTEGER PRIMARY KEY, applied_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP)"
        )
        connection.execute("INSERT INTO schema_migrations(version) VALUES (1)")
        _migrate_v2(connection)
        connection.execute("INSERT INTO schema_migrations(version) VALUES (2)")
        _migrate_v3(connection)
        connection.execute("INSERT INTO schema_migrations(version) VALUES (3)")
        _migrate_v4(connection)
        connection.execute("INSERT INTO schema_migrations(version) VALUES (4)")
        connection.execute(
            "INSERT INTO uploads(id, filename, declared_size, status, raw_key, managed_key) "
            "VALUES ('old-upload', 'old.wav', 1, 'consumed', 'uploads/old.part', "
            "'recordings/old.m4a')"
        )
        connection.execute(
            "INSERT INTO meetings(id, title, meeting_date, language_hint) "
            "VALUES ('old-meeting', 'Legacy meeting', '2024-05-06', 'en')"
        )
        connection.execute(
            "INSERT INTO recordings(id, meeting_id, upload_id, storage_key, duration_seconds) "
            "VALUES ('old-recording', 'old-meeting', 'old-upload', "
            "'recordings/old.m4a', 12.0)"
        )
        connection.execute(
            "INSERT INTO tasks(id, request_id, request_hash, meeting_id, kind, model_path, "
            "model_name, device, compute_type, language_hint, status, stage, result_scope, "
            "audio_duration_seconds, transcript_end_seconds, segment_count) "
            "VALUES ('old-task', 'old-request', 'old-hash', 'old-meeting', 'transcription', "
            "'/models/whisper-small', 'whisper-small', 'cpu', 'int8', 'en', 'succeeded', "
            "'complete', 'transcript_only', 12.0, 2.5, 1)"
        )
        connection.execute(
            "INSERT INTO transcript_generations(id, meeting_id, task_id, generation_number, "
            "status, language_hint, model_name, language_probability, uncertainty_policy, "
            "segment_count) VALUES ('old-generation', 'old-meeting', 'old-task', 1, "
            "'complete', 'en', 'whisper-small', 0.9, 'legacy-policy', 1)"
        )
        connection.execute(
            "INSERT INTO transcript_segments(id, generation_id, sequence, start_seconds, "
            "end_seconds, text, original_speaker_id, speaker_id, uncertain) VALUES "
            "('old-segment', 'old-generation', 0, 1.25, 2.5, 'Kept text.', "
            "'legacy-speaker', 'legacy-speaker', 0)"
        )
        connection.execute(
            "UPDATE meetings SET current_generation_id = 'old-generation' WHERE id = 'old-meeting'"
        )
        if version >= 5:
            _migrate_v5(connection)
            connection.execute("INSERT INTO schema_migrations(version) VALUES (5)")
            connection.execute(
                "UPDATE tasks SET diarization_model_path = '/models/community-1' "
                "WHERE id = 'old-task'"
            )
            connection.execute(
                "INSERT INTO tasks(id, request_id, request_hash, meeting_id, kind, model_path, "
                "model_name, device, compute_type, language_hint, status, stage, "
                "audio_duration_seconds, diarization_model_path) VALUES ('active-task', "
                "'active-request', 'active-hash', 'old-meeting', 'transcription', "
                "'/models/whisper-small', 'whisper-small', 'cpu', 'int8', 'en', 'accepted', "
                "'accepted', 12.0, '/models/community-1')"
            )
            connection.execute(
                "UPDATE processing_slot SET active_task_id = 'active-task' WHERE slot_id = 1"
            )
        assert connection.execute("PRAGMA foreign_key_check").fetchall() == []


def _create_populated_v22_database(data_dir):
    """Create a disposable v22-shaped database with real Notes and transcript rows."""
    database = initialize(data_dir)
    with sqlite3.connect(database) as connection:
        connection.execute("PRAGMA foreign_keys = ON")
        connection.execute(
            "INSERT INTO meetings(id, title, meeting_date, language_hint) "
            "VALUES ('migration-meeting', 'Migration fixture', '2026-11-26', 'en')"
        )
        connection.execute(
            "INSERT INTO tasks(id, request_id, request_hash, meeting_id, kind, model_path, "
            "model_name, device, compute_type, language_hint, status, stage, result_scope, "
            "audio_duration_seconds, transcript_end_seconds, segment_count) VALUES "
            "('migration-transcription-task', 'migration-transcription-request', "
            "'migration-transcription-hash', 'migration-meeting', 'transcription', "
            "'/models/whisper-small', 'whisper-small', 'cpu', 'int8', 'en', 'succeeded', "
            "'complete', 'transcript_only', 12.0, 3.0, 1)"
        )
        connection.execute(
            "INSERT INTO transcript_generations(id, meeting_id, task_id, generation_number, "
            "status, language_hint, model_name, uncertainty_policy, segment_count) VALUES "
            "('migration-generation', 'migration-meeting', 'migration-transcription-task', 1, "
            "'complete', 'en', 'whisper-small', 'legacy-policy', 1)"
        )
        connection.execute(
            "INSERT INTO generation_speakers(generation_id, speaker_id, display_name, "
            "first_seen_seconds, last_seen_seconds) VALUES "
            "('migration-generation', 'SPEAKER_00', 'Speaker 1', 1.0, 3.0)"
        )
        connection.execute(
            "INSERT INTO transcript_segments(id, generation_id, sequence, start_seconds, "
            "end_seconds, text, original_speaker_id, speaker_id, uncertain) VALUES "
            "('migration-segment', 'migration-generation', 0, 1.0, 3.0, "
            "'Pinned transcript text.', 'SPEAKER_00', 'SPEAKER_00', 0)"
        )
        connection.execute(
            "UPDATE meetings SET current_generation_id = 'migration-generation' "
            "WHERE id = 'migration-meeting'"
        )
        snapshot = '{"segments":[{"id":"migration-segment","text":"Pinned transcript text."}]}'
        connection.execute(
            "INSERT INTO notes_sources(id, meeting_id, generation_id, source_version, "
            "notes_source_version, meeting_date, snapshot_json) VALUES "
            "('migration-source', 'migration-meeting', 'migration-generation', 1, 1, "
            "'2026-11-26', ?)",
            (snapshot,),
        )
        connection.execute(
            "INSERT INTO tasks(id, request_id, request_hash, meeting_id, kind, model_path, "
            "model_name, device, compute_type, language_hint, status, stage, result_scope, "
            "audio_duration_seconds, notes_provider, notes_connection_version, notes_model, "
            "notes_reasoning_effort, notes_prompt_version, notes_schema_version, "
            "notes_source_id, notes_output_language) VALUES "
            "('migration-notes-task', 'migration-notes-request', 'migration-notes-hash', "
            "'migration-meeting', 'notes', '', 'gpt-notes', 'auto', 'provider', 'en', "
            "'succeeded', 'succeeded', 'notes_only', 12.0, 'chatgpt', 3, 'gpt-notes', "
            "'standard', 'notes-v22', 1, 'migration-source', 'en')"
        )
        connection.execute(
            "INSERT INTO notes_revisions(id, meeting_id, source_snapshot_id, task_id, "
            "markdown, edit_version, provider, model, reasoning_effort, connection_version, "
            "prompt_version, schema_version, output_language) VALUES "
            "('migration-note', 'migration-meeting', 'migration-source', 'migration-notes-task', "
            "'## Pinned notes v1', 1, 'chatgpt', 'gpt-notes', 'standard', 3, 'notes-v22', "
            "1, 'en')"
        )
        connection.execute(
            "UPDATE notes_revisions SET markdown = '## Pinned notes v2', edit_version = 2 "
            "WHERE id = 'migration-note'"
        )
        assert connection.execute(
            "SELECT COUNT(*) FROM notes_saved_versions WHERE note_id = 'migration-note'"
        ).fetchone() == (2,)

        saved_rows = connection.execute(
            "SELECT note_id, edit_version, markdown, source_id, origin, saved_at "
            "FROM notes_saved_versions WHERE note_id = 'migration-note' "
            "ORDER BY edit_version"
        ).fetchall()
        # The current initializer provides the complete schema; remove additive
        # objects and rebuild the Notes history table to make a real v22 fixture.
        connection.execute("DROP TABLE transcript_segment_reviews")
        connection.execute("DROP TABLE transcript_edit_events")
        connection.execute("DROP TABLE notes_lifecycle_operations")
        connection.execute("DROP TABLE notes_version_lifecycle")
        for trigger in (
            "notes_saved_versions_after_insert",
            "notes_saved_versions_after_save",
            "notes_saved_versions_update_guard",
        ):
            connection.execute(f"DROP TRIGGER {trigger}")
        connection.execute("DROP TABLE notes_saved_versions")
        storage_module.install_notes_history(connection)
        connection.execute("DELETE FROM notes_saved_versions")
        connection.executemany(
            "INSERT INTO notes_saved_versions(note_id, edit_version, markdown, source_id, "
            "origin, saved_at) VALUES (?, ?, ?, ?, ?, ?)",
            saved_rows,
        )
        connection.execute("DELETE FROM schema_migrations WHERE version >= 22")
        connection.execute("INSERT INTO schema_migrations(version) VALUES (22)")
        assert connection.execute("SELECT MAX(version) FROM schema_migrations").fetchone() == (22,)
        assert connection.execute("PRAGMA foreign_key_check").fetchall() == []
    return database


def _migration_fixture_snapshot(connection):
    return {
        "versions": connection.execute(
            "SELECT version FROM schema_migrations ORDER BY version"
        ).fetchall(),
        "meeting": connection.execute(
            "SELECT current_generation_id FROM meetings WHERE id = 'migration-meeting'"
        ).fetchone(),
        "generation": connection.execute(
            "SELECT id, source_version, segment_count FROM transcript_generations "
            "WHERE id = 'migration-generation'"
        ).fetchone(),
        "segment": connection.execute(
            "SELECT id, text, speaker_id, assignment_version FROM transcript_segments "
            "WHERE id = 'migration-segment'"
        ).fetchone(),
        "source": connection.execute(
            "SELECT id, generation_id, source_version, snapshot_json FROM notes_sources "
            "WHERE id = 'migration-source'"
        ).fetchone(),
        "revision": connection.execute(
            "SELECT id, markdown, edit_version, source_snapshot_id FROM notes_revisions "
            "WHERE id = 'migration-note'"
        ).fetchone(),
        "saved_versions": connection.execute(
            "SELECT edit_version, markdown, source_id, origin FROM notes_saved_versions "
            "WHERE note_id = 'migration-note' ORDER BY edit_version"
        ).fetchall(),
    }


def test_schema_v24_preserves_populated_v22_notes_pins_and_transcript(tmp_path):
    data_dir = tmp_path / "populated-v22-data"
    database = _create_populated_v22_database(data_dir)

    with sqlite3.connect(database) as connection:
        before = _migration_fixture_snapshot(connection)
        assert before["versions"][-1] == (22,)

    initialize(data_dir)

    with sqlite3.connect(database) as connection:
        connection.execute("PRAGMA foreign_keys = ON")
        after = _migration_fixture_snapshot(connection)
        assert after["versions"] == before["versions"] + [
            (version,) for version in range(23, SCHEMA_VERSION + 1)
        ]
        assert after["meeting"] == before["meeting"]
        assert after["generation"] == before["generation"]
        assert after["segment"] == before["segment"]
        assert after["source"] == before["source"]
        assert after["revision"] == before["revision"]
        assert after["saved_versions"] == before["saved_versions"]
        assert connection.execute("PRAGMA foreign_key_check").fetchall() == []
        assert connection.execute("SELECT COUNT(*) FROM transcript_edit_events").fetchone() == (0,)
        assert connection.execute("SELECT COUNT(*) FROM transcript_segment_reviews").fetchone() == (
            0,
        )
        with pytest.raises(sqlite3.IntegrityError, match="notes_sources_are_immutable"):
            connection.execute(
                "UPDATE notes_sources SET snapshot_json = '{}' WHERE id = 'migration-source'"
            )
        with pytest.raises(sqlite3.IntegrityError, match="notes_saved_versions_are_immutable"):
            connection.execute(
                "UPDATE notes_saved_versions SET markdown = 'tampered' "
                "WHERE note_id = 'migration-note' AND edit_version = 1"
            )
        connection.execute(
            "UPDATE notes_revisions SET markdown = '## Pinned notes v3', edit_version = 3 "
            "WHERE id = 'migration-note'"
        )
        assert connection.execute(
            "SELECT markdown, origin FROM notes_saved_versions "
            "WHERE note_id = 'migration-note' AND edit_version = 3"
        ).fetchone() == ("## Pinned notes v3", "operator")


def test_schema_v24_install_is_idempotent_and_foreign_keys_stay_clean(tmp_path):
    data_dir = tmp_path / "idempotent-v22-data"
    database = _create_populated_v22_database(data_dir)

    initialize(data_dir)
    with sqlite3.connect(database) as connection:
        first = _migration_fixture_snapshot(connection)
        first_tables = {
            row[0]
            for row in connection.execute("SELECT name FROM sqlite_master WHERE type = 'table'")
        }

    initialize(data_dir)

    with sqlite3.connect(database) as connection:
        assert _migration_fixture_snapshot(connection) == first
        assert {
            row[0]
            for row in connection.execute("SELECT name FROM sqlite_master WHERE type = 'table'")
        } == first_tables
        assert connection.execute("PRAGMA foreign_key_check").fetchall() == []
        assert connection.execute("SELECT COUNT(*) FROM transcript_edit_events").fetchone() == (0,)
        assert connection.execute("SELECT COUNT(*) FROM transcript_segment_reviews").fetchone() == (
            0,
        )


def test_schema_v23_failure_rolls_back_new_schema_and_allows_clean_retry(tmp_path, monkeypatch):
    data_dir = tmp_path / "rollback-v22-data"
    database = _create_populated_v22_database(data_dir)
    real_install = storage_module.install_transcript_history
    calls = []
    with sqlite3.connect(database) as connection:
        before_failure = _migration_fixture_snapshot(connection)

    def fail_after_real_install(connection):
        calls.append(True)
        real_install(connection)
        connection.execute(
            "INSERT INTO transcript_edit_events "
            "(generation_id, edit_version, source_version, kind, changes_json) VALUES "
            "('migration-generation', 1, 1, 'generated', '[]')"
        )
        raise RuntimeError("injected v23 migration failure")

    monkeypatch.setattr(storage_module, "install_transcript_history", fail_after_real_install)
    with pytest.raises(RuntimeError, match="injected v23 migration failure"):
        initialize(data_dir)

    with sqlite3.connect(database) as connection:
        assert calls == [True]
        after_failure = _migration_fixture_snapshot(connection)
        assert after_failure["versions"] == before_failure["versions"]
        assert after_failure["meeting"] == before_failure["meeting"]
        assert after_failure["generation"] == before_failure["generation"]
        assert after_failure["segment"] == before_failure["segment"]
        assert after_failure["source"] == before_failure["source"]
        assert after_failure["revision"] == before_failure["revision"]
        assert after_failure["saved_versions"] == before_failure["saved_versions"]
        tables = {
            row[0]
            for row in connection.execute("SELECT name FROM sqlite_master WHERE type = 'table'")
        }
        assert "transcript_edit_events" not in tables
        assert "transcript_segment_reviews" not in tables
        assert connection.execute("PRAGMA foreign_key_check").fetchall() == []

    monkeypatch.setattr(storage_module, "install_transcript_history", real_install)
    initialize(data_dir)
    initialize(data_dir)

    with sqlite3.connect(database) as connection:
        assert connection.execute("SELECT MAX(version) FROM schema_migrations").fetchone() == (
            SCHEMA_VERSION,
        )
        assert connection.execute("PRAGMA foreign_key_check").fetchall() == []
        assert connection.execute("SELECT COUNT(*) FROM transcript_edit_events").fetchone() == (0,)
        assert connection.execute("SELECT COUNT(*) FROM transcript_segment_reviews").fetchone() == (
            0,
        )


def test_schema_v24_failure_rolls_back_lifecycle_install_and_retries(tmp_path, monkeypatch):
    data_dir = tmp_path / "rollback-v24-data"
    database = _create_populated_v22_database(data_dir)
    real_install = storage_module._install_notes_lifecycle

    def fail_after_real_install(connection):
        real_install(connection)
        raise RuntimeError("injected v24 migration failure")

    monkeypatch.setattr(storage_module, "_install_notes_lifecycle", fail_after_real_install)
    with pytest.raises(RuntimeError, match="injected v24 migration failure"):
        initialize(data_dir)

    with sqlite3.connect(database) as connection:
        assert connection.execute("SELECT MAX(version) FROM schema_migrations").fetchone() == (22,)
        tables = {
            row[0]
            for row in connection.execute("SELECT name FROM sqlite_master WHERE type = 'table'")
        }
        assert "notes_version_lifecycle" not in tables
        assert "notes_lifecycle_operations" not in tables
        assert "transcript_edit_events" not in tables
        assert connection.execute("PRAGMA foreign_key_check").fetchall() == []

    monkeypatch.setattr(storage_module, "_install_notes_lifecycle", real_install)
    initialize(data_dir)
    with sqlite3.connect(database) as connection:
        assert connection.execute("SELECT MAX(version) FROM schema_migrations").fetchone() == (
            SCHEMA_VERSION,
        )
        assert connection.execute("PRAGMA foreign_key_check").fetchall() == []
        assert connection.execute(
            "SELECT COUNT(*) FROM notes_saved_versions WHERE note_id = 'migration-note'"
        ).fetchone() == (2,)


_V24_OWNER = "legacy-owner-000000001"
_V24_RECEIVING = "a" * 32
_V24_READY = "b" * 32
_V24_WORKFLOW = "c" * 32
_V24_ASR_STEP = "d" * 32
_V24_NOTES_STEP = "e" * 32
_V24_ASR_ATTEMPT = "f" * 32
_V24_NOTES_ATTEMPT = "0" * 32
_V24_PRESERVED_TABLES = (
    "meetings",
    "recordings",
    "extension_recording_sessions",
    "processing_workflows",
    "processing_steps",
    "processing_attempts",
    "tasks",
    "transcript_generations",
    "notes_sources",
    "processing_slot",
    "processing_preferences",
)


def _legacy_create_body(client_recording_id: str) -> dict[str, object]:
    return {
        "client_recording_id": client_recording_id,
        "capture_epoch": f"epoch-{client_recording_id}",
        "mime_type": "audio/webm;codecs=opus",
        "title": f"Legacy {client_recording_id}",
        "metadata": {},
        "language_hint": "en",
    }


def _legacy_create_fingerprint(body: dict[str, object]) -> str:
    """The predecessor's create fingerprint: no stage-policy field existed."""
    immutable = {
        "client_recording_id": body["client_recording_id"],
        "capture_epoch": body["capture_epoch"],
        "mime_type": body["mime_type"],
        "title": body["title"],
        "metadata": body["metadata"],
        "language_hint": body["language_hint"],
        "language_hint_omitted": False,
    }
    encoded = json.dumps(immutable, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


def _create_v24_database(data_dir, monkeypatch):
    """Run the unchanged v1-v24 migration chain; v25 is withheld for this build only."""
    with monkeypatch.context() as patch:
        patch.setattr(storage_module, "_migrate_v25", lambda connection: None)
        patch.setattr(storage_module, "_migrate_v26", lambda connection: None)
        patch.setattr(storage_module, "_open_fresh_stage_gate", lambda connection: None)
        database = initialize(data_dir)
    with sqlite3.connect(database) as connection:
        connection.execute("DELETE FROM schema_migrations WHERE version IN (25, 26)")
    return database


def _seed_v24_pre_policy_rows(database) -> None:
    """Seed a receiving extension capture and a ready capture with an in-flight workflow."""
    with sqlite3.connect(database) as connection:
        connection.execute("PRAGMA foreign_keys = ON")
        for session_id, client_id, state in (
            (_V24_RECEIVING, "legacy-receiving", "receiving"),
            (_V24_READY, "legacy-ready", "archived"),
        ):
            body = _legacy_create_body(client_id)
            connection.execute(
                "INSERT INTO extension_recording_sessions(id, owner_id, client_recording_id, "
                "capture_epoch, payload_fingerprint, language_hint, language_hint_omitted, "
                "mime_type, state, epoch, next_sequence, next_offset, finalize_capture_complete) "
                "VALUES (?, ?, ?, ?, ?, 'en', 0, ?, ?, 1, 0, 0, ?)",
                (
                    session_id,
                    _V24_OWNER,
                    client_id,
                    body["capture_epoch"],
                    _legacy_create_fingerprint(body),
                    body["mime_type"],
                    state,
                    None if state == "receiving" else 1,
                ),
            )
            connection.execute(
                "INSERT INTO meetings(id, title, meeting_date, language_hint) "
                "VALUES (?, ?, '2026-11-26', 'en')",
                (f"meeting-{client_id}", body["title"]),
            )
            connection.execute(
                "INSERT INTO recordings(id, meeting_id, extension_session_id, content_type) "
                "VALUES (?, ?, ?, NULL)",
                (f"recording-{client_id}", f"meeting-{client_id}", session_id),
            )
        connection.execute(
            "UPDATE recordings SET storage_key = 'recordings/legacy-ready.m4a', "
            "content_type = 'audio/mp4', duration_seconds = 12 WHERE id = 'recording-legacy-ready'"
        )
        connection.execute(
            "UPDATE extension_recording_sessions SET state = 'ready' WHERE id = ?", (_V24_READY,)
        )
        connection.execute(
            "INSERT INTO processing_workflows(id, meeting_id, recording_id, extension_session_id, "
            "state, ready_sequence, asr_language, notes_provider, notes_model, "
            "notes_reasoning_effort, notes_output_language) VALUES "
            "(?, 'meeting-legacy-ready', 'recording-legacy-ready', ?, 'running', 1, 'en', "
            "'chatgpt', 'gpt-notes', 'standard', 'en')",
            (_V24_WORKFLOW, _V24_READY),
        )
        connection.execute(
            "INSERT INTO processing_steps(id, workflow_id, kind, state, attempt_number, task_id, "
            "current_attempt_id) VALUES (?, ?, 'transcription', 'succeeded', 1, "
            "'legacy-transcription-task', ?)",
            (_V24_ASR_STEP, _V24_WORKFLOW, _V24_ASR_ATTEMPT),
        )
        connection.execute(
            "INSERT INTO tasks(id, request_id, request_hash, meeting_id, kind, model_path, "
            "model_name, device, compute_type, language_hint, status, stage, result_scope, "
            "audio_duration_seconds, transcript_end_seconds, segment_count, owner_role, "
            "processing_workflow_id, processing_step_id, processing_attempt_id, "
            "processing_epoch) VALUES ('legacy-transcription-task', 'legacy-asr-request', "
            "'legacy-asr-hash', 'meeting-legacy-ready', 'transcription', '/models/whisper-small', "
            "'whisper-small', 'cpu', 'int8', 'en', 'succeeded', 'complete', 'transcript_only', "
            "12.0, 12.0, 1, 'transcription', ?, ?, ?, 1)",
            (_V24_WORKFLOW, _V24_ASR_STEP, _V24_ASR_ATTEMPT),
        )
        connection.execute(
            "INSERT INTO processing_attempts(id, step_id, attempt_number, request_id, "
            "request_hash, workflow_epoch, state, task_id) VALUES "
            "(?, ?, 1, 'legacy-asr-request', 'legacy-asr-hash', 1, 'succeeded', "
            "'legacy-transcription-task')",
            (_V24_ASR_ATTEMPT, _V24_ASR_STEP),
        )
        connection.execute(
            "INSERT INTO transcript_generations(id, meeting_id, task_id, generation_number, "
            "status, language_hint, model_name, uncertainty_policy, segment_count) VALUES "
            "('legacy-generation', 'meeting-legacy-ready', 'legacy-transcription-task', 1, "
            "'complete', 'en', 'whisper-small', 'legacy-policy', 1)"
        )
        connection.execute(
            "UPDATE meetings SET current_generation_id = 'legacy-generation' "
            "WHERE id = 'meeting-legacy-ready'"
        )
        connection.execute(
            "INSERT INTO notes_sources(id, meeting_id, generation_id, source_version, "
            "notes_source_version, meeting_date, snapshot_json) VALUES ('legacy-source', "
            "'meeting-legacy-ready', 'legacy-generation', 1, 1, '2026-11-26', '{\"segments\":[]}')"
        )
        connection.execute(
            "INSERT INTO processing_steps(id, workflow_id, kind, state, attempt_number, task_id, "
            "current_attempt_id, source_snapshot_id, source_generation_id, source_version, "
            "notes_source_version, metadata_version, notes_provider, notes_model, "
            "notes_reasoning_effort, notes_output_language) VALUES (?, ?, 'notes', 'running', 1, "
            "'legacy-notes-task', ?, 'legacy-source', 'legacy-generation', 1, 1, 1, 'chatgpt', "
            "'gpt-notes', 'standard', 'en')",
            (_V24_NOTES_STEP, _V24_WORKFLOW, _V24_NOTES_ATTEMPT),
        )
        connection.execute(
            "INSERT INTO tasks(id, request_id, request_hash, meeting_id, kind, model_path, "
            "model_name, device, compute_type, language_hint, status, stage, result_scope, "
            "audio_duration_seconds, notes_provider, notes_connection_version, notes_model, "
            "notes_reasoning_effort, notes_prompt_version, notes_schema_version, "
            "notes_source_id, notes_output_language, owner_role, processing_workflow_id, "
            "processing_step_id, processing_attempt_id, processing_epoch) VALUES "
            "('legacy-notes-task', 'legacy-notes-request', 'legacy-notes-hash', "
            "'meeting-legacy-ready', 'notes', '', 'gpt-notes', 'auto', 'provider', 'en', "
            "'running', 'generating', 'notes_only', 12.0, 'chatgpt', 1, 'gpt-notes', "
            "'standard', 'notes-v24', 1, 'legacy-source', 'en', 'notes', ?, ?, ?, 1)",
            (_V24_WORKFLOW, _V24_NOTES_STEP, _V24_NOTES_ATTEMPT),
        )
        connection.execute(
            "INSERT INTO processing_attempts(id, step_id, attempt_number, request_id, "
            "request_hash, workflow_epoch, state, task_id) VALUES "
            "(?, ?, 1, 'legacy-notes-request', 'legacy-notes-hash', 1, 'running', "
            "'legacy-notes-task')",
            (_V24_NOTES_ATTEMPT, _V24_NOTES_STEP),
        )
        connection.execute(
            "UPDATE processing_slot SET active_task_id = 'legacy-notes-task' WHERE slot_id = 1"
        )


def _v24_rows(database, columns: dict[str, list[str]]) -> dict[str, list[dict[str, object]]]:
    """Read every seeded table through the column set the v24 shape owns."""
    with sqlite3.connect(database) as connection:
        connection.row_factory = sqlite3.Row
        return {
            table: [
                dict(row)
                for row in connection.execute(
                    f"SELECT {', '.join(table_columns)} FROM {table} ORDER BY rowid"
                )
            ]
            for table, table_columns in columns.items()
        }


def test_seeded_v24_database_migrates_pre_policy_work_as_legacy_all_on(settings, monkeypatch):
    """Representative v24 rows keep identity, sources and all-on meaning after v25."""
    data_dir = settings.data_dir
    database = _create_v24_database(data_dir, monkeypatch)
    _seed_v24_pre_policy_rows(database)
    with sqlite3.connect(database) as connection:
        assert connection.execute("SELECT MAX(version) FROM schema_migrations").fetchone() == (24,)
        tables = {
            row[0]
            for row in connection.execute("SELECT name FROM sqlite_master WHERE type = 'table'")
        }
        assert "processing_cutover_gate" not in tables
        v24_columns = {
            table: [row[1] for row in connection.execute(f"PRAGMA table_info({table})")]
            for table in _V24_PRESERVED_TABLES
        }
    assert not any(
        column.startswith("stage_") for columns in v24_columns.values() for column in columns
    )
    before = _v24_rows(database, v24_columns)

    initialize(data_dir)

    assert _v24_rows(database, v24_columns) == before
    with sqlite3.connect(database) as connection:
        assert connection.execute("SELECT MAX(version) FROM schema_migrations").fetchone() == (
            SCHEMA_VERSION,
        )
        assert connection.execute("PRAGMA foreign_key_check").fetchall() == []
        assert connection.execute(
            "SELECT stage_policy_format, stage_asr_enabled, stage_diarization_enabled, "
            "stage_notes_enabled FROM processing_preferences WHERE id = 1"
        ).fetchone() == (1, 1, 1, 1)
        assert connection.execute(
            "SELECT format_version, admission, reason FROM processing_cutover_gate WHERE id = 1"
        ).fetchone() == (1, "disabled", "execution_not_ready")
        # Format zero with an SQL NULL intent is the only legacy all-on session shape.
        assert connection.execute(
            "SELECT id, stage_policy_format, stage_policy_intent_json "
            "FROM extension_recording_sessions ORDER BY id"
        ).fetchall() == [(_V24_RECEIVING, 0, None), (_V24_READY, 0, None)]
        assert connection.execute(
            "SELECT stage_policy_format, stage_policy_quarantine_format, stage_asr_enabled, "
            "stage_diarization_enabled, stage_notes_enabled FROM processing_workflows"
        ).fetchall() == [(0, None, 1, 1, 1)]

    assert processing_stage_capabilities(data_dir) == {
        "contract_version": 1,
        "format_version": 1,
        "supported": True,
        "admission": {
            "state": "disabled",
            "reason": "execution_not_ready",
            "format_version": 1,
        },
    }
    in_flight = processing_state(data_dir, "meeting-legacy-ready")
    assert in_flight is not None
    assert in_flight["id"] == _V24_WORKFLOW
    assert in_flight["state"] == "running"
    assert in_flight["stage_policy"] == {
        "format_version": 0,
        "asr": True,
        "diarization": True,
        "notes": True,
    }
    # The disabled gate fences format-one work only; legacy all-on work stays actionable.
    assert in_flight["action_blocked_reason"] is None
    assert in_flight["current_source"]["generation_id"] == "legacy-generation"
    notes_step = next(step for step in in_flight["steps"] if step["kind"] == "notes")
    assert notes_step["source_snapshot_id"] == "legacy-source"
    assert notes_step["source_generation_id"] == "legacy-generation"
    assert {attempt["request_id"] for attempt in in_flight["attempts"]} == {
        "legacy-asr-request",
        "legacy-notes-request",
    }

    # Replaying the predecessor's create body returns the same session and records no intent.
    identity = ExtensionSessionIdentity(
        device_record_id="legacy-device",
        owner_id=_V24_OWNER,
        device_id="legacy-device-id",
        server_url=settings.public_url,
        generation=1,
        scope="ingest",
    )
    for session_id, client_id in (
        (_V24_RECEIVING, "legacy-receiving"),
        (_V24_READY, "legacy-ready"),
    ):
        replay, status = create_recording_session(
            data_dir,
            identity=identity,
            payload=_legacy_create_body(client_id),
            backend_id="1" * 32,
            settings=settings,
        )
        assert status == 200
        assert replay["id"] == session_id
        assert "stage_policy" not in replay
        with pytest.raises(ExtensionIngestError) as conflict:
            create_recording_session(
                data_dir,
                identity=identity,
                payload={**_legacy_create_body(client_id), "stage_policy": {"format_version": 1}},
                backend_id="1" * 32,
                settings=settings,
            )
        assert conflict.value.code == "idempotency_conflict"
    assert _v24_rows(database, v24_columns) == before

    # A legacy capture that becomes ready after the upgrade is admitted as all-on.
    with sqlite3.connect(database) as connection:
        connection.execute("PRAGMA foreign_keys = ON")
        connection.execute(
            "UPDATE recordings SET storage_key = 'recordings/legacy-receiving.m4a', "
            "content_type = 'audio/mp4', duration_seconds = 9 "
            "WHERE id = 'recording-legacy-receiving'"
        )
        connection.execute(
            "UPDATE extension_recording_sessions SET state = 'ready', "
            "finalize_capture_complete = 1 WHERE id = ?",
            (_V24_RECEIVING,),
        )
        connection.commit()
        connection.row_factory = sqlite3.Row
        connection.execute("BEGIN IMMEDIATE")
        assert ready_handoff_tx(connection, _V24_RECEIVING) is not None
        connection.commit()
    handed_off = processing_state(data_dir, "meeting-legacy-receiving")
    assert handed_off is not None
    assert handed_off["state"] == "waiting"
    assert handed_off["action_blocked_reason"] is None
    assert handed_off["stage_policy"] == {
        "format_version": 0,
        "asr": True,
        "diarization": True,
        "notes": True,
    }


def test_candidate_schema_guard_refuses_a_database_newer_than_its_version(tmp_path, monkeypatch):
    """This proves the candidate's newer-schema guard; no predecessor binary is run."""
    data_dir = tmp_path / "schema-guard-data"
    initialize(data_dir)

    monkeypatch.setattr(storage_module, "SCHEMA_VERSION", SCHEMA_VERSION - 1)
    with pytest.raises(RuntimeError, match="schema is newer"):
        initialize(data_dir)


def test_sqlite_persists_across_reopen_with_current_domain_schema(tmp_path):
    data_dir = tmp_path / "persistent-data"
    database = initialize(data_dir)
    with sqlite3.connect(database) as connection:
        connection.execute("CREATE TABLE acceptance_seed (value TEXT NOT NULL)")
        connection.execute("INSERT INTO acceptance_seed(value) VALUES ('persisted')")

    reopened = initialize(data_dir)

    assert reopened == database
    with sqlite3.connect(reopened) as connection:
        assert connection.execute("SELECT value FROM acceptance_seed").fetchone() == ("persisted",)
        tables = {
            row[0]
            for row in connection.execute("SELECT name FROM sqlite_master WHERE type='table'")
        }
        versions = [row[0] for row in connection.execute("SELECT version FROM schema_migrations")]
    assert tables == {
        "schema_migrations",
        "acceptance_seed",
        "meetings",
        "uploads",
        "recordings",
        "tasks",
        "processing_slot",
        "transcript_generations",
        "transcript_segments",
        "transcript_edit_events",
        "transcript_segment_reviews",
        "generation_speakers",
        "notes_sources",
        "notes_revisions",
        "notes_saved_versions",
        "notes_version_lifecycle",
        "notes_lifecycle_operations",
        "notes_preferences",
        "extension_devices",
        "extension_pairing_codes",
        "extension_sessions",
        "extension_pairing_rate",
        "extension_auth_installation",
        "extension_recording_sessions",
        "extension_recording_chunks",
        "extension_recording_reservations",
        "extension_recording_tombstones",
        "processing_preferences",
        "processing_workflows",
        "processing_steps",
        "processing_attempts",
        "processing_outbox",
        "processing_cutover_gate",
    }
    assert sorted(versions) == list(range(1, SCHEMA_VERSION + 1))
    with sqlite3.connect(database) as connection:
        meeting_columns = {row[1] for row in connection.execute("PRAGMA table_info(meetings)")}
    assert {"deletion_requested_at", "deletion_error_code"}.issubset(meeting_columns)
    assert os.stat(data_dir).st_mode & 0o777 == 0o700
    assert os.stat(database).st_mode & 0o777 == 0o600


def test_schema_v1_database_migrates_transactionally_and_preserves_existing_data(tmp_path):
    data_dir = tmp_path / "legacy-data"
    data_dir.mkdir(mode=0o700)
    database = data_dir / "app.sqlite3"
    with sqlite3.connect(database) as connection:
        connection.execute(
            "CREATE TABLE schema_migrations ("
            "version INTEGER PRIMARY KEY, applied_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP)"
        )
        connection.execute("INSERT INTO schema_migrations(version) VALUES (1)")
        connection.execute("CREATE TABLE legacy_values (value TEXT NOT NULL)")
        connection.execute("INSERT INTO legacy_values(value) VALUES ('kept')")

    initialize(data_dir)

    with sqlite3.connect(database) as connection:
        assert connection.execute("SELECT value FROM legacy_values").fetchone() == ("kept",)
        assert connection.execute(
            "SELECT version FROM schema_migrations ORDER BY version"
        ).fetchall() == [(version,) for version in range(1, SCHEMA_VERSION + 1)]
        tables = {
            row[0]
            for row in connection.execute("SELECT name FROM sqlite_master WHERE type='table'")
        }
        assert {
            "meetings",
            "uploads",
            "recordings",
            "tasks",
            "processing_slot",
            "transcript_generations",
            "transcript_segments",
            "generation_speakers",
            "notes_sources",
            "notes_revisions",
            "notes_preferences",
            "processing_preferences",
            "processing_workflows",
            "processing_steps",
            "processing_attempts",
            "processing_outbox",
        }.issubset(tables)
        assert connection.execute("PRAGMA foreign_key_check").fetchall() == []


def test_schema_v4_migration_preserves_existing_generation_and_backfills_its_speaker_catalog(
    tmp_path,
):
    data_dir = tmp_path / "version-four-data"
    data_dir.mkdir(mode=0o700)
    database = data_dir / "app.sqlite3"
    _create_legacy_database(database, version=4)

    initialize(data_dir)

    with sqlite3.connect(database) as connection:
        assert connection.execute(
            "SELECT current_generation_id FROM meetings WHERE id = 'old-meeting'"
        ).fetchone() == ("old-generation",)
        assert connection.execute(
            "SELECT text, start_seconds, end_seconds, original_speaker_id, speaker_id "
            "FROM transcript_segments WHERE id = 'old-segment'"
        ).fetchone() == ("Kept text.", 1.25, 2.5, "legacy-speaker", "legacy-speaker")
        assert connection.execute(
            "SELECT speaker_id, display_name, first_seen_seconds, last_seen_seconds "
            "FROM generation_speakers WHERE generation_id = 'old-generation'"
        ).fetchall() == [("legacy-speaker", "legacy-speaker", 1.25, 2.5)]
        assert connection.execute(
            "SELECT status, model_path, diarization_model_path FROM tasks WHERE id = 'old-task'"
        ).fetchone() == ("succeeded", "/models/whisper-small", "")
        assert connection.execute(
            "SELECT declared_size, received_bytes FROM uploads WHERE id = 'old-upload'"
        ).fetchone() == (1, 0)
        assert connection.execute(
            "SELECT version FROM schema_migrations ORDER BY version DESC LIMIT 1"
        ).fetchone() == (SCHEMA_VERSION,)
        assert connection.execute("PRAGMA foreign_key_check").fetchall() == []


def test_schema_v5_rebuild_preserves_tasks_transcript_rows_and_processing_slot(tmp_path):
    data_dir = tmp_path / "version-five-data"
    data_dir.mkdir(mode=0o700)
    database = data_dir / "app.sqlite3"
    _create_legacy_database(database, version=5)

    initialize(data_dir)

    with sqlite3.connect(database) as connection:
        assert connection.execute(
            "SELECT id, status, result_scope, diarization_model_path FROM tasks "
            "WHERE id = 'old-task'"
        ).fetchone() == (
            "old-task",
            "succeeded",
            "transcript_only",
            "/models/community-1",
        )
        assert connection.execute(
            "SELECT id, status, request_hash FROM tasks WHERE id = 'active-task'"
        ).fetchone() == ("active-task", "accepted", "active-hash")
        assert connection.execute(
            "SELECT owner_role FROM tasks WHERE id = 'active-task'"
        ).fetchone() == ("legacy",)
        assert connection.execute(
            "SELECT active_task_id FROM processing_slot WHERE slot_id = 1"
        ).fetchone() == ("active-task",)
        assert connection.execute(
            "SELECT current_generation_id FROM meetings WHERE id = 'old-meeting'"
        ).fetchone() == ("old-generation",)
        assert connection.execute(
            "SELECT text, review_reasons, overlap, assignment_version FROM transcript_segments "
            "WHERE id = 'old-segment'"
        ).fetchone() == ("Kept text.", "[]", 0, 1)
        assert connection.execute(
            "SELECT speaker_id, display_name FROM generation_speakers "
            "WHERE generation_id = 'old-generation'"
        ).fetchall() == [("legacy-speaker", "legacy-speaker")]
        assert connection.execute(
            "SELECT version FROM schema_migrations ORDER BY version"
        ).fetchall() == [(version,) for version in range(1, SCHEMA_VERSION + 1)]
        assert connection.execute("PRAGMA foreign_key_check").fetchall() == []


def test_schema_v6_migration_backfills_existing_notes_as_english(tmp_path):
    data_dir = tmp_path / "version-six-data"
    data_dir.mkdir(mode=0o700)
    database = data_dir / "app.sqlite3"
    _create_legacy_database(database, version=5)
    with sqlite3.connect(database) as connection:
        connection.execute("PRAGMA foreign_keys = OFF")
        _migrate_v6(connection)
        connection.execute("INSERT INTO schema_migrations(version) VALUES (6)")
        connection.execute(
            "INSERT INTO notes_sources(id, meeting_id, generation_id, source_version, "
            "notes_source_version, meeting_date, snapshot_json) VALUES "
            "('old-source', 'old-meeting', 'old-generation', 1, 1, '2024-05-06', '{}')"
        )
        connection.execute(
            "INSERT INTO tasks(id, request_id, request_hash, meeting_id, kind, model_path, "
            "model_name, device, compute_type, language_hint, status, stage, result_scope, "
            "audio_duration_seconds, notes_provider, notes_connection_version, notes_model, "
            "notes_reasoning_effort, notes_prompt_version, notes_schema_version, notes_source_id) "
            "VALUES ('old-notes-task', 'old-notes-request', 'old-notes-hash', 'old-meeting', "
            "'notes', '', 'gpt-6.1-sol', 'auto', 'provider', 'en', 'succeeded', 'succeeded', "
            "'notes_only', 12.0, 'chatgpt', 3, 'gpt-6.1-sol', 'high', "
            "'notes-hierarchical-v4', 1, 'old-source')"
        )
        connection.execute(
            "INSERT INTO notes_revisions(id, meeting_id, source_snapshot_id, task_id, markdown, "
            "provider, model, reasoning_effort, connection_version, prompt_version, "
            "schema_version) "
            "VALUES ('old-revision', 'old-meeting', 'old-source', 'old-notes-task', ?, "
            "'chatgpt', 'gpt-6.1-sol', 'high', 3, 'notes-hierarchical-v4', 1)",
            ("## Overview\n\nLegacy English notes.",),
        )

    initialize(data_dir)
    initialize(data_dir)

    with sqlite3.connect(database) as connection:
        assert connection.execute(
            "SELECT notes_output_language FROM tasks WHERE id = 'old-notes-task'"
        ).fetchone() == ("en",)
        assert connection.execute(
            "SELECT output_language, markdown FROM notes_revisions WHERE id = 'old-revision'"
        ).fetchone() == ("en", "## Overview\n\nLegacy English notes.")
        assert connection.execute(
            "SELECT version FROM schema_migrations ORDER BY version DESC LIMIT 1"
        ).fetchone() == (SCHEMA_VERSION,)
        assert connection.execute("PRAGMA foreign_key_check").fetchall() == []


def test_schema_v8_migration_keeps_a_populated_v7_database_and_allows_antigravity(tmp_path):
    data_dir = tmp_path / "version-seven-data"
    data_dir.mkdir(mode=0o700)
    database = data_dir / "app.sqlite3"
    _create_legacy_database(database, version=5)
    with sqlite3.connect(database) as connection:
        connection.execute("PRAGMA foreign_keys = OFF")
        _migrate_v6(connection)
        connection.execute("INSERT INTO schema_migrations(version) VALUES (6)")
        _migrate_v7(connection)
        connection.execute("INSERT INTO schema_migrations(version) VALUES (7)")
        connection.execute(
            "INSERT INTO notes_sources(id, meeting_id, generation_id, source_version, "
            "notes_source_version, meeting_date, snapshot_json) VALUES "
            "('old-source', 'old-meeting', 'old-generation', 1, 1, '2024-05-06', '{}')"
        )
        connection.execute(
            "INSERT INTO tasks(id, request_id, request_hash, meeting_id, kind, model_path, "
            "model_name, device, compute_type, language_hint, status, stage, result_scope, "
            "audio_duration_seconds, notes_provider, notes_connection_version, notes_model, "
            "notes_reasoning_effort, notes_prompt_version, notes_schema_version, "
            "notes_source_id, notes_output_language) "
            "VALUES ('old-notes-task', 'old-notes-request', 'old-notes-hash', 'old-meeting', "
            "'notes', '', 'gpt-6.1-sol', 'auto', 'provider', 'en', 'succeeded', 'succeeded', "
            "'notes_only', 12.0, 'chatgpt', 3, 'gpt-6.1-sol', 'high', "
            "'notes-hierarchical-v4', 1, 'old-source', 'vi')"
        )
        connection.execute(
            "INSERT INTO notes_revisions(id, meeting_id, source_snapshot_id, task_id, markdown, "
            "edit_version, provider, model, reasoning_effort, connection_version, "
            "prompt_version, schema_version, output_language) "
            "VALUES ('old-revision', 'old-meeting', 'old-source', 'old-notes-task', ?, 3, "
            "'chatgpt', 'gpt-6.1-sol', 'high', 3, 'notes-hierarchical-v4', 1, 'vi')",
            ("## Tổng quan\n\nBản đã chỉnh sửa.",),
        )

    initialize(data_dir)
    initialize(data_dir)

    with sqlite3.connect(database) as connection:
        connection.execute("PRAGMA foreign_keys = ON")
        assert connection.execute(
            "SELECT status, notes_provider, notes_connection_version, notes_model, "
            "notes_reasoning_effort, notes_output_language FROM tasks WHERE id = 'old-notes-task'"
        ).fetchone() == ("succeeded", "chatgpt", 3, "gpt-6.1-sol", "high", "vi")
        assert connection.execute(
            "SELECT status FROM tasks WHERE id = 'active-task'"
        ).fetchone() == ("accepted",)
        assert connection.execute(
            "SELECT active_task_id FROM processing_slot WHERE slot_id = 1"
        ).fetchone() == ("active-task",)
        assert connection.execute(
            "SELECT markdown, edit_version, provider, output_language FROM notes_revisions "
            "WHERE id = 'old-revision'"
        ).fetchone() == ("## Tổng quan\n\nBản đã chỉnh sửa.", 3, "chatgpt", "vi")
        assert connection.execute("SELECT id, provider FROM notes_preferences").fetchall() == [
            (1, None)
        ]
        assert connection.execute(
            "SELECT version FROM schema_migrations ORDER BY version DESC LIMIT 1"
        ).fetchone() == (SCHEMA_VERSION,)
        assert connection.execute("PRAGMA foreign_key_check").fetchall() == []
        indexes = {
            row[0]
            for row in connection.execute(
                "SELECT name FROM sqlite_master WHERE type = 'index' AND name IN "
                "('tasks_meeting_created_idx', 'notes_revisions_meeting_idx')"
            )
        }
        assert indexes == {"tasks_meeting_created_idx", "notes_revisions_meeting_idx"}
        # Child tables still point at the rebuilt `tasks` table.
        assert {
            row[2] for row in connection.execute("PRAGMA foreign_key_list(processing_slot)")
        } == {"tasks"}
        assert {
            row[2] for row in connection.execute("PRAGMA foreign_key_list(notes_revisions)")
        } >= {"tasks"}

        notes_columns = (
            "id, request_id, request_hash, meeting_id, kind, model_path, model_name, device, "
            "compute_type, language_hint, status, stage, result_scope, audio_duration_seconds, "
            "notes_provider, notes_connection_version, notes_model, notes_reasoning_effort, "
            "notes_prompt_version, notes_schema_version, notes_source_id"
        )
        insert_task = (
            f"INSERT INTO tasks({notes_columns}) VALUES (?, ?, ?, 'old-meeting', 'notes', '', "
            "'m', 'auto', 'provider', 'en', 'failed', 'failed', 'notes_only', 12.0, ?, 1, 'm', "
            "'default', 'p', 1, 'old-source')"
        )
        connection.execute(insert_task, ("ag-task", "ag-request", "ag-hash", "antigravity"))
        connection.execute(
            "INSERT INTO notes_revisions(id, meeting_id, source_snapshot_id, task_id, markdown, "
            "provider, model, reasoning_effort, connection_version, prompt_version, "
            "schema_version) VALUES ('ag-revision', 'old-meeting', 'old-source', 'ag-task', "
            "'x', 'antigravity', 'm', 'default', 1, 'p', 1)"
        )
        with pytest.raises(sqlite3.IntegrityError):
            connection.execute(insert_task, ("bad-task", "bad-request", "bad-hash", "other"))
        with pytest.raises(sqlite3.IntegrityError):
            connection.execute("UPDATE notes_preferences SET provider = 'other'")
        with pytest.raises(sqlite3.IntegrityError):
            connection.execute("INSERT INTO notes_preferences(id, provider) VALUES (2, NULL)")
        with pytest.raises(sqlite3.IntegrityError):
            connection.execute(
                "UPDATE tasks SET notes_provider = 'antigravity' WHERE id = 'active-task'"
            )


def test_schema_v9_adds_a_validated_coverage_column_and_keeps_existing_revisions(tmp_path):
    data_dir = tmp_path / "version-eight-data"
    data_dir.mkdir(mode=0o700)
    database = data_dir / "app.sqlite3"
    _create_legacy_database(database, version=5)
    with sqlite3.connect(database) as connection:
        connection.execute("PRAGMA foreign_keys = OFF")
        for version, migrate in ((6, _migrate_v6), (7, _migrate_v7), (8, _migrate_v8)):
            migrate(connection)
            connection.execute("INSERT INTO schema_migrations(version) VALUES (?)", (version,))
        connection.execute(
            "INSERT INTO notes_sources(id, meeting_id, generation_id, source_version, "
            "notes_source_version, meeting_date, snapshot_json) VALUES "
            "('old-source', 'old-meeting', 'old-generation', 1, 1, '2024-05-06', '{}')"
        )
        connection.execute(
            "INSERT INTO tasks(id, request_id, request_hash, meeting_id, kind, model_path, "
            "model_name, device, compute_type, language_hint, status, stage, result_scope, "
            "audio_duration_seconds, notes_provider, notes_connection_version, notes_model, "
            "notes_reasoning_effort, notes_prompt_version, notes_schema_version, "
            "notes_source_id) VALUES ('old-notes-task', 'old-notes-request', 'old-notes-hash', "
            "'old-meeting', 'notes', '', 'gpt-6.1-sol', 'auto', 'provider', 'en', 'succeeded', "
            "'succeeded', 'notes_only', 12.0, 'chatgpt', 3, 'gpt-6.1-sol', 'high', "
            "'notes-hierarchical-v5', 1, 'old-source')"
        )
        connection.execute(
            "INSERT INTO notes_revisions(id, meeting_id, source_snapshot_id, task_id, markdown, "
            "provider, model, reasoning_effort, connection_version, prompt_version, "
            "schema_version) VALUES ('old-revision', 'old-meeting', 'old-source', "
            "'old-notes-task', 'Kept notes.', 'chatgpt', 'gpt-6.1-sol', 'high', 3, "
            "'notes-hierarchical-v5', 1)"
        )

    initialize(data_dir)
    initialize(data_dir)

    with sqlite3.connect(database) as connection:
        connection.execute("PRAGMA foreign_keys = ON")
        assert connection.execute(
            "SELECT markdown, coverage_json FROM notes_revisions WHERE id = 'old-revision'"
        ).fetchone() == ("Kept notes.", None)
        assert connection.execute("SELECT MAX(version) FROM schema_migrations").fetchone() == (
            SCHEMA_VERSION,
        )
        assert connection.execute("PRAGMA foreign_key_check").fetchall() == []
        connection.execute(
            "UPDATE notes_revisions SET coverage_json = ? WHERE id = 'old-revision'",
            ('{"version":1,"chunks":[]}',),
        )
        with pytest.raises(sqlite3.IntegrityError):
            connection.execute(
                "UPDATE notes_revisions SET coverage_json = 'not json' WHERE id = 'old-revision'"
            )


def test_schema_v10_adds_a_validated_citations_column_and_keeps_a_populated_v9_database(tmp_path):
    data_dir = tmp_path / "version-nine-data"
    data_dir.mkdir(mode=0o700)
    database = data_dir / "app.sqlite3"
    _create_legacy_database(database, version=5)
    edited = "## Overview\n\n- Kept and edited by hand.\n"
    with sqlite3.connect(database) as connection:
        connection.execute("PRAGMA foreign_keys = OFF")
        for version, migrate in (
            (6, _migrate_v6),
            (7, _migrate_v7),
            (8, _migrate_v8),
            (9, _migrate_v9),
        ):
            migrate(connection)
            connection.execute("INSERT INTO schema_migrations(version) VALUES (?)", (version,))
        connection.execute(
            "INSERT INTO notes_sources(id, meeting_id, generation_id, source_version, "
            "notes_source_version, meeting_date, snapshot_json) VALUES "
            "('old-source', 'old-meeting', 'old-generation', 1, 1, '2024-05-06', '{}')"
        )
        connection.execute(
            "INSERT INTO tasks(id, request_id, request_hash, meeting_id, kind, model_path, "
            "model_name, device, compute_type, language_hint, status, stage, result_scope, "
            "audio_duration_seconds, notes_provider, notes_connection_version, notes_model, "
            "notes_reasoning_effort, notes_prompt_version, notes_schema_version, "
            "notes_source_id) VALUES ('old-notes-task', 'old-notes-request', 'old-notes-hash', "
            "'old-meeting', 'notes', '', 'gpt-6.1-sol', 'auto', 'provider', 'en', 'succeeded', "
            "'succeeded', 'notes_only', 12.0, 'chatgpt', 3, 'gpt-6.1-sol', 'high', "
            "'notes-hierarchical-v6', 1, 'old-source')"
        )
        connection.execute(
            "INSERT INTO notes_revisions(id, meeting_id, source_snapshot_id, task_id, markdown, "
            "edit_version, provider, model, reasoning_effort, connection_version, "
            "prompt_version, schema_version, coverage_json) VALUES ('old-revision', "
            "'old-meeting', 'old-source', 'old-notes-task', ?, 4, 'chatgpt', 'gpt-6.1-sol', "
            "'high', 3, 'notes-hierarchical-v6', 1, '{\"version\":1}')",
            (edited,),
        )
        assert connection.execute("SELECT MAX(version) FROM schema_migrations").fetchone() == (9,)

    initialize(data_dir)
    initialize(data_dir)

    with sqlite3.connect(database) as connection:
        connection.execute("PRAGMA foreign_keys = ON")
        assert connection.execute(
            "SELECT markdown, edit_version, coverage_json, citations_json FROM notes_revisions "
            "WHERE id = 'old-revision'"
        ).fetchone() == (edited, 4, '{"version":1}', None)
        assert connection.execute("SELECT MAX(version) FROM schema_migrations").fetchone() == (
            SCHEMA_VERSION,
        )
        assert connection.execute("PRAGMA foreign_key_check").fetchall() == []
        connection.execute(
            "UPDATE notes_revisions SET citations_json = '[]' WHERE id = 'old-revision'"
        )
        with pytest.raises(sqlite3.IntegrityError):
            connection.execute(
                "UPDATE notes_revisions SET citations_json = 'not json' WHERE id = 'old-revision'"
            )
        connection.execute(
            "UPDATE notes_revisions SET citations_json = NULL WHERE id = 'old-revision'"
        )

    # The revision made before citations were kept reads as it did, with none to show.
    revision = notes_state(data_dir, "old-meeting")["revisions"][0]
    assert (revision["markdown"], revision["edit_version"], revision["citations"]) == (
        edited,
        4,
        [],
    )
    assert get_note(data_dir, "old-revision")["citations"] == []


def test_schema_v11_forbids_updating_a_notes_source_and_keeps_a_populated_v10_database(tmp_path):
    data_dir = tmp_path / "version-ten-data"
    data_dir.mkdir(mode=0o700)
    database = data_dir / "app.sqlite3"
    _create_legacy_database(database, version=5)
    snapshot = '{"segments":[{"id":"old-segment","text":"As first saved."}]}'
    with sqlite3.connect(database) as connection:
        connection.execute("PRAGMA foreign_keys = OFF")
        for version, migrate in (
            (6, _migrate_v6),
            (7, _migrate_v7),
            (8, _migrate_v8),
            (9, _migrate_v9),
            (10, _migrate_v10),
        ):
            migrate(connection)
            connection.execute("INSERT INTO schema_migrations(version) VALUES (?)", (version,))
        connection.execute(
            "INSERT INTO notes_sources(id, meeting_id, generation_id, source_version, "
            "notes_source_version, meeting_date, snapshot_json) VALUES "
            "('old-source', 'old-meeting', 'old-generation', 1, 1, '2024-05-06', ?)",
            (snapshot,),
        )
        # Before the migration nothing stops a raw UPDATE, which is why the trigger exists.
        connection.execute("UPDATE notes_sources SET meeting_date = NULL WHERE id = 'old-source'")
        connection.execute(
            "UPDATE notes_sources SET meeting_date = '2024-05-06' WHERE id = 'old-source'"
        )
        assert connection.execute("SELECT MAX(version) FROM schema_migrations").fetchone() == (10,)

    initialize(data_dir)
    initialize(data_dir)

    with sqlite3.connect(database) as connection:
        connection.execute("PRAGMA foreign_keys = ON")
        assert connection.execute("SELECT MAX(version) FROM schema_migrations").fetchone() == (
            SCHEMA_VERSION,
        )
        assert connection.execute("PRAGMA foreign_key_check").fetchall() == []
        assert connection.execute(
            "SELECT snapshot_json, meeting_date FROM notes_sources WHERE id = 'old-source'"
        ).fetchone() == (snapshot, "2024-05-06")
        for column, value in (("snapshot_json", "'{}'"), ("meeting_date", "NULL")):
            with pytest.raises(sqlite3.IntegrityError, match="notes_sources_are_immutable"):
                connection.execute(f"UPDATE notes_sources SET {column} = {value}")
        assert connection.execute(
            "SELECT snapshot_json, meeting_date FROM notes_sources WHERE id = 'old-source'"
        ).fetchone() == (snapshot, "2024-05-06")
        # A snapshot is still made by inserting a new row.
        connection.execute(
            "INSERT INTO notes_sources(id, meeting_id, generation_id, source_version, "
            "notes_source_version, meeting_date, snapshot_json) VALUES "
            "('new-source', 'old-meeting', 'old-generation', 2, 1, NULL, '{}')"
        )


def test_schema_v15_records_the_runtime_of_existing_generations(tmp_path):
    data_dir = tmp_path / "data"
    database = initialize(data_dir)
    with sqlite3.connect(database) as connection:
        connection.execute("PRAGMA foreign_keys = OFF")
        connection.execute("DELETE FROM schema_migrations WHERE version >= 15")
        connection.execute("DROP TRIGGER notes_saved_versions_after_insert")
        connection.execute("DROP TRIGGER notes_saved_versions_after_save")
        connection.execute("DROP TABLE notes_saved_versions")
        connection.execute("DROP TABLE transcript_segment_reviews")
        connection.execute("DROP TABLE transcript_edit_events")
        for trigger in (
            "extension_recordings_ready_insert_guard",
            "extension_recordings_ready_update_guard",
            "extension_recording_sessions_ready_insert_guard",
            "extension_recording_sessions_ready_guard",
        ):
            connection.execute(f"DROP TRIGGER IF EXISTS {trigger}")
        for table in (
            "extension_recording_tombstones",
            "extension_recording_reservations",
            "extension_recording_chunks",
            "extension_recording_sessions",
        ):
            connection.execute(f"DROP TABLE IF EXISTS {table}")
        connection.execute("DROP TABLE recordings")
        connection.execute(
            "CREATE TABLE recordings ("
            "id TEXT PRIMARY KEY, "
            "meeting_id TEXT NOT NULL UNIQUE REFERENCES meetings(id) ON DELETE RESTRICT, "
            "upload_id TEXT NOT NULL UNIQUE REFERENCES uploads(id) ON DELETE RESTRICT, "
            "storage_key TEXT NOT NULL UNIQUE, "
            "content_type TEXT NOT NULL DEFAULT 'audio/mp4', "
            "duration_seconds REAL NOT NULL CHECK(duration_seconds > 0), "
            "created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP"
            ")"
        )
        connection.execute("DROP TABLE extension_sessions")
        connection.execute("DROP TABLE extension_pairing_codes")
        connection.execute("DROP TABLE extension_devices")
        connection.execute("DROP TABLE extension_pairing_rate")
        connection.execute("DROP TABLE extension_auth_installation")
        connection.execute("ALTER TABLE tasks DROP COLUMN asr_model")
        connection.execute("ALTER TABLE tasks DROP COLUMN owner_role")
        connection.execute("ALTER TABLE tasks DROP COLUMN diarization_mode")
        connection.execute("ALTER TABLE transcript_generations DROP COLUMN device")
        connection.execute("ALTER TABLE transcript_generations DROP COLUMN compute_type")
        connection.execute("ALTER TABLE transcript_generations DROP COLUMN diarization_mode")
        connection.execute(
            "INSERT INTO meetings(id, title, meeting_date, language_hint) "
            "VALUES ('m', 'Older', '2026-01-15', 'vi')"
        )
        connection.execute(
            "INSERT INTO tasks(id, request_id, request_hash, meeting_id, kind, model_path, "
            "model_name, device, compute_type, language_hint, status, stage, "
            "audio_duration_seconds) VALUES ('t', 'r', 'h', 'm', 'transcription', '/m', 'm', "
            "'cuda', 'float16', 'vi', 'succeeded', 'succeeded', 1)"
        )
        connection.execute(
            "INSERT INTO transcript_generations(id, meeting_id, task_id, generation_number, "
            "status, language_hint, model_name, uncertainty_policy, segment_count) "
            "VALUES ('g', 'm', 't', 1, 'complete', 'vi', 'm', 'p', 0)"
        )

    initialize(data_dir)

    with sqlite3.connect(database) as connection:
        assert connection.execute(
            "SELECT device, compute_type FROM transcript_generations WHERE id = 'g'"
        ).fetchone() == ("cuda", "float16")
        assert connection.execute("SELECT asr_model FROM tasks WHERE id = 't'").fetchone() == (
            "auto",
        )


def test_schema_v26_backfills_null_meeting_dates_from_created_at(tmp_path):
    data_dir = tmp_path / "v26-data"
    database = initialize(data_dir)
    with sqlite3.connect(database) as connection:
        connection.execute("DROP TRIGGER meetings_require_date_insert")
        connection.execute("DROP TRIGGER meetings_require_date_update")
        connection.execute("DELETE FROM schema_migrations WHERE version = 26")
        for meeting_id, created_at, meeting_date in (
            ("sqlite-ts", "2025-03-09 23:59:59", None),
            ("iso-ts", "2025-04-10T01:02:03Z", None),
            ("dated", "2025-05-11 00:00:00", "2026-01-02"),
        ):
            connection.execute(
                "INSERT INTO meetings(id, title, meeting_date, language_hint, created_at) "
                "VALUES (?, ?, ?, 'en', ?)",
                (meeting_id, meeting_id, meeting_date, created_at),
            )

    initialize(data_dir)

    with sqlite3.connect(database) as connection:
        rows = connection.execute(
            "SELECT id, meeting_date, metadata_version, notes_source_version "
            "FROM meetings ORDER BY id"
        ).fetchall()
        assert connection.execute("SELECT MAX(version) FROM schema_migrations").fetchone() == (
            SCHEMA_VERSION,
        )
    assert rows == [
        ("dated", "2026-01-02", 1, 1),
        ("iso-ts", "2025-04-10", 1, 1),
        ("sqlite-ts", "2025-03-09", 1, 1),
    ]


def test_meeting_date_triggers_reject_null_insert_and_update(tmp_path):
    database = initialize(tmp_path / "trigger-data")
    with sqlite3.connect(database) as connection:
        with pytest.raises(sqlite3.IntegrityError, match="meeting_date is required"):
            connection.execute(
                "INSERT INTO meetings(id, title, language_hint) VALUES ('n', 'No date', 'en')"
            )
        connection.execute(
            "INSERT INTO meetings(id, title, meeting_date, language_hint) "
            "VALUES ('d', 'Dated', '2026-01-15', 'en')"
        )
        with pytest.raises(sqlite3.IntegrityError, match="meeting_date is required"):
            connection.execute("UPDATE meetings SET meeting_date = NULL WHERE id = 'd'")
        connection.execute("UPDATE meetings SET meeting_date = '2026-02-01' WHERE id = 'd'")
        assert connection.execute("SELECT meeting_date FROM meetings").fetchall() == [
            ("2026-02-01",)
        ]


def _gate_row(database):
    with sqlite3.connect(database) as connection:
        return connection.execute(
            "SELECT format_version, admission, reason FROM processing_cutover_gate WHERE id = 1"
        ).fetchone()


def test_fresh_install_opens_stage_policy_gate(settings):
    database = initialize(settings.data_dir)

    assert _gate_row(database) == (1, "enabled", None)
    assert processing_stage_capabilities(settings.data_dir)["admission"] == {
        "state": "enabled",
        "reason": None,
        "format_version": 1,
    }


def test_upgrade_from_pre_policy_schema_keeps_gate_disabled(settings, monkeypatch):
    database = _create_v24_database(settings.data_dir, monkeypatch)

    initialize(settings.data_dir)

    assert _gate_row(database) == (1, "disabled", "execution_not_ready")


def test_operator_disabled_gate_survives_initialize(settings):
    database = initialize(settings.data_dir)
    set_processing_stage_gate(settings.data_dir, admission="disabled", reason="maintenance")

    initialize(settings.data_dir)

    assert _gate_row(database) == (1, "disabled", "maintenance")
