## ADDED Requirements

### Requirement: A report is filed only on purpose

After its summary, the selftest SHALL say that a compatibility report is
optional and is a public GitHub issue. It SHALL print the report form's link
only after the user types `I'm submitting an issue with my setup` (ignoring
case, surrounding space, a closing full stop and a curly apostrophe). Any
other answer SHALL print no link. When standard input is not a terminal, the
selftest SHALL NOT ask and SHALL NOT print the link. The issue form SHALL
require a ticked acknowledgement and the typed sentence.

#### Scenario: The user presses Enter

- **WHEN** the selftest asks and the user presses Enter
- **THEN** it prints "Not filing a report" and no link

#### Scenario: Run from an MCP client

- **WHEN** the selftest runs without a terminal
- **THEN** it prints the notice and how to file from a terminal, and no link
