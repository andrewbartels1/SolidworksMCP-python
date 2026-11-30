## Context

Motivation: see proposal.md. Research and the user's decisions:
`openspec/research/modelled-threads.md` (decisions 1-7).

**Probe (SolidWorks 2026 SP4, 2026-11-28; scratch parts, closed unsaved):**

- The profiles are `.SLDLFP` files in the folder
  `GetUserPreferenceStringValue(swFileLocationsThreadProfiles = 107)` names
  (`C:\ProgramData\SOLIDWORKS\SOLIDWORKS 2026\Thread Profiles`): Metric Die,
  Metric Tap (69 sizes each, `M1.2x0.25` ... ), Inch Die, Inch Tap (63,
  `#0-80` ... ), SP4xx Bottle. Each size is a configuration, read without
  opening the file by `ISldWorks.GetConfigurationNames(path)`.
- `IFeatureManager.CreateDefinition(swFmSweepThread = 87)` gives an
  `IThreadFeatureData`; `InitializeThreadData()`; set `Edge` (the circular
  edge picked with `SelectByID2(..., "EDGE", ...)` and read with
  `GetSelectedObject6`), `Type` (the profile's name, e.g. "Metric Die";
  SolidWorks resolves the file), `Size` (a configuration name),
  `ThreadMethod` 0 (cut), `EndCondition` 0 (blind), `BlindDepth` (m);
  `CreateFeature(data)` gives "Thread1" (type `SweepThread`).
- A die M10x1.5 on a Ø10 rod, 20 mm: 2,356.2 -> 2,088.2 mm³. A tap M10x1.5
  in a Ø8.5 hole, 15 mm: 16,865.1 -> 16,712.5 mm³ (SolidWorks set the
  diameter to 8.5 mm itself). Both pictures show the thread.
- The Hole Wizard library has no M1 or M1.4 coarse rows; the profiles have
  `M1.2x0.25` and `M1.4x0.3` but no M1. Sizes come from the profiles: they
  are what the feature accepts.

## Goals / Non-Goals

**Goals:** standard sizes read from SolidWorks; external and internal
threads; depth and runout reported by the agreed rules; checked before and
measured after.

**Non-Goals:**
- DIN 76-1 Forms C and D (internal undercuts) and the short and long
  runouts x2 and x3 as geometry; the fade uses x1.
- Extruded (added) threads, multiple starts, offsets, the Bottle profile.
- Other standards (DIN, JIS ...) and pipe threads.
- Threads in assemblies.

## Decisions

1. **Sizes from the profiles, not the Hole Wizard.** The profiles' sizes
   are what the Thread feature accepts; listing anything else would offer
   sizes that fail.
2. **Coarse or fine from the list itself.** At one diameter, the coarsest
   pitch listed is `coarse`, the others `fine`, a lone one `only`. This is
   true to the list without a separate table (`#0-80` is UNF only and is
   reported `only`, not coarse).
3. **Diameters.** Metric: the number after M. Inch: a number size `#N` is
   0.060 + 0.013 N in (ASME B1.1 numbered sizes); a fraction is itself;
   both in mm.
4. **Depth.** ISO 68-1 basic depth of engagement H1 = 5/8 H, H = √3/2 P,
   so 0.541266 P. The same 60° profile serves inch threads.
5. **Runout.** ISO 3508: normal 2.5P (default), short 1.25P, rounded to
   0.01 mm. Inch: the same rule on P = 25.4/TPI, with `runout_basis` saying
   it is a reasoned default (decision 6).
6. **Diameter check.** External: the edge's diameter within one pitch of
   the nominal. Internal: within one pitch of nominal − P (about the tap
   drill). Outside, refused before building, naming both diameters.
7. **Measured.** Through `_measured(direction=-1)`: no change or added
   material deletes the feature and fails.

## The runout, modelled (added after the user's review, 2026-11-28)

The user asked for the runout as geometry, packaged as steps, after two
videos (a Thread feature's end swept out along a tangent arc; a swept thread
ended with a boundary to a point) and DIN 76-1 for the dimensions.

**Probe (SolidWorks 2026 SP4, 2026-11-28; an M6x1.0 thread 12 mm on a 6 mm
rod):** the Thread feature has five faces; two are planar, one at each end
of the groove (0.304 mm², normal along the helix's tangent, out of the
material into the groove). A 3D sketch arc from the end face's centre,
tangent to the helix and rising out of the material, swept as a cut with
the end face as the profile (mark 1) and the sketch as the path (mark 4,
`InsertCutSwept5`) removed 0.26 mm³ and left the groove tapering to
nothing. A DIN 76-1 Form A profile (dg 4.4, g2 3.5, r 0.5, 30° flank)
sketched on the Front Plane and revolved as a cut (`FeatureRevolve2`,
IsCut) about a centreline on the axis removed 19.8 mm³.

