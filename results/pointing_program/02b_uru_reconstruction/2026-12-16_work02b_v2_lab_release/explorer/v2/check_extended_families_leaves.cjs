/* Compare saved F/G leaves with family-specific direct sections, including isolated roots. */
"use strict";
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");

require("./families_source.js");
require("./families_bd.js");
require("./families_f.js");
require("./families_g.js");
require("./families_sections.js");
const evidence = process.argv[2]
  ? path.resolve(process.argv[2])
  : path.join(__dirname, "../../../../results/pointing_families_six/leaves");
require(process.argv[2] ? path.join(evidence, "families_fg_evidence.js") : "./families_fg_evidence.js");

const oracles = {F: globalThis.PointingFamiliesF, G: globalThis.PointingFamiliesG};
const source = globalThis.PointingFamiliesSource;
const tau = 2 * Math.PI, angleTol = 2e-9, supportRadius = .05;
const heading = (lambda, beta) => [Math.cos(lambda)*Math.sin(beta),
  Math.sin(lambda)*Math.sin(beta), Math.cos(beta)];
const normDiff = (p,q) => Math.hypot(...p.map((x,i)=>x-q[i]));
const circleDist = (a,b) => Math.abs(Math.atan2(Math.sin(a-b),Math.cos(a-b)));
const wrap = beta => (beta%tau+tau)%tau;
const nearest = (beta,values) => values.reduce((d,v)=>Math.min(d,circleDist(beta,v)), Infinity);
const pointsIn = (beta,intervals) => intervals.some(([a,b])=>a<=beta && beta<=b);
const read = id => JSON.parse(fs.readFileSync(path.join(evidence,`${id}.json`),"utf8"));

function sectionComparison(angles, exact) {
  const sampled = angles.map(wrap).sort((a,b)=>a-b);
  const intervalEnds = exact.intervals.flat();
  const oraclePoints = exact.singletons;
  const outside = angle => pointsIn(angle, exact.intervals)
    ? 0
    : nearest(angle, [...intervalEnds,...oraclePoints]);
  // On an exact included arc, distance to the finite sample cloud reaches
  // its maximum at an arc endpoint or an in-arc circular Voronoi midpoint.
  const middles = sampled.map((v,i)=>wrap((v+(sampled[i+1]??sampled[0]+tau))/2));
  const vertices = [...intervalEnds,...oraclePoints,
    ...middles.filter(x=>pointsIn(x,exact.intervals))];
  const toOracle = Math.max(...sampled.map(outside));
  const fromOracle = Math.max(...vertices.map(x=>nearest(x,sampled)));
  const grid = Array.from({length:360},(_,i)=>i*tau/360);
  const hits = x => pointsIn(x,exact.intervals) || nearest(x,oraclePoints)<=angleTol;
  return {
    exact_continuous_intervals: exact.intervals,
    exact_isolated_angles: oraclePoints,
    numerical_boundary_tolerance_rad: angleTol,
    measured_max_distance_to_exact_set_rad: toOracle,
    exact_max_distance_to_sample_cloud_rad: fromOracle,
    circular_hausdorff_rad: Math.max(toOracle,fromOracle),
    measured_samples_beyond_boundary_tolerance: sampled.filter(x=>outside(x)>angleTol).length,
    isolated_exact_points_beyond_boundary_tolerance: oraclePoints.filter(
      x=>nearest(x,sampled)>angleTol
    ),
    display_grid: {
      resolution_rad: tau/360,
      proximity_radius_rad: supportRadius,
      missed_feasible_bins: grid.filter(x=>hits(x)&&nearest(x,sampled)>supportRadius).length,
      false_positive_proximity_bins: grid.filter(x=>!hits(x)&&nearest(x,sampled)<=supportRadius).length,
    },
  };
}

function compare(trace, original, saved) {
  const {lengths, target, lambda} = trace;
  const {family} = original;
  const direct = oracles[family];
  const kind = direct.classify(lengths,target).kind;
  assert.equal(kind, original.pointing_exact_class);
  assert.equal(trace.geometry_sha256, original.geometry_sha256);
  assert.deepEqual(trace.samples, original.samples);
  assert.equal(trace.analytic, original.analytic);
  let maxPosition=0,maxDirection=0,within=0,outside=0,unresolved=0;
  for (const sample of saved) {
    const physical = source.fk(family,lengths,sample.q);
    const d = heading(lambda,sample.beta);
    maxPosition = Math.max(maxPosition,normDiff(physical.position,target));
    maxDirection = Math.max(maxDirection,normDiff(physical.direction,d));
    const candidate = direct.direction(lengths,target,d);
    if (candidate.feasible===true) within++;
    else if (candidate.feasible===false) outside++;
    else unresolved++;
  }
  assert(maxPosition <= 1e-9 && maxDirection <= 1e-9);
  // B and F share the original scalar section construction at positive a.
  const section = family==="G" ? direct.section(lengths,target,lambda)
    : globalThis.PointingFamiliesSections.section({family:"B",lengths,p:target,lambda},direct,kind);
  assert.deepEqual(section.unresolved, []);
  const comparison = sectionComparison(saved.map(sample=>sample.beta),section);
  assert.equal(comparison.measured_samples_beyond_boundary_tolerance,0);
  if (family==="G") {
    assert.equal(comparison.isolated_exact_points_beyond_boundary_tolerance.length,1);
  }
  return {
    id: trace.id, evidence_method: trace.evidence_method, target_class: kind,
    verified_samples: saved.length, maximum_position_error: maxPosition,
    maximum_unit_direction_error: maxDirection,
    raw_direction_query_counts: {feasible:within,excluded:outside,unresolved},
    raw_direction_query_scope: family==="G"
      ? "Rounded measurements are queried at the stricter equality tolerance. Review root proximity separately."
      : "Queries use the closed assembly tolerance of the direct predicate.",
    comparison,
  };
}

const results=[];
for (const traces of Object.values(globalThis.PointingFamiliesExtendedEvidence)) {
  for (const trace of traces) {
    const original = read(trace.id);
    results.push(compare(trace,original,original.rays.flatMap(ray=>ray.samples)));
  }
}
for (const trace of globalThis.PointingFamiliesAnalyticEvidence.G) {
  const original = read(trace.id);
  results.push(compare(trace,original,original.sampled_source_lift_checks));
}

process.stdout.write(JSON.stringify({
  schema:"pl_abcdfg_section_comparison_v1",
  scope:"Distances compare exact direct section sets to finite measured or analytic sample clouds. "
    +"Grid proximity scores are display diagnostics. No all-component continuation census.",
  results,
}, null, 2)+"\n");
