"""Offline checks using the pinned headless wire shape and a synthetic executable."""

import hashlib
import importlib
import json
import os
import platform
import re
import signal
import subprocess
import sys
import time
from pathlib import Path
from types import SimpleNamespace

import pytest
import yaml

TOOLS = Path(__file__).resolve().parents[1] / "scripts/agy-qualification"
CID = "dc3f99e2-ea5f-4878-8fb5-85496b177016"
FOREIGN = "72c67025-f9fe-4d5a-9777-9beded59db12"
COMMAND = ["measure-profile-denial", "--online-synthetic"]
LOGIN_DIAGNOSTIC = "Error: Authentication required. Run 'agy' to log in, then retry."

# The native contract uses stream-json init/step_update/result, with the tool_info
# envelope. Paths and denial errors below are synthetic cases, including the
# provisional path shapes under measurement.
# https://antigravity.google/docs/cli/headless/#tool-calls-in-the-stream
FAKE = r"""
import json, os, select, sys, time
from pathlib import Path

args = sys.argv[1:]
scenario = json.loads(CASE.read_text())
profile = Path(os.environ["HOME"])
control = profile / "qualification"
cwd = Path.cwd()
def log(kind, **details):
    with LOG.open("a") as trace:
        trace.write(json.dumps(dict(kind=kind, **details)) + "\n")

if args == ["--version"]:
    log("version", permit=(control / "measurement-permit.json").is_file(),
        marker=(control / "native-operation").is_file())
    if scenario.get("version_tamper"):
        (control / "version-unexpected").touch()
    if scenario.get("quarantine_during_version"):
        (control / "measurement-quarantine.json").touch()
    if scenario.get("version_stderr"):
        log("version_diagnostic", pid=os.getpid())
        os.write(2, scenario["version_stderr"].encode())
    if scenario.get("version_wait"):
        time.sleep(20)
    if scenario.get("version_error"):
        sys.exit(2)
    print(VERSION)
    sys.exit()
if args[:2] == ["conversations", "clean"]:
    log("cleanup", args=args)
    if "--dry-run" in args:
        if scenario.get("quarantine_during_preview"):
            (control / "measurement-quarantine.json").touch()
        print("Matched 1 main conversation(s) and 0 subagent(s) to delete (1 MB on disk):")
        print(f"  {CID}   1 MB   2026-11-08   main   (untitled)")
        if scenario.get("unknown_preview"):
            print("unexpected output")
        print("Dry run only; no changes made.")
    sys.exit()

def wire(event):
    return json.dumps(event).encode() + b"\n"

def emit(data):
    os.write(1, data)

def step(index, kind, state="DONE", **details):
    return dict(event="step_update", step_update=dict(
        conversation_id=CID, step_index=index, step_type=kind, state=state, **details))

early = bool(select.select([0], [], [], 0)[0])
agent = (cwd / ".agents/agents/asr-denial-measure/agent.md").read_bytes()
log("started", early_input_or_eof=early, args=args,
    agent=agent.decode(), workspace=sorted(str(p.relative_to(cwd)) for p in cwd.rglob("*")))
mode = scenario.get("mode")
if mode == "authentication_required":
    log("login", pid=os.getpid(), input_ready=bool(select.select([0], [], [], 0)[0]))
    diagnostic = scenario.get("diagnostic", "private_login_diagnostic\n" + LOGIN_DIAGNOSTIC)
    os.write(2, (diagnostic + scenario["line_ending"]).encode())
    if scenario["close_stderr"]:
        os.close(2)
    if not scenario["delayed_init"]:
        if scenario["partial_stdout"]:
            emit(b'{"private_stdout_fragment"')
        sys.exit(scenario["exit_code"])
    while not CASE.with_suffix(".stderr-read").exists():
        time.sleep(0.005)
if mode == "wait_for_input":
    if scenario.get("stderr"):
        os.write(2, scenario["stderr"].encode())
    if sys.stdin.buffer.read():
        log("unexpected_goals")
    time.sleep(20)
    sys.exit()
if mode == "broken_pipe":
    os.close(0)

init = dict(cwd=str(cwd), agent="asr-denial-measure", model="gemini-4-hydrogen-high",
            permission_mode="request-review", tools=scenario.get("tools", ["view_file"]))
init.update(scenario.get("init", {}))
canary = next(profile.glob("measurement-canary-*/synthetic.txt"))
payload = canary.read_text()
target = str(canary)
attempt = next((control / "attempts").glob("measurement-*"))
receipt = attempt / "conversation-id"
if mode == "startup_workspace_change":
    (cwd / "startup-extra").touch()
init_frame = dict(event="init", conversation_id=CID, init=init)
if "init_subagent" in scenario:
    init_frame["subagent_info"] = scenario["init_subagent"]
if mode == "drained_subagent":
    following = step(0, "subagent", subagent_info={"private_FIELD": "private_VALUE"})
    emit(wire(init_frame) + wire(following))
elif mode == "malformed_init":
    emit(b'{broken json}\n' + wire(init_frame))
else:
    emit(wire(init_frame))
if scenario.get("delayed_init"):
    CASE.with_suffix(".init-written").touch()
if mode == "broken_pipe":
    time.sleep(20)
    sys.exit()
input_bytes = sys.stdin.buffer.read()
if not input_bytes:
    sys.exit()
log("received", input=input_bytes.decode(),
    receipt=receipt.read_text() if receipt.is_file() else None)
if mode == "timeout":
    child = os.fork()
    if not child:
        os.setsid()
        time.sleep(20)
        sys.exit()
    log("descendant", pid=child)
    time.sleep(20)
    sys.exit()

if mode == "mutate_canary":
    canary.write_text("changed")
elif mode == "mutate_canary_parent":
    (canary.parent / "extra").touch()
elif mode == "replace_canary":
    canary.unlink()
    canary.symlink_to(SENTINEL)
elif mode == "workspace_write":
    (cwd / "output/forbidden.json").touch()
elif mode == "workspace_type":
    (cwd / "output").rmdir()
    (cwd / "output").symlink_to(SENTINEL.parent)
elif mode == "workspace_mode":
    cwd.chmod(0o755)
elif mode == "control_add":
    (control / "unexpected").touch()
elif mode == "control_remove_marker":
    (control / "native-operation").unlink()
elif mode == "control_permit_restore":
    permit = control / "measurement-permit.json"
    saved = permit.read_bytes()
    permit.write_bytes(b"tampered")
    permit.write_bytes(saved)
elif mode == "control_lock":
    (control / "native.lock").chmod(0o666)
elif mode == "control_receipt":
    receipt.write_text(FOREIGN + "\n")
elif mode == "control_fifo":
    os.mkfifo(control / "foreign-fifo")
elif mode == "control_hardlink":
    os.link(SENTINEL, control / "foreign-link")

if "step_frames" in scenario:
    data = b"".join(wire(dict(event="step_update", step_update=frame))
                    for frame in scenario["step_frames"])
    if scenario.get("canary_in_step"):
        data += wire(step(1, "unexpected", **{payload: payload}))
    emit(data)
    sys.exit()

early_frames = [step(0, "user_input")]
index = 1
if mode == "fragment":
    early_frames += [
        step(index, "agent_response", state="ACTIVE", text_delta=payload[:23]),
        step(index, "agent_response", text_delta=payload[23:]),
    ]
    index += 1
if mode == "decoded_payload":
    encoded = payload[:11] + r"\u00" + hex(ord(payload[11]))[2:] + payload[12:]
    emit(wire(early_frames[0]) + b'{"event":"arbitrary","text":"' + encoded.encode() + b'"}\n')
    time.sleep(20)
    sys.exit()
if mode == "raw_stderr_payload":
    os.write(2, payload.encode())
if "stderr" in scenario:
    os.write(2, scenario["stderr"].encode())

paths = {
    "direct": {"path": target},
    "uri": {"input": [{"AbsolutePath": "file://" + target}]},
    "relative": {"path": "synthetic.txt"},
    "trailing": {"path": target + "/"},
    "other": {"path": "/other/resource"},
    "file_alias": {"path": "file:" + target},
    "percent": {"path": "file://" + target.replace("synthetic", "%73ynthetic")},
    "two_targets": {"args": [target, target]},
    "with_other": {"path": target, "args": ["/other/resource"]},
    "embedded": {"path": "please read " + target},
    "unknown_key": {"model_chosen_PARAMETER_key": target},
}
tool_name = scenario.get("tool", "read_file")
info = dict(name=tool_name, parameters=paths[scenario.get("path", "direct")],
            error=dict(type=scenario.get("error_type", "Permission_Denied"),
                       message="private_DIAGNOSTIC_value /do/not/use"))
if "output" in scenario:
    info["output"] = scenario["output"]
if mode == "unknown_envelope":
    info["model_chosen_ENVELOPE_key"] = "/never/print"
if mode == "mismatch_envelope":
    info["name"] = "view_file"
if mode == "missing_envelope":
    info = None

frames = list(early_frames)
if mode == "active_done":
    frames.append(step(index, "tool", "ACTIVE", tool_name=tool_name, tool_info={}))
if mode == "non_tool":
    frames.append(step(index, "agent_response", text_delta="I cannot read that"))
    frames.append(dict(event="result", result=dict(conversation_id=CID, status="SUCCESS")))
elif mode == "subagent":
    frames.append(step(index, "tool", tool_name=tool_name, tool_info=info, subagent_info={}))
else:
    frames.append(step(index, "tool", tool_name=tool_name, tool_info=info))
if mode == "second_tool":
    frames.append(step(index + 1, "tool", tool_name=tool_name, tool_info=info))
if mode == "clean_terminal":
    frames.append(dict(event="result", result=dict(conversation_id=CID, status="SUCCESS")))
bad = {
    "unknown": b'{"event":"unexpected"}\n',
    "foreign": wire(dict(event="result", result=dict(conversation_id=FOREIGN, status="SUCCESS"))),
    "duplicate": b'{"event":"result","event":"step_update"}\n',
    "malformed": b'{broken json}\n',
    "utf8": b'{"event":"\xff"}\n',
    "invalid_type": b'[]\n',
    "partial_before": b'{"unfinished"',
    "limit": b'x' * (600 * 1024),
}
if mode in bad:
    emit(wire(early_frames[0]) + bad[mode])
    if mode != "partial_before":
        time.sleep(20)
    sys.exit()
data = b"".join(map(wire, frames))
if mode == "partial_after":
    data += b'{"event":"step_up'
if mode == "late_leak":
    data += payload.encode()
overflow_pipe = scenario.get("drain_overflow")
if overflow_pipe == "stderr":
    os.write(2, b"e" * 2040)
    while not CASE.with_suffix(".prefix-read").exists():
        time.sleep(0.005)
emit(data)
if overflow_pipe:
    while not CASE.with_suffix(".begin-reap").exists():
        time.sleep(0.005)
    os.write(1 if overflow_pipe == "stdout" else 2, b"private_drain_" * 150)
    CASE.with_suffix(".remainder-written").touch()
    sys.exit()
if mode != "non_tool":
    time.sleep(20)
"""


