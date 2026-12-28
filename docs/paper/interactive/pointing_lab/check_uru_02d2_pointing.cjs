"use strict";

const assert=require("node:assert/strict");
const fs=require("node:fs");
const path=require("node:path");
const {createHash}=require("node:crypto");
const E=require("./uru_evidence");
const M=require("./uru_model");
const P=require("./uru_position");
const I=require("./uru_inverse");
const R=require("./uru_request");

const W=[1,1,.25],Z=[0,0,1],rad=Math.PI/180;
const pitch=(lo,hi)=>[null,null,null,null,[lo,hi]];
const physical={geometry_id:"W",lengths:W,target:[1.74,0,0],direction:Z,limits:pitch(-60,60),
  target_provenance:"authored-decimal",direction_provenance:"authored-cardinal"};
const out=process.argv[2];
const old=process.argv[3]?require(path.resolve(process.argv[3],"docs/paper/interactive/pointing_lab/uru_evidence")):E;
if(out)fs.mkdirSync(out,{recursive:true});
const checks={};

function archivedGrid(lengths,limits,engine=E){
  const model=M.fields(lengths,limits),rule=engine.theorem(lengths,limits),shell=P.radialShell(lengths,limits);
  const step=model.scale*1.06/(.46*158),full=new Set();
  for(let row=0;row<158;row++)for(let column=0;column<158;column++){
    const target=[(column+.5-79)*step,(79-row-.5)*step,0];
    const result=engine.assess({...physical,lengths,limits,target,target_provenance:"derived-section"},
      {model,rule,shell,section:true});
    if(result.classification==="FULL")full.add(row*158+column);
  }
  return full;
}
const baseline=archivedGrid(W,pitch(-60,60),old);
assert.equal(baseline.size,4364);
checks.archived_xy=[[-60,60],[-60,60.1],[-60,59],[0,60],[-60,0],[300,360]].map(pair=>{
  const next=archivedGrid(W,pitch(...pair));
  const lost=[...baseline].filter(index=>!next.has(index));
  assert.deepEqual(lost,[],String(pair));
  return {pair,full:next.size,lost:lost.length};
});
checks.half=[[-1,90],[0,90],[-90,0],[359,450],[270,360]].map(pair=>{
  const limits=pitch(...pair),result=E.assess({...physical,target:[0,0,1.75],direction:[1,0,0],limits});
  const full=archivedGrid(W,limits).size;
  assert.equal(full,8920);
  assert.equal(result.requested_direction.status,"YES");
  const {q,independentError,independentDirectionError}=result.requested_direction;
  assert(q[4]>=pair[0]*rad&&q[4]<=pair[1]*rad);
  assert(independentError<5e-13&&independentDirectionError<5e-13);
  return {pair,full,physical_deg:q.map(angle=>angle/rad),independentError,independentDirectionError};
});
for(const scale of [.001,1,80])for(const pair of [[0,60],[-60,0],[300,360]]){
  const lengths=[scale,scale,scale/4],limits=pitch(...pair);
  const q=[.37,.46,-2.3,-.25,-59.99*rad],source=I.forward(lengths,q);
  const reflected=[q[0]+Math.PI,Math.PI-q[1],-q[2],-q[3],-q[4]];
  assert(Math.hypot(...P.independentPosition(lengths,reflected).map((x,i)=>x-source.points[3][i]))<1e-13*scale);
  assert(Math.hypot(...P.independentPosition([0,0,1],reflected).map((x,i)=>x-source.direction[i]))<1e-13);
  const lifted=E.checkDirection({...physical,lengths,limits,target:source.points[3],direction:source.direction,
    target_provenance:"computed-FK",direction_provenance:"computed-FK"});
  assert.equal(lifted.status,"YES");
  assert(lifted.q[4]>=pair[0]*rad&&lifted.q[4]<=pair[1]*rad);
}
assert.equal(P.pitchDescriptor(W,pitch(0,89.999)).kind,"w-interior");
assert.equal(P.pitchDescriptor(W,pitch(360,360)).kind,"locked-zero");
assert.equal(P.pitchDescriptor(W,pitch(359.9999999999,360)).alpha,1e-10);
assert.equal(P.pitchDescriptor(W,pitch(300,350)),null);
assert(!P.radialShell(W,pitch(-1e-100,-Number.MIN_VALUE)).retained_by_profile);
assert.equal(P.pitchDescriptor(W,[[-180,179.99999999999997],...pitch(0,90).slice(1)]),null);
for(const edge of [1.25,1.75]){
  assert.equal(E.assess({...physical,target:[edge,0,0]}).classification,"FULL");
  assert.equal(E.assess({...physical,target:[edge,0,0],target_provenance:"computed-contact"}).classification,"UNKNOWN");
}
const cardinals=[[0,0,1],[0,0,-1],[0,1,0],[0,-1,0],[1,0,0],[-1,0,0]];
checks.exact_contact_headings={YES:0,UNKNOWN:0,max_fk_error:0};
for(const scale of [.001,1,80])for(const {pair} of checks.archived_xy){
  const lengths=[scale,scale,scale/4],limits=pitch(...pair);
  for(const r of [5,7])for(const axis of cardinals)for(const direction of cardinals){
    const target=axis.map(x=>x*r*lengths[2]);
    const result=E.assess({...physical,lengths,limits,target,direction});
    assert.equal(result.classification,"FULL");
    const pose=result.requested_direction;
    assert.notEqual(pose.status,"NO");
    if(pose.q)assert(pose.q[4]>=pair[0]*rad&&pose.q[4]<=pair[1]*rad);
    checks.exact_contact_headings[pose.status]++;
    checks.exact_contact_headings.max_fk_error=Math.max(checks.exact_contact_headings.max_fk_error,
      pose.independentError||0);
  }
}

