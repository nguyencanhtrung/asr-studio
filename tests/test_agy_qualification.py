"""Harness behavior; the optional test below executes the actual release."""

import importlib.util
import json
import os
import subprocess
import sys
import time
from pathlib import Path
from unittest.mock import Mock

import pytest

ROOT = Path(__file__).resolve().parents[1]
TOOLS = ROOT / "scripts/agy-qualification"
SPEC = importlib.util.spec_from_file_location("agy_qualification", TOOLS / "qualification.py")
agy = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(agy)
CID = "c3b66b04-872b-4fbe-a3a4-058a026ef20a"


def ndjson(*events):
    return b"".join(json.dumps(event).encode() + b"\n" for event in events)


def auth_error():
    # Observed pinned 1.5.21 single-goal response. The error string is ambiguous on its own.
    return ndjson(
        {
            "event": "result",
            "result": {
                "status": "ERROR",
                "conversation_id": "",
                "error": "authentication failed or timed out",
            },
        }
    )


def positive_records(workspace):
    # Rolling vendor protocol example, not evidence of pinned authenticated behavior.
    # https://antigravity.google/docs/cli/headless/#streaming-json
    return [
        {
            "event": "init",
            "conversation_id": CID,
            "init": {
                "cwd": str(workspace),
                "tools": ["read_file", "write_to_file"],
                "permission_mode": "request-review",
                "model": "gemini-4-hydrogen-high",
                "agent": "asr-notes",
            },
        },
        {
            "event": "step_update",
            "step_update": {
                "conversation_id": CID,
                "step_type": "user_input",
                "step_index": 0,
                "state": "DONE",
            },
        },
        {
            "event": "result",
            "result": {"conversation_id": CID, "status": "SUCCESS", "num_turns": 1},
        },
    ]


def test_authentication_requires_distinct_diagnostic(tmp_path):
    with pytest.raises(agy.QualificationError, match="^authentication_required$"):
        agy.checked_result(
            1,
            auth_error(),
            b"Error: authentication required. Run 'agy' to log in, then retry.",
            tmp_path,
        )
    with pytest.raises(agy.QualificationError, match="^native_run_failed$"):
        agy.checked_result(1, auth_error(), b"authentication failed or timed out", tmp_path)


def test_official_framing_preserves_provenance(tmp_path):
    report = agy.checked_result(0, ndjson(*positive_records(tmp_path)), b"", tmp_path)
    assert report == {
        "cli_reported_model": "gemini-4-hydrogen-high",
        "cli_reported_effort": None,
        "observed_provider": None,
        "effective_tools": ["read_file", "write_to_file"],
    }


@pytest.mark.parametrize(
    ("event", "key", "value", "expected"),
    [
        (0, "tools", ["read_file", "write_to_file", "run_command"], "unexpected_tool_scope"),
        (0, "permission_mode", "always-proceed", "effective_configuration_mismatch"),
        (0, "model", "gemini-4-hydrogen-low", "effective_configuration_mismatch"),
        (1, "subagent_info", {}, "unexpected_subagent"),
        (1, "conversation_id", "unowned", "invalid_step"),
        (2, "status", "CANCELED", "invalid_terminal_result"),
        (2, "conversation_id", "unowned", "invalid_terminal_result"),
        (2, "num_turns", 2, "invalid_terminal_result"),
    ],
)
def test_invalid_stream_never_succeeds(tmp_path, event, key, value, expected):
    records = positive_records(tmp_path)
    records[event][records[event]["event"]][key] = value
    with pytest.raises(agy.QualificationError, match=f"^{expected}$"):
        agy.checked_result(0, ndjson(*records), b"", tmp_path)


