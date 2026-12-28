# Tests

All automated verification code and test-only fixtures live in this directory.

## Suites

- `smoke-test.js` verifies the original tool surface, routing, lifecycle, packaging, documentation contracts, MaxScript structure, and examples.
- `v1-smoke-test.js` verifies tool profiles, structured envelopes, revisions, jobs, floor-plan generation, screenshots, and multi-client routing.
- `cli-integration-test.js` launches real daemon and STDIO child processes, replaces the daemon behind the same live STDIO host, and verifies authenticated JSON-only MCP recovery.
- `diagnostics-cli-test.js` verifies help and dynamic skill discovery without Max, Codex/Claude setup instructions, the source-only launcher, MaxPkg exclusion, and read-only status/health/capabilities/skill checks against a mock Max.
- `tool-apis-test.js` verifies installed tool API discovery against temporary package folders (GUID folder filter, manifest GUID match, invalid and oversized API files, lazy scan, path + mtime cache and background refresh), load-path guards, parameter validation before dispatch, MAXScript escaping of call parameters, scene revisions, and long operations as jobs. It touches no real package folder.
- `restart-required-test.ps1` verifies, with synthetic process lists, that AI Client Setup asks only the client that still runs an outdated stdio server to restart: owners are found through parent processes, an unidentified owner still marks every client, reused parent ids are ignored, the Max daemon is never counted, and the process list is read once per helper run.
- `local-clients-test.ps1` runs the setup helper in an isolated user profile: OpenCode is registered through a stand-in `opencode` CLI with the core profile, and T3 Code settings get the Max Ultra MCP entry with a backup, keep other servers, and report turned-off and broken settings. Strata gets its entry in its settings file, and the Orca card registers Codex, Claude Code and OpenCode through stand-in CLIs without repeating a connected one.
- `strata-config-test.js` verifies the Strata setup in temporary profiles: the file edit while Strata is closed, the calls to a stand-in of its local interface while it is open (it applies the rules read in the Strata 0.2.44 source), repair of an old or turned-off entry, refusals that change nothing, and the uninstall cleanup. It was not checked against an installed Strata.
- `client-entry-removal-test.js` verifies the uninstall cleanup of client settings in temporary files: the exact text left after the `max-ultra-mcp` entry is cut out (first, middle, last and only entry, one-line files, Windows line ends, a byte order mark, JSONC comments and trailing commas, both OpenCode layouts), and that an entry of another copy, damaged, oversized or missing settings are left alone.
- `maxpkg-uninstall-test.ps1` runs the real uninstall script from a stand-in package against a stand-in user profile, 3ds Max startup folder and `codex`/`claude` CLIs: the owned autostart entry and the Antigravity, T3 Code and OpenCode entries go, their neighbours stay byte for byte, and foreign, damaged, locked and missing files never fail the uninstall. It reads and changes nothing in the real profile or startup folder. The hook inside a real MaxPkg uninstall still needs a real 3ds Max, and the place and layout of the OpenCode configuration follow its documentation and were not checked against an installed OpenCode.
- `helpers/mock-max-client.js` simulates supported 3ds Max protocol endpoints without opening 3ds Max.
- `fixtures/ui-automation-rollout/` contains the MaxScript rollout used for real-Max UI Automation verification.
- `maxpkg-publishing-relay-test.js` verifies the maxpkg.dev publishing skill helpers with synthetic files: the loopback-only relay server and its host and path guards, the URL-fragment relay page and its chunk mode for large files, SHA-256 verified page-side injection and chunk assembly against a fake file input and IndexedDB, and MZP manifest inspection. It opens no browser and contacts no site.
- `ui-automation-helper-test.ps1` verifies direct HWND capture and bounded native WinForms diagnostics against a temporary synthetic process named `3dsmax.exe`.

Run every automated suite from the repository root:

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\scripts\run-smoke.ps1
```

Run an individual suite with Node.js 22+:

```powershell
node .\tests\smoke-test.js
node .\tests\v1-smoke-test.js
node .\tests\cli-integration-test.js
node .\tests\diagnostics-cli-test.js
```

The JavaScript suites use mock Max clients only. They must never open, modify, render, or save a real user scene. The v1 suite covers common session-owned jobs, render compatibility wrappers, plan-token binding, tool schemas, actionable error hints, bounded material-diagnostic generation/parsing, and privacy-safe activity labels. The synthetic UI helper test is part of `run-smoke.ps1`; it launches no Autodesk software and touches no scene. It verifies direct HWND capture, bounded native diagnostics, evidence fields, and cleanup. Child/MAXScriptDialog, plugin WebBrowser, material-class, renderer-specific, and other real-Max behavior still requires an explicitly selected disposable 3ds Max fixture.


## Windows helper launch regression

windows-process-test.js exercises empty and unrelated PATH values, Windows and project paths with spaces, SystemRoot/windir fallback, Sysnative selection for a simulated 32-bit caller, missing executables, and directory-as-executable rejection. The real Windows fixture invokes a copied startup BAT and a synthetic PowerShell runner; it never launches a daemon or touches 3ds Max.

Before claiming real-Max acceptance, test update checking, AI Setup, and automatic startup in isolated 2022 and 2027 profiles with a modified process PATH. Confirm that a missing package working directory reports PROCESS_WORKING_DIRECTORY_MISSING, and that a valid helper still launches with spaces in its package path. Static MaxScript checks do not prove these live behaviors.