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
  function decimalParts(value){
    const [digits,exponent="0"]=String(value).split("e");
    return [BigInt(digits.replace(".","")),(digits.split(".")[1]||"").length-Number(exponent)];
  }
  function decimalIntegers(values){
    const parts=values.map(decimalParts);
    const power=Math.max(0,...parts.map(([,decimals])=>decimals));
    return {denominator:10n**BigInt(power),
      integers:parts.map(([value,decimals])=>value*10n**BigInt(power-decimals))};
  }
  function anyTurn(pair){
    if(pair===null)return true;
    const width=pair[1]-pair[0];
    if(Math.abs(width-360)>1e-10)return width>360;
    const {denominator,integers:[lo,hi]}=decimalIntegers(pair);
    return hi-lo>=360n*denominator;
  }
  const floorDiv=(x,y)=>x/y-(x%y<0n?1n:0n);
  const ceilDiv=(x,y)=>-floorDiv(-x,y);
  function pitchZero(lo,turn){
    return turn*ceilDiv(lo,turn);
  }
  function containsPitchZero(pair){
    if(pair===null)return true;
    const {denominator,integers:[lo,hi]}=decimalIntegers(pair);
    return pitchZero(lo,360n*denominator)<=hi;
  }
  function pitchDescriptor(lengths,limits){
    const pair=limits[4];
    if(!pair||!limits.slice(0,4).every(anyTurn))return null;
    const {denominator,integers:[lo,hi]}=decimalIntegers(pair);
    const full=360n*denominator,quarter=90n*denominator;
    for(const sign of [1,-1]){
      const start=sign===1?0n:-quarter,end=start+quarter;
      const shift=full*ceilDiv(lo-start,full);
      if(hi>=shift+end)return {kind:"canonical-half",sign,zero:360*Number(shift/full),
        alpha:90,angle:[90n,1n]};
    }
    const {integers:[a,b,c]}=decimalIntegers(lengths);
    if(a!==b||a!==4n*c||c<=0n)return null;
    const zero=pitchZero(lo,full),negative=zero-lo,positive=hi-zero;
    if(positive<0n||negative>quarter||positive>quarter)return null;
    const sign=negative>positive?-1:1,numerator=sign<0?negative:positive;
    return {kind:numerator===0n?"locked-zero":"w-interior",sign,
      zero:360*Number(zero/full),alpha:Number(numerator+"e-"+(denominator.toString().length-1)),
      angle:[numerator,denominator]};
  }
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

  // With free q1..q4, the two choices q4=0,pi give planar bands for
  // effective second-link lengths b+c and |b-c|. If these bands do not
  // meet, a radial range alone cannot describe the missing axial region.
  function radialShell(lengths,limits) {
    validate(lengths,limits);
    const [a,b,c]=lengths,q5=limits[4];
    if([0,1,2,3].every(i=>anyTurn(limits[i]))&&containsPitchZero(q5)){
      const A=b+c,B=Math.abs(b-c);
      const lower=Math.min(Math.abs(a-A),Math.abs(a-B)),upper=a+b+c;
      const locked=q5!==null&&q5[0]===q5[1]&&q5[0]%360===0;
      const solid=a>=Math.min(b,c);
      const intervals=solid?[[lower,upper]]:[[Math.abs(a-B),a+B],[Math.abs(a-A),upper]];
      return Object.freeze({status:solid?"EXACT":"LOWER_BOUND",intervals,volume:sphereVolume(intervals),
        exact:locked&&solid,retained_by_profile:true,
        proof:solid?"Overlapping q4=0 and pi bands cover the q5=0 radial image":
          "Disjoint q4 bands require a horizontal projection test between them"});
    }
    return Object.freeze({status:"UNKNOWN",intervals:[],volume:null,exact:false,
      retained_by_profile:false,proof:null});
  }

  // Restricting q5 to zero with free shoulder yaw and pitch leaves a
  // bilinear radius equation in X=cos(q3), Y=cos(q4). The allowed Y must
  // also satisfy c²(1-Y²) <= px²+py². This test retains the polar holes.
  function lockedPitchPosition(l,p,s){
    const [a,b,c]=l,[x,y,z]=p;
    if(!c||!unrestricted(s[0])||!unrestricted(s[1])||!s[4]||
       s[4][0]!==s[4][1]||s[4][0]%360!==0)return null;
    const bounds=pair=>{
      if(unrestricted(pair))return [-1,1];
      const [u,v]=pair.map(t=>Math.cos(t*DEG));
      return [intervalContains(pair,PI)?-1:Math.min(u,v),intervalContains(pair,0)?1:Math.max(u,v)];
    };
    const [x0,x1]=bounds(s[2]),[y0,y1]=bounds(s[3]);
    const h=Math.hypot(x,y),lambda=Math.sqrt(Math.max(0,(c-h)*(c+h)))/c;
    const r2=x*x+y*y+z*z,eps=512*Number.EPSILON*Math.max(1,(a+b+c)**2);
    const f=(X,Y)=>a*a+b*b+c*c+2*a*b*X+2*c*(b+a*X)*Y-r2;
    let near=false;
    for(const [u,v] of [[y0,Math.min(-lambda,y1)],[Math.max(lambda,y0),y1]]){
      if(u>v){if(u-v<1e-12)near=true;continue;}
      const candidates=[u,v];
      for(const X of [x0,x1]){
        const slope=2*c*(b+a*X);
        if(slope)candidates.push(-f(X,0)/slope);
      }
      const corners=[f(x0,u),f(x1,u),f(x0,v),f(x1,v)];
      if(Math.min(...corners)>eps||Math.max(...corners)<-eps)continue;
      near=true;
      for(const Y of candidates){
        if(Y<u-1e-12||Y>v+1e-12)continue;
        const angle=Math.acos(Math.min(1,Math.max(-1,Y)));
        for(const q of [angle,-angle]){
          const hits=fixedWristCandidates(l,p,s,q,0);
          if(hits.length)return {decision:"YES",q:hits[0].q,proof_status:"PROVED",
            production_position_error:hits[0].productionError,
            independent_position_error:hits[0].independentError,
            sample_status:"NOT_USED",direction_count_used:0,reason:"Locked-pitch bilinear witness"};
        }
      }
    }
    return near?null:{decision:"NO",q:null,proof_status:"PROVED",sample_status:"NOT_USED",
      direction_count_used:0,production_position_error:null,independent_position_error:null,
      reason:"Locked-pitch radius and horizontal projection are incompatible"};
  }

  // For equal proximal links and free q1..4, the minimum reach for
  // symmetric pitch [-A,A] (0<=A<=90, c<=a) follows at q4=pi. Fixed
  // q5 gives a concave minimum squared radius as a function of cos(q4).
  function pitchBand(l,s,descriptor=pitchDescriptor(l,s)){
    const [a,b,c]=l,pair=s[4];
    if(!pair||!c||c>a||a!==b||!s.slice(0,4).every(anyTurn)||!containsPitchZero(pair))return null;
    // (q1+pi,pi-q2,-q3,-q4,-q5) gives the same position and tool
    // pointing, so a one-sided pitch range is enough when q1..4 are free.
    const zero=360*Math.ceil(pair[0]/360);
    if(zero>pair[1])return null;
    const sign=descriptor?.sign??(zero-pair[0]>pair[1]-zero?-1:1);
    const alpha=descriptor?.alpha??Math.max(zero-pair[0],pair[1]-zero);
    if(alpha<=0||alpha>=90)return null;
    const B=Math.hypot(a-c,2*Math.sqrt(a*c)*Math.sin(alpha*DEG/2));
    return {alpha,sign,lower:Math.max(0,a-B),upper:a+b+c};
  }
  function widerPitchWitness(l,p,s,band){
    const [a,,c]=l,r=Math.hypot(...p);
    if(r<band.lower-1e-12*band.upper)return {decision:"NO",q:null,proof_status:"PROVED",
      sample_status:"NOT_USED",direction_count_used:0,production_position_error:null,
      independent_position_error:null,reason:"Below the symmetric pitch minimum radius"};
    if(r>=c)return null;
    // Choose an effective forearm length strictly inside the triangle
    // interval where possible. At r=0 take the exact length a.
    const B=(a-r+Math.min(a+r,Math.hypot(a-c,2*Math.sqrt(a*c)*Math.sin(band.alpha*DEG/2))))/2;
    const pitch=Math.acos(Math.min(1,Math.max(-1,(a*a+c*c-B*B)/(2*a*c))));
    for(const q5 of [pitch,band.alpha*DEG]){
      const hit=fixedWristCandidates(l,p,s,PI,band.sign*q5)[0];
      if(hit)return {decision:"YES",q:hit.q,reason:"Symmetric pitch planar witness",proof_status:"PROVED",
        sample_status:"NOT_USED",direction_count_used:0,production_position_error:hit.productionError,
        independent_position_error:hit.independentError};
    }
    return null;
  }

  function lift(angle,pair) {
    if(pair===null)return angle;
    const lo=pair[0]*DEG,hi=pair[1]*DEG;
    if(angle>=lo&&angle<=hi)return angle;
    // Return the literal endpoint when the inverse loses a few ulps.
    // A candidate must still pass both forward checks.
    for(const stop of [lo,hi]){
      const equivalent=angle+TAU*Math.round((stop-angle)/TAU);
      if(Math.abs(equivalent-stop)<=64*Number.EPSILON*Math.max(1,Math.abs(stop),Math.abs(angle)))return stop;
    }
    const first=Math.ceil((lo-angle)/TAU),value=angle+TAU*first;
    return value>=lo&&value<=hi?value:null;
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
    q4=lift(q4,limits[3]);q5=lift(q5,limits[4]);
    if(q4===null||q5===null)return [];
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
  function proximalDistanceRange(lengths,p,rlo,rhi,slo,shi,elo,ehi) {
    const [a,b]=lengths,[x,y,z]=p;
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
      for(const e of [elo,ehi,liftRange(0,elo,ehi),liftRange(PI,elo,ehi)]){
        if(e===null)continue;
        const s=Math.atan2(Y,X)-Math.atan2(b*Math.sin(e),a+b*Math.cos(e));
        add(slo,e);add(shi,e);add(liftRange(s,slo,shi),e);add(liftRange(s+PI,slo,shi),e);
      }
      for(const s of [slo,shi]){
        const e=Math.atan2(Y-a*Math.sin(s),X-a*Math.cos(s))-s;
        add(s,liftRange(e,elo,ehi));add(s,liftRange(e+PI,elo,ehi));
      }
      const cosine=(X*X+Y*Y-a*a-b*b)/(2*a*b);
      if(Math.abs(cosine)<=1){
        for(const angle of [Math.acos(cosine),-Math.acos(cosine)]){
          const e=liftRange(angle,elo,ehi);
          if(e!==null)add(liftRange(Math.atan2(Y,X)-Math.atan2(b*Math.sin(e),a+b*Math.cos(e)),slo,shi),e);
        }
      }
    }
    if(!minq||!maxq)throw Error("Reviewed proximal box produced no extrema.");
    return {min:Math.sqrt(min),max:Math.sqrt(max),minq,maxq};
  }
  function proximalCrossing(lengths,p,limits,lower,upper) {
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
    return recoverWrist(lengths,p,limits,angles,d);
  }
  function recoverWrist(lengths,p,limits,angles,d){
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
  function proximalPosition(lengths,p,limits) {
    // Free shoulder pitch and wrist are handled by the analytical two-stop model.
    if(!lengths[2]||[1,3,4].every(i=>unrestricted(limits[i])))return null;
    const rangeOf=pair=>unrestricted(pair)?[-PI,PI]:[pair[0]*DEG,pair[1]*DEG];
    const [rlo,rhi]=rangeOf(limits[0]),[slo,shi]=rangeOf(limits[1]),[elo,ehi]=rangeOf(limits[2]);
    const range=proximalDistanceRange(lengths,p,rlo,rhi,slo,shi,elo,ehi);
    const scale=Math.max(1,...lengths,Math.hypot(...p)),guard=1e-9*scale,c=lengths[2];
    if(range.min>c+guard||range.max<c-guard)return {decision:"NO",proof_status:"PROVED",
      sample_status:"NOT_USED",direction_count_used:0,
      reason:"Guarded proximal wrist-center distance exclusion",q:null,
      production_position_error:null,independent_position_error:null};
    let hit=proximalCrossing(lengths,p,limits,range.minq,range.maxq);
    if(!hit){
      const middle=(lo,hi)=>liftRange(0,lo,hi)??(lo+hi)/2;
      outer:for(const r of [rlo,middle(rlo,rhi),rhi])for(const s of [slo,middle(slo,shi),shi])
        for(const e of [elo,(elo+ehi)/2,ehi]){
          hit=proximalCrossing(lengths,p,limits,range.minq,[r,s,e]);
          if(hit)break outer;
        }
    }
    return hit?{decision:"YES",proof_status:"PROVED",sample_status:"NOT_USED",
      direction_count_used:0,reason:"Reviewed proximal distance crossing with dual FK verification",
      q:hit.q,production_position_error:hit.productionError,
      independent_position_error:hit.independentError}:null;
  }

  // A sufficient exclusion for the five-stop profile and subsets. H is the
  // signed horizontal projection of p; t=tan(q2/2), u=tan(q3/2).
  // All bounds below are outward. Coordinates are binary64 inputs, scaled
  // exactly to integers or left unresolved. Work in units of 10^-12 for
  // the half angle tangents. See docs/pointing_program/02C_URU.md.
  const U=1000000000000n, E0=131652497587n, E1=3171594802364n;
  const minI=(x,y)=>x<y?x:y,maxI=(x,y)=>x>y?x:y;
  function sqrtI(v){
    if(!v)return 0n;
    let x=1n<<BigInt(Math.ceil(v.toString(2).length/2));
    while(true){const y=(x+v/x)>>1n;if(y>=x)return x;x=y;}
  }
  function elbowSign(a,b,c){
    // A*u²+2B*u+C is strictly of one sign iff neither endpoint nor
    // an interior turning point can change that sign.
    const v=(a*E0+2n*b*U)*E0+c*U*U,w=(a*E1+2n*b*U)*E1+c*U*U;
    if(v>0n&&w>0n)return a*E0< -b*U&&-b*U<a*E1&&a*c<=b*b?0:1;
    if(v<0n&&w<0n)return a*E1< -b*U&&-b*U<a*E0&&a*c<=b*b?0:-1;
    return 0;
  }
  // For a surviving box take an interior (H,t), recover both yaw
  // lifts, then solve the elbow circle exactly. Only verified source
  // angles contribute positive evidence. A failed probe proves nothing.
  function boxWitness(l,p,s,H,t){
    const [a,b,c]=l,[x,y,z]=p,R=Math.hypot(x,y);
    const phi=Math.atan2(y,x),delta=R?Math.acos(Math.max(-1,Math.min(1,H/R))):0;
    const q2=lift(2*Math.atan(t),s[1]);if(q2===null)return null;
    for(const yaw of R?[phi+delta,phi-delta]:representatives(s[0])){
      const q1=lift(yaw,s[0]);if(q1===null)continue;
      const cr=Math.cos(q1),sr=Math.sin(q1);
      const X=x*cr+y*sr-a*Math.cos(q2),Y=-x*sr+y*cr,Z=-z-a*Math.sin(q2);
      const D=Math.hypot(X,Z);
      if(!D)continue;
      const cosine=(D*D+Y*Y+b*b-c*c)/(2*b*D);
      if(Math.abs(cosine)>1+1e-12)continue;
      const alpha=Math.atan2(Z,X)-q2,beta=Math.acos(Math.max(-1,Math.min(1,cosine)));
      for(const raw of [alpha+beta,alpha-beta]){
        const q3=lift(raw,s[2]);if(q3===null)continue;
        const h=a*Math.cos(q2)+b*Math.cos(q2+q3);
        const d=[x-cr*h,y-sr*h,z+a*Math.sin(q2)+b*Math.sin(q2+q3)];
        const hit=recoverWrist(l,p,s,[q1,q2,q3],d);
        if(hit)return hit;
      }
    }
    return null;
  }
  function excludeFiveBoxes(lengths,p,limits,budget=8192,probe=null){
    if(!fiveStopApplicable(lengths,limits)||!finite3(p))return null;
    const scaled=[...lengths,...p].map(x=>x*2**120);
    if(!scaled.every(Number.isInteger))return null;
    const [a,b,c,x,y,z]=scaled.map(BigInt),rho=x*x+y*y,P=rho+z*z;
    const maxProjection=X=>X>=0n&&3n*X*X>=y*y?sqrtI(rho)+1n:
      (X+sqrtI(3n*y*y)+2n)>>1n;
    const pad=(maxI(x,-x)+maxI(y,-y)+U-1n)/U;
    const stack=[[-maxProjection(-x)-pad,maxProjection(x)+pad,-2414213562374n,1732050807569n,0]];
    let boxes=0,distance=0,wrist=0,depth=0;
    while(stack.length&&boxes<budget){
      const [h0,h1,t0,t1,d]=stack.pop();boxes++;depth=Math.max(d,depth);
      const low=maxI(0n,rho-maxI(h0*h0,h1*h1));
      const high=rho-(h0<=0n&&h1>=0n?0n:minI(h0*h0,h1*h1));
      if(low>c*c){distance++;continue;}
      let pos=true,neg=true,cap=true;
      // The distance polynomial is affine in H. Its three Bernstein
      // coefficients in t each have a quadratic dependence on u.
      for(const [l,r] of [[t0,t0],[t0,t1],[t1,t1]]){
        const D=U*U+l*r,C=U*U-l*r,S=U*(l+r);
        for(const h of [h0,h1]){
          const g=C*h-S*z,j=-S*h-C*z;
          const k=(P+a*a+b*b-c*c)*D-2n*a*g,m=2n*b*(a*D-g);
          const sign=elbowSign(k-m,-2n*b*j,k+m);
          pos=pos&&sign===1;neg=neg&&sign===-1;
          // -c*axis_x = N/B. Positive denominator coefficients make
          // the ratios a convex enclosure on the whole pitch interval.
          if(cap){
            const N=2n*b*b*D-k,B=2n*b*D;
            cap=N>0n&&B>0n&&high*B*B*U<N*N*71796769724n&&
              (low*B*B+N*N)*U>c*c*B*B*933012701893n;
          }
        }
      }
      if(pos||neg){distance++;continue;}
      if(cap){wrist++;continue;}
      if(probe&&d%2===0&&probe(Number(h0+h1)/2**121,Number(t0+t1)/(2*Number(U))))return null;
      if((h1-h0<=1n&&t1-t0<=1n)||d>=70)return null;
      if(h1-h0>1n&&(t1-t0<=1n||(h1-h0)*U>(t1-t0)*a)){
        const mid=(h0+h1)>>1n;stack.push([h0,mid,t0,t1,d+1],[mid,h1,t0,t1,d+1]);
      }else{
        const mid=(t0+t1)>>1n;stack.push([h0,h1,t0,mid,d+1],[h0,h1,mid,t1,d+1]);
      }
    }
    if(stack.length||2*(distance+wrist)!==boxes+1)return null;
    return {method:"integer_half_angle_boxes_v1",boxes,distance,wrist,depth};
  }


  // Use the published decimal coordinates for an authored radial contact.
  // This resolves both a rounded-off equality and the adjacent outside value.
  function radialOutside(lengths,p,r,lo,hi,locked){
    if(Math.min(Math.abs(r-lo),Math.abs(r-hi))>32*Number.EPSILON*hi)return r<lo||r>hi;
    const parts=[...lengths,...p].map(n=>{
      const [d,e="0"]=String(n).split("e");
      return [BigInt(d.replace(".","")),(d.split(".")[1]||"").length-Number(e)];
    });
    const k=Math.max(0,...parts.map(v=>v[1])),abs=n=>n<0n?-n:n;
    const [a,b,c,x,y,z]=parts.map(([n,j])=>n*10n**BigInt(k-j));
    const lower=locked?minI(abs(a-b-c),abs(a-abs(b-c))):
      maxI(0n,2n*maxI(a,maxI(b,c))-(a+b+c));
    const s=x*x+y*y+z*z;
    return s<lower*lower||s>(a+b+c)**2n;
  }

  // If sin(q3) and sin(q5) have the same sign, the cross term is
  // nonpositive. The remaining upper bound is convex in cos(q3).
  // Opposite signs analogously give a concave lower bound.
  function signedElbowExclusion([a,b,c],limits,rho){
    const side=v=>!v?0:v[0]>=180*Math.floor(v[0]/180)&&
      v[1]<=180*(Math.floor(v[0]/180)+1)?(Math.floor(v[0]/180)%2===0?1:-1):0;
    const sign=side(limits[2])*side(limits[4]);
    if(!sign||!c)return false;
    const [u,v]=limits[2];
    const bound=q=>{
      const x=Math.cos(q*DEG);
      return a*a+b*b+c*c+2*a*b*x+sign*2*c*Math.abs(b+a*x);
    };
    const margin=2048*Number.EPSILON*(a+b+c)**2;
    return sign>0?rho*rho>Math.max(bound(u),bound(v))+margin:
      rho*rho<Math.min(bound(u),bound(v))-margin;
  }

  // With q5 fixed at zero and free shoulder pitch, a feasible q4
  // interval can end at a wrist stop, an elbow radial contact, or a
  // shoulder-yaw projection extremum. Probe these events as witnesses.
  function zeroPitchWitness(l,p,s){
    const [a,b,c]=l,[x,y,z]=p;
    if(!c||!unrestricted(s[1])||!s[4]||s[4][0]!==s[4][1]||s[4][0]%360!==0)return null;
    const knots=representatives(s[3],[0,PI,-PI]),bearing=Math.atan2(y,x);
    for(const q of representatives(s[0],[bearing-PI/2,bearing+PI/2])){
      const t=Math.asin(Math.max(-1,Math.min(1,(y*Math.cos(q)-x*Math.sin(q))/c)));
      knots.push(t,PI-t);
    }
    for(const q of representatives(s[2],[0,PI,-PI])){
      const X=Math.cos(q),den=2*c*(b+a*X);
      if(!den)continue;
      const Y=(x*x+y*y+z*z-a*a-b*b-c*c-2*a*b*X)/den;
      const t=Math.acos(Math.max(-1,Math.min(1,Y)));
      knots.push(t,-t);
    }
    // Midpoints handle a nearly tangent event rounded just beyond a stop.
    const angles=[...new Set(knots.map(q=>(q%TAU+TAU)%TAU))].sort((x,y)=>x-y);
    for(let i=0;i<angles.length;i++)knots.push((angles[i]+(angles[i+1]??angles[0]+TAU))/2);
    for(const q of knots){
      const hit=fixedWristCandidates(l,p,s,q,0)[0];
      if(hit)return hit;
    }
    return null;
  }
  function supplementalWitness(l,p,s){
    if(s[4]&&s[4][0]===s[4][1]&&s[4][0]%360===0)return zeroPitchWitness(l,p,s);
    if(!l[2]||[1,3,4].every(i=>unrestricted(s[i])))return null;
    // A deterministic sweep only proposes elbow roots. It cannot exclude
    // any target. The full source checks are applied to each candidate.
    const [x,y,z]=p,[a,b,c]=l,span=s.slice(0,3).map(pair=>pair||[-180,180]);
    const angle=(i,k)=>(span[i][0]+(span[i][1]-span[i][0])*k)*DEG;
    for(let j=0;j<=8;j++){
      const r=angle(0,j/8),H=x*Math.cos(r)+y*Math.sin(r);
      for(let k=0;k<=8;k++){
        const hit=boxWitness(l,p,s,H,Math.tan(angle(1,k/8)/2));
        if(hit)return hit;
        // Complement narrow shoulder intervals by fixing the elbow
        // and solving the shoulder circle about the yaw plane.
        const e=angle(2,k/8),u=a+b*Math.cos(e),v=b*Math.sin(e);
        const w=Math.hypot(u,v),R=Math.hypot(H,z);
        if(!w||!R)continue;
        const cos=(x*x+y*y+z*z+w*w-c*c)/(2*w*R);
        if(Math.abs(cos)>1+1e-12)continue;
        const beta=Math.acos(Math.max(-1,Math.min(1,cos)));
        const mid=Math.atan2(-z,H)-Math.atan2(v,u);
        for(const raw of [mid-beta,mid+beta]){
          const q=lift(raw,s[1]);if(q===null)continue;
          const h=a*Math.cos(q)+b*Math.cos(q+e);
          const d=[x-h*Math.cos(r),y-h*Math.sin(r),z+a*Math.sin(q)+b*Math.sin(q+e)];
          const result=recoverWrist(l,p,s,[r,q,e],d);
          if(result)return result;
        }
      }
    }
    return null;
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
    // A computed FK point may lie a few ulps across an exact contact.
    // Authored decimals still get the strict adjacent-outside exclusion.
    const outside=(lo,hi,locked)=>options.inputProvenance==="computed"
      ?rho<lo-64*Number.EPSILON*hi||rho>hi+64*Number.EPSILON*hi
      :radialOutside(lengths,p,rho,lo,hi,locked);
    if(shell.status==="EXACT"){
      const [lo,hi]=shell.intervals[0];
      if(outside(lo,hi,true)){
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
    const lock=lockedPitchPosition(lengths,p,limits);
    if(lock)return Object.freeze(lock);
    const band=pitchBand(lengths,limits);
    if(band){
      const result=widerPitchWitness(lengths,p,limits,band);
      if(result)return Object.freeze(result);
    }
    const outer=lengths[0]+lengths[1]+lengths[2];
    const inner=Math.max(0,2*Math.max(...lengths)-outer);
    if(outside(inner,outer,false))return Object.freeze({decision:"NO",proof_status:"PROVED",
      sample_status:"NOT_USED",direction_count_used:0,reason:"Outside ideal reach",
      q:null,production_position_error:null,independent_position_error:null});
    if(signedElbowExclusion(lengths,limits,rho))return Object.freeze({
      decision:"NO",proof_status:"PROVED",sample_status:"NOT_USED",direction_count_used:0,
      reason:"Elbow and pitch signs exclude this radius",q:null,
      production_position_error:null,independent_position_error:null});
    const reviewed=proximalPosition(lengths,p,limits);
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
    let candidate=null;
    const enclosure=excludeFiveBoxes(lengths,p,limits,options.maxBoxes??8192,
      (H,t)=>(candidate=boxWitness(lengths,p,limits,H,t)));
    if(candidate)return Object.freeze({decision:"YES",q:candidate.q,proof_status:"PROVED",
      production_position_error:candidate.productionError,independent_position_error:candidate.independentError,
      sample_status:"NOT_USED",direction_count_used:0,reason:"Verified elbow root inside a surviving shoulder box"});
    if(enclosure)return Object.freeze({decision:"NO",proof_status:"PROVED",
      sample_status:"NOT_USED",direction_count_used:0,enclosure,
      reason:"All shoulder boxes exclude distance closure or both wrist branches",
      production_position_error:null,independent_position_error:null,q:null});
    const extra=supplementalWitness(lengths,p,limits);
    if(extra)return Object.freeze({decision:"YES",q:extra.q,proof_status:"NOT_PROVED",
      production_position_error:extra.productionError,independent_position_error:extra.independentError,
      sample_status:"OBSERVED",direction_count_used:0,reason:"Verified joint-domain witness"});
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
    if(H<=c || (Math.sqrt(3)*point[0]-Math.abs(point[1]))/2<c)
      return Object.freeze({applicable:true,full_pointing:"NO",missing_direction:null,
        reason:"The required wrist disk extends outside the available yaw sectors"});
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
  return Object.freeze({radialShell,pitchBand,pitchDescriptor,decimalIntegers,anyTurn,lift,
    excludeFiveBoxes,decide,makeProbe,fixedWristCandidates,
    fiveStopApplicable,fiveStopFullExclusion,independentPosition});
});
