/*
 * Compact MCP tool listing: a short list of everyday tools plus on-demand access to the rest of the profile.
 * Copyright (c) 2026 Lukianenko Vasyl
 * Project website: https://3dground.net
 * Developed by Lukianenko Vasyl
 */

"use strict";

// The model reads every listed tool schema on every request. The full archviz profile costs
// about 19,000 tokens; this compact list keeps the everyday tools and reaches the rest through
// max_tools_find and max_tool_call, so nothing in the profile becomes unreachable.
const COMPACT_TOOL_NAMES = new Set([
  "max_skills_list",
  "max_skill_read",
  "max_list_instances",
  "max_select_instance",
  "max_scene_summary",
  "max_get_info",
  "max_undo",
  "max_create_primitive",
  "max_transform_object",
  "max_delete_objects",
  "max_select_objects",
  "max_material_create",
  "max_material_assign",
  "max_capture_viewport",
  "max_execute",
  "max_run_script",
  "max_job_wait",
  "max_job_result",
]);

const FIND_TOOL = "max_tools_find";
const CALL_TOOL = "max_tool_call";
const DEFAULT_FIND_LIMIT = 5;

const discoveryTools = [
  {
    name: FIND_TOOL,
    description: "Find more Max Ultra MCP tools (layers, render, files, cameras, modifiers, polygon meshes, floor plans, UI automation, installed tool APIs). With query or names, returns matching tools with their input schemas; with neither, returns the names and descriptions of all tools not listed directly. Call a found tool with max_tool_call.",
    inputSchema: {
      type: "object",
      properties: {
        query: { type: "string", description: "Words to match in tool names and descriptions, such as render settings or layer." },
        names: { type: "array", items: { type: "string", minLength: 1 }, maxItems: 20, description: "Exact tool names to return with schemas." },
        limit: { type: "integer", minimum: 1, maximum: 30, default: DEFAULT_FIND_LIMIT },
      },
      additionalProperties: false,
    },
    annotations: { readOnlyHint: true, destructiveHint: false, idempotentHint: true, openWorldHint: false },
  },
  {
    name: CALL_TOOL,
    description: "Call any Max Ultra MCP tool of this profile by name, including tools found with max_tools_find. arguments must match that tool's input schema.",
    inputSchema: {
      type: "object",
      properties: {
        name: { type: "string", minLength: 1, description: "Tool name, such as max_layer_list." },
        arguments: { type: "object", additionalProperties: true, default: {} },
      },
      required: ["name"],
      additionalProperties: false,
    },
    annotations: { readOnlyHint: false, destructiveHint: true, idempotentHint: false, openWorldHint: true },
  },
];

const COMPACT_INSTRUCTIONS = "Only everyday tools are listed. For anything else (layers, render settings and jobs, files, cameras, modifiers, polygon meshes, floor plans, UI automation, installed tool APIs), find the tool with max_tools_find and call it with max_tool_call.";

function normalizeListMode(value) {
  return String(value || "").toLowerCase() === "full" ? "full" : "compact";
}

function listedTools(profileTools, mode) {
  if (normalizeListMode(mode) === "full") return profileTools;
  return [...profileTools.filter((entry) => COMPACT_TOOL_NAMES.has(entry.name)), ...discoveryTools];
}

function findTools(profileTools, args = {}) {
  const hidden = profileTools.filter((entry) => !COMPACT_TOOL_NAMES.has(entry.name));
  const limit = Math.min(30, Math.max(1, Math.trunc(Number(args.limit ?? DEFAULT_FIND_LIMIT))));
  const howToCall = "Call with max_tool_call { name, arguments }.";
  if (Array.isArray(args.names) && args.names.length) {
    const byName = new Map(profileTools.map((entry) => [entry.name, entry]));
    const found = args.names.map((name) => byName.get(name)).filter(Boolean);
    const missing = args.names.filter((name) => !byName.has(name));
    return { tools: found, missing, howToCall };
  }
  const words = String(args.query || "").toLowerCase().split(/[^a-z0-9]+/).filter(Boolean);
  if (!words.length) {
    return { tools: hidden.map(({ name, description }) => ({ name, description })), howToCall: "Pass names or query to get input schemas, then " + howToCall.toLowerCase() };
  }
  const scored = profileTools
    .map((entry) => {
      const name = entry.name.toLowerCase();
      const text = name + " " + String(entry.description || "").toLowerCase();
      const hits = words.filter((word) => text.includes(word)).length;
      const nameHits = words.filter((word) => name.includes(word)).length;
      return { entry, score: hits * 2 + nameHits, hits };
    })
    .filter((item) => item.hits === words.length || item.hits >= Math.max(1, words.length - 1))
    .sort((first, second) => second.score - first.score || first.entry.name.localeCompare(second.entry.name));
  return { tools: scored.slice(0, limit).map((item) => item.entry), totalMatches: scored.length, howToCall };
}

module.exports = { CALL_TOOL, COMPACT_INSTRUCTIONS, COMPACT_TOOL_NAMES, FIND_TOOL, discoveryTools, findTools, listedTools, normalizeListMode };
