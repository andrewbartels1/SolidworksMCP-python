## 1. The pure core (unit-tested)

- [ ] 1.1 Shape signature: principal radii of gyration from the inertia
      tensor (closed-form 3 × 3 eigenvalues), and the comparison of a
      measured part or assembly with the key, with reasons
- [ ] 1.2 Transcript: read a Claude Code `stream-json` file into tool calls,
      results, turns, time, tokens and cost
- [ ] 1.3 Process figures: SolidWorks calls, errors, repeated errors,
      `verify_model` calls, calls to unknown tools
- [ ] 1.4 Statistics: pass^k (unbiased), per-task means, paired bootstrap
      interval with a fixed seed
- [ ] 1.5 Tasks: the eight parts, the two assemblies and the full build, cut
      from `prompt.md`

## 2. SolidWorks edge

- [ ] 2.1 Measure a saved part or assembly through the registered tools,
      read-only, and close it
- [ ] 2.2 `answer-key`: measure the installed sample and write
      `tests/live/data/ujoint/answer_key.json`
- [ ] 2.3 Measure the sample live and commit the key

## 3. Runner, grader, report

- [ ] 3.1 Runner: the `claude -p` command per arm, a fresh folder per trial,
      the MCP config, the skill folder, the run record
- [ ] 3.2 `grade`: measure each trial's files and read its transcript
- [ ] 3.3 `report`: per arm and task, and the paired comparison, as Markdown
- [ ] 3.4 `.solidworks_mcp/evals/` stays ignored; a test checks it

## 4. First run (with the user's go-ahead: it costs tokens)

- [ ] 4.1 A one-trial smoke run of one part task per arm
- [ ] 4.2 The baseline: eight part tasks, five trials, no skill
- [ ] 4.3 Record what it shows in `openspec/research/agent-skill-evaluation.md`
