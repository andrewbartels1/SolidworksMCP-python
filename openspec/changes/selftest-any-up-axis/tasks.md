## 1. Selftest

- [x] 1.1 `expected.up_axis`, `in_template`, `axis_name` and `edge_name`; the fillet edge as a point in metres
- [x] 1.2 The part area reads the block's box with `list_bodies`, records `block: template_up_axis`, and stops when no axis fits
- [x] 1.3 Boxes, the fillet edge and the mate face points turned onto the template's axes
- [x] 1.4 Unit tests: Y-up, Z-up, a downward extrude, no fitting axis, no body read; 100% coverage

## 2. Docs and check

- [x] 2.1 `docs/compatibility.md` and the CHANGELOG say the selftest works on either template
- [x] 2.2 Live: the selftest live test passes on this machine's Y-up template
