/*
 * Bounded JSON Schema subset validator shared by MCP tool arguments and tool API parameters.
 * Copyright (c) 2026 Lukianenko Vasyl
 * Project website: https://3dground.net
 * Developed by Lukianenko Vasyl
 */

"use strict";

const SUPPORTED_KEYWORDS = new Set([
  "type", "enum", "const", "minLength", "maxLength", "pattern", "minimum", "maximum", "exclusiveMinimum", "exclusiveMaximum",
  "minItems", "maxItems", "items", "properties", "required", "additionalProperties",
  "description", "default", "title", "examples", "format",
]);

const patternCache = new Map();

function compiledPattern(pattern) {
  if (!patternCache.has(pattern)) {
    if (patternCache.size >= 512) patternCache.clear();
    patternCache.set(pattern, new RegExp(pattern));
  }
  return patternCache.get(pattern);
}

function sameValue(left, right) {
  return JSON.stringify(left) === JSON.stringify(right);
}

function validateSchema(value, schema, field = "arguments") {
  if (!schema) return;
  const allowedTypes = Array.isArray(schema.type) ? schema.type : schema.type ? [schema.type] : [];
  if (allowedTypes.length) {
    const actual = Array.isArray(value) ? "array" : value === null ? "null" : Number.isInteger(value) ? "integer" : typeof value;
    const compatible = allowedTypes.includes(actual) || (actual === "integer" && allowedTypes.includes("number"));
    if (!compatible) throw new Error(`${field} must be ${allowedTypes.join(" or ")}`);
  }
  if (schema.enum && !schema.enum.some((entry) => sameValue(entry, value))) throw new Error(`${field} must be one of ${schema.enum.join(", ")}`);
  if (Object.hasOwn(schema, "const") && !sameValue(schema.const, value)) throw new Error(`${field} must be ${JSON.stringify(schema.const)}`);
  if (typeof value === "string") {
    if (schema.minLength !== undefined && value.length < schema.minLength) throw new Error(`${field} is too short`);
    if (schema.maxLength !== undefined && value.length > schema.maxLength) throw new Error(`${field} is too long`);
    if (schema.pattern && !compiledPattern(schema.pattern).test(value)) throw new Error(`${field} has an invalid format`);
  }
  if (typeof value === "number") {
    if (!Number.isFinite(value)) throw new Error(`${field} must be finite`);
    if (schema.minimum !== undefined && value < schema.minimum) throw new Error(`${field} must be >= ${schema.minimum}`);
    if (schema.maximum !== undefined && value > schema.maximum) throw new Error(`${field} must be <= ${schema.maximum}`);
    if (schema.exclusiveMinimum !== undefined && value <= schema.exclusiveMinimum) throw new Error(`${field} must be > ${schema.exclusiveMinimum}`);
    if (schema.exclusiveMaximum !== undefined && value >= schema.exclusiveMaximum) throw new Error(`${field} must be < ${schema.exclusiveMaximum}`);
  }
  if (Array.isArray(value)) {
    if (schema.minItems !== undefined && value.length < schema.minItems) throw new Error(`${field} needs at least ${schema.minItems} items`);
    if (schema.maxItems !== undefined && value.length > schema.maxItems) throw new Error(`${field} needs at most ${schema.maxItems} items`);
    if (schema.items) value.forEach((item, index) => validateSchema(item, schema.items, `${field}[${index}]`));
  } else if (value && typeof value === "object") {
    const properties = schema.properties || {};
    for (const required of schema.required || []) {
      if (!(required in value)) throw new Error(`${field}.${required} is required`);
    }
    if (schema.additionalProperties === false) {
      for (const key of Object.keys(value)) if (!(key in properties)) throw new Error(`${field}.${key} is not supported`);
    }
    for (const [key, propertyValue] of Object.entries(value)) {
      if (properties[key]) validateSchema(propertyValue, properties[key], `${field}.${key}`);
      else if (schema.additionalProperties && typeof schema.additionalProperties === "object") validateSchema(propertyValue, schema.additionalProperties, `${field}.${key}`);
    }
  }
}

/* Checks a developer-provided schema before use: returns { errors, unsupported } without throwing. */
function inspectSchema(schema, location = "params", result = { errors: [], unsupported: [] }, depth = 0) {
  if (depth > 12) {
    result.errors.push(`${location} is nested too deeply`);
    return result;
  }
  if (!schema || typeof schema !== "object" || Array.isArray(schema)) {
    result.errors.push(`${location} must be a JSON Schema object`);
    return result;
  }
  for (const key of Object.keys(schema)) {
    if (!SUPPORTED_KEYWORDS.has(key) && !result.unsupported.includes(`${location}.${key}`)) result.unsupported.push(`${location}.${key}`);
  }
  if (schema.pattern !== undefined) {
    if (typeof schema.pattern !== "string" || schema.pattern.length > 512) result.errors.push(`${location}.pattern must be a string of at most 512 characters`);
    else {
      try { new RegExp(schema.pattern); } catch { result.errors.push(`${location}.pattern is not a valid regular expression`); }
    }
  }
  if (schema.required !== undefined && (!Array.isArray(schema.required) || schema.required.some((entry) => typeof entry !== "string"))) result.errors.push(`${location}.required must be an array of strings`);
  if (schema.enum !== undefined && !Array.isArray(schema.enum)) result.errors.push(`${location}.enum must be an array`);
  if (schema.properties !== undefined) {
    if (!schema.properties || typeof schema.properties !== "object" || Array.isArray(schema.properties)) result.errors.push(`${location}.properties must be an object`);
    else for (const [key, child] of Object.entries(schema.properties)) inspectSchema(child, `${location}.properties.${key}`, result, depth + 1);
  }
  if (schema.items !== undefined) inspectSchema(schema.items, `${location}.items`, result, depth + 1);
  if (schema.additionalProperties && typeof schema.additionalProperties === "object") inspectSchema(schema.additionalProperties, `${location}.additionalProperties`, result, depth + 1);
  return result;
}

module.exports = { SUPPORTED_KEYWORDS, inspectSchema, validateSchema };