const q=R.create({...physical,limits:pitch(-59,59),coverage_mode:"heading-only"});
const session=R.evidenceSession(E),missing=E.searchMissing(q,{spiralCount:0});
assert.equal(session.assess(q).classification,"UNKNOWN");
assert.equal(missing.check.branches.length,8);
session.rememberMissing(q,missing.direction);
const linked=session.assess(q);
assert.equal(linked.classification,"PARTIAL");
assert.equal(E.assess(linked.linked_request).request_digest,linked.request_digest);
const reopened=R.evidenceSession(E).assess(R.fromSearch(R.toSearch(linked.linked_request)));
assert.equal(reopened.request_digest,linked.request_digest);
assert.equal(reopened.classification,"PARTIAL");
for(const edit of [{target:[1.5,0,0]},{geometry_id:"custom"},{lengths:[2,2,.5]},
    {limits:pitch(-60,60),profile_digest:q.profile_digest},{target_provenance:"derived-section"}]){
  const next=R.create({...linked.linked_request,...edit}),result=session.assess(next);
  assert.equal(result.linked_request.missing_heading,undefined);
  assert.equal(result.missing_heading_evidence,null);
  assert.notEqual(result.request_digest,linked.request_digest);
  if(edit.limits)assert.notEqual(next.profile_digest,q.profile_digest);
}
checks.evidence={classification:reopened.classification,digest:reopened.request_digest,
  missing:reopened.missing_heading_evidence};

const event=E.pitchBirthEvent(W);
assert.equal(event.kind,"SYMBOLIC_CONTACT");
assert.equal(event.width,0);
assert.equal(event.volume,0);
assert.equal(E.assess({...physical,limits:pitch(-event.angle_degrees,event.angle_degrees),
  target:[event.radius,0,0],target_provenance:"computed-contact"}).classification,"UNKNOWN");
for(const offset of [1e-8,1e-12]){
  assert.equal(E.theorem(W,pitch(-event.angle_degrees+offset,event.angle_degrees-offset)).full.length,0);
  assert(E.theorem(W,pitch(-event.angle_degrees-offset,event.angle_degrees+offset)).widths[0]>0);
}
checks.event=event;
for(const angle of [80,89.999]){
  const bundle=E.build(W,pitch(-angle,angle),52,54);
  const obj=M.obj(bundle,"full_pointing");
  assert.equal(bundle.meta.full_export.contact_count,1);
  assert.deepEqual(bundle.full_pointing.contacts,[.25]);
  assert(obj.includes("# contact radius 0.25"));
  if(bundle.meta.full_export.status==="BOUNDED_APPROXIMATION")
    assert.equal(bundle.meta.full_export.audit.contact_intersections,0);
}
checks.sweep=[];
for(const [angle,n] of [[60,52],[60,76],[50,52],[49.7,52],[49.67,52],[49.66,52],
    [49.66,76],[49.657,52],...[0,1e-8,-1e-8,1e-12,-1e-12].map(x=>[event.angle_degrees+x,52])]){
  const limits=pitch(-angle,angle),bundle=E.build(W,limits,n,54),audit=bundle.meta.full_export;
  const obj=M.obj(bundle,"full_pointing"),lines=obj.trim().split("\n");
  const vertices=lines.filter(row=>row.startsWith("v ")).map(row=>row.slice(2).split(" ").map(Number));
  const faces=lines.filter(row=>row.startsWith("f ")).map(row=>row.slice(2).split(" ").map(x=>Number(x)-1));
  const reopenedMeta=JSON.parse(lines[1].slice(2));
  assert.deepEqual(reopenedMeta.full_export,audit);
  if(audit.status==="BOUNDED_APPROXIMATION"){
    assert.deepEqual(vertices,bundle.full_pointing.vertices.map(v=>v.map(x=>Object.is(x,-0)?0:x)));
    assert.deepEqual(faces,bundle.full_pointing.faces);
    assert(audit.audit.worst_error_ratio<=1&&audit.audit.strict_incursions>0);
    assert(!audit.strictly_contained);
  }
  if(audit.status==="WITHHELD"){
    assert(!faces.length&&audit.reason);
    const group=M.obj(bundle).split("\ng full_pointing\n")[1];
    assert(group!==undefined&&!group.includes("\nf "));
    if(angle>event.angle_degrees)assert(E.fullVolume(bundle)>0);
  }
  if(angle===60)assert.equal(audit.status,"BOUNDED_APPROXIMATION");
  const filename="W-"+angle+"-n"+n+"-full.obj";
  if(out)fs.writeFileSync(path.join(out,filename),obj);
  checks.sweep.push({angle,n,sha256:createHash("sha256").update(obj).digest("hex"),filename,
    triangles:faces.length,volume:E.fullVolume(bundle),coverage:bundle.meta.full_status,...audit});
}
console.log(JSON.stringify(checks,null,2));
