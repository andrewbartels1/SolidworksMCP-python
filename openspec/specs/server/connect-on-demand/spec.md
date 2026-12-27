# server/connect-on-demand Specification

## Purpose
TBD - created by archiving change connect-on-demand. Update Purpose after archive.
## Requirements
### Requirement: Connect to SolidWorks at startup or on demand
The server SHALL read a `connect` setting, `startup` (the default) or `on_demand`, from `SOLIDWORKS_MCP_CONNECT`, the config file or `--connect`. Any other value SHALL stop the server with a message naming both values.

With `startup`, the server SHALL connect when it starts, as before.

With `on_demand`, the server SHALL NOT connect when it starts. Before a tool whose requirement is `running` runs, after its input is validated, the server SHALL connect if it isn't connected. A tool whose requirement is `nothing` or `installed` SHALL run without connecting. Calls that arrive while a connect is under way SHALL wait for it, not start another.

If the connect fails, that call SHALL fail with `error_type: solidworks_unavailable`, the tool SHALL NOT run, and the next call needing SolidWorks SHALL try to connect again.

#### Scenario: Started on demand
- **WHEN** the server starts with `connect: on_demand`
- **THEN** it doesn't connect, and SolidWorks isn't started

#### Scenario: The first CAD call connects
- **WHEN** the first call after an on-demand start is `create_part`
- **THEN** the server connects, then creates the part, and later calls don't connect again

#### Scenario: A call that doesn't need SolidWorks
- **WHEN** the first call after an on-demand start is `generate_vba_code` or `lookup_api_method`
- **THEN** it answers without connecting

#### Scenario: SolidWorks can't be reached
- **WHEN** the connect fails
- **THEN** the call fails with `solidworks_unavailable`, and the next CAD call tries again

#### Scenario: Invalid input doesn't start SolidWorks
- **WHEN** the first call has input its schema refuses
- **THEN** it fails as `invalid_input` without connecting

#### Scenario: A misspelt setting
- **WHEN** `SOLIDWORKS_MCP_CONNECT=ondemand`
- **THEN** the server doesn't start, and the message names `startup` and `on_demand`

