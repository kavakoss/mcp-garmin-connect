"""Checks for the Claude Desktop extension: manifest.json, its launcher and icon.

The last tests start the server over stdio. By default they run the launcher from this
checkout with the current Python. Set MCPB_BUNDLE_DIR to an unpacked .mcpb to run the
exact command from its manifest instead, the way CI does on Windows and macOS.
"""

from __future__ import annotations

import asyncio
import json
import os
import struct
import subprocess
import sys
import tomllib
from collections.abc import Awaitable, Callable
from datetime import timedelta
from pathlib import Path
from typing import Any

import pytest
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from mcp_garmin_connect.annotations import TOOL_ANNOTATIONS
from mcp_garmin_connect.prompts import PROMPT_SPECS
from mcp_garmin_connect.tools import TOOL_SPECS

ROOT = Path(__file__).resolve().parent.parent
MANIFEST = json.loads((ROOT / "manifest.json").read_text(encoding="utf-8"))
PYPROJECT = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))


def test_version_and_python_match_pyproject() -> None:
    assert MANIFEST["version"] == PYPROJECT["project"]["version"]
    runtimes = MANIFEST["compatibility"]["runtimes"]
    assert runtimes == {"python": PYPROJECT["project"]["requires-python"]}


def test_tools_match_tool_specs() -> None:
    assert sorted(t["name"] for t in MANIFEST["tools"]) == sorted(s.name for s in TOOL_SPECS)
    assert all(tool["description"] for tool in MANIFEST["tools"])


def test_prompts_match_prompt_specs() -> None:
    # Claude Desktop refuses a prompt whose served text differs from the manifest:
    # https://github.com/modelcontextprotocol/mcpb/issues/301
    assert MANIFEST["prompts"] == [
        {"name": s.name, "description": s.description, "text": s.template} for s in PROMPT_SPECS
    ]


def test_only_the_api_key_is_asked_for_and_it_is_secret() -> None:
    assert list(MANIFEST["user_config"]) == ["garmin_personal_api_key"]
    option = MANIFEST["user_config"]["garmin_personal_api_key"]
    assert (option["type"], option["sensitive"], option["required"]) == ("string", True, True)

    config = MANIFEST["server"]["mcp_config"]
    assert config["env"]["GARMIN_AUTH_MODE"] == "personal"
    assert config["env"]["GARMIN_PERSONAL_API_KEY"] == "${user_config.garmin_personal_api_key}"
    # Command-line arguments are visible to other programs on the computer.
    assert not any("user_config" in arg for arg in config["args"])


def test_files_the_manifest_needs_are_packed() -> None:
    ignore = (ROOT / ".mcpbignore").read_text(encoding="utf-8").splitlines()
    entry_point = MANIFEST["server"]["entry_point"]
    readme = PYPROJECT["project"]["readme"]
    needed = ["manifest.json", "pyproject.toml", "uv.lock", MANIFEST["icon"], entry_point, readme]
    for name in needed:
        assert (ROOT / name).is_file()
        assert f"!/{name}" in ignore


def test_icon_is_a_512px_png_with_transparency() -> None:
    header = (ROOT / MANIFEST["icon"]).read_bytes()[:26]
    assert header[:8] == b"\x89PNG\r\n\x1a\n"
    width, height, _bit_depth, color_type = struct.unpack(">IIBB", header[16:26])
    assert (width, height) == (512, 512)
    assert color_type == 6  # RGBA


def _uv(*args: str) -> str:
    return subprocess.run(["uv", *args], check=True, capture_output=True, text=True).stdout.strip()


def _with_server(home: Path, use: Callable[[ClientSession, Any], Awaitable[None]]) -> None:
    """Start the extension's server in demo mode and pass the connected client to ``use``."""
    config = MANIFEST["server"]["mcp_config"]
    env = {**config["env"], "GARMIN_PERSONAL_API_KEY": "dummy-key", "GARMIN_DEMO": "1"}
    env.update({"HOME": str(home), "USERPROFILE": str(home)})

    bundle = os.environ.get("MCPB_BUNDLE_DIR")
    if bundle:
        command = config["command"]
        args = [arg.replace("${__dirname}", bundle) for arg in config["args"]]
        # uv derives these from the home folder, which is a temporary one here.
        env["UV_CACHE_DIR"] = _uv("cache", "dir")
        env["UV_PYTHON_INSTALL_DIR"] = _uv("python", "dir")
    else:
        command, args = sys.executable, [str(ROOT / MANIFEST["server"]["entry_point"])]

    async def run() -> None:
        server = StdioServerParameters(command=command, args=args, env=env)
        timeout = timedelta(seconds=300 if bundle else 60)
        async with stdio_client(server) as (read, write):
            async with ClientSession(read, write, read_timeout_seconds=timeout) as session:
                await use(session, await session.initialize())

    asyncio.run(run())


def test_server_answers_over_stdio(tmp_path: Path) -> None:
    async def use(session: ClientSession, init: Any) -> None:
        assert "newest-first" in init.instructions

        tools = {tool.name: tool for tool in (await session.list_tools()).tools}
        assert {name: tool.annotations for name, tool in tools.items()} == TOOL_ANNOTATIONS

        for name in ("get_recovery", "get_sleep"):
            result = await session.call_tool(name, {})
            assert not result.isError
            assert "errors" not in result.structuredContent

        for spec in PROMPT_SPECS:
            served = await session.get_prompt(spec.name)
            assert served.messages[0].content.text == spec.template

    _with_server(tmp_path, use)


@pytest.mark.parametrize("folder", ["Downloads", ""])
def test_downloads_do_not_land_in_the_extension_folder(tmp_path: Path, folder: str) -> None:
    expected = tmp_path / folder
    expected.mkdir(exist_ok=True)

    async def use(session: ClientSession, _init: Any) -> None:
        result = await session.call_tool("download_activity_file", {"activity_id": 42})
        saved = Path(result.structuredContent["saved_to"])
        assert saved.is_file()
        assert saved.parent.samefile(expected)

    _with_server(tmp_path, use)
