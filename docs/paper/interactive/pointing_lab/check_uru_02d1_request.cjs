"use strict";
const assert=require("node:assert/strict");
const R=require("./uru_request");

const physical={geometry_id:"W",lengths:[1,1,.25],target:[1.74,0,0],
  direction:[0,0,1],limits:[null,null,null,null,[-59,59]],
  target_provenance:"authored-decimal",direction_provenance:"authored-cardinal",
  coverage_mode:"heading-only",direction_count:54};
const radial=.25/1.74,missing=[radial,0,Math.sqrt(1-radial*radial)];
assert.equal(R.pointKey(physical,"policy"),R.pointKey({...physical,direction:missing},"policy"));
assert.notEqual(R.pointKey(physical,"policy"),R.pointKey({...physical,target_provenance:"derived-section"},"policy"));
assert.notEqual(R.pointKey(physical,"policy"),R.pointKey(physical,"new-policy"));
const record=R.sampleRecord([[0,0,1],missing],["YES","UNKNOWN"]);
assert.deepEqual([record.status,record.sampled_count,record.passed_count,record.unresolved_count],
  ["INCOMPLETE",2,1,1]);
assert.deepEqual(R.sampleRecord([[0,0,1],missing],["YES","NO"]).first_missing_heading,missing);
assert.equal(R.sampleRecord([[0,0,1]],["YES"]).status,"PASS");
assert.equal(R.sampleRecord().status,"UNTESTED");

const exact={...physical,target:[.25,0,0],target_provenance:"constructed-exact",
  target_construction:{kind:"rational-xyz",numerators:[1,0,0],denominator:4}};
const roundTrip=R.fromSearch(R.toSearch(exact));
assert.deepEqual(roundTrip.target_construction,exact.target_construction);
assert.deepEqual(R.solverOptions(roundTrip),{inputProvenance:"authored-decimal"});
assert.throws(()=>R.create({...exact,target:[.24999999999999997,0,0]}),/construction/);
const sample={...physical,target:[.25,-.25,0],target_provenance:"derived-section",
  target_construction:{kind:"section-grid",axes:[0,1,2],fixed:0,spacing:.5,samples:2,column:1,row:1}};
assert.deepEqual(R.decode(R.encode(sample)).target_construction,sample.target_construction);
assert.deepEqual(R.solverOptions(sample),{});
const E=require("./uru_evidence");
const M=require("./uru_model");
const session=R.evidenceSession(E);
const q=R.create(physical);
assert.equal(session.assess(q).classification,"UNKNOWN");
const digests=new Set();
for(const count of [54,126,254]){
  const directions=M.directions(count),record=R.sampleRecord(directions,directions.map(direction=>
    E.checkDirection(R.create({...q,direction,direction_provenance:"derived-control"})).status));
  assert.equal(record.status,"PASS");
  assert.equal(record.passed_count,count);
  digests.add(record.direction_set_digest);
}
assert.equal(digests.size,3);
const result=session.assess(R.create({...q,direction:missing,direction_provenance:"derived-control"}));
assert.equal(result.classification,"PARTIAL");
assert.equal(result.missing_heading_evidence.check.branches.length,8);
const retained=session.assess(q);
assert.equal(retained.classification,"PARTIAL");
assert.equal(retained.requested_direction.status,"YES");
const linked=session.linked(q,retained);
assert.equal(R.evidenceSession(E).assess(R.fromSearch(R.toSearch(linked))).classification,"PARTIAL");
assert.equal(R.evidenceSession(E).assess(R.create({...linked,limits:
  [null,null,null,null,[-60,60]]})).classification,"UNKNOWN");
console.log("PASS request provenance, point scope and finite sample statuses");
