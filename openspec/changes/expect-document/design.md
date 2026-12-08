## Context

- **Which document a tool acts on:** tools act on `adapter.currentModel`, the server's working document. It is set by `open_model`, the `create_*` tools, `activate_document` and a few reads that refresh it from `ISldWorks.ActiveDoc`. Exports choose between the two (`_DocumentRoutingService.resolve_export_target_doc`). So when the user switches windows, a change can land in either document, depending on the tool.
- **What can read the two:** `list_open_documents` already enumerates `ISldWorks.GetDocuments` and marks the active one. `activate_document` matches a document by title, full path or file name, case-insensitive.
- **Where a check can go:** every tool runs inside `tool_boundary`. It already binds the tool's arguments and validates its input models before the tool runs.

## Goals / Non-Goals

**Goals:**
- An agent can name the document a change is for, and the call is refused, with nothing changed, if SolidWorks or the server is on another one.
- Every changing tool takes it, and a test keeps that so.

**Non-Goals:**
- Switching to the expected document automatically. The agent decides, with `activate_document`.
- Checking read-only tools.
- Locking SolidWorks' window against the user.
- Matching a title without its extension. `activate_document` doesn't do this either; the two stay the same.

## Decisions

1. **The check happens in the boundary, once.**
   - `tool_boundary` reads `expect_document` from the bound arguments: from any input model that has the field, or from a free-dictionary input, where it is removed before the tool sees it.
   - When it is set, the boundary awaits `document_target.check_document(adapter, expected)` before calling the tool.
   - No tool has its own code for it, so a tool can't forget it.
   - The cost is one `list_open_documents` call, and only when the field is given.
2. **The registrar holds the adapter.**
   - `with_tool_boundary(mcp, adapter)` and `ToolRegistrar(mcp, adapter=...)` pass it to each tool's boundary. Every `register_*_tools` already has the adapter.
   - A registrar made without one refuses an `expect_document` as invalid input ("can't be checked without SolidWorks"). It never skips the check silently.
3. **Both documents must match.**
   - The check reads `list_open_documents`, which gains `is_working`, the entry whose identity equals the adapter's `currentModel`.
   - The call is refused unless the active entry and the working entry both match. If either is missing (nothing open), the call is refused too.
   - Requiring both covers every routing path a tool might take.
4. **One matching rule, a pure function.**
   - `document_matches(expected, title, path)` compares the expected value, case-insensitive, with the title, the full path and the file name. A path value is compared after `os.path.normpath`, so either slash direction works.
   - It's unit-tested on its own.
5. **One mixin for the input.**
   - `DocumentInput(BaseModel)` holds `expect_document: str`, default `""` (blank means not set), with a one-line description. A plain string keeps each schema smaller than `str | None`: the full tool list grows by about 4,300 tokens (5%), and search mode not at all.
   - The input models of the changing tools add it as a base: `class X(CompatInput, DocumentInput)` or `class X(DocumentInput)`.
   - A model shared with a read-only tool gives that tool the field too, and it is checked there as well. That is harmless.
6. **The refusal.**
   - The check raises `ToolOperationError(..., refused=True)` with this message: "Expected document 'Plate' but SolidWorks' active document is 'Bracket.SLDPRT' and the server works on 'Bracket.SLDPRT'; nothing was changed. Open: Bracket.SLDPRT, Plate.SLDPRT."
   - A new classifier rule maps "Expected document '" to `unexpected_document`, with this hint: "Make it active with activate_document (the server then works on it too), then repeat the call."
7. **The working document in the real adapter.**
   - `_describe_open_document` gains the working document's identity, from `_DocumentRoutingService.document_identity(currentModel)`.
   - It compares by path when both documents have one, else by title, the same way it already finds the active entry.
   - The mock marks the current model as both active and working.
8. **The list is pinned.** An integration test registers every tool on the mock and checks that each running, non-read-only tool outside the exceptions has `expect_document` in its input schema, and that the exceptions don't.

## Risks / Trade-offs

- **Speed:** the check adds one COM enumeration and a settle pause, about 0.25 s, to a call that uses it. It is opt-in.
- **Untitled documents:** an unsaved document has only a title ("Part3"), which can repeat across sessions. A saved path is the reliable value, and the description says so.
- **Schema size:** 125 tool inputs gain one short optional property, about 4,300 tokens on the full tool list. The catalogue describes it once, on its index page, not in each tool's table.
