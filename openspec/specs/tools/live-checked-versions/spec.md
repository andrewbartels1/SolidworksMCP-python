# tools/live-checked-versions Specification

## Purpose
TBD - created by archiving change live-checked-versions. Update Purpose after archive.
## Requirements
### Requirement: Record the releases each tool was checked live on
The project SHALL keep a committed record mapping each tool name to the SolidWorks releases it was checked live on, each written `<year> SP<minor>.<patch>` from SolidWorks' `RevisionNumber` (`34.4.0` is `2026 SP4.0`). When a live test passes, every tool it called that answered `status: success` SHALL have that release added, without duplicates and in a stable order. A failing, skipped or erroring test SHALL record nothing. Tool calls outside live tests SHALL record nothing.

#### Scenario: A passing live test
- **WHEN** a live test on 2026 SP4.0 calls `create_part` (success) and `add_fillet` (error), and passes
- **THEN** the record lists `2026 SP4.0` for `create_part`, and not for `add_fillet`

#### Scenario: A failing live test
- **WHEN** a live test calls `create_part` successfully, then fails an assertion
- **THEN** the record is unchanged

#### Scenario: A release already recorded
- **WHEN** a tool already lists `2026 SP4.0`, and another passing test on 2026 SP4.0 calls it
- **THEN** it still lists `2026 SP4.0` once

### Requirement: Show the releases on the progress page
The progress page's tool table SHALL show each tool's releases in a "Checked live on" column, or a dash for none. `progress.json` SHALL carry them as `checked_on`.

#### Scenario: A tool never checked live
- **WHEN** a tool has no entry in the record
- **THEN** its "Checked live on" cell is a dash and its `checked_on` is empty

### Requirement: Name unchecked tools in the selftest summary
The `selftest` summary SHALL list, in one row, the tools it called that the record doesn't list for the user's release. It SHALL say so when every tool it called was checked on that release.

#### Scenario: A report from another release
- **WHEN** the selftest runs on 2025 SP2.0 and calls `create_part`, which is listed only for 2026 SP4.0
- **THEN** the summary's row names `create_part` as not yet checked live on 2025 SP2.0

