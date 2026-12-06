## Decisions

1. **One tool sets the view.** Orientation, display mode, zoom and saving are one
   step to a user, so `set_model_view` takes any of them together, in that order.
2. **Checked before anything moves.** An unknown view, a taken name or a bad id is
   refused with the view unchanged.
3. **A taken view name is refused, not replaced**, so SolidWorks never asks.
4. **The zoom fits a standard view only.** A saved view has its own zoom.
5. **The standard views are listed once**, in `adapters/view_rules.py`. `export_image`
   uses the same list, which fixes its swapped dimetric and trimetric.

## Not yet measured

- Whether `ISectionViewData.FirstPlane` takes the plane's feature or its `IRefPlane`.
  Both are tried.
- Measured 2026-12-05 (the two-looks demo): `set_appearance` sets the part's colour, and a part-level colour shows in every display state. Both states read back #f28c1a. A colour kept per display state needs the appearance set on the display state itself; not built.
