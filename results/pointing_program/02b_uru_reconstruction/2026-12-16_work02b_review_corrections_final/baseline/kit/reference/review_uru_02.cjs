// Run with Node from the integrated package root or supply that root as argv[2].
// Read-only. The output is a measurement ledger, not a workspace certificate.
"use strict";
const fs = require("node:fs"), path = require("node:path"), assert = require("node:assert/strict");
const root = path.resolve(process.argv[2] || "."), lab = path.join(root,"docs/paper/interactive/pointing_lab");
const M = require(path.join(lab,"uru_model.js")), I = require(path.join(lab,"uru_inverse.js"));
const PM = require(path.join(lab,"pointing_math.js"));
const arms = require(path.join(lab,"workspace_cases.json")).cases;
const Q = M.profiles.five, control = [1,1,0.25];
assert.deepEqual(Q,[[-60,60],[-135,120],[15,145],[-165,165],[-165,165]]);
function heading([a,b,c],p) {
  // Use the allowed signed horizontal sheet and shorten the forearm by c.
  const [x,y,z] = p, r = Math.hypot(x,y), s = Math.sign(x), h = s*r;
  const cos1 = x/h, sin1 = y/h, B = b-c;
  const cos3 = (h*h + z*z - a*a - B*B)/(2*a*B);
  assert(r>c && B>0 && Math.abs(cos3)<1 && cos1>=.5-1e-12);
  const q3 = Math.acos(cos3), q1 = Math.atan2(sin1,cos1);
  const q2 = Math.atan2(-z,h) - Math.atan2(B*Math.sin(q3),a+B*cos3);
  const t = q2+q3;
  const d = [-cos1*Math.cos(t),-sin1*Math.cos(t),Math.sin(t)];
  // A deliberately illegal half-turn provides an independent geometric check.
  const pose = PM.sourceFK(a,b,c,[q1,q2,q3,Math.PI,0]);
  const dist = (v,w)=>Math.hypot(...v.map((u,i)=>u-w[i]));
  assert(Math.max(dist(pose.P,p),dist(pose.d,d))<1e-12);
  return d;
}
function census(id,l,n,count) {
  const fields=M.fields(l,Q), classify=M.masks(fields,count), step=2*fields.scale*1.035/n;
  let nodes=0,excluded=0,first=null;
  for(let k=-n/2;k<=n/2;k++) for(let j=-n/2;j<=n/2;j++) for(let i=-n/2;i<=n/2;i++){
    const p=[i*step,j*step,k*step];
    if(fields.full(...p)<=fields.eps || classify(...p)!==3)continue;
    const d=heading(l,p),decision=I.solve(l,p,d,Q).status;
    nodes++;
    if(decision==="NO")excluded++;
    if(!first)first={p,d,decision};
  }
  return {id,n,count,nodes,excluded,first};
}
const census126=arms.map(arm=>census(arm.id,arm.lengths_decimal.map(Number),52,126));
const W54=census("W",control,52,54);
const W126=census("W",control,52,126);
const nearStraight=[0,.1,1].map(width=>{
  const q=[null,null,null,null,[-width,width]],mesh=M.build(control,q,52,126);
  const p=[1.25,0,-1],d=[1,0,0];
  return {width,volume:mesh.reachable.volume,triangles:mesh.reachable.faces.length,
          reachableLowerBound:4*Math.PI/3*(2.25**3-.25**3),witness:I.solve(control,p,d,q).status};
});
const thin=[32,52,76,100].map(n=>{
  const l=[1,1,.001],q=[[-45,45],null,[45,46],null,null],mesh=M.build(l,q,n);
  return {n,reach:mesh.reachable.volume,full:mesh.full_pointing.volume,integrated:M.fullVolume(M.fields(l,q))};
});
const yaw=[[[.0801,.0601,1],[.8,.6,0],"YES"],[[.0601,.08010000000000002,1],[.6,.8,0],"NO"]].map(([p,d,expected])=>{
  const result=I.solve([1,1,.1],p,d,M.profiles.sector);
  return {p,d,expected,reported:result.status,reason:result.reason};
});
const cardinal=[2*Math.cos(Math.PI/2),2,0], l=[1,1,0];
const sameQuery={p:cardinal,sphere:M.fields(l,M.profiles.free).classify(cardinal),
                 direction:I.solve(l,cardinal,[1,0,0],M.profiles.free).status};
const transitions=[[52,54],[40,126],[52,126]].map(([n,count])=>{
  const m=M.build(control,Q,n,count);
  return {n,count,allTested:m.full_pointing.volume,triangles:m.full_pointing.faces.length};
});
// Count connected boundary components with positive signed volume in serialized OBJ.
// Negative orientation corresponds to an inner cavity. This is a mesh diagnostic.
function components(id) {
  const file=path.join(root,"Meshes",id+"_five_sampled.obj");
  const vertices=[null], faces=[], parent=[0];
  function find(i){while(i!==parent[i]){parent[i]=parent[parent[i]];i=parent[i]}return i;}
  for(const line of fs.readFileSync(file,"utf8").split(/\r?\n/)){
    if(line.startsWith("g all_tested"))break;
    if(line.startsWith("v ")){parent.push(vertices.length);vertices.push(line.slice(2).split(" ").map(Number));}
    if(line.startsWith("f ")){
      const [i,j,k]=line.slice(2).split(" ").map(Number);
      parent[find(j)]=find(i);parent[find(k)]=find(i);faces.push([i,j,k]);
    }
  }
  const volumes=new Map();
  for(const [i,j,k] of faces){
    const [x,y,z]=vertices[i],[a,b,c]=vertices[j],[u,v,w]=vertices[k], key=find(i);
    const delta=(x*(b*w-c*v)+y*(c*u-a*w)+z*(a*v-b*u))/6;
    volumes.set(key,(volumes.get(key)||0)+delta);
  }
  return [id,[...volumes.values()].filter(v=>v>0).length];
}
const positiveShells=Object.fromEntries([...arms.map(a=>a.id),"W"].map(components));
console.log(JSON.stringify({census126,W54,W126,nearStraight,thin,yaw,sameQuery,transitions,positiveShells},null,2));
