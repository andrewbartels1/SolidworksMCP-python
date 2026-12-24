## ADDED Requirements

### Requirement: A BOM on the A3 ISO format clears the title block

On a sheet with SolidWorks's `a3 - iso` format, `insert_bom_table` with no
position SHALL place a short table inside the drawing border and clear of the
title block.

#### Scenario: A two-part assembly

- **WHEN** a BOM of two parts is inserted with no position on an `a3 - iso`
  sheet
- **THEN** its box is inside the border and does not touch the title block
