"""AgyCliAdapter against a fake `agy` executable."""

from __future__ import annotations

import json
import os
import stat
import subprocess
import sys
import threading
import time
from pathlib import Path

import pytest

from asr_studio import notes_runner
from asr_studio.antigravity import (
    AgyCliAdapter,
    AntigravityError,
    AntigravityProvider,
    LoginInteraction,
)

PROVIDER = "google-antigravity"
FAKE_AGY = """#!{python}
import json, os, sys, time
args = sys.argv[1:]
MODE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "mode")
LOG = MODE[:-4] + "log"
mode = open(MODE).read().strip()
rec = {{"args": args, "cwd": os.getcwd()}}
open(LOG, "a").write(json.dumps(rec) + "\\n")
usage = {{"input_tokens": 10, "output_tokens": 5, "thinking_tokens": 3, "total_tokens": 18}}
def ok(text):
    print(json.dumps({{"status": "SUCCESS", "response": text, "usage": usage}}))
def err(message, code=1):
    print(json.dumps({{"status": "ERROR", "response": "", "error": message, "usage": {{}}}}))
    sys.exit(code)
STATE = MODE[:-4] + "signed"
# Real agy 1.5.24 (#326): `models` writes progress and the sign-in error to stderr only.
SIGN_IN_ERR = ("Fetching available models...\\nError: Please sign in to view available models."
               " Launch the CLI without arguments to sign in.\\n")
if mode.startswith("login"):
    if args[:1] == ["models"]:
        if os.path.exists(STATE):
            if mode == "loginempty":
                sys.exit(0)
            sys.stderr.write("Fetching available models...\\n")
            print("m-low\\tM Low")
            sys.exit(0)
        sys.stderr.write(SIGN_IN_ERR)
        sys.exit(1)
    if args == ["acp", "--login"]:
        open(MODE + ".pid", "w").write(str(os.getpid()))
        open(MODE + ".pgid", "w").write(str(os.getpgid(0)))
        if mode == "loginearly":  # profile signed in elsewhere; exits 0 without a code
            open(STATE, "w").write("1")
            sys.exit(0)
        if mode == "loginearlyout":
            sys.exit(0)
        if mode == "loginexit":
            sys.exit(2)
        if mode == "loginflood":
            while True: sys.stdout.write("x" * 65536); sys.stdout.flush()
        print("Open this link in a browser to log in with Google:")
        url = "https://accounts.google.com/o/oauth2/auth?access_type=offline&code_challenge_method=S256"
        if mode == "loginsplit":
            sys.stdout.write("  " + url[:50]); sys.stdout.flush(); time.sleep(0.5)
            print(url[50:])
        else:
            print("  " + url)
        print("Then paste the authorization code, or the full URL of the page you land on,"
              " and press Enter:")
        sys.stdout.flush()
        if mode == "loginhang":
            time.sleep(60)
        # Verified on real agy 1.5.24: a bogus code exits non-zero. Exit 0 for the right code
        # is inferred from the help text ("then exit"), not observed.
        line = sys.stdin.readline().strip()
        open(MODE + ".code", "w").write(line)
        if line == "good-code":
            if mode != "loginnostate":
                open(STATE, "w").write("1")
            sys.exit(0)
        print("authorization failed")
        sys.exit(1)
    sys.exit(9)
if args[:1] == ["models"]:
    if mode in ("signin", "authout", "stderrauth", "latepauth"):
        sys.stderr.write(SIGN_IN_ERR)
        sys.exit(1)
    if mode == "okwarn":  # rc 0 + catalog + stray sign-in text on stderr
        sys.stderr.write("warning: Please sign in to sync settings\\n")
        print("m-low\\tM Low")
        sys.exit(0)
    if mode == "lateauth":  # long stdout, then the auth error
        sys.stdout.write("x" * 9000)
        sys.stderr.write("Fetching available models...\\n" * 400)
        sys.stderr.write("Error: authentication failed\\n")
        sys.exit(1)
    if mode == "errflood":
        while True: sys.stderr.write("x" * 65536); sys.stderr.flush()
    sys.stderr.write("Fetching available models...\\n")
    if mode == "emptymodels":
        sys.exit(0)
    if mode == "badmodels":
        print("garbage without tabs")
        sys.exit(0)
    print("gemini-4-hydrogen-high\\tGemini 4 Hydrogen (High)\\n\\nbad line\\nm-low\\tM Low")
    sys.exit(0)
if mode == "success": ok("hello")
elif mode == "verify": ok('{{"ok": true}}')
elif mode == "verifybad": ok('{{"ok": false}}')
elif mode in ("auth", "authout"): err("authentication failed or timed out")
# UNVERIFIED (#320): quota/model-access texts below are invented, not captured from real agy.
elif mode == "quota": err("Resource quota exhausted")
elif mode == "access": err("model not available for this account")
elif mode == "other": err("boom")
elif mode == "respauth":
    print(json.dumps({{"status": "ERROR", "response": "quota unauthorized", "error": "boom"}}))
    sys.exit(1)
elif mode == "env": ok(json.dumps(sorted(k for k in os.environ if k.startswith("SECRET"))))
elif mode == "pgid":
    open(MODE + ".pgid", "w").write(str(os.getpgid(0)))
    ok("done")
elif mode == "flood":
    while True: sys.stdout.write("x" * 65536); sys.stdout.flush()
elif mode == "badjson": print("not json")
# Defensive classification guard, NOT observed real agy behaviour (only `models` streams are
# verified, #326): an auth error on stderr for `-p`.
elif mode == "stderrauth":
    sys.stderr.write("Error: authentication failed\\n")
    sys.exit(1)
elif mode == "jsontoken":  # JSON auth error; models stays signed in
    sys.stderr.write("quota usage 10%\\n")
    print(json.dumps({{"status": "ERROR", "response": "", "error": "token expired"}}))
    sys.exit(1)
elif mode == "jsonmodel":
    sys.stderr.write("quota check ok\\n")
    print(json.dumps({{"status": "ERROR", "response": "", "error": "model_not_allowed"}}))
    sys.exit(1)
elif mode == "noisyok":
    sys.stderr.write("quota exceeded, please sign in, unauthorized\\n")
    ok("fine")
elif mode == "latepauth":
    sys.stdout.write("x" * 9000)
    sys.stderr.write("noise\\n" * 2000 + "Error: authentication failed\\n")
    sys.exit(1)
elif mode == "exit3": sys.exit(3)
elif mode == "nostatus": print(json.dumps({{"status": "SUCCESS"}}))
elif mode == "big": sys.stdout.write("x" * (5 * 1024 * 1024))
elif mode == "hang": time.sleep(60)
"""


