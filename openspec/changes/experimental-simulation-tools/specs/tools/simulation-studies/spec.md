## ADDED Requirements

### Requirement: Experimental, and says so
Every stress study and Motion Analysis tool SHALL be `experimental` until a live test on a
licence that has the add-in checks its numbers. Its description and its successful results
SHALL say that the numbers are notional at best.

#### Scenario: Results read
- **WHEN** `get_study_results` succeeds
- **THEN** the reply has a `warning` that calls the numbers notional at best

### Requirement: The licence it needs
Each tool SHALL carry the `license:` tag of the least SolidWorks licence it works with.
Without that licence it SHALL answer `license_missing`, SHALL change nothing, and SHALL
not wait for the user to close SolidWorks's box.

#### Scenario: A stress study on Makers
- **WHEN** `create_study` is called on SOLIDWORKS for Makers
- **THEN** it fails with `license_missing`

#### Scenario: A Motion Analysis study on Makers
- **WHEN** `create_motion_study` is called with `analysis` on
- **THEN** it fails with `license_missing` and the assembly has no new motion study

### Requirement: A refused add-in isn't loaded again
The server SHALL NOT load the Simulation or Motion add-in on SOLIDWORKS for Makers, nor
again in a SolidWorks process that refused either one: a second load can crash it.

#### Scenario: Asked again after a refusal
- **WHEN** `create_study` failed with `license_missing` and any of these tools is called
- **THEN** it answers `license_missing` at once and loads nothing

### Requirement: A study set up, solved and read
The server SHALL let an agent create a study, set its material, fixtures, loads, contacts,
connectors and mesh, solve it, and read its largest values and its values at points.

#### Scenario: Something is missing
- **WHEN** `run_study` is called on a static study with no fixture
- **THEN** it fails with `invalid_input`, naming what is missing

### Requirement: Forces need Motion Analysis
`add_motion_spring`, `add_motion_force`, `add_motion_torque` and `add_motion_damper` SHALL
refuse a Basic Motion study, which gets them wrong.

#### Scenario: A force in Basic Motion
- **WHEN** the study was made without `analysis`
- **THEN** it fails with `invalid_input`, saying how to make the right study

### Requirement: The author credited
Every ported file SHALL name the author, licence and repository, and every ported function
the commit it comes from.

#### Scenario: A reader opens a ported function
- **WHEN** they read the comment above it
- **THEN** it names the author's file, function and commit
