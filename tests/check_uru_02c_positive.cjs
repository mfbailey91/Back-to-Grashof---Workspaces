/* Independent randomized positives. All targets come from in-limit poses.
  Distinguishes UNKNOWN misses from strong exclusions. */
'use strict';
const path=require("node:path"),base=path.resolve(process.argv[2]||process.cwd());
const M=require(path.join(base,'uru_model.js')),P=require(path.join(base,'uru_position.js'));
const {PI,cos,sin,hypot,max,abs}=Math,deg=PI/180;
const initialSeed=process.argv[3]?Number(process.argv[3]):0x730766a;let seed=initialSeed;
const rng=()=>((seed=(Math.imul(seed,1664525)+1013904223)>>>0)/4294967296);
const sample=(min,max)=>min+rng()*(max-min),pick=a=>a[Math.floor(rng()*a.length)];
function fk([a,b,c],[r,s,e,t,v]){
 const [x,y,z]=[cos(t)*cos(v),sin(t)*cos(v),-sin(v)];
 const h=a*cos(s)+b*cos(s+e)+c*(x*cos(s+e)+z*sin(s+e));
 return [h*cos(r)-c*y*sin(r),h*sin(r)+c*y*cos(r),-a*sin(s)-b*sin(s+e)+c*(z*cos(s+e)-x*sin(s+e))];
}
const controls=[],domains={
 five:()=>M.profiles.five, fiveChild:()=>M.profiles.five.map(([l,h])=>[sample(l,(l+h)/2),sample((l+h)/2,h)]),
 equalPitch:()=>{const a=sample(1,89);return [null,null,null,null,[-a,a]]},
 q5Zero:()=>[null,null,null,null,[0,0]],
 locked:()=>[null,null,[-140,130],[-60,65],[0,0]],
 random:()=>Array.from({length:5},()=>{const x=sample(-360,360);return [x,x+sample(0,360)]}),
 shifted:()=>M.profiles.five.map(pair=>pair.map(x=>x+360)),
 shiftedWrist:()=>[[-60,60],null,null,[360,720],[0,0]],
};
const results={};
for(const [id,profile] of Object.entries(domains)){
 const summary=results[id]={YES:0,UNKNOWN:0,NO:0,invalid:0,maxError:0};
 for(let i=0;i<500;i++){
  const l=[sample(.01,2),sample(.01,2),sample(.01,2)];
  if(id==='equalPitch')l[1]=l[0];const s=profile();
  const q=s.map(v=>{const [lo,hi]=v||[-180,180];return (i%4===0?pick([lo,hi]):sample(lo,hi))*deg});
  const p=fk(l,q),result=P.decide(l,p,s,{inputProvenance:"computed"});summary[result.decision]++;
  if(result.decision==='YES'){
   const err=hypot(...fk(l,result.q).map((v,j)=>v-p[j]));
   summary.maxError=max(err,summary.maxError);
   if(err>1e-8||result.q.some((v,j)=>s[j]&&(v<s[j][0]*deg||v>s[j][1]*deg))){
    summary.invalid++;if(controls.length<10)controls.push({id,l,s,p,q,result});}
  }else if(result.decision==='NO'&&controls.length<10)controls.push({id,l,s,p,q,result});
 }
}
console.log(JSON.stringify({initialSeed,results,controls},null,2));
if(Object.values(results).some(r=>r.invalid||r.NO||(initialSeed===0x730766a&&r.UNKNOWN)))process.exitCode=1;
