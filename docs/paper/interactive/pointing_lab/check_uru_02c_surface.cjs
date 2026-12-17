#!/usr/bin/env node
/* Offline tests for actual predicate refinement. Does not certify closed cells. */
"use strict";

const assert=require("node:assert/strict");
const Surface=require("./uru_surface.js");
const Model=require("./uru_model.js");
const Position=require("./uru_position.js");

function audit(mesh,m,decide){
  let vertexFailure=0,centroidFailure=0,vertexOverBudget=0,centroidOverBudget=0,
    overBudgetAcrossYawCrease=0,maxViolation=0;
  const budget=.002*Math.max(1,m.scale*1.035);
  // Components must share edges. Coincident endpoints alone are insufficient.
  const parent=Int32Array.from({length:mesh.faces.length},(_,i)=>i);
  function root(i){
    while(i!==parent[i]){parent[i]=parent[parent[i]];i=parent[i];}
    return i;
  }
  const votes=new Float64Array(mesh.faces.length);
  const edges=new Map(),keys=new Set(),sample={YES:0,NO:0,UNKNOWN:0};
  for(const p of mesh.vertices){
    const gap=-m.reach(...p);
    if(gap>1e-10)vertexFailure++;
    if(gap>budget)vertexOverBudget++;
    maxViolation=Math.max(maxViolation,gap);
    keys.add(p.join(","));
  }
  assert.equal(keys.size,mesh.vertices.length,"coincident vertices");
  const sampleCount=Math.min(512,mesh.faces.length);
  for(let i=0;i<mesh.faces.length;i++){
    const [ia,ib,ic]=mesh.faces[i],a=mesh.vertices[ia],b=mesh.vertices[ib],c=mesh.vertices[ic];
    const u=b.map((x,j)=>x-a[j]),v=c.map((x,j)=>x-a[j]);
    assert(Math.hypot(u[1]*v[2]-v[1]*u[2],u[2]*v[0]-v[2]*u[0],u[0]*v[1]-v[0]*u[1])>0,
      "degenerate triangle");
    for(const [s,t] of [[ia,ib],[ib,ic],[ic,ia]]){
      const key=Math.min(s,t)*mesh.vertices.length+Math.max(s,t);
      const row=edges.get(key)||[0,0,i];row[0]++;row[1]+=s<t?1:-1;edges.set(key,row);
      parent[root(i)]=root(row[2]);
    }
    votes[i]=a[0]*(u[1]*v[2]-v[1]*u[2])+a[1]*(u[2]*v[0]-v[2]*u[0])+a[2]*(u[0]*v[1]-v[0]*u[1]);
    const p=a.map((x,j)=>(x+b[j]+c[j])/3),gap=-m.reach(...p);
    if(gap>1e-10)centroidFailure++;
    if(gap>budget){
      centroidOverBudget++;
      if(Math.min(a[0],b[0],c[0])<0&&Math.max(a[0],b[0],c[0])>0)overBudgetAcrossYawCrease++;
    }
    maxViolation=Math.max(maxViolation,gap);
  }
  for(const edge of edges.values())assert(edge[0]===2&&edge[1]===0,"edge incidence");
  for(let i=0;i<sampleCount;i++){
    const f=mesh.faces[Math.floor(i*mesh.faces.length/sampleCount)];
    const p=[0,1,2].map(j=>f.reduce((s,k)=>s+mesh.vertices[k][j],0)/3);
    sample[decide(...p)]++;
  }
  const components=new Map();
  for(let i=0;i<votes.length;i++){
    const id=root(i);components.set(id,(components.get(id)||0)+votes[i]/6);
  }
  const signed=[...components.values()];
  assert(Math.abs(signed.reduce((a,b)=>a+b,0)-mesh.volume)<1e-9);
  const topology={vertices:mesh.vertices.length,faces:mesh.faces.length,opposed_edges:edges.size,
    positive_components:signed.filter(x=>x>1e-12).length,
    cavities:signed.filter(x=>x< -1e-12).length,
    near_zero_components:signed.filter(x=>Math.abs(x)<=1e-12).length};
  return {volume:mesh.volume,topology,vertexFailure,centroidFailure,vertexOverBudget,centroidOverBudget,
    overBudgetAcrossYawCrease,maxViolation,sample,refinement:mesh.refinement};
}

