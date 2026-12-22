"use strict";

const assert = require("node:assert/strict");
const Robot = require("./families_robot.js");
const Workspace = require("./workspace_atlas/mesh_view.js");
const S = globalThis.PointingFamiliesSource;
require("./families_evidence.js");
const evidence = globalThis.PointingFamiliesEvidence;

const tolerance = 4e-12;
const same = (a, b) => assert(S.norm(S.sub(a, b)) < tolerance, `${a} ≠ ${b}`);
const requestedSlots = { B: [[0], [1, 2], [3, 4]], C: [[0, 1], [2, 3], [4]],
  D: [[0, 1, 2], [3], [4]] };
const e = [0, 0, 0];

function recordCanvas() {
  const calls = [];
  const labels = [];
  const drawing = new Proxy({
    measureText: text => ({ width: text.length * 6 }),
    fillText: text => labels.push(text)
  }, {
    get(object, key) {
      if (key in object) return object[key];
      return (...args) => {
        for (const val of args) if (typeof val === "number") assert(Number.isFinite(val), String(key));
        calls.push([key, ...args]);
      };
    }
  });
  return { width: 405, height: 300, dataset: {}, getContext: () => drawing, calls, labels };
}

for (const family of ["B", "C", "D"]) {
  assert.deepEqual(Robot.groups(family).map(g => g.indices), requestedSlots[family]);
  const { lengths, target: p, lambda, samples } = evidence[family][0];
  const trace = { ...samples[5], lambda };
  const pose = { ...S.fk(family, lengths, trace.q), q: trace.q, kind: "leaf" };
  const q = { family, lengths, lambda, p, d: pose.direction };
  const chart = Robot.closure(q, pose, trace);
  assert(chart.saved && chart.onPlane, family);
  same(chart.parentAxes[2], pose.direction);
  assert(Math.abs(S.dot(chart.sliceAxes[0], chart.sliceAxes[1])) < tolerance);
  assert.equal(Robot.closure({ ...q, p: S.add(p, [.1, 0, 0]) }, pose, trace), null);
  assert.equal(Robot.closure({ ...q, lambda: lambda + .5 }, pose, trace).saved, false);

  const models = [1, .8].map(housingScale => Robot.geometry(family, lengths, pose, { housingScale }));
  for (const model of models) {
    assert(model.faces.length > 100);
    assert.equal(model.bearings.length, 5);
    for (const face of model.faces) {
      assert(face.vertices.flat().every(Number.isFinite));
      assert(Math.abs(S.norm(face.normal) - 1) < tolerance);
    }
    for (const [i, bearing] of model.bearings.entries()) {
      same(bearing.anchor, pose.axisPoints[i]);
      same(bearing.axis, pose.axes[i]);
      for (const cap of bearing.caps) same(S.cross(S.sub(cap, bearing.anchor), bearing.axis), e);
      // The downstream frame is the rotational product up to this joint.
      const prefix = pose.q.map((angle, j) => j <= i ? angle : 0);
      const expected = S.fk(family, lengths, prefix).rotation;
      for (let col = 0; col < 3; col++) same(bearing.downstream.basis[col], expected.map(row => row[col]));
    }
  }
  assert.notDeepEqual(models[0].bearings[0].caps, models[1].bearings[0].caps);
  const camera = { yaw: -.6, pitch: .4 };
  const robot = recordCanvas();
  const axes = recordCanvas();
  let drawnBehind = false;
  Robot.draw(robot, q, camera, pose, {
    stage: "robot",
    background(g, project, toward) {
      assert(project(e).every(Number.isFinite));
      assert(Math.abs(S.norm(toward) - 1) < tolerance);
      g.fillRect(0, 0, 1, 1);
      drawnBehind = true;
    }
  });
  assert(drawnBehind);
  const gallery = recordCanvas();
  // CSS scaling must preserve matching output buffers in the two gallery columns.
  gallery.clientWidth = 191;
  gallery.clientHeight = 177;
  const pick = { ...camera, zoom: 1.25 }, physicalExtent = 3.4;
  const common = Workspace.projection(gallery.width, gallery.height,
    { azimuth: pick.yaw, elevation: pick.pitch, zoom: pick.zoom }, physicalExtent);
  Robot.draw(gallery, q, pick, pose, {
    stage: "robot", physicalExtent,
    background(_g, project, toward, yaw) {
      for (const pt of [e, ...pose.centers]) {
        same(project(pt).slice(0, 2), common.project(pt));
      }
      same(toward, common.toward);
      assert.equal(yaw, pick.yaw);
    }
  });
  assert.equal(gallery.width, 405);
  assert.equal(gallery.height, 300);
  Robot.draw(axes, q, camera, pose, { stage: "robot", showAxes: true });
  assert(axes.calls.length > robot.calls.length, family + " show axes");
  for (const stage of ["axes", "groups", "closure", "slice"]) {
    const card = recordCanvas();
    Robot.draw(card, q, camera, pose, { stage, trace, compact: true });
    const expected = { axes: "unavailable", groups: "unavailable", closure: "parent", slice: "saved-child" };
    assert.equal(card.dataset.closure, expected[stage], family + " " + stage);
    assert(card.calls.length > 20);
  }
  const offCard = recordCanvas();
  Robot.draw(offCard, { ...q, lambda: lambda + .9 }, camera, pose, { stage: "slice", trace });
  assert.equal(offCard.dataset.closure, "off-section", family);
  assert(!offCard.labels.includes("Uᵥ"));
  const noPose = recordCanvas();
  Robot.draw(noPose, q, camera, null, { stage: "slice", trace });
  assert.equal(noPose.dataset.closure, "unavailable");
  assert(noPose.labels.some(label => label.includes("No verified pose")));

  const base = Robot.demo(family, lengths, 0);
  for (let i = 0; i < 5; i++) {
    const test = Robot.demo(family, lengths, (i + .5) / 5);
    assert.equal(test.activeJoint, "R" + (i + 1));
    assert.deepEqual(test.q.map((x, j) => x !== base.q[j]), test.q.map((_, j) => i === j));
    same(test.position, S.fk(family, lengths, test.q).position);
  }
}
console.log("B–D articulated frames, workspace overlay callback, housing and axis controls, four closure stages, and all five FK animation phases verified.");
