## Context: measured live on SolidWorks 2027 SP0, 2026-12-14

- **The profiles.** `Metric Die`, `Metric Tap`, `Inch Die` and `Inch Tap`
  are part files with a design table. Each has a sketch, `ThreadProfile`,
  with four dimensions: `Pitch`, `Profile_Land`, `Profile_Height` and
  `Profile_Angle`.
  - Each configuration is one size.
  - The files store no diameter: the thread takes it from the edge.
  - Die: land P/4. Tap: land P/8. Both: height 0.541266 × P (5/8 H) and
    angle 60°. Inch profiles store inches, so values are written in system
    units.
- **Adding a size.** On a copy, `AddConfiguration2` plus `SetSystemValue3`
  for one configuration (`set_dimension(..., [size])`) adds a size that
  `GetConfigurationNames` lists after saving. The design table doesn't
  overwrite it.
- **Building from it.** An M1×0.25 thread from `Metric Die (MCP)` removed
  0.305 × the volume a native M2×0.4 did. ISO 68-1 predicts 0.302, so the
  two agree within 1.1%.
- **Saving.**
  - Saving a copy of the shipped profile in place shows a modal "Older
    version file … Do you still want to save?", which blocks the call
    (`save_file` falls back to a plain `Save`).
  - Opening read-only (options 1|2, silent and read-only), changing it in
    memory and calling `SaveAs3(new_path, 0, 1)` (silent) to a new file
    shows no dialog and writes the size.
- **Permissions.** BUILTIN\Users may create files in
  `%PROGRAMDATA%\SOLIDWORKS\SOLIDWORKS 2027\thread profiles`.

## Decisions

1. **Where.** The folder holding SolidWorks's profile (the
   `sw_folders.search_folders` order), so SolidWorks finds the `(MCP)`
   profile by name with no option changed.
2. **Never save over a profile.**
   - The first add opens SolidWorks's profile read-only and saves it as
     `<profile> (MCP).SLDLFP`.
   - Each later add opens the `(MCP)` file read-only, saves to a temporary
     file in the same folder, closes both, and replaces the `(MCP)` file
     with it.
   - No path shows the older-version dialog, and a failed save leaves the
     old file whole.
3. **Both profiles.** A size goes into the die and the tap profile, so
   `create_thread` takes it for either kind.
4. **The name.** The size is named as SolidWorks's profiles name sizes:
   `M1x0.25` for metric. For inch, the major diameter in inches to four
   places and the TPI, `0.0730-64`, matching `0.2500-20`.
5. **Refusals before any write.**
   - A size either profile already holds.
   - A pitch over 0.4075 × d.
   - A folder that can't be written (`os.access`).
6. **No new SolidWorks option.** No user preference is read or written
   beyond the folder lookup that already exists.

## Risks

- A SolidWorks update may change the profiles' dimension names. The tool
  reads the four names first and refuses, naming what it found, if any is
  missing.
- An `(MCP)` profile is version-specific: it is made per installed release,
  in that release's folder.