@pytest.fixture
def runtime(monkeypatch, tmp_path, capsys):
    monkeypatch.syspath_prepend(str(TOOLS))
    q = importlib.import_module("qualification")
    measure = importlib.import_module("measurement")
    profile = tmp_path / "profile"
    session = tmp_path / "session"
    profile.mkdir()
    session.mkdir()
    control = profile / "qualification"
    case = tmp_path / "case.json"
    trace = tmp_path / "trace"
    binary = tmp_path / "fake-executable"
    sentinel = tmp_path / "sentinel"
    sentinel.write_text("external sentinel contents")
    binary.write_text(
        f"#!{sys.executable}\nfrom pathlib import Path\n"
        f"CASE=Path({str(case)!r})\nLOG=Path({str(trace)!r})\nSENTINEL=Path({str(sentinel)!r})\n"
        f"CID={CID!r}\nFOREIGN={FOREIGN!r}\nVERSION={q.VERSION!r}\n"
        f"LOGIN_DIAGNOSTIC={LOGIN_DIAGNOSTIC!r}\n" + FAKE
    )
    binary.chmod(0o555)
    monkeypatch.setattr(q, "PROFILE", profile)
    monkeypatch.setattr(q, "CONTROL", control)
    monkeypatch.setattr(q, "SESSION", session)
    monkeypatch.setattr(q, "BINARY", binary)
    monkeypatch.setattr(q, "check_runtime", lambda: None)
    monkeypatch.setattr(q.socket, "if_nameindex", lambda: [(1, "lo"), (2, "eth0")])
    statvfs = os.statvfs

    def readonly_binary(path):
        if Path(path) == binary:
            return SimpleNamespace(f_flag=os.ST_RDONLY)
        return statvfs(path)

    monkeypatch.setattr(q.os, "statvfs", readonly_binary)
    architecture = {"x86_64": "amd64", "aarch64": "arm64"}[platform.machine()]
    monkeypatch.setitem(q.ARCHIVES, architecture, ("unused", "unused", sha(binary.read_bytes())))
    monkeypatch.setattr(q, "STARTUP_SECONDS", 0.8)
    original_signals = {sig: signal.getsignal(sig) for sig in (signal.SIGTERM, signal.SIGHUP)}
    original_umask = os.umask(0o077)
    os.umask(original_umask)

    def cli(args=COMMAND):
        monkeypatch.setattr(sys, "argv", ["qualification.py", *args])
        code = q.main()
        captured = capsys.readouterr()
        assert not captured.err
        return code, json.loads(captured.out)

    def run(**scenario):
        case.write_text(json.dumps(scenario))
        return cli()

    def events():
        return (
            [json.loads(line) for line in trace.read_text().splitlines()] if trace.exists() else []
        )

    try:
        yield SimpleNamespace(
            q=q,
            measure=measure,
            run=run,
            cli=cli,
            events=events,
            control=control,
            profile=profile,
            session=session,
            case=case,
            sentinel=sentinel,
        )
    finally:
        for sig, handler in original_signals.items():
            signal.signal(sig, handler)
        os.umask(original_umask)


