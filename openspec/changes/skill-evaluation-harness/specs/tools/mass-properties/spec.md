## ADDED Requirements

### Requirement: Principal moments at the part's own mass

`get_mass_properties` SHALL report the principal moments of inertia about
the centre of mass in kg·mm², labelled `kg·mm²`, or `null` when SolidWorks
can't give them. The mass and the moments SHALL be those of the part's
material, whatever order SolidWorks is asked for its values in.

#### Scenario: The U-Joint pin

- **WHEN** an agent measures SolidWorks' U-Joint `pin.SLDPRT`, a 9.398 mm
  rod 38.1 mm long
- **THEN** the principal moments divided by the mass give radii of gyration
  of 3.32, 11.25 and 11.25 mm, as a solid cylinder's r/√2 and
  √(r²/4 + L²/12) give

#### Scenario: The moments can't be read

- **WHEN** SolidWorks gives no principal moments for the part
- **THEN** `principal_moments_of_inertia` is `null` and the other values are
  still reported
