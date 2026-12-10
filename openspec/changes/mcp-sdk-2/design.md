## Context

This is the study for #314. It was run on 2026-12-09 against main at 8131d56c, in
a separate worktree with its own virtualenv. Nothing in the repository was
upgraded.

Current state:

| | Declared in `pyproject.toml` | Locked in `uv.lock` | Fresh `pip install` today |
| --- | --- | --- | --- |
| fastmcp | `>=3.2.2` | 3.4.12 | **4.2.8** |
| mcp | `>=1.28.1` | 1.30.0 | **2.3.0** |
| pydantic-ai-slim | `[openai,anthropic,mcp]>=1.107.4,<2` | 1.107.x | **1.107.5** |

The pip column comes from `uv pip compile pyproject.toml` for Python 3.13 on
Windows. PyPI shows that the published 2.2.0 declares the same ranges. pip picks
pydantic-ai-slim 1.107.5 because 1.107.6 and later declare
`fastmcp-slim[client]>=3.3.0,<4` for the `mcp` extra; 1.107.5 declares no ceiling.

## What breaks on FastMCP 4.2.8 + MCP 2.3.0

Unit suite (`-m "not solidworks_only"`): **5 failed, 5,513 passed, 12 skipped.**
pydantic-ai-slim 2.80.0 + FastMCP 4.2.5 gave the same result. The four skill tests
pass on FastMCP 3.4.13 in the same checkout, so these failures come from the
upgrade and not from the worktree.

| Test | Cause | Fix |
| --- | --- | --- |
| `test_progress_up_to_date[tool-list-size.md]` | Tool schemas serialize slightly differently; one estimate moves 923 → 908 tokens | Regenerate the progress files |
| `test_server_skill::test_a_client_gets_the_instructions_at_connection` | The in-memory `Client` uses the new stateless protocol, so `client.initialize_result` is `None` | Read `client.instructions` and `client.server_info` instead (both are set) |
| `test_server_skill::test_the_instructions_and_list_follow_the_settings` | Same as the row above | Same |
| `test_the_skill_is_listed_and_reads_back_the_packaged_text` | FastMCP 4's `SkillProvider` serves file bytes as they are, so on a CRLF Windows checkout the client sees `\r\n`, while the test's `read_text()` gives `\n` | Compare with line endings normalized, or add `.gitattributes` `eol=lf` for `skills/**`. Wheels are built LF, so users aren't affected |
| `test_a_reference_file_is_read_through_the_skill_template` | Same as the row above | Same |

### A break the tests don't catch

`ui/services/llm_service.py` imports `from pydantic_ai.mcp import
MCPServerStreamableHTTP` inside `try/except ImportError` and falls back to `None`.
Here is what that import does in each combination:

| Combination | Result |
| --- | --- |
| pydantic-ai 1.107.5 + FastMCP 4.2.8 + MCP 2.3.0 (the pip set) | `ImportError: Please install the mcp package…`, so the UI's model runs **without its MCP tools**, and there is no visible error |
| pydantic-ai 2.80.0 | The name is removed: "use `MCPToolset`, which picks the transport from its arguments; its timeout and retry defaults differ" |

This is the one thing in the study that users can already hit today.

### What still works on FastMCP 4

I imported each of these and exercised it in the study venv:

- `FastMCP(...)`, `run_stdio_async(show_banner, log_level, stateless)`,
  `mcp.run(transport="http", host, port)` and `add_provider`;
- `SkillProvider`, `BM25SearchTransform`, `FunctionTool`, `parse_docstring` and
  `mcp.types.ToolAnnotations`;
- tool calls still return `structured_content` as a dict.

Annotations are now shown in snake_case (`read_only_hint`), but the model still
builds from what we pass. Our code never uses the things FastMCP 4 removes:

- server-initiated sampling and roots (removed);
- tasks (moved to `fastmcp-tasks`);
- `fastmcp.__version__` (removed);
- `Client("path.py")` with a string (deprecated).

Nor does it use the parts of the MCP SDK 2 that changed:

- the `FastMCP` → `MCPServer` rename, which matters only to `mcp.server.fastmcp` users;
- the `McpError` → `MCPError` rename;
- reading settings from env and `.env`, which the SDK no longer does. Our config
  reads its own `SOLIDWORKS_MCP_*`.

### pydantic-ai 2 against our code

