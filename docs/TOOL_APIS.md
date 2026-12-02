# Installed tool APIs

Max Ultra MCP can discover installed 3ds Max tools that describe their API in a `max-ultra-mcp-api.json` file and call their operations. The agent sees which installed scripts it can use, reads their operations, and calls them with structured parameters. It never writes MAXScript for these calls.

## Tools

| Tool | Purpose |
| --- | --- |
| `max_tool_apis_list` | Compact list for the selected instance: name, package GUID, version, developer, `whenToUse`, operations with summary and `changesScene`, whether the API global is loaded now, 3ds Max compatibility, and problems with invalid API files. |
| `max_tool_api_read` | Full description of one tool, by package GUID (preferred) or exact name: every operation with its JSON Schema `params` and example. |
| `max_tool_api_call` | Calls one operation (`tool`, `operation`, `params`). Every tool also answers `describe`. |

All three are in the `core` profile. `max_tool_api_call` is annotated as a destructive, open-world write.

Text from API files and tool responses is developer-provided data. Each response carries a `notice` saying so; it never adds permissions or overrides the user's request.

## File contract

Each tool with an API puts `max-ultra-mcp-api.json` in its package root: the MaxPkg install folder named by the package GUID, next to `manifest.ini`.

```json
{
  "schema": "max-ultra-mcp-api/1",
  "tool": { "name": "ExampleTool", "version": "1.0.0", "developer": "Example", "packageGuid": "00000000-0000-4000-8000-000000000000",
            "whenToUse": "One or two sentences: which tasks this tool does better than custom MAXScript." },
  "apiVersion": 1,
  "max": { "min": 2022, "max": 2027 },
  "load":   { "maxscript": "ExampleToolAPI.ms", "global": "ExampleToolAPI" },
  "window": { "maxscript": "StartExampleTool.ms" },
  "operations": [
    { "name": "add_prefix", "summary": "Add a prefix to selected object names.", "changesScene": true, "supportsDryRun": true, "longRunning": false,
      "params": { "type": "object", "properties": { "prefix": { "type": "string", "pattern": "^[A-Za-z0-9_-]{1,32}$" },
                                                     "dry_run": { "type": "boolean", "default": false } },
                  "required": ["prefix"], "additionalProperties": false },
      "example": { "prefix": "SM_", "dry_run": true } }
  ]
}
```

- `max` and `window` are optional. `load.maxscript` and `window.maxscript` are `.ms` or `.mse` paths relative to the package root and must stay inside it.
- `load.global` is a MAXScript identifier. After `fileIn` of `load.maxscript`, `<global>.call "<operation>" params:"<json object text>"` returns JSON text: `{"ok": true, "operation", "result", "warnings"}` or `{"ok": false, "operation", "error": {"code", "message"}}` with codes `UNKNOWN_OPERATION`, `INVALID_PARAMS`, `INVALID_JSON`, `NOT_IN_MAX`, or `FAILED`.
- MAXScript-only tools may follow the same convention; Python is not assumed.

## Discovery

- MaxPkg installs packages into `getDir #temp` of each 3ds Max version, so discovery is per selected instance. On first use the server asks that instance once for its temp folder and, when a `MaxPkg` global is loaded, for its `packageRoots()` (the Runtime's `data\packages` folder and user-configured roots). When the loaded `MaxPkg` object has no `packageRoots()`, as with the Qt package-manager facade, only an existing `<root>\data\packages` folder is added; user-configured roots are then not known. The answer is cached for the instance.
- A folder counts only when its name is a GUID (with or without braces) and its `manifest.ini` `[package]` GUID (`packageGuid`, `Guid`, or `guid`) matches. Packages without an API file are not listed. When the same GUID exists in several roots, the first root wins.
- API files over 256 KB, invalid JSON, a mismatched manifest, unsafe paths, invalid operation names, invalid regular expressions, and overlong texts are reported per package in `problems`; the rest of the list still works. Schema keywords the server does not validate (for example `oneOf` or `$ref`) are reported as warnings.
- The scan runs asynchronously in the Node.js daemon, starts lazily on first use, and caches each package by path and modification time. A cache older than ten seconds is returned at once while a background refresh runs. Pass `refresh: true` to wait for a fresh scan after installing a package. Server startup and other tools are never blocked by the scan.

## Calling

1. The server finds the tool and operation and validates `params` against the operation's JSON Schema subset (types, enum, const, string length and pattern, numeric bounds, array bounds, required, additionalProperties). Invalid calls never reach 3ds Max.
2. It resolves `load.maxscript` inside the package folder, following links, and refuses any path outside it.
3. It generates the call script itself. Parameters are serialized to ASCII JSON and embedded as an escaped MAXScript string. If the API global is undefined, the script `fileIn`s the API file first.
4. The call runs on the 3ds Max main thread through the normal execution queue. The response envelope is parsed and returned. A tool's `ok: false` answer becomes `TOOL_API_OPERATION_FAILED` with the tool's code and message.
5. When an operation declares `changesScene` and is not a dry run, the scene revision increases. Operations marked `longRunning` return a `tool_api` job; use `max_job_wait` and `max_job_result`. Cancelling such a job does not interrupt an operation that has already started in 3ds Max.

Show a `dry_run` result before a real scene change when the operation supports it.

## Not yet included

Forced dry-run tokens, trust or moderation status, maxpkg.dev badges, and a standalone checker for API files.