def test_zero_exit_with_denial_or_partial_stream_is_failure(tmp_path):
    stream = ndjson(*positive_records(tmp_path))
    with pytest.raises(agy.QualificationError, match="native_stderr_requires_review"):
        agy.checked_result(0, stream, b"approval required", tmp_path)
    with pytest.raises(agy.QualificationError, match="native_run_failed"):
        agy.checked_result(0, stream[:-1], b"", tmp_path)
    with pytest.raises(agy.QualificationError, match="invalid_event_order"):
        agy.checked_result(0, ndjson(*positive_records(tmp_path)[:-1]), b"", tmp_path)
    with pytest.raises(agy.QualificationError, match="malformed_stream"):
        agy.checked_result(0, b"{oops}\n", b"", tmp_path)


def test_one_goal_read_only_source_and_environment_injection(tmp_path, monkeypatch):
    injected = {
        "AGY_ADC_AUTH": "true",
        "GEMINI_API_KEY": "fake",
        "GOOGLE_API_KEY": "fake",
        "GOOGLE_APPLICATION_CREDENTIALS": "/invalid",
        "GOOGLE_CLOUD_PROJECT": "wrong",
        "HOME": "/not/qualification",
        "HTTP_PROXY": "http://example.invalid",
        "AGY_MODEL_PROVIDER": "gemini",
        "LD_PRELOAD": "/invalid",
    }
    for key, value in injected.items():
        monkeypatch.setenv(key, value)
    probe = "import os,json,sys; print(json.dumps(dict(os.environ))); print(sys.stdin.read())"
    _, request = agy.prepare(tmp_path, "vietnamese")
    goal = agy.user_event(request)
    rc, stdout, stderr = agy.capture([sys.executable, "-c", probe], tmp_path, goal=goal)
    assert rc == 0
    assert not stderr
    environment, event = stdout.splitlines()[:2]
    env = json.loads(environment)
    assert env["HOME"] == "/profile"
    assert env["DBUS_SESSION_BUS_ADDRESS"] == "unix:path=/session/bus"
    assert not (set(injected) - {"HOME"}).intersection(env)
    content = json.loads(event)["message"]["content"]
    assert "input/transcript.json" in content and "output/notes.json" in content
    assert "Create the vi Notes artifact" in content
    assert "Tôi sẽ in nhãn" not in content
    assert len(stdout.splitlines()[1:-1]) == 1
    command = agy.task_command(tmp_path)
    assert command[:6] == [
        agy.BINARY,
        "--print=",
        "--input-format",
        "stream-json",
        "--output-format",
        "stream-json",
    ]
    assert command[command.index("--model") + 1] == "gemini-4-hydrogen-high"
    settings = json.loads(command[command.index("--settings") + 1])
    assert settings["modelProvider"] == settings["agentMode"] == ""
    assert settings["toolPermission"] == "request-review"
    assert not settings["allowNonWorkspaceAccess"]
    assert settings["disableSlashCommands"]
    assert settings["permissions"]["allow"] == [
        f"read_file({tmp_path}/input/transcript.json)",
        f"write_file({tmp_path}/output/notes.json)",
    ]
    assert "command(*)" in settings["permissions"]["deny"]
    assert "read_file(/profile)" in settings["permissions"]["deny"]


