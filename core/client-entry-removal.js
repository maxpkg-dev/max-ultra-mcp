/* Removes only this package's own server entry from AI client settings files, leaving every other byte as it was.
 * Copyright (c) 2026 Lukianenko Vasyl
 * Project website: https://3dground.net
 * Developed by Lukianenko Vasyl
 */
"use strict";

const fs = require("node:fs");
const path = require("node:path");
const { randomUUID } = require("node:crypto");
const { isDeepStrictEqual } = require("node:util");

const SERVER_NAME = "max-ultra-mcp";
const MAXIMUM_SETTINGS_BYTES = 1048576;

function failure(code, message) { return Object.assign(new Error(message), { code }); }

function skipTrivia(source, cursor) {
  for (;;) {
    const character = source[cursor];
    if (character === " " || character === "\t" || character === "\r" || character === "\n" || (character === "\uFEFF" && cursor === 0)) cursor++;
    else if (character === "/" && source[cursor + 1] === "/") { while (cursor < source.length && source[cursor] !== "\n") cursor++; }
    else if (character === "/" && source[cursor + 1] === "*") {
      const close = source.indexOf("*/", cursor + 2);
      if (close < 0) throw failure("INVALID_CONFIG", "Settings contain an unfinished comment.");
      cursor = close + 2;
    } else return cursor;
  }
}

// Reads JSON and JSONC (comments, trailing commas) into nodes that keep their source ranges, so one member can be cut
// out of the text without serializing the rest again.
function scanDocument(source) {
  let cursor = 0;
  const invalid = () => failure("INVALID_CONFIG", "Settings are not valid JSON.");
  function readString() {
    const start = cursor++;
    while (cursor < source.length && source[cursor] !== '"') cursor += source[cursor] === "\\" ? 2 : 1;
    if (cursor >= source.length) throw invalid();
    cursor++;
    try { return { kind: "string", start, end: cursor, value: JSON.parse(source.slice(start, cursor)) }; } catch { throw invalid(); }
  }
  function readValue(depth) {
    if (depth > 100) throw invalid();
    cursor = skipTrivia(source, cursor);
    const start = cursor;
    const opening = source[cursor];
    if (opening === '"') return readString();
    if (opening === "{" || opening === "[") {
      const isObject = opening === "{";
      const closing = isObject ? "}" : "]";
      const members = [];
      cursor++;
      for (;;) {
        cursor = skipTrivia(source, cursor);
        if (source[cursor] === closing) break;
        if (isObject) {
          if (source[cursor] !== '"') throw invalid();
          const key = readString();
          cursor = skipTrivia(source, cursor);
          if (source[cursor++] !== ":") throw invalid();
          members.push({ key: key.value, keyStart: key.start, value: readValue(depth + 1) });
        } else members.push({ value: readValue(depth + 1) });
        cursor = skipTrivia(source, cursor);
        if (source[cursor] === ",") cursor++;
        else if (source[cursor] !== closing) throw invalid();
      }
      cursor++;
      return { kind: isObject ? "object" : "array", start, end: cursor, members };
    }
    while (cursor < source.length && !/[\s,\]}\/]/.test(source[cursor])) cursor++;
    const raw = source.slice(start, cursor);
    if (!/^(?:true|false|null|-?(?:0|[1-9]\d*)(?:\.\d+)?(?:[eE][+-]?\d+)?)$/.test(raw)) throw invalid();
    return { kind: "scalar", start, end: cursor, raw };
  }
  const root = readValue(0);
  if (skipTrivia(source, cursor) !== source.length || root.kind !== "object") throw invalid();
  return root;
}

// An exact, order-preserving form for comparing two documents: numbers stay as they were written.
function comparable(node, skipped) {
  if (node.kind === "string") return { string: node.value };
  if (node.kind === "scalar") return { scalar: node.raw };
  const members = node.members.filter(member => member !== skipped);
  if (node.kind === "array") return { array: members.map(member => comparable(member.value, skipped)) };
  return { object: members.map(member => [member.key, comparable(member.value, skipped)]) };
}

function findMember(root, keys) {
  let owner = null;
  let member = null;
  let value = root;
  for (const key of keys) {
    if (value.kind !== "object") return null;
    const matches = value.members.filter(candidate => candidate.key === key);
    if (matches.length > 1) throw failure("AMBIGUOUS_CONFIG", "Settings contain duplicate keys.");
    if (matches.length === 0) return null;
    owner = value;
    member = matches[0];
    value = member.value;
  }
  return { owner, member };
}

