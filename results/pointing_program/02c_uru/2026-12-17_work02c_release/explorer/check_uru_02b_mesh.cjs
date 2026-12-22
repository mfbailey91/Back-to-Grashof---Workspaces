#!/usr/bin/env node
"use strict";

const assert=require("node:assert/strict");
const crypto=require("node:crypto");
const fs=require("node:fs");
const path=require("node:path");

const root=path.resolve(process.argv[2]||"");
if(!process.argv[2]||!fs.existsSync(root)||!fs.statSync(root).isDirectory())
  throw Error("Specify a Work 02B export directory.");
const read=name=>JSON.parse(fs.readFileSync(path.join(root,name),"utf8"));
const sha=file=>crypto.createHash("sha256").update(fs.readFileSync(file)).digest("hex");
const isFile=file=>fs.existsSync(file)&&fs.statSync(file).isFile();

const ledger=fs.readFileSync(path.join(root,"SHA256SUMS"),"utf8").trim().split("\n");
for(const line of ledger){
  const match=line.match(/^([0-9a-f]{64})  (.+)$/);assert(match,"Malformed checksum row");
  const file=path.join(root,match[2]);assert(isFile(file),match[2]);
  assert.equal(sha(file),match[1],match[2]);
}

function objAudit(file) {
  const vertices=[],faces=[];
  for(const line of fs.readFileSync(file,"utf8").split(/\r?\n/)){
    if(line.startsWith("v ")){
      const row=line.slice(2).trim().split(/\s+/).map(Number);
      assert.equal(row.length,3);assert(row.every(Number.isFinite));vertices.push(row);
    }else if(line.startsWith("f ")){
      const row=line.slice(2).trim().split(/\s+/).map(token=>Number(token.split("/")[0])-1);
      assert.equal(row.length,3);assert(row.every(Number.isInteger));faces.push(row);
    }
  }
  const edgeFaces=new Map(),neighbors=Array.from({length:faces.length},()=>[]);
  let signed6=0;
  faces.forEach(([i,j,k],face)=>{
    assert(i>=0&&j>=0&&k>=0&&i<vertices.length&&j<vertices.length&&k<vertices.length);
    assert(i!==j&&j!==k&&i!==k);
    const [a,b,c]=[vertices[i],vertices[j],vertices[k]];
    const x=b[0]-a[0],y=b[1]-a[1],z=b[2]-a[2];
    const u=c[0]-a[0],v=c[1]-a[1],w=c[2]-a[2];
    const X=y*w-z*v,Y=z*u-x*w,Z=x*v-y*u;
    assert(Math.hypot(X,Y,Z)>0);
    signed6+=a[0]*X+a[1]*Y+a[2]*Z;
    for(const [m,n] of [[i,j],[j,k],[k,i]]){
      const key=m<n?m+","+n:n+","+m,row=edgeFaces.get(key)||[];
      row.push([face,m<n?1:-1]);edgeFaces.set(key,row);
    }
  });
  for(const rows of edgeFaces.values()){
    assert.equal(rows.length,2,file);
    assert.equal(rows[0][1]+rows[1][1],0,file);
    neighbors[rows[0][0]].push(rows[1][0]);neighbors[rows[1][0]].push(rows[0][0]);
  }
  const seen=new Uint8Array(faces.length),components=[];
  for(let seed=0;seed<faces.length;seed++)if(!seen[seed]){
    const stack=[seed];seen[seed]=1;let count=0,six=0;
    while(stack.length){
      const face=stack.pop(),[i,j,k]=faces[face],[a,b,c]=[vertices[i],vertices[j],vertices[k]];
      const x=b[0]-a[0],y=b[1]-a[1],z=b[2]-a[2];
      const u=c[0]-a[0],v=c[1]-a[1],w=c[2]-a[2];
      six+=a[0]*(y*w-z*v)+a[1]*(z*u-x*w)+a[2]*(x*v-y*u);count++;
      for(const next of neighbors[face])if(!seen[next]){seen[next]=1;stack.push(next);}
    }
    components.push({faces:count,signed_volume:six/6});
  }
  return {vertices:vertices.length,triangles:faces.length,signed_volume:signed6/6,
    components,positive:components.filter(row=>row.signed_volume>1e-13).length,
    cavities:components.filter(row=>row.signed_volume< -1e-13).length};
}

const manifest=read("manifest.json"),audit=read("data/mesh-audit.json");
assert.equal(manifest.schema,"uru_02b_dom_free_export_v1");
assert.equal(manifest.arms.length,11);
assert.equal(manifest.evidence_boundaries.full_pointing_empty_for_five_profile,true);
assert.equal(manifest.evidence_boundaries.general_five_stop_position_certificate,false);
assert.equal(manifest.evidence_boundaries.sampled_grid_global_certificate,false);
assert.equal(manifest.evidence_boundaries.quantitative_limited_mesh_promoted,false);
assert.equal(manifest.evidence_boundaries.confirmed_possible_envelopes_recorded,true);
assert.equal(manifest.evidence_boundaries.all_vertex_and_centroid_reach_audits,true);
assert.equal(manifest.evidence_boundaries.shifted_refined_convergence_established,false);
assert.equal(manifest.evidence_boundaries.continuous_motion_claimed,false);
assert.equal(audit.audits.length,59);

