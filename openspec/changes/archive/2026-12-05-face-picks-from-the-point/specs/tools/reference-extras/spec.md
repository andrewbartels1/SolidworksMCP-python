## ADDED Requirements

### Requirement: The measured face is the one at the point
`get_section_properties` SHALL measure the face `face_point` lies on (within
0.5 mm), whatever the view direction.

#### Scenario: A face edge-on to the view
- **WHEN** the part is seen from the front and `face_point` is on its top face
- **THEN** the top face's section properties are returned
