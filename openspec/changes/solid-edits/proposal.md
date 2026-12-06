## Why

An agent can revolve and loft a boss but can't cut with either, can't dome a face,
and can't remove a hole or a fillet from an imported part, which has no feature to
delete.

## What Changes

- New `create_cut_revolve` and `create_cut_loft`.
- New `add_dome`: a face raised into a cap, or sunk into a dish.
- New `delete_faces`: faces removed and the gap closed.

Boundary features, intersect and wrap stay in the queue.

## Capabilities

### New Capabilities

- `tools/solid-edits`: the four tools.

### Modified Capabilities

None.

## Impact

Four new tools (189 in all), in `tools/solid_edits.py`. `create_loft`'s selection of
its profiles is shared with the cut.
