## Why

A user asked for the MCP Python SDK 2.0 or later (#314). The study in `design.md`
found two things:

- The move itself is small. On FastMCP 4.2.8 and MCP 2.3.0 the unit suite gives
  5 failures out of 5,530, and all five are in the tests, not the server.
- It has already happened to anyone who installs with pip. The published 2.2.0
  sets only lower bounds (`fastmcp>=3.2.2`, `mcp>=1.28.1`), so a fresh
  `pip install solidworks-mcp-python` today gets FastMCP 4.2.8, MCP 2.3.0, and
  pydantic-ai-slim 1.107.5 (pip goes back to that version because 1.107.12 caps
  FastMCP below 4). The test suite has never run on that set. In it, the web UI's
  model loses its MCP tools without any error, because `pydantic_ai.mcp` can't
  import. Installs from `uv.lock` stay on FastMCP 3.4.12 and MCP 1.30.0.

So the real choice is between two things: declare the versions we test, and test
the versions people get.

## What Changes

The study recommends two steps. They are listed here, and nothing is built until
they are approved.

1. **Now, in a patch release:** cap the published ranges at what the suite runs
   on: `fastmcp>=3.2.2,<4` and `mcp>=1.28.1,<2`. pip installs then match
   `uv.lock` again, and the UI keeps its MCP tools. The MCP 1.x line still gets
   security fixes.
2. **Then the move, as its own change:** FastMCP 4 and MCP 2, together with
   pydantic-ai 2 for the UI's MCP client. That waits on two things:
   - a review of the pydantic-ai 2.x line against the advisory that keeps us on
     1.x (CVE-2026-107295);
   - a pydantic-ai 2 release that accepts the FastMCP 4.2.8 the server needs.
     2.80.0 caps it below 4.2.6.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `release/package-publishing`: the published dependency ranges cover only
  versions the unit suite has passed on.

## Impact

- `pyproject.toml` (step 1: two upper bounds; step 2: new floors and the
  pydantic-ai range), `uv.lock`.
- Step 2 only:
  - `ui/services/llm_service.py`: `MCPServerStreamableHTTP` → `MCPToolset`;
  - two skill tests in `tests/solidworks_mcp/test_server_skill.py`;
  - two skill-resource tests that compare text with CRLF line endings;
  - the regenerated progress page.
- MCP clients: none. MCP 2.3 still speaks every earlier protocol version
  (2024-11-05 to 2025-11-25) and adds 2026-07-28.
