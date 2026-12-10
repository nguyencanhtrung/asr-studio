"""Contract tests for check.sh modes + pipeline.yml step order (#339).

Pin the modes, the fail-fast step order, and the single native-extension
command so reverting any of them fails here first.
"""
import pathlib
import re

ROOT = pathlib.Path(__file__).resolve().parent.parent
CHECK = (ROOT / "scripts" / "check.sh").read_text(encoding="utf-8")
PIPELINE = (ROOT / ".github" / "workflows" / "pipeline.yml").read_text(encoding="utf-8")


def test_modes_exist():
    for mode in ["--fast", "--quick", "--integration", "--native-extension"]:
        assert mode in CHECK, mode


def test_unknown_mode_exits_2():
    assert "exit 2" in CHECK


def test_no_arg_runs_quick_then_integration():
    assert re.search(r'""\)\s+run_quick\s+run_integration', CHECK, re.S)


def test_quick_step_before_media_install_in_both_jobs():
    # Each test lane: quick step must precede its media/Chromium installs.
    import re as _re
    for job in ["browser_checks", "extension_checks"]:
        start = PIPELINE.index(f"  {job}:")
        rest = PIPELINE[start:]
        # Section ends at the next top-level (2-space) job key.
        m = _re.search(r"\n  [a-z][a-z0-9-]*:\n", rest[len(job) + 4:])
        section = rest[: len(job) + 4 + (m.start() if m else len(rest))]
        quick = section.index("check.sh --quick")
        media = section.index("Install media tools")
        assert quick < media, job


def test_no_copied_xvfb_commands_remain():
    # The capture command lives only in check.sh now.
    assert PIPELINE.count("xvfb-run") == 0
    assert PIPELINE.count("--native-extension") == 3
    assert CHECK.count("xvfb-run") == 1


def test_repository_checks_use_integration_mode():
    assert "check.sh --integration" in PIPELINE
    # Bare ./scripts/check.sh (old monolith) no longer invoked by CI jobs.
    assert "run: ./scripts/check.sh\n" not in PIPELINE


def test_fast_mode_unchanged_gate():
    fast = CHECK.split("--fast)")[1].split(";;")[0]
    assert "ruff check src tests scripts" in fast
    assert "pytest -q" in fast
