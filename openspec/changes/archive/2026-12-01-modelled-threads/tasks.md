## 1. Probe

- [x] 1.1 Probe the Thread feature (die and tap, M10x1.5), the profile
      folder and the profiles' sizes on SolidWorks 2026 (answers in
      design.md)

## 2. Adapter

- [x] 2.1 `adapters/thread_rules.py`: size parsing (metric, inch), coarse or
      fine, depth, runout, the diameter check
- [x] 2.2 `base.py` parameter models and methods; wrappers in
      `circuit_breaker.py` and `connection_pool.py`
- [x] 2.3 `adapters/solidworks/threads.py`: list the profiles' sizes; make
      the thread, measured
- [x] 2.4 `adapters/mock_threads.py`

## 3. Tools

- [x] 3.1 `tools/threads.py`: `list_thread_sizes`, `create_thread`
- [x] 3.2 Register; toolset family; support levels (beta); hints;
      classifier rules; `create_hole`'s description points to them

## 4. Tests

- [x] 4.1 Unit tests mirroring src, 100% coverage
- [x] 4.2 Live test `tests/live/test_live_sw_threads.py`: an M6 rod
      threaded 12 mm, an M6 tapped hole; one refusal each; look at the
      images (passed 2026-11-28: M6 63.8 mm³ over 12 turns, 1/4-20
      89.3 mm³, the internal M6 40.3 mm³ in a 5.0 mm hole)

## 5. Docs

- [x] 5.1 Tool-catalog page, counts, skill workflow, CHANGELOG, queue
- [x] 5.2 A demo section and GIF once the user has seen it

## 6. The runout, modelled (after the user's review)

- [x] 6.1 Probe the fade and a DIN 76-1 undercut on SolidWorks 2026
      (design.md)
- [x] 6.2 `adapters/runout_rules.py`: DIN 76-1 Table 1, the fade's arc, the
      undercut's profile; input checks
- [x] 6.3 `adapters/solidworks/thread_runout.py`; `create_thread` takes
      `runout`; the mock
- [x] 6.4 Unit tests, 100% coverage; live test: fade and Form A on M6, an
      internal undercut refused; look at the images
- [x] 6.5 Catalog page, skill workflow, CHANGELOG

## 7. The lead-in (after the user's demo review)

- [x] 7.1 `runout_rules`: the lead-in's size and outline; refuse it on an
      internal thread
- [x] 7.2 `thread_runout`: the revolved cut shared with the undercut;
      `create_thread` takes `lead_in`, made last; the mock; the tool field
- [x] 7.3 Unit tests, 100% coverage; live: the M6 rod and the undercut rod
      with a lead-in, the thread's ends seen side on (Left view)
- [x] 7.4 Catalog page, skill workflow, CHANGELOG

## 8. The thread's start (after the user's demo review)

- [x] 8.1 Probe the Thread feature's offset on SolidWorks 2026 (design.md 16)
- [x] 8.2 `create_thread` starts every thread 2P outside, its length kept;
      unit tests
- [x] 8.3 Catalog page, CHANGELOG
- [x] 8.4 Live: the rods' free ends, side on, show the groove running out
      through the chamfer

## 9. The fade, as the user's video makes it

- [x] 9.1 Read the video frame by frame (design.md 17, 18)
- [x] 9.2 `runout_rules.fade_tangent`; an external fade swept along the
      helix's tangent, an internal one along the arc; the mock; unit tests
- [x] 9.3 Catalog page, skill workflow, tool description, CHANGELOG
- [x] 9.4 Live: the faded M6 seen side on, the groove tapering to a point

