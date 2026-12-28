"use strict";

const assert = require("node:assert/strict");
const math = require("./pointing_math.js");
const {resolve} = require("./v2_pose.js");

const near = (actual,expected,tolerance=1e-10) =>
  assert.ok(Math.abs(actual-expected)<=tolerance,`${actual} != ${expected}`);
const norm = v => Math.hypot(...v);
const dot = (a,b) => a.reduce((sum,value,index) => sum+value*b[index],0);
const unit = v => v.map(value => value/norm(v));
const nearVector = (actual,expected,tolerance=1e-10) =>
  actual.forEach((value,index) => near(value,expected[index],tolerance));
const fixture = (...values) => Object.freeze(values);

function checkProjection(links,target,direction,kind) {
  const request = math.pose(...links,target,direction);
  const result = resolve(...links,target,direction,request);
  assert.equal(result.kind,kind);
  if (kind==="requested") {
    assert.equal(result.pose,request);
    assert.equal(result.target,target);
    assert.equal(result.direction,direction);
  } else if (kind==="heading") {
    assert.equal(result.target,target);
  }
  assert.ok(result.pose.valid);
  nearVector(result.pose.P,result.target);
  nearVector(result.pose.d,result.direction);
  near(norm(result.direction),1);

  const [a,b,c] = links;
  const rho = norm(result.target);
  if (!rho || !c) return result;
  // Independent shell cosine bounds verify distance on the request meridian.
  const ray = unit(result.target);
  const cosine = dot(direction,ray);
  const clamp = x => Math.abs(x)>=1-32*Number.EPSILON
    ? Math.sign(x) : Math.max(-1,Math.min(1,x));
  const denominator = 2*c*rho;
  const lower = clamp((rho**2+c**2-(a+b)**2)/denominator);
  const upper = clamp((rho**2+c**2-(a-b)**2)/denominator);
  const best = Math.max(lower,Math.min(upper,clamp(cosine)));
  if (result.closestCertified!==false && result.targetClosestCertified!==false) {
    near(dot(result.direction,ray),best,2e-9);
    const approach = Math.sqrt(Math.max(0,(1-cosine**2)*(1-best**2)));
    near(dot(result.direction,direction),best*cosine+approach,3e-8);
  } else {
    assert.equal(result.pose.decision,"yes");
  }
  return result;
}

const arm = fixture(1,.8,.3);
checkProjection(arm,fixture(1,0,0),fixture(0,1,0),"requested");
checkProjection(arm,fixture(.3,0,0),fixture(1,0,0),"heading");
checkProjection(arm,fixture(.18,.24,0),fixture(.6,.8,0),"heading");
checkProjection(arm,fixture(1.9,0,0),fixture(-1,0,0),"heading");
checkProjection(arm,fixture(2.1,0,0),fixture(0,1,0),"heading");
checkProjection(fixture(1,1,.3),fixture(0,0,0),fixture(0,0,-1),"requested");
checkProjection(fixture(1.5,.75,.75),fixture(0,0,0),fixture(0,0,1),"requested");

const far = checkProjection(arm,fixture(3,4,0),fixture(0,0,1),"target");
nearVector(far.target,[1.26,1.68,0]);
assert.equal(far.targetClosestCertified,false);
// The rounded Cartesian endpoint itself does not prove the shell equality.
// The resolver records a tiny inward reference and verifies its nearby heading.
nearVector(far.direction,[.6,.8,0],1e-6);
const cavity = fixture(1.6,.6,.2);
const inner = checkProjection(cavity,fixture(0,0,0),fixture(0,1,0),"target");
nearVector(inner.target,[.8,0,0]);
nearVector(inner.direction,[-1,0,0]);
const zeroTerminal = checkProjection(fixture(1,.8,0),fixture(0,0,0),fixture(0,1,0),"target");
nearVector(zeroTerminal.target,[.2,0,0]);
nearVector(zeroTerminal.direction,[0,1,0]);

const invalid = {valid:false};
assert.equal(resolve(...arm,[1,0,0],[0,0,0],invalid).kind,"unavailable");
assert.equal(resolve(...arm,[Infinity,0,0],[1,0,0],invalid).pose,invalid);
assert.equal(resolve(1,0,.3,[1,0,0],[1,0,0],invalid).kind,"unavailable");

let state = 7919;
function random() {
  state = (1664525*state+1013904223) >>> 0;
  return state/2**32;
}
const randomDirection = () => unit(Array.from({length:3},() => random()-.5));
for (let i=0; i<1000; i++) {
  const lengths = Array.from({length:3},() => .1+2*random());
  const [[lo,hi]] = math.workspaceIntervals(...lengths).reachable;
  const radius = 1.5*hi*random();
  const target = randomDirection().map(x => radius*x);
  const direction = randomDirection();
  const request = math.pose(...lengths,target,direction);
  const kind = request.valid ? "requested" : radius<lo || radius>hi ? "target" : "heading";
  const result = checkProjection(lengths,target,direction,kind);
  if (kind==="target") near(norm(result.target),radius<lo?lo:hi);
}

console.log("V2 pose references verified for exact, heading, target and unavailable cases.");
