# Motion Tools

Move a mechanism and see where its parts go: a wheel on a motor, a slide, a part that falls. The parts move as their mates allow.

**Total tools in this category: 3**

**Licence: any, Makers included** (`license:any`). These use SolidWorks's Basic Motion, which every licence has. Checked against hand values on SolidWorks 2027:

| Feature | In Basic Motion |
|---------|-----------------|
| Gravity, rotary and linear motors | Right, within 0.5% |
| Swinging motors | A constant offset of about 2% of the swing at 1 Hz, more when faster |
| A motor relative to a moving part | The right speed, but it starts up to a step (1/16 s) late |
| Springs, forces, torques, dampers | Wrong or ignored: they need [Motion Analysis](motion-analysis.md) |

[Motion Analysis](motion-analysis.md) and [stress studies](simulation.md) need licences above Makers and Standard, and their tools are experimental: [which licence has what](../tools-overview.md#motion-and-simulation-by-licence).

---

### `create_motion_study`

Add a motion study to the open assembly. Fixed components stay where they are; the rest move with gravity and motors.

**Prerequisite:** An open assembly

**Parameters:**

| Parameter | Type | Required | Default | Description |
|-----------|------|----------|---------|-------------|
| `name` | `str` | ✓ |  | The new study's name |
| `duration_s` | `float` | — | `1` | Length in seconds, 0.1 to 30; it solves in real time |
| `gravity` | `str` | — |  | Assembly axis things fall along: -x, +x, -y, +y, -z or +z; none when omitted |
| `analysis` | `bool` | — | `False` | Motion Analysis, for springs, forces, torques and dampers; needs SolidWorks Motion, and its numbers are notional at best |

**Sample call:**

```json
{"name": "Spin", "duration_s": 1, "gravity": "-y"}
```

---

### `add_motion_motor`

Drive a component by a point on its face. A rotary motor needs a cylindrical face and turns about it; a linear one needs a flat face and moves along its normal.

**Prerequisite:** A study from `create_motion_study`; a component that isn't fixed

**Parameters:**

| Parameter | Type | Required | Default | Description |
|-----------|------|----------|---------|-------------|
| `study` | `str` | ✓ |  | The motion study |
| `component` | `str` | ✓ |  | The component to drive, e.g. `wheel-1` |
| `face_point` | `list[float]` | ✓ |  | [x, y, z] in mm on its face, in the component's own coordinates |
| `motor_type` | `str` | — | `rotary` | rotary or linear |
| `motion` | `str` | — | `constant` | constant, distance (then held) or oscillating |
| `speed` | `float` | — |  | constant: rpm (at most 400) or mm/s; negative reverses |
| `distance` | `float` | — |  | distance and oscillating: degrees or mm from the start; negative reverses |
| `start_s` | `float` | — | `0` | distance: when it starts |
| `duration_s` | `float` | — |  | distance: how long it takes |
| `frequency_hz` | `float` | — |  | oscillating: swings a second, at most 2 |
| `relative_to` | `str` | — |  | The component the motion is relative to; if that one moves too, this starts up to 1/16 s late |

**Sample call:**

```json
{"study": "Spin", "component": "wheel-1", "face_point": [20, 0, 2], "speed": 60}
```

---

### `measure_motion`

Solve the study and return where each component went: displacement, path length, rotation about its axis, and up to `samples` frames of position and rotation. SolidWorks keeps 16 frames a second (25 in Motion Analysis).

**Prerequisite:** A study from `create_motion_study`

**Parameters:**

| Parameter | Type | Required | Default | Description |
|-----------|------|----------|---------|-------------|
| `study` | `str` | ✓ |  | The motion study |
| `components` | `list[str]` | ✓ |  | Components to follow, as `list_components` names them |
| `point` | `list[float]` | — | `[0, 0, 0]` | The point followed on each, in its own coordinates |
| `samples` | `int` | — | `20` | Most frames to return for each, 2 to 500 |

**Sample call:**

```json
{"study": "Spin", "components": ["wheel-1", "disc-3"], "samples": 5}
```

---

## Three samples to try

Each is a live test, `tests/live/test_live_sw_motion.py`, checked against the hand value.

1. **A wheel and a falling disc.** "Make a 40 mm disc and put three in an assembly: one fixed, one hinged to it, one loose. Turn the hinged one at 60 rpm for a second with gravity on. How far does each go?" By hand: 360 degrees, and 4,903 mm.
2. **A slide.** "Mate a block so it only slides along another. Move it 20 mm in half a second and hold it, then swing it 10 mm back and forth." By hand: a smooth ramp to 20 mm; back at the start after each second.
3. **A crank and piston.** "Build a crank with a 20 mm throw, a 60 mm rod and a piston in line with the crank. Turn the crank at 60 rpm and plot the piston." By hand: 20 cos a + sqrt(60² − (20 sin a)²) mm from the crank's axis. [See it move](../../demos.md#crank-piston).

---

The motor options and the way frames are read are adapted from [Anoymoboy's SolidworksMCP-python](https://github.com/Anoymoboy/SolidworksMCP-python) (MIT), with thanks.
