"""The server sends its instructions and serves the usage skill (specs: agents/*)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from fastmcp import Client

from solidworks_mcp.config import SolidWorksMCPConfig
from solidworks_mcp.server import SolidWorksMCPServer
from solidworks_mcp.skills import SERVER_INSTRUCTIONS, SKILL_DIR

_SKILL = "skill://solidworks-mcp"


def _as_served(path: Path) -> str:
    """The file's text byte for byte: the skill serves it unchanged (CRLF too)."""
    return path.read_bytes().decode("utf-8")


@pytest.mark.asyncio
async def test_a_client_gets_the_instructions_at_connection(
    mock_config: SolidWorksMCPConfig,
) -> None:
    server = SolidWorksMCPServer(mock_config)

    async with Client(server.mcp) as client:
        instructions = client.instructions

    assert instructions == SERVER_INSTRUCTIONS


@pytest.mark.asyncio
async def test_the_skill_is_listed_and_reads_back_the_packaged_text(
    mock_config: SolidWorksMCPConfig,
) -> None:
    server = SolidWorksMCPServer(mock_config)

    async with Client(server.mcp) as client:
        uris = {str(r.uri) for r in await client.list_resources()}
        skill = await client.read_resource(f"{_SKILL}/SKILL.md")
        manifest = await client.read_resource(f"{_SKILL}/_manifest")

    assert {f"{_SKILL}/SKILL.md", f"{_SKILL}/_manifest"} <= uris
    assert skill[0].text == _as_served(SKILL_DIR / "SKILL.md")
    listed = {entry["path"] for entry in json.loads(manifest[0].text)["files"]}
    assert "references/workflows.md" in listed


@pytest.mark.asyncio
async def test_a_reference_file_is_read_through_the_skill_template(
    mock_config: SolidWorksMCPConfig,
) -> None:
    server = SolidWorksMCPServer(mock_config)
    expected = _as_served(SKILL_DIR / "references" / "errors-and-limits.md")

    async with Client(server.mcp) as client:
        content = await client.read_resource(
            f"{_SKILL}/references/errors-and-limits.md"
        )

    assert content[0].text == expected


@pytest.mark.asyncio
async def test_the_instructions_and_list_follow_the_settings(
    mock_config: SolidWorksMCPConfig,
) -> None:
    """With core in search mode, a client sees four tools and is told to search."""
    config = mock_config.model_copy(update={"toolsets": "core", "tool_mode": "search"})
    server = SolidWorksMCPServer(config)
    await server.setup()

    async with Client(server.mcp) as client:
        instructions = client.instructions
        listed = {t.name for t in await client.list_tools()}

    assert "Only these toolsets are on: core." in instructions
    assert "Search mode is on" in instructions
    assert listed == {
        "get_model_info",
        "reset_circuit_breaker",
        "search_tools",
        "call_tool",
    }
    from solidworks_mcp.progress.tool_list_size import listed_tools

    assert server.state.tool_count == len(await listed_tools(("all",), "list"))
