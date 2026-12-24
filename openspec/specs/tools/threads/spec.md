# tools/threads Specification

## Purpose
TBD - created by archiving change modelled-threads. Update Purpose after archive.
## Requirements
### Requirement: The standard sizes SolidWorks holds
`list_thread_sizes` SHALL take `standard` (`metric` or `inch`) and list the
sizes of SolidWorks's own Die thread profile for it, read from the Thread
Profiles folder SolidWorks names. Each entry SHALL give `size` (the name
`create_thread` takes, e.g. `M6x1.0` or `1/4-20`), `diameter_mm`,
`pitch_mm` (and `tpi` for inch), `pitch_class` (`coarse` for the coarsest
pitch listed at that diameter when there are several, `fine` for the
others, `only` when there is one), `basic_depth_mm` (ISO 68-1: 5/8 of the
fundamental triangle, 0.541266 × P) and `runout_mm` with its normal (2.5P)
and short (1.25P) values (ISO 3508). The reply SHALL say where the runout
rule comes from (`runout_basis`): ISO 3508 for metric, the ISO 3508 rule on
the inch pitch (1/TPI) for inch.

#### Scenario: Metric sizes
- **WHEN** it is called with `standard` `metric`
- **THEN** `M6x1.0` is listed with `pitch_mm` 1.0, `pitch_class` `coarse`
  and `runout_mm` normal 2.5 and short 1.25, and `M10x1.25` with
  `pitch_class` `fine`

### Requirement: A modelled thread
`create_thread` SHALL take `kind` (`external` or `internal`), `standard`,
`size`, `edge_point` (`[x, y, z]` mm on the circular edge where the thread
starts), `length` (mm) and `hand` (`right`, the default, or `left`), and
SHALL make SolidWorks's Thread feature with the Die profile for an external
thread or the Tap profile for an internal one, cutting the thread. The
reply SHALL give the feature's `name`, the size, its pitch and depth, the
runout, and the volume before, after and removed.

The thread SHALL start two pitches outside the part, the way a die or tap
starts in the air, so its groove runs out through the end face (or the
hole's opening) instead of starting in a flat-ended pocket there; `length`
SHALL still be the full thread's length measured from the edge.

#### Scenario: An M6 external thread
- **WHEN** a 6 mm rod's top edge is picked and `create_thread` is called
  with `kind` external, `size` `M6x1.0` and `length` 12
- **THEN** a Thread feature is made, the part loses volume, and the reply
  gives `pitch_mm` 1.0 and `runout_mm` 2.5

#### Scenario: The groove runs out through the end face
- **WHEN** an M6x1.0 thread is cut 12 mm from a rod's top edge
- **THEN** the Thread feature is offset 2 mm (two pitches) out past the
  edge, with its length kept, so the full thread still ends 12 mm from
  the end face

### Requirement: Refused before anything is built
`create_thread` SHALL fail with `invalid_input`, changing nothing, when the
size isn't one the profile holds (the message names the nearest sizes),
the point is on no edge or on one that isn't circular, or the edge's
diameter doesn't suit the size: an external thread's cylinder within one
pitch of the nominal diameter, an internal thread's hole within one pitch
of the tap drill (nominal minus one pitch).

#### Scenario: The wrong size for the rod
- **WHEN** `M10x1.5` is asked for on a 6 mm rod
- **THEN** it fails with `invalid_input`, saying the edge is 6 mm and the
  size wants about 10 mm

### Requirement: A thread that cuts nothing is undone
A Thread feature that leaves the volume unchanged, or adds material, SHALL
be deleted and the call SHALL fail with `feature_not_built`.

#### Scenario: Nothing cut
- **WHEN** SolidWorks makes the feature but the volume is unchanged
- **THEN** the feature is deleted and the call fails

### Requirement: The thread's runout, modelled
`create_thread` SHALL take `runout`: `none` (the default), `fade`,
`undercut_a` or `undercut_b`. With `fade` on an external thread the
Thread feature's end face SHALL be swept as a cut straight along the
helix's tangent at the thread's end, out past the rod: the line leaves the
round rod, so the groove gets shallower until it runs out, over
sqrt(r² − (r − h)²) for the rod's radius r and the basic depth h (M6:
1.72 mm). On an internal thread a straight line would run into the hole's
wall, so its end face SHALL be swept along an arc tangent to the helix
that turns towards the axis and leaves the material over DIN 76-1's
normal runout x1 (2.5P where the table has no row). With `undercut_a` or `undercut_b` an external
metric thread SHALL end in a DIN 76-1 Form A or Form B undercut: a revolved
groove at the thread's end, of diameter dg, width g2, a 30° flank on the
thread side and the radius r at the shoulder, from DIN 76-1 Table 1 for the
pitch. The reply SHALL give `runout` with the style, its dimensions, the
feature it made and the volume it removed. An undercut on an internal or an
inch thread, a pitch the table has no row for, an undercut wider than the
thread, or an axis that no main plane holds SHALL fail with `invalid_input`
before anything is built.

