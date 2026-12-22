#!/usr/bin/env node
"use strict";

// Fresh Work 02B export.  This file intentionally does not share the old
// export_uru_limits.cjs output directory or overwrite historical artifacts.
const assert=require("node:assert/strict");
const crypto=require("node:crypto");
const fs=require("node:fs");
const path=require("node:path");
const PM=require("./pointing_math.js");
const Model=require("./uru_model.js");
const Position=require("./uru_position.js");
const controls=require("./uru_02b_controls.json");
const {cases}=require("./workspace_cases.json");

const refine=process.argv.includes("--refine");
const output=path.resolve(process.argv[2]||"");
if(!process.argv[2])throw Error("Specify a fresh output directory.");
if(fs.existsSync(output))throw Error("Output directory already exists: "+output);
fs.mkdirSync(output,{recursive:false});
fs.mkdirSync(path.join(output,"meshes"));
fs.mkdirSync(path.join(output,"data"));

const sha=file=>crypto.createHash("sha256").update(fs.readFileSync(file)).digest("hex");
const stable=(file,value)=>fs.writeFileSync(file,JSON.stringify(value,null,2)+"\n");
const rel=file=>path.relative(output,file).split(path.sep).join("/");
const finite=v=>Number.isFinite(v);
const crossNorm=(a,b,c)=>{
  const x=b[0]-a[0],y=b[1]-a[1],z=b[2]-a[2];
  const u=c[0]-a[0],v=c[1]-a[1],w=c[2]-a[2];
  return Math.hypot(y*w-z*v,z*u-x*w,x*v-y*u);
};
const sixVolume=(a,b,c)=>{
  const x=b[0]-a[0],y=b[1]-a[1],z=b[2]-a[2];
  const u=c[0]-a[0],v=c[1]-a[1],w=c[2]-a[2];
  return a[0]*(y*w-z*v)+a[1]*(z*u-x*w)+a[2]*(x*v-y*u);
};

function auditMesh(mesh,scale=1) {
  assert(mesh&&Array.isArray(mesh.vertices)&&Array.isArray(mesh.faces));
  assert(mesh.vertices.every(v=>Array.isArray(v)&&v.length===3&&v.every(finite)));
  const edgeFaces=new Map(),faceEdges=[],areaTolerance=1e-24*Math.max(1,scale*scale);
  let signed6=0;
  mesh.faces.forEach((face,index)=>{
    assert(Array.isArray(face)&&face.length===3);
    const [i,j,k]=face;
    assert(Number.isInteger(i)&&Number.isInteger(j)&&Number.isInteger(k));
    assert(i>=0&&j>=0&&k>=0&&i<mesh.vertices.length&&j<mesh.vertices.length&&k<mesh.vertices.length);
    assert(i!==j&&j!==k&&i!==k);
    const triangle=[mesh.vertices[i],mesh.vertices[j],mesh.vertices[k]];
    assert(crossNorm(...triangle)>areaTolerance,"Degenerate triangle");
    signed6+=sixVolume(...triangle);
    const keys=[];
    for(const [a,b] of [[i,j],[j,k],[k,i]]){
      const key=a<b?a+","+b:b+","+a,sign=a<b?1:-1;
      const row=edgeFaces.get(key)||[];
      row.push([index,sign]);edgeFaces.set(key,row);keys.push(key);
    }
    faceEdges.push(keys);
  });
  for(const rows of edgeFaces.values()){
    assert.equal(rows.length,2,"Every solid edge must have two incidences");
    assert.equal(rows[0][1]+rows[1][1],0,"Opposing edge orientations required");
  }
  const neighbors=Array.from({length:mesh.faces.length},()=>[]);
  for(const rows of edgeFaces.values())if(rows.length===2){
    neighbors[rows[0][0]].push(rows[1][0]);
    neighbors[rows[1][0]].push(rows[0][0]);
  }
  const seen=new Uint8Array(mesh.faces.length),components=[];
  for(let seed=0;seed<mesh.faces.length;seed++)if(!seen[seed]){
    const stack=[seed];seen[seed]=1;let faces=0,six=0;
    while(stack.length){
      const index=stack.pop();faces++;
      const [i,j,k]=mesh.faces[index];
      six+=sixVolume(mesh.vertices[i],mesh.vertices[j],mesh.vertices[k]);
      for(const next of neighbors[index])if(!seen[next]){seen[next]=1;stack.push(next);}
    }
    components.push({faces,signed_volume:six/6,
      winding:six>0?"OUTER":six<0?"CAVITY":"ZERO"});
  }
  const signedVolume=signed6/6;
  assert(signedVolume>=-1e-12*Math.max(1,scale**3),"Net winding must be nonnegative");
  assert(Math.abs(signedVolume-mesh.volume)<=2e-10*Math.max(1,Math.abs(mesh.volume),scale**3),
    "Serialized mesh measure differs from the stored measure");
  return {
    vertices:mesh.vertices.length,triangles:mesh.faces.length,
    closed:mesh.faces.length===0||edgeFaces.size>0,
    finite:true,nondegenerate:true,opposing_incidence:true,
    signed_volume:signedVolume,reported_volume:mesh.volume,area:mesh.area,
    boundary_components:components,
    positive_boundary_components:components.filter(row=>row.signed_volume>1e-13*Math.max(1,scale**3)).length,
    cavity_components:components.filter(row=>row.signed_volume< -1e-13*Math.max(1,scale**3)).length,
  };
}

