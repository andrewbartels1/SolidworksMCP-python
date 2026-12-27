# Motion Analysis Tools

Springs, forces, torques and dampers on a mechanism, solved by SolidWorks's Motion Analysis. [Basic Motion](motion.md) gets them wrong, so these refuse a Basic Motion study.

**Total tools in this category: 4**

!!! warning "Experimental: back-of-the-napkin numbers"
    Treat every number from these tools as notional at best, and take it with a grain of
    salt. They are ported from another project and have never run on our SolidWorks: the
    licence we test with refuses Motion Analysis. Check a result by hand, and never sign off a real
    part on it.

They are adapted from [Anoymoboy's SolidworksMCP-python](https://github.com/Anoymoboy/SolidworksMCP-python) (MIT), with the author's agreement and with thanks. The author measured them on SolidWorks 2025. The code credits each function to the commit it comes from.

**Licence: SolidWorks Motion** (`license:motion`), which comes with SolidWorks Premium and with any Simulation package, not with Makers or Standard. Without it, `create_motion_study` with `analysis` on answers `license_missing` and makes no study. [Which licence has what](../tools-overview.md#motion-and-simulation-by-licence).

In order: `create_motion_study` with `analysis` on, any motors with `add_motion_motor`, the tools below, then `measure_motion`.

---

### `add_motion_spring`

Join two components with a linear spring in a Motion Analysis study. Then read the movement with `measure_motion`.

**Prerequisite:** A study made by `create_motion_study` with `analysis` on, and a licence with SolidWorks Motion

**Licence:** `license:motion`

**Parameters:**

| Parameter | Type | Required | Default | Description |
|-----------|------|----------|---------|-------------|
| `study` | `str` | ✓ |  | A create_motion_study study with analysis on |
| `component_a` | `str` | ✓ |  | The component at one end |
| `face_point_a` | `list[float]` | ✓ |  | [x, y, z] in mm on its face, in the component's own coordinates |
| `component_b` | `str` | ✓ |  | The component at the other end |
| `face_point_b` | `list[float]` | ✓ |  | [x, y, z] in mm on its face, in the component's own coordinates |
| `stiffness_n_mm` | `float` | ✓ |  | Stiffness, N/mm |
| `free_length_mm` | `float` | ✓ |  | Length with no force in it, mm; shorter than the gap pulls |

**Sample call:**

```json
{"study": "Bounce", "component_a": "base-1", "face_point_a": [0, 0, 10], "component_b": "mass-1", "face_point_b": [0, 0, 0], "stiffness_n_mm": 2, "free_length_mm": 50}
```

---

### `add_motion_force`

Push or pull a component with a steady force in a Motion Analysis study. Then read the movement with `measure_motion`: with nothing in the way it should be force times time squared over twice the mass.

**Prerequisite:** A study made by `create_motion_study` with `analysis` on, and a licence with SolidWorks Motion

**Licence:** `license:motion`

**Parameters:**

| Parameter | Type | Required | Default | Description |
|-----------|------|----------|---------|-------------|
| `study` | `str` | ✓ |  | A create_motion_study study with analysis on |
| `component` | `str` | ✓ |  | The component it acts on |
| `face_point` | `list[float]` | ✓ |  | [x, y, z] in mm on its flat face, in the component's own coordinates |
| `force_n` | `float` | ✓ |  | N out of the face; negative pushes into it |

**Sample call:**

```json
{"study": "Push", "component": "block-1", "face_point": [0, 0, 10], "force_n": -25}
```

---

### `add_motion_torque`

Turn a component with a steady torque in a Motion Analysis study. It turns about the cylindrical face's axis; for a set speed use `add_motion_motor`.

**Prerequisite:** A study made by `create_motion_study` with `analysis` on, and a licence with SolidWorks Motion

**Licence:** `license:motion`

**Parameters:**

| Parameter | Type | Required | Default | Description |
|-----------|------|----------|---------|-------------|
| `study` | `str` | ✓ |  | A create_motion_study study with analysis on |
| `component` | `str` | ✓ |  | The component it acts on |
| `face_point` | `list[float]` | ✓ |  | [x, y, z] in mm on its cylindrical face, in the component's own coordinates |
| `torque_n_m` | `float` | ✓ |  | N.m; negative turns the other way |

**Sample call:**

```json
{"study": "Spin up", "component": "wheel-1", "face_point": [20, 0, 2], "torque_n_m": 0.5}
```

---

### `add_motion_damper`

Slow two components' movement with a linear damper in a Motion Analysis study. Its force grows with their speed towards each other.

**Prerequisite:** A study made by `create_motion_study` with `analysis` on, and a licence with SolidWorks Motion

**Licence:** `license:motion`

**Parameters:**

| Parameter | Type | Required | Default | Description |
|-----------|------|----------|---------|-------------|
| `study` | `str` | ✓ |  | A create_motion_study study with analysis on |
| `component_a` | `str` | ✓ |  | The component at one end |
| `face_point_a` | `list[float]` | ✓ |  | [x, y, z] in mm on its face, in the component's own coordinates |
| `component_b` | `str` | ✓ |  | The component at the other end |
| `face_point_b` | `list[float]` | ✓ |  | [x, y, z] in mm on its face, in the component's own coordinates |
| `damping_n_s_mm` | `float` | ✓ |  | N for each mm/s of closing speed |

**Sample call:**

```json
{"study": "Bounce", "component_a": "base-1", "face_point_a": [0, 0, 10], "component_b": "mass-1", "face_point_b": [0, 0, 0], "damping_n_s_mm": 0.05}
```
