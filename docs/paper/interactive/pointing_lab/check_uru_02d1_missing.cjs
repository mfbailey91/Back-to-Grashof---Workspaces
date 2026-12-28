/* Independently replay preserved counterexamples, optionally over a paired mixed cohort. */
"use strict";
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const {execFileSync} = require("node:child_process");
const {createHash} = require("node:crypto");
const E = require("./uru_evidence");

const [fixture, auditScript, frozenRoot] = process.argv.slice(2);
if(!fixture)throw Error("Pass missing_cases.jsonl and optionally audit_mixed.cjs and frozen 02D root");
const rows = value => value.trim().split("\n").map(JSON.parse);
const identity = x => JSON.stringify([x.lengths,x.limits,x.target]);
const data = fs.readFileSync(fixture,"utf8");
const fixtures = rows(data);
const hashInput = createHash("sha256").update(data).digest("hex");
const results = fixtures.map(row => {
  const request={lengths:row.lengths,target:row.target,limits:row.limits,direction:row.heading,
    target_provenance:"computed-challenge",direction_provenance:"derived-control"};
  const checked = E.independentExclusion(request), result = E.assess(request);
  const accepted = checked && result.direction.decision==="NO" &&
    result.position.decision==="YES" && result.classification==="PARTIAL";
  return {index:row.index,identity:identity(row),family:row.family,
    verified:Boolean(accepted),method:row.method,heading:row.heading,checked,
    oldCheck:row.check,headingDecision:result.direction.decision,
    position:result.position.decision,classification:result.classification,coverage:result.coverage};
});
const good = results.filter(row=>row.verified);
const output = {
  evidence_version:E.version,sha256:hashInput,rows:results.length,verified:good.length,
  distinct:new Set(fixtures.map(identity)).size,
  verifiedDistinct:new Set(good.map(row=>row.identity)).size,
  disagreements:results.filter(row=>!row.verified),replays:results,
};

if(auditScript&&frozenRoot){
  const current=path.resolve(__dirname,"../../../..");
  const run=root=>rows(execFileSync(process.execPath,[auditScript,root,"--rows"],
    {encoding:"utf8",maxBuffer:32*1024*1024}));
  const before=run(frozenRoot),after=run(current);
  const witnessed=new Map(good.map(row=>[row.identity,row]));
  assert.equal(before.length,5973,"frozen mixed cohort");
  assert.equal(after.length,before.length,"mixed cohort size drift");
  const paired=after.map((now,i)=>{
    const old=before[i];
    const key=identity(now);
    assert.equal(key,identity(old),"mixed query identity drift "+i);
    const witness=witnessed.get(key);
    const applicable=witness&&now.position==="YES";
    const final=applicable&&now.label==="UNKNOWN"?"PARTIAL":now.label;
    return {index:i,key,family:now.family,old:old.label,default:now.label,withEvidence:final,
      position:now.position,openLayer:now.layer,missingFixtureIndex:witness?.index??null,
      reason:applicable?(now.label==="UNKNOWN"?"checked forbidden heading supplied":
        "checked forbidden heading consistent with classifier"):now.reason};
  });
  const summaries = items=>items.reduce((out,row)=>{
    for(const key of ["old","default","withEvidence"]){
      out[key]??={};
      out[key][row[key]]=(out[key][row[key]]||0)+1;
    }
    return out;
  },{});
  const unique = [...new Map(paired.map(row=>[row.key,row])).values()];
  output.mixed={rows:paired.length,distinct:unique.length,byRow:summaries(paired),
    byUnique:summaries(unique),movements:paired.filter(row=>row.old!==row.withEvidence),
    disagreements:paired.filter(row=>row.missingFixtureIndex!==null&&
      ["FULL","NONE","CONFLICT"].includes(row.default)),
    records:paired};
}
console.log(JSON.stringify(output,null,2));
assert.equal(output.rows,149,"review fixture count");
assert.equal(output.distinct,113,"review request count");
assert.equal(output.verified,output.rows,"unresolved fixture branch replays");
assert.equal(output.mixed?.disagreements.length??0,0,"counterexample disproves classifier");
