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
assert.equal(Request.SOLVER_VERSION,"uru-02c-direct-position-v3");
const v2=Request.create({...control,solver_version:"uru-02b-direct-position-v2"});
assert.deepEqual(Request.fromSearch(Request.toSearch(v2)),v2);
assert.notEqual(Request.geometryKey(v2),Request.geometryKey({...v2,solver_version:Request.SOLVER_VERSION}));
assert.equal(Request.meshReadout({}),"");
assert.match(Request.meshReadout({position_ledger:{yes:11,no:4,unknown:5}}),/5 unresolved of 20 screened positions/);
assert.match(Request.unresolvedReadout({classification:"UNKNOWN",position:{decision:"YES"}}),/The tip can reach this point/);
assert.match(Request.unresolvedReadout({classification:"UNKNOWN",position:{decision:"UNKNOWN",
  direct_reason:"Small wrist box"}}),/Reach unresolved.*Small wrist box/);
assert.equal(Request.unresolvedReadout({classification:"PARTIAL"}),"");
assert.equal(Request.create({...control,solver_version:undefined}).solver_version,
  Request.SOLVER_VERSION);
assert.equal(decoded.solver_version,"uru-02b-direct-position-v1",
  "the reviewed v1 fixture remains readable as historical evidence");
assert.equal(decoded.resolution, 52);
assert.equal(decoded.direction_count, 54);
assert.deepEqual(decoded.lengths, control.lengths);
assert.deepEqual(decoded.target, [0, 1, 0]);
assert.equal(decoded.geometry_id, "custom");
assert.notEqual(Request.geometryKey(decoded), Request.decisionKey(decoded));
assert.deepEqual(Request.solverOptions(decoded),{inputProvenance:"authored-decimal"});
assert.deepEqual(Request.solverOptions({...decoded,target_provenance:"derived-slider"}),{});
assert.deepEqual(Request.solverOptions({...decoded,target_provenance:"derived-cardinal"}),
  {inputProvenance:"derived-cardinal"});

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
assert(ui.includes("R.toSearch(session.linked(committedRequest,evidence))"));
assert(ui.includes("stale meshes are blocked"));
assert(ui.includes("stale query evidence is blocked"));
assert(ui.includes("requestFromControls()"));
assert(!ui.includes("M.masks(model,count)"),"position sections must not be classified by direction samples");
assert(ui.includes("limitedTargetStatus(q)"));
assert(ui.includes("R.reconstructionKey(next)"));
assert(ui.includes("R.solverOptions(committedRequest)"));
assert(ui.includes("solver_version:R.SOLVER_VERSION"));
assert(ui.includes("linkedRequest?.solver_version===R.SOLVER_VERSION"));
assert(ui.includes("session.assess(committedRequest"));
assert(ui.includes("direction_evidence"));

const lab=read("lab_workspace_view.js");
assert(!lab.includes("stops,40,126"));
assert(!lab.includes("stops, 40, 126"));
assert(lab.includes("requestedResolution"));
assert(lab.includes("requestedDirections"));
assert(lab.includes("pointEvidence.assess(canonical"));
assert(lab.includes("UruRequest.solverOptions(request)"));
assert(lab.includes("solver_version:UruRequest.SOLVER_VERSION"));
assert(lab.includes("linkedRequest.solver_version===UruRequest.SOLVER_VERSION"));
assert(lab.includes("UruEvidence.build(lengths,stops,requestedResolution,requestedDirections)"));

const gallery=read("workspace_atlas/gallery.js");
assert(!gallery.includes('states.get("03")'),"custom geometry must not fall back to case 03");
assert(gallery.includes("preserveCustom"));
assert(gallery.includes("UruRequest.toSearch(routeRequest(state))"));

console.log("PASS Work 02C request round-trip, pending exports and Lab/atlas route identities.");
