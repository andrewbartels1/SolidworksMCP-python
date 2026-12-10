## 1. Cap the ranges (patch release, option A)

- [ ] 1.1 `pyproject.toml`: `fastmcp>=3.2.2,<4`, `mcp>=1.28.1,<2`; `uv lock`; check that `uv pip compile pyproject.toml` resolves FastMCP 3.x, MCP 1.x and pydantic-ai-slim at the newest 1.107.x
- [ ] 1.2 A unit test that reads `pyproject.toml` and fails when `fastmcp`, `mcp` or `pydantic-ai-slim` has no upper bound
- [ ] 1.3 Unit suite, `selftest`, CHANGELOG (Fixed: "pip installs got an untested FastMCP 4 / MCP 2 and the UI's model lost its tools")
- [ ] 1.4 Reply on #314 (draft for the maintainer to approve): why the cap, and what the move waits for

## 2. Move to FastMCP 4 and MCP 2 (option C, once unblocked)

- [ ] 2.1 Blockers cleared: the reviewed pydantic-ai 2.x version clears CVE-2026-107295, and it accepts `fastmcp-slim>=4.2.8`
- [ ] 2.2 `pyproject.toml`: `fastmcp>=4.2.8,<5`, `mcp>=2.3,<3`, `pydantic-ai-slim[...]>=2.x,<3`; update the `constraint-dependencies` note; `uv lock`
- [ ] 2.3 `ui/services/llm_service.py`: `MCPToolset` in place of `MCPServerStreamableHTTP`, with its timeout and retries set to today's values; a unit test that the UI agent gets the MCP toolset (so a failed import fails a test)
- [ ] 2.4 Skill tests: `client.instructions` / `client.server_info`; compare resource text with line endings normalized (or `.gitattributes` `eol=lf` for `skills/**`)
- [ ] 2.5 Drop the `result.data` fallbacks in `agents/harness.py` and `ui/local_llm.py` (keep `.output`)
- [ ] 2.6 Regenerate the progress files; unit suite, ruff, mypy, strict docs
- [ ] 2.7 Live check, given to the user: Claude Desktop (protocol 2025-11-25) and Claude Code each list the tools and run `get_model_info`; the selftest passes
- [ ] 2.8 CHANGELOG: the new minimums, and that `pip -U` across the `fastmcp-slim` split is safest in a fresh environment