function meshObj(mesh,group,metadata) {
  const lines=["# Work 02B URU mesh","# "+JSON.stringify(metadata),"g "+group];
  for(const vertex of mesh.vertices)
    lines.push("v "+vertex.map(value=>Number(value).toPrecision(17)).join(" "));
  for(const face of mesh.faces)
    lines.push("f "+(face[0]+1)+" "+(face[1]+1)+" "+(face[2]+1));
  if(!mesh.faces.length)lines.push("# established solid group is empty");
  return lines.join("\n")+"\n";
}

function radiusIn(intervals,r,tolerance=2e-9) {
  return intervals.some(([lo,hi])=>r>=lo-tolerance&&r<=hi+tolerance);
}
const radialVolume=intervals=>4*Math.PI/3*intervals.reduce((sum,[lo,hi])=>sum+hi**3-lo**3,0);

const dot=(a,b)=>a[0]*b[0]+a[1]*b[1]+a[2]*b[2];
const subtract=(a,b)=>[a[0]-b[0],a[1]-b[1],a[2]-b[2]];
const addScaled=(a,b,t)=>[a[0]+t*b[0],a[1]+t*b[1],a[2]+t*b[2]];
const norm=a=>Math.hypot(...a);
function originSegmentDistance(a,b){
  const edge=subtract(b,a),denominator=dot(edge,edge);
  const t=denominator?Math.max(0,Math.min(1,-dot(a,edge)/denominator)):0;
  return norm(addScaled(a,edge,t));
}
function originTriangleDistance(a,b,c){
  const u=subtract(b,a),v=subtract(c,a);
  const normal=[u[1]*v[2]-u[2]*v[1],u[2]*v[0]-u[0]*v[2],u[0]*v[1]-u[1]*v[0]];
  const normal2=dot(normal,normal),planeOffset=dot(a,normal);
  const projected=normal2?normal.map(value=>value*planeOffset/normal2):a;
  const w=subtract(projected,a),uu=dot(u,u),uv=dot(u,v),vv=dot(v,v),wu=dot(w,u),wv=dot(w,v);
  const denominator=uu*vv-uv*uv;
  if(denominator){
    const s=(wu*vv-wv*uv)/denominator,t=(wv*uu-wu*uv)/denominator;
    if(s>=-2e-14&&t>=-2e-14&&s+t<=1+2e-14)return norm(projected);
  }
  return Math.min(originSegmentDistance(a,b),originSegmentDistance(b,c),originSegmentDistance(c,a));
}
function radialGap(intervals,r){
  if(radiusIn(intervals,r,0))return 0;
  return Math.min(...intervals.flatMap(([lo,hi])=>[Math.abs(r-lo),Math.abs(r-hi)]));
}
function triangleRadialAudit(mesh,{radial_boundaries=null,containment_intervals=null}={},scale=1){
  if(!mesh.faces.length)return {triangle_radial_audit:"EMPTY",max_radial_deviation:0,
    max_ideal_containment_gap:0,declared_chord_error_budget:.002*Math.max(1,scale)};
  const boundaries=radial_boundaries&&[...new Set(radial_boundaries.flat())];
  let maxDeviation=0,maxGap=0;
  for(const face of mesh.faces){
    const triangle=face.map(index=>mesh.vertices[index]);
    const radii=triangle.map(norm),minimum=originTriangleDistance(...triangle),maximum=Math.max(...radii);
    if(boundaries){
      const average=radii.reduce((sum,value)=>sum+value,0)/3;
      const boundary=boundaries.reduce((best,value)=>Math.abs(value-average)<Math.abs(best-average)?value:best);
      assert(radii.every(value=>Math.abs(value-boundary)<=2e-9*Math.max(1,scale)),
        "Exact radial tessellation vertex left its analytical boundary");
      maxDeviation=Math.max(maxDeviation,Math.abs(boundary-minimum),Math.abs(maximum-boundary));
    }
    if(containment_intervals){
      maxGap=Math.max(maxGap,radialGap(containment_intervals,minimum),radialGap(containment_intervals,maximum));
    }
  }
  const budget=.002*Math.max(1,scale);
  assert(maxDeviation<=budget,
    `Triangle chord ${maxDeviation} exceeds declared analytical-boundary error budget ${budget}`);
  assert(maxGap<=budget,
    `Triangle gap ${maxGap} leaves the ideal radial set beyond the declared chord budget ${budget}`);
  return {triangle_radial_audit:"BOUNDED",max_radial_deviation:maxDeviation,
    max_ideal_containment_gap:maxGap,declared_chord_error_budget:budget};
}

