## 1. Remove pydantic-ai and what used it

- [x] 1.1 Delete `src/solidworks_mcp/ui/` and `tests/solidworks_mcp/ui/`; the `ui` extra; fastapi from the `test` extra
- [x] 1.2 Delete the server's unused agent, `agents/harness.py`, `agents/smoke_test.py` and `agents/schemas.py` with their tests and exports; `history_db.replace_plan_checkpoints` (only the UI called it); the `smoke` marker
- [x] 1.3 `dev-ui`, `dev-install-ui`, `scripts/run-ui.ps1`, the installer's UI lines, the issue templates' UI choice
- [x] 1.4 Docs: delete the local LLM, PydanticAI and agent UI pages; trim the smoke-test sections from the agents pages; fix the links; rebuild `llms.txt`; CLAUDE.md

## 2. Move to FastMCP 4 and MCP 2

- [x] 2.1 `pyproject.toml`: `fastmcp>=4.2.8,<5`, `mcp>=2.3.0,<3`; drop the pydantic-ai constraints and their CVE note; `uv lock`
- [x] 2.2 Tool annotations with the snake_case fields
- [x] 2.3 Skill tests: `client.instructions`; compare served files byte for byte
- [x] 2.4 Regenerate the progress files; unit suite at 100% coverage, ruff, mypy, strict docs
- [x] 2.5 A unit test that fails when `fastmcp` or `mcp` has no upper bound in `pyproject.toml`
- [x] 2.6 CHANGELOG: Changed (the new minimums, fresh environment advised) and Removed (UI backend, harness, pydantic-ai)

## 3. Check and release

- [ ] 3.1 Live check, given to the maintainer: from this branch's environment, Claude Desktop and Claude Code each list the tools, `get_model_info` runs, and `selftest` passes
- [x] 3.2 Reply on #314, drafted for the maintainer to approve (posted by the maintainer)
- [x] 3.3 Merge only on the maintainer's word, then a beta release (merged in #315 on 2026-12-12; released in 2.3.0)
