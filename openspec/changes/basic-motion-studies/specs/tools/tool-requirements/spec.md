## MODIFIED Requirements

### Requirement: One requirement per tool

Every registered tool SHALL have exactly one requirement, `nothing`,
`installed` or `running`, recorded in one table that lists only the tools
that are not `running`. The README and docs SHALL name the release the tools
were checked on.

#### Scenario: A listed tool that no longer exists
- **WHEN** the table lists a name that no registered tool has
- **THEN** the check fails and names it

#### Scenario: An installed tool says so
- **WHEN** a tool is `installed`
- **THEN** its description says SolidWorks need not be running

## ADDED Requirements

### Requirement: One licence per tool

Every registered tool SHALL have exactly one `license:` tag, the least
SolidWorks licence it works with: `any` unless the licence table lists it. The
docs SHALL say which motion and simulation studies come with which licence,
Makers included.

#### Scenario: A tool that runs on any licence
- **WHEN** a client lists the tools
- **THEN** `create_motion_study` has `license:any`

#### Scenario: A listed tool that no longer exists
- **WHEN** the licence table lists a name that no registered tool has
- **THEN** the check fails and names it
