## Context

The Thread feature takes the profile by name (`Type`) and a configuration
of it (`Size`). SolidWorks finds the profile in its configured Thread
Profiles folder only. The type library (`IThreadFeatureData`) also has
`DiameterOverride`/`Diameter` and `PitchOverride`/`Pitch`.

## Decisions

1. **Base size: the nearest by diameter, then by pitch**, the same order the
   refusal already uses for its "nearest" list. Every ISO metric size shares
   the 60° profile, with its depth set by the pitch, so any base works if
   SolidWorks redraws the profile from the overridden pitch.
2. **Overrides only when needed.** A size the profile holds keeps the
   current path, so threads made today come out the same.
3. **Units.** `Diameter` and `Pitch` are set in metres, like `BlindDepth`.
4. **Limit.** Minor diameter d − 1.226869·P (ISO 68-1, external) at least
   0.5·d, so P ≤ 0.4075·d. M1×0.25 (0.25·d) passes; M1×0.5 is refused.
5. **The diameter check** on the picked edge uses the asked size, as now.
6. **Live proof before trusting it.** M2×0.4 is in the profile. The live
   test builds it natively on one rod and by override (base M1.6×0.35) on
   another; the removed volumes must agree within 1%. Then an M1.4×0.3
   thread on a Ø1.4 rod is built and its removed volume compared with the
   M2×0.4 one scaled by (1.4/2)·(0.3/0.4) to within 5%.

## Risks

- SolidWorks may keep the base profile's pitch in the profile sketch and
  only change the helix. The 1% volume check catches that, and the
  fallback is the profile copy.
