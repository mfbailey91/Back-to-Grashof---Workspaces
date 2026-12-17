/* Post-release Work 02B review controls. */
"use strict";

const assert=require("node:assert/strict");
const M=require("./uru_model.js"),P=require("./uru_position.js"),I=require("./uru_inverse.js");
const L=[1,1,.25],five=M.profiles.five;

const close=(actual,expected,tolerance=2e-14)=>
  assert(Math.abs(actual-expected)<=tolerance,`${actual} versus ${expected}`);

const negative=P.fiveStopFullExclusion(L,five,[-1,0,0]);
assert.equal(negative.full_pointing,"NO");
close(negative.missing_direction[0],3/8);
close(negative.missing_direction[1],0);
close(negative.missing_direction[2],-Math.sqrt(55)/8);
assert.equal(I.solve(L,[-1,0,0],negative.missing_direction,five).status,"NO");

const home=Array(5).fill([0,0]);
assert.equal(P.decide([1.4,1.1,.5],[3,0,0],home).decision,"YES");

const long=[1,1,1.5],locked=[null,null,null,null,[0,0]];
assert.deepEqual(P.radialShell(long,locked).intervals,[[.5,3.5]]);
assert.equal(P.decide(long,[.5,0,0],locked).decision,"YES");

const recoveredTarget=[.1,0,.5],recoveredDirection=[-1,0,0];
const recoveredPosition=P.decide(L,recoveredTarget,five);
const recoveredRequest=I.solve(L,recoveredTarget,recoveredDirection,five);
assert.equal(recoveredPosition.decision,"YES");
assert.equal(recoveredRequest.status,"YES");
assert.equal(M.fields(L,five).classify(recoveredTarget),"PARTIAL");

const pitch90=[null,null,null,null,[-90,90]],pitchModel=M.fields(L,pitch90);
assert.equal(pitchModel.classify([.1,0,0]),"FULL");
assert.equal(pitchModel.classify([2,0,0]),"PARTIAL");

const lockedModel=M.fields(L,locked);
assert.equal(lockedModel.classify([.3,0,0]),"PARTIAL");
assert.equal(lockedModel.classify([2,0,0]),"PARTIAL");
assert.equal(lockedModel.classify([0,0,0]),"NONE");

const tightened=[[-60,59],...five.slice(1)],tightenedModel=M.fields(L,tightened);
assert.equal(P.fiveStopFullExclusion(L,tightened).applicable,true);
assert.equal(tightenedModel.classify([1,0,0]),"PARTIAL");
assert.equal(P.fiveStopFullExclusion(L,[[300,419],...five.slice(1)]).applicable,true);

const proof=P.fiveStopFullExclusion(L,five,recoveredTarget);
const combined=M.targetEvidence("UNKNOWN",{decision:"UNKNOWN",reason:"incomplete"},proof,
  recoveredRequest);
assert.equal(combined.classification,"PARTIAL");
assert.equal(combined.position.decision,"YES");
assert.equal(combined.position.basis,"verified_direction_witness");

const census=model=>{
  const result={FULL:0,PARTIAL:0,NONE:0,UNKNOWN:0};
  const ideal=M.fields(L,M.profiles.free),step=2*ideal.scale*1.035/52;
  for(let k=-26;k<=26;k++)for(let j=-26;j<=26;j++)for(let i=-26;i<=26;i++){
    const p=[i*step,j*step,k*step];
    if(ideal.reach(...p)<=0)continue;
    result[model.classify(p)]++;
  }
  return result;
};
assert.deepEqual(census(pitchModel),{FULL:31343,PARTIAL:35196,NONE:0,UNKNOWN:0});
assert.deepEqual(census(lockedModel),{FULL:0,PARTIAL:66458,NONE:81,UNKNOWN:0});

console.log("PASS Work 02B review decisions, nested coverage and evidence accumulation.");
