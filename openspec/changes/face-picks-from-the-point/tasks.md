## 1. The finder

- [x] 1.1 `adapters/solidworks/face_picks.py`: `find_face`, `select_face`
- [x] 1.2 `set_appearance`, `get_appearance` and `get_section_properties` use it

## 2. create_hole

- [x] 2.1 The face from the point, or `face_id`; a face that isn't flat refused
- [x] 2.2 The position sketch found when the hole starts elsewhere on the face
- [x] 2.3 `face_id` through the base adapter, wrappers, mock and tool schema
- [x] 2.4 `face_normal` in the reply

## 3. Tests and docs

- [x] 3.1 Unit tests, 100% coverage, ruff and mypy clean
- [ ] 3.2 Live demo: holes with the face edge-on and from the far side, and a
      coloured hidden face. Given to the user to run.
- [x] 3.3 Tool catalogue, CHANGELOG, queue row, progress files
