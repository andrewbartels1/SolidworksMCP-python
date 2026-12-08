## ADDED Requirements

### Requirement: The coloured face is the one at the point
`set_appearance` and `get_appearance` SHALL act on the face `face_point` lies
on (within 0.5 mm), whatever the view direction.

#### Scenario: A face on the far side
- **WHEN** the part is seen from the top and `face_point` is on its bottom face
- **THEN** the bottom face is coloured and the top face is not
