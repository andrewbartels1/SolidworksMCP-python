# Cut, Dome and Face Tools

Cut by revolving or lofting, dome a face, or delete faces. Each one is checked by the part's volume and undone if it did nothing.

**Total tools in this category: 4**

---

### `create_cut_revolve`

Turn a closed sketch about an axis to remove material (Insert > Cut > Revolve). Use it for O-ring grooves, undercuts and conical seats.

**Prerequisite:** An open part with a solid the sketch overlaps

**Parameters:**

| Parameter | Type | Required | Default | Description |
|-----------|------|----------|---------|-------------|
| `sketch_name` | `str` | — |  | The closed sketch to turn; default the last closed |
| `axis_entity` | `str` | — |  | A line's id from add_centerline or add_line, or a reference axis's name; default the sketch's centreline |
| `angle` | `float` | — | `360` | Degrees to turn |
| `reverse_direction` | `bool` | — | `false` | Turn the other way |

**Sample call:**

```json
{}
```

---

### `create_cut_loft`

Loft through two or more closed sketches to remove material (Insert > Cut > Loft), such as a funnel.

**Prerequisite:** An open part with a solid, and each profile on its own plane

**Parameters:**

| Parameter | Type | Required | Default | Description |
|-----------|------|----------|---------|-------------|
| `profiles` | `list[str]` | ✓ |  | Closed sketches' names, in order |
| `guide_curves` | `list[str]` | — | `[]` | Sketches or curves the sides follow |

**Sample call:**

```json
{"profiles": ["Sketch2", "Sketch3"]}
```

---

### `add_dome`

Raise a face into a smooth cap, or sink it with `concave`.

**Prerequisite:** An open part with a solid

**Parameters:**

| Parameter | Type | Required | Default | Description |
|-----------|------|----------|---------|-------------|
| `face_point` | `list[float]` | one of |  | `[x, y, z]` in mm, a point on the face |
| `face_id` | `str` | one of |  | Its id from list_faces |
| `height` | `float` | ✓ |  | The dome's height, mm |
| `concave` | `bool` | — | `false` | Into the part, removing material |
| `elliptical` | `bool` | — | `false` | Half an ellipsoid, upright at the face's edge |

**Sample call:**

```json
{"face_id": "F3", "height": 4}
```

---

### `delete_faces`

Delete faces and close the gap, such as to remove a hole or a fillet from an imported part. Name every face of what you are removing. For a feature in the tree, use `delete_feature` instead.

**Prerequisite:** An open part with a solid

**Parameters:**

| Parameter | Type | Required | Default | Description |
|-----------|------|----------|---------|-------------|
| `faces` | `list[str]` | ✓ |  | Face ids from list_faces |
| `fill` | `bool` | — | `false` | Fill the gap with one new face, instead of extending the faces around it |

**Sample call:**

```json
{"faces": ["F7"]}
```