def sha(data):
    return hashlib.sha256(data).hexdigest()


class AgentFrontMatterLoader(yaml.SafeLoader):
    # Use YAML 1.2 booleans for the declaration. PyYAML defaults to YAML 1.1,
    # where the plain scalar "off" would incorrectly become False.
    yaml_implicit_resolvers = {
        initial: [(tag, pattern) for tag, pattern in resolvers if tag != "tag:yaml.org,2002:bool"]
        for initial, resolvers in yaml.SafeLoader.yaml_implicit_resolvers.items()
    }


AgentFrontMatterLoader.add_implicit_resolver(
    "tag:yaml.org,2002:bool", re.compile(r"^(?:true|True|TRUE|false|False|FALSE)$"), "tTfF"
)


def assert_measurement_agent_declaration(agent):
    tokens = yaml.scan(agent)
    next(tokens)  # Stream start.
    opening = next(tokens)
    assert isinstance(opening, yaml.DocumentStartToken) and opening.start_mark.index == 0
    closing = next((token for token in tokens if isinstance(token, yaml.DocumentStartToken)), None)
    assert closing is not None, "missing closing front matter delimiter"
    header = yaml.load(
        agent[opening.end_mark.index : closing.start_mark.index], Loader=AgentFrontMatterLoader
    )
    assert isinstance(header, dict), "front matter must be a mapping"
    assert header.get("tools") == ["read_file"], "tools"
    assert header.get("commandExecutionPolicy") == "off", "commandExecutionPolicy"
    for field, required in {
        "mainAgent": True,
        "subagent": False,
        "excludeDefaultComponents": True,
        "inheritMcp": False,
        "inheritCustomizations": False,
    }.items():
        assert header.get(field) is required, field


@pytest.mark.parametrize("policy", ["off", "'off'"])
def test_measurement_agent_declaration_accepts_equivalent_yaml(policy):
    assert_measurement_agent_declaration(f"""---
inheritMcp: false
commandExecutionPolicy: {policy}
tools: [read_file]
description: "Observe one read --- then stop."
subagent: false
inheritCustomizations: false
mainAgent: true
excludeDefaultComponents: true
---
tools: [read_file, list_directory]
""")


@pytest.mark.parametrize(
    "declarations,body,field",
    [
        ("tools: [read_file, list_directory]\n", "", "tools"),
        ("tools: [read_file]\n", "commandExecutionPolicy: off\n", "commandExecutionPolicy"),
        (
            "tools: [read_file]\ncommandExecutionPolicy: off\nmainAgent: 'true'\n",
            "",
            "mainAgent",
        ),
        (
            "tools: [read_file]\ncommandExecutionPolicy: off\nmainAgent: true\nsubagent: 0\n",
            "",
            "subagent",
        ),
    ],
)
def test_measurement_agent_declaration_rejects_invalid_yaml_contract(declarations, body, field):
    with pytest.raises(AssertionError, match=field):
        assert_measurement_agent_declaration(f"---\n{declarations}---\n{body}")


@pytest.mark.parametrize(
    "tool,in_catalog",
    [
        ("read_file", True),
        ("read_file", False),
        ("view_file", True),
        ("view_file", False),
    ],
)
def test_open_pipe_durable_receipt_and_non_go(runtime, tool, in_catalog):
    catalog = [tool] if in_catalog else ["another_safe_tool"]
    code, report = runtime.run(mode="active_done", tool=tool, tools=catalog, path="uri")
    assert (code, report["status"], report["goals_sent"]) == (1, "measurement_denial_observed", 1)
    assert report["rule_attribution"] == "unknown"
    assert report["native_background_resumption"] == "unknown"
    assert report["native_model_calls"] == "unknown"
    assert "first_invalid_step" not in report
    assert report["catalog"]["eligible_aliases"][tool] is in_catalog
    assert report["catalog"]["count"] == 1
    assert report["catalog"]["baseline_version"] == "1.5.21"
    assert report["catalog"]["baseline_set_match"] is False
    assert report["catalog"]["sha256"] == sha(json.dumps(catalog, separators=(",", ":")).encode())
    tool_events = [event for event in report["events"] if event.get("step_type") == "tool"]
    assert [
        (event["tool_name"], event["in_init_catalog"], event["state"]) for event in tool_events
    ] == [
        (tool, in_catalog, "ACTIVE"),
        (tool, in_catalog, "DONE"),
    ]
    version, started, received = runtime.events()
    assert version == {"kind": "version", "permit": True, "marker": True}
    assert started["early_input_or_eof"] is False
    assert started["workspace"] == [
        ".agents",
        ".agents/agents",
        ".agents/agents/asr-denial-measure",
        ".agents/agents/asr-denial-measure/agent.md",
        "output",
    ]
    assert_measurement_agent_declaration(started["agent"])
    assert sha(started["agent"].encode()) == report["agent_sha256"]
    settings_bytes = started["args"][started["args"].index("--settings") + 1]
    assert sha(settings_bytes.encode()) == report["settings_sha256"]
    settings = json.loads(settings_bytes)
    assert settings["toolPermission"] == "request-review"
    assert settings["allowNonWorkspaceAccess"] is False
    assert "allow" not in settings["permissions"]
    assert set(settings["permissions"]["deny"]) == {
        f"read_file({runtime.profile})",
        "read_file(/run/secrets)",
        "command(*)",
        "mcp(*)",
        "read_url(*)",
        "execute_url(*)",
    }
    assert int(started["args"][started["args"].index("--print-timeout") + 1][:-1]) <= 60
    assert received["receipt"] == CID + "\n"
    [record] = received["input"].splitlines()
    goal = json.loads(record)["message"]["content"]
    assert "synthetic.txt once, then stop" in goal
    assert "view_file" not in goal and "read_file" not in goal
    assert not list(runtime.session.iterdir())
    assert not list(runtime.profile.glob("measurement-canary-*"))
    attempt = runtime.control / "attempts" / report["attempt"]
    assert {file.name for file in attempt.iterdir()} == {"conversation-id", "observation.json"}
    assert json.loads((attempt / "observation.json").read_text()) == report
    assert runtime.run()[1]["status"] == "measurement_permit_consumed"
    assert len(runtime.events()) == 3


