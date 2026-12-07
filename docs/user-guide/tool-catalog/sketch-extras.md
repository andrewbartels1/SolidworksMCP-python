# Sketch Reading and Curve Tools

Read a sketch back, let SolidWorks finish defining it, and draw curves from an equation.

**Total tools in this category: 4**

---

### `list_sketch_entities`

List a sketch's lines, curves and points, and the relations and dimensions between them.

In the open sketch every entity has an `id` that the other sketch tools take, including each side of a rectangle or polygon (`part_of` names the shape). Each one's `definition` says whether it can still move. A closed sketch's entities go by SolidWorks's own names. `fixed` lists what a Fix relation holds, and `defined_by_design` is true only when the sketch is fully defined with nothing fixed.

**Prerequisite:** Active part.

**Parameters:**

| Parameter | Type | Required | Default | Description |
|-----------|------|----------|---------|-------------|
| `sketch_name` | `str` | — |  | A closed sketch's name in the tree; leave out for the open one |

**Sample call:**

```json
{}
```

---

### `sketch_fully_define`

Add the relations and dimensions the open sketch lacks, so nothing in it can move.

Add the dimensions you care about first with `add_sketch_dimension`. This adds the rest, measured from the origin, and keeps the sizes as drawn. It never adds a Fix relation; the reply's `fixed` names any that were already there.

**Prerequisite:** Active sketch edit mode

**Parameters:**

| Parameter | Type | Required | Default | Description |
|-----------|------|----------|---------|-------------|
| `relations` | `bool` | — | `true` | Add relations |
| `dimensions` | `bool` | — | `true` | Add dimensions, measured from the origin |

**Sample call:**

```json
{}
```

---

### `add_parabola`

Draw a parabola in the open sketch from its focus, vertex and two ends, in mm.

**Prerequisite:** Active sketch edit mode

**Parameters:**

| Parameter | Type | Required | Default | Description |
|-----------|------|----------|---------|-------------|
| `focus` | `list[float]` | ✓ |  | `[x, y]` of the focus |
| `vertex` | `list[float]` | ✓ |  | `[x, y]` of the vertex (the tip) |
| `start` | `list[float]` | ✓ |  | `[x, y]` of one end, on the parabola |
| `end` | `list[float]` | ✓ |  | `[x, y]` of the other end, on the parabola |

**Sample call:**

```json
{"focus": [0, 10], "vertex": [0, 0], "start": [0, 0], "end": [20, 10]}
```

---

### `add_equation_curve`

Draw a curve in the open sketch from an equation: x and y in mm as t runs over a range.

For y = f(x), leave `x` as `t`. Expressions take `t`, `pi`, numbers, `+ - * / ^`, brackets, `sin`, `cos`, `tan`, `sqrt`, `exp` and `abs`, with angles in radians. The curve is checked against its equation, so its size is right whatever the part's length unit. Draw a closed curve in two halves.

**Prerequisite:** Active sketch edit mode

**Parameters:**

| Parameter | Type | Required | Default | Description |
|-----------|------|----------|---------|-------------|
| `x` | `str` | — | `t` | x in mm |
| `y` | `str` | ✓ |  | y in mm |
| `t_start` | `float` | ✓ |  | Where t starts |
| `t_end` | `float` | ✓ |  | Where t ends |

**Sample call:**

```json
{"y": "5*sin(t/5)", "t_start": 0, "t_end": 40}
```
