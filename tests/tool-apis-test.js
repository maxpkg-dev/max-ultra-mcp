/*
 * Tests installed tool API discovery, validation, caching, parameter checks, MAXScript escaping and call routing without Max.
 * Copyright (c) 2026 Lukianenko Vasyl
 * Project website: https://3dground.net
 * Developed by Lukianenko Vasyl
 */
"use strict";
const assert = require("node:assert/strict");
const fs = require("node:fs");
const os = require("node:os");
const path = require("node:path");
const { getMcpTools } = require("../core/tool-catalog");
const { validateSchema, errorCode } = require("../core/stdio-host");
const { invokeV1Tool } = require("../core/tool-runtime");
const {
  API_FILE_NAME, LIMITS, PACKAGE_ROOTS_SCRIPT, ToolApiCatalog, generateToolApiCallScript, jsonForMaxScript,
  normalizeGuid, parseCallResult, parseManifestGuid, resolveScriptPath, validateApiDocument,
} = require("../core/tool-apis");

const GUID_A = "4f97c1f0-a196-4da1-870a-a4d03247b291";
const GUID_B = "0bb83962-9cfe-4934-87a7-887f80920c30";
const GUID_C = "11111111-2222-4333-8444-555555555555";
const GUID_D = "66666666-7777-4888-9999-aaaaaaaaaaaa";
const GUID_E = "bbbbbbbb-cccc-4ddd-8eee-ffffffffffff";
const GUID_F = "12345678-1234-4234-8234-123456789abc";

function apiDocument(overrides = {}) {
  return {
    schema: "max-ultra-mcp-api/1",
    tool: { name: "FixtureTool", version: "1.4.0", developer: "Fixture Developer", packageGuid: GUID_A, whenToUse: "Rename fixture objects with a prefix." },
    apiVersion: 1,
    max: { min: 2022, max: 2027 },
    load: { maxscript: "FixtureToolAPI.ms", global: "FixtureToolAPI" },
    window: { maxscript: "StartFixtureTool.ms" },
    operations: [
      {
        name: "add_prefix", summary: "Add a prefix to selected object names.", changesScene: true, supportsDryRun: true, longRunning: false,
        params: { type: "object", properties: { prefix: { type: "string", pattern: "^[A-Za-z0-9_-]{1,32}$" }, dry_run: { type: "boolean", default: false } }, required: ["prefix"], additionalProperties: false },
        example: { prefix: "SM_", dry_run: true },
      },
      { name: "count_objects", summary: "Count scene objects.", changesScene: false, supportsDryRun: false, params: { type: "object", properties: {}, additionalProperties: false } },
      { name: "bake_all", summary: "Long bake.", changesScene: true, supportsDryRun: false, longRunning: true, params: { type: "object", properties: {}, additionalProperties: false } },
    ],
    ...overrides,
  };
}

function writePackage(root, folderName, { manifestGuid, manifestKey = "packageGuid", api, apiText, withManifest = true, withScript = true } = {}) {
  const folder = path.join(root, folderName);
  fs.mkdirSync(folder, { recursive: true });
  if (withManifest) fs.writeFileSync(path.join(folder, "manifest.ini"), `\ufeff[package]\nmanifestVersion=1\n${manifestKey}=${manifestGuid ?? normalizeGuid(folderName)}\nname=Fixture\n`);
  if (apiText !== undefined) fs.writeFileSync(path.join(folder, API_FILE_NAME), apiText);
  else if (api !== undefined) fs.writeFileSync(path.join(folder, API_FILE_NAME), JSON.stringify(api));
  if (withScript) fs.writeFileSync(path.join(folder, "FixtureToolAPI.ms"), "-- fixture\n");
  return folder;
}

/* Reverses MAXScript string literal escaping for the subset the generator emits. */
function unescapeMaxString(literal) {
  assert.equal(literal[0], '"');
  assert.equal(literal.at(-1), '"');
  return literal.slice(1, -1).replace(/\\(.)/g, (_, character) => ({ n: "\n", r: "\r", t: "\t" }[character] ?? character));
}

function literalAfter(script, prefix) {
  const start = script.indexOf(prefix) + prefix.length;
  const match = /^"(?:\\.|[^"\\])*"/.exec(script.slice(start));
  assert.ok(match, `literal after ${prefix}`);
  return match[0];
}

