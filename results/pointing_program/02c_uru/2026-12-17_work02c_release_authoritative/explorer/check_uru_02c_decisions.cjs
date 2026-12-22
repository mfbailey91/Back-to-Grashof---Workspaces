/* Family A. All angles at the UI boundary are lifted degrees. */
"use strict";
const assert=require("node:assert/strict"),M=require("./uru_model"),P=require("./uru_position"),I=require("./uru_inverse");
const W=[1,1,.25],F=M.profiles.five;
const L=[[ -45,45 ],null,[15,145],null,[0,180]];
assert.equal(I.solve(W,[1,0,0],[1,0,0],L).status,"NO");
assert.equal(I.solve(W,[1,0,0],[-1,0,0],L).status,"YES");
assert.equal(M.fields(W,L).classify([1,0,0]),"PARTIAL");
assert.equal(M.fields(W,[null,null,null,[-90,90],null]).classify([1,0,0]),"FULL");
const lock=[null,null,null,null,[0,0]];
assert.equal(P.decide([.5,2,1],[0,0,2],lock).decision,"NO");
assert.equal(P.radialShell([.5,2,1],lock).exact,false);
assert.equal(P.decide([.5,2,1],[2,0,0],lock).decision,"YES");
const lifts=[[-60,60],null,null,[360,720],[0,0]];
const lifted=P.decide(W,[1,0,0],lifts);
assert.equal(lifted.decision,"YES");
assert(lifted.q[3]>=2*Math.PI&&lifted.q[3]<=4*Math.PI);
for(const limits of [F,F.map(v=>v.map(x=>x+360)),[[-60,59],...F.slice(1)],[...F.slice(0,4),[-164,164]]]){
  const s=M.fields(W,limits);
  assert.equal(s.classify([.1,0,.5]),"PARTIAL");
  assert.equal(P.decide(W,[0,0,11*2*2.25*1.035/52],limits).decision,"NO");
}
console.log("PASS shifted lifts, offset pitch, radial gaps and five-stop decisions");
assert.equal(M.fields(W,[null,[-135,120],null,null,null]).classify([1,0,0]),"FULL");
assert.equal(M.fields(W,[null,[-135,89],null,null,null]).requireIK,true);
assert.equal(P.decide([1.6,1.2,.2],[.2,0,0],lock).decision,"YES");
assert.equal(P.decide(W,[.24999999999999997,0,0],lock).decision,"NO");
assert.equal(P.decide(W,[2.232,0,0],L).decision,"NO");
for(const pair of [[-80,80],[-80,0],[0,80],[280,365]]){
  const stop=[null,null,null,null,pair],m=M.fields(W,stop),mesh=M.build(W,stop,24,54);
  assert.equal(m.classify([1,0,0]),"FULL");
  assert.equal(m.classify([.25,0,0]),"FULL");
  assert.equal(m.classify([.24,0,0]),"PARTIAL");
  assert.equal(mesh.meta.full_status,"ANALYTICAL");
  assert.deepEqual(mesh.full_pointing.contacts,[.25]);
  assert(Math.abs(mesh.meta.bands.full[1][0]-(.25+2*Math.cos(80*Math.PI/180)))<1e-14);
}
// Four symmetric Arm 10 atlas points need 3405 boxes. A truncated
// search must stay open without treating its visited nodes as a proof.
for(const [i,j] of [[-8,-7],[-8,7],[-7,-8],[-7,8]]){
  const point=[i,j,15].map(k=>k*(2*3*1.035/40)),l=[1.55,1.4,.05],s=[[-60,59],...F.slice(1)];
  assert.equal(P.decide(l,point,s,{maxBoxes:2048}).decision,"UNKNOWN");
  const solved=P.decide(l,point,s);
  assert.equal(solved.decision,"NO");assert(solved.enclosure.boxes>2048);
}
console.log("PASS Arm 10 finite-budget exclusions");
