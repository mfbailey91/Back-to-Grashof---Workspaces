"use strict";
const assert=require("node:assert/strict");
const fs=require("node:fs");
const path=require("node:path");
const crypto=require("node:crypto");

const root=path.resolve(process.argv[2]);
const browser=path.join(root,"lab/uru_02f");
const M=require(path.join(browser,"model.js"));
const F=require(path.join(root,"lab/pointing_math.js"));
const I=require(path.join(root,"lab/uru_position.js"));
const bytes=fs.readFileSync(path.join(browser,"data.js"),"utf8");
assert(bytes.startsWith("window.uru02f=")&&bytes.endsWith(";\n"));
const model=M.setup(JSON.parse(bytes.slice(14,-2)));
const counts={};
let nWitness=0,peak=0;
const probeStates={};
for(const [key,arm] of Object.entries(model.arms)){
  counts[key]={};
  const inspect=(name,n,lookup,size)=>{
    const c=Object.fromEntries(M.states.map(s=>[s,0]));
    for(let i=0;i<size;i++){
      const rec=lookup(i);
      const code=M.state(rec.record);
      c[M.states[code]]++;
      if(code===1){
        const w=M.verify(arm,rec.target,rec.record,rec.stops,F.sourceFK,I.independentPosition);
        assert(w,`invalid pose ${key}/${name}/${i}`);
        peak=Math.max(peak,...w.errors);nWitness++;
      }
    }
    counts[key][name]=c;
    assert.equal(Object.values(c).reduce((v,x)=>v+x,0),size);
  };
  for(const n of [27,41])
    inspect("grid"+n,n,i=>M.lookup(model,key,{kind:"grid",n,i}),n**3);
  for(const part of ["meridian","detail"]){
    const n=arm.planes[part].n;
    if(!process.env.URU02F_FIXTURE)assert.equal(n,121,`section resolution ${key}/${part}`);
    inspect(part,n,i=>M.lookup(model,key,{kind:"plane",part,i}),n*n);
  }
  probeStates[key]={};
  for(const p of arm.probes){
    const q=M.selection(model,key,{kind:"probe",id:p.id},null,F.sourceFK,I.independentPosition);
    assert.equal(q.verdict,M.state(p.record),`rejected probe pose ${p.id}`);
    probeStates[key][p.id]=M.states[q.verdict];
    const r=M.exportState(model,q,0,[1,0,0]);
    assert.deepEqual(M.reopen(model,r,F.sourceFK,I.independentPosition).heading,[1,0,0]);
    if(q.options.length){
      const negative=structuredClone(r);negative.selected.turns[0]++;
      assert.throws(()=>M.reopen(model,negative,F.sourceFK,I.independentPosition),/Saved point/);
      negative.selected=structuredClone(r.selected);negative.selected.wrist*=-1;
      if(negative.selected.wrist!==0)assert.throws(()=>M.reopen(model,negative,F.sourceFK,I.independentPosition),/Saved point/);
    }
    const stale=structuredClone(r);stale.target[2]+=.002;
    assert.throws(()=>M.reopen(model,stale,F.sourceFK,I.independentPosition),/Saved point/);
    const old=structuredClone(r);old.release="a different dataset";
    assert.throws(()=>M.reopen(model,old,F.sourceFK,I.independentPosition),/different release/);
  }
}
const receipt={schema:"uru.02f.viewer-check.v1",
  viewer_data_sha256:crypto.createHash("sha256").update(bytes).digest("hex"),counts,probeStates,
  verified_positive_render_records:nWitness,max_normalized_tip_error:peak};
console.log(JSON.stringify(receipt,null,2));
