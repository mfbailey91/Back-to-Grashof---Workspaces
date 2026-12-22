"use strict";

const fs = require("node:fs");
const path = require("node:path");

const root = __dirname;
const htmlPath = path.join(root, "index.html");
const html = fs.readFileSync(htmlPath, "utf8");

function assert(condition, message) {
  if (!condition) throw new Error(message);
}

assert((html.match(/<article id="release-/g) || []).length === 6, "expected the 02C card plus five primary release cards");
assert(html.includes("No sampled grid, local trace"), "missing global-certificate boundary");
assert(html.includes("Reference calculations") && html.includes("Measured returns") && html.includes("Numerical estimates"), "evidence lanes are incomplete");
assert(html.includes('id="release-02c"'), "missing current Work 02C release card");
assert(html.includes("601 mixed classifications") && html.includes("288 project-solver headings"), "missing 02C UNKNOWN boundaries");
assert(html.includes("quantitative mesh/topology is <code>BLOCKED</code>"), "missing 02C mesh boundary");
assert(html.includes("physical motion is <code>NOT_RUN</code>"), "missing 02C physical-motion boundary");
assert(html.includes("packaged-builder self-replay"), "missing authoritative 02C replay scope");
assert(html.includes("all 311 release checksums"), "stale authoritative 02C checksum count");
assert((html.match(/02c_uru\/2026-12-17_work02c_release_authoritative\/browser\/captures\/.+?\.png/g) || []).length >= 8, "missing linked 02C screenshots");
assert(!/(?:href|src)=["']https?:/i.test(html), "index must not use network resources");

const refs = [...html.matchAll(/(?:href|src)="([^"]+)"/g)].map((match) => match[1]);
const localRefs = refs.filter((ref) => !ref.startsWith("#") && !ref.startsWith("data:"));
const ids = [...html.matchAll(/\sid="([^"]+)"/g)].map((match) => match[1]);
const anchorRefs = refs.filter((ref) => ref.startsWith("#")).map((ref) => ref.slice(1));
assert(new Set(ids).size === ids.length, "duplicate HTML ids found");
assert(anchorRefs.every((anchor) => ids.includes(anchor)), "one or more in-page links have no target");
assert([...html.matchAll(/<img\b[^>]*>/g)].every((match) => /\salt="[^"]+"/.test(match[0])), "every review image needs alt text");
const missing = [];
for (const ref of localRefs) {
  const target = path.resolve(root, decodeURIComponent(ref.split("#", 1)[0].split("?", 1)[0]));
  if (!fs.existsSync(target)) missing.push(ref);
}

assert(missing.length === 0, `missing local resources:\n${missing.join("\n")}`);
console.log(`Pointing results index: ${localRefs.length} local links/assets and ${anchorRefs.length} in-page links resolve; six release cards present; no network resources.`);
