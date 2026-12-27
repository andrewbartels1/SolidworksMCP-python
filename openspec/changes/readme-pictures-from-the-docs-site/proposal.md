## Why

Demo cells in the README stay blank at random. The files are fine: GitHub serves a
README's relative pictures from `raw.githubusercontent.com`, which answers
`503 Backend.max_conn reached` when a page asks for many files at once. On 2026-12-26,
17 of the 27 GIFs failed in one pass, a different set each time. The page also weighed
51 MB.

## What Changes

- The README links its pictures on the docs site. GitHub fetches those through its own
  image proxy, which keeps a copy.
- That proxy shows nothing above 5 MB (four demos answered 404), so the motion GIFs over
  1 MB are re-encoded: at most 900 px wide, one 128-colour palette, unchanged pixels
  transparent, the same playing time. `make_demo_gif.py --shrink` does it.
- PyPI's description uses the same addresses; its rule for raw files goes.
- A test keeps every README picture on the docs site, under 5 MB, and the page under 25 MB.

## Capabilities

### New Capabilities

- `docs/readme-pictures`: where the README's pictures come from and how large they may be.

### Modified Capabilities

- `release/package-publishing`: PyPI's pictures load from the docs site.

## Impact

README, `pyproject.toml`, 14 GIFs, `tests/scripts/make_demo_gif.py`, two integration
tests. A new README picture shows once the docs site has deployed it. No server code.
