/* Verifies that uninstall cleanup cuts only this package's own server entry out of client settings, in isolated files.
 * Copyright (c) 2026 Lukianenko Vasyl
 * Project website: https://3dground.net
 * Developed by Lukianenko Vasyl
 */
"use strict";
const assert = require("node:assert/strict");
const fs = require("node:fs");
const os = require("node:os");
const path = require("node:path");
const { execFileSync } = require("node:child_process");
const { cleanClientSettings, removeOwnedEntry, removeFromText } = require("../core/client-entry-removal");

const root = fs.mkdtempSync(path.join(os.tmpdir(), "max-ultra-entry-removal-"));
const packageRoot = path.join(root, "Package With Spaces");
const serverPath = path.join(packageRoot, "core", "server.js");
const nodePath = path.join(packageRoot, "runtime", "win-x64", "node.exe");
const otherServerPath = path.join(root, "Other Copy", "core", "server.js");
const profile = path.join(root, "Example User");
const configHome = path.join(root, "Config Home");
const standard = [["mcpServers", "max-ultra-mcp"]];
const openCodePaths = [["mcp", "max-ultra-mcp"], ["mcp", "servers", "max-ultra-mcp"]];
const text = value => JSON.stringify(value);
const write = (filePath, contents) => { fs.mkdirSync(path.dirname(filePath), { recursive: true }); fs.writeFileSync(filePath, contents); return filePath; };
const listFiles = folder => fs.readdirSync(folder, { recursive: true }).map(String);

// Each case is the settings text before the removal and the exact text expected after it.
const owned = `{ "command": ${text(nodePath)}, "args": [${text(serverPath)}, "--stdio"], "env": { "MAX_ULTRA_MCP_TOOL_PROFILE": "archviz" } }`;
const t3Owned = `{ "enabled": true, "transport": { "type": "stdio", "command": ${text(nodePath)}, "args": [${text(serverPath)}, "--stdio", "--profile", "core"], "env": [] } }`;
const cases = [
  ["an entry T3 Code saved under transport",
    `{"mcpServers":{"playwright":{"enabled":true,"transport":{"type":"stdio","command":"npx"}},"max-ultra-mcp":${t3Owned}}}`,
    `{"mcpServers":{"playwright":{"enabled":true,"transport":{"type":"stdio","command":"npx"}}}}`],
  ["a middle entry on its own lines",
    `{\n  "theme": "dark",\n  "mcpServers": {\n    "first": { "command": "other", "note": "a \\"}\\" , tricky" },\n    "max-ultra-mcp": {\n      "command": ${text(nodePath)},\n      "args": [${text(serverPath)}, "--stdio"]\n    },\n    "last": { "serverUrl": "https://example.invalid/mcp" }\n  },\n  "large": 900719925474099312345\n}\n`,
    `{\n  "theme": "dark",\n  "mcpServers": {\n    "first": { "command": "other", "note": "a \\"}\\" , tricky" },\n    "last": { "serverUrl": "https://example.invalid/mcp" }\n  },\n  "large": 900719925474099312345\n}\n`],
  ["the last entry, which takes the comma before it",
    `{\n  "mcpServers": {\n    "first": { "command": "other" },\n    "max-ultra-mcp": ${owned}\n  },\n  "ratio": 1.50\n}`,
    `{\n  "mcpServers": {\n    "first": { "command": "other" }\n  },\n  "ratio": 1.50\n}`],
  ["the only entry",
    `{\n  "mcpServers": {\n    "max-ultra-mcp": ${owned}\n  }\n}\n`,
    `{\n  "mcpServers": {\n  }\n}\n`],
  ["a first entry written on one line",
    `{"theme":"dark","mcpServers":{"max-ultra-mcp":${owned},"playwright":{"command":"npx","args":["@playwright/mcp@latest"]}}}`,
    `{"theme":"dark","mcpServers":{"playwright":{"command":"npx","args":["@playwright/mcp@latest"]}}}`],
  ["a last entry written on one line",
    `{"mcpServers":{"playwright":{"command":"npx"}, "max-ultra-mcp":${owned}},"theme":"dark"}`,
    `{"mcpServers":{"playwright":{"command":"npx"}},"theme":"dark"}`],
  ["Windows line ends and a byte order mark",
    `\uFEFF{\r\n  "mcpServers": {\r\n    "max-ultra-mcp": ${owned},\r\n    "other": { "command": "keep" }\r\n  }\r\n}\r\n`,
    `\uFEFF{\r\n  "mcpServers": {\r\n    "other": { "command": "keep" }\r\n  }\r\n}\r\n`]
];
const openCodeCases = [
  ["comments, trailing commas and servers directly under mcp",
    `{\n  // OpenCode settings\n  "$schema": "https://opencode.ai/config.json",\n  "mcp": {\n    "context7": { "type": "remote", "url": "https://example.invalid/mcp" }, // keep\n    "max-ultra-mcp": {\n      "type": "local",\n      "command": [${text(nodePath)}, ${text(serverPath)}, "--stdio", "--profile", "core"],\n      "enabled": true,\n    },\n  },\n}\n`,
    `{\n  // OpenCode settings\n  "$schema": "https://opencode.ai/config.json",\n  "mcp": {\n    "context7": { "type": "remote", "url": "https://example.invalid/mcp" }, // keep\n  },\n}\n`],
  ["servers under mcp.servers with a comment after the previous entry",
    `{\n  "mcp": {\n    "servers": {\n      "context7": { "type": "remote", "url": "https://example.invalid/mcp" }, /* keep */\n      "max-ultra-mcp": { "type": "local", "command": [${text(nodePath)}, ${text(serverPath)}, "--stdio"] }\n    }\n  }\n}\n`,
    `{\n  "mcp": {\n    "servers": {\n      "context7": { "type": "remote", "url": "https://example.invalid/mcp" } /* keep */\n    }\n  }\n}\n`]
];

