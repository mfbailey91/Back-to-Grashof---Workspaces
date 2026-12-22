"use strict";

const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const Request = require("./uru_request.js");
const control = require("./uru_02b_controls.json").query_roundtrip;

const request = Request.create(control);
const encoded = Request.encode(request);
const decoded = Request.decode(encoded);
assert.deepEqual(decoded, request);
assert.equal(decoded.resolution, 52);
assert.equal(decoded.direction_count, 54);
assert.deepEqual(decoded.lengths, control.lengths);
assert.deepEqual(decoded.target, [0, 1, 0]);
assert.equal(decoded.geometry_id, "custom");
assert.notEqual(Request.geometryKey(decoded), Request.decisionKey(decoded));

const moved = Request.create({...decoded, target: [1, 0, 0]});
assert.equal(Request.geometryKey(moved), Request.geometryKey(decoded));
assert.notEqual(Request.decisionKey(moved), Request.decisionKey(decoded));

const resampled = Request.create({...decoded, direction_count: 126});
assert.equal(Request.geometryKey(resampled), Request.geometryKey(decoded));
assert.notEqual(Request.reconstructionKey(resampled), Request.reconstructionKey(decoded));

const labUrl = Request.toSearch(decoded);
const labDecoded = Request.fromSearch(labUrl);
assert.deepEqual(labDecoded, decoded);
assert(!labUrl.includes("n=40"));
assert(!labUrl.includes("count=126"));
assert(!labUrl.includes("arm=03"));

const here=__dirname;
const read=name=>fs.readFileSync(path.join(here,name),"utf8");
for(const name of ["uru.html","index.html","workspace_atlas/index.html"]){
  const html=read(name);
  assert(html.includes("uru_request.js"),`${name} must load the canonical request contract`);
  assert(html.includes("uru_position.js"),`${name} must load the direct position solver`);
}
const ui=read("uru_ui.js");
assert(ui.includes("R.toSearch(committedRequest)"));
assert(ui.includes("stale meshes are blocked"));
assert(ui.includes("stale query evidence is blocked"));
assert(ui.includes("requestFromControls()"));
assert(!ui.includes("M.masks(model,count)"),"position sections must not be classified by direction samples");
assert(ui.includes("limitedTargetStatus(q)"));
assert(ui.includes("R.reconstructionKey(next)"));

const lab=read("lab_workspace_view.js");
assert(!lab.includes("stops,40,126"));
assert(!lab.includes("stops, 40, 126"));
assert(lab.includes("requestedResolution"));
assert(lab.includes("requestedDirections"));
assert(lab.includes("UruPosition.decide"));

const gallery=read("workspace_atlas/gallery.js");
assert(!gallery.includes('states.get("03")'),"custom geometry must not fall back to case 03");
assert(gallery.includes("preserveCustom"));
assert(gallery.includes("UruRequest.toSearch(routeRequest(state))"));

console.log("PASS Work 02B request round-trip, pending exports and Lab/atlas route identities.");
