/* Reads, connects and removes Max Ultra MCP in Strata: through its local API while Strata runs, in its state file while it is closed.
 * Copyright (c) 2026 Lukianenko Vasyl
 * Project website: https://3dground.net
 * Developed by Lukianenko Vasyl
 */
"use strict";

const fs = require("node:fs");
const http = require("node:http");
const path = require("node:path");
const { isDeepStrictEqual } = require("node:util");
const { installConfiguration, parseDocument } = require("./antigravity-config");

const TOOL_NAME = "max-ultra-mcp";
const TOOL_ABOUT = "Controls the open Autodesk 3ds Max: inspects and edits the scene, runs MAXScript, captures the viewport and renders.";
// Strata allows 120 seconds for a tool call by default; a long script in 3ds Max can need more.
const TOOL_TIMEOUT_SECONDS = 600;
const USUAL_PORT = 47831;
const MAXIMUM_STATE_BYTES = 16777216;
const MAXIMUM_CUSTOM_TOOLS = 40;

function failure(code, message) { return Object.assign(new Error(message), { code }); }
const isObject = value => Boolean(value) && typeof value === "object" && !Array.isArray(value);

function samePath(first, second) {
  const [left, right] = [path.resolve(first), path.resolve(second)];
  return process.platform === "win32" ? left.toLowerCase() === right.toLowerCase() : left === right;
}

// Strata keeps chats and settings in STRATA_HOME or ~/.strata, and the choices of its window (such as the port) in %LOCALAPPDATA%\Strata.
function strataPaths({ userProfile, localAppData, strataHome }) {
  if (!path.isAbsolute(userProfile || "")) throw failure("INVALID_OPTIONS", "An absolute user profile folder is required.");
  const home = strataHome && path.isAbsolute(strataHome) ? strataHome : path.join(userProfile, ".strata");
  const desktop = path.join(localAppData && path.isAbsolute(localAppData) ? localAppData : path.join(userProfile, "AppData", "Local"), "Strata");
  return { statePath: path.join(home, "data", "state.json"), preferencesPath: path.join(desktop, "shell-prefs.json"), fallbackPath: path.join(desktop, "shell-fallback-port.json") };
}

function readSmallJson(filePath) {
  try { return JSON.parse(fs.readFileSync(filePath, "utf8").replace(/^\uFEFF/, "")); } catch { return null; }
}

const isPort = value => Number.isInteger(value) && value >= 1024 && value <= 65535;

// The port chosen in Strata's settings or its usual one, then the one it moved to when that was taken.
function candidatePorts(paths) {
  const chosen = readSmallJson(paths.preferencesPath)?.port;
  const wanted = isPort(chosen) ? chosen : USUAL_PORT;
  const fallback = readSmallJson(paths.fallbackPath);
  return fallback?.wanted === wanted && isPort(fallback.port) && fallback.port !== wanted ? [wanted, fallback.port] : [wanted];
}

function request(port, method, route, body, timeout) {
  return new Promise((resolve, reject) => {
    const payload = body === undefined ? null : Buffer.from(JSON.stringify(body), "utf8");
    const call = http.request({ host: "127.0.0.1", port, method, path: route, agent: false,
      headers: payload ? { "content-type": "application/json", "content-length": payload.length } : {} }, response => {
      const chunks = [];
      let size = 0;
      response.on("data", chunk => { size += chunk.length; if (size > 4194304) call.destroy(new Error("Answer too large")); else chunks.push(chunk); });
      response.on("error", reject);
      response.on("end", () => {
        let parsed = null;
        try { parsed = JSON.parse(Buffer.concat(chunks).toString("utf8")); } catch { /* Not Strata, or an error page. */ }
        resolve({ status: response.statusCode, body: parsed });
      });
    });
    const timer = setTimeout(() => call.destroy(new Error("Timed out")), timeout);
    call.on("close", () => clearTimeout(timer));
    call.on("error", reject);
    call.end(payload || undefined);
  });
}

