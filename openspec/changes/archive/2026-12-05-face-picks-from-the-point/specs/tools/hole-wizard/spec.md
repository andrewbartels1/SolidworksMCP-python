## ADDED Requirements

### Requirement: The face comes from the point, not the view
`create_hole` SHALL put the hole on the face `face_point` lies on (within
0.5 mm), whatever the view direction. An optional `face_id` SHALL name the face
instead, and `face_point` SHALL then lie on it. The reply SHALL give the face's
`face_normal`.

#### Scenario: A face edge-on to the view
- **WHEN** the part is seen from the front and `create_hole` is given a point
  on its top face
- **THEN** the hole is made in the top face

#### Scenario: A point on an edge, with the face named
- **WHEN** `face_point` is on an edge two flat faces share and `face_id` names
  one of them
- **THEN** that face is used

#### Scenario: A point off the named face
- **WHEN** `face_point` is not on the face `face_id` names
- **THEN** the call fails with `invalid_input` and nothing is added

#### Scenario: A curved face
- **WHEN** `face_point` is on a cylinder
- **THEN** the call fails with `invalid_input` and nothing is added
