/* Axial RRS exact geometry, constructive physical IK, and zero-area pointing sections. */
(function (root) {
  "use strict";

  const S=root.PointingFamiliesSource, TAU=2*Math.PI;
  const EPS=64*Number.EPSILON, GUARD=8*EPS;
  const X=[1,0,0], Y=[0,1,0], Z=[0,0,1];

  function input(lengths,p) {
    const [a,b,c]=lengths;
    if (lengths.length!==3 || !lengths.every(Number.isFinite) || !(a>=0 && b>0 && c>=0)
        || p.length!==3 || !p.every(Number.isFinite)) {
      throw new RangeError("RRS expects three finite coordinates and finite a ≥ 0, b > 0, c ≥ 0");
    }
    const scale=Math.max(...lengths,...p.map(Math.abs));
    const g=lengths.map(x=>x/scale), t=p.map(x=>x/scale);
    return {a:g[0],b:g[1],c:g[2],p:t,scale,r:Math.hypot(t[0],t[1])};
  }

  function angle(x) {
    const y=x%TAU;
    return y<0?y+TAU:y;
  }

  function rz([x,y,z],theta) {
    const c=Math.cos(theta),s=Math.sin(theta);
    return [c*x-s*y,s*x+c*y,z];
  }

  function ry([x,y,z],theta) {
    const c=Math.cos(theta),s=Math.sin(theta);
    return [c*x+s*z,y,-s*x+c*z];
  }

  function heading(v) {
    const n=Math.hypot(...v);
    if (v.length!==3 || !Number.isFinite(n) || n<=0) {
      throw new RangeError("RRS pointing direction must be finite and nonzero");
    }
    return v.map(x=>x/n);
  }

  function wrist(a,b,q1,q2) {
    return rz([a+b*Math.cos(q2),0,-b*Math.sin(q2)],q1);
  }

  function meridionalExtrema({a,b,p,r}) {
    const z=p[2], az=Math.atan2(p[1],p[0]);
    const dm=Math.hypot(r-a,z), dp=Math.hypot(r+a,z);
    const lm=Math.abs(dm-b), lp=Math.abs(dp-b);
    return {
      min:Math.min(lm,lp), max:dp+b,
      near:lm<=lp?[az,Math.atan2(-z,r-a)]:[az+Math.PI,Math.atan2(-z,-r-a)],
      far:[az+Math.PI,Math.atan2(z,r+a)]
    };
  }

  function positionExtrema(lengths,p) {
    const g=input(lengths,p), e=meridionalExtrema(g);
    return {min:e.min*g.scale,max:e.max*g.scale,near:e.near,far:e.far,
      reachMargin:Math.min(g.c-e.min,e.max-g.c)*g.scale};
  }

  // Near constraints evaluate exact rational arithmetic on the decimal
  // representations of the inputs. All positive decimal denominators are
  // removed with one common power of ten. No approximate square root is needed.
  function integers(xs) {
    const entries=xs.map(x=>{
      const [base,exponent="0"]=String(x).split("e"), [u,v=""]=base.split(".");
      return [BigInt(u+v),Number(exponent)-v.length];
    });
    const k=Math.min(...entries.map(row=>row[1]));
    return entries.map(([n,e])=>n*10n**BigInt(e-k));
  }

  const sign=v=>v===0n?0:v>0n?1:-1;
  function circleDistanceSign(a,s,z2,radius,side) {
    const delta=s+z2+a*a-radius*radius;
    if (s===0n || a===0n) return sign(delta);
    if (!delta || sign(delta)===side) return side;
    return sign(delta)*sign(delta*delta-4n*a*a*s);
  }

  function reachableAtEquality(lengths,p) {
    const [a,b,c,x,y,z]=integers([...lengths,...p]), s=x*x+y*y, z2=z*z, low=b>c?b-c:0n;
    const reachesOneCircle=[-1,1].some(side=>circleDistanceSign(a,s,z2,low,side)>=0
      && circleDistanceSign(a,s,z2,b+c,side)<=0);
    return reachesOneCircle && (c<=b || circleDistanceSign(a,s,z2,c-b,1)>=0);
  }

  function fullWorkspace(lengths) {
    input(lengths,[0,0,0]);
    return workspaceGeometry(lengths);
  }

  function workspaceGeometry([a,b,c]) {
    if (c===0) return {kind:"surface",dimension:2,points:[],majorRadius:a,minorRadius:b};
    if (a===0 && b===c) return {kind:"singleton",dimension:0,points:[[0,0,0]]};
    return {kind:"empty",dimension:null,points:[]};
  }

  function classify(lengths,p) {
    const g=input(lengths,p), e=meridionalExtrema(g), reach=Math.min(g.c-e.min,e.max-g.c);
    const workspace=workspaceGeometry(lengths);
    const touching=Math.abs(reach)<=GUARD;
    const reachable=touching?reachableAtEquality(lengths,p):reach>0;
    const full=reachable && (workspace.kind==="surface"
      || (workspace.kind==="singleton" && p.every(x=>x===0)));
    const kind=full?"FULL":reachable?"PARTIAL":
      (g.c===0 && touching)?"UNKNOWN":"NONE";
    return {kind,method:kind==="UNKNOWN"?"UNKNOWN":"ANALYTICAL_CLOSED_FORM",margin:null,strictMargin:null,
      reachMargin:(reachable?Math.max(0,reach):Math.min(0,reach))*g.scale,
      reachable,contact:touching,workspaceKind:workspace.kind,workspaceDimension:workspace.dimension};
  }

  function direction(lengths,p,requested) {
    const g=input(lengths,p), d=heading(requested), w=S.sub(g.p,S.scale(d,g.c));
    const r=Math.hypot(w[0],w[1]), z=w[2], az=Math.atan2(w[1],w[0]);
    const branches=[{rad:r,q1:az},{rad:-r,q1:az+Math.PI}].map(branch=>({
      ...branch, error:Math.abs(Math.hypot(branch.rad-g.a,z)-g.b)
    })).sort((a,b)=>a.error-b.error);
    const miss=branches[0].error;
    const failed=(feasible)=>({feasible,q:null,contact:false,singular:false,
      margin:-miss*g.scale,residual:miss*g.scale,certainty:feasible===false?"excluded":"unresolved"});
    if (miss>GUARD) return failed(false);
    if (g.c===0) {
      const kind=classify(lengths,p).kind;
      if (kind!=="FULL") return failed(kind==="NONE"?false:null);
    }
    for (const {rad,q1,error} of branches) {
      if (error>EPS) break;
      const q2=Math.atan2(-z,rad-g.a), local=ry(rz(d,-q1),-q2), h=Math.hypot(local[0],local[1]);
      // With q4=π/2 the wrist chart is regular. Solve for α and γ from
      // (−sin α sin γ, cos α sin γ, −cos γ) = the local pointing vector.
      const q=[q1,q2,Math.atan2(local[1],local[0])-Math.PI/2,Math.PI/2,Math.atan2(h,-local[2])];
      const fk=S.fk("G",lengths.map(x=>x/g.scale),q);
      const deltaP=S.norm(S.sub(fk.position,g.p)), deltaD=S.norm(S.sub(fk.direction,d));
      if (deltaP>GUARD || deltaD>GUARD) continue;
      const tz=rz([-g.b*Math.sin(q2),0,-g.b*Math.cos(q2)],q1);
      const proximalRank=r>EPS?2:1;
      const tangential=Math.max(Math.abs(S.dot(d,[-w[1],w[0],0])),Math.abs(S.dot(d,tz)));
      const positionRank=g.c===0?proximalRank:tangential>EPS?3:2;
      return {feasible:true,q,d,contact:true,singular:positionRank<3||proximalRank<2,
        margin:0,residual:deltaP*g.scale,directionResidual:deltaD,
        signedRadius:rad*g.scale,positionRank,taskRank:proximalRank+2,certainty:"verified_equality"};
    }
    return failed(null);
  }

  function witness(lengths,p) {
    if (classify(lengths,p).kind==="NONE") return null;
    const g=input(lengths,p), {near,far}=meridionalExtrema(g);
    if (!g.c) {
      const hit=direction(lengths,p,X);
      return hit.feasible?hit:null;
    }
    const at=(t)=>wrist(g.a,g.b,...near.map((v,i)=>v+(far[i]-v)*t));
    let lo=0, hi=1;
    // A straight path in the joint torus joins the extrema. The scalar
    // distance is continuous, and bracketing does not assume monotonicity.
    for (let i=0;i<64;i++) {
      const mid=(lo+hi)/2;
      if (S.norm(S.sub(g.p,at(mid)))<g.c) lo=mid;
      else hi=mid;
    }
    for (const t of [(lo+hi)/2,0,1]) {
      const delta=S.sub(g.p,at(t));
      if (S.norm(delta)===0) continue;
      const hit=direction(lengths,p,delta);
      if (hit.feasible) return hit;
    }
    return null;
  }

  function missingHeading(lengths,p) {
    if (classify(lengths,p).kind==="FULL") return null;
    const az=Math.atan2(p[1],p[0]);
    // Five distinct R values on a horizontal latitude suffice by the monic
    // quartic argument when p is off-axis. Inclinations cover the axial case.
    const candidates=[X,Y,Z,[-1,0,0],[0,0,-1],
      ...Array.from({length:5},(_,i)=>rz(X,az+i*Math.PI/4)),
      ...[-.5,0,.5].map(t=>[Math.sqrt(1-t*t),0,t])];
    return candidates.find(d=>direction(lengths,p,d).feasible===false)??null;
  }

  function polynomial(coeff,x) {
    return coeff.reduceRight((sum,y)=>sum*x+y,0);
  }

  function unique(nums,tolerance=8*EPS) {
    return nums.sort((a,b)=>a-b).filter((v,i,a)=>!i || v-a[i-1]>tolerance);
  }

  function unitRoots(coeff, uncertainty) {
    const p=[...coeff];
    while (p.length && p.at(-1)===0) p.pop();
    if (p.length<2) return [];
    const scale=Math.max(...p.map(Math.abs));
    const q=p.map(x=>x/scale);
    const derivative=unitRoots(q.slice(1).map((v,i)=>v*(i+1)),{nearDouble:false});
    const splits=unique([-1,...derivative,1]);
    const nearZero=x=>Math.abs(polynomial(q,x))<=EPS;
    const roots=splits.filter(nearZero);
    for (let i=1;i<splits.length;i++) {
      let lo=splits[i-1], hi=splits[i];
      const left=Math.sign(polynomial(q,lo)), right=Math.sign(polynomial(q,hi));
      if (!left || !right || left===right) continue;
      if (nearZero(lo) || nearZero(hi)) {
        // The brackets can split a roundoff-sized extremum into a spurious
        // pair of roots. Keep its verified contact as a numerical witness and
        // report unresolved multiplicity.
        uncertainty.nearDouble=true;
        continue;
      }
      for (let j=0;j<54;j++) {
        const m=(hi+lo)/2, s=Math.sign(polynomial(q,m));
        if (!s) {lo=hi=m; break;}
        if (s===left) lo=m; else hi=m;
      }
      roots.push((lo+hi)/2);
    }
    return roots;
  }

  function trigRoots([a,b,c,d,e], uncertainty={nearDouble:false}) {
    const quartic=(B,C)=>[a+B+d,2*C+4*e,2*a-6*d,2*C-4*e,a-B+d];
    const phases=[...unitRoots(quartic(b,c),uncertainty).map(x=>angle(2*Math.atan(x))),
      ...unitRoots(quartic(-b,-c),uncertainty).map(x=>angle(Math.PI+2*Math.atan(x)))];
    return unique(phases.map(t=>TAU-t<8*EPS?0:t));
  }

  function directionAt(lambda,beta) {
    const s=Math.sin(beta);
    return [Math.cos(lambda)*s,Math.sin(lambda)*s,Math.cos(beta)];
  }

  function sectionSymmetry(lengths,p,lambda) {
    const [a,b,c]=lengths, [x,y,z]=p;
    if (z!==0) return null;
    const phase=angle(angle(lambda)-angle(Math.atan2(y,x)));
    const [A,B,C,I,J]=integers([a,b,c,x,y]), r2=I*I+J*J;
    if (!a) {
      return (phase===Math.PI/2 || phase===3*Math.PI/2) && r2+C*C===B*B?"full":null;
    }
    if (b!==c || r2!==A*A) return null;
    // Here T = 4 b² (h²-a²) sin²(beta). An aligned plane has all
    // directions. Any other plane has exactly the two polar contacts.
    return phase===0 || phase===Math.PI?"full":"poles";
  }

  function sectionResult(status,roots=[],unresolved=[]) {
    const intervals=status==="full"?[[0,TAU]]:[];
    const edges=[0,...roots.filter(x=>x>0 && x<TAU),TAU];
    const blocked=status==="full"||unresolved.length?[]:edges.slice(1).map((hi,i)=>[edges[i],hi]);
    return {status,intervals,blocked,singletons:roots,contacts:roots,unresolved,
      constantContact:status==="full",measure:intervals.length?TAU:0,
      upperMeasure:intervals.length||unresolved.length?TAU:0,samples:[],
      method:"Analytical RRS equality section",continuous:!unresolved.length,
      exactSection:!unresolved.length};
  }

  function polishEquality(g,lambda,beta,side) {
    // The quartic can lose digits where its two factors nearly meet at R=0.
    // Refine on the original signed-radius distance without expanding it.
    const along=[Math.cos(lambda),Math.sin(lambda),0];
    let t=beta;
    for (let i=0;i<6;i++) {
      const d=directionAt(lambda,t), w=S.sub(g.p,S.scale(d,g.c));
      const r=Math.hypot(w[0],w[1]), dr=side*r-g.a, distance=Math.hypot(dr,w[2]);
      const residual=distance-g.b;
      if (Math.abs(residual)<=EPS) return angle(t);
      if (r<EPS || !distance) return null;
      const dw=S.add(S.scale(along,-g.c*Math.cos(t)),S.scale(Z,g.c*Math.sin(t)));
      const radialSpeed=(w[0]*dw[0]+w[1]*dw[1])/r;
      const slope=(side*dr*radialSpeed+w[2]*dw[2])/distance;
      if (Math.abs(slope)<=EPS) return null;
      t-=residual/slope;
      if (Math.abs(t-beta)>1e-5) return null;
    }
    return null;
  }

  function section(lengths,p,lambda) {
    const g=input(lengths,p), {a,b,c,r}=g, [x,y,z]=g.p;
    const kind=classify(lengths,p).kind;
    if (kind==="NONE") return sectionResult("none");
    if (kind==="UNKNOWN") return sectionResult("unknown",[],[[0,TAU]]);
    const symmetry=sectionSymmetry(lengths,p,lambda);
    if (kind==="FULL" || symmetry==="full") return sectionResult("full");
    if (symmetry==="poles") return sectionResult("partial",[0,Math.PI]);
    const h=x*Math.cos(lambda)+y*Math.sin(lambda);
    const A=r*r+z*z+c*c+a*a-b*b, B=-2*c*z, C=-2*c*h;
    // Factor a=0 before root isolation. T is a square in this case.
    const terms=a===0?[A,B,C,0,0]:[
      A*A+(B*B+C*C)/2-4*a*a*(r*r+c*c/2), 2*A*B,
      2*A*C+8*a*a*c*h, (B*B-C*C)/2+2*a*a*c*c, B*C
    ];
    if (Math.max(...terms.map(Math.abs))<=GUARD) return sectionResult("unknown",[],[[0,TAU]]);
    const uncertainty={nearDouble:false};
    const candidates=trigRoots(terms,uncertainty), roots=[];
    let unknown=uncertainty.nearDouble;
    for (const beta of candidates) {
      const hit=direction(lengths,p,directionAt(lambda,beta));
      if (hit.feasible) roots.push(beta);
      else {
        const candidates=[-1,1].map(side=>polishEquality(g,lambda,beta,side))
          .filter(t=>t!==null && direction(lengths,p,directionAt(lambda,t)).feasible);
        if (candidates.length) roots.push(...candidates); else unknown=true;
      }
    }
    const isolated=unique(roots.map(t=>TAU-t<8*EPS?0:t),1e-11);
    return sectionResult(isolated.length?"partial":unknown?"unknown":"none",isolated,
      unknown?[[0,TAU]]:[]);
  }

  function locus(lengths,p,count=96) {
    const g=input(lengths,p), {a,b,c,r}=g, [x,y,z]=g.p;
    if (!Number.isInteger(count) || count<8 || count>512) throw new RangeError("Expected 8–512 locus samples");
    const kind=classify(lengths,p).kind;
    const initial={lines:[],points:[],sampleCount:count,exact:true,
      representation:"sphere–wrist-surface intersection"};
    if (kind==="NONE") return {kind:"empty",...initial};
    if (kind==="UNKNOWN") return {kind:"unknown",...initial,exact:false,complete:false};
    if (kind==="FULL") return {kind:"sphere",...initial};
    const points=[],lines=[];
    function addPoint(d) {
      const hit=direction(lengths,p,d);
      if (hit.feasible && !points.some(q=>S.norm(S.sub(q,hit.d))<=GUARD)) points.push(hit.d);
    }
    if (r===0) {
      const amplitude=Math.hypot(a,z), center=Math.atan2(z,a);
      const v=(c*c-a*a-b*b-z*z)/(2*b*amplitude);
      for (const t of unique([center-Math.acos(Math.max(-1,Math.min(1,v))),
        center+Math.acos(Math.max(-1,Math.min(1,v)))].map(angle))) {
        const h=Math.abs(a+b*Math.cos(t)), k=z+b*Math.sin(t);
        if (h<=EPS) addPoint([0,0,k]);
        else if (direction(lengths,p,[h,0,k]).feasible) {
          lines.push(Array.from({length:count+1},(_,i)=>heading(rz([h,0,k],i*TAU/count))));
        }
      }
    } else {
      const A=r*r+z*z+a*a+b*b-c*c, B=2*a*b, C=2*b*z;
      const terms=[4*r*r*(a*a+b*b/2)-A*A-(B*B+C*C)/2,
        8*r*r*a*b-2*A*B,-2*A*C,2*r*r*b*b-(B*B-C*C)/2,-B*C];
      const knots=unique([0,...trigRoots(terms),TAU]);
      const az=Math.atan2(y,x);
      function at(t,side) {
        const h=Math.abs(a+b*Math.cos(t)), k=z+b*Math.sin(t);
        const u=(A+B*Math.cos(t)+C*Math.sin(t))/(2*r);
        if (Math.abs(u)>h+GUARD) return null;
        const xx=Math.max(-h,Math.min(h,u)), yy=Math.sqrt(Math.max(0,(h-xx)*(h+xx)));
        const v=rz([r-xx,side*yy,k],az);
        return S.norm(v)>0?heading(v):null;
      }
      for (let i=1;i<knots.length;i++) {
        const lo=knots[i-1], hi=knots[i], mid=(lo+hi)/2;
        if (!at(mid,1)) continue;
        const steps=Math.max(2,Math.ceil(count*(hi-lo)/TAU));
        for (const side of [-1,1]) {
          let line=[];
          function flush() {
            if (line.length>1) lines.push(line);
            else if (line.length) addPoint(line[0]);
            line=[];
          }
          for (let j=0;j<=steps;j++) {
            const v=at(lo+(hi-lo)*j/steps,side);
            if (v && direction(lengths,p,v).feasible) line.push(v); else flush();
          }
          flush();
        }
      }
      for (const t of knots) {
        const d=at(t,1);
        if (d) addPoint(d);
      }
    }
    const hit=witness(lengths,p);
    if (hit) addPoint(hit.d);
    return {kind:lines.length?"curves":points.length?"points":"unknown",lines,points,
      sampleCount:count,exact:false,
      representation:"verified equality samples and display polylines on the unit sphere",
      complete:false,omissionsPossible:true};
  }

  function analyticRoll(theta) {
    const lengths=[1,.6,.3], q3=Math.atan2(2,1),q4=-Math.asin(2/3);
    const Q=v=>rz(ry(v,q4),q3);
    const x=Q(X),y=Q([0,Math.cos(theta),Math.sin(theta)]);
    const z=Q([0,-Math.sin(theta),Math.cos(theta)]);
    const sine=Math.hypot(z[0],z[1]);
    const q=[0,0,Math.atan2(z[1],z[0]),Math.atan2(sine,z[2]),Math.atan2(y[2],-x[2])];
    const p=[1.7,.2,.2], d=[1/3,2/3,2/3];
    return {lengths,q,p,d,lambda:q3,beta:Math.acos(2/3),physicalMiddleSine:sine,
      positionRank:3,taskRank:4,betaWinding:0,pointingSpan:0,method:"ANALYTICAL_INTERNAL_ROLL"};
  }

  root.PointingFamiliesG={direction,classify,witness,missingHeading,positionExtrema,
    fullWorkspace,section,locus,analyticRoll};
})(globalThis);
