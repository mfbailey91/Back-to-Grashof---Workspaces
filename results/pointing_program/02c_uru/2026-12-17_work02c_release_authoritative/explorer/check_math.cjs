"use strict";
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const m = require("./pointing_math.js");
const controls = require("./controls.json").cases;
const deg = Math.PI/180;
function close(a,b,eps=1e-9){ assert.ok(Math.abs(a-b)<=eps, a+" vs "+b); }
const closeD = (a,b) => a.forEach((x,i)=>close(x,b[i]));
const independentInside = (lengths,p,lambda,beta) => {
  const [a,b,c] = lengths;
  const k=p[0]*Math.cos(lambda)+p[1]*Math.sin(lambda);
  const wrist2=p.reduce((sum,x)=>sum+x*x,0)+c*c-2*c*(k*Math.sin(beta)+p[2]*Math.cos(beta));
  return wrist2 >= (a-b)**2-1e-12 && wrist2 <= (a+b)**2+1e-12;
};
const probes = [];
function check(lengths,p,lambda,id) {
  const section=m.circleCoverage(...lengths,p,lambda);
  const verify = beta => {
    const d=m.direction(lambda,beta);
    const expected=independentInside(lengths,p,lambda,beta);
    assert.equal(m.contains(section,beta),expected,id+" @ "+beta);
    const pose=m.pose(...lengths,p,d);
    assert.equal(pose.valid,expected,id+" poses @ "+beta);
    if (pose.valid) {
      closeD(pose.P,p);
      closeD(pose.d,d);
      const [a,b,c]=lengths;
      close(Math.hypot(...pose.E),a);
      close(Math.hypot(...pose.E.map((x,i)=>x-pose.W[i])),b);
      close(Math.hypot(...pose.P.map((x,i)=>x-pose.W[i])),c);
      probes.push({id,lengths,p,d,q:pose.jointAngles,E:pose.E,W:pose.W});
    }
  };
  for (let step=0;step<=48;step++) verify(m.TAU*step/48);
  for (const [lo,hi] of section.intervals) [lo,(lo+hi)/2,hi].forEach(verify);
  section.singletons.forEach(verify);
  for (const beta of section.contacts) assert.ok(m.shell(...lengths,p,m.direction(lambda,beta)).contact);
  return section;
}
for (const c of controls){
  const section=check(c.lengths,c.p,c.lambda_deg*deg,c.id);
  assert.equal(section.status,c.expected_circle,c.id);
  assert.equal(m.radialCoverage(...c.lengths,c.p),c.expected_sphere,c.id);
  close(section.measure/deg,c.expected_feasible_degrees);
  if (c.id==="outer-tangency") {
    assert.equal(section.singletons.length,1);
    close(section.singletons[0],Math.PI/2);
  }
  if(c.id==="equal-links-fold-contact"){
    assert.equal(section.contacts.length,1);
    close(section.contacts[0],Math.PI/2);
    assert.deepEqual(section.singletons,[]);
  }
  if(c.id==="inner-gap"){
    assert.ok(section.intervals[0][0]===0 && section.intervals.at(-1)[1]===m.TAU);
  }
}
const cardinals = [[0,0,1],[1,0,0],[0,0,-1],[-1,0,0],[0,0,1]];
cardinals.forEach((d,i)=>closeD(m.direction(0,i*Math.PI/2),d));
close(m.polar([0,0,-1],.81)[1],.81);
const fold=m.pose(1,1,.3,[.3,0,0],m.direction(0,90*deg));
assert.ok(fold.valid&&fold.singular);
let random=379561;
const rand=()=>((random=(1664525*random+1013904223)>>>0)/2**32);
for(let i=0;i<80;i++){
  const lengths=[.4+rand(),.4+rand(),.5*rand()];
  const p=Array.from({length:3},()=>2*rand()-1);
  const lambda=m.TAU*rand(), change=.64;
  const rot=[Math.cos(change)*p[0]-Math.sin(change)*p[1],Math.sin(change)*p[0]+Math.cos(change)*p[1],p[2]];
  const section=check(lengths,p,lambda,"property-"+i);
  const opposite=m.circleCoverage(...lengths,p,lambda+Math.PI);
  close(section.measure,opposite.measure);
  for(const mult of [.01,100]) {
    close(m.circleCoverage(...lengths.map(x=>mult*x),p.map(x=>mult*x),lambda).measure,section.measure);
  }
  close(m.circleCoverage(...lengths,rot,lambda+change).measure,section.measure);
  const beta=rand()*m.TAU;
  assert.equal(m.contains(section,beta),m.contains(opposite,m.TAU-beta));
  const rho=Math.hypot(...p);
  assert.equal(m.atlas(...lengths,rho).full,m.radialCoverage(...lengths,p)==="full");
  const [a,b,c]=lengths;
  for(let j=0;j<30;j++){
    const r=(a+b+c)*j/29;
    const inIntervals=m.radialIntervals(...lengths).some(([lo,hi])=>r>=lo-1e-14&&r<=hi+1e-14);
    assert.equal(inIntervals,m.atlas(...lengths,r).full);
  }
}
const expected=m.radialIntervals(1,.8,.3);
closeD(expected[0],[0,.1]);closeD(expected[1],[.5,1.5]);
if (process.argv[2]) fs.writeFileSync(path.resolve(process.argv[2]),JSON.stringify(probes));
console.log("Validated "+controls.length+" supplied controls, 80 property cases and "+probes.length+" feasible 5R poses.");
