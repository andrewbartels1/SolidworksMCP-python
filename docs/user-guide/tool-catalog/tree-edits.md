# Feature Tree Tools

Change the order of a part's features, go back to an earlier step, or group features in a folder.

**Total tools in this category: 3**

---

### `move_feature`

Move a feature earlier or later in the feature tree, as by dragging it. If the part no longer rebuilds, the feature is put back and the call fails.

**Prerequisite:** An open part

**Parameters:**

| Parameter | Type | Required | Default | Description |
|-----------|------|----------|---------|-------------|
| `name` | `str` | ✓ |  | The feature to move |
| `target` | `str` | ✓ |  | The feature to put it next to |
| `before` | `bool` | — | `false` | Before the target, not after it |

**Sample call:**

```json
{"name": "Shell1", "target": "Boss-Extrude2"}
```

---

### `set_rollback_bar`

Roll the part back to an earlier feature, or forward to the end with no input. New features go at the bar, so you can add one in the middle of the tree.

**Prerequisite:** An open part

**Parameters:**

| Parameter | Type | Required | Default | Description |
|-----------|------|----------|---------|-------------|
| `feature` | `str` | — |  | Put the bar after this feature; default the end |
| `before` | `bool` | — | `false` | Before the feature, not after it |

**Sample call:**

```json
{"feature": "Boss-Extrude1"}
```

---

### `create_feature_folder`

Group features into a named folder, to keep a long tree readable. The geometry stays the same.

**Prerequisite:** An open part, and features that follow one another in the tree

**Parameters:**

| Parameter | Type | Required | Default | Description |
|-----------|------|----------|---------|-------------|
| `name` | `str` | ✓ |  | The folder's name |
| `features` | `list[str]` | ✓ |  | Features that follow one another in the tree |

**Sample call:**

```json
{"name": "Mounting holes", "features": ["Cut-Extrude1", "Cut-Extrude2"]}
```
