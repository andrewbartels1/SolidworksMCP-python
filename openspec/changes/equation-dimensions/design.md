## Decisions

1. **One place quotes the names.** `quote_names` runs inside `set_equation`, so every
   way of giving an expression accepts bare names. Only names the model has are
   quoted: `sin`, `pi` and units are left for SolidWorks.
2. **A new dimension's names are checked before it is drawn.** Otherwise a mistyped
   variable would leave a dimension behind.
3. **An ellipse's axis dimension shows half the axis**, so its equation is halved, as
   a number is.
4. **No rebuild while a sketch is open.** The equations are solved and the screen is
   redrawn instead.
5. **A dimension's equation applies in every configuration.** SolidWorks refused to
   limit one to a configuration (live, 2026-12-04). Asking for that is refused before
   anything changes; the variable can hold a value per configuration instead.

## Measured

SolidWorks resizes an open sketch from a new equation without a rebuild (live,
2026-12-04).