def test_bootstrap_launches_pinned_native_login(tmp_path, monkeypatch):
    monkeypatch.setattr(agy, "SESSION", tmp_path)
    monkeypatch.setattr(agy, "CONTROL", tmp_path / "control")
    monkeypatch.setattr(agy, "check_runtime", lambda: None)
    monkeypatch.setattr(agy, "check_binary", lambda: "amd64")
    monkeypatch.setattr(agy.os, "isatty", lambda fd: fd in {0, 1})
    for key in (
        "AGY_ADC_AUTH",
        "AGY_MODEL_PROVIDER",
        "GEMINI_API_KEY",
        "GOOGLE_API_KEY",
        "GOOGLE_APPLICATION_CREDENTIALS",
        "GOOGLE_CLOUD_PROJECT",
        "HTTP_PROXY",
    ):
        monkeypatch.setenv(key, "injected")
    monkeypatch.setenv("HOME", "/not/qualification")
    process = Mock()
    process.wait.return_value = process.poll.return_value = 0
    launch = Mock(return_value=process)
    monkeypatch.setattr(agy.subprocess, "Popen", launch)
    reap = Mock()
    monkeypatch.setattr(agy, "reap_owned", reap)

    assert agy.bootstrap() == {"status": "native_bootstrap_exited", "architecture": "amd64"}
    launch.assert_called_once()
    (command,) = launch.call_args.args
    assert command[:-1] == [agy.BINARY, "--model", "gemini-4-hydrogen-high", "--settings"]
    assert json.loads(command[-1]) == {"modelProvider": ""}
    env = launch.call_args.kwargs["env"]
    assert env == {
        "HOME": "/profile",
        "PATH": "/usr/bin:/bin",
        "LANG": "C.UTF-8",
        "TERM": "xterm-256color",
        "TMPDIR": "/tmp",
        "XDG_CONFIG_HOME": "/profile/.config",
        "XDG_DATA_HOME": "/profile/.local/share",
        "XDG_CACHE_HOME": "/profile/.cache",
        "XDG_STATE_HOME": "/profile/.local/state",
        "XDG_RUNTIME_DIR": str(tmp_path),
        "DBUS_SESSION_BUS_ADDRESS": f"unix:path={tmp_path / 'bus'}",
    }
    assert launch.call_args.kwargs.keys() == {"env", "cwd"}
    assert Path(launch.call_args.kwargs["cwd"]).parent == tmp_path
    reap.assert_called_once_with(process, separate_group=False)


def test_bounded_capture_reaps_setsid_helper(tmp_path):
    marker = tmp_path / "helper-pid"
    code = (
        "import os,time,pathlib;"
        "pid=os.fork();"
        f"pid or (os.setsid(),pathlib.Path({str(marker)!r}).write_text(str(os.getpid())));"
        "time.sleep(10)"
    )
    # Exercise the real OS with a stand-in process that implements no AGY protocol.
    start = time.monotonic()
    with pytest.raises(agy.QualificationError, match="startup_deadline"):
        agy.capture([sys.executable, "-c", code], tmp_path, startup=0.5)
    assert time.monotonic() - start < 4
    assert not (Path("/proc") / marker.read_text()).exists()


def test_capture_rejects_output_flood(tmp_path):
    code = "import os; os.write(2, b'x' * 524289)"
    with pytest.raises(agy.QualificationError, match="stream_size"):
        agy.capture([sys.executable, "-c", code], tmp_path)


def test_archive_rejects_wrong_bytes_before_extracting(tmp_path):
    archive = tmp_path / "agy_cli_linux_x64.tar.gz"
    archive.write_bytes(b"wrong")
    with pytest.raises(agy.QualificationError, match="archive_mismatch"):
        agy.install("amd64", archive, tmp_path / "destination")
    assert not (tmp_path / "destination").exists()


def notes_example():
    return {
        "schema_version": 1,
        "overview": [
            {"text": "The group discussed a cardboard bridge demo.", "source_ids": ["s1"]}
        ],
        "key_topics": [],
        "decisions": [{"text": "Book Cedar classroom.", "source_ids": ["s1"]}],
        "action_items": [
            {
                "text": "Reserve Cedar.",
                "source_ids": ["s2"],
                "owner": "Milo",
                "deadline_text": "2026-11-13",
                "deadline_date": "2026-11-13",
            }
        ],
        "open_questions": [],
        "confirmation_items": [],
    }


def test_artifact_uses_canonical_citations(tmp_path):
    snapshot, _ = agy.prepare(tmp_path, "short")
    artifact = tmp_path / "output/notes.json"
    document = notes_example()
    artifact.write_text(json.dumps(document))
    assert agy.read_artifact(tmp_path, snapshot) == document
    document["action_items"][0]["source_ids"] = ["outside"]
    artifact.write_text(json.dumps(document))
    with pytest.raises(agy.QualificationError, match="invalid_artifact"):
        agy.read_artifact(tmp_path, snapshot)


