## 1. Build

- [x] 1.1 `tools/preflight.py` (add, remove, run) and `tool_boundary` awaiting it after input validation, with unit tests
- [x] 1.2 `connect` setting (config field, validator, `--connect`), with tests
- [x] 1.3 `SolidWorksMCPServer`: `start()` per setting, `_connect_on_demand` with a lock, `stop()` removes it; tests with a fake adapter (connects once, retries after a failure, skips non-running tools, invalid input doesn't connect)

## 2. Check and document

- [x] 2.1 Unit tests, 100% coverage, ruff and mypy clean
- [x] 2.2 Live check, given to the user: with SolidWorks closed, start the server with `SOLIDWORKS_MCP_CONNECT=on_demand`, call `lookup_api_method` (SolidWorks stays closed), then `create_part` (SolidWorks starts and the part is made) (checked live 2026-12-13 (SolidWorks 2027))
- [x] 2.3 Configuration docs, troubleshooting runbook note, CHANGELOG, queue row
