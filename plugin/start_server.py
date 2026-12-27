"""Start the SolidWorks MCP server at the version pinned in uv.lock.

Claude runs this file the way .mcp.json says. The server itself is the PyPI
package solidworks-mcp-python, from
https://github.com/andrewbartels1/SolidworksMCP-python
"""

from solidworks_mcp.server import cli_main

if __name__ == "__main__":
    cli_main()
