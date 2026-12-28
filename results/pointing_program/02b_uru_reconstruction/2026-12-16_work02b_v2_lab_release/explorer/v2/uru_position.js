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

  // Exact control used by Work 02B.  With a=b, free q1...q4 and q5 admitting
  // zero, r^2=c^2+2a(a+c cos q4)(1+cos q3); its image is [c,2a+c].
  // Reopening q5 around zero retains this entire shell, but can add positions;
  // therefore exactness is asserted only for the lock and the retained shell
  // is explicitly identified for wider intervals.
  function radialShell(lengths,limits) {
    validate(lengths,limits);
    const [a,b,c]=lengths,q5=limits[4];
    const prefixFree=[0,1,2,3].every(i=>unrestricted(limits[i]));
    const admitsZero=intervalContains(q5,0);
    if(prefixFree&&admitsZero&&a===b) {
      const intervals=[[c,2*a+c]],volume=sphereVolume(intervals);
      const locked=q5!==null&&q5[0]===q5[1]&&q5[0]===0;
      return Object.freeze({status:"EXACT",intervals,volume,
        exact:locked,retained_by_profile:true,
        proof:"q5=0 subfamily; q3 and q4 attain every squared radius in the closed shell"});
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
      q3Values=[phase+delta,phase-delta];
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

  function decide(lengths,p,limits,options={}) {
    validate(lengths,limits);
    if(!finite3(p))throw new RangeError("Expected a finite target position.");
    const directionCount=options.directionCount??0; // recorded only to prove it is unused
    void directionCount;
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
      Array.isArray(pair)&&pair[0]===expected[index][0]&&pair[1]===expected[index][1]);
  }
  function fiveStopFullExclusion(lengths,limits,p) {
    const applicable=fiveStopApplicable(lengths,limits);
    if(!applicable)return Object.freeze({applicable:false,full_pointing:"UNKNOWN",
      missing_direction:null,reason:"Profile does not satisfy the structural exclusion hypotheses"});
    if(!finite3(p))return Object.freeze({applicable:true,full_pointing:"NO",
      missing_direction:null,reason:"Global structural proof: every target misses a direction"});
    const [a,b,c]=lengths,B=b-c,rho=Math.hypot(...p);
    if(!(B>0&&rho>Math.abs(a-B)&&rho<a+B))
      return Object.freeze({applicable:true,full_pointing:"NO",missing_direction:null,
        reason:"Necessary full-pointing inequalities fail before wrist exclusion"});
    const H=Math.hypot(p[0],p[1]),q1=H?Math.atan2(p[1],p[0]):0;
    const cos3=Math.max(-1,Math.min(1,(rho*rho-a*a-B*B)/(2*a*B)));
    const q3=Math.acos(cos3);
    const q2=Math.atan2(-p[2],H)-Math.atan2(B*Math.sin(q3),a+B*Math.cos(q3));
    const t=q2+q3;
    const direction=[-Math.cos(q1)*Math.cos(t),-Math.sin(q1)*Math.cos(t),Math.sin(t)];
    return Object.freeze({applicable:true,full_pointing:"NO",missing_direction:direction,
      reason:"Constructed heading requires local wrist -x; both half-turn lifts violate the stops"});
  }
  function makeProbe(lengths,limits) {
    return (x,y,z)=>decide(lengths,[x,y,z],limits).decision==="YES";
  }
  return Object.freeze({radialShell,decide,makeProbe,fixedWristCandidates,
    fiveStopApplicable,fiveStopFullExclusion,independentPosition});
});