| Name we use | On 2.80.0 |
| --- | --- |
| `Agent(model, system_prompt=..., output_type=[Model, RecoverableFailure])` | Works; `RecoverableFailure` is our own model in `agents/schemas.py` |
| `result.data` | Gone; `result.output` works. `agents/harness.py` and `ui/local_llm.py` already fall back to `.output` |
| `OpenAIChatModel`, `OpenAIProvider`, `GitHubProvider` | Work |
| `pydantic_ai.mcp.MCPServerStreamableHTTP` | Removed; use `pydantic_ai.mcp.MCPToolset` |

pydantic-ai 2 prints a start-up banner, but only to **stderr**: stdout stayed empty
in the check. So it can't corrupt the stdio JSON-RPC channel.
`PYDANTIC_AI_NO_BANNER=1` turns it off.

## Goals / Non-Goals

**Goals:**

- Installs with pip and with uv run the same major versions, and those are the
  ones the suite passes on.
- A route to FastMCP 4 and MCP 2 that doesn't break the UI or reopen the advisory
  that keeps pydantic-ai on 1.x.

**Non-Goals:**

- Adopting the new 2026-07-28 stateless protocol features. Connections keep
  working as before, and features come later.
- Moving to the SDK's own `MCPServer` in place of FastMCP.

## Decisions

### 1. Cap first, then move

There were three options.

- **(A) Cap at FastMCP <4 and MCP <2.** One line each. pip matches `uv.lock` and
  the UI keeps its tools. MCP 1.x still gets security fixes (SDK release notes),
  but it falls behind on new protocol features.
- **(B) Move to FastMCP 4 + MCP 2 and stay on pydantic-ai 1.x.** That set can only
  be resolved with pydantic-ai ≤1.107.5, because later 1.x releases cap FastMCP
  below 4. The UI's MCP client stays broken. Rejected.
- **(C) Move everything, including pydantic-ai 2.** This fixes the UI with
  `MCPToolset`. It is blocked for now: pydantic-ai 2.80.0 caps
  `fastmcp-slim<4.2.6`, so the server would have to sit on 4.2.5. The advisory
  review for the 2.x line is also still open.

The recommendation is **A now and C when unblocked.** A is the smallest change
that makes the declared versions true. C is about a day's work once its two
blockers clear, following the steps in `tasks.md`.

### 2. A spec requirement, so it doesn't drift again

The ranges are open today because nobody decided they should be. The added
requirement in `release/package-publishing` makes an upper bound part of the
release contract.

## Risks / Trade-offs

- **A user already on FastMCP 4 who upgrades** gets pulled back to 3.x by the
  cap. That is the safe direction, and pip handles it.
- **#314 asks for MCP ≥2**, so A delays it. The reply on the issue should say why,
  and what C waits for. It needs the maintainer's approval before posting.
- **FastMCP 4 can't be upgraded in place with `pip -U` on some setups**, because
  `fastmcp` was split into `fastmcp-slim`. Option C should note in the CHANGELOG
  that a fresh environment is the safe route.
- **This study ran only on Windows with Python 3.13.**

## Migration Plan

Step A is a patch release: bound the ranges, re-lock, run the suite and the
selftest, and release.

Step C is its own change. Rollback for either one is reverting the
`pyproject.toml` and `uv.lock` commit.

## Open Questions

- Does the reviewed pydantic-ai 2.x version clear CVE-2026-107295, and which
  release lifts the `fastmcp-slim<4.2.6` cap?
- Should the web UI's MCP client move to FastMCP's own `Client`? That would let
  it drop its dependency on pydantic-ai's MCP extra.

## Sources

- FastMCP upgrade guide: https://gofastmcp.com/development/upgrade-guide
- FastMCP 4.0.0 release notes: https://github.com/PrefectHQ/fastmcp/releases/tag/v4.0.0
- What the guide misses: https://github.com/PrefectHQ/fastmcp/issues/5353
- MCP Python SDK migration guide: https://py.sdk.modelcontextprotocol.io/migration/
- MCP Python SDK, what's new: https://py.sdk.modelcontextprotocol.io/whats-new/
- MCP Python SDK releases: https://github.com/modelcontextprotocol/python-sdk/releases
- SDK betas for 2026-07-28: https://blog.modelcontextprotocol.io/posts/sdk-betas-2026-07-28/
- Package metadata: PyPI JSON for `solidworks-mcp-python` 2.2.0 and
  `pydantic-ai-slim` 1.107.5 / 1.107.12
