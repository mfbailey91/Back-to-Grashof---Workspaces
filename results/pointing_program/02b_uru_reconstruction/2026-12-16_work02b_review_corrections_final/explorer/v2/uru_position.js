/* Position-only URU decisions.  No tool-direction sampling is used here.
 *
 * Coordinates are world XYZ.  Joint domains are closed, lifted intervals in
 * degrees and follow the physical z,y,y,z,y source order.  A numerical wrist
 * search can establish YES; only analytical outer bounds establish NO.
 */
(function(root,factory) {
  "use strict";
  const api=factory(typeof module==="object"&&module.exports
    ? require("./uru_inverse.js") : root.UruInverse);
  if(typeof module==="object"&&module.exports)module.exports=api;
  else root.UruPosition=api;
})(globalThis,function(IK) {
  "use strict";
  const PI=Math.PI,TAU=2*PI,DEG=PI/180;
  const finite3=v=>Array.isArray(v)&&v.length===3&&v.every(Number.isFinite);
  const unrestricted=pair=>pair===null||pair[1]-pair[0]>=360;
  const intervalContains=(pair,angle)=>{
    if(pair===null)return true;
    const lo=pair[0]*DEG,hi=pair[1]*DEG;
    const first=Math.ceil((lo-angle)/TAU);
    return angle+TAU*first<=hi;
  };
  function validate(lengths,limits) {
    if(!finite3(lengths)||lengths[0]<=0||lengths[1]<=0||lengths[2]<0)
      throw new RangeError("Use finite lengths a,b > 0 and c >= 0.");
    if(!Array.isArray(limits)||limits.length!==5||!limits.every(pair=>pair===null||
      Array.isArray(pair)&&pair.length===2&&pair.every(Number.isFinite)&&pair[0]<=pair[1]))
      throw new RangeError("Use five closed lifted intervals or null.");
  }
  function sphereVolume(intervals) {
    return 4*PI/3*intervals.reduce((sum,[lo,hi])=>sum+hi**3-lo**3,0);
  }

  // Exact q5=0 radial image with q1...q4 free.  The extrema include the two
  // elbow contacts and the interior cusp b+a cos(q3)=0 when it is available.
  // Reopening q5 around zero retains the shell but can add positions.
  function radialShell(lengths,limits) {
    validate(lengths,limits);
    const [a,b,c]=lengths,q5=limits[4];
    const prefixFree=[0,1,2,3].every(i=>unrestricted(limits[i]));
    const admitsZero=intervalContains(q5,0);
    if(prefixFree&&admitsZero) {
      const candidates=[-1,1],cusp=-b/a;
      if(cusp>=-1&&cusp<=1)candidates.push(cusp);
      const squared=(cosine,sign)=>a*a+b*b+c*c+2*a*b*cosine+
        sign*2*c*Math.abs(b+a*cosine);
      const lower=Math.sqrt(Math.max(0,Math.min(...candidates.map(value=>squared(value,-1)))));
      const upper=Math.sqrt(Math.max(...candidates.map(value=>squared(value,1))));
      const intervals=[[lower,upper]],volume=sphereVolume(intervals);
      const locked=q5!==null&&q5[0]===q5[1]&&q5[0]===0;
      return Object.freeze({status:"EXACT",intervals,volume,
        exact:locked,retained_by_profile:true,
        proof:"analytical q5=0 radial image; q3 and q4 attain every squared radius in the closed shell"});
    }
    return Object.freeze({status:"UNKNOWN",intervals:[],volume:null,exact:false,
      retained_by_profile:false,proof:null});
  }

  function lift(angle,pair) {
    if(pair===null)return angle;
    const lo=pair[0]*DEG,hi=pair[1]*DEG;
    const first=Math.ceil((lo-angle)/TAU),value=angle+TAU*first;
    return value<=hi?value:null;
  }
  function wristValues(pair) {
    if(pair===null||pair[1]-pair[0]>=360)
      return [-PI,-3*PI/4,-PI/2,-PI/4,0,PI/4,PI/2,3*PI/4,PI];
    const lo=pair[0]*DEG,hi=pair[1]*DEG,values=[];
    for(let i=0;i<=8;i++)values.push(lo+(hi-lo)*i/8);
    for(const special of [-PI,-PI/2,0,PI/2,PI])
      if(special>=lo&&special<=hi)values.push(special);
    return [...new Set(values)].sort((x,y)=>x-y);
  }
  function representatives(pair,critical=[0]) {
    if(pair===null||pair[1]-pair[0]>=360)return critical;
    const lo=pair[0]*DEG,hi=pair[1]*DEG,values=[lo,(lo+hi)/2,hi];
    for(const angle of critical){
      const first=Math.ceil((lo-angle)/TAU),last=Math.floor((hi-angle)/TAU);
      for(let turn=first;turn<=last;turn++)values.push(angle+turn*TAU);
    }
    return [...new Set(values)];
  }
  function independentPosition(lengths,q) {
    const [a,b,c]=lengths,[q1,q2,q3,q4,q5]=q;
    const c1=Math.cos(q1),s1=Math.sin(q1),c2=Math.cos(q2),s2=Math.sin(q2);
    const c23=Math.cos(q2+q3),s23=Math.sin(q2+q3);
    // Product Rz(q1)Ry(q2)Ry(q3)Rz(q4)Ry(q5)e_x, evaluated independently
    // from uru_inverse.forward.
    const local=[Math.cos(q4)*Math.cos(q5),Math.sin(q4)*Math.cos(q5),-Math.sin(q5)];
    const afterElbow=[
      c23*local[0]+s23*local[2],
      local[1],
      -s23*local[0]+c23*local[2],
    ];
    return [
      c1*(a*c2+b*c23+c*afterElbow[0])-s1*c*afterElbow[1],
      s1*(a*c2+b*c23+c*afterElbow[0])+c1*c*afterElbow[1],
      -a*s2-b*s23+c*afterElbow[2],
    ];
  }
  const error=(a,b)=>Math.hypot(a[0]-b[0],a[1]-b[1],a[2]-b[2]);

  function fixedWristCandidates(lengths,p,limits,q4,q5) {
    const [a,b,c]=lengths,[x,y,z]=p;
    const v=[b+c*Math.cos(q4)*Math.cos(q5),
      c*Math.sin(q4)*Math.cos(q5),-c*Math.sin(q5)];
    const A=Math.hypot(v[0],v[2]),v2=v[0]**2+v[1]**2+v[2]**2;
    const D=(x*x+y*y+z*z-a*a-v2)/(2*a);
    const result=[];
    const singularTolerance=64*Number.EPSILON*Math.max(1,a,b,c);
    let q3Values;
    if(A<=singularTolerance){
      if(Math.abs(D)>singularTolerance)return result;
      q3Values=representatives(limits[2],[0,PI,-PI]);
    }else{
      const ratio=D/A,guard=128*Number.EPSILON;
      if(ratio < -1-guard || ratio > 1+guard)return result;
      const delta=Math.acos(Math.max(-1,Math.min(1,ratio))),phase=Math.atan2(v[2],v[0]);
      const raw=[phase+delta,phase-delta,...representatives(limits[2],[0,PI,-PI])];
      const equationGuard=256*Number.EPSILON*Math.max(1,Math.abs(D),A);
      q3Values=raw.filter((value,index)=>
        Math.abs(A*Math.cos(value-phase)-D)<=equationGuard&&
        !raw.slice(0,index).some(old=>Math.abs(value-old)<=64*Number.EPSILON*Math.max(1,Math.abs(value),Math.abs(old))));
    }
    for(const q3raw of q3Values){
      const q3=lift(q3raw,limits[2]);if(q3===null)continue;
      const co=Math.cos(q3),si=Math.sin(q3);
      const u=[a+co*v[0]+si*v[2],v[1],-si*v[0]+co*v[2]];
      const horizontal2=x*x+y*y-u[1]*u[1],scale=Math.max(1,a+b+c);
      if(horizontal2 < -128*Number.EPSILON*scale*scale)continue;
      const h0=Math.sqrt(Math.max(0,horizontal2));
      for(const h of new Set([h0,-h0])){
        const q1Values=Math.hypot(x,y)<=singularTolerance&&Math.abs(u[1])<=singularTolerance
          ?representatives(limits[0],[0])
          :[Math.atan2(y,x)-Math.atan2(u[1],h)];
        const q2Values=Math.hypot(u[0],u[2])<=singularTolerance&&Math.hypot(z,h)<=singularTolerance
          ?representatives(limits[1],[0])
          :[Math.atan2(u[2],u[0])-Math.atan2(z,h)];
        for(const q1raw of q1Values)for(const q2raw of q2Values){
          const q1=lift(q1raw,limits[0]),q2=lift(q2raw,limits[1]);
          if(q1===null||q2===null)continue;
          const q=[q1,q2,q3,q4,q5],source=IK.forward(lengths,q).points[3];
          const independent=independentPosition(lengths,q);
          const productionError=error(source,p),independentError=error(independent,p);
          if(productionError<=3e-10*scale&&independentError<=3e-10*scale)
            result.push({q,productionError,independentError});
        }
      }
    }
    return result;
  }

  function exactShellWitness(lengths,p,limits) {
    const shell=radialShell(lengths,limits);
    if(shell.status!=="EXACT")return null;
    const rho=Math.hypot(...p),[lo,hi]=shell.intervals[0],scale=hi;
    if(rho<lo||rho>hi)return null;
    const [a,b,c]=lengths,B=b+c,H=Math.hypot(p[0],p[1]);
    if(!rho&&lo===0)return null;
    const cos3=Math.max(-1,Math.min(1,(rho*rho-a*a-B*B)/(2*a*B)));
    for(const sign of [1,-1]){
      const q3=sign*Math.acos(cos3);
      const q1=H?Math.atan2(p[1],p[0]):0;
      const q2=Math.atan2(-p[2],H)-Math.atan2(B*Math.sin(q3),a+B*Math.cos(q3));
      const q=[q1,q2,q3,0,0];
      if(q.every((value,i)=>lift(value,limits[i])!==null)){
        const lifted=q.map((value,i)=>lift(value,limits[i]));
        const source=IK.forward(lengths,lifted).points[3],independent=independentPosition(lengths,lifted);
        const productionError=error(source,p),independentError=error(independent,p);
        if(productionError<=3e-10*scale&&independentError<=3e-10*scale)
          return {q:lifted,productionError,independentError};
      }
    }
    return null;
  }

  function verifiedWitness(lengths,p,limits,raw) {
    const q=raw.map((value,index)=>lift(value,limits[index]));
    if(q.some(value=>value===null))return null;
    const source=IK.forward(lengths,q).points[3],independent=independentPosition(lengths,q);
    const scale=Math.max(1,...lengths,Math.hypot(...p));
    const productionError=error(source,p),independentError=error(independent,p);
    return productionError<=3e-10*scale&&independentError<=3e-10*scale
      ?{q,productionError,independentError}:null;
  }
  function liftRange(angle,lo,hi) {
    const value=angle+TAU*Math.ceil((lo-angle)/TAU);
    return value<=hi?value:null;
  }
  function exactFiveStop(limits) {
    const expected=[[-60,60],[-135,120],[15,145],[-165,165],[-165,165]];
    return limits.every((pair,index)=>Array.isArray(pair)&&pair[0]===expected[index][0]&&
      pair[1]===expected[index][1]);
  }
  function fiveStopDistanceRange(lengths,p,rlo,rhi,slo,shi) {
    const [a,b]=lengths,[x,y,z]=p,elo=15*DEG,ehi=145*DEG;
    let min=Infinity,max=-Infinity,minq=null,maxq=null;
    const bearing=Math.atan2(y,x),rset=[rlo,rhi,liftRange(bearing,rlo,rhi),
      liftRange(bearing+PI,rlo,rhi)];
    for(const r of rset){
      if(r===null)continue;
      const X=x*Math.cos(r)+y*Math.sin(r),Y=-z;
      const add=(s,e)=>{
        if(s===null||e===null)return;
        const w=a*Math.cos(s)+b*Math.cos(s+e),Z=a*Math.sin(s)+b*Math.sin(s+e);
        const value=(x-w*Math.cos(r))**2+(y-w*Math.sin(r))**2+(Y-Z)**2;
        if(value<min){min=value;minq=[r,s,e]}
        if(value>max){max=value;maxq=[r,s,e]}
      };
      for(const e of [elo,ehi]){
        const s=Math.atan2(Y,X)-Math.atan2(b*Math.sin(e),a+b*Math.cos(e));
        add(slo,e);add(shi,e);add(liftRange(s,slo,shi),e);add(liftRange(s+PI,slo,shi),e);
      }
      for(const s of [slo,shi]){
        const e=Math.atan2(Y-a*Math.sin(s),X-a*Math.cos(s))-s;
        add(s,liftRange(e,elo,ehi));add(s,liftRange(e+PI,elo,ehi));
      }
      const cosine=(X*X+Y*Y-a*a-b*b)/(2*a*b);
      if(Math.abs(cosine)<=1){
        const e=Math.acos(cosine),s=Math.atan2(Y,X)-Math.atan2(b*Math.sin(e),a+b*Math.cos(e));
        if(e>=elo&&e<=ehi)add(liftRange(s,slo,shi),e);
      }
    }
    if(!minq||!maxq)throw Error("Reviewed proximal box produced no extrema.");
    return {min:Math.sqrt(min),max:Math.sqrt(max),minq,maxq};
  }
  function fiveStopCrossing(lengths,p,limits,lower,upper) {
    const [a,b,c]=lengths;
    const radius=([r,s,e])=>{
      const h=a*Math.cos(s)+b*Math.cos(s+e);
      return Math.hypot(p[0]-h*Math.cos(r),p[1]-h*Math.sin(r),
        p[2]+a*Math.sin(s)+b*Math.sin(s+e));
    };
    if(radius(lower)>c||radius(upper)<c)return null;
    let lo=0,hi=1,angles=lower,d=[0,0,0];
    for(let index=0;index<60;index++){
      const value=.5*(lo+hi);
      angles=lower.map((start,j)=>start+value*(upper[j]-start));
      const [r,s,e]=angles,h=a*Math.cos(s)+b*Math.cos(s+e);
      const wristZ=-a*Math.sin(s)-b*Math.sin(s+e);
      d=[p[0]-h*Math.cos(r),p[1]-h*Math.sin(r),p[2]-wristZ];
      if(Math.hypot(...d)<c)lo=value;else hi=value;
    }
    const norm=Math.hypot(...d);if(!norm)return null;
    const axis=d.map(value=>value/norm),[r,s,e]=angles,t=s+e;
    const X=Math.cos(r)*axis[0]+Math.sin(r)*axis[1];
    const Y=-Math.sin(r)*axis[0]+Math.cos(r)*axis[1];
    const wx=X*Math.cos(t)-axis[2]*Math.sin(t),wy=Y,wz=X*Math.sin(t)+axis[2]*Math.cos(t);
    const u=Math.atan2(wy,wx),v=Math.atan2(-wz,Math.hypot(wx,wy));
    for(const pair of [[u,v],[u+PI,PI-v]]){
      const hit=verifiedWitness(lengths,p,limits,[r,s,e,...pair]);
      if(hit)return hit;
    }
    return null;
  }
  function reviewedFiveStopPosition(lengths,p,limits) {
    if(!exactFiveStop(limits))return null;
    const rlo=-60*DEG,rhi=60*DEG,slo=-135*DEG,shi=120*DEG;
    const range=fiveStopDistanceRange(lengths,p,rlo,rhi,slo,shi);
    const scale=Math.max(1,...lengths,Math.hypot(...p)),guard=1e-9*scale,c=lengths[2];
    if(range.min>c+guard||range.max<c-guard)return {decision:"NO",proof_status:"PROVED",
      sample_status:"NOT_USED",direction_count_used:0,
      reason:"Guarded proximal wrist-center distance exclusion",q:null,
      production_position_error:null,independent_position_error:null};
    let hit=fiveStopCrossing(lengths,p,limits,range.minq,range.maxq);
    if(!hit){
      const elo=15*DEG,ehi=145*DEG;
      outer:for(const r of [rlo,0,rhi])for(const s of [slo,0,shi])
        for(const e of [elo,(elo+ehi)/2,ehi]){
          hit=fiveStopCrossing(lengths,p,limits,range.minq,[r,s,e]);
          if(hit)break outer;
        }
    }
    return hit?{decision:"YES",proof_status:"PROVED",sample_status:"NOT_USED",
      direction_count_used:0,reason:"Reviewed proximal distance crossing with dual FK verification",
      q:hit.q,production_position_error:hit.productionError,
      independent_position_error:hit.independentError}:null;
  }

  function decide(lengths,p,limits,options={}) {
    validate(lengths,limits);
    if(!finite3(p))throw new RangeError("Expected a finite target position.");
    const directionCount=options.directionCount??0; // recorded only to prove it is unused
    void directionCount;
    if(limits.every(pair=>pair!==null&&pair[0]===pair[1])){
      const hit=verifiedWitness(lengths,p,limits,limits.map(pair=>pair[0]*DEG));
      if(hit)return Object.freeze({decision:"YES",proof_status:"PROVED",
        sample_status:"NOT_USED",direction_count_used:0,
        reason:"Literal all-lock source state with dual FK verification",q:hit.q,
        production_position_error:hit.productionError,
        independent_position_error:hit.independentError});
      return Object.freeze({decision:"NO",proof_status:"PROVED",sample_status:"NOT_USED",
        direction_count_used:0,reason:"Literal all-lock source state excludes the target",q:null,
        production_position_error:null,independent_position_error:null});
    }
    const shell=radialShell(lengths,limits),rho=Math.hypot(...p);
    if(shell.status==="EXACT"){
      const [lo,hi]=shell.intervals[0];
      if(rho<lo||rho>hi){
        if(shell.exact)return Object.freeze({decision:"NO",
          proof_status:"PROVED",sample_status:"NOT_USED",direction_count_used:0,
          reason:"Target radius lies outside the exact locked-wrist shell",
          production_position_error:null,independent_position_error:null,q:null});
      }else{
        const hit=exactShellWitness(lengths,p,limits);
        if(hit)return Object.freeze({decision:"YES",proof_status:"PROVED",
          sample_status:"NOT_USED",direction_count_used:0,
          reason:shell.exact?"Exact locked-wrist shell witness":
            "Witness in the exact q5=0 subfamily retained by the wider profile",q:hit.q,
          production_position_error:hit.productionError,
          independent_position_error:hit.independentError});
      }
    }
    const outer=lengths[0]+lengths[1]+lengths[2];
    const inner=Math.max(0,2*Math.max(...lengths)-outer);
    if(rho<inner||rho>outer)return Object.freeze({decision:"NO",proof_status:"PROVED",
      sample_status:"NOT_USED",direction_count_used:0,reason:"Outside ideal reach",
      q:null,production_position_error:null,independent_position_error:null});
    const reviewed=reviewedFiveStopPosition(lengths,p,limits);
    if(reviewed)return Object.freeze(reviewed);
    for(const q4 of wristValues(limits[3]))for(const q5 of wristValues(limits[4])){
      const hits=fixedWristCandidates(lengths,p,limits,q4,q5);
      if(hits.length){
        const hit=hits[0];
        return Object.freeze({decision:"YES",proof_status:"NOT_PROVED",
          sample_status:"OBSERVED",direction_count_used:0,
          reason:"Position witness from deterministic wrist-pair reduction",q:hit.q,
          production_position_error:hit.productionError,
          independent_position_error:hit.independentError});
      }
    }
    return Object.freeze({decision:"UNKNOWN",proof_status:"NOT_PROVED",
      sample_status:"OBSERVED",direction_count_used:0,
      reason:"No wrist-pair witness found; continuous wrist boxes are unresolved",
      unresolved_reason:"continuous_wrist_interval_search_incomplete",q:null,
      production_position_error:null,independent_position_error:null});
  }

  function fiveStopApplicable(lengths,limits) {
    validate(lengths,limits);
    const expected=[[-60,60],[-135,120],[15,145],[-165,165],[-165,165]];
    return lengths.every(value=>value>0)&&limits.every((pair,index)=>
      Array.isArray(pair)&&Math.ceil((pair[1]-expected[index][1])/360)<=
        Math.floor((pair[0]-expected[index][0])/360));
  }
  function fiveStopFullExclusion(lengths,limits,p) {
    const applicable=fiveStopApplicable(lengths,limits);
    if(!applicable)return Object.freeze({applicable:false,full_pointing:"UNKNOWN",
      missing_direction:null,reason:"Profile does not satisfy the structural exclusion hypotheses"});
    if(!finite3(p))return Object.freeze({applicable:true,full_pointing:"NO",
      missing_direction:null,reason:"Global structural proof: every target misses a direction"});
    const reflected=p[0]<0,point=reflected?p.map(value=>-value):p;
    const [a,b,c]=lengths,B=b-c,rho=Math.hypot(...point);
    if(!(B>0&&rho>Math.abs(a-B)&&rho<a+B))
      return Object.freeze({applicable:true,full_pointing:"NO",missing_direction:null,
        reason:"Necessary full-pointing inequalities fail before wrist exclusion"});
    const H=Math.hypot(point[0],point[1]),q1=H?Math.atan2(point[1],point[0]):0;
    const cos3=Math.max(-1,Math.min(1,(rho*rho-a*a-B*B)/(2*a*B)));
    const q3=Math.acos(cos3);
    const q2=Math.atan2(-point[2],H)-Math.atan2(B*Math.sin(q3),a+B*Math.cos(q3));
    const t=q2+q3;
    let direction=[-Math.cos(q1)*Math.cos(t),-Math.sin(q1)*Math.cos(t),Math.sin(t)];
    if(reflected)direction=direction.map(value=>-value);
    return Object.freeze({applicable:true,full_pointing:"NO",missing_direction:direction,
      reason:"Constructed heading requires local wrist -x; both half-turn lifts violate the stops"});
  }
  function makeProbe(lengths,limits) {
    return (x,y,z)=>decide(lengths,[x,y,z],limits).decision==="YES";
  }
  return Object.freeze({radialShell,decide,makeProbe,fixedWristCandidates,
    fiveStopApplicable,fiveStopFullExclusion,independentPosition});
});