try {
  for (const [label, before, after] of cases) {
    assert.deepEqual(removeFromText(before, serverPath, standard), { text: after, removed: 1, foreign: false }, label);
    assert.deepEqual(removeFromText(after, serverPath, standard), { text: after, removed: 0, foreign: false }, label + " (second run)");
  }
  for (const [label, before, after] of openCodeCases) {
    assert.deepEqual(removeFromText(before, serverPath, openCodePaths), { text: after, removed: 1, foreign: false }, label);
  }
  // Windows paths match without regard to letter case or slash direction.
  if (process.platform === "win32") {
    const respelled = `{"mcpServers":{"max-ultra-mcp":{"command":"node","args":[${text(serverPath.toUpperCase().replace(/\\/g, "/"))},"--stdio"]}}}`;
    assert.equal(removeFromText(respelled, serverPath, standard).text, `{"mcpServers":{}}`);
  }
  // The same name that starts another copy, a remote server, or nothing recognizable is not ours.
  for (const entry of [`{ "enabled": true, "transport": { "type": "stdio", "command": "node", "args": [${text(otherServerPath)}, "--stdio"], "env": [] } }`,
    `{ "enabled": true, "transport": { "type": "http", "url": "https://example.invalid/mcp" } }`, `{ "command": "node", "args": [${text(otherServerPath)}, "--stdio"] }`, `{ "serverUrl": "https://example.invalid/mcp" }`,
    `{ "command": "node", "args": ["core/server.js", "--stdio"] }`, `"text"`, `[${text(serverPath)}]`]) {
    const foreign = `{"mcpServers":{"max-ultra-mcp":${entry},"other":{"command":"keep"}}}`;
    assert.deepEqual(removeFromText(foreign, serverPath, standard), { text: foreign, removed: 0, foreign: true });
  }
  for (const untouched of [`{}`, `{"mcpServers":{}}`, `{"mcpServers":[]}`, `{"mcpServers":"none"}`, `{"mcp":{"servers":{}}}`]) {
    assert.deepEqual(removeFromText(untouched, serverPath, [...standard, ...openCodePaths]), { text: untouched, removed: 0, foreign: false });
  }
  for (const broken of [`{bad`, `[]`, `{"a":1} trailing`, `{"a":01}`, `{"a":"unfinished}`, `{/* open`, `{,}`, `{"a" 1}`]) {
    assert.throws(() => removeFromText(broken, serverPath, standard), { code: "INVALID_CONFIG" }, broken);
  }
  assert.throws(() => removeFromText(`{"mcpServers":{"max-ultra-mcp":${owned},"max-ultra-mcp":${owned}}}`, serverPath, standard), { code: "AMBIGUOUS_CONFIG" });

  // Files: only an owned entry changes the file; everything else leaves its bytes alone and leaves no draft behind.
  const single = path.join(root, "single", "settings.json");
  assert.deepEqual(removeOwnedEntry({ configPath: single, serverPath, keyPaths: standard }), { status: "missing" });
  assert.equal(fs.existsSync(path.dirname(single)), false);
  for (const [contents, expected] of [["", { status: "absent" }], [" \r\n", { status: "absent" }], [`{"theme":"dark"}`, { status: "absent" }],
    [`{"mcpServers":{"max-ultra-mcp":{"command":"node","args":[${text(otherServerPath)},"--stdio"]}}}`, { status: "foreign" }],
    [`{ not json`, { status: "failed", code: "INVALID_CONFIG" }], [Buffer.from([0x7b, 0xff, 0x7d]), { status: "failed", code: "ERR_ENCODING_INVALID_ENCODED_DATA" }]]) {
    write(single, contents);
    assert.deepEqual(removeOwnedEntry({ configPath: single, serverPath, keyPaths: standard }), expected);
    assert(fs.readFileSync(single).equals(Buffer.from(contents)));
  }
  write(single, cases[0][1]);
  assert.deepEqual(removeOwnedEntry({ configPath: single, serverPath, keyPaths: standard }), { status: "removed" });
  assert.equal(fs.readFileSync(single, "utf8"), cases[0][2]);
  assert.deepEqual(removeOwnedEntry({ configPath: single, serverPath, keyPaths: standard }), { status: "absent" });
  assert.deepEqual(removeOwnedEntry({ configPath: path.dirname(single), serverPath, keyPaths: standard }), { status: "failed", code: "UNSAFE_CONFIG" });
  write(single, Buffer.concat([Buffer.from(`{"mcpServers":{"max-ultra-mcp":${owned}},"pad":"`), Buffer.alloc(1048576, 0x61), Buffer.from(`"}`)]));
  assert.deepEqual(removeOwnedEntry({ configPath: single, serverPath, keyPaths: standard }), { status: "failed", code: "INVALID_CONFIG" });
  assert.deepEqual(listFiles(path.dirname(single)), ["settings.json"]);

  // The clients in a stand-in user profile, through the command the uninstall script runs.
  const antigravity = write(path.join(profile, ".gemini", "config", "mcp_config.json"), cases[2][1]);
  const t3Code = write(path.join(profile, ".t3", "userdata", "settings.json"), cases[0][1]);
  const openCodeHome = write(path.join(configHome, "opencode", "opencode.jsonc"), openCodeCases[0][1]);
  const openCodeProfile = write(path.join(profile, ".config", "opencode", "opencode.json"), openCodeCases[1][1]);
  const unrelated = write(path.join(profile, ".config", "opencode", "notes.json"), cases[0][1]);
  const strata = write(path.join(profile, ".strata", "data", "state.json"), JSON.stringify({ version: 1, agentTools: { custom: [{ id: "max_ultra_mcp", name: "max-ultra-mcp", kind: "server", address: "C:\\node.exe", args: [serverPath, "--stdio"] }] } }));
  // A free port, so a Strata that really runs on this computer is not asked.
  write(path.join(profile, "Local", "Strata", "shell-prefs.json"), JSON.stringify({ port: 1029 }));
  const reported = JSON.parse(execFileSync(process.execPath, [path.join(__dirname, "..", "core", "client-entry-removal.js"),
    "--package-root", packageRoot, "--user-profile", profile, "--config-home", configHome, "--local-app-data", path.join(profile, "Local")], { encoding: "utf8" }));
  assert.deepEqual(reported.map(outcome => outcome.client + ":" + outcome.status), ["antigravity:removed", "t3code:removed",
    "opencode:missing", "opencode:removed", "opencode:missing", "opencode:removed", "opencode:missing", "opencode:missing", "strata:removed"]);
  assert.deepEqual(JSON.parse(fs.readFileSync(strata, "utf8")), { version: 1, agentTools: { custom: [] } });
  assert.equal(fs.readFileSync(antigravity, "utf8"), cases[2][2]);
  assert.equal(fs.readFileSync(t3Code, "utf8"), cases[0][2]);
  assert.equal(fs.readFileSync(openCodeHome, "utf8"), openCodeCases[0][2]);
  assert.equal(fs.readFileSync(openCodeProfile, "utf8"), openCodeCases[1][2]);
  assert.equal(fs.readFileSync(unrelated, "utf8"), cases[0][1]);
  const before = listFiles(root);
  assert.deepEqual(cleanClientSettings({ packageRoot, userProfile: profile }).map(outcome => outcome.status), ["absent", "absent", "absent", "missing", "missing"]);
  assert.deepEqual(listFiles(root), before);
  assert.equal(before.some(name => name.endsWith(".tmp") || name.endsWith(".bak") || name.endsWith(".lock")), false);
  assert.throws(() => cleanClientSettings({ packageRoot: "relative", userProfile: profile }), { code: "INVALID_OPTIONS" });
  assert.throws(() => execFileSync(process.execPath, [path.join(__dirname, "..", "core", "client-entry-removal.js")], { stdio: "pipe" }));
  console.log("Client entry removal passed: exact text after removal, JSONC, foreign and broken settings, missing files, and the clients in an isolated profile.");
} finally {
  assert(path.resolve(root).startsWith(path.resolve(os.tmpdir()) + path.sep));
  fs.rmSync(root, { recursive: true, force: true });
}
