# Thread Tools

Modelled threads at standard sizes: external (a bolt or rod) and internal (a tapped hole).

> **Prerequisite:** SolidWorks running (the sizes are read from its thread profiles); for `create_thread`, an open part with the rod or hole.

**Total tools in this category: 3**

The sizes are the ones SolidWorks's own thread profiles hold (Tools > Options > File Locations > Thread Profiles): Metric Die and Metric Tap, Inch Die and Inch Tap. Every size `list_thread_sizes` gives works in `create_thread`. A size they don't hold (M1, a custom pitch) can be added with `add_thread_size`.

For each size the tools give:

- **Coarse or fine.** Metric coarse pitches come from SolidWorks's Hole Wizard library (its plain `M6` rows); elsewhere the coarsest pitch listed at a diameter is coarse and the others fine, and a diameter with one size is `only`.
- **The basic thread depth**, ISO 68-1: 0.541266 × pitch (5/8 of the 60° profile's fundamental triangle). Inch threads share the profile.
- **The runout**, the incomplete thread to leave before a shoulder: ISO 3508's normal 2.5 × pitch and short 1.25 × pitch. For inch threads the same rule is applied to the inch pitch (25.4 / TPI), a reasoned default rather than a standard; `runout_basis` says which. `create_thread`'s `runout` models it: a fade or a DIN 76-1 undercut (below).

`add_cosmetic_thread` remains for a thread shown only in drawings; `create_hole` makes the tap drill for an internal thread.

---

### `list_thread_sizes`

List the standard thread sizes SolidWorks holds, metric or inch, with coarse or fine pitch, depth and runout.

Each entry has `size` (the name `create_thread` takes), `diameter_mm`, `pitch_mm` (and `tpi` for inch), `pitch_class`, `basic_depth_mm` and `runout_mm` (`normal`, `short`). Inch sizes named in decimals (`0.2500-20`) also give their fractional name as `also` (`1/4-20`).

**Prerequisite:** SolidWorks running.

**Parameters:**

| Parameter | Type | Required | Default | Description |
|-----------|------|----------|---------|-------------|
| `standard` | `str` | — | `"metric"` | 'metric' (ISO, e.g. M6x1.0) or 'inch' (UTS) |

**Sample call:**

```json
{"standard": "metric"}
```

---

### `create_thread`

Cut a modelled thread, external (a bolt) or internal (a tapped hole), at a standard size.

Pick the circular edge where the thread starts with `edge_point`: a rod's end, or a hole's opening. An external thread wants a rod of the nominal diameter (M6: 6 mm), an internal one a hole of about the tap drill (nominal minus one pitch, M6: 5 mm); a diameter more than one pitch off is refused before anything is built. Inch sizes may be given as fractions (`1/4-20`). A thread that cuts nothing is undone.

**Prerequisite:** Active part with the rod or hole.

**Parameters:**

| Parameter | Type | Required | Default | Description |
|-----------|------|----------|---------|-------------|
| `kind` | `str` | — | `"external"` | 'external' (a bolt or rod, male) or 'internal' (a tapped hole, female) |
| `standard` | `str` | — | `"metric"` | 'metric' or 'inch' |
| `size` | `str` | ✅ |  | A size as list_thread_sizes names it, e.g. 'M6x1.0'; inch also takes '1/4-20'. A size added with add_thread_size works too |
| `edge_point` | `list[float]` | one of |  | [x, y, z] in mm on the circular edge where the thread starts: a rod's end edge, or a hole's edge at its opening |
| `edge_id` | `str` | one of |  | The edge's id from list_edges, e.g. 'E7', instead of edge_point |
| `length` | `float` | ✅ |  | Length of full thread in mm |
| `hand` | `str` | — | `"right"` | 'right' (the usual) or 'left' hand |
| `runout` | `str` | — | `"none"` | How the thread ends: 'none' (square), 'fade', 'undercut_a' or 'undercut_b' (see below) |
| `lead_in` | `bool` | — | `false` | Chamfer the thread's start 45° to just under the minor diameter, so the part starts in a nut (external threads; see below) |

**Sample call:**

```json
{"size": "M6x1.0", "edge_point": [3, 25, 0], "length": 12}
```

**The runout.** SolidWorks's Thread feature stops square. `runout` ends the thread the way a machined one does:

| `runout` | What it models | Dimensions | For |
|---|---|---|---|
| `none` | The square end (the default) | | any thread |
| `fade` | The groove runs out of the material. External: its end face is swept as a cut straight along the helix's tangent, out past the rod, and the round rod makes the groove shallower until it ends in a point. Internal: swept along an arc tangent to the helix, turning towards the axis | External: where the groove's root leaves the rod, sqrt(r² − (r − h)²) (M6: 1.72 mm). Internal: DIN 76-1's normal runout x1 (2.5 mm for P 1), the arc rising 1.1 × the basic depth | any thread, external or internal, metric or inch |
| `undercut_a` | A DIN 76-1 Form A thread undercut, revolved at the thread's end | dg, g2 and r from DIN 76-1:2025-10 Table 1 (M6: dg 4.4, g2 3.5, r 0.5); a 30° flank on the thread side | external metric threads |
| `undercut_b` | The short Form B undercut (DIN 76-1 recommends it only where a short undercut is needed, as it needs special tools) | M6: dg 4.4, g2 2.5, r 0.5 | external metric threads |

With an undercut, `length` reaches the shoulder: the undercut's square side is there and it reaches g2 back along the thread, so the full thread is `length` − g2 (`full_thread_mm`). It is sketched on the Front, Top or Right Plane, whichever holds the thread's axis. The reply's `runout` gives the dimensions, the sketch and cut it made and the volume it removed; if SolidWorks builds no runout, the thread is removed too.

```json
{"size": "M6x1.0", "edge_point": [3, 25, 0], "length": 25, "runout": "undercut_a"}
```

**The start.** Every thread starts two pitches outside the part, the way a
die or tap starts in the air, so the groove runs out through the end face
(or the hole's opening) rather than starting in a flat-ended pocket there.
`length` is still measured from the edge.

**The lead-in.** The runout ends the thread at the shoulder, where the die
stops. The other end, the start, is where the part enters a nut: `lead_in`
chamfers it the way ISO 4753's chamfered end does, 45° down to just under
the minor diameter (d3 = d − 1.22687P from ISO 724, rounded down to 0.1 mm;
M6: 4.7 mm, 0.65 mm long). ISO 4753's table is not free, so the reply's
`lead_in.basis` calls this a reasoned default. It is a revolved cut on the
Front, Top or Right Plane, whichever holds the axis, made last; external
threads only (a tapped hole's lead-in is a countersink). The reply's
`lead_in` gives the end diameter, the length, the features and the volume
removed; if SolidWorks builds no lead-in, the thread and its runout are
removed too.

```json
{"size": "M6x1.0", "edge_point": [3, 25, 0], "length": 25, "runout": "undercut_a", "lead_in": true}
```

---

### `add_thread_size`

Add a thread size SolidWorks's profiles don't hold, so `create_thread` can cut it: M1 and M1.1 (ISO 261, below SolidWorks's M1.2), or a custom pitch.

The size goes into the server's own die and tap profiles, `Metric Die (MCP)` and `Metric Tap (MCP)` (or `Inch Die (MCP)` and `Inch Tap (MCP)`), beside SolidWorks's in its Thread Profiles folder, where SolidWorks finds them by name. Each size is a configuration of the profile sketch sized from ISO 68-1: pitch P, depth 0.541266 × P, a flat of P/4 (die) or P/8 (tap), and 60°. SolidWorks's own profiles are only ever read, and no SolidWorks option is changed. `list_thread_sizes` then lists the size with `added: true`.

It refuses, writing nothing, a size SolidWorks already holds, a pitch too coarse for its diameter (ISO 68-1: the minor diameter, d − 1.226869 × P, must stay over half the major) and a folder it can't write. Adding a size twice changes nothing.

**Prerequisite:** SolidWorks running; no document needed.

**Parameters:**

| Parameter | Type | Required | Default | Description |
|-----------|------|----------|---------|-------------|
| `standard` | `str` | — | `"metric"` | 'metric' (ISO) or 'inch' (UTS) |
| `size` | `str` | ✅ |  | Diameter and pitch: metric 'M1x0.25' (mm); inch '0.073-64' (inches, then threads per inch) |

**Sample call:**

```json
{"size": "M1x0.25"}
```

