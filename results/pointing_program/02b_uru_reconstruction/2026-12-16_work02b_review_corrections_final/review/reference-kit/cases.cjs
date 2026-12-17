/* Focused probes against the lab's inference code and the serialized OBJs. */
"use strict";
const fs=require('node:fs'), path=require('node:path'),root=path.resolve(process.argv[2]),lab=path.join(root,'docs/paper/interactive/pointing_lab');
const mesh=path.join(root,'results/pointing_program/02b_uru_reconstruction/2026-12-16_work02b_verified_release/meshes/meshes');
const M=require(lab+'/uru_model.js'),P=require(lab+'/uru_position.js'),I=require(lab+'/uru_inverse.js');
const L=[1,1,.25],f=M.profiles.five,locked=[null,null,null,null,[0,0]];
const cases={};
const direct=(l,s,p,d)=>({l,s,p,d,position:P.decide(l,p,s),classification:M.fields(l,s).classify(p),direction:I.solve(l,p,d,s)});
cases.contradiction=direct(L,f,[.1,0,.5],[-1,0,0]);
const v=[-1,0,0],bad=P.fiveStopFullExclusion(L,f,v).missing_direction;
cases.reversed=direct(L,f,v,bad);cases.corrected=direct(L,f,v,[.375,0,-Math.sqrt(55)/8]);
cases.cGreaterA=direct([1,1,1.5],locked,[.5,0,0],[-1,0,0]);
cases.home=direct([1.4,1.1,.5],Array(5).fill([0,0]),[3,0,0],[1,0,0]);
cases.tightened=direct(L,[[-60,59],...f.slice(1)],[1,0,0],[1,0,0]);
cases.boundaries=require(lab+'/uru_02b_controls.json').boundary_requests.map(o=>{
 const args=[o.lengths,o.position,o.direction,M.profiles[o.profile]];
 return {id:o.id,expected:o.expected,default:I.solve(...args).status,explicit:I.solve(...args,{inputProvenance:'authored-decimal'}).status};
});
const free=M.fields(L,M.profiles.free),test=M.fields(L,[null,null,null,null,[-90,90]]),lock=M.fields(L,locked);
const count={FULL:0,PARTIAL:0,NONE:0,UNKNOWN:0};
const equiv={ideal:{...count},pitch90:{...count},locked:{...count},lockedYESwithXexcluded:0};
const step=2*free.scale*1.035/52;
for(let k=-26;k<=26;k++)for(let j=-26;j<=26;j++)for(let i=-26;i<=26;i++){
 const p=[i*step,j*step,k*step]; if(free.reach(...p)<=0) continue;
 equiv.ideal[free.classify(p)]++;equiv.pitch90[test.classify(p)]++;equiv.locked[lock.classify(p)]++;
 if(P.decide(L,p,locked).decision==="YES"&&I.solve(L,p,[1,0,0],locked).status==="NO")equiv.lockedYESwithXexcluded++;
}
cases.coverage=equiv;
const rows=require(lab+'/workspace_cases.json').cases.map(v=>[v.id,v.lengths_decimal.map(Number)]);rows.push(["W",L]);cases.meshTest=[];
for(const [id,l] of rows){
 const m=M.fields(l,f),V=[];let rejectedV=0,rejectedF=0,F=0,maxViolation=0;
 for(const line of fs.readFileSync(path.join(mesh,id+'_five_reachable.obj'),'utf8').split('\n')){
  if(line.startsWith('v ')){const p=line.split(/\s+/).slice(1).map(Number);V.push(p);if(m.reach(...p)<-1e-10)rejectedV++;}
  if(line.startsWith('f ')){const [a,b,c]=line.split(/\s+/).slice(1).map(s=>V[Number(s)-1]);F++;
   const p=a.map((x,j)=>(x+b[j]+c[j])/3),g=m.reach(...p);
   if(g< -1e-10){rejectedF++;maxViolation=Math.max(maxViolation,-g);}}
 }
 cases.meshTest.push({id,V:V.length,F,rejectedV,rejectedF,maxViolation});
}
console.log(JSON.stringify(cases,null,2));