function physicalReachAudit(mesh,model,scale=1){
  if(!model)return null;
  const budget=.002*Math.max(1,scale);
  let vertex_violations=0,centroid_violations=0,
    vertex_over_budget=0,centroid_over_budget=0,max_violation=0;
  for(const point of mesh.vertices){
    const gap=Math.max(0,-model.reach(...point));
    max_violation=Math.max(max_violation,gap);
    if(gap>1e-10)vertex_violations++;
    if(gap>budget)vertex_over_budget++;
  }
  for(const face of mesh.faces){
    const point=[0,1,2].map(axis=>face.reduce(
      (sum,index)=>sum+mesh.vertices[index][axis],0)/3);
    const gap=Math.max(0,-model.reach(...point));
    max_violation=Math.max(max_violation,gap);
    if(gap>1e-10)centroid_violations++;
    if(gap>budget)centroid_over_budget++;
  }
  return {scope:"all vertices and all triangle centroids",
    declared_error_budget:budget,max_violation,vertex_violations,
    centroid_violations,vertex_over_budget,centroid_over_budget,
    within_declared_budget:vertex_over_budget===0&&centroid_over_budget===0};
}

function positionTriangleDiagnostic(mesh,control){
  if(!control||!mesh.faces.length)return null;
  const count=Math.min(512,mesh.faces.length),ledger={yes:0,no:0,unknown:0};
  for(let sample=0;sample<count;sample++){
    const face=mesh.faces[Math.floor(sample*mesh.faces.length/count)];
    const centroid=[0,1,2].map(axis=>face.reduce((sum,index)=>sum+mesh.vertices[index][axis],0)/3);
    const result=Position.decide(control.lengths,centroid,control.limits);
    ledger[result.decision.toLowerCase()]++;
  }
  return {role:"sampled contradiction check only; UNKNOWN is retained and this is not containment proof",
    sampled_triangle_centroids:count,...ledger,
    contradiction_observed:ledger.no>0};
}

