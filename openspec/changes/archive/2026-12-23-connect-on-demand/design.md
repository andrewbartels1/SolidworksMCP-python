## Context

- **`SolidWorksMCPServer.start()`** calls `setup()`, then `adapter.connect()`, then runs the transport. Connecting tries `GetActiveObject("SldWorks.Application")`, and failing that `Dispatch(...)`, which starts SolidWorks.
- **Every tool runs inside `tool_boundary`** (`tools/tool_boundary.py`). It validates the input first, then runs the tool, turning every failure into the standard error payload.
- **`tools/requirements.py`** already says, for every tool, whether it needs SolidWorks `running`, only `installed`, or `nothing`.
- **COM is apartment-bound:** every call must run on the thread that connected, and tools already run on the event-loop thread that `start()` uses.

## Goals / Non-Goals

**Goals:** a user can keep SolidWorks closed until the agent first needs it, without changing anything for users who don't opt in.

**Non-Goals:**
- Disconnecting or closing SolidWorks when idle.
- Attaching to an already-running SolidWorks at startup in `on_demand` mode. Attaching never launches anything, but it would make the mode's behaviour depend on what is running. The first CAD call attaches just as fast.
- Changing the default. That is for a later release, once `on_demand` has been used.

## Decisions

1. **A check in the tool boundary, not FastMCP middleware.**
   - `tools/preflight.py` keeps a list of async checks, and `tool_boundary` awaits `preflight.run(tool_name)` after validating the input and before running the tool.
   - A check that raises fails the call through the boundary's usual path, so the payload and `error_type` are the same as for any other failure.
   - Middleware would sit outside the boundary and need its own error payloads, and its API is one of the things that change between FastMCP 3 and 4 (#314).
2. **The server owns the check.** `start()` adds `self._connect_on_demand` for `on_demand`; `stop()` removes it. Tests that build servers never leave one behind.
3. **The check:**
   - Return when the tool's requirement isn't `running`, or the server is connected.
   - Otherwise, under an `asyncio.Lock`, check again, then `await adapter.connect()` and set `state.is_connected`.
   - A failure raises `ToolOperationError("SolidWorks is not running and couldn't be connected: …")`. The existing rule classifies it as `solidworks_unavailable`.
4. **The setting** follows `tool_mode`: a field with a validator on `SolidWorksMCPConfig`, the env var through the config loader's `SOLIDWORKS_MCP_` prefix, and a `--connect` CLI option.

## Risks / Trade-offs

- **The first CAD call is slow,** taking as long as SolidWorks takes to start, up to the adapter's own retries (about 8 cycles). Clients with short tool timeouts may time out on that one call. The docs say so; the retry then finds SolidWorks up.
- **The startup health check reports not connected** until the first CAD call. That is expected, and the health payload's `connected` says so.
