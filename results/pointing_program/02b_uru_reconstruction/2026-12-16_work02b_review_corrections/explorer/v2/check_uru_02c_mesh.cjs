#!/usr/bin/env node
"use strict";

// Corrective Work 02B mesh controls.  These deliberately distinguish a
// physically bounded lower layer from a visually plausible sampled surface.
const assert=require("node:assert/strict");
const Model=require("./uru_model.js");
const controls=require("./uru_02b_controls.json");

function physicalAudit(mesh,model){
  let vertexViolations=0,centroidViolations=0,maxViolation=0;
  for(const point of mesh.vertices){
    const gap=-model.reach(...point);
    if(gap>1e-10)vertexViolations++;
    maxViolation=Math.max(maxViolation,gap);
  }
  for(const face of mesh.faces){
    const point=[0,1,2].map(axis=>face.reduce(
      (sum,index)=>sum+mesh.vertices[index][axis],0)/3);
    const gap=-model.reach(...point);
    if(gap>1e-10)centroidViolations++;
    maxViolation=Math.max(maxViolation,gap);
  }
  return {vertexViolations,centroidViolations,maxViolation};
}

const thin=controls.thin_shell;
const thinModel=Model.fields(thin.lengths,thin.limits);
const thinBundle=Model.build(thin.lengths,thin.limits,128,54);
assert.deepEqual(physicalAudit(thinBundle.full_pointing,thinModel),{
  vertexViolations:0,centroidViolations:0,maxViolation:0,
});
const lower=thinBundle.diagnostics.established_reach_lower_bound;
assert(lower,"thin reach needs a separately identified established lower bound");
const [,,c]=thin.lengths,{L,U}=thinModel;
const exactLower=2*Math.PI/3*((U+c)**3-(L-c)**3);
assert.equal(lower.exact_volume,exactLower);
assert(lower.mesh.volume>.99*exactLower);
const lowerAudit=physicalAudit(lower.mesh,thinModel);
assert.equal(lowerAudit.vertexViolations,0);
assert(lowerAudit.maxViolation<=lower.declared_error_budget,lowerAudit);
assert.notStrictEqual(thinBundle.reachable,thinBundle.full_pointing);
assert.equal(thinBundle.meta.reach_quantitative_status,"LOWER_BOUND_ONLY");
assert(thinBundle.diagnostics.raw_reach_mesh);

const five=Model.build([1,1,.25],Model.profiles.five,8,54);
assert(five.diagnostics.position_envelopes);
assert(five.diagnostics.position_envelopes.confirmed);
assert(five.diagnostics.position_envelopes.possible);
assert.equal(five.meta.reach_quantitative_status,"BLOCKED");
assert(five.meta.reach_quantitative_blockers.includes(
  "SHIFTED_REFINED_CONVERGENCE_NOT_ESTABLISHED"));
assert(five.meta.reach_quantitative_blockers.includes(
  "CONTINUOUS_CELL_COVERAGE_NOT_CERTIFIED"));

console.log("PASS corrective mesh layers, thin physical containment, and promotion blockers.");