// The optional path must keep both bracketing policies explicit.
function controls(){
  const band=(x,y,z)=>{
    const d=Math.hypot(x,y,z);
    return d<.62?"YES":d>.68?"NO":"UNKNOWN";
  };
  const n=8,extent=1,values=new Float64Array((n+1)**3);
  let i=0;
  for(let z=-4;z<=4;z++)for(let y=-4;y<=4;y++)for(let x=-4;x<=4;x++)
    values[i++]=.625-Math.hypot(x,y,z)/4;
  const confirmed=Surface.extractGrid(values,extent,n,{decide:band,mode:"confirmed"});
  // Both grids agree at their nodes. Only the off-grid decision band differs.
  const possible=Surface.extractGrid(values,extent,n,{decide:band,mode:"possible"});
  assert.deepEqual(confirmed.faces,possible.faces);
  assert(confirmed.refinement.unknown_edges>0);
  assert(possible.refinement.unknown_edges>0);
  assert(confirmed.volume<possible.volume);
  assert(confirmed.vertices.every(v=>band(...v)==="YES"));
  assert(possible.vertices.every(v=>band(...v)!=="NO"));
  assert.throws(()=>Surface.extractGrid(values,extent,n,{decide:band,mode:"guess"}),RangeError);
  assert.throws(()=>Surface.extractGrid(values,extent,n,{decide:()=>false}),/YES/);
  // A zero-width contact cannot seed a solid by itself.
  const plane=Surface.extract((x,y,z)=>-Math.abs(x),extent,n);
  assert.equal(plane.volume,0);
  assert.equal(plane.faces.length,0);
}
controls();

function arm02(n,shift,alignYaw=false){
  const L=[1.6,1.2,.2],s=Model.profiles.five,m=Model.fields(L,s),extent=m.scale*1.035,
    step=2*extent/n,grid=new Float64Array((n+1)**3),shiftSteps=[alignYaw?0:shift,shift,shift],
    offset=shiftSteps.map(x=>x*step);
  const decide=(x,y,z)=>Position.decide(L,[x,y,z],s).decision;
  const shifted=(x,y,z)=>decide(x+offset[0],y+offset[1],z+offset[2]);
  let i=0,unknownNodes=0;
  for(let k=-n/2;k<=n/2;k++)for(let j=-n/2;j<=n/2;j++)for(let h=-n/2;h<=n/2;h++){
    const p=[h*step+offset[0],j*step+offset[1],k*step+offset[2]];let f=m.reach(...p);
    if(f>0){
      const result=decide(...p);
      if(result==="UNKNOWN")unknownNodes++;
      f=result==="YES"?Math.min(f,step/2):-step/2;
    }
    grid[i++]=f>m.eps?f:Math.min(f,0);
  }
  const linear=Surface.extractGrid(grid,extent,n);
  const refined=Surface.extractGrid(grid,extent,n,{decide:shifted,iterations:7,mode:"confirmed"});
  if(shift)for(const mesh of [linear,refined])for(const v of mesh.vertices)
    for(let axis=0;axis<3;axis++)v[axis]+=offset[axis];
  const baseline=audit(linear,m,decide),result=audit(refined,m,decide);
  assert.deepEqual(refined.faces,linear.faces);
  assert.equal(result.refinement.centroid_audit.yes+result.refinement.centroid_audit.no+
    result.refinement.centroid_audit.unknown,refined.faces.length);
  assert(result.refinement.max_transition_width<=Math.sqrt(3)*step/128+1e-13);
  return {n,step,shift_in_grid_steps:shiftSteps,offset_xyz:offset,
    unknownNodes,baseline,refined:result};
}

const report=[arm02(52,0)],{baseline,refined}=report[0];
assert(refined.vertexFailure<baseline.vertexFailure);
assert(refined.centroidFailure<baseline.centroidFailure);
assert(refined.vertexOverBudget===0&&refined.centroidOverBudget===0);
assert(refined.sample.NO<baseline.sample.NO);
if(process.argv.includes("--convergence")){
  for(const [n,shift] of [[52,.5],[76,0],[76,.5]])report.push(arm02(n,shift));
  if(process.argv.includes("--seam")){
    // The five-stop relaxed yaw domain has a crease at x=0. Keep only this
    // axis aligned to isolate cut sensitivity while still shifting y and z.
    report.push(arm02(52,.5,true),arm02(76,.5,true));
  }
}
const change=(from,to)=>{
  const v=report[from].refined.volume,w=report[to].refined.volume;
  return {from,to,volume_change:w-v,relative_change:(w-v)/v};
};
const changes=report.length>1?[change(0,1),change(2,3),change(0,2),change(1,3)]:[];
if(report.length===6)changes.push(change(0,4),change(2,5),change(4,5));
console.log(JSON.stringify({scope:"Arm 02 sampled geometry. Continuous containment unresolved.",
  lengths:[1.6,1.2,.2],stops_degrees:Model.profiles.five,iterations:7,chord_passes:4,
  control:"Direct status of 512 regularly spaced triangle centers. All centers also audited in refined mesh.",
  report,changes},null,2));
