## ADDED Requirements

### Requirement: The README's pictures can always be shown
Every picture in the README, badges aside, SHALL be linked on the docs site, SHALL
exist under `docs/`, and SHALL be at most 5 MB, the most GitHub's image proxy shows.
Together they SHALL be at most 25 MB.

#### Scenario: A relative picture is added
- **WHEN** someone adds a picture to the README with a path such as `docs/assets/x.gif`
- **THEN** a test fails and names it

#### Scenario: A large recording is added
- **WHEN** a new demo GIF is over 5 MB
- **THEN** a test fails and names it, and `make_demo_gif.py --shrink` re-encodes it