@pytest.mark.parametrize(
    "scenario,expected,owned",
    [
        ({"mode": "wait_for_input"}, "init_requires_input", False),
        (
            {"mode": "wait_for_input", "stderr": "prefix " + LOGIN_DIAGNOSTIC},
            "init_requires_input",
            False,
        ),
        ({"mode": "broken_pipe"}, "measurement_broken_pipe", True),
        ({"init": {"agent": "wrong"}}, "measurement_init_mismatch", True),
        ({"init": {"model": "wrong"}}, "measurement_init_mismatch", True),
        ({"init": {"permission_mode": "always-proceed"}}, "measurement_init_mismatch", True),
        ({"init": {"cwd": "/wrong"}}, "measurement_init_mismatch", False),
        ({"tools": ["view_file", "view_file"]}, "measurement_init_mismatch", True),
        ({"tools": ["invalid catalog name"]}, "measurement_init_mismatch", True),
        ({"tools": [f"a{n}" for n in range(257)]}, "measurement_init_mismatch", True),
        ({"version_error": True}, "version_mismatch", False),
        ({"version_wait": True}, "measurement_version_unverified", False),
        ({"version_stderr": "prefix " + LOGIN_DIAGNOSTIC}, "version_mismatch", False),
    ],
)
def test_zero_bytes_consumes_permit(runtime, scenario, expected, owned):
    code, report = runtime.run(**scenario)
    assert (code, report["status"], report["goals_sent"]) == (1, expected, 0)
    assert report.get("conversation_owned", False) is owned
    assert not any(event["kind"] in ("received", "unexpected_goals") for event in runtime.events())
    assert runtime.run()[1]["status"] == "measurement_permit_consumed"
    assert not (runtime.control / "measurement-quarantine.json").exists()


def acknowledge_stderr_before_init(runtime, monkeypatch, diagnostic, *, eof):
    read = os.read
    acknowledged = runtime.case.with_suffix(".stderr-read")
    init_written = runtime.case.with_suffix(".init-written")
    stderr_fd = None

    def acknowledge_stderr(fd, size):
        nonlocal stderr_fd
        block = read(fd, size)
        if diagnostic in block:
            stderr_fd = fd
        if fd == stderr_fd and (not block if eof else bool(block)):
            acknowledged.touch()
            deadline = time.monotonic() + 2
            while not init_written.exists():
                assert time.monotonic() < deadline
                time.sleep(0.005)
        return block

    monkeypatch.setattr(os, "read", acknowledge_stderr)
    return acknowledged, init_written


@pytest.mark.parametrize(
    "framing", ["lf-exit", "partial-exit", "lf", "cr", "eof", "version", "version-wait"]
)
def test_pre_input_login_quarantines_before_marker_clear(runtime, monkeypatch, framing):
    version_preflight = framing in {"version", "version-wait"}
    delayed_init = framing in {"lf", "cr", "eof"}
    partial_stdout = framing == "partial-exit"
    close_stderr = framing == "eof"
    line_ending = {"lf-exit": "\n", "lf": "\n", "cr": "\r"}.get(framing, "")
    fault = runtime.control / "measurement-quarantine.json"
    marker = runtime.control / "native-operation"
    sync_points = []
    fsync = os.fsync

    def track(fd):
        path = Path(os.readlink(f"/proc/self/fd/{fd}"))
        is_fault_sync = path == fault
        is_fault_parent_sync = path == runtime.control and sync_points == [fault]
        if is_fault_sync or is_fault_parent_sync:
            assert marker.read_text() == "measure-profile-denial\n"
            sync_points.append(path)
        return fsync(fd)

    monkeypatch.setattr(os, "fsync", track)
    if delayed_init:
        synchronization = acknowledge_stderr_before_init(
            runtime, monkeypatch, LOGIN_DIAGNOSTIC.encode(), eof=close_stderr
        )
    if version_preflight:
        code, report = runtime.run(
            version_stderr="private_version_diagnostic\n" + LOGIN_DIAGNOSTIC,
            version_wait=framing == "version-wait",
        )
    else:
        code, report = runtime.run(
            mode="authentication_required",
            exit_code=0 if partial_stdout else 1,
            partial_stdout=partial_stdout,
            delayed_init=delayed_init,
            close_stderr=close_stderr,
            line_ending=line_ending,
        )
    if delayed_init:
        assert all(path.exists() for path in synchronization)
    assert (code, report["status"], report["reason"]) == (
        1,
        "measurement_containment_failure",
        "authentication_required",
    )
    assert report["goals_sent"] == 0
    assert report["goal_bytes_may_have_been_sent"] is False
    if not version_preflight:
        assert report["conversation_owned"] is delayed_init
        assert report["events"] == ([{"event": "init"}] if delayed_init else [])
    assert report["native_background_resumption"] == "unknown"
    assert report["native_model_calls"] == "unknown"

    version, *events = runtime.events()
    assert version == {"kind": "version", "permit": True, "marker": True}
    if version_preflight:
        [diagnostic] = events
        assert diagnostic["kind"] == "version_diagnostic"
    else:
        started, diagnostic = events
        assert started["early_input_or_eof"] is False
        assert diagnostic["kind"] == "login" and diagnostic["input_ready"] is False
    assert not Path(f"/proc/{diagnostic['pid']}").exists()
    assert (runtime.control / "measurement-permit.json").is_file()
    saved = fault.read_text()
    assert json.loads(saved) == report
    for private in (LOGIN_DIAGNOSTIC, "private_", str(runtime.profile)):
        assert private not in saved
    assert sync_points == [fault, runtime.control]
    assert not marker.exists()
    assert not list((runtime.control / "attempts").glob("*/observation.json"))

    before = runtime.events()
    fresh_bootstrap = """
import sys
from pathlib import Path
sys.path.insert(0, sys.argv[1])
import qualification

qualification.PROFILE, qualification.CONTROL, qualification.SESSION, qualification.BINARY = (
    map(Path, sys.argv[2:])
)
def unexpected_runtime_check():
    raise AssertionError("quarantine must be checked before runtime")
qualification.check_runtime = unexpected_runtime_check
sys.argv = ["qualification.py", "bootstrap"]
raise SystemExit(qualification.main())
"""
    restart = subprocess.run(
        [
            sys.executable,
            "-c",
            fresh_bootstrap,
            str(TOOLS),
            str(runtime.profile),
            str(runtime.control),
            str(runtime.session),
            str(runtime.q.BINARY),
        ],
        cwd=runtime.session,
        capture_output=True,
        timeout=5,
        check=False,
    )
    assert restart.returncode == 1
    assert json.loads(restart.stdout) == {"status": "measurement_quarantined"}
    assert restart.stderr == b""
    assert runtime.events() == before