8. **Two runouts.** `fade` is the videos' method: it works on any thread
   the Thread feature makes (external, internal, metric, inch).
   `undercut_a` / `undercut_b` are DIN 76-1's external undercuts, so
   external metric only.
9. **Dimensions from DIN 76-1:2025-10 Table 1.** The table is copied as
   published (zencnc.com's transcription, checked against the rounding
   note), not computed from the factors (g2 ≈ 3.5P / 2.5P, r ≈ 0.5P,
   x1 ≈ 2.5P), which differ by rounding.
10. **The fade's arc.** Its length is x1; it rises 1.1 times the basic depth
    so the cut leaves the material, so the radius is (x1² + h²) / 2h and
    the arc turns asin(x1 / R). It starts at the end face's centre,
    tangent to the helix (the face's inward normal tipped by the lead
    angle), and rises away from the axis for an external thread, towards
    it for an internal one.
11. **Where the undercut goes.** Its shoulder side is at the thread's end
    (`length` from the start edge) and it reaches g2 back along the thread,
    so the Thread feature's square end lies inside the groove; the full
    thread is `length` − g2. `length` is therefore the distance to the
    shoulder.
12. **The undercut's plane.** It is sketched on the Front, Top or Right
    Plane, whichever holds the thread's axis; otherwise it is refused (a
    plane through any axis is a later step).

## The lead-in (added after the user's demo review, 2026-11-29)

The user saw the runout at the collar and asked how the bolt would start
in a nut. The runout belongs at the shoulder (DIN 76-1); what starts a bolt
is the chamfered end of ISO 4753. Asked, the user chose a lead-in option
on `create_thread`.

13. **The chamfer's size.** ISO 4753's table is paywalled; the usual reading
    of its chamfered end is 45° to a diameter just under the minor
    diameter. The end diameter is d3 = d − 1.22687P (ISO 724) rounded down
    to 0.1 mm (M6: 4.7 mm, so 0.65 mm long); the reply calls it a reasoned
    default on ISO 4753's form.
14. **How it is made.** A triangle on the main plane holding the axis,
    revolved as a cut about the axis, like the undercut: robust where the
    thread's groove has broken the end edge, which a Chamfer feature would
    need whole. It runs 0.5 mm past the end face and the major diameter so
    no skin is left. It is made last, after the runout (edge treatments go
    last).
15. **External only.** An internal thread's lead-in is a countersink, which
    `create_hole` already makes; `lead_in` on an internal thread is
    refused.

## The thread's start (added after the user's demo review, 2026-11-30)

The user's screenshot showed the thread's groove starting at the end face
in a flat-ended pocket, a "box" no real bolt has. The user's reference
part (a countersunk M6x30 bolt) starts its Thread feature 2 mm outside the
bolt (`Offset` on, 2 mm, reversed), so the groove runs out through the end
face, then chamfers the tip 0.5 mm x 45° last.

16. **Start two pitches outside.** Every thread is offset 2P out past its
    edge (`Offset`, `OffsetDistance` 2P, `ReverseOffset`), the die or tap
    starting in the air. Probed on SolidWorks 2026 (M6, 12 mm from y 25):
    no offset ends the full thread at y 13; reversed offset with
    `MaintainThreadLength` off ends it at y 15 (the 2 mm comes off the
    threaded length); with it on, at y 13. So `MaintainThreadLength` is on
    and `length` keeps its meaning, from the edge: the runout, undercut,
    turns and lead-in are unchanged. `_end_face` already picks the far end
    cap, which the offset leaves alone.

## The fade, as the user's video makes it (added 2026-11-30)

The user asked that `fade` be exactly the method of a video ("How to make
the end and start of this thread in Solidworks", Dr. Faust). Read frame by
frame: a Ø40 rod, chamfered 5 x 45° at its tip; a Thread feature M39x4 from
the chamfered edge, offset out past it, blind 50 mm; a 3D sketch of one
line from the thread's end face's outer corner, made tangent to the
thread's helical edge; a sketch on the end face converting its profile;
a Cut-Extrude of that profile with the line as its direction, blind
100 mm. The straight cut leaves the round rod, so the groove tapers to a
point.

17. **The tangent fade.** On an external thread `fade` sweeps the end face
    as a cut along a straight 3D-sketch line from the face's middle, along
    the helix's tangent there (the direction the arc of decision 10
    started in), as long as the rod's diameter. Sweeping a planar profile
    along a straight line is the video's extrusion along that line, and
    reuses the swept cut probed for decision 10. The groove runs out where
    the line's deepest point leaves the rod: sqrt(r² − (r − h)²), r the
    edge's radius and h the basic depth (M6: 1.72 mm); the reply gives it
    as `length_mm`, with `method` `tangent` and the path's length.
18. **Internal threads keep the arc.** In a hole a straight tangent runs
    into the wall instead of leaving it, so an internal `fade` stays the
    arc of decision 10, turning towards the axis over x1 (`method` `arc`).
