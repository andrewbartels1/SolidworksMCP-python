# tools/tree-edits Specification

## Purpose
TBD - created by archiving change tree-edits. Update Purpose after archive.
## Requirements
### Requirement: Features moved
`move_feature` SHALL move a feature before or after another. When the part rebuilt
before and doesn't after, the feature SHALL be put back and the call SHALL fail.

#### Scenario: A shell moved after a boss
- **WHEN** a shell made before a boss is moved after it
- **THEN** the boss is hollow too, and the volume goes down

#### Scenario: A feature moved before what it is built on
- **WHEN** a boss drawn on another boss's face is moved before that boss
- **THEN** the call fails and the order is as it was

### Requirement: The rollback bar
`set_rollback_bar` SHALL put the bar before or after a feature, or at the end, and SHALL
list the features after it.

#### Scenario: Back to the first boss
- **WHEN** the bar is put after the first boss
- **THEN** the later features are listed and the volume is the first boss's

### Requirement: Folders
`create_feature_folder` SHALL group features that follow one another under a name.

#### Scenario: A name that isn't in the tree
- **WHEN** one of the features doesn't exist
- **THEN** it fails with `invalid_input`, naming the features there are

