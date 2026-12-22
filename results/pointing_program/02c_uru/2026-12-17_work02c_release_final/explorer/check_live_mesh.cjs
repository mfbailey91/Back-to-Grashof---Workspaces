"use strict";
const assert = require("node:assert/strict");
global.PointingMath = require("./pointing_math.js");
const {build,exact,obj} = require("./live_workspace_mesh.js");
const {cases} = require("./workspace_cases.json");

function volume({position,indices}, verifyWinding) {
  let volume = 0;
  const edges = new Map();
  for (let k=0;k<indices.length;k+=3) {
    const r = indices[k], s = indices[k+1], t = indices[k+2];
    assert.equal(new Set([r,s,t]).size,3);
    const [a,b,c] = [r,s,t].map(i => position.slice(i*3,i*3+3));
    volume += a[0]*(b[1]*c[2]-b[2]*c[1])+a[1]*(b[2]*c[0]-b[0]*c[2])+a[2]*(b[0]*c[1]-b[1]*c[0]);
    for (const [i,j] of [[r,s],[s,t],[t,r]]) {
      const key = Math.min(i,j)+"/"+Math.max(i,j);
      const uses = edges.get(key) || [0,0];
      uses[i<j?0:1]++;
      edges.set(key,uses);
    }
  }
  for (const pair of edges.values()) {
    assert.equal(pair[0]+pair[1],2,"Closed solid triangle boundary");
    if (verifyWinding) assert.deepEqual(pair,[1,1],"Opposing shared edge orientation");
  }
  return volume/6;
}

for (const entry of cases) {
  const lengths = entry.lengths_decimal.map(Number);
  const sampled = build(lengths);
  assert(sampled.spacing>0);
  const reachable = volume(sampled.reachable,true);
  const full = volume(sampled.full_pointing,true);
  assert(reachable>0 && full>=0 && full<=reachable);
  const intervals = PointingMath.workspaceIntervals(...entry.lengths_decimal);
  assert(Math.abs(volume(exact(intervals.reachable),true)/entry.reachable_volume-1)<.01);
  if (entry.full_pointing_volume) {
    assert(full>0);
    assert(Math.abs(volume(exact(intervals.full),true)/entry.full_pointing_volume-1)<.01);
  } else {
    assert.equal(full,0);
    assert.equal(sampled.full_pointing.indices.length,0);
  }
}
const degenerate = obj({full_pointing:exact([[0,0],[1.5,1.5]])},"isolated sphere and origin");
assert.match(degenerate,/^p 1$/m);
assert.match(degenerate,/^f /m);
assert.equal(obj({full_pointing:exact([])},"empty").includes("\nf "),false);
console.log("Passed ten live mesh fixtures, closed edges, winding, boundaries and singleton OBJ checks.");
