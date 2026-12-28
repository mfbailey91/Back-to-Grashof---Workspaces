/* Run node verify_full.cjs /absolute/path/to/pointing_lab > full_checks.json
 * This audit probes claimed FULL points. Absence of a counterexample does
 * not establish completeness. The independent branch construction uses two
 * intersecting circles in the arm plane, then reconstructs both signed yaw
 * and both wrist branches, and checks the candidate by direct rotation of
 * the serial chain. Floating contacts are logged separately from robust NO.
 */
"use strict";
const path=require('node:path'),base=path.resolve(process.argv[2]||process.cwd());
const M=require(path.join(base,"uru_model.js")),I=require(path.join(base,'uru_inverse.js'));
const evidencePolicy=process.argv.includes("--02d")?require(path.join(base,"uru_evidence.js")):null;
const {PI,cos,sin,acos,atan2,hypot,abs,sqrt,min,max}=Math,deg=PI/180,tau=2*PI;
const seed=0x2c202612;let next=seed;
const rand=()=>((next=(Math.imul(1664525,next)+1013904223)>>>0)/4294967296);
const polar=()=>{const az=rand()*tau,z=rand()*2-1,h=sqrt(max(0,1-z*z));return [h*cos(az),h*sin(az),z]};
const scale=(a,v)=>v.map(x=>a*x),plus=(a,b)=>a.map((x,i)=>x+b[i]),offset=(p,d,c)=>p.map((x,i)=>x-c*d[i]);
const rotY=(a,[x,y,z])=>[x*cos(a)+z*sin(a),y,z*cos(a)-x*sin(a)];
const rotZ=(a,[x,y,z])=>[x*cos(a)-y*sin(a),y*cos(a)+x*sin(a),z];
function fk([a,b,c],[r,s,e,t,v]){
 const d=rotZ(r,rotY(s,rotY(e,rotZ(t,rotY(v,[1,0,0])))));
 const p=plus(rotZ(r,rotY(s,plus([a,0,0],rotY(e,[b,0,0])))),scale(c,d));
 return [p,d];
}
function lifted(q,limits){
 const a=q.slice(); let edge=false;
 for(let k=0;k<5;k++){
  if(!limits[k])continue;
  const [l,h]=limits[k].map(v=>v*deg);
  let t=q[k]+tau*Math.round(((l+h)/2-q[k])/tau);
  if(t<l-1e-11||t>h+1e-11)return [null,false];
  if(t<l||t>h)edge=true;
  a[k]=max(l,min(h,t));
 }
 return [a,edge];
}
function independent(l,p,d,limits){
 const [a,b,c]=l,scale=max(1,...l),w=offset(p,d,c),[x,y,z]=w,R=hypot(...w),H=hypot(x,y);
 if(R>a+b+1e-11*scale||R<abs(a-b)-1e-11*scale)return {kind:"NO"};
 const ray=atan2(y,x);
 let uncertain=H<scale*1e-11||abs(R-a-b)<1e-11*scale||abs(R-abs(a-b))<1e-11*scale;
 let numericalIssue=false;
 function validate(raw) {
  const [q,tangent]=lifted(raw,limits);
  if(!q)return null;
  const [xx,dd]=fk(l,q),pe=hypot(...offset(xx,p,1)),de=hypot(...offset(dd,d,1));
  if(pe<1e-9*scale&&de<1e-9)return {kind:tangent?"EDGE":"YES",q,error:max(pe/scale,de)};
  numericalIssue=true;return null;
 }
 if(R<1e-13*scale){
  const pitch=atan2(-d[2],hypot(d[0],d[1]));
  return validate([atan2(d[1],d[0]),pitch-PI,PI,0,0])||{kind:"SINGULAR"};
 }
 // Projection of elbow onto the target line and perpendicular offset.
 const along=(R*R+a*a-b*b)/(2*R);
 const ht=sqrt(max(0,((a+b)**2-R**2)*(R**2-(a-b)**2)))/(2*R);
 for(const r of H>1e-13*scale?[ray,ray+PI]:[0,PI/2,PI,atan2(d[1],d[0]),atan2(d[1],d[0])+PI/2]){
  const X=x*cos(r)+y*sin(r),Y=-z;
  for(const sign of [-1,1]){
    const xE=(X*along-sign*Y*ht)/R,yE=(Y*along+sign*X*ht)/R;
    const s=atan2(yE,xE),t=atan2(Y-yE,X-xE);
    const local=rotY(-t,rotZ(-r,d)),[u,v,k]=local;
    const az=hypot(u,v)<1e-12?(limits[3]?limits[3][0]*deg:0):atan2(v,u),el=atan2(-k,hypot(u,v));
    for(const [q4,q5] of [[az,el],[az+PI,PI-el]]){
      const hit=validate([r,s,t-s,q4,q5]);if(hit)return hit;
    }
  }
 }
 return {kind:numericalIssue?"NUMERIC":uncertain?"SINGULAR":"NO"};
}
const card=[[1,0,0],[-1,0,0],[0,1,0],[0,-1,0],[0,0,1],[0,0,-1]];
const reports={},failures=[],cautions=[],moved=[];
const rows=[];
for(const [a,c] of [[1,.25],[1.2,.6],[.75,.02],[1,1.5],[1,1.95],[1,2],[.001,.0003],[80,4]]){
 for(const A of [0,15,30,45,55,65,75,80,85,89,90]){
   rows.push(["symmetric",[a,a,c],[null,null,null,null,[-A,A]],A]);
 }
}
for(const l of [[1,1,.25],[1.6,1.2,.2],[1.4,1.1,.5],[.5,2,1]]){
 for(const [key,s] of Object.entries({
   halfYaw:[null,null,null,[-90,90],null],halfYawShift:[null,null,null,[335,515],[0,360]],
   shiftedPitch:[null,null,null,null,[270,450]],offsetPitch:[[-45,45],null,[15,145],null,[0,180]],
   offsetPitch2:[[-45,45],null,[15,145],null,[-120,60]],
   bothPoles:[[-45,45],null,[15,145],null,[-140,90]],
   quarter:[null,null,null,[90,270],[-170,170]],singlePole:[null,null,null,null,[90,90]],
   sector:M.profiles.sector, narrow:M.profiles.worked, five:M.profiles.five
 })){ rows.push([key,l,s]);}
}
const info=()=>({targets:0,classification:{FULL:0,PARTIAL:0,UNKNOWN:0,NONE:0,...(evidencePolicy?{CONFLICT:0}:{})},directions:0,independent:{YES:0,EDGE:0,SINGULAR:0,NO:0,NUMERIC:0},library:{YES:0,NO:0,UNKNOWN:0},worstError:0,failures:0,radial:0,contacts:0});
const all=info();
for(const [key,l,s,A] of rows){
 const [a,b,c]=l,m=M.fields(l,s),maxr=a+b-c,minr=abs(a-b)+c,sub=reports[key]??=info();
 const rule=evidencePolicy?.theorem(l,s);
 const targets=[[0,0,0]],radii=[0,c,minr,maxr,abs(c-abs(a-b)),maxr-1e-7*a,maxr+1e-7*a];
 if(A!==undefined)radii.push(c+2*a*cos(A*deg),c-2*a*cos(A*deg),2*a*sin(A*deg));
 for(const r of radii)if(r>0){
   for(const d of [[0,0,1],[1,0,0],polar()])targets.push(scale(r,d));
 }
 for(let i=0;i<22;i++)targets.push(scale(rand()*(a+b+c),polar()));
 for(const p of targets){
  const old=m.classify(p);
  const evidence=evidencePolicy?.assess({lengths:l,target:p,direction:card[0],limits:s,
    target_provenance:"computed-challenge"},{model:m,rule,section:true});
  const cls=evidence?.classification??old;
  if(old!==cls)moved.push({key,l,p,s,old,cls,position:evidence.position,coverage:evidence.coverage});
  for(const t of [sub,all]){t.targets++;t.classification[cls]++;}
  if(cls!=="FULL")continue;
  const rho=hypot(...p),ax=atan2(p[1],p[0]);
  const dirs=[...card];
  if(rho>0)dirs.push(scale(1/rho,p),scale(-1/rho,p));
  for(let i=0;i<12;i++)dirs.push([cos(i*PI/6)*cos(ax),cos(i*PI/6)*sin(ax),sin(i*PI/6)]);
  const pointSeed=next;for(let i=0;i<41;i++)dirs.push(polar());next=pointSeed;
  for(const [j,d] of dirs.entries()){
    const f=independent(l,p,d,s),inv=I.solve(l,p,d,s),re=hypot(...offset(p,d,c));
    const boundary=abs(re-(a+b))<1e-10*(a+b+c)||abs(re-abs(a-b))<1e-10*(a+b+c);
    for(const t of [sub,all]){
      t.directions++;t.independent[f.kind]++;t.library[inv.status]++;t.worstError=max(t.worstError,f.error||0);
      if(j===6||j===7)t.radial++;if(boundary)t.contacts++;
    }
    if(f.kind==="NO"||inv.status==="NO"){
      const record={key,l,p,d,s,cls,independent:f.kind,solver:inv.status,reason:inv.reason};
      if(f.kind==="NO"||!boundary){
        all.failures++;sub.failures++;
        if(failures.length<15)failures.push(record);
      }else if(cautions.length<5)cautions.push(record);
    }
  }
 }
}
const additional=[];
if(evidencePolicy){
 const l=[1,1,.25];
 const cases=[
   ["closed-60-inner",[-60,60],[[1.25,0,0],[.75,1,0],[0,0,1.25]]],
   ["closed-60-outer",[-60,60],[[1.75,0,0],[0,0,1.75],[1.05,1.4,0]]],
   ["open-60-band",[-60,60],[[1.5,0,0],[0,1.6,0],[0,0,1.7]]],
   ["folded-80-contact",[-80,80],[[.25,0,0],[.15,.2,0],[0,0,.25]]],
   ["reflected-half-pitch",[0,90],[[0,0,0],[.25,0,0],[0,0,1.75]]],
 ];
 for(const [kind,pair,points] of cases){
  const s=[null,null,null,null,pair],t=info();
  for(const p of points){
   t.targets++;
   const rho=hypot(...p);
   const extra=rho?[scale(1/rho,p),scale(-1/rho,p)]:[];
   for(const d of [...card,...extra,...Array.from({length:256},polar)]){
    const f=independent(l,p,d,s);
    const obs=evidencePolicy.assess({lengths:l,target:p,direction:d,limits:s,
      target_provenance:"authored-decimal",direction_provenance:"derived-challenge"});
    t.directions++;t.independent[f.kind]++;t.library[obs.requested_direction.status]++;
    t.worstError=max(t.worstError,f.error||0);
    if(f.kind==="NO"||obs.classification!=="FULL"||obs.requested_direction.status==="NO"){
     t.failures++;
     if(t.failures===1)t.first_failure={p,d,independent:f.kind,classification:obs.classification,
       direction:obs.requested_direction.status};
    }
   }
  }
  additional.push({kind,pair,points,...t});
 }
}
console.log(JSON.stringify({seed,method:"Pointwise challenge of FULL labels via independently reconstructed circular intersections, rotation FK and project IK. Contact-only exclusions near radial equalities require provenance review.",all,reports,failures,cautions,...(evidencePolicy?{evidence_version:evidencePolicy.version,moved,additional}:null)},null,2));
if(all.failures||all.classification.CONFLICT||additional.some(row=>row.failures))process.exitCode=1;
