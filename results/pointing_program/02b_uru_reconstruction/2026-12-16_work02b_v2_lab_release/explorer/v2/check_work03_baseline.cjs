#!/usr/bin/env node
"use strict";

/* Preserve the reviewed Work 03 discriminator without changing the Lab. */
const assert = require("node:assert/strict");

require("./families_source.js");
globalThis.PointingMath = require("./pointing_math.js");
const {PointingFamiliesB} = require("./families_bd.js");
const atlas = require("./families_atlas.js");

const model = atlas.build(
  {family:"B", lengths:[5,7,5], p:[1,0,0]},
  PointingFamiliesB,
  {mode:"armline"},
);
const near = PointingFamiliesB.classify([5,7,5], [7,0,1e-12]);
const result = {
  reviewed_behavior:"sampled_family_b_armline",
  query:{lengths:[5,7,5], target:[1,0,0], inclination_rad:0},
  direct_kind:model.classification.kind,
  sampled_path_piece_count:model.trajectory.pieces.length,
  sampled_full_piece_count:model.trajectory.pieces.filter(piece => piece.kind === "FULL").length,
  emitted_contact_count:model.trajectory.contacts.length,
  near_contact_query:{target:[7,0,1e-12], kind:near.kind, margin:near.margin},
  claim_boundary:"This records the old sampled renderer and tolerant comparator; it is not a certificate.",
};

assert.equal(result.direct_kind, "FULL");
assert.equal(result.sampled_path_piece_count, 144);
assert.equal(result.sampled_full_piece_count, 0);
assert.equal(result.emitted_contact_count, 0);
assert.equal(result.near_contact_query.kind, "FULL");
process.stdout.write(`${JSON.stringify(result, null, 2)}\n`);
