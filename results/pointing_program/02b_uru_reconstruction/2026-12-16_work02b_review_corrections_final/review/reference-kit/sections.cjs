// Create the node data used by the interactive report. Requires the JSONL replay ledger.
"use strict";
const fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict');
const lab=path.resolve(process.argv[2]),dir=path.resolve(process.argv[3]);
const M=require(lab+'/uru_model.js'),arms=require(lab+'/workspace_cases.json').cases;
const rows=JSON.parse(fs.readFileSync(dir+'/reach.json')).results;
const index=(x,y,z)=>x+26+53*(y+26+53*(z+26));
const out={};
for(const r of rows){
 const f=M.fields(r.lengths,M.profiles.five);
 const g=new Uint8Array(53**3);
 const [a,b,c]=r.lengths,outer=a+b+c,inner=Math.max(0,2*Math.max(a,b,c)-outer);
 for(let z=-26;z<=26;z++)for(let y=-26;y<=26;y++)for(let x=-26;x<=26;x++){
   const p=[x*r.step,y*r.step,z*r.step],rho=Math.hypot(...p);
   const key=index(x,y,z);
   if(f.reach(...p)>0)g[key]=2;
   else if(rho>=inner&&rho<=outer)g[key]=1;
 }
 assert.equal(g.reduce((t,v)=>t+Number(v===2),0),r.prior_yes+r.prior_unknown);
 out[r.id]={...r,name:arms.find(v=>v.id===r.id)?.name||'Work 02 control',g,q:{}};
}
const lines=fs.readFileSync(dir+'/evidence.jsonl','utf8').trim().split('\n');
for(const line of lines){
 const {id,indices,decision,hit}=JSON.parse(line),r=out[id],k=index(...indices);
 assert.equal(r.g[k],2);
 r.g[k]={recovered_yes:3,excluded_distance:4,excluded_refinement:5}[decision];
 assert(r.g[k]>=3);
 if(hit)r.q[k]=hit.q.map(x=>+(x*180/Math.PI).toFixed(7));
}
for(const r of Object.values(out)){
 assert.equal(r.g.reduce((t,v)=>t+Number(v===2),0),r.prior_yes);
 assert.equal(Object.keys(r.q).length,r.recovered_yes);
 r.g=r.g.join('');
}
fs.writeFileSync(dir+'/sections.json',JSON.stringify(rows.map(r=>out[r.id])));
