"use strict";
/*
  Offline numerical audit for the 16 Dec 2026 URU 02B verified release.
  Run from the pointing_lab folder or supply its path as the first argument.
  node review_02b_reach.cjs /path/to/pointing_lab > reach_audit.json
  Optionally supply a NEW second output path to save the detailed JSONL ledger.
  Requires Node and the release JS/JSON files only. No project files are changed.

  This is a guarded floating-point review of the existing five-stop grid nodes.
  No interval arithmetic, whole-cell proof, motion analysis or general certificate.
  See the near-boundary guards below. An unresolved box is left UNKNOWN.
*/
const fs=require('node:fs'), path=require('node:path'), assert=require('node:assert/strict');
const lab=path.resolve(process.argv[2]||process.cwd());
const load=n=>require(path.join(lab,n));
const P=load("uru_position.js"),I=load("uru_inverse.js"),M=load("uru_model.js");
const rows=load("workspace_cases.json").cases.map(v=>[v.id,v.lengths_decimal.map(Number)]);
rows.push(["W",[1,1,.25]]);
const rad=Math.PI/180,pi=Math.PI,tau=2*pi;
const limits=M.profiles.five;
const [[rl,rh],[sl,sh],[el,eh]]=limits.map(p=>p.map(x=>x*rad));
const lift=(a,l,h)=>{let x=a+tau*Math.ceil((l-a)/tau);return x<=h?x:null;};
const [cos,sin,hypot,atan2]=[Math.cos,Math.sin,Math.hypot,Math.atan2];
assert.deepEqual(limits,[[-60,60],[-135,120],[15,145],[-165,165],[-165,165]]);
// Relax q4,q5. Distance squared to the wrist center is affine in
// H=x cos(r)+y sin(r) at fixed shoulder pitch s and elbow e. For yaw r test
// the extrema of H. In each yaw plane all four edges of (s,e) are circular
// arcs. Test corners, aligned and anti-aligned normals, and any interior
// planar IK. The elbow stays strictly between 0 and pi throughout this audit.
function relax(l,p,rl,rh,sl,sh) {
  const [a,b,c]=l,[x,y,z]=p;
  let min=Infinity,max=-Infinity,minq,maxq;
  const yaw=atan2(y,x), rset=[rl,rh,lift(yaw,rl,rh),lift(yaw+pi,rl,rh)];
  for(const r of rset) {
    if(r===null)continue;
    const X=x*cos(r)+y*sin(r),Y=-z;
    function add(s,e) {
      if(s===null||e===null)return;
      const w=a*cos(s)+b*cos(s+e),Z=a*sin(s)+b*sin(s+e);
      const v=(x-w*cos(r))**2+(y-w*sin(r))**2+(Y-Z)**2;
      if(v<min){min=v;minq=[r,s,e]}
      if(v>max){max=v;maxq=[r,s,e]}
    }
    for(const e of [el,eh]){
      const s=atan2(Y,X)-atan2(b*sin(e),a+b*cos(e));
      add(sl,e);add(sh,e);add(lift(s,sl,sh),e);add(lift(s+pi,sl,sh),e);
    }
    for(const s of [sl,sh]){
      const e=atan2(Y-a*sin(s),X-a*cos(s))-s;
      add(s,lift(e,el,eh));add(s,lift(e+pi,el,eh));
    }
    const ca=(X*X+Y*Y-a*a-b*b)/(2*a*b);
    if(Math.abs(ca)<=1) {
      const e=Math.acos(ca),s=atan2(Y,X)-atan2(b*sin(e),a+b*cos(e));
      if(e>=el&&e<=eh)add(lift(s,sl,sh),e);
    }
  }
  return {min:Math.sqrt(min),max:Math.sqrt(max),minq,maxq};
}
// A line segment in the convex proximal domain brackets a wrist-center
// radius c crossing. Invert both physical wrist sheets, then test literal
// joint limits and two forward-kinematics implementations.
function crossing(L,p,minq,maxq){
  const [a,b,c]=L;
  function radius([r,s,e]){
    const h=a*cos(s)+b*cos(s+e);
    return hypot(p[0]-h*cos(r),p[1]-h*sin(r),p[2]+a*sin(s)+b*sin(s+e));
  }
  if(radius(minq)>c||radius(maxq)<c)return null;
  let lo=0,hi=1,d,angles;
  for(let i=0;i<55;i++){
    const t=.5*(lo+hi),[r,s,e]=minq.map((u,j)=>u+t*(maxq[j]-u));
    angles=[r,s,e];
    const w=a*cos(s)+b*cos(s+e),Z=-a*sin(s)-b*sin(s+e);
    d=[p[0]-w*cos(r),p[1]-w*sin(r),p[2]-Z];
    if(hypot(...d)<c)lo=t;else hi=t;
  }
  const n=hypot(...d);
  const [r,s,e]=angles; const [x,y,z]=d.map(v=>v/n);
  const X=cos(r)*x+sin(r)*y,Y=-sin(r)*x+cos(r)*y;
  const i=X*cos(s+e)-z*sin(s+e),j=Y,k=X*sin(s+e)+z*cos(s+e);
  const u=atan2(j,i),v=atan2(-k,hypot(i,j));
  for(const [w,t] of [[u,v],[u+pi,pi-v]]){
    const q=[r,s,e,lift(w,-165*rad,165*rad),lift(t,-165*rad,165*rad)];
    if(q.some((v,j)=>v===null||v<limits[j][0]*rad||v>limits[j][1]*rad))continue;
    const w1=I.forward(L,q),w2=P.independentPosition(L,q),err=Math.max(hypot(...w1.points[3].map((x,i)=>x-p[i])),hypot(...w2.map((x,i)=>x-p[i])));
    if(err<1e-10) return {e:err,q,d:[x,y,z]};
  }
  return null;
}
function verified(l,p,d){
  const sol=I.solve(l,p,d,limits);
  if(sol.status!=="YES")return false;
  if(sol.q.some((v,j)=>v<limits[j][0]*rad||v>limits[j][1]*rad))throw Error('angle');
  const e=hypot(...P.independentPosition(l,sol.q).map((v,j)=>v-p[j]));
  if(e>1e-10)throw Error('error');
  return {q:sol.q,d,e};
}
const cos2=cos(15*rad)**2, tan15=Math.tan(15*rad);
// Given any feasible pose, (u,v,w) in the forearm frame is the unit
// tool axis. If A denotes the elbow, u=(|p-A|^2-b^2-c^2)/(2bc) and
// v=(-x sin(r)+y cos(r))/c. For the shipped ±165 degree wrist stops,
// both sheets fail if u<0, v^2 < u^2 tan^2(15 deg), and
// u^2+v^2 > cos^2(15 deg). Bound those three tests across a shoulder box.
function reject(l,p,r0,r1,s0,s1) {
 const [a,b,c]=l,[x,y,z]=p;
 const yaw=atan2(y,x),rset=[r0,r1,lift(yaw,r0,r1),lift(yaw+pi,r0,r1)];
 let maxD2=0,minH=Infinity,maxH=-Infinity;
 for(const r of rset){
  if(r===null)continue;
  const H=x*cos(r)+y*sin(r),s=atan2(-z,H);
  minH=Math.min(minH,H);maxH=Math.max(maxH,H);
  for(const v of [s0,s1,lift(s+pi,s0,s1)]){
    if(v===null)continue;
    maxD2=Math.max(maxD2,(x-a*cos(r)*cos(v))**2+(y-a*sin(r)*cos(v))**2+(z+a*sin(v))**2);
  }
 }
 const maxU=(maxD2-b*b-c*c)/(2*b*c)+1e-10;
 if(maxU>=0)return false;
 const minV2=Math.max(0,(x*x+y*y-Math.max(maxH**2,minH**2))/(c*c)-1e-10);
 const maxV2=Math.max(0,(x*x+y*y-(minH*maxH<=0?0:Math.min(minH**2,maxH**2)))/(c*c)+1e-10);
 return maxV2<maxU**2*tan15**2-1e-10&&minV2+maxU**2>cos2+1e-10;
}
function refine(l,p) {
 const c=l[2];
 let todo=[[rl,rh,sl,sh,0]],n=0,W=0,E=0,D=0,unknown=0,sol=null;
 while(todo.length&&n<100000) {
   const [r0,r1,s0,s1,d]=todo.pop();
   n++;D=Math.max(D,d);
   const {min,max,minq,maxq}=relax(l,p,r0,r1,s0,s1);
   if(min>c+1e-9||max<c-1e-9){E++;continue;}
   if(reject(l,p,r0,r1,s0,s1)){W++;continue;}
   sol=crossing(l,p,minq,maxq);
   if(sol)break;
   if(d>=44){unknown++;continue;}
   const m=(r0+r1)/2,u=(s0+s1)/2;
   if((r1-r0)*hypot(p[0],p[1])>(s1-s0)*l[0])todo.push([r0,m,s0,s1,d+1],[m,r1,s0,s1,d+1]);
   else todo.push([r0,r1,s0,u,d+1],[r0,r1,u,s1,d+1]);
 }
 const verdict=sol?"yes":todo.length||unknown?"unknown":"no";
 return {verdict,boxes:n,wristLeaves:W,distanceLeaves:E,depth:D,sol};
}
const grid=52;
const ledger=process.argv[3]?fs.openSync(process.argv[3],"wx"):null;
const targets=[];
for(const r of [rl,0,rh]) for(const s of [sl,0,sh])for(const e of [el,(el+eh)/2,eh])targets.push([r,s,e]);
const results=[];
const samples=[];
for(const [id,l] of rows){
  const m=M.fields(l,limits),step=2*m.scale*1.035/grid,c=l[2],n=id==="W"?54:126;
  const dirs=M.directions(n),probe=I.makeProbe(l,limits);
  const stats={prior_yes:0,prior_unknown:0,direction_witness_subset:0,
    recovered_yes:0,excluded_distance:0,excluded_refinement:0,unknown:0,
    boxes_examined:0,max_depth:0,max_position_error:0,min_distance_gap:Infinity};
  const first={};
  for(let k=-grid/2;k<=grid/2;k++)for(let j=-grid/2;j<=grid/2;j++)for(let h=-grid/2;h<=grid/2;h++){
    const p=[h*step,j*step,k*step];
    if(!(m.reach(...p)>0))continue;
    const status=P.decide(l,p,limits).decision;
    if(status==="YES"){stats.prior_yes++;continue;}
    assert.equal(status,"UNKNOWN");
    stats.prior_unknown++;
    // Existing directions are an independent diagnostic, never used to
    // determine the outcome of the direct position-only audit.
    let dirHit=null;
    for(const d of dirs)if(probe(...p,...d)&&(dirHit=verified(l,p,d)))break;
    if(dirHit)stats.direction_witness_subset++;
    const {min,max,minq,maxq}=relax(l,p,rl,rh,sl,sh);
    let hit=null,detail=null,decision;
    if(min>c+1e-9||max<c-1e-9){
      decision="excluded_distance";
      stats.min_distance_gap=Math.min(stats.min_distance_gap,Math.max(min-c,c-max));
    }else{
      hit=crossing(l,p,minq,maxq);
      for(const t of targets)if(!hit)hit=crossing(l,p,minq,t);
      if(hit)decision="recovered_yes";
      else{
        detail=refine(l,p);
        stats.boxes_examined+=detail.boxes;
        stats.max_depth=Math.max(stats.max_depth,detail.depth);
        hit=detail.sol;
        decision=hit?"recovered_yes":detail.verdict==="no"?"excluded_refinement":"unknown";
      }
    }
    if(hit)stats.max_position_error=Math.max(stats.max_position_error,hit.e);
    if(dirHit)assert.equal(decision,"recovered_yes");
    stats[decision]++;
    const record={id,indices:[h,j,k],p,decision,min,max,hit,detail,direction_witness:dirHit||null};
    if(!first[decision])first[decision]=record;
    if(dirHit&&!first.direction)first.direction=record;
    if(ledger!==null)fs.writeSync(ledger,JSON.stringify(record)+"\n");
  }
  assert.equal(stats.prior_unknown,stats.recovered_yes+stats.excluded_distance+stats.excluded_refinement+stats.unknown);
  results.push({id,lengths:l,step,directions:n,...stats});
  samples.push({id,...first});
}
if(ledger!==null)fs.closeSync(ledger);
const totals={};
for(const key of Object.keys(results[0]).slice(4)){
  const values=results.map(r=>r[key]);
  totals[key]=key.startsWith('max_')?Math.max(...values):key.startsWith('min_')?Math.min(...values):values.reduce((a,b)=>a+b,0);
}
console.log(JSON.stringify({scope:"numerical review of 02B five-stop selected grid nodes only",grid,limits,totals,results,samples},null,2));
