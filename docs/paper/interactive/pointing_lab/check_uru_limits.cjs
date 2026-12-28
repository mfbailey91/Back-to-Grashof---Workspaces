"use strict";
const assert=require("node:assert/strict"),fs=require("node:fs");
const PM=require("./pointing_math"),I=require("./uru_inverse"),M=require("./uru_model");
const {cases}=require("./workspace_cases.json"),l=[1,1,.25],P=M.profiles;
const x=[1,0,0],y=[0,1,0],neg=[-1,0,0],w=M.fields(l,P.worked);
assert.deepEqual([w.classify(x),w.classify(y),w.classify(neg)],["FULL","NONE","FULL"]);
assert.equal(M.fields(l,[[-14,14],null,[80,140],null,null]).classify(x),"PARTIAL");
assert.equal(w.classify([.45,.2,0]),"PARTIAL");
assert.equal(w.classify([.35,.3,0]),"NONE");
assert.equal(M.fields(l,[[165,195],null,[80,140],null,null]).classify(x),"FULL");
const alt=I.solve(l,[1.25,0,0],x,[null,null,null,[170,190],[-130,-110]]);
assert.equal(alt.status,"YES");assert(Math.abs(alt.q[3]-Math.PI)<1e-10);
assert.notEqual(I.solve(l,[1.25,0,0],x,[[1e-10,30],null,null,null,null]).status,"YES");
assert.equal(I.solve([1,1,2**-54],[2,0,0],neg,P.free).status,"NO");
assert.equal(I.solve([1.6,1.2,.2],[3,0,0],x,[null,null,[0,0],null,null]).status,"YES");
assert.equal(I.solve([1.6,1.2,.2],[.6,0,0],x,[null,null,[180,180],null,null]).status,"YES");
assert.throws(()=>M.validate(l,[[20,-20],null,null,null,null]));
assert.throws(()=>M.validate(l,[[NaN,40],null,null,null,null]));
const measure=(a,b)=>Math.hypot(...a.map((v,i)=>v-b[i]));
let residual=0,hits=0,tests=0;
function closed(m){
  const edges=new Map(),n=m.vertices.length;
  for(const [a,b,c] of m.faces){
    assert(a!==b&&b!==c&&c!==a);
    for(const [i,j] of [[a,b],[b,c],[c,a]]){
      assert(i>=0&&i<n);
      const key=Math.min(i,j)*n+Math.max(i,j);
      edges.set(key,(edges.get(key)||0)+(i<j?1:3));
    }
  }
  for(const total of edges.values())assert.equal(total,4);
  assert(m.volume>=0&&Number.isFinite(m.area));
}
for(const a of cases){
  const lens=a.lengths_decimal.map(Number),free=M.fields(lens,P.free);
  assert(Math.abs(M.fullVolume(free)-a.full_pointing_volume)<1e-10);
  for(const [lo,hi] of a.full_pointing_intervals)for(const r of new Set([lo,hi])){
    assert.equal(free.classify([r,0,0]),"FULL");
    for(const d of [x,neg])assert.equal(I.solve(lens,[r,0,0],d,P.free).status,"YES");
  }
  const base=M.build(lens,P.free,32),limited=M.build(lens,P.sector,32);
  for(const layer of ["reachable","full_pointing"]){
    closed(base[layer]);closed(limited[layer]);
    assert(limited[layer].volume<=base[layer].volume+1e-10);
  }
  if(a.id==="09")assert.equal(base.full_pointing.faces.length,0);
}
let seed=21912;
function rand(){seed=(Math.imul(1664525,seed)+1013904223)>>>0;return seed/2**32;}
for(let i=0;i<4000;i++){
  const lens=[.2+rand(),.2+rand(),i%9?rand():0];
  const q=Array.from({length:5},()=>rand()*15-7.5);
  const stops=q.map(a=>[a*180/Math.PI-1,a*180/Math.PI+1]);
  const {P:target,d}=PM.sourceFK(...lens,q),solution=I.solve(lens,target,d,stops);
  assert.equal(solution.status,"YES");
  const fk=PM.sourceFK(...lens,solution.q);
  residual=Math.max(residual,measure(fk.P,target),measure(fk.d,d));
  const subset=M.fields(lens,[stops[0],null,stops[2],null,null]);
  assert(subset.reach(...target)>=-1e-12);
}
assert(residual<1e-11);
for(const stops of [P.sector,P.worked,P.yaw,P.elbow,[[153,205],null,[138,224],null,null]]){
  const model=M.fields(l,stops),probe=I.makeProbe(l,stops);
  for(let i=0;i<650;i++){
    const p=[rand()*4-2,rand()*4-2,rand()*4-2],r=model.reach(...p),f=model.full(...p);
    const scale=M.fields([10,10,2.5],stops);
    assert(Math.abs(r*10-scale.reach(...p.map(v=>10*v)))<1e-11);
    assert(Math.abs(f*10-scale.full(...p.map(v=>10*v)))<1e-11);
    for(const d of M.directions(54)){
      const hit=probe(...p,...d);
      if(hit){hits++;assert(r>=-1e-12);}
      if(f>1e-12)assert(hit);
      tests++;
    }
  }
}
const a=M.build(l,P.five,26,18),b=M.build(l,P.five,26,54);
assert(b.reachable.volume>=a.reachable.volume-1e-10);
assert(b.full_pointing.volume<=a.full_pointing.volume+1e-10);
assert(M.obj(a).includes("all_tested_candidate"));
// 02B resolves the former UNKNOWN: a direct position witness supplies one
// direction and the structural wrist-half-turn proof supplies a missing one.
assert.equal(M.fields(l,P.five).classify(x),"PARTIAL");
for(const p of [P.free,P.sector,P.worked]){
  const volume=M.fullVolume(M.fields(l,p)),v1=M.build(l,p,32).full_pointing.volume,v2=M.build(l,p,84).full_pointing.volume;
  assert(Math.abs(v2-volume)<Math.abs(v1-volume));
}
console.log("PASS 10 frozen arms, boundary requests, closed meshes, alternate wrist, scaling, nested sampling and refinement.");
console.log({fkRoundTrips:4000,residual,tests,hits});
