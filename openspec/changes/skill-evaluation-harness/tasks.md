## 1. The pure core (unit-tested)

- [x] 1.1 Shape signature: principal radii of gyration from the principal
      moments SolidWorks reports, and the comparison of a
      measured part or assembly with the key, with reasons
- [x] 1.2 Transcript: read a Claude Code `stream-json` file into tool calls,
      results, turns, time and tokens
- [x] 1.3 Process figures: SolidWorks calls, errors, repeated errors,
      `verify_model` calls, calls to unknown tools
- [x] 1.4 Statistics: pass^k (unbiased), per-task means, paired bootstrap
      interval with a fixed seed
- [x] 1.5 Tasks: the eight parts, the two assemblies and the full build, cut
      from `prompt.md`

## 2. SolidWorks edge

- [x] 2.1 Measure a saved part or assembly through the registered tools,
      read-only, and close it
- [x] 2.4 `get_mass_properties`: flag `CreateMassProperty`, read the mass
      before the volume, and report the principal moments
- [x] 2.2 `answer-key`: measure the installed sample and write
      `tests/live/data/ujoint/answer_key.json`
- [x] 2.3 Measure the sample live and commit the key

## 3. Runner, grader, report

- [x] 3.1 Runner: the `claude -p` command per arm, a fresh folder per trial,
      the MCP config, the skill folder, the run record
- [x] 3.2 `grade`: measure each trial's files and read its transcript
- [x] 3.3 `report`: per arm and task, and the paired comparison, as Markdown
- [x] 3.4 Runs go outside the repository; a test checks it
- [x] 3.5 Trials sign in through the user's Claude Code (no `--bare`, which
      needs an API key); settings, plugins, skills and memory kept out

## 4. First run (with the user's go-ahead: it uses their Claude Code usage)

- [x] 4.1 A one-trial smoke run of one part task per arm (the pin, baseline: passed, 7 calls, 0 errors, 39 s)
- [ ] 4.2 The baseline: eight part tasks, five trials, no skill
- [ ] 4.3 Record what it shows in `openspec/research/agent-skill-evaluation.md`
