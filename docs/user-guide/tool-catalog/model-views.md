# Model View Tools

Choose how the model is shown: which way it faces, how it is drawn, and whether it is cut open. None of these tools changes the geometry.

**Total tools in this category: 4**

---

### `get_model_view`

Read the display mode, the saved views and the display states.

**Prerequisite:** An open part or assembly

**Parameters:** None

**Sample call:**

```json
{}
```

---

### `set_model_view`

Turn the model, choose how it is drawn, zoom to faces or edges, and save the view. Give at least one. For a close-up picture, follow it with `export_image` using `current` and `keep_zoom`.

**Prerequisite:** An open part or assembly

**Parameters:**

| Parameter | Type | Required | Default | Description |
|-----------|------|----------|---------|-------------|
| `orientation` | `str` | — |  | front, back, left, right, top, bottom, isometric, trimetric, dimetric, or a saved view's name |
| `display_mode` | `str` | — |  | wireframe, hidden_lines_removed, hidden_lines_visible, shaded or shaded_with_edges |
| `zoom_to` | `list[str]` | — | `[]` | Ids from list_faces or list_edges to fill the window with |
| `save_as` | `str` | — |  | Save the view under this new name |

**Sample call:**

```json
{"orientation": "top", "zoom_to": ["F3"], "save_as": "Hole"}
```

---

### `set_display_state`

Switch to a display state, which holds what is hidden. A colour from `set_appearance` is set on the part and shows in every display state.

**Prerequisite:** An open part or assembly

**Parameters:**

| Parameter | Type | Required | Default | Description |
|-----------|------|----------|---------|-------------|
| `name` | `str` | ✓ |  | The display state's name |
| `create` | `bool` | — | `false` | Add it if there is none |

**Sample call:**

```json
{"name": "Glass", "create": true}
```

---

### `set_model_section`

Show the model cut open at a plane, or whole again with `remove`. The cut stays until you remove it.

Where SolidWorks can't cut the solid, such as a plane tangent to a hole, only the picture is cut and the
reply says `graphics_only: true`. A plane that misses the model is refused.

**Prerequisite:** An open part or assembly the plane crosses

**Parameters:**

| Parameter | Type | Required | Default | Description |
|-----------|------|----------|---------|-------------|
| `plane` | `str` | — | `Front` | Front, Top, Right or a reference plane's name |
| `offset` | `float` | — | `0` | How far to move the cut, mm |
| `reverse_direction` | `bool` | — | `false` | Hide the other half |
| `remove` | `bool` | — | `false` | Show the model whole again |

**Sample call:**

```json
{"plane": "Front", "offset": 5}
```
