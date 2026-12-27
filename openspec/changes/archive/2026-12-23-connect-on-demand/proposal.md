## Why

The server connects to SolidWorks as soon as it starts, and connecting starts SolidWorks when it isn't running. An MCP client usually starts its servers when it opens, so SolidWorks launches, and holds a licence, before anyone asks for CAD work. A user asked for it to start only when a command needs it (#313).

## What Changes

- **A new setting**, `connect`, with two values:
  - **`startup`** (the default): today's behaviour, unchanged;
  - **`on_demand`**: the server starts without touching SolidWorks. The first call to a tool that needs SolidWorks running connects first, and so starts SolidWorks if it isn't running.
- **How it is set:** `SOLIDWORKS_MCP_CONNECT=on_demand`, the config file, or `--connect on_demand` on the command line.
- **Tools that don't need SolidWorks running never connect.** These are the VBA writers, the API-help lookups, `list_hole_sizes`, `compare_templates`, `compare_drawing_versions` and `reset_circuit_breaker`, as `tools/requirements.py` lists them.
- **A failed connect** answers that call with `error_type: solidworks_unavailable` and its hint. The next call that needs SolidWorks tries again.
- **Concurrent calls** connect once.

## Capabilities

### New Capabilities
- `server/connect-on-demand`: the `connect` setting and when the server connects.

### Modified Capabilities
(none)

## Impact

- **`config.py`:** the `connect` field and its validator.
- **`server.py`:**
  - `start()` connects only for `startup`, and for `on_demand` registers a check that connects before the first tool that needs SolidWorks;
  - `stop()` removes the check;
  - the `--connect` option.
- **New `tools/preflight.py`:** checks the tool boundary awaits before a tool runs, after its input is validated. `tool_boundary.py` gains that one call.
- **COM threading:** the connect runs inside the tool call, on the event-loop thread. That is the thread `start()` connects on today, so the COM-threading invariant (every call on the connect thread) holds.
- **Docs:** the configuration page, the troubleshooting runbook and the CHANGELOG.
- **Not affected:** the `selftest`, which connects itself, and the live tests, which connect their own adapter.
