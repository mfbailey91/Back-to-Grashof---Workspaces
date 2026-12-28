"use strict";
const assert=require("node:assert/strict");
const path=require("node:path");
const fs=require("node:fs");

const root=path.resolve(process.argv[2]), lab=path.join(root,"lab"), dir=path.join(lab,"uru_02f1");
const M=require(path.join(dir,"model.js"));
const {sourceFK}=require(path.join(lab,"pointing_math.js"));
const {independentPosition}=require(path.join(lab,"uru_position.js"));
const blob=fs.readFileSync(path.join(dir,"data.js"),"utf8");
const lead="window.uru02f1=";
assert(blob.startsWith(lead)&&blob.endsWith(";\n"));
const data=M.setup(JSON.parse(blob.slice(lead.length,-2)));
const manifest=JSON.parse(fs.readFileSync(path.join(root,"offline-manifest.json")));
assert.equal(manifest.release,data.release);
assert.equal(manifest.publication,data.publication);
const keys=new Set(), summary={};
const loc=(id)=>({kind:"probe",id});

for(const arm of M.arms){
  const part=data.arms[arm];
  const rows={"pilot":part.pilot.length,grids:{},planes:{},pins:{}};
  for(const [n,items] of Object.entries(part.grids??{}))rows.grids[n]=items.length;
  for(const [n,b] of Object.entries(part.planes??{}))rows.planes[n]=b.records.length;
  const exercises=part.probes.map(p=>loc(p.id));
  exercises.push({kind:"pilot",i:364},...(part.misses??[]).map(m=>({kind:"pilot",i:m.i})));
  for(const [n,items] of Object.entries(part.grids??{})){
    for(const i of [0,(items.length-1)/2,items.length-1])exercises.push({kind:"grid",n:Number(n),i});
  }
  for(const [name,b] of Object.entries(part.planes??{})){
    exercises.push({kind:"plane",part:name,i:0},{kind:"plane",part:name,i:b.records.length-1});
  }
  for(const location of exercises){
    const s=M.select(data,arm,location,null,sourceFK,independentPosition);
    assert.notEqual(s.verdict,4,"stored decision conflicts or stored pose failed FK");
    if(s.verdict===1&&!s.options.length)assert.equal(s.strict_status,"YES");
    for(let i=0;i<Math.max(1,s.options.length);i++){
      const receipt=M.exportState(data,s,i);
      assert.equal(M.reopen(data,receipt,sourceFK,independentPosition).index,i);
      const changed=structuredClone(receipt);changed.target[0]+=.031;
      assert.throws(()=>M.reopen(data,changed,sourceFK,independentPosition),/does not match/);
    }
    if(location.kind==="probe"){
      rows.pins[location.id]=M.states[s.verdict];
      assert(!keys.has(location.id),"duplicate named pin");
      keys.add(location.id);
    }
  }
  summary[arm]=rows;
}
const part=data.arms["09"];
const a=part.probes.find(x=>x.id==="arm09-lower"), b=part.probes.find(x=>x.id==="arm09-gap");
if(a&&b){
  const options=[{x:0,y:0,stops:a.stops??part.stops,id:a.id},{x:5,y:0,stops:b.stops??part.stops,id:b.id}];
  assert.equal(M.nearest(options,5,0,9,part.stops)[0].id,b.id);
  assert.equal(M.nearest(options,4.6,.4,9,part.stops,[2,2])[0].id,b.id);
  const upper=options[1];
  const wide=upper.stops.map((v,i)=>i===3?[-166,166]:v);
  const duplicate={...upper,id:"wide",stops:wide};
  assert.equal(M.nearest([upper,duplicate],5,0,9,wide)[0].id,"wide");
  const s=M.select(data,"09",loc(b.id),166,sourceFK,independentPosition);
  const old=M.select(data,"09",loc(b.id),null,sourceFK,independentPosition);
  if(!M.same(s.profile,old.profile)){
    assert.equal(s.strict_status,"OPEN");
    assert.equal(s.options.length,0);
    assert.equal(s.receipt,null);
    assert.equal(s.chart,null);
    const record=M.exportState(data,s,0);
    assert.equal(record.position_status,"OPEN");
    assert.equal(record.evidence,null);
    assert.equal(M.reopen(data,record,sourceFK,independentPosition).selection.strict_status,"OPEN");
  }
}
console.log(JSON.stringify({status:"PASS",release:data.release,publication:data.publication,summary}));
