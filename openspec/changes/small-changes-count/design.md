## Context

SolidWorks returns a feature object from several calls even when nothing was built, so
the tools read the volume before and after and refuse a result that didn't change.

## Decisions

**A volume limit at rounding level, not face counts.** The report suggested an absolute
tolerance or face counts as a second signal. Reading an unchanged body twice gives the
same number, so the only thing the limit has to absorb is rounding; one part in ten
million does that and still sees a 6 mm hole in a cubic metre. Counting faces would add
a COM read to every feature for no case the volume misses.

**A share of the volume, not a fixed number of mm³.** Rounding grows with the volume.
A fixed 1e-6 mm³ only takes over on parts too small for the share to mean anything.

**Two rules, not one.** "Did this do something?" needs a tight limit; "did this leave
the volume alone?" needs a loose one. They used to share a constant, which is how a
tolerance meant for the second question came to answer the first.

## Risks

- A no-op whose volume SolidWorks reports slightly differently the second time would now
  pass. `add_fillet` has run at this limit without that showing up. The live test in
  tasks.md checks a combine that misses, a mirror onto itself and their small real
  counterparts.