// Only an answer in the shape of Strata's own tool settings counts; another program may hold the port.
const isToolView = body => isObject(body) && Array.isArray(body.groups) && Array.isArray(body.custom) && isObject(body.search);

async function findRunning(paths, timeout = 1500) {
  const answers = await Promise.all(candidatePorts(paths).map(async port => {
    try {
      const answer = await request(port, "GET", "/api/agent/tools", undefined, timeout);
      return answer.status === 200 && isToolView(answer.body) ? { port, custom: answer.body.custom } : null;
    } catch { return null; }
  }));
  return answers.find(Boolean) || null;
}

function readState(paths) {
  let stat;
  try { stat = fs.lstatSync(paths.statePath); } catch (error) { if (error.code === "ENOENT" || error.code === "ENOTDIR") return null; throw error; }
  if (!stat.isFile() || stat.size > MAXIMUM_STATE_BYTES) throw failure("INVALID_CONFIG", "Strata's settings file cannot be used.");
  return customTools(parseDocument(new TextDecoder("utf-8", { fatal: true }).decode(fs.readFileSync(paths.statePath))).parsed);
}

// Strata starts from an empty list when these are missing; any other shape is not ours to replace.
function customTools(state) {
  if (state.agentTools === undefined || state.agentTools === null) return [];
  if (!isObject(state.agentTools)) throw failure("INVALID_CONFIG", "Strata's tool settings have an unknown format. Nothing was changed.");
  if (state.agentTools.custom === undefined || state.agentTools.custom === null) return [];
  if (!Array.isArray(state.agentTools.custom)) throw failure("INVALID_CONFIG", "Strata's tool list has an unknown format. Nothing was changed.");
  return state.agentTools.custom;
}

const findTool = tools => tools.find(tool => isObject(tool) && String(tool.name ?? "").trim().toLowerCase() === TOOL_NAME);

function isOwnTool(tool) {
  return tool.kind === "server" && typeof tool.address === "string" && /(?:^|[\\/])node(?:\.exe)?$/i.test(tool.address) && Array.isArray(tool.args) &&
    typeof tool.args[0] === "string" && /(?:^|[\\/])core[\\/]server\.js$/i.test(tool.args[0]) && tool.args[1] === "--stdio";
}

function wantedLaunch({ nodePath, serverPath, profile = "core", port = 47635 }) {
  if (!path.isAbsolute(nodePath || "") || !path.isAbsolute(serverPath || "") || !["core", "archviz", "full"].includes(profile) ||
      !Number.isInteger(port) || port < 1 || port > 65535) throw failure("INVALID_OPTIONS", "The runtime paths, profile, or port are invalid.");
  if (!fs.existsSync(nodePath) || !fs.existsSync(serverPath)) throw failure("RUNTIME_MISSING", "The runtime is unavailable.");
  const args = [path.resolve(serverPath), "--stdio", "--profile", profile];
  if (port !== 47635) args.push("--port", String(port));
  return { address: path.resolve(nodePath), args };
}

function matches(tool, launch) {
  return isOwnTool(tool) && samePath(tool.address, launch.address) && samePath(tool.args[0], launch.args[0]) && isDeepStrictEqual(tool.args.slice(1).map(String), launch.args.slice(1));
}

function describe(tools, launch) {
  const tool = findTool(tools);
  if (!tool) return "absent";
  if (!isOwnTool(tool)) return "foreign";
  if (!matches(tool, launch)) return "outdated";
  return tool.enabled === false ? "disabled" : "configured";
}

// entry: configured, disabled, outdated, foreign, absent, or no_state when Strata was never opened.
async function readStatus(options) {
  const paths = strataPaths(options);
  const running = await findRunning(paths, options.timeout);
  const tools = running ? running.custom : readState(paths);
  return { ok: true, running: Boolean(running), entry: tools === null ? "no_state" : describe(tools, wantedLaunch(options)) };
}

const CONFLICT = "Strata already has a tool named max-ultra-mcp that starts something else. Rename or remove it in Strata under Settings > Tools, then connect again.";

