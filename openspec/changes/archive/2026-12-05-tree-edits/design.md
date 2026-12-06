## Decisions

1. **A move that breaks the part is undone.** The part is rebuilt before and after. If
   it rebuilt before and doesn't now, the feature goes back and the call fails.
2. **Top-level features only.** A sketch inside a boss moves with the boss.
3. **The bar's effect is read back.** The reply lists what is rolled back, so an agent
   knows to roll forward again.
4. **No freeze bar.** It only works with a system option on, which is the user's.

## Not yet measured

- What SolidWorks says when a folder's features don't follow one another.