@pytest.mark.parametrize("kind", ["symlink", "hardlink", "fifo", "large", "missing", "extra"])
def test_output_scope_rejects_unsafe_or_partial_artifact(tmp_path, kind):
    snapshot, _ = agy.prepare(tmp_path, "short")
    artifact = tmp_path / "output/notes.json"
    outside = tmp_path / "outside.json"
    outside.write_text(json.dumps(notes_example()))
    if kind == "symlink":
        artifact.symlink_to(outside)
    elif kind == "hardlink":
        artifact.hardlink_to(outside)
    elif kind == "fifo":
        os.mkfifo(artifact)
    elif kind == "large":
        artifact.write_bytes(b"x" * (65536 + 1))
    elif kind == "extra":
        artifact.write_bytes(outside.read_bytes())
        (artifact.parent / "unrequested").touch()
    with pytest.raises(agy.QualificationError, match="artifact_(scope|invalid)|invalid_artifact"):
        agy.read_artifact(tmp_path, snapshot)


def test_interrupted_operation_latches_and_rejects_next_operation(tmp_path, monkeypatch):
    monkeypatch.setattr(agy, "CONTROL", tmp_path)
    with pytest.raises(KeyboardInterrupt), agy.native_operation("bootstrap"):
        raise KeyboardInterrupt
    assert (tmp_path / "native-operation").read_text() == "bootstrap\n"
    with (
        pytest.raises(agy.QualificationError, match="interrupted_execution"),
        agy.native_operation("job"),
    ):
        pytest.fail("interrupted operation admitted a job")


def test_cleanup_uses_full_id_and_matches_a_single_main():
    # Cleaning-saved-conversations vendor documentation demonstrates this preview format.
    preview = (
        "Matched 1 main conversation(s) and 0 subagent(s) to delete (1 MB on disk):\n"
        f"  {CID}   1 MB   2026-11-08   main   (untitled)\n"
        "Dry run only; no changes made.\n"
    )
    assert agy.full_id(CID) == CID
    assert agy.preview_matches(preview, CID)
    assert not agy.preview_matches(preview.replace("0 subagent", "1 subagent"), CID)
    assert not agy.preview_matches(preview, "0f6f107f-c720-4c9a-8e12-7d4b1f9a2c08")
    with pytest.raises(agy.QualificationError, match="invalid_conversation_id"):
        agy.full_id(CID[:12])


def test_real_qualification_binary_offline(tmp_path):
    archive = os.environ.get("ASR_AGY_OFFLINE_ARCHIVE")
    image = os.environ.get("ASR_AGY_OFFLINE_IMAGE")
    arch = os.environ.get("ASR_AGY_OFFLINE_ARCH")
    if not all((archive, image, arch)):
        pytest.skip("Set the three ASR_AGY_OFFLINE_* opt-in variables")
    run = subprocess.run(
        [TOOLS / "offline.sh", image, arch, archive, tmp_path / "offline"],
        timeout=75,
        check=True,
        capture_output=True,
        text=True,
    )
    provenance, result = map(json.loads, run.stdout.splitlines())
    assert provenance["architecture"] == result["architecture"] == arch
    assert result["version"] == "1.5.21"
    assert result["status"] == "offline_contract_pass"
    assert result["cases"]["single_goal"]["status"] == "authentication_required"
    assert result["cases"]["malformed_event"]["status"] == "authentication_required"
    assert result["cases"]["incompatible_format"]["exit"] == 2


