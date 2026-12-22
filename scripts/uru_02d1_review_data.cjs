"use strict";
const path = require("node:path");
const assert = require("node:assert/strict");
const lab = path.join(process.argv[2],"docs/paper/interactive/pointing_lab");
const E = require(path.join(lab,"uru_evidence.js"));
const lengths = [1,1,.25], target = [1.74,0,0], limits = [null,null,null,null,[-59,59]];
const ratio = .25/1.74;
const directions = [[0,0,1],[ratio,0,Math.sqrt(1-ratio**2)]];
const rows = directions.map(direction => {
  const q = {lengths,target,limits,direction,geometry_id:"W",target_provenance:"authored-decimal",
    direction_provenance:"derived-test"};
  const current = E.assess(q);
  const diagnostic = E.assess(q,{coverageMode:"heading-only"});
  return {direction,position:current.position.decision,heading:current.requested_direction.status,
    coverage:current.classification,current,diagnostic};
});
assert.deepEqual(rows.map(x=>[x.position,x.heading,x.coverage]),
  [["YES","YES","PARTIAL"],["YES","NO","PARTIAL"]]);
assert.deepEqual(rows.map(x=>x.diagnostic.classification),["UNKNOWN","PARTIAL"]);
console.log(JSON.stringify(rows,null,2));