const artifacts=[],audits=[],contacts=[];
function writeMesh(id,profile,layer,mesh,metadata) {
  const filename=path.join(output,"meshes",`${id}_${profile}_${layer}.obj`);
  const group=[id,profile,layer,metadata.evidence_status].join("_").replace(/[^A-Za-z0-9_]+/g,"_");
  const {reach_model,...writtenMetadata}=metadata;
  fs.writeFileSync(filename,meshObj(mesh,group,writtenMetadata));
  const audit={...auditMesh(mesh,metadata.scale),
    ...triangleRadialAudit(mesh,metadata,metadata.scale),
    physical_reach_audit:physicalReachAudit(mesh,reach_model,metadata.scale),
    position_triangle_diagnostic:positionTriangleDiagnostic(mesh,metadata.position_control)};
  audits.push({id,profile,layer,path:rel(filename),evidence_status:metadata.evidence_status,...audit});
  artifacts.push({path:rel(filename),kind:"mesh",sha256:sha(filename)});
  if(mesh.contacts?.length)contacts.push({id,profile,layer,radii:[...mesh.contacts]});
  return audit;
}

function sampledCensus(lengths,n,count) {
  const model=Model.fields(lengths,Model.profiles.five),mask=Model.masks(model,count);
  const extent=model.scale*1.035,step=2*extent/n;
  let allTested=0,anyHit=0;
  for(let k=-n/2;k<=n/2;k++)for(let j=-n/2;j<=n/2;j++)for(let i=-n/2;i<=n/2;i++){
    const x=i*step,y=j*step,z=k*step;
    if(model.reach(x,y,z)<0)continue;
    const bits=mask(x,y,z);
    if(bits&1)anyHit++;
    if(bits&2)allTested++;
  }
  return {n,directions:count,any_hit_nodes:anyHit,all_tested_candidate_nodes:allTested,
    role:"historical finite-direction diagnostic; not a reach or full-pointing certificate"};
}

const arms=cases.map(item=>({id:item.id,name:item.name,
  lengths:item.lengths_decimal.map(Number)}));
arms.push({id:"W",name:"Work 02 control",lengths:[1,1,.25]});
const records=[],atlasRows=[
  "id,name,a,b,c,resolution,directions,ideal_reach_mesh_estimate,ideal_full_mesh_estimate,limited_reach_mesh_estimate,limited_full_mesh_estimate,position_yes_nodes,position_unknown_nodes,reach_positive_boundary_components,full_status,limited_possible_mesh_estimate,reach_quantitative_status"
];
const expectedSamples={"01":0,"02":27,"03":1,"04":0,"05":0,"06":22,
  "07":0,"08":0,"09":0,"10":260};

