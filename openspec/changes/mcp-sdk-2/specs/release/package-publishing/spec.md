## ADDED Requirements

### Requirement: Published dependency ranges are ranges the tests ran on

For each MCP dependency the package declares (`fastmcp`, `mcp` and
`pydantic-ai-slim`), the published range SHALL have an upper bound at the first
major version that the unit suite has not passed on. An install with pip SHALL
therefore resolve to versions in the same major lines as `uv.lock`.

#### Scenario: A new major version of the SDK is released

- **WHEN** a major version of `fastmcp` or `mcp` is released that the suite has not run on
- **THEN** a fresh `pip install solidworks-mcp-python` still resolves the major version the suite runs on

#### Scenario: The move to a new major version

- **WHEN** a change raises an upper bound to a new major version
- **THEN** the unit suite passes on that version in the same change, and `uv.lock` resolves to it