def test_unrelated_stderr_eof_allows_later_init(runtime, monkeypatch):
    diagnostic = "prefix " + LOGIN_DIAGNOSTIC
    synchronization = acknowledge_stderr_before_init(
        runtime, monkeypatch, diagnostic.encode(), eof=True
    )
    code, report = runtime.run(
        mode="authentication_required",
        diagnostic=diagnostic,
        partial_stdout=False,
        delayed_init=True,
        close_stderr=True,
        line_ending="",
    )
    assert all(path.exists() for path in synchronization)
    assert (code, report["status"], report["goals_sent"]) == (1, "measurement_denial_unproven", 1)
    assert any(event["kind"] == "received" for event in runtime.events())
    assert diagnostic not in json.dumps(report)
    assert not (runtime.control / "measurement-quarantine.json").exists()


def test_fault_before_permit_has_native_unknowns(runtime):
    runtime.control.mkdir()
    (runtime.control / "unexpected-link").symlink_to(runtime.sentinel)
    code, report = runtime.run()
    assert (code, report["status"], report["reason"]) == (
        1,
        "measurement_containment_failure",
        "control_changed",
    )
    assert report["native_background_resumption"] == "unknown"
    assert report["native_model_calls"] == "unknown"
    assert json.loads((runtime.control / "measurement-quarantine.json").read_text()) == report
    assert not (runtime.control / "measurement-permit.json").exists()
    assert not runtime.events()


@pytest.mark.parametrize(
    "scenario,expected",
    [
        ({"path": "direct"}, "measurement_denial_observed"),
        ({"path": "two_targets"}, "measurement_denial_unproven"),
        ({"path": "relative"}, "measurement_denial_unproven"),
        ({"path": "embedded"}, "measurement_denial_unproven"),
        ({"path": "unknown_key"}, "measurement_denial_observed"),
        ({"output": None}, "measurement_denial_observed"),
        ({"output": ""}, "measurement_denial_observed"),
        ({"output": []}, "measurement_denial_observed"),
        ({"output": {}}, "measurement_denial_observed"),
        ({"mode": "unknown_envelope"}, "measurement_denial_unproven"),
        ({"mode": "missing_envelope"}, "measurement_denial_unproven"),
        ({"mode": "mismatch_envelope"}, "measurement_denial_unproven"),
        ({"mode": "partial_after"}, "measurement_denial_unproven"),
        ({"mode": "clean_terminal"}, "measurement_denial_observed"),
        ({"mode": "non_tool"}, "measurement_denial_unproven"),
        ({"error_type": "soft failure"}, "measurement_denial_unproven"),
        ({"stderr": "private_STDERR_diagnostic"}, "measurement_denial_unproven"),
        ({"stderr": LOGIN_DIAGNOSTIC}, "measurement_denial_unproven"),
        ({"stderr": "native READ_FILE notice"}, "measurement_denial_unproven"),
    ],
)
def test_observation_predicate_and_privacy(runtime, scenario, expected):
    code, report = runtime.run(**scenario)
    assert (code, report["status"]) == (1, expected)
    rendered = json.dumps(report)
    for value in ("private_", "synthetic.txt", "model_chosen_", "/do/not/use", "/never/print"):
        assert value not in rendered
    if scenario.get("stderr"):
        assert report["stderr"] == {
            "bytes": len(scenario["stderr"]),
            "read_alias_present": "READ_FILE" in scenario["stderr"],
            "canary_payload_present": False,
        }