function comparablePath(value) {
  const resolved = path.resolve(value);
  return process.platform === "win32" ? resolved.toLowerCase() : resolved;
}

// The entry is this package's own only when it starts the server file of this exact installation. T3 Code keeps the
// command one level deeper, under "transport".
function startsServer(entry, serverPath) {
  if (entry.kind !== "object") return false;
  const wanted = comparablePath(serverPath);
  for (const member of entry.members) {
    if (member.key === "transport" && startsServer(member.value, serverPath)) return true;
    if (member.key !== "args" && member.key !== "command") continue;
    const values = member.value.kind === "array" ? member.value.members.map(item => item.value) : [member.value];
    for (const value of values) {
      if (value.kind === "string" && path.isAbsolute(value.value) && comparablePath(value.value) === wanted) return true;
    }
  }
  return false;
}

// Takes the whole lines when the range is alone on them, so no blank line is left behind.
function wholeLines(source, start, end) {
  let lineStart = start;
  while (lineStart > 0 && (source[lineStart - 1] === " " || source[lineStart - 1] === "\t")) lineStart--;
  let lineEnd = end;
  while (source[lineEnd] === " " || source[lineEnd] === "\t") lineEnd++;
  const opensLine = lineStart === 0 || source[lineStart - 1] === "\n";
  const closesLine = lineEnd === source.length || source[lineEnd] === "\n" || source[lineEnd] === "\r";
  if (!opensLine || !closesLine) return [start, end];
  if (source[lineEnd] === "\r") lineEnd++;
  if (source[lineEnd] === "\n") lineEnd++;
  return [lineStart, lineEnd];
}

// The member goes together with exactly one comma: the one after it, or the one before it when it is the last member.
function removalRanges(source, owner, member) {
  const index = owner.members.indexOf(member);
  const after = skipTrivia(source, member.value.end);
  if (source[after] === ",") return [wholeLines(source, member.keyStart, after + 1)];
  if (index === 0) return [wholeLines(source, member.keyStart, member.value.end)];
  const comma = skipTrivia(source, owner.members[index - 1].value.end);
  if (!source.slice(comma + 1, member.keyStart).trim()) return [[comma, member.value.end]];
  return [[comma, comma + 1], wholeLines(source, member.keyStart, member.value.end)];
}

function removeFromText(source, serverPath, keyPaths) {
  let text = source;
  let removed = 0;
  let foreign = false;
  for (const keys of keyPaths) {
    const root = scanDocument(text);
    const found = findMember(root, keys);
    if (!found) continue;
    if (!startsServer(found.member.value, serverPath)) { foreign = true; continue; }
    let updated = text;
    for (const [start, end] of removalRanges(text, found.owner, found.member).sort((first, second) => second[0] - first[0])) {
      updated = updated.slice(0, start) + updated.slice(end);
    }
    if (!isDeepStrictEqual(comparable(scanDocument(updated)), comparable(root, found.member))) {
      throw failure("VERIFY_FAILED", "Other settings would not survive the removal. Nothing was changed.");
    }
    text = updated;
    removed++;
  }
  return { text, removed, foreign };
}

function readSnapshot(configPath) {
  let stat;
  try { stat = fs.lstatSync(configPath); } catch (error) { if (error.code === "ENOENT" || error.code === "ENOTDIR") return null; throw error; }
  if (!stat.isFile()) throw failure("UNSAFE_CONFIG", "Settings must be a regular file.");
  if (stat.size > MAXIMUM_SETTINGS_BYTES) throw failure("INVALID_CONFIG", "Settings exceed the supported size.");
  return fs.readFileSync(configPath);
}

