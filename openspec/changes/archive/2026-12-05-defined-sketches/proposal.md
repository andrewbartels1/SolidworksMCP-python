## Why

Sketches made by the tools are often left under-defined, and driving one by a
variable means going back to add dimensions afterwards (#302).

## What Changes

- `exit_sketch` adds the dimensions and relations a sketch lacks, and reports how it
  was left. `fully_define: false` turns that off.
- `add_rectangle` takes `width` and `height`, and `add_circle` takes `diameter`: a
  number or `=Width`, added as a smart dimension.
- The server's guidance gives that order.

## Capabilities

### New Capabilities

- `tools/sketch-definition`: sketches are sized while drawn and defined when closed.

### Modified Capabilities

None.

## Impact

No new tools. Parts made from now on have more sketch dimensions, which drawings can
import.
