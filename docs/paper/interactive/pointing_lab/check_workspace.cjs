/* Frozen cases and an independent shell check for the production atlas. */
"use strict";
const assert = require("node:assert/strict");
const {atlas, atlasMembership, radialCoverage, radialIntervals, workspaceIntervals} =
  require("./pointing_math.js");
const {cases} = require("./workspace_cases.json");

const close = (a,b) => Math.abs(a-b) <= 1e-12*Math.max(1,Math.abs(a),Math.abs(b));
const compare = (actual,expected) => {
  assert.equal(actual.length,expected.length);
  actual.forEach((pair,i) => pair.forEach((r,j) => assert(close(r,expected[i][j]))));
};
const volume = bands => bands.reduce((sum,[lo,hi]) => sum+4*Math.PI/3*(hi**3-lo**3),0);
for (const entry of cases) {
  const {reachable,full} = workspaceIntervals(...entry.lengths_decimal);
  assert.deepEqual(reachable,entry.reachable_intervals);
  assert.deepEqual(full,entry.full_pointing_intervals);
  assert(close(volume(reachable),entry.reachable_volume));
  assert(close(volume(full),entry.full_pointing_volume));
  assert(close(volume(full)/volume(reachable),entry.full_pointing_fraction));
  const arm = entry.lengths_decimal.map(Number);
  compare(full,radialIntervals(...arm));
  const radii = new Set([0, .1, .2, .4, .5, .75, 1, 1.5, 2, 3, 3.1,
    ...reachable.flat(),...full.flat()]);
  for (const radius of radii) {
    const query = atlas(...arm,radius);
    const independent = radialCoverage(...arm,[radius,0,0]);
    assert.equal(query.full,independent === "full");
    assert.equal(query.assembly,independent !== "none");
    assert.equal(atlasMembership(...arm,radius),query.full ? 3 : query.assembly ? 1 : 0);
  }
}

assert.deepEqual(workspaceIntervals(1,.8,.3).full,[[0,.1],[.5,1.5]]);
assert.deepEqual(workspaceIntervals(1,1,.3).full,[[0,1.7]]);
assert.deepEqual(workspaceIntervals(1,1,0).full,[[0,2]]);
assert.deepEqual(workspaceIntervals("1.5e-9","7.5e-10","7.5e-10").full,[[0,0],[1.5e-9,1.5e-9]]);
assert.deepEqual(workspaceIntervals("1.5e9","7.5e8","7.5e8").full,[[0,0],[1.5e9,1.5e9]]);
assert.deepEqual(workspaceIntervals("1.000000000001","1","0.3").full,
  [[0,.299999999999],[.300000000001,1.700000000001]]);
assert.equal(atlas(1,3,2,2.5).grashof,"strict");
assert.equal(atlas(2,3,1,2.5).grashof,"strict");
assert.equal(atlas(1,3,2,2.5).full,false);
assert.equal(atlas(2,3,1,2.5).full,true);
assert.equal(atlas(1.5,.75,.75,0).origin,true);
assert.equal(atlas(1.5,.75,.75,0).assemblyBoundary,true);
assert.equal(atlas(1,1,.3,.3).taskEquality,true);
assert.equal(atlas(1,1,.3,3).full,false);
assert.equal(atlas(1,.8,.3,-1).assembly,false);
assert.throws(() => workspaceIntervals(0,1,1),RangeError);
console.log("Passed ten frozen cases, exact volumes, shell agreement, role/scale/equality and thin-gap checks.");
