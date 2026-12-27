## MODIFIED Requirements

### Requirement: Toolsets choose the visible families
The server SHALL read `SOLIDWORKS_MCP_TOOLSETS`, a comma-separated list of
`core`, `simulation`, `drawing`, `automation`, `vba`, `docs` and `all`. Only
tools whose family belongs to a listed toolset SHALL appear in `tools/list` and
be callable. Unset or `all` SHALL show every tool.

#### Scenario: Core only
- **WHEN** the server starts with `SOLIDWORKS_MCP_TOOLSETS=core`
- **THEN** `tools/list` holds `create_extrusion` and `open_model`, and no
  `generate_vba_*`, drawing, stress-study or API-help tool

#### Scenario: Core and drawing
- **WHEN** the setting is `core,drawing`
- **THEN** `create_drawing_view` is listed too, and the VBA generators are
  not

#### Scenario: Default
- **WHEN** the setting is unset
- **THEN** `tools/list` holds every tool
