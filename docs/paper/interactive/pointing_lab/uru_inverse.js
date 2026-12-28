/* URU point requests. Coordinates are world XYZ, physical stops are closed
 * unwrapped degrees, and the returned witness is in unwrapped radians.
 * An admissible direction does not imply a continuous motion. */
(function (root, factory) {
  "use strict";
  const api = factory();
  if (typeof module !== "undefined" && module.exports) module.exports = api;
  else root.UruInverse = api;
})(typeof globalThis !== "undefined" ? globalThis : this, function () {
  "use strict";
  const PI = Math.PI, TAU = 2 * PI, DEG = PI / 180;
  const eps = Number.EPSILON, trigGuard = 64 * eps;

  function finite3(v) {
    return v && v.length === 3 && Number.isFinite(v[0]) &&
      Number.isFinite(v[1]) && Number.isFinite(v[2]);
  }

  // Exact decimal gaps for an authored unit vector at a nearly tangent
  // proximal triangle. Preserve thin triangles by converting the differences
  // to floating point only AFTER the sign test, including a tiny positive c.
  function contactGaps(lengths, p, d) {
    const parts = [...lengths, ...p, ...d].map(value => {
      const [digits, exponent = "0"] = String(value).split("e");
      return [BigInt(digits.replace(".", "")),
        (digits.split(".")[1] || "").length - Number(exponent)];
    });
    const pow = Math.max(0, ...parts.map(item => item[1]));
    const s = 10n ** BigInt(pow);
    const [a,b,c,x,y,z,u,v,w] = parts.map(([n,k]) => n * 10n ** BigInt(pow-k));
    if (u*u+v*v+w*w !== s*s && c !== 0n) return null;
    const X=x*s-c*u, Y=y*s-c*v, Z=z*s-c*w, squared=X*X+Y*Y+Z*Z;
    const inner=squared-(a-b)**2n*s*s, outer=(a+b)**2n*s*s-squared;
    if (inner < 0n || outer < 0n) return {outside:true};
    const gap = num => Number(num.toString() + "e-" + 4 * pow);
    return {inner:gap(inner), outer:gap(outer), axis:X===0n && Y===0n};
  }

  function exactWristXY(c, p, d) {
    const parts=[c,p[0],p[1],d[0],d[1]].map(value=>{
      const [digits,exponent="0"]=String(value).split("e");
      return [BigInt(digits.replace(".","")),
        (digits.split(".")[1]||"").length-Number(exponent)];
    });
    const power=Math.max(0,...parts.map(item=>item[1])),scale=10n**BigInt(power);
    const [C,X,Y,U,V]=parts.map(([n,k])=>n*10n**BigInt(power-k));
    return {x:X*scale-C*U,y:Y*scale-C*V};
  }

  // The reviewed authored-decimal control has a closed ±45° yaw sector.
  // Compare its bearing before binary64 subtraction and force the exact
  // endpoint angle at equality.  No angular allowance is introduced.
  function authoredYaw45(pair, sheet, wrist) {
    if (!pair || pair[1]-pair[0]!==90) return null;
    const turns=Math.round((pair[0]+45)/360);
    if (pair[0]!==360*turns-45 || pair[1]!==360*turns+45) return null;
    const x=sheet ? -wrist.x : wrist.x, y=sheet ? -wrist.y : wrist.y;
    if (x<0n || y>x || y< -x) return {admissible:false,angle:null};
    if (y===x) return {admissible:true,angle:pair[1]*DEG};
    if (y===-x) return {admissible:true,angle:pair[0]*DEG};
    return {admissible:true,angle:null};
  }

  // Direct composition of z,y,y,z,y rotations for an independent FK check.
  function forward(lengths, q) {
    let ex=[1,0,0], ey=[0,1,0], ez=[0,0,1];
    const points=[[0,0,0]];
    for (let i=0; i<5; i++) {
      const co=Math.cos(q[i]), si=Math.sin(q[i]);
      const zAxis = i===0 || i===3, tangent=zAxis ? ey : ez;
      const sign=zAxis ? 1 : -1;
      const nextX=ex.map((v,j)=>co*v+sign*si*tangent[j]);
      const nextT=tangent.map((v,j)=>co*v-sign*si*ex[j]);
      ex=nextX;
      if (zAxis) ey=nextT; else ez=nextT;
      if (i===1 || i===2 || i===4) {
        const p=points[points.length-1];
        points.push(p.map((v,j)=>v+lengths[points.length-1]*ex[j]));
      }
    }
    return {points, direction:ex};
  }

  function failure(status, reason) {
    return {status, q:null, points:null, residual:null,
      positionError:null, directionError:null, reason};
  }

  function compile(lengths, limits, sample, options={}) {
    if (!finite3(lengths) || lengths[0]<=0 || lengths[1]<=0 || lengths[2]<0 ||
        !Number.isFinite(lengths[0]+lengths[1]+lengths[2])) {
      throw new RangeError("Use finite lengths a,b > 0 and c >= 0.");
    }
    if (!Array.isArray(limits) || limits.length!==5) {
      throw new RangeError("Specify five physical joint domains.");
    }
    const [a,b,c] = lengths, scale=a+b+c;
    const lower=[], upper=[], free=[];
    for (const pair of limits) {
      if (pair !== null && (!Array.isArray(pair) || pair.length!==2 ||
          !Number.isFinite(pair[0]) || !Number.isFinite(pair[1]) || pair[0]>pair[1])) {
        throw new RangeError("Use null or a closed ordered interval in degrees.");
      }
      lower.push(pair===null ? -Infinity : pair[0]*DEG);
      upper.push(pair===null ? Infinity : pair[1]*DEG);
      free.push(pair===null || pair[1]-pair[0]>=360);
    }
    const inner2=(a-b)*(a-b), outer2=(a+b)*(a+b);
    const guard=trigGuard*scale*scale;
    let uncertain=false;

    // No angular slack is added to a physical stop. A near miss can prevent
    // a definitive exclusion but never widen an interval for acceptance.
    function lift(angle, i) {
      const lo=lower[i], hi=upper[i];
      if ((sample && free[i]) || (angle>=lo && angle<=hi)) return angle;
      const k=Math.round(((angle<lo ? lo : hi)-angle)/TAU);
      const y=angle+TAU*k;
      if (y>=lo && y<=hi) return y;
      const z=y<lo ? y+TAU : y-TAU;
      if (z>=lo && z<=hi) return z;
      if (!sample && Math.min(Math.abs(y-lo), Math.abs(y-hi),
          Math.abs(z-lo), Math.abs(z-hi)) <= trigGuard*(1+Math.abs(y))) uncertain=true;
      return NaN;
    }

    function representative(i) {
      return lower[i]<=0 && upper[i]>=0 ? 0 : 0.5*lower[i]+0.5*upper[i];
    }

    function finish(q, x,y,z, dx,dy,dz) {
      const {points,direction}=forward(lengths, q);
      const [X,Y,Z]=points[3], [u,v,w]=direction;
      const pe=Math.hypot(X-x,Y-y,Z-z), de=Math.hypot(u-dx,v-dy,w-dz);
      if (!(pe<=2e-10*scale && de<=2e-10) ||
          !q.every((v,j)=>v>=lower[j] && v<=upper[j])) {
        uncertain=true;
        return null;
      }
      return {status:"YES", q, points, direction, positionError:pe, directionError:de,
        residual:Math.max(pe,de), reason:"Physical lift verified by forward kinematics"};
    }

    // Use two shoulder sheets, both elbow signs, and two wrist sheets.
    // The sample path is allocation free for regular points. It is only a
    // mesh probe. A false probe can include a singular unresolved request.
    return function probe(x,y,z, dx,dy,dz, authored) {
      uncertain=false;
      const X=x-c*dx, Y=y-c*dy, Z=z-c*dz;
      const H2=X*X+Y*Y, R2=H2+Z*Z;
      let inner=R2-inner2, outer=outer2-R2;
      if (inner < -guard || outer < -guard) return sample ? false :
        failure("NO","Wrist outside the ideal proximal shell");
      const H=Math.sqrt(H2);
      let axis=H===0;
      if (sample) {
        if (inner<0) inner=0;
        if (outer<0) outer=0;
      } else if (inner<=guard || outer<=guard || H<=trigGuard*scale) {
        const exact=contactGaps(lengths, [x,y,z], authored?.d||authored);
        if (exact && exact.outside) return failure("NO","Wrist outside the ideal proximal shell");
        if (exact) {
          inner=exact.inner;
          outer=exact.outer;
          axis=exact.axis;
          if (!axis && H===0) return failure("UNKNOWN","Wrist bearing unresolved");
        } else if (inner<=guard || outer<=guard) {
          return failure("UNKNOWN","Rounded direction at a proximal contact");
        }
      }
      if (!sample && (!Number.isFinite(inner+outer) || !(a*b>0))) {
        return failure("UNKNOWN","Geometry outside numerical range");
      }
      const folded=axis && a===b && inner===0;
      if (!sample && (axis || H<=trigGuard*scale || inner<=guard || outer<=guard)) uncertain=true;
      const azimuth=axis ? representative(0) : Math.atan2(Y,X);
      const cos3=(inner-outer)/(4*a*b);
      const sin3=Math.sqrt(inner)*Math.sqrt(outer)/(2*a*b);
      const elbow=Math.atan2(sin3,cos3);
      const shoulderOffset=Math.atan2(b*sin3, (inner+(a-b)*(2*a))/(2*a));
      const exactBearing=options.inputProvenance==="authored-decimal"&&authored?.p
        ? exactWristXY(c,authored.p,authored.d) : null;
      for (let sheet=0; sheet<2; sheet++) {
        let bearing=axis ? (sheet ? Math.atan2(dy,dx) : azimuth) : azimuth+sheet*PI;
        const yawAdmission=exactBearing&&!axis
          ? authoredYaw45(limits[0],sheet,exactBearing) : null;
        if (yawAdmission&&!yawAdmission.admissible) continue;
        if (yawAdmission?.angle!==null&&yawAdmission?.angle!==undefined)
          bearing=yawAdmission.angle;
        const q1=lift(bearing,0);
        if (!Number.isFinite(q1)) continue;
        const h=sheet ? -H : H;
        const ca=axis ? Math.cos(q1) : X/h, sa=axis ? Math.sin(q1) : Y/h;
        const radial=ca*dx+sa*dy, tangent=-sa*dx+ca*dy;
        const aim=Math.atan2(-Z,h);
        for (let sign=1; sign>=-1; sign-=2) {
          const e=sign*elbow;
          const q3=lift(e,2);
          if (!Number.isFinite(q3)) continue;
          const pitch=folded ? representative(1) : aim-sign*shoulderOffset;
          const q2=lift(pitch,1);
          if (!Number.isFinite(q2)) continue;
          if (sample && free[3] && free[4]) return true;
          const cp=Math.cos(pitch+e), sp=Math.sin(pitch+e);
          const vx=cp*radial-sp*dz, vz=sp*radial+cp*dz;
          const horizontal=Math.sqrt(vx*vx+tangent*tangent);
          const pole=horizontal<=trigGuard;
          if (!sample && pole) uncertain=true;
          const u=pole ? representative(3) : Math.atan2(tangent,vx);
          const t=Math.atan2(-vz,horizontal);
          for (let wrist=0; wrist<2; wrist++) {
            const q4=lift(wrist ? u+PI : u,3);
            if (!Number.isFinite(q4)) continue;
            const q5=lift(wrist ? PI-t : t,4);
            if (!Number.isFinite(q5)) continue;
            if (sample) return true;
            const result=finish([q1,q2,q3,q4,q5],x,y,z,dx,dy,dz);
            if (result) return result;
          }
        }
      }
      if (sample) return false;
      return uncertain ? failure("UNKNOWN","Singular branch or unresolved stop contact") :
        failure("NO","Every regular inverse branch violates a physical stop");
    };
  }

  function solve(lengths, p, d, limits, options={}) {
    if (!finite3(p) || !finite3(d)) throw new RangeError("Expected finite target and direction");
    const norm=Math.hypot(...d);
    if (Math.abs(norm-1)>2e-12) throw new RangeError("Expected a unit direction");
    const target=options.inputProvenance==="derived-cardinal"
      ? p.map(value=>Math.abs(value)<=64*eps*Math.max(1,...p.map(Math.abs))?0:value)
      : p;
    const direction=d.map(value=>value/norm);
    return compile(lengths,limits,false,options)(
      target[0],target[1],target[2],direction[0],direction[1],direction[2],
      {p:target,d:direction});
  }
  function makeProbe(lengths,limits) {
    return compile(lengths,limits,true);
  }
  return Object.freeze({solve, makeProbe, forward});
});
