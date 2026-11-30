"""Focused checks for frontend-only assets added to the server allowlist."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest
from httpx import AsyncClient

from asr_studio.auth import AuthStore

pytestmark = pytest.mark.anyio

WEB_DIR = Path(__file__).parents[1] / "src" / "asr_studio" / "web"
EXPORTED_REDUCE_TYPE = """
const module = await import(new URL(process.argv[1], `file://${process.cwd()}/`));
process.stdout.write(typeof module.reduce);
"""


def _exported_reduce_type(module_path: Path) -> str:
    node = shutil.which("node")
    assert node is not None, "Node.js is required to import frontend modules."
    result = subprocess.run(
        [node, "--input-type=module", "-e", EXPORTED_REDUCE_TYPE, module_path.as_posix()],
        capture_output=True,
        text=True,
        timeout=30,
        check=True,
    )
    return result.stdout


@pytest.mark.parametrize(
    "asset",
    [
        "processing-core.js",
        "processing-preferences-core.js",
        "processing-stage-policy-core.js",
    ],
)
async def test_processing_core_assets_are_served_from_authenticated_asset_allowlist(
    client: AsyncClient, settings, asset: str
):
    source = (WEB_DIR / asset).read_text(encoding="utf-8")
    anonymous = await client.get(f"/assets/{asset}")
    assert anonymous.status_code in {401, 303}
    assert source not in anonymous.text

    state = AuthStore(settings.auth_dir).load()
    session = await client.post(
        "/api/access/session",
        headers={"Origin": settings.public_url},
        json={"token": state.token},
    )
    assert session.status_code == 204

    response = await client.get(f"/assets/{asset}")

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/javascript")
    assert response.text == source
    assert _exported_reduce_type(WEB_DIR / asset) == "function"


async def test_extension_devices_core_is_served_from_the_authenticated_asset_allowlist(
    client: AsyncClient, settings
):
    state = AuthStore(settings.auth_dir).load()
    session = await client.post(
        "/api/access/session",
        headers={"Origin": settings.public_url},
        json={"token": state.token},
    )
    assert session.status_code == 204

    response = await client.get("/assets/extension-devices-core.js")

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/javascript")
    assert "export const initialState" in response.text
    assert "device_token" not in response.text
