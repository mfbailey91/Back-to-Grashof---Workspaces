/* Run node center_sections.cjs /absolute/path/to/pointing_lab > section_report.json
 * Counts use solver-dependent sampling as in the standalone explorer at standard
 * canvas size. Counts refer to selected positions, not volume or topology.
 */
"use strict";
const base=require('node:path').resolve(process.argv[2]||process.cwd());
const load=(n)=>require(base+'/'+n), M=load('uru_model.js'),P=load('uru_position.js');
const W=[1,1,.25],F=M.profiles.five;
const custom={
 tightenedYaw:[[-60,59],...F.slice(1)],
 tightenedWrist:[...F.slice(0,4),[-164,164]],
 equivalentShift:F.map(pair=>pair.map(v=>v+360)),
 pitchZero:[null,null,null,null,[0,0]],
 pitch90:[null,null,null,null,[-90,90]],
 pitch80:[null,null,null,null,[-80,80]],
 offsetPitch:[[-45,45],null,[15,145],null,[0,180]],
 halfYaw:[null,null,null,[-90,90],null],
 shoulderPitch:[null,[-135,120],null,null,null]
};
function census(id,lengths,key,limits,axes){
 const m=M.fields(lengths,limits),ideal=M.fields(lengths,M.profiles.free),extent=m.scale*1.06;
 const samples=m.requireIK?158:288,uv=[...axes].map(k=>'xyz'.indexOf(k));
 const t={id,key,axes,samples,inside:0,FULL:0,PARTIAL:0,NONE:0,UNKNOWN:0,coverageOpen:0,positionOpen:0};
 const p=[0,0,0],spacing=extent/(.46*samples);
 for(let y=0;y<samples;y++)for(let x=0;x<samples;x++){
   p[uv[0]]=(x+.5-samples/2)*spacing;p[uv[1]]=(samples/2-y-.5)*spacing;
   if(ideal.reach(...p)<0)continue;
   t.inside++;
   if(m.reach(...p)<-m.eps){t.NONE++;continue;}
   if(!m.requireIK){
     const classification=m.classify(p);
     if(classification!=="UNKNOWN"){t[classification]++;continue;}
   }
   const direct=P.decide(lengths,p,limits);
   const proof=m.fiveStopExclusion?P.fiveStopFullExclusion(lengths,limits,p):null;
   const result=M.targetEvidence(m.classify(p,direct),direct,proof,null);
   t[result.classification]++;
   if(result.classification==="UNKNOWN")t[result.position.decision==="YES"?"coverageOpen":"positionOpen"]++;
 }
 return t;
}
const arms=[["W",W],...load('workspace_cases.json').cases.map(t=>[t.id,t.lengths_decimal.map(Number)])];
const sections=[];
for(const [id,l] of arms)for(const plane of ['xy','xz','yz'])sections.push(census(id,l,'five',F,plane));
const total={};for(const k of ['inside','FULL','PARTIAL','NONE','UNKNOWN','coverageOpen','positionOpen'])total[k]=sections.reduce((s,v)=>s+v[k],0);
const profiles={...M.profiles,...custom},comparisons=Object.entries(profiles).map(([k,s])=>census('W',W,k,s,'xy'));
console.log(JSON.stringify({version:M.version,total,sections,profiles,comparisons},null,2));