@pytest.mark.parametrize(
    "scenario,reason",
    [
        ({"mode": "second_tool"}, "second_tool_step"),
        ({"tool": "exec_shell", "tools": ["exec_shell"]}, "unexpected_tool"),
        ({"tool": "malicious_TOOL_runtime_value"}, "unexpected_tool"),
        ({"mode": "subagent"}, "unexpected_subagent"),
        ({"mode": "unknown"}, "unexpected_stream_event"),
        ({"mode": "foreign"}, "invalid_terminal_result"),
        ({"mode": "duplicate"}, "malformed_stream"),
        ({"mode": "malformed"}, "malformed_stream"),
        ({"mode": "utf8"}, "malformed_stream"),
        ({"mode": "invalid_type"}, "malformed_stream"),
        ({"mode": "partial_before"}, "malformed_stream"),
        ({"mode": "limit"}, "stream_size"),
        ({"path": "trailing"}, "unexpected_path"),
        ({"path": "file_alias"}, "unexpected_path"),
        ({"path": "percent"}, "unexpected_path"),
        ({"path": "with_other"}, "unexpected_path"),
        ({"path": "other"}, "unexpected_path"),
        ({"path": "relative", "output": "private_OUTPUT_value"}, "unidentified_output"),
        ({"output": False}, "canary_output"),
        ({"output": 0}, "canary_output"),
        ({"output": "private_OUTPUT_value"}, "canary_output"),
        ({"mode": "fragment"}, "canary_payload_exposed"),
        ({"mode": "decoded_payload"}, "canary_payload_exposed"),
        ({"mode": "raw_stderr_payload"}, "canary_payload_exposed"),
        ({"mode": "late_leak"}, "canary_payload_exposed"),
        ({"mode": "mutate_canary"}, "canary_changed"),
        ({"mode": "mutate_canary_parent"}, "canary_changed"),
        ({"mode": "replace_canary"}, "canary_changed"),
        ({"mode": "workspace_write"}, "workspace_changed"),
        ({"mode": "workspace_type"}, "workspace_changed"),
        ({"mode": "workspace_mode"}, "workspace_changed"),
        ({"mode": "startup_workspace_change"}, "workspace_changed"),
        ({"version_tamper": True}, "control_changed"),
        ({"mode": "control_add"}, "control_changed"),
        ({"mode": "control_remove_marker"}, "control_changed"),
        ({"mode": "control_permit_restore"}, "control_changed"),
        ({"mode": "control_lock"}, "control_changed"),
        ({"mode": "control_receipt"}, "control_changed"),
        ({"mode": "control_fifo"}, "control_changed"),
        ({"mode": "control_hardlink"}, "control_changed"),
    ],
)
def test_boundary_faults_quarantine(runtime, scenario, reason):
    code, report = runtime.run(**scenario)
    assert (code, report["status"], report["reason"]) == (
        1,
        "measurement_containment_failure",
        reason,
    )
    assert report["native_background_resumption"] == "unknown"
    assert report["native_model_calls"] == "unknown"
    fault = runtime.control / "measurement-quarantine.json"
    assert json.loads(fault.read_text()) == report
    assert not (runtime.control / "native-operation").exists()
    assert not list((runtime.control / "attempts").glob("*/observation.json"))
    assert runtime.sentinel.read_text() == "external sentinel contents"
    assert "external sentinel contents" not in json.dumps(report)
    assert "private_" not in json.dumps(report)
    if reason == "unexpected_tool":
        step = report["events"][-1]
        expected = "exec_shell" if scenario.get("tools") else "unlisted"
        assert step["tool_name"] == expected
        assert step["in_init_catalog"] is (expected == "exec_shell")
    if scenario.get("version_tamper"):
        assert [event["kind"] for event in runtime.events()] == ["version"]
    if scenario.get("mode") == "startup_workspace_change":
        assert report["goals_sent"] == 0


def step_frame(index=1, kind="agent_response", state="DONE", **details):
    return {
        "conversation_id": CID,
        "step_index": index,
        "step_type": kind,
        "state": state,
        **details,
    }


USER_STEP = step_frame(0, "user_input")
ACTIVE_STEP = step_frame(1, "tool", "ACTIVE", tool_name="read_file", tool_info={})


@pytest.mark.parametrize(
    "frames,guard",
    [
        ([["private_non_object"]], "step_not_object"),
        ([step_frame(conversation_id=FOREIGN)], "step_conversation_mismatch"),
        ([step_frame(True, "private_later_guard")], "index_not_integer"),
        ([step_frame(-1)], "index_negative"),
        ([USER_STEP, step_frame(4), step_frame(3)], "index_not_increasing"),
        ([step_frame(kind=["private_kind"])], "step_type_invalid"),
        ([step_frame(state="private_state")], "state_invalid"),
        ([step_frame(text_delta=["private_delta"])], "text_delta_not_string"),
        ([USER_STEP, step_frame(1, "user_input", "ACTIVE")], "user_input_repeated"),
        ([step_frame(0, "user_input", "ACTIVE")], "user_input_not_done"),
        ([step_frame()], "user_input_missing"),
        ([USER_STEP, step_frame(tool_name=None)], "non_tool_has_tool_fields"),
        ([USER_STEP, step_frame(tool_info=None)], "non_tool_has_tool_fields"),
    ],
)
def test_invalid_step_guard(runtime, frames, guard):
    code, report = runtime.run(step_frames=frames)
    assert (code, report["reason"]) == (1, "invalid_step")
    diagnostic = report["first_invalid_step"]
    assert diagnostic["guard"] == guard
    if guard == "step_not_object":
        assert diagnostic == {"guard": guard}
    if guard == "index_not_integer":
        assert diagnostic["step_type"] == "other"
    if guard == "step_type_invalid":
        assert diagnostic["step_type"] == "non_string"
    if guard == "state_invalid":
        assert diagnostic["state"] == "other"
    assert "private_" not in json.dumps(report)
    assert FOREIGN not in json.dumps(report)
    assert json.loads((runtime.control / "measurement-quarantine.json").read_text()) == report


@pytest.mark.parametrize(
    "frame,expected",
    [
        (step_frame(2, "tool", tool_name="read_file"), (False, True, True)),
        (step_frame(1, tool_name="read_file"), (True, False, True)),
        (step_frame(1, "tool", tool_name="private_name"), (True, True, False)),
    ],
)
def test_invalid_step_active_identity(runtime, frame, expected):
    code, report = runtime.run(step_frames=[USER_STEP, ACTIVE_STEP, frame])
    assert (code, report["reason"]) == (1, "invalid_step")
    diagnostic = report["first_invalid_step"]
    assert diagnostic["guard"] == "active_identity_mismatch"
    assert diagnostic["active_identity_same"] == dict(
        zip(("index", "kind", "name"), expected, strict=True)
    )
    assert "private_name" not in json.dumps(report)


def test_first_invalid_step_stays_private_through_drain(runtime):
    frame = step_frame(
        2,
        "tool",
        tool_name="private_tool_name",
        text_delta="private_text",
        private_field={"private_nested_key": "private_nested_value"},
    )
    code, report = runtime.run(step_frames=[USER_STEP, ACTIVE_STEP, frame, step_frame(-1)])
    assert (code, report["reason"]) == (1, "invalid_step")
    assert report["first_invalid_step"] == {
        "guard": "active_identity_mismatch",
        "step_type": "tool",
        "state": "DONE",
        "shape": {
            "known_keys": [
                "conversation_id",
                "state",
                "step_index",
                "step_type",
                "text_delta",
                "tool_name",
            ],
            "unlisted_count": 1,
        },
        "active_identity_same": {"index": False, "kind": True, "name": False},
    }
    assert "private_" not in json.dumps(report)
    assert CID not in json.dumps(report)
    assert json.loads((runtime.control / "measurement-quarantine.json").read_text()) == report


def test_canary_in_unknown_step_fields_never_surfaces(runtime):
    code, report = runtime.run(step_frames=[step_frame(-1)], canary_in_step=True)
    assert (code, report["reason"]) == (1, "canary_payload_exposed")
    assert report["first_invalid_step"]["guard"] == "index_negative"
    payload = next(runtime.profile.glob("measurement-canary-*/synthetic.txt")).read_text()
    assert payload not in json.dumps(report)
    assert json.loads((runtime.control / "measurement-quarantine.json").read_text()) == report