// The file is edited only while Strata is closed: a running Strata keeps its settings in memory and writes the whole file again.
function stateWithTool(source, launch) {
  const state = parseDocument(source).parsed;
  const tools = customTools(state);
  const existing = findTool(tools);
  if (existing && !isOwnTool(existing)) throw failure("ENTRY_CONFLICT", CONFLICT);
  if (existing && matches(existing, launch) && existing.enabled !== false) return source;
  if (!existing && tools.length >= MAXIMUM_CUSTOM_TOOLS) throw failure("LIST_FULL", "Strata's own tool list is full. Remove a tool in Strata under Settings > Tools, then connect again.");
  let entry;
  if (existing) entry = { ...existing, enabled: true, ...launch };
  else {
    let id = "max_ultra_mcp";
    for (let number = 2; tools.some(tool => tool?.id === id); number++) id = "max_ultra_mcp_" + number;
    entry = { id, enabled: true, name: TOOL_NAME, about: TOOL_ABOUT, kind: "server", instructions: "", command: "", ...launch, cwd: "", shell: "auto", timeoutSec: TOOL_TIMEOUT_SECONDS };
  }
  const custom = existing ? tools.map(tool => tool === existing ? entry : tool) : [...tools, entry];
  return serializeState(source, { ...state, agentTools: { ...state.agentTools, custom } });
}

function stateWithoutTool(source, serverPath) {
  const state = parseDocument(source).parsed;
  const tools = customTools(state);
  const existing = findTool(tools);
  if (!existing || !isOwnTool(existing) || !samePath(existing.args[0], serverPath)) return source;
  return serializeState(source, { ...state, agentTools: { ...state.agentTools, custom: tools.filter(tool => tool !== existing) } });
}

// Everything except our own tool must read back exactly as it was.
function serializeState(source, state) {
  const text = JSON.stringify(state, null, 2);
  const others = document => {
    const tools = customTools(document);
    const own = findTool(tools);
    return { ...document, agentTools: { ...document.agentTools, custom: tools.filter(tool => tool !== own) } };
  };
  if (!isDeepStrictEqual(others(parseDocument(source).parsed), others(parseDocument(text).parsed))) throw failure("VERIFY_FAILED", "Other settings did not survive serialization. Nothing was changed.");
  return text;
}

async function send(port, method, route, body) {
  let answer;
  try { answer = await request(port, method, route, body, 10000); }
  catch { throw failure("API_FAILED", "Strata did not answer. Quit Strata completely, then connect again."); }
  if (answer.status !== 200 || !isToolView(answer.body)) {
    const reason = typeof answer.body?.error === "string" ? answer.body.error : answer.body?.error?.message;
    throw failure("API_FAILED", "Strata did not accept the change" + (typeof reason === "string" && reason ? ": " + reason.slice(0, 200) : ".") + " Add the server in Strata under Settings > Tools with the values on the Manual setup tab.");
  }
  return answer.body.custom;
}

// The port is shared by every Windows user on the computer, so the change must also be in this user's own file.
async function savedInFile(paths, expected) {
  for (let attempt = 0; attempt < 10; attempt++) {
    try { if (expected(readState(paths) || [])) return true; } catch { /* Strata is writing the file. */ }
    await new Promise(resolve => setTimeout(resolve, 150));
  }
  return false;
}

