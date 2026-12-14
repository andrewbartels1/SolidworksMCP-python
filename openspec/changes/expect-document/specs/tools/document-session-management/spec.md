## ADDED Requirements

### Requirement: The working document is marked
`list_open_documents` SHALL mark each entry with `is_working`, which is true for the document the server's tools act on: the one it last opened, created or activated. It can differ from `is_active` when SolidWorks' active window was switched outside the server.

#### Scenario: A window switched outside the server
- **WHEN** the server created part A, then SolidWorks' active window was switched to part B outside the server
- **THEN** A has `is_working: true` and `is_active: false`, and B has `is_working: false` and `is_active: true`