#### Scenario: A faded M6 thread
- **WHEN** `create_thread` cuts M6x1.0 12 mm on a 6 mm rod with `runout`
  `fade`
- **THEN** the end face is swept straight along the helix's tangent, the
  groove fades out over 1.72 mm, and the reply gives `method` `tangent`,
  the fade's length and the volume it removed

#### Scenario: A faded tapped hole
- **WHEN** `create_thread` cuts an internal M6x1.0 with `runout` `fade`
- **THEN** the end face is swept along an arc towards the axis over 2.5 mm
  and the reply gives `method` `arc`

#### Scenario: A DIN 76-1 Form A undercut
- **WHEN** `create_thread` cuts M6x1.0 12 mm with `runout` `undercut_a`
- **THEN** the thread ends in a groove of diameter 4.4 mm and width 3.5 mm
  with r 0.5 mm, and the reply gives those dimensions

#### Scenario: An undercut on a tapped hole
- **WHEN** `create_thread` is asked for an internal thread with `runout`
  `undercut_a`
- **THEN** it fails with `invalid_input` and nothing is built

### Requirement: A lead-in at the thread's start
`create_thread` SHALL take `lead_in` (default false). With it, an external
thread's start SHALL be chamfered the way ISO 4753's chamfered end is: 45°
from the end face down to an end diameter just under the minor diameter
(d3 = d − 1.22687P, ISO 724, rounded down to 0.1 mm), revolved as a cut
after the thread and its runout, so the chamfer is the last feature. The
reply SHALL give `lead_in` with the basis, the end diameter, the chamfer's
length, the features it made and the volume it removed. The runout stays
at the other end, at the shoulder. A lead-in on an internal thread, or on
an axis no main plane holds, SHALL fail with `invalid_input` before
anything is built; if SolidWorks builds no lead-in, the thread and its
runout SHALL be removed too.

#### Scenario: An M6 bolt that starts in a nut
- **WHEN** `create_thread` cuts M6x1.0 to a collar with `runout`
  `undercut_a` and `lead_in` true
- **THEN** the free end is chamfered 45° to 4.7 mm (0.65 mm long) and the
  undercut stays at the collar

#### Scenario: A lead-in in a tapped hole
- **WHEN** `create_thread` is asked for an internal thread with `lead_in`
- **THEN** it fails with `invalid_input` and nothing is built

### Requirement: A thread size the profiles don't hold can be added

`add_thread_size` SHALL take `standard` (`metric` or `inch`) and `size` as
diameter and pitch (`M1x0.25`, `0.073-64`). It SHALL add that size to the
server's own die and tap profiles, `<profile> (MCP).SLDLFP`, in the folder
that holds SolidWorks's profile. The size SHALL be a configuration whose
`ThreadProfile` sketch is sized from ISO 68-1: pitch P, height
0.541266 × P, land P/4 for the die and P/8 for the tap, and angle 60°.

SolidWorks's own profile files SHALL never be written. The tool SHALL refuse,
writing nothing, a size SolidWorks's profiles already hold, a pitch whose
minor diameter (d − 1.226869 × P) is under half the major, or a folder it
can't write. `list_thread_sizes` SHALL list added sizes with `added: true`,
and `create_thread` SHALL build an added size from the `(MCP)` profile.

#### Scenario: M1 added and cut

- **WHEN** `add_thread_size` adds `M1x0.25` and `create_thread` cuts it on a Ø1 mm rod
- **THEN** the thread is built from `Metric Die (MCP)`, and the volume it removes, relative to a native M2x0.4, is within 3% of ISO 68-1's ratio

#### Scenario: A size SolidWorks holds

- **WHEN** `add_thread_size` is asked for `M6x1.0`
- **THEN** it is refused, saying SolidWorks already holds it, and no file is written

