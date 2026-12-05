## Decisions

1. **On by default.** A habit the tools keep doesn't depend on the agent.
2. **A sketch that can't be fully defined still closes.** The reply says so and why.
3. **An unknown variable is refused before anything is drawn.**
4. **The caller's dimensions come first.** `FullyDefineSketch` adds only what is
   missing, so the variables keep driving the sizes.
5. **No new adapter calls.** The tools use `list_sketch_entities`,
   `add_sketch_dimension` and `sketch_fully_define`.
