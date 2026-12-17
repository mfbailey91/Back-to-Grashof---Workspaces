"use strict";
const path=require('node:path'),lab=path.join(__dirname,'../docs/paper/interactive/pointing_lab');
const M=require(lab+'/uru_model.js'),P=require(lab+'/uru_position.js'),S=require(lab+'/uru_surface.js');
const l=[1.55,1.4,.05],s=M.profiles.five,m=M.fields(l,s),n=52,extent=m.scale*1.035,
  step=2*extent/n,A=new Float64Array((n+1)**3),open=[];
let i=0;
for(let k=-n/2;k<=n/2;k++)for(let j=-n/2;j<=n/2;j++)for(let h=-n/2;h<=n/2;h++){
  const p=[h*step,j*step,k*step];let r=m.reach(...p);
  if(r>0)r=P.decide(l,p,s).decision==="YES"?Math.min(r,step/2):-step/2;
  A[i++]=r>m.eps?r:Math.min(r,0);
}
function decide(...p){
  const r=m.reach(...p)< -m.eps?"NO":P.decide(l,p,s).decision;
  if(r==="UNKNOWN"){
    const retry=P.decide(l,p,s,{maxBoxes:65536});
    open.push({p,retry});
  }
  return r;
}
const mesh=S.extractGrid(A,extent,n,{decide,iterations:7,mode:"confirmed",chordPasses:4});
console.log(JSON.stringify({id:"10",budget:8192,refinement:mesh.refinement,diagnostic_budget:65536,open},null,2));
require("node:assert/strict").equal(open.length,3);
require("node:assert/strict")(open.every(r=>r.retry.decision==="NO"&&r.retry.enclosure));
