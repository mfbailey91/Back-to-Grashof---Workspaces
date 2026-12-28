"use strict";

const assert = require("node:assert/strict");
const M = require("./uru_model");
const P = require("./uru_position");
const I = require("./uru_inverse");
const R = require("./uru_request");
const E = require("./uru_evidence");
const W = [1, 1, .25], Z = [0, 0, 1];
const pitch = (lo, hi) => [null, null, null, null, [lo, hi]];
const request = (target, limits, options = {}) => R.create({
  lengths: W, target, direction: Z, limits, geometry_id: "W",
  target_provenance: "authored-decimal", ...options,
});

const old = M.build(W, pitch(-45, 45), 52, 126);
assert.equal(old.meta.full_status, "SAMPLED_CANDIDATE");
assert.equal(old.full_pointing.faces.length, 24896);
for (const n of [40, 52]) for (const count of [54, 126, 254]) {
  const control = E.build(W, pitch(-45, 45), n, count);
  assert.equal(control.meta.full_status, "PROVED_EMPTY");
  assert.equal(control.full_pointing.faces.length, 0);
  assert(control.reachable.faces.length > 0);
  assert.equal(control.meta.n, n);
  assert.equal(control.meta.requested_directions, count);
  if(n===52)assert.equal(control.diagnostics.sample_masks.legacy_full_nodes,
    {54:7918,126:1538,254:56}[count]);
}
for (const x of [1.67, 1.70, 1.74]) {
  const d = [.25/x, 0, Math.sqrt(1-(.25/x)**2)];
  assert.equal(I.solve(W,[x,0,0],d,pitch(-45,45)).status,"NO");
  const evidence = E.assess(request([x,0,0],pitch(-45,45),{direction:d}));
  assert.equal(evidence.classification,"PARTIAL");
  assert.equal(evidence.full_layer,"EXCLUDED");
}

const lock = pitch(0, 0), oneUlp = [.24999999999999997, 0, 0];
assert.equal(P.decide(W, oneUlp, lock, {inputProvenance:"computed"}).decision, "YES");
assert.equal(P.decide(W, oneUlp, lock).decision, "NO");
assert.equal(E.assess(request(oneUlp, lock)).classification, "NONE");
for (const target_provenance of ["derived-section", "derived-slider", "unspecified"]) {
  const evidence = E.assess(request(oneUlp, lock, {target_provenance}));
  assert.equal(evidence.classification, "UNKNOWN");
  assert.equal(evidence.position.decision, "UNKNOWN");
  assert.equal(evidence.requested_direction.status, "NO");
  assert.equal(evidence.full_layer, "EXCLUDED");
}
assert.equal(E.assess(request([.25,0,0],lock)).classification,"PARTIAL");

for (const p of [[1.25,0,0],[1.75,0,0],[.75,1,0],[0,0,1.75],[.9,1.2,0]]) {
  assert.equal(E.assess(request(p,pitch(-60,60))).classification,"FULL");
  assert.equal(E.assess(request(p,pitch(300,420))).classification,"FULL");
}
for (const p of [[1.2499999999999998,0,0],[1.7500000000000002,0,0],[0,0,0],[.25,0,0]])
  assert.notEqual(E.assess(request(p,pitch(-60,60))).classification,"FULL");
assert.deepEqual(E.build(W,pitch(-60,60),12,54).meta.bands.full,[[1.25,1.75]]);
assert.equal(E.build(W,pitch(-60,60),52,126).diagnostics.sample_masks.legacy_full_nodes,25132);
for (const p of [[.25,0,0],[.15,.2,0],[0,.2,.15],[-.2,-.15,0]]) {
  assert.equal(E.assess(request(p,pitch(-80,80))).classification,"FULL");
}
for (const p of [[.24999999999999997,0,0],[.25000000000000006,0,0]])
  assert.notEqual(E.assess(request(p,pitch(-80,80))).classification,"FULL");
assert.notEqual(E.assess(request([.5972963553338606,0,0],pitch(-80,80))).classification,"FULL");
assert.equal(E.assess(request([.5972963553338607,0,0],pitch(-80,80))).classification,"FULL");
assert.notEqual(E.assess(request([.15,.2,0],pitch(-80,80),
  {target_provenance:"derived-section"})).classification,"FULL");
assert.deepEqual(E.build(W,pitch(-80,80),12,54).full_pointing.contacts,[.25]);

const half = pitch(0,90);
for (const point of [[1,0,0],[.25,0,0],[0,0,1.75]]) {
  const evidence = E.assess(request(point,half,{direction:[1,0,0]}));
  assert.equal(evidence.classification,"FULL");
  assert.equal(evidence.requested_direction.status,"YES");
  assert(evidence.requested_direction.q[4] >= 0);
}
assert.equal(E.theorem(W,[[-179,179],...half.slice(1)]),null);
const scale=.1,rescaled=[scale,scale,scale/4];
for(const [x,expected] of [[.125,"FULL"],[.175,"FULL"],[.17500000000000002,"PARTIAL"]]){
  assert.equal(E.assess(request([x,0,0],pitch(-60,60),{lengths:rescaled})).classification,expected);
}
const halfModel=M.fields(W,half),ideal=M.fields(W,M.profiles.free);
const spacing=2.25*1.06/(.46*158),halfRule=E.theorem(W,half);
let recovered=0;
for(let i=0;i<158;i++)for(let j=0;j<158;j++){
  const p=[(i+.5-79)*spacing,(79-j-.5)*spacing,0];
  if(ideal.classify(p)!=="FULL")continue;
  assert.equal(E.assess(request(p,half,{target_provenance:"derived-section"}),
    {model:halfModel,rule:halfRule,section:true}).classification,"FULL");
  recovered++;
}
assert.equal(recovered,8920);
assert(E.key(request([1,0,0],half),{effectiveResolution:40}) !==
  E.key(request([1,0,0],half),{effectiveResolution:52}));
assert(E.key(request([1,0,0],half)) !== E.key(request([1,0,0],half,{target_provenance:"derived-section"})));
assert.equal(E.combine({position:{decision:"NO"},requested_direction:{status:"YES"}}).classification,"CONFLICT");
assert.equal(E.combine({position:{decision:"UNKNOWN"},requested_direction:{status:"NO"}}).classification,"UNKNOWN");
assert.equal(E.combine({position:{decision:"YES"},samplePassed:true}).full_layer,"POSSIBLE");
assert.equal(E.combine({position:{decision:"YES"},requested_direction:{status:"NO"},samplePassed:true}).full_layer,"EXCLUDED");
console.log("PASS 02D point and mesh evidence, lifted pitch, exact contacts, conflicts and provenance");