for(const arm of arms){
  const {id,name,lengths}=arm,n=52,count=126;
  const ideal=Model.build(lengths,Model.profiles.free,n,count);
  if(refine)console.error("Refining arm",id);
  const limited=Model.build(lengths,Model.profiles.five,n,count,{refine});
  const limitedModel=Model.fields(lengths,Model.profiles.five);
  const possibleReach=limited.diagnostics.position_envelopes.possible;
  const reachIntervals=PM.workspaceIntervals(...lengths).reachable;
  const fullIntervals=PM.workspaceIntervals(...lengths).full;
  const idealReachAudit=writeMesh(id,"ideal","reachable",ideal.reachable,
    {evidence_status:"NUMERICAL_TESSELLATION_OF_EXACT_RADIAL_SET",scale:ideal.meta.extent,
      radial_boundaries:reachIntervals});
  const idealFullAudit=writeMesh(id,"ideal","full_pointing",ideal.full_pointing,
    {evidence_status:"NUMERICAL_TESSELLATION_OF_EXACT_RADIAL_SET",scale:ideal.meta.extent,
      radial_boundaries:fullIntervals});
  const limitedReachAudit=writeMesh(id,"five","reachable",limited.reachable,
    {evidence_status:"SAMPLED_CONFIRMED_NODE_CANDIDATE",scale:limited.meta.extent,
      reach_model:limitedModel,
      containment_intervals:reachIntervals,position_control:{lengths,limits:Model.profiles.five}});
  const limitedPossibleAudit=writeMesh(id,"five","reachable_possible",possibleReach,
    {evidence_status:"SAMPLED_POSSIBLE_NODE_ENVELOPE",scale:limited.meta.extent,
      reach_model:limitedModel,containment_intervals:reachIntervals});
  const limitedFullAudit=writeMesh(id,"five","full_pointing",limited.full_pointing,
    {evidence_status:"PROVED_EMPTY_FOR_PROFILE",scale:limited.meta.extent});
  assert(ideal.full_pointing.volume<=ideal.reachable.volume+
    2e-8*Math.max(1,ideal.reachable.volume));
  assert(ideal.full_pointing.vertices.every(vertex=>
    radiusIn(reachIntervals,Math.hypot(...vertex),2e-7*Math.max(1,...lengths))));
  assert(limited.reachable.volume<=ideal.reachable.volume+2e-8*Math.max(1,ideal.reachable.volume));
  assert(possibleReach.volume<=ideal.reachable.volume+2e-8*Math.max(1,ideal.reachable.volume));
  assert(limited.full_pointing.volume<=limited.reachable.volume+1e-12);
  assert(limited.full_pointing.volume<=ideal.full_pointing.volume+1e-12);
  assert(limited.reachable.vertices.every(vertex=>
    radiusIn(reachIntervals,Math.hypot(...vertex),2e-7*Math.max(1,...lengths))));
  assert(limited.full_pointing.vertices.every(vertex=>
    radiusIn(fullIntervals,Math.hypot(...vertex),2e-7*Math.max(1,...lengths))));
  const proof=Position.fiveStopFullExclusion(lengths,Model.profiles.five);
  assert(proof.applicable&&proof.full_pointing==="NO");
  const samples=id==="W"
    ? [sampledCensus(lengths,52,54),sampledCensus(lengths,52,126)]
    : [sampledCensus(lengths,52,126)];
  const sample=samples[0];
  if(id!=="W")assert.equal(sample.all_tested_candidate_nodes,expectedSamples[id]);
  else {
    assert.equal(samples[0].all_tested_candidate_nodes,1339);
    assert.equal(samples[1].all_tested_candidate_nodes,0);
  }
  const connectedAnomaly=limitedReachAudit.positive_boundary_components>1;
  const envelopeGap=limited.diagnostics.position_envelopes.volume_gap;
  const quantitativeBlockers=[...limited.meta.reach_quantitative_blockers];
  if(!limitedReachAudit.physical_reach_audit.within_declared_budget||
      !limitedPossibleAudit.physical_reach_audit.within_declared_budget)
    quantitativeBlockers.push("PHYSICAL_REACH_CONTAINMENT_OVER_BUDGET");
  if(limitedReachAudit.position_triangle_diagnostic.contradiction_observed)
    quantitativeBlockers.push("SAMPLED_POSITION_CONTRADICTION");
  if(connectedAnomaly)quantitativeBlockers.push("UNEXPLAINED_COMPONENT_ANOMALY");
  const uniqueBlockers=[...new Set(quantitativeBlockers)];
  const record={
    id,name,lengths,frame:"base XYZ",joint_order:controls.joint_order,
    profile:"five",profile_degrees:Model.profiles.five,resolution:n,
    position_solver:limited.meta.position_solver,
    boundary_refinement:limited.meta.boundary_refinement,
    position_status:limited.meta.position_status,
    position_ledger:limited.meta.position_ledger,
    position_unresolved:limited.meta.position_unresolved,
    position_envelopes:{confirmed_volume:limited.reachable.volume,
      possible_volume:possibleReach.volume,volume_gap:envelopeGap,
      role:"sampled node evidence only; neither envelope certifies whole cells"},
    full_pointing:{status:"NO",set_class:"NONE",proof:proof.reason,
      profile_domain_certificate:true,general_profile_certificate:false},
    containment:{
      full_subset_reach:true,limited_reach_subset_ideal:true,
      limited_full_subset_ideal_full:true,
    },
    reach_topology:{
      positive_boundary_components:limitedReachAudit.positive_boundary_components,
      connected_joint_domain:true,
      status:connectedAnomaly?"UNRESOLVED":"CONSISTENT",
      reason:connectedAnomaly?
        "Multiple positive-volume boundary components may be reconstruction artifacts; no physical islands claimed":null,
    },
    reach_quantitative_promotion:{status:"BLOCKED",blockers:uniqueBlockers,
      shifted_refined_convergence:{status:"NOT_ESTABLISHED",
        reason:"No independent shifted/refined whole-cell reconstruction is available"},
      global_certificate_claimed:false},
    sampled_diagnostics:samples,
    analytical_reference:{ideal_reachable_intervals:reachIntervals,
      ideal_full_pointing_intervals:fullIntervals,
      ideal_reachable_exact_volume:radialVolume(reachIntervals),
      ideal_full_pointing_exact_volume:radialVolume(fullIntervals)},
    numerical_mesh_estimates:{ideal_reachable_volume:ideal.reachable.volume,
      ideal_full_pointing_volume:ideal.full_pointing.volume,
      limited_confirmed_candidate_volume:limited.reachable.volume,
      limited_possible_candidate_volume:possibleReach.volume,
      limited_full_pointing_volume:limited.full_pointing.volume,
      role:"new numerical estimates; not quantitative reach or topology certificates"},
    mesh_audits:{ideal_reachable:idealReachAudit,ideal_full:idealFullAudit,
      limited_reachable:limitedReachAudit,limited_reachable_possible:limitedPossibleAudit,
      limited_full:limitedFullAudit},
  };
  records.push(record);
  atlasRows.push([id,JSON.stringify(name),...lengths,n,sample.directions,
    ideal.reachable.volume,ideal.full_pointing.volume,limited.reachable.volume,
    limited.full_pointing.volume,limited.meta.position_ledger?.yes||0,
    limited.meta.position_ledger?.unknown||0,
    limitedReachAudit.positive_boundary_components,"PROVED_EMPTY",possibleReach.volume,
    "BLOCKED"].join(","));
}

