## Purpose

Measure whether a skill, a prompt, a model or an effort level changes the
results an agent gets with this server: graded against SolidWorks' own
U-Joint sample, over repeated trials, with the process figures beside it.

## ADDED Requirements

### Requirement: The answer key is measured from the sample

The answer key SHALL be measured from SolidWorks' U-Joint sample by opening
each file read-only through the registered tools, and SHALL be written as
JSON. For each part it SHALL hold the volume, the surface area and the three
principal radii of gyration, smallest first. For each assembly it SHALL hold
the component count and the mate count. It SHALL record the SolidWorks
revision it was measured on. A sample file that is missing SHALL stop the
command with its path, and the sample SHALL never be saved.

#### Scenario: The key is written

- **WHEN** `answer-key` runs with the sample installed
- **THEN** the JSON holds all eight parts and both assemblies, and every
  sample file is closed unchanged

### Requirement: A part is graded however it is oriented

A saved part SHALL pass when its volume, its surface area and each of its
principal radii of gyration are within the task's tolerance of the key
(1 % by default). Radii of gyration SHALL be used, so the material and the
orientation the agent chose don't matter. A file that is missing, won't
open or has no solid body SHALL fail with the reason.

#### Scenario: A part turned on its side still passes

- **WHEN** the agent builds the pin along X instead of Y, at the right size
- **THEN** the pin passes

#### Scenario: A wrong hole fails

- **WHEN** the spider's holes are 9 mm instead of 9.525 mm
- **THEN** the spider fails on volume, and the grade names the measured and
  expected values

### Requirement: An assembly is graded by its components and mates

A saved assembly SHALL pass when its component count and mate count equal
the key's. Whether its mates leave the right motion free is reported as not
graded until a motion check exists.

#### Scenario: A missing mate fails

- **WHEN** the agent's main assembly has one mate fewer than the sample's
- **THEN** it fails on `mate_count`, with both counts given

### Requirement: Every trial is isolated and recorded

Each trial SHALL run in a new empty folder, as one non-interactive agent
session given only this server and, in a skill arm, only the skill under
test; no project instructions or user settings SHALL reach it. Trials SHALL
run one at a time. Each trial SHALL record the task, the arm, the trial
number, the model, the effort level, the server and SolidWorks versions, the
full transcript, the time and the tokens. Each trial SHALL stop at its turn
cap or its timeout. A trial SHALL run on the user's own Claude Code sign-in,
so a subscription needs no API key.

#### Scenario: Two arms differ only in the skill

- **WHEN** the same task runs in a baseline arm and a skill arm
- **THEN** the two sessions' settings differ only in the skill given

### Requirement: The process is reported beside the result

For each trial the grade SHALL give, from the transcript: SolidWorks tool
calls, calls that errored, errors repeated (the same tool failing the same
way again), `verify_model` calls, calls to tools that don't exist, turns,
time and tokens. These SHALL be reported, never folded into the pass
or fail.

#### Scenario: A repeated error is counted

- **WHEN** `create_sketch` fails twice with `not_found` for the same plane
- **THEN** the trial reports one repeated error

### Requirement: Arms are compared with their uncertainty

The report SHALL give, for each arm and task: trials, pass rate, pass^k (the
chance that all k of k trials pass, estimated without bias from n trials),
the mean part score and the medians of the process figures. For two arms it
SHALL give the paired difference in pass rate and in part score over the
tasks both ran, with a 95 % bootstrap confidence interval, and SHALL say when
an arm has fewer trials than k.

#### Scenario: A difference within noise is shown as such

- **WHEN** the skill arm passes 4 of 5 and the baseline 3 of 5 on one task
- **THEN** the interval for the difference includes zero

### Requirement: Runs stay on the machine

Transcripts, saved parts and grades SHALL be written outside the repository,
under the user's local app data, and nothing SHALL be sent anywhere by the
harness itself.

#### Scenario: A finished run leaves nothing to commit

- **WHEN** a run and its report finish
- **THEN** `git status` shows no new files from it
