/* Verifies connecting and removing Max Ultra MCP in Strata: its state file while closed, its local API while running (a stand-in server, temporary files).
 * Copyright (c) 2026 Lukianenko Vasyl
 * Project website: https://3dground.net
 * Developed by Lukianenko Vasyl
 */
"use strict";

const assert = require("node:assert/strict");
const fs = require("node:fs");
const http = require("node:http");
const os = require("node:os");
const path = require("node:path");
const { spawn } = require("node:child_process");
const { getMcpTools } = require("../core/tool-catalog");
const { readStatus, connect, remove, candidatePorts, strataPaths, stateWithTool, TOOL_TIMEOUT_SECONDS } = require("../core/strata-config");

const root = fs.mkdtempSync(path.join(os.tmpdir(), "max-ultra-strata-"));
const packageRoot = path.join(root, "Package Folder");
const serverPath = path.join(packageRoot, "core", "server.js");
const nodePath = path.join(packageRoot, "node.exe");
const write = (filePath, text) => { fs.mkdirSync(path.dirname(filePath), { recursive: true }); fs.writeFileSync(filePath, text); return filePath; };
write(serverPath, "// stand-in");
write(nodePath, "");

let count = 0;
function profile(state) {
  const userProfile = path.join(root, "user " + ++count);
  const options = { userProfile, localAppData: path.join(userProfile, "AppData", "Local"), nodePath, serverPath, profile: "core", port: 47635 };
  fs.mkdirSync(userProfile, { recursive: true });
  const paths = strataPaths(options);
  // Every profile has a port of its own, so a Strata that really runs on this computer is never asked.
  write(paths.preferencesPath, JSON.stringify({ port: 1024 + (process.pid * 7 + count) % 20000 }));
  if (state !== undefined) write(paths.statePath, typeof state === "string" ? state : JSON.stringify(state, null, 2));
  const read = () => JSON.parse(fs.readFileSync(paths.statePath, "utf8"));
  const files = () => fs.readdirSync(path.dirname(paths.statePath)).sort();
  return { options, paths, read, files };
}

// The rules Strata 0.2.44 applies to a tool of the user's own (app/host/server/agent/tools-settings.mjs).
function refusal(tool, tools, id) {
  if (!/^[A-Za-z][A-Za-z0-9 _-]{0,39}$/.test(tool.name ?? "")) return "Give the tool a short name: letters, numbers, spaces or hyphens.";
  if (!String(tool.about ?? "").trim() || tool.about.length > 300) return "Say what the tool does, in a sentence.";
  if (tool.kind !== "server" || !tool.address || /[\r\n]/.test(tool.address) || !Array.isArray(tool.args) || tool.args.length > 50) return "Choose how the tool works.";
  if (tool.timeoutSec !== undefined && !(Number(tool.timeoutSec) >= 1 && Number(tool.timeoutSec) <= 3600)) return "Give the time allowed in seconds, from 1 to 3600.";
  return tools.some(known => known.name.toLowerCase() === tool.name.toLowerCase() && known.id !== id) ? "You already have a tool with that name." : "";
}

// Like Strata: settings live in memory, and every change writes the whole file again.
async function strata(fixture, { save = true } = {}) {
  let state = fixture.read();
  const calls = [];
  const custom = () => ((state.agentTools ||= {}).custom ||= []);
  const server = http.createServer((request, response) => {
    let body = "";
    request.on("data", chunk => { body += chunk; });
    request.on("end", () => {
      calls.push(request.method + " " + request.url);
      const answer = (status, value) => { response.writeHead(status, { "content-type": "application/json" }); response.end(JSON.stringify(value)); };
      if (request.headers.origin || request.headers["sec-fetch-site"]) return answer(403, { error: "browser" });
      const value = body ? JSON.parse(body) : null;
      const id = /^\/api\/agent\/tools\/custom\/([A-Za-z0-9_-]+)$/.exec(request.url)?.[1];
      if (request.url === "/api/agent/tools/custom" && request.method === "POST") {
        const refused = refusal(value, custom());
        if (refused) return answer(400, { error: refused });
        custom().push({ id: "max_ultra_mcp", enabled: true, ...value });
      } else if (id && request.method === "PATCH") {
        const refused = refusal(value, custom(), id);
        if (refused) return answer(400, { error: refused });
        Object.assign(custom().find(tool => tool.id === id), value);
      }
      else if (id && request.method === "DELETE") state.agentTools.custom = custom().filter(tool => tool.id !== id);
      else if (request.url === "/api/agent/tools" && request.method === "PUT") for (const [key, on] of Object.entries(value.custom)) custom().find(tool => tool.id === key).enabled = on;
      else if (request.url !== "/api/agent/tools") return answer(404, { error: "Not found" });
      if (request.method !== "GET" && save) fs.writeFileSync(fixture.paths.statePath, JSON.stringify(state, null, 2));
      answer(200, { groups: [], search: { provider: "builtin" }, custom: custom() });
    });
  });
  await new Promise(resolve => server.listen(candidatePorts(fixture.paths)[0], "127.0.0.1", resolve));
  return { calls, close: () => new Promise(resolve => { server.closeAllConnections(); server.close(resolve); }), rewrite: () => fs.writeFileSync(fixture.paths.statePath, JSON.stringify(state, null, 2)) };
}