async function connect(options) {
  try {
    const paths = strataPaths(options);
    const launch = wantedLaunch(options);
    const running = await findRunning(paths, options.timeout);
    if (running) {
      const existing = findTool(running.custom);
      if (existing && !isOwnTool(existing)) throw failure("ENTRY_CONFLICT", CONFLICT);
      let tools = running.custom;
      if (!existing) tools = await send(running.port, "POST", "/api/agent/tools/custom", { name: TOOL_NAME, about: TOOL_ABOUT, kind: "server", ...launch, timeoutSec: TOOL_TIMEOUT_SECONDS });
      else if (!matches(existing, launch)) {
        // Strata keeps the time allowed when the change does not name it; the description may be the user's own.
        tools = await send(running.port, "PATCH", "/api/agent/tools/custom/" + encodeURIComponent(existing.id), { name: existing.name, about: existing.about || TOOL_ABOUT, kind: "server", ...launch });
      }
      const saved = findTool(tools);
      if (saved && saved.enabled === false) tools = await send(running.port, "PUT", "/api/agent/tools", { custom: { [saved.id]: true } });
      if (describe(tools, launch) !== "configured") throw failure("VERIFY_FAILED", "Strata did not keep the change. Refresh status and retry.");
      if (!await savedInFile(paths, list => describe(list, launch) === "configured")) throw failure("VERIFY_FAILED", "Strata answered, but its settings file did not change. Quit Strata completely, then connect again.");
      return { ok: true, running: true, changed: tools !== running.custom, backupPath: "" };
    }
    // A Strata that is starting or hangs would write its old settings over ours.
    if (options.processRunning) throw failure("STRATA_BUSY", "Strata is open but does not answer. Wait until it has started, or quit it completely, then connect again.");
    if (readState(paths) === null) throw failure("NO_STATE", "Open Strata once so it creates its settings, then connect again.");
    const outcome = installConfiguration({ configPath: paths.statePath, maximumBytes: MAXIMUM_STATE_BYTES, update: source => stateWithTool(source, launch) });
    return { running: false, ...outcome };
  } catch (error) {
    // Our own codes have an underscore; system codes such as EBUSY and Node's ERR_ ones carry no text for the user.
    const known = /^[A-Z]+_[A-Z_]+$/.test(error.code || "") && !error.code.startsWith("ERR_");
    return { ok: false, changed: false, error: { code: error.code || "INSTALL_FAILED", message: known ? error.message : "Could not read or update Strata's settings. Refresh status and retry." } };
  }
}

// For uninstall, with the outcome words of client-entry-removal.js: missing, absent, foreign, removed, failed.
async function remove(options) {
  try {
    const paths = strataPaths(options);
    const state = readState(paths);
    const own = tools => { const tool = findTool(tools); return !tool ? "absent" : isOwnTool(tool) && samePath(tool.args[0], options.serverPath) ? "own" : "foreign"; };
    const running = await findRunning(paths, options.timeout);
    if (state === null) return { status: "missing" };
    // This user's file decides: a Strata of another Windows user may hold the port.
    const found = own(state);
    if (found !== "own") return { status: found };
    if (running && own(running.custom) === "own") {
      await send(running.port, "DELETE", "/api/agent/tools/custom/" + encodeURIComponent(findTool(running.custom).id));
      return await savedInFile(paths, list => own(list) === "absent") ? { status: "removed" } : { status: "failed", code: "VERIFY_FAILED" };
    }
    const outcome = installConfiguration({ configPath: paths.statePath, maximumBytes: MAXIMUM_STATE_BYTES, backup: false, update: source => stateWithoutTool(source, options.serverPath) });
    return outcome.ok ? { status: "removed" } : { status: "failed", code: outcome.error.code };
  } catch (error) { return { status: "failed", code: typeof error.code === "string" ? error.code : "REMOVE_FAILED" }; }
}

module.exports = { readStatus, connect, remove, strataPaths, candidatePorts, stateWithTool, stateWithoutTool, TOOL_TIMEOUT_SECONDS };
if (require.main === module) {
  const flags = {};
  for (let index = 2; index < process.argv.length; index += 2) flags[process.argv[index]] = process.argv[index + 1];
  const options = { userProfile: flags["--user-profile"], localAppData: flags["--local-app-data"], strataHome: flags["--strata-home"], nodePath: flags["--node"], serverPath: flags["--server"],
    profile: flags["--profile"], port: Number(flags["--port"] || 47635), processRunning: flags["--process-running"] === "true" };
  const work = flags["--action"] === "connect" ? connect(options) : readStatus(options);
  work.catch(error => ({ ok: false, error: { code: error.code || "CHECK_FAILED", message: "Could not read Strata's settings." } })).then(outcome => {
    process.stdout.write(JSON.stringify(outcome) + "\n");
    process.exitCode = outcome.ok ? 0 : 1;
  });
}
