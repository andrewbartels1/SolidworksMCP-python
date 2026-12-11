## Why

A user asked for the MCP Python SDK 2.0 or later (#314). The study in `design.md`
found two things:

- The move itself is small. On FastMCP 4.2.8 and MCP 2.3.0 the unit suite had 5
  failures, all in tests.
- pip users already have it. The published 2.2.0 sets only lower bounds, so a
  fresh `pip install solidworks-mcp-python` gets FastMCP 4.2.8 and MCP 2.3.0, a set
  the tests never ran on.

The one real blocker was pydantic-ai. Its MCP client needs pydantic-ai 2 to work
on MCP 2, pydantic-ai 2 caps FastMCP below 4.2.6, and a security advisory holds us
on 1.x. Nothing a user runs needs pydantic-ai:

- the server built an agent that nothing called;
- the FastAPI UI backend (`ui/`) was started only by `dev-commands.ps1 dev-ui`;
- the prompt smoke-test harness (`agents/harness.py`, `smoke_test.py`) was a
  developer tool.

So we remove all three and move.

## What Changes

- **Removed:**
  - pydantic-ai;
  - the FastAPI UI backend `src/solidworks_mcp/ui/` and its tests;
  - the `ui` extra;
  - the server's unused agent;
  - `agents/harness.py`, `agents/smoke_test.py` and `agents/schemas.py`;
  - `history_db.replace_plan_checkpoints`, which only the UI called;
  - `dev-ui`, `dev-install-ui` and `scripts/run-ui.ps1`;
  - the doc pages about the removed parts: local LLM, PydanticAI and schemas,
    and agent UI workflows.
- **Moved:** `fastmcp>=4.2.8,<5` and `mcp>=2.3.0,<3`, re-locked.
- **Adapted to FastMCP 4 / MCP 2:**
  - tool annotations use the snake_case fields (the wire format is unchanged);
  - the skill tests read `client.instructions`, and compare served files byte
    for byte;
  - the progress files are regenerated.
- **Released as a beta** (for example 3.0.0b1). Removing modules and extras is a
  breaking change for anyone who imported them.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `release/package-publishing`: the published dependency ranges cover only
  versions the unit suite has passed on.

## Impact

- **Users of the MCP server:** none expected. MCP 2.3 still speaks every earlier
  protocol version (2024-11-05 to 2025-11-25) and adds 2026-07-28. Live checks
  with Claude Desktop and Claude Code are part of the tasks.
- **Developers:** `dev-ui` and the smoke-test CLI are gone. Anyone who imported
  `solidworks_mcp.ui` or `solidworks_mcp.agents.harness` loses them.
- **Dependencies:** pydantic-ai and fastapi leave the lock file. The advisory
  that held pydantic-ai on 1.x no longer applies.
