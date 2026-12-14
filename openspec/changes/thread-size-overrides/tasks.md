## 1. Rules

- [ ] 1.1 `thread_rules.resolve_size`: the profile's size, or the nearest base plus the asked diameter and pitch; the pitch limit
- [ ] 1.2 Unit tests for both, and the refusal text

## 2. Adapters and tool

- [ ] 2.1 SolidWorks: set `DiameterOverride`/`Diameter` and `PitchOverride`/`Pitch` (metres) when overriding; `override` in the reply
- [ ] 2.2 Mock: the same reply
- [ ] 2.3 `create_thread` and `list_thread_sizes` descriptions say sizes can be given as diameter and pitch
- [ ] 2.4 100% coverage, ruff, mypy

## 3. Live

- [ ] 3.1 M2×0.4 native vs by override: removed volumes within 1%
- [ ] 3.2 M1.4×0.3 on a Ø1.4 rod, removed volume within 5% of the scaled M2×0.4
- [ ] 3.3 M1×0.5 refused