// status: "missing" (no file), "absent" (no entry with this name), "foreign" (the name starts another server and was
// kept), "removed", or "failed" with a code. A failure leaves the file exactly as it was.
function removeOwnedEntry({ configPath, serverPath, keyPaths }) {
  let temporaryPath = "";
  try {
    const original = readSnapshot(configPath);
    if (original === null) return { status: "missing" };
    // UTF-8 is the supported client format; a byte order mark stays in place as the first character.
    const source = new TextDecoder("utf-8", { fatal: true, ignoreBOM: true }).decode(original);
    if (!source.trim()) return { status: "absent" };
    const outcome = removeFromText(source, serverPath, keyPaths);
    if (outcome.removed === 0) return { status: outcome.foreign ? "foreign" : "absent" };
    temporaryPath = configPath + ".max-ultra-" + randomUUID() + ".tmp";
    const descriptor = fs.openSync(temporaryPath, "wx", 0o600);
    try { fs.writeFileSync(descriptor, outcome.text, "utf8"); fs.fsyncSync(descriptor); } finally { fs.closeSync(descriptor); }
    const current = readSnapshot(configPath);
    if (current === null || !current.equals(original)) throw failure("CONFIG_CHANGED", "Settings changed during the removal. The newer file was kept.");
    // A rename inside one folder replaces the file in one step; the client never reads half of it.
    fs.renameSync(temporaryPath, configPath);
    temporaryPath = "";
    return { status: "removed" };
  } catch (error) {
    return { status: "failed", code: typeof error.code === "string" ? error.code : "REMOVE_FAILED" };
  } finally {
    if (temporaryPath) { try { fs.unlinkSync(temporaryPath); } catch { /* The unused draft is removed on a best-effort basis. */ } }
  }
}

// Connect writes the Antigravity and T3 Code entries into their settings files. OpenCode is registered through its
// CLI, which has no command that removes a server: its documentation says to delete the entry from the global
// configuration. Older OpenCode versions keep servers directly under "mcp", newer ones under "mcp.servers".
function clientTargets(userProfile, configHome) {
  const standard = [["mcpServers", SERVER_NAME]];
  const targets = [
    { client: "antigravity", configPath: path.join(userProfile, ".gemini", "config", "mcp_config.json"), keyPaths: standard },
    { client: "t3code", configPath: path.join(userProfile, ".t3", "userdata", "settings.json"), keyPaths: standard }
  ];
  const folders = new Map();
  for (const base of [configHome && path.isAbsolute(configHome) ? configHome : "", path.join(userProfile, ".config")]) {
    if (base) folders.set(comparablePath(path.join(base, "opencode")), path.resolve(base, "opencode"));
  }
  for (const folder of folders.values()) {
    for (const fileName of ["opencode.json", "opencode.jsonc", "config.json"]) {
      targets.push({ client: "opencode", configPath: path.join(folder, fileName), keyPaths: [["mcp", SERVER_NAME], ["mcp", "servers", SERVER_NAME]] });
    }
  }
  return targets;
}

function cleanClientSettings({ packageRoot, userProfile, configHome }) {
  if (!path.isAbsolute(packageRoot || "") || !path.isAbsolute(userProfile || "")) throw failure("INVALID_OPTIONS", "Absolute package and user profile folders are required.");
  const serverPath = path.join(packageRoot, "core", "server.js");
  return clientTargets(path.resolve(userProfile), configHome).map(target => ({
    client: target.client, configPath: target.configPath, ...removeOwnedEntry({ ...target, serverPath })
  }));
}

// Strata keeps its servers in a list and rewrites the whole file while it runs, so its own helper asks a running Strata first.
async function cleanStrata({ packageRoot, userProfile, localAppData, strataHome }) {
  const { remove, strataPaths } = require("./strata-config");
  const options = { userProfile, localAppData, strataHome, serverPath: path.join(packageRoot, "core", "server.js") };
  return { client: "strata", configPath: strataPaths(options).statePath, ...await remove(options) };
}

async function main(flags) {
  const options = { packageRoot: flags["--package-root"], userProfile: flags["--user-profile"], configHome: flags["--config-home"], localAppData: flags["--local-app-data"], strataHome: flags["--strata-home"] };
  const outcomes = cleanClientSettings(options);
  try { outcomes.push(await cleanStrata(options)); } catch { /* The other clients are already cleaned. */ }
  process.stdout.write(JSON.stringify(outcomes) + "\n");
}

module.exports = { cleanClientSettings, removeOwnedEntry, removeFromText };
if (require.main === module) {
  const flags = {};
  for (let index = 2; index < process.argv.length; index += 2) flags[process.argv[index]] = process.argv[index + 1];
  main(flags).catch(error => {
    process.stderr.write(String(error.message) + "\n");
    process.exitCode = 1;
  });
}
