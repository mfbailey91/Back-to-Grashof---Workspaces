"use strict";

const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const Atlas = require("./planar_adapter.js");
const fixtures = JSON.parse(fs.readFileSync(process.argv[2]
  || path.join(__dirname, "fixtures/stage2_controls.json"), "utf8"));
const { PI, TAU } = Atlas;

function close(actual, expected, label, tol = 2e-11) {
  if (Array.isArray(expected)) {
    assert.equal(actual.length, expected.length, label);
    expected.forEach((value, i) => close(actual[i], value, label, tol));
  } else {
    assert.ok(Math.abs(actual - expected) <= tol, label + ": " + actual + " != " + expected);
  }
}

let headings = 0;
let arcSamples = 0;
for (const record of fixtures.cases) {
  const { id, point: p } = record;
  const lengths = [p.l1, p.l2, p.l3];
  const state = Atlas.view(lengths, p.r, 0.58);
  const point = state.point;
  close(point.x, p.normalized, id + " normalized");
  close(point.uvw, p.contrasts, id + " canonical contrasts");
  close(Atlas.fromContrasts(point.uvw), point.x, id + " inverse contrasts");
  close(point.abc, [p.normalized[0] - p.normalized[1], p.normalized[2] - p.normalized[3],
    p.normalized[0] + p.normalized[1] - p.normalized[2] - p.normalized[3]], id + " display adapter");
  assert.equal(point.assembly, p.assembly_class, id);
  assert.equal(point.grashof, p.grashof_class, id);
  assert.equal(point.coverage, p.terminal_coverage, id);
  assert.equal(point.degenerateGround, p.degenerate_ground, id);
  assert.equal(point.assemblyBoundary, p.assembly_boundary, id);
  assert.equal(point.innerBoundary, p.inner_wrist_boundary, id);
  assert.equal(point.outerBoundary, p.outer_wrist_boundary, id);
  assert.deepEqual(point.planes, p.contrast_boundary_planes, id);
  assert.equal(point.continuousNonsingularTraversal, p.continuous_nonsingular_traversal, id);
  close(state.radial.reachable, record.reachable, id + " reachable interval");
  close(state.radial.full, record.full, id + " full-heading intervals");

  const domain = state.domain;
  const bounds = record.input_bounds;
  if (bounds === null) {
    assert.equal(domain.arcs.length, 0, id + " empty heading domain");
  } else if (bounds[1] === TAU) {
    close(domain.arcs, [[-PI, PI]], id + " complete heading circle");
  } else {
    const [lower, upper] = bounds;
    const expected = upper === PI ? [[lower - PI, PI - lower]]
      : [[lower - PI, upper - PI], [PI - upper, PI - lower]];
    close(domain.arcs, expected, id + " angle convention", 4e-7);
  }
  for (const { phi, feasible, elbow } of record.headings) {
    const solved = Atlas.pose(lengths, p.r, phi);
    const inDomain = domain.arcs.some(([lo, hi]) => lo - Atlas.TOL <= phi && phi <= hi + Atlas.TOL);
    assert.equal(inDomain, feasible, id + " domain at " + phi);
    assert.equal(Boolean(solved), feasible, id + " solve at " + phi);
    if (elbow) close(solved.joints[1], elbow, id + " elbow branch", 5e-7);
    headings++;
  }
  domain.tracks.forEach(([lo, hi], component) => {
    for (let i = 0; i <= 24; i++) {
      const heading = i === 24 ? hi : lo + (hi - lo) * i / 24;
      const solved = Atlas.currentPose({ ...state, heading, component });
      assert.ok(solved, id + " arc sample at " + heading);
      close(solved.joints[3], [p.r, 0], id + " fixed tool");
      const wrist = solved.joints[2];
      close([(p.r - wrist[0]) / p.l3, -wrist[1] / p.l3],
        [Math.cos(heading), Math.sin(heading)], id + " wrist-to-tool orientation");
      arcSamples++;
    }
  });
}

const partial = Atlas.view([1.2, 1, .6], 1.9, 0);
assert.ok(Atlas.pose(partial.lengths, partial.r, 0));
assert.equal(Atlas.pose(partial.lengths, partial.r, PI), null);
const ceiling = partial.domain.tracks[0][1];
assert.deepEqual(Atlas.advance({ ...partial, heading: ceiling - .01 }, 1, .2),
  { heading: ceiling, direction: -1 });
assert.ok(Atlas.advance({ ...partial, heading: ceiling }, -1, .02).heading < ceiling);

const fold = Atlas.view([2, 2, 1], 1, 0);
assert.equal(fold.domain.cycle, false);
const endPose = Atlas.currentPose({ ...fold, heading: TAU });
const nearEnd = Atlas.currentPose({ ...fold, heading: TAU - 1e-7 });
close(endPose.joints[1], nearEnd.joints[1], "fold limiting elbow at end", 1e-6);
const startPose = Atlas.currentPose({ ...fold, heading: 0 });
const nearStart = Atlas.currentPose({ ...fold, heading: 1e-7 });
close(startPose.joints[1], nearStart.joints[1], "fold limiting elbow at start", 1e-6);
assert.equal(Atlas.advance({ ...fold, heading: TAU - .01 }, 1, .1).direction, -1);

console.log(fixtures.cases.length + " Python oracle states, " + headings
  + " heading probes and " + arcSamples + " sampled feasible poses passed.");
