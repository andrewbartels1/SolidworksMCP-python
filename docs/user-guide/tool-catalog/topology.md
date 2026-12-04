# Face and Edge Tools

List a part's faces and edges by what they are, cast a ray through it, select by id, and show points on it.

> **Prerequisite:** an open part with a solid body.

**Total tools in this category: 5**

Every face and edge comes with an id: `F3`, `E7`. Wherever a tool takes a `face_point` or an `edge_point`, it also takes that id as `face_id` or `edge_id`, so there is no need to work out a point on the face. `add_fillet` and `add_chamfer` take ids in `edge_names`; a face's id there means every edge round it.

An id keeps naming the same face or edge after later features, a rebuild, a cut into it, or a Save As. It is refused, with the reason, when the face or edge:

- was cut away;
- belongs to a suppressed or rolled-back feature;
- was split in two, and the piece SolidWorks offers no longer holds the `point_mm` it was listed with (the server won't guess);
- is in another document.

List again to get current ids. Ids last for the server's session. `create_hole` still takes a point, because the point is where the hole goes.

---

### `list_faces`

List the active part's faces, with their type, size, position and role.

`type` is `plane`, `cylinder`, `cone`, `sphere`, `torus` or `freeform`. A round face's `role` says whether it is a `hole`, a `boss` or a `fillet`. A spline face that is really a plane or a cylinder is listed as one, with `fitted: true`; any other curved face, including a spline extruded straight, is `freeform` and gets a `curvature` summary: its `shape` is `ridge` or `valley` when it bends one way only, and `min_radius_mm` is its tightest radius.

**Prerequisite:** Active part.

**Parameters:**

| Parameter | Type | Required | Default | Description |
|-----------|------|----------|---------|-------------|
| `body` | `str` | — |  | One body's, as list_bodies names it |
| `type` | `str` | — |  | Only this type of face |
| `side` | `str` | — |  | Only flat faces facing this way: `top`, `bottom`, `left`, `right`, `front`, `back`, or `+y` and so on |
| `limit` | `int` | — | `200` | The most to list |

**Sample call:**

```json
{"side": "top"}
```

---

### `list_edges`

List the active part's edges, or one face's, with their curve, length and the angle between their faces.

`convexity` is `convex` for an outside edge, `concave` for an inside corner and `smooth` where the faces meet tangent. `dihedral_deg` is the angle inside the material: 90 on a block's edge, 270 in a slot's corner.

**Prerequisite:** Active part.

**Parameters:**

| Parameter | Type | Required | Default | Description |
|-----------|------|----------|---------|-------------|
| `face` | `str` | — |  | A face's id: only its edges |
| `curve` | `str` | — |  | `line`, `circle`, `ellipse` or `other` |
| `convexity` | `str` | — |  | `convex`, `concave` or `smooth` |
| `limit` | `int` | — | `200` | The most to list |

**Sample call:**

```json
{"face": "F3", "convexity": "convex"}
```

---

### `list_ray_hits`

List where a straight line through the active part goes in and out, nearest first.

The gap between going in and coming out is the wall's thickness there. No hit is an empty list, not an error.

**Prerequisite:** Active part.

**Parameters:**

| Parameter | Type | Required | Default | Description |
|-----------|------|----------|---------|-------------|
| `origin` | `list[float]` | ✅ |  | [x, y, z] in mm where the ray starts |
| `direction` | `list[float]` | ✅ |  | [x, y, z], any length but zero |

**Sample call:**

```json
{"origin": [5, 50, 5], "direction": [0, -1, 0]}
```

---

### `set_selection`

Select faces and edges of the active part by id, or clear the selection.

If any id can't be resolved, the selection stays as it was.

**Prerequisite:** Active part.

**Parameters:**

| Parameter | Type | Required | Default | Description |
|-----------|------|----------|---------|-------------|
| `ids` | `list[str]` | — | `[]` | Face and edge ids, e.g. ['E3', 'E7'] |
| `append` | `bool` | — | `false` | Add to the selection instead of replacing it |
| `clear` | `bool` | — | `false` | Clear the selection; give no ids |

**Sample call:**

```json
{"ids": ["E3", "E7"]}
```

---

### `set_point_marks`

Show coloured marks on the active part, so you can confirm which face, edge or point is meant, or remove them.

| Colour | What it marks |
|--------|---------------|
| Blue | a face |
| Yellow | an edge's ends |
| Green | a circle's or an arc's centre |
| Red | a point given in `points` |

The marks don't change the part: they aren't in the feature tree, aren't saved and can't be selected. They stay visible when the part's body is hidden, until you clear them.

**Prerequisite:** Active part.

**Parameters:**

| Parameter | Type | Required | Default | Description |
|-----------|------|----------|---------|-------------|
| `ids` | `list[str]` | — | `[]` | Face and edge ids, e.g. ['F3', 'E7'] |
| `points` | `list[list[float]]` | — | `[]` | Points to mark, each [x, y, z] in mm |
| `append` | `bool` | — | `false` | Keep the marks already shown |
| `clear` | `bool` | — | `false` | Remove the marks; give no ids or points |

**Sample call:**

```json
{"ids": ["F3", "E7"], "points": [[0, 10, 0]]}
```