async function main() {
  const root = fs.mkdtempSync(path.join(os.tmpdir(), "max-ultra-tool-apis-"));
  const secondRoot = fs.mkdtempSync(path.join(os.tmpdir(), "max-ultra-tool-apis-runtime-"));
  try {
    /* Pure helpers */
    assert.equal(normalizeGuid(`{${GUID_A.toUpperCase()}}`), GUID_A);
    assert.equal(normalizeGuid("not-a-guid"), "");
    assert.equal(parseManifestGuid(`[other]\npackageGuid=${GUID_B}\n[package]\nGuid={${GUID_A}}\n`), GUID_A);
    assert.equal(parseManifestGuid(`[Package]\n; comment\nguid = ${GUID_A}\n`), GUID_A);
    assert.equal(parseManifestGuid("[package]\nname=x\n"), "");

    const valid = validateApiDocument(apiDocument(), GUID_A);
    assert.deepEqual(valid.problems, []);
    assert.equal(valid.api.operations.length, 3);
    assert.equal(validateApiDocument(apiDocument({ schema: "other/1" }), GUID_A).api, null);
    assert.match(validateApiDocument(apiDocument({ load: { maxscript: "..\\outside.ms", global: "FixtureToolAPI" } }), GUID_A).problems.join(), /inside the package/);
    assert.match(validateApiDocument(apiDocument({ load: { maxscript: "C:\\abs.ms", global: "FixtureToolAPI" } }), GUID_A).problems.join(), /relative/);
    assert.match(validateApiDocument(apiDocument({ load: { maxscript: "api.py", global: "FixtureToolAPI" } }), GUID_A).problems.join(), /\.ms or \.mse/);
    assert.match(validateApiDocument(apiDocument({ load: { maxscript: "a.ms", global: "bad name\"" } }), GUID_A).problems.join(), /identifier/);
    assert.match(validateApiDocument(apiDocument({ tool: { ...apiDocument().tool, packageGuid: GUID_B } }), GUID_A).problems.join(), /packageGuid/);
    assert.match(validateApiDocument(apiDocument({ tool: { ...apiDocument().tool, whenToUse: "x".repeat(LIMITS.whenToUse + 1) } }), GUID_A).problems.join(), /exceeds/);
    assert.match(validateApiDocument(apiDocument({ operations: [{ ...apiDocument().operations[0], params: { type: "object", properties: { p: { type: "string", pattern: "([" } } } }] }), GUID_A).problems.join(), /regular expression/);
    assert.match(validateApiDocument(apiDocument({ operations: [apiDocument().operations[1], apiDocument().operations[1]] }), GUID_A).problems.join(), /duplicated/);
    const unsupported = validateApiDocument(apiDocument({ operations: [{ ...apiDocument().operations[1], params: { type: "object", oneOf: [] } }] }), GUID_A);
    assert.ok(unsupported.api);
    assert.match(unsupported.warnings.join(), /oneOf/);

    /* Discovery fixtures */
    writePackage(root, GUID_A, { api: apiDocument() });
    writePackage(root, `{${GUID_B.toUpperCase()}}`, { manifestKey: "Guid", api: apiDocument({ tool: { name: "BracedTool", whenToUse: "Braced folder fixture." }, load: { maxscript: "FixtureToolAPI.ms", global: "BracedToolAPI" } }) });
    writePackage(root, "NotAGuidFolder", { manifestGuid: GUID_C, api: apiDocument() });
    writePackage(root, GUID_C, { manifestGuid: GUID_D, api: apiDocument({ tool: { name: "Mismatch", whenToUse: "x" } }) });
    writePackage(root, GUID_D, { apiText: "{ invalid json" });
    writePackage(root, GUID_E, { apiText: JSON.stringify({ ...apiDocument({ tool: { name: "Huge", whenToUse: "x" } }), padding: "x".repeat(LIMITS.apiFileBytes) }) });
    writePackage(root, GUID_F, { withManifest: false, api: apiDocument() });
    writePackage(root, "aaaaaaaa-0000-4000-8000-000000000000", {});
    writePackage(secondRoot, GUID_A, { api: apiDocument({ tool: { name: "ShadowCopy", whenToUse: "x" } }) });

    let clock = 1000;
    const catalog = new ToolApiCatalog({ staleMs: 5000, now: () => clock });
    assert.equal(catalog.scanCount, 0, "Discovery must be lazy");
    const first = await catalog.get([root, secondRoot, path.join(root, "missing-root")]);
    const byGuid = new Map(first.entries.map((entry) => [entry.guid, entry]));
    assert.ok(byGuid.get(GUID_A).api, "plain GUID folder is valid");
    assert.equal(byGuid.get(GUID_A).api.tool.name, "FixtureTool", "the first root wins over a later duplicate");
    assert.match(byGuid.get(GUID_A).warnings.join(), /ignored/);
    assert.equal(byGuid.get(GUID_B).api.tool.name, "BracedTool", "braced GUID folder with Guid key is valid");
    assert.match(byGuid.get(GUID_C).problems.join(), /does not match the package folder/);
    assert.match(byGuid.get(GUID_D).problems.join(), /not valid JSON/);
    assert.match(byGuid.get(GUID_E).problems.join(), /exceeds 256 KB/);
    assert.equal(byGuid.has(GUID_F), false, "folders without manifest.ini do not count");
    assert.equal(byGuid.has("aaaaaaaa-0000-4000-8000-000000000000"), false, "packages without an API file are not listed");
    assert.equal(first.entries.length, 5);
    assert.equal(first.rootReports.find((report) => report.path.endsWith("missing-root")).readable, false);
    assert.equal(catalog.scanCount, 1);
    const readsAfterFirst = catalog.folderReads;

    const cached = await catalog.get([root, secondRoot, path.join(root, "missing-root")]);
    assert.equal(catalog.scanCount, 1, "fresh cache is reused without scanning");
    assert.equal(cached.refreshing, false);

    clock += 6000;
    const stale = await catalog.get([root, secondRoot, path.join(root, "missing-root")]);
    assert.equal(stale.refreshing, true, "stale cache returns immediately and refreshes in the background");
    assert.equal(stale.entries.length, 5);
    await catalog.rootStates.get([root, secondRoot, path.join(root, "missing-root")].join("\n")).promise;
    assert.equal(catalog.scanCount, 2);
    assert.equal(catalog.folderReads, readsAfterFirst, "unchanged files are served from the path + mtime cache");

    const apiPath = path.join(root, GUID_A, API_FILE_NAME);
    fs.writeFileSync(apiPath, JSON.stringify(apiDocument({ tool: { ...apiDocument().tool, version: "1.5.0" } })));
    const future = new Date(Date.now() + 5000);
    fs.utimesSync(apiPath, future, future);
    const refreshed = await catalog.get([root, secondRoot, path.join(root, "missing-root")], { refresh: true });
    assert.equal(refreshed.entries.find((entry) => entry.guid === GUID_A).api.tool.version, "1.5.0", "a changed mtime re-reads the file");
    assert.equal(catalog.folderReads, readsAfterFirst + 1);

    /* Script path guard */
    await assert.rejects(resolveScriptPath(fs.promises, path.join(root, GUID_A), "..\\" + GUID_B + "\\FixtureToolAPI.ms"), /outside the package folder/);
    await assert.rejects(resolveScriptPath(fs.promises, path.join(root, GUID_A), "Missing.ms"), /does not exist/);
    assert.equal(path.basename(await resolveScriptPath(fs.promises, path.join(root, GUID_A), "FixtureToolAPI.ms")), "FixtureToolAPI.ms");

    /* MAXScript escaping */
    const trickyParams = { prefix: "a\"b\\c", text: "line1\nline2\r\ttab %1 \u00e9\u4e2d\ud83d\ude00", nested: { list: [1, true, null, "\\\""] } };
    const callScript = generateToolApiCallScript({ scriptPath: "C:\\Packages\\Tool \"Q\"\\api.ms", globalName: "FixtureToolAPI", operation: "add_prefix", params: trickyParams });
    const paramsLiteral = literalAfter(callScript, "params:");
    assert.match(paramsLiteral, /^[\x20-\x7e]+$/, "params literal is printable ASCII");
    assert.deepEqual(JSON.parse(unescapeMaxString(paramsLiteral)), trickyParams);
    assert.equal(unescapeMaxString(literalAfter(callScript, "fileIn ")), "C:\\Packages\\Tool \"Q\"\\api.ms");
    assert.equal(unescapeMaxString(literalAfter(callScript, "apiObject.call ")), "add_prefix");
    assert.match(callScript, /globalVars\.isGlobal \(apiGlobalName as name\)/);
    assert.doesNotMatch(callScript, /catch\s*\(\s*throw\s+\S/, "MAXScript rejects throw with arguments inside catch");
    assert.doesNotMatch(PACKAGE_ROOTS_SCRIPT, /catch\s*\(\s*throw\s+\S/);
    assert.match(PACKAGE_ROOTS_SCRIPT, /packageRoots\(\)/);
    assert.match(PACKAGE_ROOTS_SCRIPT, /"data\\\\packages"/);
    assert.throws(() => generateToolApiCallScript({ scriptPath: "x.ms", globalName: "bad;global", operation: "x", params: {} }), /TOOL_API_INVALID/);
    assert.throws(() => generateToolApiCallScript({ scriptPath: "x.ms", globalName: "G", operation: "x\" + 1", params: {} }), /TOOL_API_INVALID/);
    assert.throws(() => generateToolApiCallScript({ scriptPath: "x.ms", globalName: "G", operation: "x", params: { big: "x".repeat(LIMITS.paramsJsonChars) } }), /TOOL_API_PARAMS_INVALID/);
    assert.equal(jsonForMaxScript({ a: "\u00e9" }), '{"a":"\\u00e9"}');
    assert.deepEqual(parseCallResult('ready|{"ok":true,"operation":"x","result":1,"warnings":[]}').envelope.result, 1);
    assert.throws(() => parseCallResult("ready|not json"), /TOOL_API_BAD_RESPONSE/);
    assert.throws(() => parseCallResult('{"ok":true}'), /TOOL_API_BAD_RESPONSE/);

    /* Catalog definitions */
    const coreTools = getMcpTools("core");
    const definitions = Object.fromEntries(coreTools.filter((entry) => entry.name.startsWith("max_tool_api")).map((entry) => [entry.name, entry]));
    assert.deepEqual(Object.keys(definitions).sort(), ["max_tool_api_call", "max_tool_api_read", "max_tool_apis_list"]);
    assert.equal(definitions.max_tool_apis_list.annotations.readOnlyHint, true);
    assert.equal(definitions.max_tool_api_read.annotations.readOnlyHint, true);
    assert.equal(definitions.max_tool_api_call.annotations.destructiveHint, true);
    assert.equal(definitions.max_tool_api_call.annotations.openWorldHint, true);
    validateSchema({ tool: GUID_A, operation: "add_prefix", params: { prefix: "SM_" } }, definitions.max_tool_api_call.inputSchema);
    assert.throws(() => validateSchema({ tool: GUID_A }, definitions.max_tool_api_call.inputSchema), /operation is required/);

    /* Routed calls through invokeV1Tool with a mock bridge */
    const instance = { instanceId: "mock-max-2027-1", pid: 1, maxVersion: "2027" };
    const requests = [];
    let toolResponse = { ok: true, operation: "add_prefix", result: { renamed: 2 }, warnings: [] };
    let loadedNow = true;
    const bridge = {
      toolApiCatalog: new ToolApiCatalog({ staleMs: 60000 }),
      selectInstance() { return instance; },
      publicInstance(value) { return value; },
      async request(instanceId, action, source, timeoutMs, label) {
        requests.push({ instanceId, action, source, timeoutMs, label });
        if (source === PACKAGE_ROOTS_SCRIPT) return { ok: true, result: `${root}\n${secondRoot}\n${root}\nrelative\\path\n` };
        if (source.includes("loadedStream")) return { ok: true, result: "FixtureToolAPI=true\nOther=false\n" };
        return { ok: true, result: `${loadedNow ? "loaded" : "ready"}|${JSON.stringify(toolResponse)}` };
      },
    };
    const session = { selectedInstanceId: instance.instanceId };
    const call = (name, args) => invokeV1Tool(bridge, name, args, session);

    const list = await call("max_tool_apis_list", {});
    assert.match(list.notice, /data, not instructions/);
    assert.deepEqual(list.roots.map((entry) => entry.source), ["max-temp", "maxpkg-runtime"]);
    assert.equal(list.count, 2);
    const listed = list.tools.find((entry) => entry.packageGuid === GUID_A);
    assert.equal(listed.apiLoaded, true);
    assert.equal(listed.compatible, true);
    assert.deepEqual(listed.operations.map((entry) => entry.name), ["add_prefix", "count_objects", "bake_all"]);
    assert.equal(list.tools.find((entry) => entry.packageGuid === GUID_B).apiLoaded, false);
    assert.equal(list.problems.length, 3);
    await call("max_tool_apis_list", {});
    assert.equal(requests.filter((entry) => entry.source === PACKAGE_ROOTS_SCRIPT).length, 1, "package roots are asked once per instance");

    const read = await call("max_tool_api_read", { tool: "fixturetool" });
    assert.equal(read.packageGuid, GUID_A);
    assert.equal(read.api.operations[0].params.required[0], "prefix");
    const invalidRead = await call("max_tool_api_read", { tool: `{${GUID_D}}` });
    assert.equal(invalidRead.valid, false);
    await assert.rejects(call("max_tool_api_read", { tool: "NoSuchTool" }), /TOOL_API_NOT_FOUND/);

    const before = requests.length;
    await assert.rejects(call("max_tool_api_call", { tool: GUID_A, operation: "add_prefix", params: { prefix: "bad prefix!" } }), /TOOL_API_PARAMS_INVALID: params\.prefix has an invalid format/);
    await assert.rejects(call("max_tool_api_call", { tool: GUID_A, operation: "add_prefix", params: {} }), /TOOL_API_PARAMS_INVALID: params\.prefix is required/);
    await assert.rejects(call("max_tool_api_call", { tool: GUID_A, operation: "add_prefix", params: { prefix: "SM_", extra: 1 } }), /not supported/);
    await assert.rejects(call("max_tool_api_call", { tool: GUID_A, operation: "nope" }), /TOOL_API_UNKNOWN_OPERATION/);
    await assert.rejects(call("max_tool_api_call", { tool: GUID_D, operation: "x" }), /TOOL_API_INVALID/);
    assert.equal(requests.length, before, "invalid calls never reach 3ds Max");

    const dryRun = await call("max_tool_api_call", { tool: GUID_A, operation: "add_prefix", params: { prefix: "SM_", dry_run: true } });
    assert.equal(dryRun.dryRun, true);
    assert.equal(dryRun.changesScene, false);
    assert.equal(dryRun.sceneRevision, 0);
    assert.equal(dryRun.apiLoadedNow, true);
    assert.deepEqual(dryRun.response.result, { renamed: 2 });
    const sent = requests.at(-1);
    assert.equal(sent.action, "execute");
    assert.match(sent.label, /Call tool API operation add prefix/);
    assert.equal(unescapeMaxString(literalAfter(sent.source, "fileIn ")), path.join(fs.realpathSync(path.join(root, GUID_A)), "FixtureToolAPI.ms"));
    loadedNow = false;
    const real = await call("max_tool_api_call", { tool: GUID_A, operation: "add_prefix", params: { prefix: "SM_" } });
    assert.equal(real.changesScene, true);
    assert.equal(real.sceneRevision, 1);
    assert.equal(real.apiLoadedNow, false);
    toolResponse = { ok: true, operation: "describe", result: { name: "FixtureTool" }, warnings: [] };
    const describe = await call("max_tool_api_call", { tool: GUID_A, operation: "describe" });
    assert.equal(describe.sceneRevision, 1);
    toolResponse = { ok: false, operation: "add_prefix", error: { code: "INVALID_PARAMS", message: "Prefix rejected" } };
    const failure = await call("max_tool_api_call", { tool: GUID_A, operation: "add_prefix", params: { prefix: "SM_" } }).catch((error) => error);
    assert.match(failure.message, /TOOL_API_OPERATION_FAILED: .*INVALID_PARAMS: Prefix rejected/);
    assert.equal(errorCode(failure), "TOOL_API_OPERATION_FAILED");
    assert.equal(errorCode(new Error("TOOL_API_PARAMS_INVALID: params.prefix is required")), "TOOL_API_PARAMS_INVALID");

    toolResponse = { ok: true, operation: "bake_all", result: { baked: 3 }, warnings: [] };
    const job = await call("max_tool_api_call", { tool: GUID_A, operation: "bake_all" });
    assert.equal(job.type, "tool_api");
    await session.jobRegistry.wait(job.jobId, 5000);
    const jobResult = session.jobRegistry.getResult(job.jobId);
    assert.deepEqual(jobResult.result.response.result, { baked: 3 });
    assert.equal(requests.at(-1).timeoutMs, 600000);

    console.log("Tool API contract passed: GUID/manifest discovery, invalid and oversized files, lazy mtime cache with background refresh, path guards, schema validation before dispatch, MAXScript escaping, revisions and jobs.");
  } finally {
    fs.rmSync(root, { recursive: true, force: true });
    fs.rmSync(secondRoot, { recursive: true, force: true });
  }
}

main().catch((error) => {
  console.error(error);
  process.exitCode = 1;
});
