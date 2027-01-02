# Batch Tools

Run several registered tool calls in one server session, so the active document stays open between calls.

**Total tools in this category: 1**

---

### `run_batch`

Run an ordered list of tool calls in this server session and COM connection.

Use it when a client can send only one request at a time and would otherwise restart the server between calls. Each call goes through the registered tool. Unknown names and nested `run_batch` calls are refused before anything runs. `stop_on_error` defaults to true: later calls are then marked skipped. `expect_document` is checked before the first call.

**Parameters:**

| Parameter | Type | Required | Default | Description |
|-----------|------|----------|---------|-------------|
| `calls` | list | yes | | Ordered `{tool, arguments}` calls. `arguments` matches a normal call, including `input_data`. |
| `stop_on_error` | bool | no | true | Stop at the first error when true. |

**Returns:** `results` (each `index`, `tool`, `status` of success, error or skipped, and the tool's own `result`) and `images` (any image block, with the call `index`).

**Sample call:**

```json
{
  "calls": [
    {"tool": "create_part", "arguments": {"input_data": {"name": "Plate"}}},
    {"tool": "get_model_info", "arguments": {}}
  ],
  "stop_on_error": true
}
```