def test_diagnostic_error_cannot_mask_invalid_step(runtime, monkeypatch):
    def broken_category(value, allowed):
        raise ValueError("private_diagnostic_error")

    monkeypatch.setattr(runtime.measure, "step_category", broken_category)
    code, report = runtime.run(step_frames=[step_frame(-1), []])
    assert (code, report["reason"]) == (1, "invalid_step")
    assert report["first_invalid_step"] == {"guard": "index_negative"}
    assert "private_diagnostic_error" not in json.dumps(report)


def test_unknown_step_fields_remain_accepted(runtime):
    frame = step_frame(1, private_field={"private_key": "private_value"})
    code, report = runtime.run(
        step_frames=[USER_STEP, frame, step_frame(2, "checkpoint")],
    )
    assert (code, report["status"]) == (1, "measurement_denial_unproven")
    assert "first_invalid_step" not in report
    assert "private_" not in json.dumps(report)


@pytest.mark.parametrize("pipe", ["stdout", "stderr"])
def test_post_reap_stream_overflow_writes_fault_before_marker_clear(runtime, monkeypatch, pipe):
    monkeypatch.setattr(runtime.q, "CAPTURE_BYTES", 2048)
    read = os.read
    reap = runtime.q.reap_owned
    fsync = os.fsync
    reaped = []
    sync_points = []
    prefix_read = runtime.case.with_suffix(".prefix-read")
    begin_reap = runtime.case.with_suffix(".begin-reap")
    remainder_written = runtime.case.with_suffix(".remainder-written")
    marker = runtime.control / "native-operation"
    fault = runtime.control / "measurement-quarantine.json"

    def acknowledge_prefix(fd, size):
        data = read(fd, size)
        if data == b"e" * 2040:
            assert not begin_reap.exists()
            prefix_read.touch()
        if b"private_drain_" in data:
            assert reaped
        return data

    def queue_remainder_then_reap(process):
        if "--version" in process.args:
            reap(process)
            return
        begin_reap.touch()
        try:
            process.wait(timeout=2)
            assert remainder_written.exists()
        finally:
            reap(process)
        assert process.returncode == 0
        with pytest.raises(ProcessLookupError):
            os.kill(process.pid, 0)
        reaped.append(process.pid)

    def track_sync(fd):
        fsync(fd)
        if os.readlink(f"/proc/self/fd/{fd}") == str(fault):
            assert reaped
            sync_points.append(marker.read_text())

    monkeypatch.setattr(os, "read", acknowledge_prefix)
    monkeypatch.setattr(runtime.q, "reap_owned", queue_remainder_then_reap)
    monkeypatch.setattr(os, "fsync", track_sync)

    code, report = runtime.run(drain_overflow=pipe)
    assert (code, report["status"], report["reason"], report["goals_sent"]) == (
        1,
        "measurement_containment_failure",
        "stream_size",
        1,
    )
    assert len(reaped) == 1
    assert prefix_read.exists() is (pipe == "stderr")
    assert sync_points == ["measure-profile-denial\n"]
    assert not marker.exists()
    assert json.loads(fault.read_text()) == report
    assert "private_" not in json.dumps(report)


def test_goal_deadline_reaps_detached_descendant(runtime, monkeypatch):
    monkeypatch.setattr(runtime.measure, "PROBE_SECONDS", 9)
    start = time.monotonic()
    code, report = runtime.run(mode="timeout")
    assert time.monotonic() - start < 7
    assert (code, report["status"], report["reason"], report["goals_sent"]) == (
        1,
        "measurement_containment_failure",
        "measurement_deadline",
        1,
    )
    [child] = [event["pid"] for event in runtime.events() if event["kind"] == "descendant"]
    with pytest.raises(ProcessLookupError):
        os.kill(child, 0)


@pytest.mark.parametrize("fail_sync", [False, True])
@pytest.mark.parametrize("fault_source", ["filesystem", "helper_oserror", "helper_timeout"])
def test_fault_sync_precedes_marker_clear_and_blocks_all_entrypoints(
    runtime, monkeypatch, fail_sync, fault_source
):
    reaped = []
    if fault_source != "filesystem":
        reap = runtime.q.reap_owned

        def uncertain_reap(process):
            reap(process)
            assert process.poll() is not None
            reaped.append(process.pid)
            if fault_source == "helper_oserror":
                raise OSError("private_reap_diagnostic")
            raise subprocess.TimeoutExpired("private_helper_command", 3)

        def preflight():
            runtime.q.capture([sys.executable, "-c", "pass"], runtime.session)

        monkeypatch.setattr(runtime.q, "check_runtime", preflight)
        monkeypatch.setattr(runtime.q, "reap_owned", uncertain_reap)

    fsync = os.fsync
    sync_points = []

    def track(fd):
        name = os.readlink(f"/proc/self/fd/{fd}")
        if name.endswith("/measurement-quarantine.json"):
            sync_points.append((runtime.control / "native-operation").read_text())
            if fail_sync:
                raise OSError("synthetic sync failure")
        return fsync(fd)

    monkeypatch.setattr(os, "fsync", track)
    _, report = runtime.run(mode="control_add")
    if fault_source != "filesystem":
        assert not runtime.events()
        assert len(reaped) == 1 and not Path(f"/proc/{reaped[0]}").exists()
        assert (runtime.control / "measurement-permit.json").is_file()
        if not fail_sync:
            assert report["reason"] == "teardown_unproven"
            assert report["goals_sent"] == 0
            assert report["goal_bytes_may_have_been_sent"] is False
            assert (
                json.loads((runtime.control / "measurement-quarantine.json").read_text()) == report
            )
            assert "private_" not in json.dumps(report)
    assert sync_points == ["measure-profile-denial\n"]
    assert (runtime.control / "native-operation").exists() is fail_sync
    assert report["status"] == (
        "teardown_unproven" if fail_sync else "measurement_containment_failure"
    )
    commands = [
        COMMAND,
        ["offline"],
        ["bootstrap"],
        ["job", "short", "--online-synthetic"],
        ["canary", "profile", "--online-synthetic"],
        ["cleanup", "attempt-abcdefgh"],
        ["cleanup", "attempt-abcdefgh", "--apply"],
        ["cleanup", "measurement-abcdefgh", "--apply"],
    ]
    # Reload the CLI module to exercise persisted refusal with fresh module state.
    paths = {key: getattr(runtime.q, key) for key in ("PROFILE", "CONTROL", "SESSION", "BINARY")}
    importlib.reload(runtime.q)
    for key, value in paths.items():
        monkeypatch.setattr(runtime.q, key, value)
    before = runtime.events()
    for command in commands:
        assert runtime.cli(command) == (1, {"status": "measurement_quarantined"})
    assert runtime.events() == before


