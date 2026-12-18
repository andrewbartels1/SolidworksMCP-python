## Why

#207 found that the usage skill changed how the agent worked (fewer errors,
twice the checking), not what it built. That rested on one run per arm, a
hand count of tool calls and part volumes read by hand. A skill can't be
judged better or worse without repeated, graded runs, so the research in
`openspec/research/agent-skill-evaluation.md` asked for a definition of
"better" and a harness before any new skill is written. This change answers
both. Measuring the sample found two faults in `get_mass_properties`, fixed
here (see below).

## What Changes

- **"Better" is defined.** The result comes first: the parts and assemblies an
  agent saves are graded against SolidWorks' own U-Joint sample, the answer
  key. How the agent got there (tool calls, errors, repeated errors, checks,
  time, tokens) is reported beside it, never instead of it.
- **An answer key measured, not typed.** A command opens each sample file
  read-only through the server's tools and records what can be compared
  whatever way the agent oriented its part: volume, surface area and the
  part's principal radii of gyration; for an assembly, its components and
  mates. It is written to `tests/live/data/ujoint/answer_key.json`.
- **Short tasks beside the full build.** Each of the eight parts is a task of
  its own, with its section of the U-joint prompt. The crank sub-assembly and
  the main assembly are tasks given the sample's parts. The full build stays
  as the long task. Short tasks make five trials per arm affordable.
- **A runner.** Each trial is one non-interactive Claude Code session
  (`claude -p`) in a fresh folder, with only this server and, in the skill
  arm, only the skill under test. Trials run one at a time, since SolidWorks
  takes one at a time. Model, effort, skill, server version and SolidWorks
  version are recorded with every trial.
- **A grader and a report.** Each trial's saved files are measured and graded,
  and its transcript is reduced to the process figures. The report gives, per
  arm and task, the pass rate, pass^k, the part score and the process
  figures, and, per pair of arms, the paired difference with a bootstrap
  confidence interval.
- **`get_mass_properties` reads the right mass and gives the principal
  moments.** Measuring the sample found that the call failed outright
  unless SolidWorks' `CreateMassProperty` was resolved as a method, and that
  reading the volume before the mass made SolidWorks report the mass at
  density 1 with zero principal moments. The adapter now reads in the safe
  order, and the tool adds `principal_moments_of_inertia` (kg·mm²).
- **Runs stay local.** Transcripts and results go under
  `%LOCALAPPDATA%\solidworks_mcp\evals\`, outside the repository; they hold the
  prompts, the session and local paths.

## Capabilities

### New Capabilities

- `agents/skill-evaluation`: measuring whether a skill (or a prompt, a model
  or an effort level) changes the results an agent gets with this server.

### Modified Capabilities

- `tools/mass-properties`: `get_mass_properties` also reports the principal
  moments of inertia, and its mass is the part's own.

## Impact

- New package `solidworks_mcp/evals` (pure Python, fully unit-tested) with a
  CLI, `python -m solidworks_mcp.evals`: `answer-key`, `run`, `grade` and
  `report`.
- Grading and the answer key drive SolidWorks through the registered tools,
  as the selftest does, on the connect thread.
- New data: `tests/live/data/ujoint/answer_key.json`.
- Adapter: `MassProperties.principal_moments`, and the read order and method
  flagging in `adapters/solidworks/io.py`.
- Trials run on the user's Claude Code sign-in (a subscription; no API key)
  and use its usage limits and SolidWorks time; nothing runs one unless
  asked. Each trial has a turn cap and a timeout.
- No skill is written or changed here (#207 tables that until the harness has
  a baseline).