@pytest.fixture
def agy(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    exe = tmp_path / "agy"
    exe.write_text(FAKE_AGY.format(python=sys.executable))
    exe.chmod(exe.stat().st_mode | stat.S_IXUSR)
    mode, log = tmp_path / "mode", tmp_path / "log"

    def make(m: str, **kwargs) -> AgyCliAdapter:
        mode.write_text(m)
        return AgyCliAdapter(executable=str(exe), **kwargs)

    make.calls = lambda: [json.loads(line) for line in log.read_text().splitlines()]
    return make


def test_generate_success_usage_and_argv(agy, tmp_path):
    adapter = agy("success")
    assert adapter.generate("gemini-4-hydrogen-high", "my prompt") == "hello"
    assert adapter.last_notes_usage == {
        "input_tokens": 10,
        "output_tokens": 5,
        "reasoning_tokens": 3,
    }
    call = agy.calls()[0]
    args = call["args"]
    assert args[:4] == ["-p", "my prompt", "--model", "gemini-4-hydrogen-high"]
    assert args[args.index("--output-format") + 1] == "json"
    assert args[args.index("--print-timeout") + 1] == "890s"
    assert "--disable-slash-commands" in args
    assert "--effort" not in args
    settings = json.loads(args[args.index("--settings") + 1])
    assert settings["toolPermission"] == "request-review"
    assert "command(*)" in settings["permissions"]["deny"]
    assert Path(call["cwd"]).name == "cwd" and not Path(call["cwd"]).exists()


@pytest.mark.parametrize(
    ("mode", "status", "code"),
    [
        ("authout", 409, "reconnect_required"),
        ("auth", 503, "provider_unavailable"),
        # UNVERIFIED fake error text for quota/access; real agy text to be captured in #320.
        ("quota", 429, "provider_quota"),
        ("access", 422, "model_unavailable"),
        ("other", 502, "provider_unavailable"),
        ("badjson", 502, "provider_invalid_response"),
        ("nostatus", 502, "provider_invalid_response"),
        ("exit3", 502, "provider_unavailable"),
        ("big", 502, "provider_invalid_response"),
    ],
)
def test_generate_errors(agy, mode, status, code):
    with pytest.raises(AntigravityError) as info:
        agy(mode).generate("gemini-4-hydrogen-high", "p")
    assert (info.value.status_code, info.value.code) == (status, code)


def test_generate_timeout_kills(agy):
    started = time.monotonic()
    with pytest.raises(AntigravityError) as info:
        agy("hang", notes_timeout=1).generate("gemini-4-hydrogen-high", "p")
    assert info.value.code == "provider_timeout"
    assert time.monotonic() - started < 10


def test_missing_executable(tmp_path):
    with pytest.raises(AntigravityError) as info:
        AgyCliAdapter(executable=str(tmp_path / "none")).generate("m", "p")
    assert info.value.code == "provider_unavailable"


def test_rejects_flag_like_model(agy):
    with pytest.raises(AntigravityError) as info:
        agy("success").generate("--settings", "p")
    assert info.value.code == "model_unavailable"


def test_verify(agy):
    assert agy("verify").verify("gemini-4-hydrogen-high") == {"ok": True}
    with pytest.raises(AntigravityError) as info:
        agy("verifybad").verify("gemini-4-hydrogen-high")
    assert info.value.code == "provider_invalid_response"
    with pytest.raises(AntigravityError) as info:
        agy("success").verify("gemini-4-hydrogen-high")
    assert info.value.code == "provider_invalid_response"


def test_list_models(agy, tmp_path):
    models = agy("models").list_models()
    assert models == [
        {"provider": PROVIDER, "id": "gemini-4-hydrogen-high", "name": "Gemini 4 Hydrogen (High)"},
        {"provider": PROVIDER, "id": "m-low", "name": "M Low"},
    ]
    provider = AntigravityProvider(tmp_path / "prov", adapter=agy("models"))
    assert provider._catalog_model(models[0]) == {
        "id": "gemini-4-hydrogen-high",
        "display_name": "Gemini 4 Hydrogen (High)",
    }


def test_list_models_sign_in_and_garbage(agy):
    with pytest.raises(AntigravityError) as info:
        agy("signin").list_models()
    assert info.value.code == "reconnect_required"
    with pytest.raises(AntigravityError) as info:
        agy("badmodels").list_models()
    assert info.value.code == "provider_invalid_response"


def test_list_models_ignores_stderr_noise(agy):
    # "Fetching available models..." on stderr must not reach the catalog parser.
    assert len(agy("models").list_models()) == 2


def test_stderr_is_size_capped(agy):
    with pytest.raises(AntigravityError) as info:
        agy("errflood", models_timeout=10).list_models()
    assert info.value.code == "provider_invalid_response"


def test_prompt_auth_failure_on_stderr_is_reconnect_required(agy):
    with pytest.raises(AntigravityError) as info:
        agy("stderrauth").generate("gemini-4-hydrogen-high", "p")
    assert info.value.code == "reconnect_required"


def test_list_models_rc0_ignores_sign_in_text_on_stderr(agy):
    assert [m["id"] for m in agy("okwarn").list_models()] == ["m-low"]


def test_list_models_late_stderr_sign_in_after_long_output(agy):
    with pytest.raises(AntigravityError) as info:
        agy("lateauth").list_models()
    assert info.value.code == "reconnect_required"


def test_prompt_late_stderr_auth_after_long_output(agy):
    with pytest.raises(AntigravityError) as info:
        agy("latepauth").generate("gemini-4-hydrogen-high", "p")
    assert info.value.code == "reconnect_required"


def test_prompt_json_error_wins_over_stderr(agy):
    with pytest.raises(AntigravityError) as info:
        agy("jsonmodel").generate("gemini-4-hydrogen-high", "p")
    assert info.value.code == "model_unavailable"


def test_prompt_success_ignores_noisy_stderr(agy):
    assert agy("noisyok").generate("gemini-4-hydrogen-high", "p") == "fine"


def _connect(provider):
    session = provider.start_login()
    for _ in range(100):
        if session["status"] != "pending":
            break
        time.sleep(0.05)
        session = provider.login_session(session["id"])
    return session


def test_login_connects_when_signed_in(agy, tmp_path):
    provider = AntigravityProvider(tmp_path / "prov", adapter=agy("models"))
    session = _connect(provider)
    assert session["status"] == "connected"
    assert provider.provider_view()["status"] == "connected"
    assert provider.disconnect()["status"] == "disconnected"
    assert provider.provider_view()["status"] == "disconnected"


def test_login_bad_catalog_is_an_error(agy, tmp_path):
    session = _connect(AntigravityProvider(tmp_path / "prov", adapter=agy("badmodels")))
    assert session["error"]["code"] == "provider_invalid_response"


def _start(agy, tmp_path, mode):
    adapter = agy(mode)
    provider = AntigravityProvider(tmp_path / "prov", adapter=adapter)
    session = provider.start_login()
    return provider, session


def _wait(provider, session_id, status="pending", tries=200):
    for _ in range(tries):
        session = provider.login_session(session_id)
        if session["status"] != status:
            return session
        time.sleep(0.05)
    return session


def test_login_gui_flow_publishes_url_and_connects(agy, tmp_path):
    provider, session = _start(agy, tmp_path, "login")
    assert session["status"] == "pending"
    assert session["authorization_url"].startswith("https://accounts.google.com/o/oauth2/auth?")
    assert session["authorization_url"].endswith("S256")
    assert session["input_prompt"]
    provider.submit_login_input(session["id"], "good-code")
    assert _wait(provider, session["id"])["status"] == "connected"
    assert (tmp_path / "mode.code").read_text() == "good-code"
    assert provider.provider_view()["status"] == "connected"
    argvs = [call["args"] for call in agy.calls()]
    assert ["acp", "--login"] in argvs and argvs[-1] == ["models"]


def test_login_already_signed_in_skips_acp(agy, tmp_path):
    (tmp_path / "signed").write_text("1")
    provider, _ = _start(agy, tmp_path, "login")
    session = provider.login_session(next(iter(provider._sessions)))
    session = _wait(provider, session["id"])
    assert session["status"] == "connected"
    assert ["acp", "--login"] not in [call["args"] for call in agy.calls()]


def test_login_wrong_code_fails(agy, tmp_path):
    provider, session = _start(agy, tmp_path, "login")
    provider.submit_login_input(session["id"], "bad-code")
    session = _wait(provider, session["id"])
    assert session["status"] == "failed"
    assert session["error"]["code"] == "login_rejected"
    assert provider.provider_view()["status"] != "connected"


def test_login_exit_zero_without_signin_fails(agy, tmp_path):
    provider, session = _start(agy, tmp_path, "loginnostate")
    provider.submit_login_input(session["id"], "good-code")
    session = _wait(provider, session["id"])
    assert (session["status"], session["error"]["code"]) == ("failed", "login_unconfirmed")


def test_login_empty_catalog_after_login_is_unconfirmed(agy, tmp_path):
    provider, session = _start(agy, tmp_path, "loginempty")
    provider.submit_login_input(session["id"], "good-code")
    session = _wait(provider, session["id"])
    assert (session["status"], session["error"]["code"]) == ("failed", "login_unconfirmed")


def test_login_child_exits_before_url(agy, tmp_path):
    provider, session = _start(agy, tmp_path, "loginexit")
    session = _wait(provider, session["id"])
    assert (session["status"], session["error"]["code"]) == ("failed", "provider_unavailable")


def test_login_output_cap(agy, tmp_path):
    provider, session = _start(agy, tmp_path, "loginflood")
    session = _wait(provider, session["id"])
    assert (session["status"], session["error"]["code"]) == ("failed", "provider_invalid_response")
    time.sleep(0.2)
    pid = int((tmp_path / "mode.pid").read_text())
    assert not _alive(pid)


def _alive(pid):
    try:
        os.kill(pid, 0)
        with open(f"/proc/{pid}/stat") as handle:
            return handle.read().rsplit(")", 1)[1].split()[0] != "Z"
    except (OSError, IndexError):
        return False


def test_login_cancel_kills_child(agy, tmp_path):
    adapter = agy("loginhang")
    cancel = threading.Event()
    events: list[dict] = []
    interaction = LoginInteraction(cancel, time.time() + 60, events.append)
    errors: list[AntigravityError] = []

    def run():
        try:
            adapter.login(interaction)
        except AntigravityError as error:
            errors.append(error)

    thread = threading.Thread(target=run)
    thread.start()
    for _ in range(100):
        if events:
            break
        time.sleep(0.05)
    assert events and "authorization_url" in events[0]
    pid = int((tmp_path / "mode.pid").read_text())
    assert _alive(pid)
    cancel.set()
    thread.join(10)
    assert errors[0].code == "login_cancelled"
    assert not _alive(pid)


def test_login_timeout_kills_child(agy, tmp_path):
    adapter = agy("login")
    events: list[dict] = []
    interaction = LoginInteraction(threading.Event(), time.time() + 1, events.append)
    started = time.monotonic()
    with pytest.raises(AntigravityError) as info:
        adapter.login(interaction)
    assert info.value.code == "provider_timeout"
    assert time.monotonic() - started < 10
    assert events
    assert not _alive(int((tmp_path / "mode.pid").read_text()))


def test_login_with_preset_answer(agy, tmp_path):
    adapter = agy("login")
    interaction = LoginInteraction(threading.Event(), time.time() + 30, lambda e: None)
    interaction.answer("good-code")
    adapter.login(interaction)
    assert (tmp_path / "signed").exists()
    assert int((tmp_path / "mode.pgid").read_text()) == os.getpgid(0)


def test_login_rejects_control_characters_before_any_write(agy, tmp_path):
    adapter = agy("login")
    interaction = LoginInteraction(threading.Event(), time.time() + 30, lambda e: None)
    interaction.answer("good-code\x1b")  # the tty would not eat ESC
    with pytest.raises(AntigravityError) as info:
        adapter.login(interaction)
    assert info.value.code == "login_rejected"
    assert not (tmp_path / "mode.code").exists()  # the fake records the line it reads
    assert not _alive(int((tmp_path / "mode.pid").read_text()))


def test_login_publishes_the_full_url_when_output_arrives_in_pieces(agy):
    events: list[dict] = []
    interaction = LoginInteraction(threading.Event(), time.time() + 30, events.append)
    interaction.answer("good-code")
    agy("loginsplit").login(interaction)
    assert events[0]["authorization_url"] == (
        "https://accounts.google.com/o/oauth2/auth?access_type=offline&code_challenge_method=S256"
    )


def test_login_child_exit_zero_before_answer_falls_through_to_recheck(agy, tmp_path):
    interaction = LoginInteraction(threading.Event(), time.time() + 30, lambda e: None)
    agy("loginearly").login(interaction)  # signed in meanwhile: success, no code needed
    (tmp_path / "signed").unlink()
    with pytest.raises(AntigravityError) as info:
        agy("loginearlyout").login(interaction)
    assert info.value.code == "login_unconfirmed"


def test_agy_session_defaults_without_env(tmp_path):
    script = Path(__file__).parents[1] / "scripts" / "agy-session.sh"
    result = subprocess.run(
        ["/bin/sh", str(script), "sh", "-c", 'echo "$XDG_CONFIG_HOME|$DBUS_SESSION_BUS_ADDRESS"'],
        env={
            "PATH": "/usr/bin:/bin",
            "HOME": str(tmp_path),
            "ASR_AGY_KEYRING_SECRET": str(tmp_path / "none"),
        },
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == f"{tmp_path}/.config|unix:path={tmp_path}/run/bus"


def test_error_classified_only_from_error_fields(agy):
    with pytest.raises(AntigravityError) as info:
        agy("respauth").generate("gemini-4-hydrogen-high", "p")
    assert info.value.code == "provider_unavailable"


def test_prompt_limits(agy, tmp_path):
    adapter = agy("success")
    with pytest.raises(AntigravityError) as info:
        adapter.generate("gemini-4-hydrogen-high", "x" * (120 * 1024 + 1))
    assert (info.value.status_code, info.value.code) == (413, "provider_request_too_large")
    with pytest.raises(AntigravityError) as info:
        adapter.generate("gemini-4-hydrogen-high", "a\x00b")
    assert (info.value.status_code, info.value.code) == (400, "invalid_request")
    assert not (tmp_path / "log").exists()


def test_env_allowlist(agy, monkeypatch):
    monkeypatch.setenv("SECRET_TOKEN", "s")
    assert json.loads(agy("env").generate("gemini-4-hydrogen-high", "p")) == []


def test_output_cap_enforced_while_running(agy):
    started = time.monotonic()
    with pytest.raises(AntigravityError) as info:
        agy("flood", notes_timeout=60).generate("gemini-4-hydrogen-high", "p")
    assert info.value.code == "provider_invalid_response"
    assert time.monotonic() - started < 30


def test_agy_stays_in_the_callers_process_group(agy, tmp_path):
    assert agy("pgid").generate("gemini-4-hydrogen-high", "p") == "done"
    assert int((tmp_path / "mode.pgid").read_text()) == os.getpgid(0)


def test_provider_default_and_notes_runner_use_agy(tmp_path, monkeypatch):
    assert isinstance(AntigravityProvider(tmp_path / "p").adapter, AgyCliAdapter)
    seen: list[AntigravityProvider] = []

    class Spy(AntigravityProvider):
        def __init__(self, directory):
            super().__init__(directory)
            seen.append(self)

        def generate_notes_document(self, **_):
            raise AntigravityError(503, "provider_unavailable", "stop")

    task = {
        "notes_provider": "antigravity",
        "notes_prompt_version": notes_runner.PROMPT_VERSION,
        "notes_schema_version": notes_runner.SCHEMA_VERSION,
        "notes_output_language": "en",
        "notes_connection_version": 1,
        "notes_model": "m",
        "notes_reasoning_effort": "high",
    }
    monkeypatch.setattr(notes_runner, "load_notes_task_input", lambda *a, **k: (task, {}))
    monkeypatch.setattr(notes_runner, "AntigravityProvider", Spy)
    monkeypatch.setenv("ASR_PROVIDER_DIR", str(tmp_path / "p"))
    assert notes_runner.run_notes_task(tmp_path, "t", "o") == 1
    assert isinstance(seen[0].adapter, AgyCliAdapter)


def test_login_signed_out_on_stderr_runs_acp_and_publishes_url(agy, tmp_path):
    # #326: real agy prints the sign-in error on stderr with empty stdout.
    provider, session = _start(agy, tmp_path, "login")
    assert session["status"] == "pending"
    assert session["authorization_url"].startswith("https://accounts.google.com/")
    assert ["acp", "--login"] in [call["args"] for call in agy.calls()]
    provider.submit_login_input(session["id"], "good-code")
    assert _wait(provider, session["id"])["status"] == "connected"


def test_prompt_json_auth_error_is_not_reclassified_from_stderr(agy):
    with pytest.raises(AntigravityError) as info:
        agy("jsontoken").generate("gemini-4-hydrogen-high", "p")
    assert info.value.code == "provider_unavailable"
    assert [c["args"] for c in agy.calls()].count(["models"]) == 1