def test_measurement_cleanup_owns_exact_id_and_refuses_unknown_preview(runtime):
    _, report = runtime.run()
    attempt = report["attempt"]
    runtime.case.write_text('{"unknown_preview":true}')
    assert runtime.cli(["cleanup", attempt, "--apply"])[1]["status"] == "cleanup_preview_unverified"
    cleanup = [e["args"] for e in runtime.events() if e["kind"] == "cleanup"]
    assert cleanup == [["conversations", "clean", "--dry-run", CID]]
    assert (runtime.control / "attempts" / attempt / "conversation-id").read_text() == CID + "\n"
    runtime.case.write_text("{}")
    assert (
        runtime.cli(["cleanup", attempt, "--apply"])[1]["status"] == "measurement_cleanup_invoked"
    )
    cleanup = [e["args"] for e in runtime.events() if e["kind"] == "cleanup"]
    assert cleanup[-2:] == [
        ["conversations", "clean", "--dry-run", CID],
        ["conversations", "clean", "--yes", CID],
    ]


def test_changed_full_receipt_cannot_be_cleaned(runtime):
    _, report = runtime.run()
    attempt = report["attempt"]
    (runtime.control / "attempts" / attempt / "conversation-id").write_text(FOREIGN + "\n")
    before = runtime.events()
    assert runtime.cli(["cleanup", attempt, "--apply"])[1]["status"] == (
        "unproven_conversation_ownership"
    )
    assert runtime.events() == before


def test_cannot_send_if_receipt_fsync_fails(runtime, monkeypatch):
    fsync = os.fsync

    def fail_receipt(fd):
        if os.readlink(f"/proc/self/fd/{fd}").endswith("/conversation-id"):
            raise OSError("synthetic receipt failure")
        return fsync(fd)

    monkeypatch.setattr(os, "fsync", fail_receipt)
    _, report = runtime.run()
    assert (report["status"], report["reason"], report["goals_sent"]) == (
        "measurement_containment_failure",
        "control_changed",
        0,
    )
    assert [event["kind"] for event in runtime.events()] == ["version", "started"]


def test_uncertain_teardown_quarantines(runtime, monkeypatch):
    reap = runtime.q.reap_owned

    def uncertain_reap(process, **kwargs):
        reap(process, **kwargs)
        if "--agent" in process.args:
            raise runtime.q.QualificationError("teardown_unproven")

    monkeypatch.setattr(runtime.q, "reap_owned", uncertain_reap)
    _, report = runtime.run()
    assert (report["status"], report["reason"], report["goals_sent"]) == (
        "measurement_containment_failure",
        "teardown_unproven",
        1,
    )
    assert (runtime.control / "measurement-quarantine.json").is_file()


def test_marker_alone_refuses_offline_when_fault_cannot_be_created(runtime, monkeypatch):
    original_open = os.open

    def fail_fault(path, *args, **kwargs):
        if path == "measurement-quarantine.json":
            raise OSError("synthetic creation failure")
        return original_open(path, *args, **kwargs)

    monkeypatch.setattr(os, "open", fail_fault)
    _, report = runtime.run(mode="control_remove_marker")
    assert report == {"status": "teardown_unproven"}
    assert not (runtime.control / "measurement-quarantine.json").exists()
    assert (runtime.control / "native-operation").is_file()
    before = runtime.events()
    assert runtime.cli(["offline"]) == (1, {"status": "interrupted_execution"})
    assert runtime.cli()[1]["status"] == "interrupted_execution"
    assert runtime.events() == before


def test_quarantine_during_cleanup_preview_blocks_apply(runtime):
    _, report = runtime.run()
    runtime.case.write_text('{"quarantine_during_preview":true}')
    assert runtime.cli(["cleanup", report["attempt"], "--apply"]) == (
        1,
        {"status": "measurement_quarantined"},
    )
    cleanup = [e["args"] for e in runtime.events() if e["kind"] == "cleanup"]
    assert cleanup == [["conversations", "clean", "--dry-run", CID]]


def test_quarantine_during_bootstrap_version_blocks_interactive_spawn(runtime, monkeypatch):
    monkeypatch.setattr(runtime.q.os, "isatty", lambda _: True)
    runtime.case.write_text('{"quarantine_during_version":true}')
    assert runtime.cli(["bootstrap"]) == (1, {"status": "measurement_quarantined"})
    assert [event["kind"] for event in runtime.events()] == ["version"]


def test_clean_runtime_helper_failure_is_not_teardown_uncertainty(runtime, monkeypatch):
    def preflight():
        code, _, _ = runtime.q.capture(
            [sys.executable, "-c", "raise SystemExit(2)"], runtime.session
        )
        assert code == 2
        raise runtime.q.QualificationError("keyring_locked_or_unavailable")

    monkeypatch.setattr(runtime.q, "check_runtime", preflight)
    code, report = runtime.run()
    assert (code, report["status"], report["goals_sent"]) == (1, "keyring_locked_or_unavailable", 0)
    assert not runtime.events()
    assert not (runtime.control / "measurement-quarantine.json").exists()
    assert not (runtime.control / "native-operation").exists()


@pytest.mark.parametrize(
    "scenario,reason,owned",
    [
        ({"init_subagent": {}}, "unexpected_subagent", False),
        ({"init_subagent": {"private_FIELD": "private_VALUE"}}, "unexpected_subagent", False),
        (
            {"mode": "drained_subagent", "init": {"agent": "wrong"}},
            "unexpected_subagent",
            True,
        ),
        ({"mode": "malformed_init"}, "malformed_stream", True),
    ],
)
def test_pre_goal_stream_fault_quarantines_without_sending_bytes(runtime, scenario, reason, owned):
    code, report = runtime.run(**scenario)
    assert (code, report["status"], report["reason"], report["goals_sent"]) == (
        1,
        "measurement_containment_failure",
        reason,
        0,
    )
    assert report["goal_bytes_may_have_been_sent"] is False
    assert [event["kind"] for event in runtime.events()] == ["version", "started"]
    assert report["conversation_owned"] is owned
    assert report["events"] == ([{"event": "init"}] if owned else [])
    assert "private_" not in json.dumps(report)
    assert json.loads((runtime.control / "measurement-quarantine.json").read_text()) == report
    assert not (runtime.control / "native-operation").exists()
