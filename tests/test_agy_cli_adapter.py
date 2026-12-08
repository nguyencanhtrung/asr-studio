"""AgyCliAdapter against a fake `agy` executable."""

from __future__ import annotations

import json
import stat
import subprocess
import sys
import time
from pathlib import Path

import pytest

from asr_studio.antigravity import AgyCliAdapter, AntigravityError, AntigravityProvider

PROVIDER = "google-antigravity"
FAKE_AGY = """#!{python}
import json, os, sys, time
args = sys.argv[1:]
mode = open(os.environ["FAKE_AGY_MODE"]).read().strip()
rec = {{"args": args, "cwd": os.getcwd()}}
open(os.environ["FAKE_AGY_LOG"], "a").write(json.dumps(rec) + "\\n")
usage = {{"input_tokens": 10, "output_tokens": 5, "thinking_tokens": 3, "total_tokens": 18}}
def ok(text):
    print(json.dumps({{"status": "SUCCESS", "response": text, "usage": usage}}))
def err(message, code=1):
    print(json.dumps({{"status": "ERROR", "response": "", "error": message, "usage": {{}}}}))
    sys.exit(code)
if args[:1] == ["models"]:
    if mode == "signin":
        print("Please sign in to view available models. Launch the CLI to sign in.")
        sys.exit(1)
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
elif mode == "auth": err("authentication failed or timed out")
elif mode == "quota": err("Resource quota exhausted")
elif mode == "access": err("model not available for this account")
elif mode == "other": err("boom")
elif mode == "badjson": print("not json")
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
    monkeypatch.setenv("FAKE_AGY_MODE", str(mode))
    monkeypatch.setenv("FAKE_AGY_LOG", str(log))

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
        ("auth", 409, "reconnect_required"),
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


@pytest.mark.parametrize("mode", ["signin", "badmodels"])
def test_login_not_signed_in_fails_with_hint(agy, tmp_path, mode):
    provider = AntigravityProvider(tmp_path / "prov", adapter=agy(mode))
    session = _connect(provider)
    if mode == "signin":
        assert session["status"] == "failed"
        assert session["error"]["code"] == "login_unsupported"
        assert "docker compose exec -it notes-service agy" in session["error"]["message"]
        assert provider.provider_view()["status"] != "connected"
    else:
        assert session["error"]["code"] == "provider_invalid_response"


def test_login_empty_catalog_is_not_connected(agy):
    adapter = agy("emptymodels")
    with pytest.raises(AntigravityError) as info:
        adapter.login(None)  # type: ignore[arg-type]
    assert info.value.code == "login_unsupported"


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
