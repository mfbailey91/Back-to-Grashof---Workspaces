#!/usr/bin/env node
/* Stream the immutable review ledger through the current production position solver. */
"use strict";

const assert=require("node:assert/strict");
const fs=require("node:fs");
const path=require("node:path");
const readline=require("node:readline");

const lab=path.resolve(process.argv[2]||"");
const ledger=path.resolve(process.argv[3]||"");
if(!fs.statSync(ledger).isFile())throw new Error(`missing review ledger: ${ledger}`);
const Model=require(path.join(lab,"uru_model.js"));
const Position=require(path.join(lab,"uru_position.js"));
const arms=new Map(require(path.join(lab,"workspace_cases.json")).cases.map(row=>[
  String(row.id),row.lengths_decimal.map(Number),
]));
arms.set("W",[1,1,.25]);

const expectedDecision={
  recovered_yes:"YES",
  excluded_distance:"NO",
  excluded_refinement:"UNKNOWN",
  unknown:"UNKNOWN",
};
const referenceCounts={};
const productionCounts={YES:0,NO:0,UNKNOWN:0};
const disagreements=[];
let rows=0;

(async()=>{
  const input=readline.createInterface({input:fs.createReadStream(ledger),crlfDelay:Infinity});
  for await(const line of input){
    if(!line.trim())continue;
    const record=JSON.parse(line),lengths=arms.get(String(record.id));
    assert(lengths,`unrecognized arm ${record.id}`);
    const expected=expectedDecision[record.decision];
    assert(expected,`unrecognized review decision ${record.decision}`);
    const actual=Position.decide(lengths,record.p,Model.profiles.five).decision;
    referenceCounts[record.decision]=(referenceCounts[record.decision]||0)+1;
    productionCounts[actual]=(productionCounts[actual]||0)+1;
    rows++;
    if(actual!==expected&&disagreements.length<20){
      disagreements.push({id:record.id,indices:record.indices,reference:record.decision,expected,actual});
    }
  }
  assert.equal(disagreements.length,0,JSON.stringify(disagreements));
  process.stdout.write(JSON.stringify({
    schema:"uru_02b_production_vs_review_ledger_v1",
    scope:"supplied selected grid nodes only; not a continuous or global certificate",
    rows,
    reference_counts:referenceCounts,
    production_counts:productionCounts,
    policy:{
      recovered_yes:"YES",
      excluded_distance:"NO",
      excluded_refinement:"UNKNOWN",
      unknown:"UNKNOWN",
    },
    disagreements:0,
    global_certificate_claimed:false,
  },null,2)+"\n");
})().catch(error=>{console.error(error);process.exitCode=1;});