for(const row of audit.audits){
  const file=path.join(root,row.path);assert(isFile(file));
  const parsed=objAudit(file);
  assert.equal(parsed.vertices,row.vertices,row.path);
  assert.equal(parsed.triangles,row.triangles,row.path);
  assert(Math.abs(parsed.signed_volume-row.signed_volume)<=2e-9*Math.max(1,Math.abs(row.signed_volume)),row.path);
  assert.equal(parsed.components.length,row.boundary_components.length,row.path);
  assert.equal(parsed.positive,row.positive_boundary_components,row.path);
  assert.equal(parsed.cavities,row.cavity_components,row.path);
  assert(row.finite&&row.nondegenerate&&row.opposing_incidence);
}

const records=read("data/atlas-records.json");
assert.equal(records.length,11);
for(const row of records){
  assert.equal(row.full_pointing.status,"NO");
  assert.equal(row.full_pointing.set_class,"NONE");
  assert.equal(row.full_pointing.profile_domain_certificate,true);
  assert.equal(row.full_pointing.general_profile_certificate,false);
  assert.equal(row.containment.full_subset_reach,true);
  assert.equal(row.containment.limited_reach_subset_ideal,true);
  assert.equal(row.containment.limited_full_subset_ideal_full,true);
  assert(row.position_ledger.yes>=0&&row.position_ledger.unknown>=0);
  assert(row.position_envelopes.confirmed_volume<=row.position_envelopes.possible_volume+1e-12);
  assert.equal(row.position_envelopes.volume_gap,
    row.position_envelopes.possible_volume-row.position_envelopes.confirmed_volume);
  assert.equal(row.reach_quantitative_promotion.status,"BLOCKED");
  assert.equal(row.reach_quantitative_promotion.global_certificate_claimed,false);
  assert(row.reach_quantitative_promotion.blockers.includes(
    "CONTINUOUS_CELL_COVERAGE_NOT_CERTIFIED"));
  assert(row.reach_quantitative_promotion.blockers.includes(
    "SHIFTED_REFINED_CONVERGENCE_NOT_ESTABLISHED"));
  const reach=row.mesh_audits.limited_reachable,full=row.mesh_audits.limited_full;
  const possible=row.mesh_audits.limited_reachable_possible;
  assert(full.reported_volume<=reach.reported_volume+1e-12);
  assert.equal(full.triangles,0);
  for(const candidate of [reach,possible]){
    assert.equal(candidate.physical_reach_audit.scope,
      "all vertices and all triangle centroids");
    assert(candidate.physical_reach_audit.declared_error_budget>0);
  }
  if(!reach.physical_reach_audit.within_declared_budget||
      !possible.physical_reach_audit.within_declared_budget)
    assert(row.reach_quantitative_promotion.blockers.includes(
      "PHYSICAL_REACH_CONTAINMENT_OVER_BUDGET"));
  if(reach.position_triangle_diagnostic.contradiction_observed)
    assert(row.reach_quantitative_promotion.blockers.includes(
      "SAMPLED_POSITION_CONTRADICTION"));
  assert.equal(row.reach_topology.status,
    reach.positive_boundary_components>1?"UNRESOLVED":"CONSISTENT");
  if(reach.positive_boundary_components>1)
    assert(row.reach_quantitative_promotion.blockers.includes(
      "UNEXPLAINED_COMPONENT_ANOMALY"));
}

const expected={"01":0,"02":27,"03":1,"04":0,"05":0,"06":22,
  "07":0,"08":0,"09":0,"10":260,"W":1339};
const samples=read("data/sampled-diagnostics.json");
for(const row of samples.records){
  const expectedCount=row.id==="W"&&row.directions===126?0:expected[row.id];
  assert.equal(row.all_tested_candidate_nodes,expectedCount,
    row.id+"/"+row.directions);
  assert.match(row.role,/not a reach or full-pointing certificate/);
}

const proof=read("data/proof-records.json");
assert.equal(proof.five_stop_global.status,"PROVED_EMPTY");
assert.equal(proof.five_stop_global.does_not_claim_empty_reach,true);
assert.equal(proof.case03.decision,"NO");
assert.deepEqual(proof.case03.missing_direction,
  [0.8375864460328166,0,0.5463048099935744]);

const locked=read("data/locked-wrist-shell.json");
assert.equal(locked.shell.status,"EXACT");
assert.deepEqual(locked.shell.intervals,[[.25,2.25]]);
assert(Math.abs(locked.shell.volume-47.647488579445195)<2e-12);

const thin=read("data/thin-shell-convergence.json");
assert.deepEqual(thin.rows.map(row=>row.resolution),[32,52,76,100,128]);
for(const row of thin.rows){
  assert(row.established_reach_volume+1e-12>=row.full_pointing_volume);
  assert(row.established_reach_exact_lower_bound>.187);
  assert(row.unresolved);
}
assert(thin.rows.at(-1).full_relative_error<.01);
assert(thin.rows.at(-1).established_reach_relative_tessellation_error<.01);

for(const item of manifest.artifacts){
  const file=path.join(root,item.path);assert(isFile(file),item.path);
  assert.equal(sha(file),item.sha256,item.path);
}
for(const [name,expectedHash] of Object.entries(manifest.source_sha256)){
  const source=name==="controls"?"uru_02b_controls.json":
    name==="position"?"uru_position.js":name==="inverse"?"uru_inverse.js":
    name==="model"?"uru_model.js":name==="surface"?"uru_surface.js":"export_uru_02b.cjs";
  assert.equal(sha(path.join(__dirname,source)),expectedHash,source);
}

console.log(JSON.stringify({status:"PASS",checksum_entries:ledger.length,
  meshes:audit.audits.length,arms:records.length,
  connected_reach_unresolved:records.filter(row=>row.reach_topology.status==="UNRESOLVED").map(row=>row.id),
  thin_highest_relative_error:thin.rows.at(-1).full_relative_error},null,2));
