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

- Run on FastMCP 4 and MCP 2, the versions pip already installs, with every test
  passing on them.
- Remove the code that tied us to pydantic-ai, since nothing a user runs needs it.

**Non-Goals:**

- Adopting the new 2026-07-28 stateless protocol features. Connections keep
  working as before, and features come later.
- Moving to the SDK's own `MCPServer` in place of FastMCP.
- Cleaning up the other `agents/` modules. `retrieval_index`, `soc_pickup`,
  `soc_rewind` and `design_knowledge` don't use pydantic-ai and stay, though
  none of the server's tools call them. That is a separate decision.

## Decisions

### 1. Remove pydantic-ai rather than migrate it

The study weighed three options:

- (A) cap at FastMCP <4 and MCP <2;
- (B) move and keep pydantic-ai 1.x;
- (C) move with pydantic-ai 2.

C was blocked by pydantic-ai 2's `fastmcp-slim<4.2.6` cap and by the advisory
review.

The maintainer chose a fourth option, D: remove pydantic-ai. Its only users were
the following, and none of them reaches the MCP server's path:

- an agent the server built and never used;
- the FastAPI UI backend, last changed in May and started only by `dev-ui`;
- the developer smoke-test harness.

D unblocks the move, shrinks the dependency tree (pydantic-ai, fastapi and their
transitive packages leave the lock file), and removes about 9,000 lines.

### 2. Snake_case annotations, byte-exact skill reads

- MCP 2's `ToolAnnotations` fields are snake_case (`read_only_hint`). They
  serialize to the same camelCase JSON, so clients see no change.
- FastMCP 4's `SkillProvider` serves file bytes unchanged. The tests now compare
  the served text with the file's bytes, so they hold on CRLF and LF checkouts
  alike.

### 3. A beta release

Removing modules (`solidworks_mcp.ui`, `agents.harness`, `agents.smoke_test`) and
the `ui` extra breaks anyone who imported them. So this ships as a pre-release
(for example 3.0.0b1) before a final release.

### 4. A spec requirement, so the ranges don't drift again

The ranges were open because nobody decided they should be. The new requirement
in `release/package-publishing` makes the upper bound part of the release
contract: here `<5` and `<3`.

## Risks / Trade-offs

- **A client that misbehaves on the MCP 2 server.** The SDK keeps the handshake
  protocol versions, but only the live checks with Claude Desktop and Claude Code
  prove our setup. They are task 3.1, before any release.
- **`pip -U` across the `fastmcp-slim` split** can leave a broken environment on
  some setups. The CHANGELOG recommends a fresh environment for the upgrade.
- **Someone used the UI backend or the smoke-test CLI.** That is unlikely: the
  README never mentioned either, and neither was a packaged command. The removal
  is still a breaking change, hence the beta.
- **This study ran only on Windows with Python 3.13.**

## Migration Plan

Merge only on the maintainer's word, then release a beta, then a final release.
Rollback is reverting the merge.

## Open Questions

- Should the unused `agents/` modules (see Non-Goals) go too?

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