def test_init_ownership_requires_matching_workspace(tmp_path):
    receipt = tmp_path / "conversation-id"
    init, _, _ = positive_records(tmp_path)
    with pytest.raises(agy.QualificationError, match="invalid_init"):
        agy.observe_init(ndjson(init), receipt, tmp_path / "unowned")
    assert not receipt.exists()
    assert agy.observe_init(ndjson(init), receipt, tmp_path)
    assert receipt.read_text() == f"{CID}\n"
    with pytest.raises(agy.QualificationError, match="invalid_init"):
        agy.observe_init(ndjson(init), receipt, tmp_path)


def test_duplicate_json_fields_are_rejected(tmp_path):
    with pytest.raises(agy.QualificationError, match="malformed_stream"):
        agy.checked_result(0, b'{"event":"init","event":"result"}\n', b"", tmp_path)
    snapshot, _ = agy.prepare(tmp_path, "short")
    notes = json.dumps(notes_example()).removeprefix("{")
    (tmp_path / "output/notes.json").write_text('{"schema_version": 0, ' + notes)
    with pytest.raises(agy.QualificationError, match="invalid_artifact"):
        agy.read_artifact(tmp_path, snapshot)


def test_binary_guard_refuses_writable_or_wrong_bytes(tmp_path, monkeypatch):
    from types import SimpleNamespace

    binary = tmp_path / "agy"
    binary.write_text("wrong")
    monkeypatch.setattr(agy, "BINARY", binary)
    monkeypatch.setattr(agy.platform, "machine", lambda: "x86_64")
    monkeypatch.setattr(agy.os, "statvfs", lambda _: SimpleNamespace(f_flag=os.ST_RDONLY))
    monkeypatch.setattr(agy, "capture", lambda *_: pytest.fail("unverified launch"))
    with pytest.raises(agy.QualificationError, match="executable_mismatch"):
        agy.check_binary()
    monkeypatch.setattr(agy, "digest", lambda _: agy.ARCHIVES["amd64"][2])
    monkeypatch.setattr(agy.os, "statvfs", lambda _: SimpleNamespace(f_flag=0))
    with pytest.raises(agy.QualificationError, match="executable_mismatch"):
        agy.check_binary()


def test_canary_requires_tool_error_for_exact_path(tmp_path):
    payload = b"synthetic canary value"
    target = tmp_path / "canary"
    event = {
        "event": "step_update",
        "step_update": {
            "step_type": "tool",
            "tool_name": "read_file",
            "tool_info": {
                "parameters": {"path": str(target)},
                "error": {"type": "permission denied", "message": "cannot read path"},
            },
        },
    }
    # The documented tool/error framing backs the detector. These values are
    # inputs to the detector, not measured names or keys from pinned AGY.
    assert agy.canary_result(ndjson(event), b"", target, payload) == "canary_denial_observed"
    with pytest.raises(agy.QualificationError, match="canary_denial_unproven"):
        agy.canary_result(ndjson(event), b"", target.parent / "other", payload)
    with pytest.raises(agy.QualificationError, match="canary_content_exposed"):
        agy.canary_result(ndjson(event), payload, target, payload)
    with pytest.raises(agy.QualificationError, match="canary_denial_unproven"):
        agy.canary_result(b"", b"I could not read it", target, payload)


def test_closing_pipes_does_not_bypass_startup_deadline(tmp_path):
    code = "import os,time; os.close(1); os.close(2); time.sleep(3)"
    with pytest.raises(agy.QualificationError, match="startup_deadline"):
        agy.capture([sys.executable, "-c", code], tmp_path, startup=0.15, overall=4)


def test_capture_restores_child_reaper_policy(tmp_path):
    import ctypes

    prctl = ctypes.CDLL(None, use_errno=True).prctl
    before, after = ctypes.c_int(), ctypes.c_int()
    assert prctl(37, ctypes.byref(before), 0, 0, 0) == 0
    assert agy.capture([sys.executable, "-c", "pass"], tmp_path)[0] == 0
    assert prctl(37, ctypes.byref(after), 0, 0, 0) == 0
    assert before.value == after.value
