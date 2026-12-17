#!/usr/bin/env node
/* Usage: node tests/check_uru_02c_ledger.cjs /path/to/review/reference-kit */
"use strict";

const assert = require("node:assert/strict");
const {createHash} = require("node:crypto");
const fs = require("node:fs");
const path = require("node:path");
const readline = require("node:readline");
const lab = path.resolve(__dirname, "../docs/paper/interactive/pointing_lab");
const {profiles:{five}} = require(path.join(lab, "uru_model.js"));
const solver = require(path.join(lab, "uru_position.js"));
const {forward} = require(path.join(lab, "uru_inverse.js"));
const expected = {recovered_yes:"YES", excluded_distance:"NO", excluded_refinement:"NO"};
const radians = Math.PI / 180;
const maxError = 1e-10;
const error = (p, target) => Math.hypot(...p.map((x, i) => x - target[i]));
const counts = () => ({recovered_yes:0, excluded_distance:0, excluded_refinement:0, unknown:0});
function checkTotals(observed, reference) {
  let rows = 0;
  for (const key of Object.keys(observed)) {
    assert.equal(observed[key], reference[key], key);
    rows += observed[key];
  }
  assert.equal(rows, reference.prior_unknown);
}

async function main(kit) {
  assert(kit, "Pass the path to review/reference-kit");
  const reference = fs.readFileSync(path.join(kit, "reach.json"));
  const reach = JSON.parse(reference.toString("utf8"));
  const reachHash = createHash("sha256").update(reference).digest("hex");
  const evidenceHash = createHash("sha256");
  assert.deepEqual(reach.limits, five);
  assert.equal(reach.totals.prior_unknown, 158385);
  const arms = new Map(reach.results.map(arm => [arm.id, {arm, seen:new Set(), counts:counts()}]));
  assert.equal(arms.size, reach.results.length);
  const summary = {
    schema:"uru_02c_production_vs_review_ledger_v1",
    scope:"Five-stop position decisions at the supplied prior-unknown grid nodes only",
    grid:reach.grid, rows:0, reference_counts:counts(), production_counts:{YES:0, NO:0, UNKNOWN:0},
    yes:{checked:0, absolute_tolerance:maxError, max_fk_error:0, max_independent_error:0},
    no:{method:"integer_half_angle_boxes_v1", checked:0, returned_by_decide:0,
      boxes:0, distance_leaves:0, wrist_leaves:0, max_boxes:0, max_depth:0},
    arms:[], disagreements:0, global_certificate_claimed:false,
  };
  const stream = fs.createReadStream(path.join(kit, "evidence.jsonl"));
  stream.on("data", bytes => evidenceHash.update(bytes));
  const input = readline.createInterface({input:stream, crlfDelay:Infinity});
  for await (const line of input) {
    if (!line.trim()) continue;
    const r = JSON.parse(line), key = r.indices.join(","), label = r.id + " [" + key + "]";
    const entry = arms.get(r.id);
    assert(entry && !entry.seen.has(key), "Missing arm or duplicate row " + label);
    entry.seen.add(key);
    const {lengths:l, step} = entry.arm;
    assert.equal(r.indices.length, 3);
    assert.equal(r.p.length, 3);
    r.indices.forEach((index, i) => {
      assert(Number.isInteger(index) && Math.abs(index) <= reach.grid/2, label);
      assert(Math.abs(index * step - r.p[i]) <= 1e-14, label);
    });
    assert(Object.hasOwn(expected, r.decision), label);
    const result = solver.decide(l, r.p, five);
    assert.equal(result.decision, expected[r.decision], label + " " + result.reason);
    assert.equal(result.direction_count_used, 0, label);
    if (result.decision === "YES") {
      const {q} = result, stats = summary.yes;
      assert(Array.isArray(q) && q.length === five.length, label);
      five.forEach(([lo, hi], i) => {
        assert(Number.isFinite(q[i]) && lo*radians <= q[i] && q[i] <= hi*radians,
          label + " outside q" + (i+1) + " stop at " + q[i]);
      });
      const fk = error(forward(l, q).points[3], r.p);
      const independent = error(solver.independentPosition(l, q), r.p);
      assert(fk <= maxError && independent <= maxError, label + " dual FK failure");
      stats.max_fk_error = Math.max(stats.max_fk_error, fk);
      stats.max_independent_error = Math.max(stats.max_independent_error, independent);
      stats.checked++;
    } else {
      const e = result.enclosure || solver.excludeFiveBoxes(l, r.p, five);
      const stats = summary.no;
      assert(e, label + " missing exclusion tree");
      assert.equal(e.method, stats.method, label);
      for (const n of [e.boxes, e.depth, e.distance, e.wrist]) {
        assert(Number.isSafeInteger(n) && n >= 0, label);
      }
      assert.equal(2 * (e.distance + e.wrist), e.boxes + 1, label);
      assert(e.boxes >= 2*e.depth + 1 && e.boxes <= 2**(e.depth+1)-1, label);
      stats.checked++;
      if (result.enclosure) stats.returned_by_decide++;
      stats.boxes += e.boxes;
      stats.distance_leaves += e.distance;
      stats.wrist_leaves += e.wrist;
      stats.max_boxes = Math.max(stats.max_boxes, e.boxes);
      stats.max_depth = Math.max(stats.max_depth, e.depth);
    }
    summary.rows++;
    entry.counts[r.decision]++;
    summary.reference_counts[r.decision]++;
    summary.production_counts[result.decision]++;
  }
  for (const {arm, counts:observed, seen} of arms.values()) {
    checkTotals(observed, arm);
    summary.arms.push({id:arm.id, rows:seen.size, YES:observed.recovered_yes,
      NO:observed.excluded_distance + observed.excluded_refinement, UNKNOWN:observed.unknown});
  }
  checkTotals(summary.reference_counts, reach.totals);
  assert.equal(summary.rows, reach.totals.prior_unknown);
  assert.equal(summary.yes.checked, summary.production_counts.YES);
  assert.equal(summary.no.checked, summary.production_counts.NO);
  summary.reference_sha256 = {"reach.json":reachHash, "evidence.jsonl":evidenceHash.digest("hex")};
  const manifest = path.join(kit, "SHA256SUMS");
  if (fs.existsSync(manifest)) {
    const lines = fs.readFileSync(manifest, "utf8").split(/\r?\n/);
    for (const [file, hash] of Object.entries(summary.reference_sha256)) {
      assert(lines.includes(hash + "  " + file), "Review kit checksum mismatch for " + file);
    }
  }
  process.stdout.write(JSON.stringify(summary, null, 2) + "\n");
}

main(process.argv[2]).catch(error => {console.error(error); process.exitCode = 1;});
