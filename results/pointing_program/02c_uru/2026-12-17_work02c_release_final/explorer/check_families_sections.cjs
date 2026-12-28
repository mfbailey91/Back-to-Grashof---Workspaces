"use strict";
const assert=require("node:assert/strict");
const rad=require("./pointing_math.js");
require("./families_source.js");
require("./families_bd.js");
require("./families_c.js");
require("./families_sections.js");
const {section}=PointingFamiliesSections;
const oracles={B:PointingFamiliesB,C:PointingFamiliesC,D:PointingFamiliesD};
const TAU=2*Math.PI;
const inInterior=(beta,rows)=>rows.some(([lo,hi])=>beta>lo+1e-8 && beta<hi-1e-8);
function build(family,lengths,p,lambda) {
  const oracle=oracles[family],kind=oracle.classify(lengths,p).kind;
  return section({family,lengths,p,lambda},oracle,kind);
}
function audit(family,lengths,p,lambda,betas) {
  const set=build(family,lengths,p,lambda);
  for (const beta of betas) {
    const k=oracles[family].direction(lengths,p,rad.direction(lambda,beta)).feasible;
    if (inInterior(beta,set.intervals)) assert.notEqual(k,false,JSON.stringify({family,lengths,p,lambda,beta,set}));
    if (inInterior(beta,set.blocked)) assert.notEqual(k,true,JSON.stringify({family,lengths,p,lambda,beta,set}));
  }
  assert(set.measure<=set.upperMeasure+1e-12);
  return set;
}
const p=[-1.4169258493930101,.44481099117547274,-.04064175486564636];
const lambda=2.7131644764079716;
const thin=audit("B",[.021535624731332064,.5778918661922217,1.4507095534168184],p,lambda,
  [1.2189505926626514,1.9704,1.32]);
assert.equal(thin.method,"Finite quartic section");
assert.equal(thin.intervals.length,2);
assert.equal(thin.contacts.length,4);

const beta=2.13,dir=rad.direction(.6,beta);
const narrow=audit("B",[1e-10,1,.7],dir.map((v,i)=>.7*v+(i===0?1:0)),.6,[beta]);
assert.equal(narrow.method,"Bounded offset-base section");
assert(inInterior(beta,narrow.unresolved));

const axis=audit("B",[.5,1,0],[1.1,0,0],.1,[0,.1,Math.PI]);
assert.equal(axis.status,"full");
const contact=audit("B",[.5,1,.25],[1.75,0,0],0,[.4,.8,1.6,Math.PI]);
assert.equal(contact.status,"partial");
assert.equal(contact.measure,0);
assert(contact.singletons.some(x=>Math.abs(x-Math.PI/2)<1e-5));
const ambiguous=audit("B",[.5,1,.2],[1.7,0,0],0,[.4,.8,1.6,Math.PI]);
assert.equal(ambiguous.method,"Bounded offset-base section");
assert(ambiguous.unresolved.length>0);

const cp=[1.99-56/113,7.5/113,0];
const cMeridian=audit("C",[1,1,.5],cp,Math.atan2(cp[1],cp[0]),[.5,1.5,2.5,3.5]);
assert.equal(cMeridian.method,"Coplanar meridian shell");
const cNearly=audit("C",[1,1,.5],cp,Math.atan2(cp[1],cp[0])+1e-15,[1.5,3.5]);
assert.equal(cNearly.method,"Bounded angular section");
const cGap=audit("C",[1,1,.5],cp,.20805613679102566,[0,1,2,3,4,5]);
assert(cGap.unresolved.length>0);
assert.equal(cGap.samples.length,144);
assert.notEqual(cGap.status,"full");
assert.equal(audit("D",[1,1,.5],cp,.208,[0,1,2,3,4,5]).measure,TAU);

let seed=20261212;
const random=()=>{
  seed=(Math.imul(1664525,seed)+1013904223)>>>0;return seed/2**32;
};
let total=0;
for (const family of ["B","C","D"]) for (let row=0;row<90;row++) {
  const lengths=[.08+1.8*random(),.08+1.8*random(),1.1*random()];
  const p=Array.from({length:3},()=>3*(random()-.5)),lambda=TAU*random();
  const betas=Array.from({length:127},(_,i)=>(i+.31)*TAU/127);
  audit(family,lengths,p,lambda,betas); total+=betas.length;
}
console.log("Directed section checks passed: "+total+" deterministic direction comparisons, plus tangency, thin arcs, off-plane and C/D controls.");
