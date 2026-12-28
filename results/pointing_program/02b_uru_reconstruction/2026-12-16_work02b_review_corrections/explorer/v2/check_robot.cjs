'use strict';

const assert = require('node:assert/strict');
const fs = require('node:fs');
const math = require('./pointing_math.js');
const robot = require('./articulated_robot.js');
const { cases } = require('./workspace_cases.json');

const tolerance = 2e-12;
const records = [];
const add = (a, b) => a.map((v, i) => v + b[i]);
const sub = (a, b) => a.map((v, i) => v - b[i]);
const mul = (a, s) => a.map(v => s * v);
const dot = (a, b) => a.reduce((s, v, i) => s + v * b[i], 0);
const cross = (a, b) => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]];
const norm = v => Math.hypot(...v);
const close = (actual, expected, context) => assert.ok(Math.abs(actual - expected) <= tolerance, `${context}: ${actual} vs ${expected}`);
const closeVec = (actual, expected, context) => close(norm(sub(actual, expected)), 0, context);

function checkPose(id, lengths, q, expected = math.sourceFK(...lengths, q)) {
  const [a, b, c] = lengths;
  const model = robot.geometry(lengths, q);
  const { E, W, P, d, joints, bearings, faces } = model;
  closeVec(P, expected.P, id + ' target');
  closeVec(d, expected.d, id + ' pointing');
  close(norm(E), a, id + ' upper arm length');
  close(norm(sub(W, E)), b, id + ' forearm length');
  close(norm(sub(P, W)), c, id + ' tool offset');
  assert.equal(joints.length, 5);
  assert.equal(bearings.length, 5);
  assert.equal(new Set(faces.map(face => face.owner)).size, 6, id + ' five moving solids plus ground');
  for (const face of faces) close(norm(face.normal), 1, id + ' face normal');
  for (const [i, j] of [[0, 1], [3, 4]]) {
    closeVec(joints[i].anchor, joints[j].anchor, id + ' universal joint intersection');
    close(dot(joints[i].axis, joints[j].axis), 0, id + ' universal joint orthogonality');
  }
  joints.forEach(({ anchor, axis }, i) => {
    close(norm(axis), 1, id + ' unit axis');
    for (const center of bearings[i].centers) {
      close(norm(cross(sub(center, anchor), axis)), 0, id + ' cap axis incidence');
      assert.ok(norm(sub(center, anchor)) > tolerance, id + ' separate axial bearing placement');
    }
  });
  const alternate = robot.geometry(lengths, q, { housingScale: .65 });
  assert.notDeepEqual(alternate.faces, faces, id + ' alternate display thickness');
  assert.deepEqual(alternate.joints, joints, id + ' invariant joint frames on styling');
  assert.deepEqual([alternate.P, alternate.d, alternate.E, alternate.W], [P, d, E, W]);
  records.push({ id, lengths, q, E, W, p: P, d, joints, bearings });
  return model;
}

for (const fixture of cases) {
  const lengths = fixture.lengths_decimal.map(Number);
  const q = [.35, -.42, .55, .28, -.33];
  const model = checkPose(`${fixture.id}-regular`, lengths, q);
  const pose = math.pose(...lengths, model.P, model.d);
  assert.ok(pose.valid, fixture.id + ' constructive pose');
  checkPose(`${fixture.id}-IK`, lengths, pose.jointAngles, model);
}

const controls = [
  { id: 'folded-equal', lengths: [1, 1, .3], p: [.3, 0, 0], d: [1, 0, 0] },
  { id: 'extended', lengths: [1, .8, .3], p: [2.1, 0, 0], d: [1, 0, 0] },
  { id: 'wrist-pole-plus', lengths: [1, .8, .3], q: [.28, .47, 1.01, .67, -Math.PI / 2] },
  { id: 'wrist-pole-minus', lengths: [1, .8, .3], q: [.28, .47, 1.01, .67, Math.PI / 2] },
  { id: 'zero-terminal', lengths: [1, .8, 0], p: [.7, 0, 0], d: [0, 1, 0] },
];
for (const { id, lengths, p, d, q } of controls) {
  const expected = q ? math.sourceFK(...lengths, q) : { P: p, d };
  const pose = math.pose(...lengths, expected.P, expected.d);
  assert.ok(pose.valid, id);
  if (id !== 'zero-terminal') assert.ok(pose.singular, id + ' singularity acknowledged');
  checkPose(id, lengths, pose.jointAngles, expected);
}

// Rotate about the actual world axis, then check every vertex on each body.
// This catches using the post-joint frame for its own stator, drawing a fixed
// crossbar in place of a moving yoke, or adding a common-normal displacement.
function rotate(p, anchor, axis, angle) {
  const v = sub(p, anchor);
  const c = Math.cos(angle), s = Math.sin(angle);
  return add(anchor, add(add(mul(v, c), mul(cross(axis, v), s)), mul(axis, dot(axis, v) * (1 - c))));
}
const lengths = cases.at(-1).lengths_decimal.map(Number);
const initialQ = [.35, -.42, .55, .28, -.33];
const initial = checkPose('body-binding-base', lengths, initialQ);
let vertexChecks = 0;
for (let i = 0; i < 5; i++) {
  const angle = .39;
  const q = initialQ.map((x, j) => x + (i === j ? angle : 0));
  const model = checkPose(`only-R${i + 1}`, lengths, q);
  assert.equal(model.faces.length, initial.faces.length);
  const { anchor, axis } = initial.joints[i];
  closeVec(model.joints[i].anchor, anchor, 'axis point invariant under own motion');
  closeVec(model.joints[i].axis, axis, 'axis vector invariant under own motion');
  initial.faces.forEach((face, n) => {
    assert.equal(model.faces[n].owner, face.owner);
    face.vertices.forEach((p, v) => {
      const expected = face.owner < i ? p : rotate(p, anchor, axis, angle);
      closeVec(model.faces[n].vertices[v], expected, `R${i + 1} motion: face ${n}, vertex ${v}, owner ${face.owner}`);
      vertexChecks++;
    });
  });
}

const base = robot.demo(lengths, 0);
const active = [0, 1, 3, 4];
for (let i = 0; i < active.length; i++) {
  const start = robot.demo(lengths, i / 4);
  const sample = robot.demo(lengths, (i + .5) / 4);
  const end = robot.demo(lengths, (i + 1) / 4);
  assert.deepEqual(start.jointAngles, base.jointAngles);
  assert.deepEqual(end.jointAngles, base.jointAngles);
  assert.equal(sample.activeJoint, `R${active[i] + 1}`);
  assert.deepEqual(sample.jointAngles.flatMap((q, j) => q !== base.jointAngles[j] ? [j] : []), [active[i]]);
  assert.ok(norm(sub(sample.P, base.P)) > tolerance, 'FK demo target follows the moving tool');
  checkPose(`motion-demo-${sample.activeJoint}`, lengths, sample.jointAngles, sample);
}
const impossible = math.pose(1, .8, .3, [4, 0, 0], [1, 0, 0]);
assert.equal(robot.draw(null, null, null, [1, .8, .3], impossible), null);
if (process.argv[2]) fs.writeFileSync(process.argv[2], JSON.stringify(records));
console.log(`${records.length} robot poses and ${vertexChecks} rigid-body vertex comparisons passed at ${tolerance}.`);