// Exact locked-wrist positive control.
const locked=controls.locked_wrist_shell;
const lockedShell=Position.radialShell(locked.lengths,locked.limits);
const lockedBundle=Model.build(locked.lengths,locked.limits,52,126);
const lockedAudit=writeMesh("W","q5_locked_zero","reachable",lockedBundle.reachable,
  {evidence_status:"NUMERICAL_TESSELLATION_OF_EXACT_POSITION_SHELL",scale:lockedBundle.meta.extent,
    radial_boundaries:lockedShell.intervals});
assert(Math.abs(lockedShell.volume-locked.volume)<2e-12);
assert(lockedBundle.meta.directions===0);

// Thin-shell convergence. The semantic reach layer is a separately derived
// radial-heading lower bound; the under-resolved Cartesian candidate and the
// analytical full-pointing layer remain distinct artifacts.
const thinRows=[],thin=controls.thin_shell,thinModel=Model.fields(thin.lengths,thin.limits);
for(const n of thin.resolutions){
  const bundle=Model.build(thin.lengths,thin.limits,n,54);
  const reference=Model.fullVolume(thinModel);
  const lower=bundle.diagnostics.established_reach_lower_bound;
  assert(lower&&bundle.meta.reach_quantitative_status==="LOWER_BOUND_ONLY");
  assert(bundle.reachable.volume+1e-12>=bundle.full_pointing.volume);
  const row={resolution:n,reference_full_volume:reference,
    established_reach_volume:bundle.reachable.volume,
    established_reach_exact_lower_bound:lower.exact_volume,
    established_reach_relative_tessellation_error:
      Math.abs(bundle.reachable.volume-lower.exact_volume)/lower.exact_volume,
    full_pointing_volume:bundle.full_pointing.volume,
    full_relative_error:Math.abs(bundle.full_pointing.volume-reference)/reference,
    raw_cartesian_reach_volume:bundle.diagnostics.raw_reach_mesh?.volume??bundle.reachable.volume,
    position_status:bundle.meta.position_status,
    unresolved:bundle.meta.position_unresolved};
  thinRows.push(row);
  if(n===thin.resolutions.at(-1)){
    const lowerAudit=writeMesh("thin","two_stop","reachable_established",bundle.reachable,
      {evidence_status:"ESTABLISHED_RADIAL_HEADING_REACH_LOWER_BOUND",
        scale:bundle.meta.extent,reach_model:thinModel});
    const fullAudit=writeMesh("thin","two_stop","full_pointing",bundle.full_pointing,
      {evidence_status:"NUMERICAL_TESSELLATION_OF_ANALYTICAL_SET",
        scale:bundle.meta.extent,reach_model:thinModel});
    assert(lowerAudit.physical_reach_audit.within_declared_budget);
    assert(fullAudit.physical_reach_audit.within_declared_budget);
    if(bundle.diagnostics.raw_reach_mesh)
      writeMesh("thin","two_stop","raw_cartesian_reach_sample",bundle.diagnostics.raw_reach_mesh,
        {evidence_status:"REJECTED_UNDERRESOLVED_SAMPLE",scale:bundle.meta.extent,
          reach_model:thinModel});
  }
}
assert(thinRows.at(-1).full_relative_error<.01);
assert(thinRows.at(-1).established_reach_relative_tessellation_error<.01);

