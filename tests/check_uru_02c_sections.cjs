/* Reproduce Work 02B center slices. Usage: node section_controls.cjs /absolute/path/to/pointing_lab > observations.jsonl
   For higher-cost tests also scan the other ten atlas arms with: ALL_ARMS=1 node section_controls.cjs ...
   Counts refer to displayed points, not to whole cells, surfaces or volumes. */
"use strict";
const path=require("node:path"),lab=path.resolve(process.argv[2]||process.cwd());
const load=name=>require(path.join(lab,name));
const M=load('uru_model.js'), P=load('uru_position.js'), I=load('uru_inverse.js');
const W=[1,1,.25],F=M.profiles.five;
const custom={
 tightened:[[-60,59],...F.slice(1)],
 tightenedWrist:[...F.slice(0,4),[-164,164]],
 shifted:F.map(pair=>pair.map(v=>v+360)),
 pitchZero:[null,null,null,null,[0,0]],
 pitch90:[null,null,null,null,[-90,90]],
 pitch80:[null,null,null,null,[-80,80]],
 sectorOffset:[[-45,45],null,[15,145],null,[0,180]],
 wristHalfYaw:[null,null,null,[-90,90],null],
 shoulderPitch:[null,[-135,120],null,null,null],
};
function simple(id,l,s,p,d){
 const m=M.fields(l,s),k=P.decide(l,p,s),cls=m.classify(p),inverse=I.solve(l,p,d,s),opp=I.solve(l,p,d.map(x=>-x),s);
 return {id,l,s,p,d,cls,pos:k.decision,angles:k.q?.map(x=>x*180/Math.PI),ik:inverse.status,opposite:opp.status,wristComplete:m.wristSphereComplete}
}
console.log(JSON.stringify({controls:[
 simple("offsetHalfPitch",W,custom.sectorOffset,[1,0,0],[1,0,0]),
 simple("halfYaw",W,custom.wristHalfYaw,[1,0,0],[1,0,0]),
 simple("shiftedWrist",W,[[-60,60],null,null,[360,720],[0,0]],[1,0,0],[1,0,0]),
 simple("lockedAxis",[.5,2,1],custom.pitchZero,[0,0,2],[1,0,0]),
 simple("q5Pole",W,[null,null,null,null,[90,90]],[1,0,0],[1,0,0]),
 simple("q5PoleInner",W,[null,null,null,null,[90,90]],[0,0,0],[1,0,0]),
]}));
function census(id,l,key,s,axes){
 const m=M.fields(l,s),ideal=M.fields(l,M.profiles.free),f=M.fields(l,F),extent=m.scale*1.06;
 const samples=m.requireIK?158:288,uv=[...axes].map(k=>'xyz'.indexOf(k));
 let t={id,key,axes,samples,inside:0,FULL:0,PARTIAL:0,NONE:0,UNKNOWN:0,posYES:0,posYESunknown:0,knownPartial:0,invalidWitness:0,contradictFull:0,mismatchFree:0,missedIK:0,conflicts:0};
 const compareIdeal=key==='wristHalfYaw'||key==='pitch90', p=[0,0,0];
 for(let y=0;y<samples;y++)for(let x=0;x<samples;x++){
   p[uv[0]]=(x+.5-samples/2)*extent/(.46*samples);
   p[uv[1]]=(samples/2-y-.5)*extent/(.46*samples);
   if(ideal.reach(...p)<0)continue;
   const direct=P.decide(l,p,s),proof=P.fiveStopFullExclusion(l,s,p),cls=m.classify(p);
   const result=M.targetEvidence(cls,direct,proof,null),v=result.classification;t.inside++;t[v]++;
   if(compareIdeal&&v!==ideal.classify(p))t.mismatchFree++;
   if(result.conflict)t.conflicts++;
   const known=direct.decision==='YES';if(known)t.posYES++;
   if(known&&direct.q.some((x,i)=>s[i]&&(x<s[i][0]*Math.PI/180-1e-12||x>s[i][1]*Math.PI/180+1e-12)))t.invalidWitness++;
   if(v==='FULL'&&key==='sectorOffset'&&M.directions(6).some(d=>I.solve(l,p,d,s).status==='NO'))t.contradictFull++;
   if(v==='UNKNOWN'){
    if(known)t.posYESunknown++;
    let yes=known,no=proof.full_pointing==='NO'||m.full(...p)<-1e-10;
    for(const d of M.directions(6)){
      if(yes&&no)break;
      const check=I.solve(l,p,d,s);
      if(check.status==='YES')yes=true;
      if(check.status==='NO')no=true;
    }
    if(yes&&!known)t.missedIK++;
    if(yes&&no)t.knownPartial++;
   }
 }
 console.log(JSON.stringify(t));
}
for(const [key,s] of Object.entries({five:F,...custom,...M.profiles}))census('W',W,key,s,'xy');
for(const axes of ['xz','yz'])census('W',W,'five',F,axes);
if(process.env.ALL_ARMS)for(const a of load("workspace_cases.json").cases)for(const axes of ['xy','xz','yz'])census(a.id,a.lengths_decimal.map(Number),'five',F,axes);
