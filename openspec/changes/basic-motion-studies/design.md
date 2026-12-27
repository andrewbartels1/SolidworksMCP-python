## Context

Measured on SolidWorks 2027 SP0 on 2026-12-26, with no add-in loaded, against hand values:

| Feature | Basic Motion |
| --- | --- |
| Gravity | right: 4,907 mm fallen after 1 s, 4,903 by hand |
| Rotary and linear motor, constant speed and distance | right, within 0.02% |
| Oscillating motor | a constant offset of about half the first step: 0.19 mm on 10 mm at 1 Hz |
| Linear spring | wrong: it swings 1.4 times too slowly |
| Force, damper | added without complaint, then ignored |

`StudyType` set to 4 (Motion Analysis) stays at 1 without its licence, and loading the
add-in raises "SOLIDWORKS Motion authorization failed".

## Decisions

- **Only what solves correctly.** A force that is accepted and ignored is worse than no
  tool. Springs, forces, torques and dampers wait for someone with Motion Analysis.
- **Three tools, results from the run.** `measure_motion` returns the positions, so
  nothing can be read from a study that was never solved or is out of date.
- **Wait for the solve.** `Calculate` returns True at once and SolidWorks then solves in
  real time; `IsPlaying` is True until it ends. Positions read before that are from random
  frames. The wait is bounded, and a study is at most 30 s because it takes that long.
- **16 steps a second.** Basic Motion stores one frame every 1/16 s whatever
  `SetFrameRate` says, and `SetTime` goes to the frame at or before the time. So a rotary
  speed is at most 400 rpm (150 degrees a step; past 180 the turn can't be counted) and an
  oscillation at most 2 Hz.
- **A new study every time.** A name already in use is refused: adding gravity to an old
  study would leave two.
- **Rotation is right-handed** about the axis reported with it.

## Risks

- A study made by hand can hold springs or forces that Basic Motion gets wrong.
  `measure_motion` therefore only runs Basic Motion studies, and the docs say what
  is left out.
