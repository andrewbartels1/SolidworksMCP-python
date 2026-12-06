## Decisions

1. **Judged by volume.** All four use `_measured`, as the sweeps do: a cut must
   remove material, a dome add it (a concave one remove it). Otherwise the feature is
   deleted and the call fails.
2. **`create_cut_revolve` always names its sketch.** Reading the volume first clears
   the selection SolidWorks would have used.
3. **`delete_faces` takes ids only.** Removing a hole means naming each of its faces,
   which `list_faces` gives.
4. **The gap is always closed.** Leaving it open turns the solid into a surface, which
   belongs with the surface tools.

## Not yet measured

- Which selection mark `InsertDome` and `InsertDeleteFace` read their faces by. Both
  marks are tried, and the live demo shows the result.
