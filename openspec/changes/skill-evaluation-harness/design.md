## Context

- **What exists.** The U-joint prompt (`tests/live/data/ujoint/prompt.md`),
  the with-skill session's 294 calls (`with_skill_calls.json`) and their
  replay on a later server. The sample the prompt describes is installed
  with SolidWorks (`samples/learn/U-Joint`, ten files on 2027). The
  selftest already drives SolidWorks through the registered tools and
  grades with `verify_model`.
- **What others do (read 2026-12-18).**
  - Anthropic's *Demystifying evals for AI agents*: a task is one test with
    success criteria and each attempt a trial; several trials per task;
    grade the outcome, not the path; deterministic graders where possible;
    each trial from a clean environment; start with 20 to 50 tasks drawn
    from real failures; read the transcripts. pass@k is the chance of at
    least one success in k trials, pass^k the chance that all k succeed.
  - τ-bench introduced pass^k with the unbiased estimator
    E[C(c,k)/C(n,k)] over tasks (n trials, c successes); one model's 61 %
    pass^1 fell to about 25 % at pass^8.
  - SkillsBench runs every task with and without the skill (paired), five
    trials each, deterministic verifiers, and reports the difference in
    percentage points with 95 % percentile-bootstrap intervals (1,000
    resamples). Curated skills helped by 16 points on average, but 16 of 84
    tasks got worse, focused skills beat comprehensive ones, and
    self-written skills didn't help. SWE-Skills-Bench found 39 of 49 skills
    made no difference.
  - MCP-Bench and MCPEval add rule-based checks of each call (tool exists,
    schema followed, call succeeded) beside the task result.
  - Text-to-CAD benchmarks (CADBench, Text2CAD-Bench) grade geometry by
    volume IoU and Chamfer distance after aligning shapes; CADTestBench
    argues for executable checks instead.
  - Claude Code runs non-interactively with `claude -p`, `--output-format
    stream-json --verbose` (every tool call and result), `--mcp-config` with
    `--strict-mcp-config`, `--model`, `--effort` and `--setting-sources`.
    `--bare` would skip everything of the user's, but it signs in only with
    an API key, never a subscription, so it isn't used (checked on Claude
    Code 2.1.352). Skills in an `--add-dir` folder load.

## Goals / Non-Goals

**Goals:** a result-first grade that needs no hand work; trials cheap
enough to repeat; two arms that differ in one thing; numbers with their
uncertainty.

**Non-Goals:**
- Writing or changing a skill.
- A motion check of the mechanism: reported as not graded.
- LLM-as-judge grading of the plan or the transcript. The process figures
  are counted, not judged; a judge can be added once transcripts have been
  read by hand.
- Predicting geometry offline. Replaying calls on the mock adapter checks
  only that calls are valid; the mock has no geometry.

## Decisions

1. **Grade shape with invariants, not alignment.** Volume, surface area and
   the principal radii of gyration (√(principal moment / mass), from the
   principal moments SolidWorks reports about the centre of mass) don't change with orientation
   or material, need no mesh export and no alignment search, and come from
   one `get_mass_properties` call. Two different shapes sharing all five
   numbers to 1 % is unlikely for these parts. IoU or Chamfer distance
   would need STL export, alignment and a mesh library; rejected for now.
2. **Assemblies: counts now, motion later.** Component and mate counts come
   from `verify_model`. The motion the prompt asks for needs a drive-and-
   measure check that doesn't exist yet.
3. **Short tasks from the same prompt.** Each part task is the prompt's
   opening paragraph and that part's section, so the text an agent reads
   is the long task's. Assembly tasks copy the sample's parts into the trial
   folder first. Whether the short tasks rank arms as the full build does is
   checked by running both, not assumed.
4. **Claude Code as the agent, on the user's own sign-in.** `claude -p`
   with only this server (`--strict-mcp-config`), the user's settings,
   plugins and skills left out (`--setting-sources project,local`, run
   outside the repository), auto-memory off
   (`CLAUDE_CODE_DISABLE_AUTO_MEMORY=1`) and, for a skill arm, one
   `--add-dir` folder holding only the skill. Claude Code's built-in skills
   stay, the same in every arm. A probe session confirmed it sees no user
   skill, plugin, MCP server, CLAUDE.md or memory. The executable is the one
   on PATH, else the VS Code extension's, else `--claude`. Other agents can be added
   by writing a runner for them; the grader reads only files and a
   transcript.
5. **Sequential trials, fresh folders, a turn cap.** SolidWorks is one STA
   process, so trials never overlap. Each trial gets its own folder under
   `%LOCALAPPDATA%\solidworks_mcp\evals\<run>\<task>\<arm>\<n>\`, outside the
   repository so its CLAUDE.md can't reach the agent; every document is
   closed before the next, and `--max-turns` and a timeout stop a trial
   that runs away.
6. **Pure core, thin COM edge.** Transcript parsing, metrics, the shape
   comparison, pass^k and the bootstrap are pure Python (no numpy;
   SolidWorks reports the principal moments itself) and unit-tested to 100 %. Measuring
   files goes through the registered tools on the connect thread, as the
   selftest does.
7. **Statistics as SkillsBench does, plus the trials.** Paired by task, the
   difference of per-task means, a 95 % percentile bootstrap with 1,000
   resamples and a fixed seed, so the same results always give the same
   interval. Each resample draws the tasks and then each arm's trials within
   a task: resampling tasks alone gives a one-task comparison a zero-width
   interval, which would call 4 of 5 against 3 of 5 a difference.

## Risks / Trade-offs

- [Five trials per arm is still noisy] → the report shows intervals and
  says when they include zero; the run size is a flag.
- [Invariants can miss a mirrored part] → a mirror has identical
  invariants; the prompt fixes handedness by planes, and a mirrored part
  works in the assembly anyway.
- [Material-free grading] → mass is not graded; radii of gyration divide it
  out.
- [Subscription usage] → trials count against the user's Claude Code usage
  limits, not a bill; nothing runs without the `run` command, each trial
  has a turn cap and a timeout, and the default run is the eight part tasks.
- [Transcripts hold local paths and the prompt] → written only under the
  user's local app data, outside the repository.

## Open Questions

- How well the short tasks predict the full build: answered by the first
  run that has both.
