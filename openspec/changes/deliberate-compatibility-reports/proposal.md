## Why

Two passing compatibility reports (#326 on SolidWorks 2026 SP1.1, and one
before it) looked like they were filed by accident. The selftest printed a
link that opened the form with everything filled in, after every run, so
one click filed a public issue. A user shouldn't be able to file one without
meaning to.

## What Changes

- The selftest no longer prints the report form's link with the summary.
  After the summary it says filing is optional, public and not needed to use
  the server. It prints the link only after the user types
  `I'm submitting an issue with my setup`. Case, a closing full stop and a
  curly apostrophe are forgiven; any other answer, or an empty line, files
  nothing.
- Without a terminal to answer in (an MCP client, a script), the link is
  never printed.
- The issue form opens with a warning that it files a public issue, and
  requires a ticked box and the same typed sentence.
- `docs/compatibility.md` explains the step and lists the reports received
  so far: #326 (2026 SP1.1, 4 of 4) and #264 (2024 SP5.0, 3 of 4 on 2.1.0,
  fixed in 2.2.0).

## Capabilities

### Modified Capabilities

- `setup/selftest`: the report form's link is given only on a typed
  confirmation.

## Impact

`src/solidworks_mcp/selftest/report.py` and `cli.py`, their tests,
`.github/ISSUE_TEMPLATE/compatibility.yml` and `docs/compatibility.md`.
