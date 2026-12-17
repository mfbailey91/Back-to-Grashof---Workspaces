/* Compare saved child samples with independent direct pointing predicates. */
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');

require('./families_source.js');
require('./families_bd.js');
require('./families_c.js');
const observed = process.argv[2] ? path.resolve(process.argv[2])
  : path.join(__dirname,'../../../../results/pointing_families/leaves');
require(process.argv[2] ? path.join(observed,'families_evidence.js') : './families_evidence.js');

const {fk} = globalThis.PointingFamiliesSource;
const oracles = {B:globalThis.PointingFamiliesB,C:globalThis.PointingFamiliesC,
  D:globalThis.PointingFamiliesD};
const traces = globalThis.PointingFamiliesEvidence;
const tolerance = 1e-9, bins = 360, supportRadius = 0.05;
const heading = (lambda,beta) => [Math.cos(lambda)*Math.sin(beta),
  Math.sin(lambda)*Math.sin(beta),Math.cos(beta)];
const distance = (p,q) => Math.hypot(...p.map((x,index) => x-q[index]));
const circleDistance = (x,y) => Math.abs(Math.atan2(Math.sin(x-y),Math.cos(x-y)));
const closest = (x,values) => Math.min(...values.map(y => circleDistance(x,y)));

const results = [];
for (const [family,examples] of Object.entries(traces)) {
  const oracle = oracles[family];
  assert.equal(examples.length,2);
  for (const trace of examples) {
    const original = JSON.parse(fs.readFileSync(path.join(observed,`${trace.id}.json`),'utf8'));
    const {target,lengths,lambda} = trace;
    assert.equal(trace.geometry_sha256,original.geometry_sha256);
    assert.deepEqual(trace.samples,original.samples);
    assert.equal(oracle.classify(lengths,target).kind,original.pointing_exact_class);
    const saved = original.rays.flatMap(ray => ray.samples);
    let maxPosition = 0, maxPointing = 0, exactOracleUnknown = 0, exactOracleFalse = 0;
    for (const sample of saved) {
      const d = heading(lambda,sample.beta), pose = fk(family,lengths,sample.q);
      maxPosition = Math.max(maxPosition,distance(pose.position,target));
      maxPointing = Math.max(maxPointing,distance(pose.direction,d));
      const exact = oracle.direction(lengths,target,d);
      if (exact.feasible === false) exactOracleFalse++;
      if (exact.feasible === null) exactOracleUnknown++;
    }
    assert(maxPosition <= tolerance);
    assert(maxPointing <= tolerance);
    assert.equal(exactOracleFalse,0);
    const grid = Array.from({length:bins},(_,index) => index * 2*Math.PI/bins);
    const measured = saved.map(sample => sample.beta);
    const classes = grid.map(beta => oracle.direction(lengths,target,heading(lambda,beta)).feasible);
    const oracleFeasible = grid.filter((_,index) => classes[index] === true);
    const falsePositiveBins = grid.filter((beta,index) => classes[index] === false
      && closest(beta,measured) <= supportRadius).length;
    const missedFeasibleBins = oracleFeasible.filter(beta => closest(beta,measured) > supportRadius).length;
    const gridHausdorff = Math.max(...oracleFeasible.map(beta => closest(beta,measured)),
      ...measured.map(beta => closest(beta,oracleFeasible)));
    results.push({id:trace.id,class:original.pointing_exact_class,
      displayed_samples:trace.samples.length,checked_source_samples:saved.length,
      maximum_physical_position_error:maxPosition,maximum_pointing_error:maxPointing,
      infeasible_measured_headings:exactOracleFalse,unknown_measured_headings:exactOracleUnknown,
      grid:{bins,resolution_rad:2*Math.PI/bins,support_radius_rad:supportRadius,
        oracle_feasible_bins:oracleFeasible.length,oracle_unknown_bins:classes.filter(x=>x===null).length,
        false_positive_proximity_bins:falsePositiveBins,missed_feasible_bins:missedFeasibleBins,
        finite_set_hausdorff_rad:gridHausdorff}});
  }
}
process.stdout.write(`${JSON.stringify({
  schema:'pl_abcd_measured_section_comparison_v1',
  scope:'Both saved rays against the direct oracle at the identical fixed-lambda section. '
    +'Proximity bins are a display-resolution comparison and can straddle a boundary. '
    +'Exact sampled false positives are counted separately; no all-components inference.',
  results},null,2)}\n`);