const case03=controls.case03_exclusion;
const case03Proof=Position.fiveStopFullExclusion(case03.lengths,Model.profiles.five,case03.position);
assert.deepEqual(case03Proof.missing_direction,case03.direction);
const proofRecords={
  schema:"uru_02b_profile_proof_records_v1",
  axes:"z,y,y,z,y",home_tool:"+x",positive_lengths:true,
  five_stop_global:{
    status:"PROVED_EMPTY",scope:"full-pointing workspace for the shipped five-stop profile",
    does_not_claim_empty_reach:true,proof:Position.fiveStopFullExclusion([1,1,.25],Model.profiles.five).reason,
  },
  case03:{position:case03.position,missing_direction:case03Proof.missing_direction,
    decision:"NO",reason:case03Proof.reason},
};

const dataFiles=[
  ["data/atlas-records.json",records],
  ["data/mesh-audit.json",{schema:"uru_02b_mesh_audit_v1",audits}],
  ["data/contacts.json",{schema:"uru_02b_contacts_v1",records:contacts}],
  ["data/proof-records.json",proofRecords],
  ["data/locked-wrist-shell.json",{schema:"uru_02b_locked_shell_v1",
    control:locked,shell:lockedShell,mesh_audit:lockedAudit}],
  ["data/thin-shell-convergence.json",{schema:"uru_02b_thin_convergence_v1",rows:thinRows}],
  ["data/sampled-diagnostics.json",{schema:"uru_02b_sample_diagnostics_v1",
    records:records.flatMap(row=>row.sampled_diagnostics.map(sample=>({id:row.id,...sample})))}],
  ["data/profiles.json",{schema:"uru_02b_profiles_v1",degrees:Model.profiles,
    model_version:Model.version,joint_order:controls.joint_order}],
];
for(const [name,value] of dataFiles){
  const file=path.join(output,name);stable(file,value);
  artifacts.push({path:name,kind:"data",sha256:sha(file)});
}
const csvFile=path.join(output,"atlas.csv");
fs.writeFileSync(csvFile,atlasRows.join("\n")+"\n");
artifacts.push({path:"atlas.csv",kind:"table",sha256:sha(csvFile)});
const convergenceCsv=path.join(output,"thin-shell-convergence.csv");
fs.writeFileSync(convergenceCsv,
  "resolution,reference_full_volume,established_reach_volume,established_reach_exact_lower_bound,established_reach_relative_tessellation_error,full_pointing_volume,full_relative_error,raw_cartesian_reach_volume,position_status,unresolved\n"+
  thinRows.map(row=>[row.resolution,row.reference_full_volume,row.established_reach_volume,
    row.established_reach_exact_lower_bound,row.established_reach_relative_tessellation_error,
    row.full_pointing_volume,row.full_relative_error,row.raw_cartesian_reach_volume,
    row.position_status,JSON.stringify(row.unresolved)].join(",")).join("\n")+"\n");
