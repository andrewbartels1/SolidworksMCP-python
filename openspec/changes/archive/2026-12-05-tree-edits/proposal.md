## Why

An agent can add, rename, suppress and delete features, but can't change their order,
go back to an earlier step, or group them.

## What Changes

- New `move_feature`: a feature moved before or after another.
- New `set_rollback_bar`: the part at an earlier step, or back at the end.
- New `create_feature_folder`: features grouped under a name.

The feature patterns in the same queue item (curve, sketch, table and fill patterns)
and the freeze bar stay in the queue.

## Capabilities

### New Capabilities

- `tools/tree-edits`: the three tools.

### Modified Capabilities

None.

## Impact

Three new tools (196 in all), in `tools/tree_edits.py`.
