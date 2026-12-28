"use strict";

const assert = require("node:assert/strict");
const controls = require("./uru_02b_controls.json");
const Position = require("./uru_position.js");
const Model = require("./uru_model.js");
const Inverse = require("./uru_inverse.js");

const locked = controls.locked_wrist_shell;
for (const count of [6, 54, 126, 254]) {
  const shell = Position.radialShell(locked.lengths, locked.limits);
  assert.equal(shell.status, "EXACT");
  assert.deepEqual(shell.intervals, [locked.radii]);
  assert(Math.abs(shell.volume - locked.volume) < 2e-12);
  const result = Position.decide(locked.lengths, locked.witness_position, locked.limits, {directionCount: count});
  assert.equal(result.decision, "YES");
  assert.equal(result.direction_count_used, 0);
}
assert.equal(
  Position.decide(locked.lengths, [0.24999999999999997, 0, 0], locked.limits).decision,
  "NO",
);
assert.equal(
  Position.decide(locked.lengths, [2.2500000000000004, 0, 0], locked.limits).decision,
  "NO",
);
assert.equal(
  Position.decide(locked.lengths, [2.2500000000000004, 0, 0], Model.profiles.free).decision,
  "NO",
);
for (const n of [32, 52, 76, 100]) {
  const bundle = Model.build(locked.lengths, locked.limits, n, 54);
  assert.equal(bundle.meta.position_status, "EXACT");
  assert.equal(bundle.meta.directions, 0);
  assert(Math.abs(bundle.reachable.volume - locked.volume) / locked.volume < 0.007);
}

for (const item of controls.boundary_requests) {
  const result = Inverse.solve(
    item.lengths,
    item.position,
    item.direction,
    controls.profiles[item.profile],
    {inputProvenance: "authored-decimal"},
  );
  assert.equal(result.status, item.expected, item.id);
}

const thin = controls.thin_shell;
const volumes = [];
for (const n of thin.resolutions) {
  const bundle = Model.build(thin.lengths, thin.limits, n, 54);
  assert(bundle.meta.position_solver !== "direction-sampling");
  assert(bundle.reachable.volume + 1e-12 >= bundle.full_pointing.volume);
  volumes.push(bundle.full_pointing.volume);
}
assert(Math.abs(volumes.at(-1) - thin.reference_volume) / thin.reference_volume < 0.01);

const derivedCardinal = Inverse.solve(
  [1, 1, 0],
  [2 * Math.cos(Math.PI / 2), 2, 0],
  [1, 0, 0],
  Model.profiles.free,
  {inputProvenance: "derived-cardinal"},
);
assert.equal(derivedCardinal.status, "YES");
assert.equal(
  Inverse.solve([1, 1, 0], [1e-16, 2, 0], [1, 0, 0], Model.profiles.free,
    {inputProvenance: "authored-decimal"}).status,
  "NO",
);

const proof = Position.fiveStopFullExclusion(
  controls.case03_exclusion.lengths,
  controls.profiles.five,
  controls.case03_exclusion.position,
);
assert.equal(proof.full_pointing, "NO");
assert.deepEqual(proof.missing_direction, controls.case03_exclusion.direction);
const provedBundle = Model.build(
  controls.case03_exclusion.lengths,
  controls.profiles.five,
  20,
  18,
);
assert.equal(provedBundle.meta.full_status, "PROVED_EMPTY");
assert.equal(provedBundle.full_pointing.faces.length, 0);
for (let joint = 0; joint < 5; joint++) {
  const changed = controls.profiles.five.map(pair => pair && pair.slice());
  changed[joint][1] += 1;
  assert.equal(Position.fiveStopApplicable(controls.case03_exclusion.lengths, changed), false);
  assert.equal(
    Position.fiveStopFullExclusion(
      controls.case03_exclusion.lengths,
      changed,
      controls.case03_exclusion.position,
    ).full_pointing,
    "UNKNOWN",
  );
}

const singularControls = [
  {lengths: [1, 1, 1], point: [1, 0, 0],
    limits: [null, null, null, [180, 180], [0, 0]]},
  {lengths: [1, 1, .25], point: [0, 0, 2.25],
    limits: [[30, 40], null, null, [0, 0], [0, 0]]},
  {lengths: [1, 1, 1], point: [0, 1, 0],
    limits: [null, [30, 40], [180, 180], [90, 90], [0, 0]]},
];
for (const control of singularControls)
  assert.equal(Position.decide(control.lengths, control.point, control.limits).decision, "YES");

// An incomplete fixed-wrist search must not overwrite an independent exact
// analytical exclusion.  This is the narrow-profile +y Lab discriminator.
const narrow = Model.fields(locked.lengths, controls.profiles.worked);
const narrowPosition = Position.decide(
  locked.lengths,
  [0, 1, 0],
  controls.profiles.worked,
);
assert.equal(narrow.classify([0, 1, 0]), "NONE");
assert.equal(narrowPosition.decision, "UNKNOWN");
assert.equal(
  Model.combineTargetEvidence("NONE", narrowPosition, null),
  "NONE",
);
assert.deepEqual(
  Model.targetEvidence("NONE", narrowPosition, null).position,
  {
    decision: "NO",
    basis: "analytical_position_exclusion",
    direct_decision: "UNKNOWN",
    direct_reason: narrowPosition.reason,
  },
);

console.log("PASS Work 02B shared position, boundary, proof and thin-shell controls.");