artifacts.push({path:"thin-shell-convergence.csv",kind:"table",sha256:sha(convergenceCsv)});

const manifest={
  schema:"uru_02b_dom_free_export_v1",model_version:Model.version,
  boundary_refinement_requested:refine,deterministic_payload:true,timing_metadata_included:false,
  arms:arms.map(({id,name,lengths})=>({id,name,lengths})),
  profiles:["ideal","five"],resolution:52,direction_diagnostic_count:126,
  locked_wrist_shell:"data/locked-wrist-shell.json",
  thin_shell_convergence:"data/thin-shell-convergence.json",
  proof_records:"data/proof-records.json",mesh_audit:"data/mesh-audit.json",
  sampled_diagnostics:"data/sampled-diagnostics.json",
  evidence_boundaries:{
    general_five_stop_position_certificate:false,
    full_pointing_empty_for_five_profile:true,
    sampled_grid_global_certificate:false,
    quantitative_limited_mesh_promoted:false,
    confirmed_possible_envelopes_recorded:true,
    all_vertex_and_centroid_reach_audits:true,
    shifted_refined_convergence_established:false,
    continuous_motion_claimed:false,
  },
  artifacts,
  source_sha256:{
    controls:sha(path.join(__dirname,"uru_02b_controls.json")),
    position:sha(path.join(__dirname,"uru_position.js")),
    inverse:sha(path.join(__dirname,"uru_inverse.js")),
    model:sha(path.join(__dirname,"uru_model.js")),
    surface:sha(path.join(__dirname,"uru_surface.js")),
    exporter:sha(__filename),
  },
};
const manifestFile=path.join(output,"manifest.json");stable(manifestFile,manifest);
const files=[];
function walk(folder){
  for(const name of fs.readdirSync(folder).sort()){
    const file=path.join(folder,name);
    if(fs.statSync(file).isDirectory())walk(file);
    else if(path.basename(file)!=="SHA256SUMS")files.push(file);
  }
}
walk(output);
fs.writeFileSync(path.join(output,"SHA256SUMS"),
  files.sort((a,b)=>rel(a).localeCompare(rel(b)))
    .map(file=>sha(file)+"  "+rel(file)).join("\n")+"\n");
console.log(JSON.stringify({output,arms:arms.length,meshes:audits.length,
  thin_highest_relative_error:thinRows.at(-1).full_relative_error,
  connected_reach_unresolved:records.filter(row=>row.reach_topology.status==="UNRESOLVED").map(row=>row.id)},null,2));
