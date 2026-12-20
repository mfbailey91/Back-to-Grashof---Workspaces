"use strict";

const assert = require("node:assert/strict");
const E = require("./uru_evidence");
const M = require("./uru_model");
const P = require("./uru_position");

const W = [1, 1, .25], Z = [0, 0, 1], X = [1, 0, 0];
const pitch = (lo, hi) => [null, null, null, null, [lo, hi]];
const at = (target, limits, options = {}) => E.assess({
  lengths: W, target, direction: Z, limits, target_provenance: "authored-decimal",
  ...options,
});

for (const pair of [[0, 90], [-1, 90], [0, 100], [-90, 0], [359, 450], [270, 360]]) {
  const limits = pitch(...pair), model = M.fields(W, limits);
  const rule = E.theorem(W, limits), shell = P.radialShell(W, limits);
  assert(rule?.restoreIdeal, "half-pitch containment " + pair);
  const ideal = M.fields(W, M.profiles.free);
  const spacing = ideal.scale * 1.06 / (.46 * 158);
  let recovered = 0;
  for (let row = 0; row < 158; row++) for (let col = 0; col < 158; col++) {
    const target = [(col + .5 - 79) * spacing, (79 - row - .5) * spacing, 0];
    if (ideal.classify(target) !== "FULL") continue;
    const result = E.assess({lengths: W, target, direction: Z, limits,
      target_provenance: "derived-section"}, {section: true, model, rule, shell});
    assert.equal(result.classification, "FULL");
    recovered++;
  }
  assert.equal(recovered, 8920);
  const point = at([0, 0, 1.75], limits, {direction: X});
  assert.equal(point.requested_direction.status, "YES");
  const angle = point.requested_direction.q[4] * 180 / Math.PI;
  assert(angle >= pair[0] - 1e-12 && angle <= pair[1] + 1e-12);
}
assert.equal(E.theorem(W, pitch(0, 89.999))?.restoreIdeal, undefined);
assert.equal(E.theorem(W, pitch(0, 89.999))?.pitch.kind, "w-interior");
assert.equal(E.theorem(W, [[-179,179], ...pitch(0,90).slice(1)]), null);
assert.equal(E.theorem(W, [[-180,179.99999999999997], ...pitch(0,90).slice(1)]), null);
assert(E.theorem(W, [[-180,180], ...pitch(0,90).slice(1)]).restoreIdeal);

const r = 1.74, p = [r, 0, 0], limits = pitch(-59, 59);
const request = {lengths: W, target: p, direction: Z, limits,
  target_provenance: "authored-decimal", direction_provenance: "authored-cardinal"};
assert.equal(E.assess(request).classification, "PARTIAL");
assert.equal(E.assess(request, {coverageMode: "heading-only"}).classification, "UNKNOWN");
const model59=M.fields(W,limits);
for(const count of [54,126,254])assert.equal(M.masks(model59,count)(...p),3);
const missing = E.searchMissing(request, {spiralCount: 0});
assert.equal(missing.decision, "NO");
assert.equal(missing.method, "transverse");
assert.equal(missing.check.kind, "REGULAR_BRANCHES");
assert.equal(missing.check.branches.length, 8);
assert(missing.check.minimum_violation_deg > 0);
const replay = E.assess({...request, direction: missing.direction,
  direction_provenance: "derived-control"}, {coverageMode: "heading-only"});
assert.equal(replay.direction.decision, "NO");
assert.equal(replay.classification, "PARTIAL");
const onAxis = E.searchMissing({...request, target: [0,0,1.75], limits: pitch(-55,55)},
  {spiralCount: 0});
assert.equal(onAxis.decision, "NO");
assert.equal(onAxis.method, "transverse");
assert(Math.abs(onAxis.check.minimum_violation_deg - 5) < 1e-8);

const event = Math.acos((Math.sqrt(129)-1)/16)*180/Math.PI;
assert.equal(E.theorem(W,pitch(-event+1e-8,event-1e-8)).full.length,0);
assert.equal(E.theorem(W,pitch(-event-1e-8,event+1e-8)).full.length,1);
const fold = Math.acos(.25)*180/Math.PI, origin = Math.acos(.125)*180/Math.PI;
for (const [angle,target] of [[fold,[.25,0,0]],[origin,[0,0,0]]]) {
  assert.notEqual(at(target, pitch(-angle+1e-8,angle-1e-8)).classification, "FULL");
  assert.equal(at(target, pitch(-angle-1e-8,angle+1e-8)).classification, "FULL");
}
assert.equal(at([1.25,0,0],pitch(-60,60)).classification,"FULL");
assert.equal(at([1.75,0,0],pitch(-60,60)).classification,"FULL");
assert.notEqual(at([1.7500000000000002,0,0],pitch(-60,60)).classification,"FULL");
assert.equal(at([.15,.20,0],pitch(-80,80)).classification,"FULL");
assert.notEqual(at([.15,.20,0],pitch(-80,80),{target_provenance:"derived-section"}).classification,"FULL");
assert.equal(at([0,0,0],pitch(-85,85),{target_provenance:"derived-section"}).classification,"FULL");
assert.equal(E.searchMissing({...request,limits:pitch(-60,60)}, {spiralCount:8}).decision,"UNKNOWN");
assert.equal(E.theorem([1,1,.3],pitch(-59,59)),null);

// Separately exercise the proposed larger equal-link ratio without enlarging
// production scope. Every tested radial pass must satisfy the two-elbow
// inequality at independent meridian headings, including the folded radius.
// The numerical sweep challenges the derivation rather than authorizing it.
let extensionChecks=0;
const radialLimit=(a,c,angle,r)=>{
  const R=2*a,T=R*Math.cos(angle),upper=Math.min(R-c,Math.hypot(c,R*Math.sin(angle)));
  return (T<=c&&r<=c-T)||(T<=2*c&&r===c)||(r>=c+T&&r<=upper);
};
function planarExits(a,c,r,theta) {
  const X=r-c*Math.cos(theta),Y=-c*Math.sin(theta),s=Math.hypot(X,Y);
  if(s===0)return 0;
  if(s>2*a+1e-12*a)return Infinity;
  const t=(r*Math.cos(theta)-c)/s;
  const h=Math.abs(r*Math.sin(theta)/s);
  const cosDelta=Math.min(1,s/(2*a)),sinDelta=Math.sqrt(1-cosDelta*cosDelta);
  return Math.abs(Math.abs(t)*sinDelta-h*cosDelta);
}
for(const a of [1,1e-3,80])for(const ratio of [.01,.2,.3,.5])for(const degrees of [50,59,60,65,75,80,85,89]){
  const c=a*ratio,angle=degrees*Math.PI/180, T=2*a*Math.cos(angle);
  const upper=Math.min(2*a-c,Math.hypot(c,2*a*Math.sin(angle)));
  const radii=[0,c,Math.max(0,(c-T)*.5),c+T,(c+T+upper)/2,upper];
  for(const r of radii){
    if(!radialLimit(a,c,angle,r))continue;
    for(let i=0;i<361;i++){
      const theta=i*Math.PI/180;
      assert(planarExits(a,c,r,theta)<=Math.sin(angle)+2e-12,
        "adverse equal-link meridian: "+[a,c,degrees,r,i]);
      extensionChecks++;
    }
  }
}
assert(extensionChecks>20000);
console.log("PASS 02D.1 shifted half-pitch, guarded symmetric pitch events and checked missing headings");