const other = { id: "notes", name: "Notes", about: "Keeps notes", kind: "command", enabled: true, instructions: "", command: "notes.exe", address: "", args: [], cwd: "", shell: "auto", timeoutSec: 30 };
const settings = () => ({ version: 1, setup: { complete: true }, large: 7, agentTools: { off: ["web"], custom: [other] }, serving: { apiKey: "stand-in" } });

(async () => {
  // Closed: the entry is added once, everything else stays, and the previous file is kept.
  const closed = profile(settings());
  assert.deepEqual(await readStatus(closed.options), { ok: true, running: false, entry: "absent" });
  const before = fs.readFileSync(closed.paths.statePath, "utf8");
  const added = await connect(closed.options);
  assert(added.ok && added.changed && !added.running, JSON.stringify(added));
  assert.equal(fs.readFileSync(added.backupPath, "utf8"), before);
  const saved = closed.read();
  assert.deepEqual(saved.agentTools.custom[0], other);
  const { about, ...entry } = saved.agentTools.custom[1];
  assert(about.length > 20 && about.length <= 300);
  assert.deepEqual(entry, { id: "max_ultra_mcp", enabled: true, name: "max-ultra-mcp", kind: "server", instructions: "", command: "", address: nodePath,
    args: [serverPath, "--stdio", "--profile", "core"], cwd: "", shell: "auto", timeoutSec: TOOL_TIMEOUT_SECONDS });
  saved.agentTools.custom.pop();
  assert.deepEqual(saved, settings());
  assert.equal((await readStatus(closed.options)).entry, "configured");
  const again = await connect(closed.options);
  assert(again.ok && !again.changed && again.backupPath === "");
  assert.equal(closed.files().length, 2, closed.files().join());

  // Turned off, moved and with values of the user's own: connecting repairs the launch and keeps the rest.
  const edited = closed.read();
  Object.assign(edited.agentTools.custom[1], { enabled: false, about: "My own words", timeoutSec: 45 });
  const own = profile(edited);
  assert.equal((await readStatus(own.options)).entry, "disabled");
  edited.agentTools.custom[1].args[0] = "D:\\Old\\core\\server.js";
  write(own.paths.statePath, JSON.stringify(edited));
  assert.equal((await readStatus(own.options)).entry, "outdated");
  assert((await connect(own.options)).ok);
  const repaired = own.read().agentTools.custom[1];
  assert.deepEqual([repaired.enabled, repaired.about, repaired.timeoutSec, repaired.args[0]], [true, "My own words", 45, serverPath]);
  const otherPort = { ...own.options, port: 48000 };
  assert.equal((await readStatus(otherPort)).entry, "outdated");
  assert((await connect(otherPort)).ok);
  assert.deepEqual(own.read().agentTools.custom[1].args.slice(-2), ["--port", "48000"]);

  // Numbers that JavaScript cannot hold survive.
  assert(stateWithTool('{"big": 900719925474099312345, "agentTools": {}}', { address: nodePath, args: [serverPath, "--stdio"] }).includes("900719925474099312345"));

  // Nothing is written for a foreign entry, unknown or broken settings, a full list, a Strata never opened or one that does not answer.
  const foreign = { ...settings(), agentTools: { custom: [{ ...other, name: "Max-Ultra-MCP" }] } };
  const full = { ...settings(), agentTools: { custom: Array.from({ length: 40 }, (_, index) => ({ ...other, id: "t" + index, name: "T" + index })) } };
  for (const [state, code, options] of [[foreign, "ENTRY_CONFLICT"], [{ agentTools: { custom: {} } }, "INVALID_CONFIG"], [{ agentTools: [] }, "INVALID_CONFIG"], ["{ broken", "INVALID_CONFIG"],
    [full, "LIST_FULL"], [undefined, "NO_STATE"], [settings(), "STRATA_BUSY", { processRunning: true }], [settings(), "RUNTIME_MISSING", { serverPath: path.join(root, "gone", "core", "server.js") }]]) {
    const fixture = profile(state);
    const text = state === undefined ? null : fs.readFileSync(fixture.paths.statePath, "utf8");
    const outcome = await connect({ ...fixture.options, ...options });
    assert.equal(outcome.ok, false);
    assert.equal(outcome.error.code, code, JSON.stringify(outcome));
    assert(outcome.error.message.length > 20);
    if (text === null) assert.equal(fs.existsSync(fixture.paths.statePath), false);
    else { assert.equal(fs.readFileSync(fixture.paths.statePath, "utf8"), text); assert.deepEqual(fixture.files(), ["state.json"]); }
  }
  assert.equal((await readStatus(profile().options)).entry, "no_state");
  assert.equal((await readStatus(profile(foreign).options)).entry, "foreign");

  // Running: the change goes through Strata, so its next save keeps it.
  const open = profile(settings());
  let app = await strata(open);
  const live = await connect({ ...open.options, processRunning: true });
  assert(live.ok && live.running && live.changed, JSON.stringify(live));
  app.rewrite();
  assert.equal(open.read().agentTools.custom.length, 2);
  assert.deepEqual(await readStatus(open.options), { ok: true, running: true, entry: "configured" });
  assert.deepEqual(app.calls.filter(call => !call.startsWith("GET")), ["POST /api/agent/tools/custom"]);
  assert.equal((await connect(open.options)).changed, false);
  await app.close();
  const stale = open.read();
  stale.agentTools.custom[1].enabled = false;
  stale.agentTools.custom[1].args[0] = "D:\\Old\\core\\server.js";
  write(open.paths.statePath, JSON.stringify(stale));
  app = await strata(open);
  assert((await connect(open.options)).ok);
  assert.deepEqual(app.calls.filter(call => !call.startsWith("GET")), ["PATCH /api/agent/tools/custom/max_ultra_mcp", "PUT /api/agent/tools"]);
  assert.equal((await readStatus(open.options)).entry, "configured");

  // Uninstall asks a running Strata, and takes out only the entry of the removed installation.
  assert.deepEqual(await remove({ ...open.options, serverPath: path.join(root, "Another", "core", "server.js") }), { status: "foreign" });
  assert.deepEqual(await remove(open.options), { status: "removed" });
  app.rewrite();
  assert.deepEqual(open.read().agentTools.custom, [other]);
  assert.deepEqual(await remove(open.options), { status: "absent" });
  await app.close();
  assert.deepEqual(await remove(closed.options), { status: "removed" });
  assert.deepEqual(closed.read(), settings());
  assert.equal(closed.files().length, 2, "Uninstall leaves no working files");
  assert.deepEqual(await remove(profile().options), { status: "missing" });
  assert.deepEqual(await remove(profile("{ broken").options), { status: "failed", code: "INVALID_CONFIG" });

  // Another user's Strata on the port: this user's file does not change, so the answer alone is not success.
  const shared = profile(settings());
  app = await strata(shared, { save: false });
  assert.equal((await connect(shared.options)).error.code, "VERIFY_FAILED");
  assert.deepEqual(shared.read(), settings());
  await app.close();

  // Strata refuses the change: its reason reaches the user and nothing is written.
  const refusing = profile({ ...settings(), agentTools: { custom: [{ ...other, id: "max_ultra_mcp", name: " max-ultra-mcp ", kind: "server", address: nodePath, args: ["D:\\Old\\core\\server.js", "--stdio"], about: "x".repeat(301) }] } });
  app = await strata(refusing);
  const refused = await connect(refusing.options);
  assert.equal(refused.error.code, "API_FAILED");
  assert.match(refused.error.message, /short name.*Manual setup/);
  await app.close();

  // Strata names a tool mcp__custom-<name>__<tool>; model APIs accept at most 64 characters.
  for (const tool of getMcpTools("core")) assert(("mcp__custom-max-ultra-mcp__" + tool.name).length <= 64, tool.name);

  // A port chosen in Strata, the one it moved to, and values it would ignore.
  const ports = profile();
  const chosen = candidatePorts(ports.paths)[0];
  write(ports.paths.fallbackPath, JSON.stringify({ wanted: chosen, port: 51000 }));
  assert.deepEqual(candidatePorts(ports.paths), [chosen, 51000]);
  write(ports.paths.preferencesPath, JSON.stringify({ port: 80 }));
  assert.deepEqual(candidatePorts(ports.paths), [47831]);

  // The command the setup script runs.
  const command = profile(settings());
  const run = action => new Promise(resolve => {
    const child = spawn(process.execPath, [path.join(__dirname, "..", "core", "strata-config.js"), "--action", action, "--user-profile", command.options.userProfile,
      "--local-app-data", command.options.localAppData, "--node", nodePath, "--server", serverPath, "--profile", "core", "--port", "47635"]);
    let output = "";
    child.stdout.on("data", chunk => { output += chunk; });
    child.on("close", code => resolve([code, JSON.parse(output)]));
  });
  assert.deepEqual(await run("status"), [0, { ok: true, running: false, entry: "absent" }]);
  assert.equal((await run("connect"))[1].ok, true);
  assert.equal((await run("status"))[1].entry, "configured");
  write(command.paths.statePath, "{ broken");
  assert.equal((await run("status"))[0], 1);
  console.log("Strata setup tests passed: closed and running Strata, repair, foreign and broken settings, shared port, uninstall and the command line.");
})().finally(() => {
  assert(path.resolve(root).startsWith(path.resolve(os.tmpdir()) + path.sep));
  fs.rmSync(root, { recursive: true, force: true });
}).catch(error => { console.error(error); process.exitCode = 1; });
