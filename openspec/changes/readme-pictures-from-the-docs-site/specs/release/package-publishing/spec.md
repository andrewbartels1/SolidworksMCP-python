## MODIFIED Requirements

### Requirement: The PyPI page shows the README intact

The package description SHALL be the README with every relative link made
absolute, to the file on GitHub. The README's pictures are absolute already,
on the docs site. It SHALL keep the
`mcp-name: io.github.andrewbartels1/solidworks-mcp-python` marker the MCP
Registry checks.

#### Scenario: A demo GIF on PyPI

- **WHEN** the README shows a demo GIF
- **THEN** the package description shows it from
  `https://andrewbartels1.com/SolidworksMCP-python/assets/`

#### Scenario: The registry marker

- **WHEN** the built package's description is read
- **THEN** it contains `mcp-name: io.github.andrewbartels1/solidworks-mcp-python`
