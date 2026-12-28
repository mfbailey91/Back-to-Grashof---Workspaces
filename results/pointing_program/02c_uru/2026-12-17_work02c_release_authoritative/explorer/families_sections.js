/* Fixed-azimuth direction sets. Geometry and directed beta use the lab's world-ZYZ convention. */
(function (root) {
  "use strict";
  const radial = typeof PointingMath !== "undefined" ? PointingMath : require("./pointing_math.js");
  const S = root.PointingFamiliesSource;
  const TAU = 2*Math.PI;
  const EPS = 128*Number.EPSILON;
  const GUARD = 2e-11;
  const angle=t=>{
    const x=t%TAU;
    return x<0?x+TAU:x;
  };
  const measure = intervals => intervals.reduce((sum,[a,b])=>sum+b-a,0);
  const direct = (lambda,beta) => radial.direction(lambda,beta);

  function complement(intervals) {
    const pieces=[];
    let last=0;
    for (const [lo,hi] of intervals) {
      if (lo>last) pieces.push([last,lo]);
      last=hi;
    }
    if (last<TAU) pieces.push([last,TAU]);
    return pieces;
  }

  function exact(set,method) {
    const blocked=complement(set.intervals).flatMap(([lo,hi])=>{
      const edges=[lo,...set.singletons.filter(x=>x>lo && x<hi),hi];
      return edges.slice(1).map((right,i)=>[edges[i],right]);
    });
    return {...set,method,continuous:true,blocked,unresolved:[],
      upperMeasure:set.measure,samples:[]};
  }

  function unique(values,tolerance=EPS) {
    return values.sort((a,b)=>a-b).filter((v,i,a)=>i===0 || v-a[i-1]>tolerance);
  }

  function polynomial(c,x) {
    return c.reduceRight((value,y)=>value*x+y,0);
  }

  function rootsOnUnitInterval(coefficients) {
    const c=[...coefficients];
    while (c.length>0 && c.at(-1)===0) c.pop();
    if (c.length<2) return [];
    const scale=Math.max(...c.map(Math.abs)), p=c.map(v=>v/scale);
    const splits=unique([-1,...rootsOnUnitInterval(p.slice(1).map((v,i)=>v*(i+1))),1]);
    const roots=splits.filter(x=>Math.abs(polynomial(p,x))<=EPS);
    for (let i=1;i<splits.length;i++) {
      let lo=splits[i-1], hi=splits[i];
      const sign=Math.sign(polynomial(p,lo)), right=Math.sign(polynomial(p,hi));
      if (!sign || !right || sign===right) continue;
      for (let k=0;k<53;k++) {
        const mid=(lo+hi)/2, value=polynomial(p,mid);
        if (value===0) {lo=hi=mid; break;}
        if (Math.sign(value)===sign) lo=mid; else hi=mid;
      }
      roots.push((lo+hi)/2);
    }
    return unique(roots);
  }

  // cos/sin and double-angle expansion with t=tan(beta/2), denominator (1+t²)².
  function quartic([a,b,c,d,e]) {
    return [a+b+d,2*c+4*e,2*a-6*d,2*c-4*e,a-b+d];
  }

  function bSection(lengths,p,lambda,oracle) {
    const scale=Math.max(...lengths,S.norm(p));
    const [a,b,c]=lengths.map(v=>v/scale), [x,y,z]=p.map(v=>v/scale);
    const H=x*Math.cos(lambda)+y*Math.sin(lambda), R2=x*x+y*y;
    const K=R2+z*z+c*c+a*a-b*b, U=-2*c*z, V=-2*c*H;
    const terms=[
      K*K+(U*U+V*V)/2-4*a*a*(R2+c*c/2),
      2*K*U,
      2*K*V+8*a*a*c*H,
      (U*U-V*V)/2+2*a*a*c*c,
      U*V
    ];
    const [f0,f1,g1,f2,g2]=terms;
    const decision=beta=>oracle.direction(lengths,p,direct(lambda,beta));
    const method="Finite quartic section";
    const margin=beta=>decision(beta).margin/scale;
    function boundedFallback() {
      return bounded(decision,(lo,hi)=>{
        const value=margin((lo+hi)/2),delta=c*(hi-lo)/2+GUARD;
        return value>delta?"intervals":value < -delta?"blocked":"unresolved";
      },"Bounded offset-base section");
    }
    if (!c || terms.slice(1).every(value=>value===0)) {
      const point=decision(0), intervals=point.feasible?[[0,TAU]]:[];
      return exact({status:point.feasible?"full":"none",intervals,contacts:[],singletons:[],
        measure:measure(intervals),constantContact:point.contact},method);
    }
    if (a < 1e-5) return boundedFallback();
    const candidates=unique([terms,[f0,-f1,-g1,f2,g2]].flatMap((row,i)=>
      rootsOnUnitInterval(quartic(row)).map(t=>angle(i*Math.PI+2*Math.atan(t)))),1e-12);
    const crossings=[];
    for (const [i,t] of candidates.entries()) {
      let lo=(t+(candidates[i-1] ?? candidates.at(-1)-TAU))/2;
      let hi=(t+(candidates[i+1] ?? candidates[0]+TAU))/2;
      const left=margin(lo),right=margin(hi),at=margin(t);
      if (left*right<0) {
        for (let repeat=0;repeat<52;repeat++) {
          const mid=(lo+hi)/2,m=margin(mid);
          if (m===0) {lo=hi=mid;break;}
          if (Math.sign(m)===Math.sign(left)) lo=mid; else hi=mid;
        }
        crossings.push(angle((lo+hi)/2));
      } else if (Math.abs(at)<=4*EPS) {
        crossings.push(t);
      } else {
        return boundedFallback();
      }
    }
    const contacts=unique(crossings.map(v=>v<EPS || TAU-v<EPS?0:v),1e-12);
    if (contacts.some((hi,i)=>{
      const lo=contacts[i-1];
      return hi-lo<1e-5 && Math.abs(margin((hi+lo)/2))<=4*EPS;
    })) return boundedFallback();
    const splits=unique([0,...contacts,TAU]), intervals=[];
    for (let i=1;i<splits.length;i++) {
      const l=splits[i-1],h=splits[i];
      if (!decision((l+h)/2).feasible) continue;
      const last=intervals.at(-1);
      if (last?.[1]===l) last[1]=h;
      else intervals.push([l,h]);
    }
    const singletons=contacts.filter(t=>decision(t).feasible && !intervals.some(([a,b])=>
      (t>=a && t<=b) || (t===0 && b===TAU)));
    const size=measure(intervals);
    return exact({status:size>=TAU-EPS?"full":size || singletons.length?"partial":"none",
      intervals,contacts,singletons,measure:size,constantContact:false},method);
  }

  // A |delta beta| displacement bounds both the heading chord and, after
  // multiplication by c, the wrist chord. See FAMILY_PARITY_METHODS.md.
  function cCell([a,b,c],p,lambda,lo,hi) {
    const beta=(lo+hi)/2, eta=(hi-lo)/2, d=direct(lambda,beta);
    const w=S.sub(p,S.scale(d,c)), rho=S.norm(w), reach=S.norm(p), low=rho-c*eta;
    if (rho+c*eta < Math.abs(a-b)-GUARD || low>a+b+GUARD) return "blocked";
    if (low<Math.abs(a-b)+GUARD || rho+c*eta>a+b-GUARD || low<GUARD) return "unresolved";

    const axis=S.scale(w,1/rho), nac=S.cross(axis,Math.abs(axis[2])<.8?[0,0,1]:[1,0,0]);
    const e1=S.unit(nac), e2=S.cross(axis,e1);
    const difference=(a-b)*(a+b), h=(rho+difference/rho)/(2*a);
    const dH=c*eta*(1+Math.abs(difference)/(low*low))/(2*a), hMax=Math.abs(h)+dH;
    const dAxis=2*c*eta/low, minCross=S.norm(nac)-dAxis;
    if (hMax>=1-GUARD || minCross<=GUARD) return "unresolved";
    const tRadius=Math.sqrt(1-h*h);
    const radiusChange=(hMax/Math.sqrt(1-hMax*hMax))*dH;
    const dE1=2*dAxis/minCross, dE2=dAxis+dE1;
    const dU=dH+Math.abs(h)*dAxis+radiusChange+tRadius*(dE1+dE2);
    const dG=(2*reach+a)*(eta+dU)+GUARD;
    const N=S.cross(p,d), center=S.scale(axis,h);
    let min=Infinity,max=-Infinity;
    const count=24;
    for (let i=0;i<count;i++) {
      const t=i*TAU/count;
      const u=S.add(center,S.scale(S.add(S.scale(e1,Math.cos(t)),S.scale(e2,Math.sin(t))),tRadius));
      const g=N[2]-a*S.cross(u,d)[2]-u[2]*S.dot(u,N);
      min=Math.min(min,g); max=Math.max(max,g);
    }
    if (min < -dG && max > dG) return "intervals";
    const betweenPhiSamples=tRadius*(a+2*S.norm(N))*Math.PI/count;
    if (min>dG+betweenPhiSamples || max < -dG-betweenPhiSamples) return "blocked";
    return "unresolved";
  }

  function bounded(decide,evaluate,method) {
    const result={intervals:[],blocked:[],unresolved:[],contacts:[],singletons:[],
      continuous:false,constantContact:false,method,samples:[]};
    function cell(lo,hi,depth) {
      const key=evaluate(lo,hi);
      if (key==="unresolved" && depth<2) {
        const middle=(lo+hi)/2;
        cell(lo,middle,depth+1); cell(middle,hi,depth+1);
        return;
      }
      const last=result[key].at(-1);
      if (last?.[1]===lo) last[1]=hi;
      else result[key].push([lo,hi]);
    }
    for (let i=0;i<72;i++) cell(i*TAU/72,(i+1)*TAU/72,0);
    result.samples=Array.from({length:144},(_,i)=>{
      const beta=(i+.5)*TAU/144;
      return {beta,feasible:decide(beta).feasible};
    });
    result.measure=measure(result.intervals);
    result.upperMeasure=TAU-measure(result.blocked);
    const any=result.intervals.length || result.samples.some(x=>x.feasible===true);
    const miss=result.blocked.length || result.samples.some(x=>x.feasible===false);
    result.status=!result.unresolved.length && !miss?"full":
      !result.unresolved.length && !any?"none":any && miss?"partial":"unknown";
    return result;
  }

  function cSection(lengths,p,lambda,oracle,wholeClass) {
    const [x,y]=p, beta0=angle(lambda),az=angle(Math.atan2(y,x));
    const meridian=(x===0 && y===0) || beta0===az || beta0===angle(az+Math.PI) ||
      (y===0 && (beta0===0 || beta0===Math.PI)) ||
      (x===0 && (beta0===Math.PI/2 || beta0===3*Math.PI/2));
    if (meridian) return exact(radial.circleCoverage(...lengths,p,lambda),"Coplanar meridian shell");
    if (wholeClass==="FULL" || wholeClass==="NONE") {
      const set=wholeClass==="FULL"?radial.circleCoverage(...lengths,p,lambda):
        {status:"none",intervals:[],contacts:[],singletons:[],measure:0,constantContact:false};
      return exact(set,"Whole-sphere proof");
    }
    const scale=Math.max(...lengths,S.norm(p)),q=p.map(v=>v/scale),normalized=lengths.map(v=>v/scale);
    return bounded(beta=>oracle.direction(lengths,p,direct(lambda,beta)),
      (lo,hi)=>cCell(normalized,q,lambda,lo,hi),"Bounded angular section");
  }

  function section(query,oracle,wholeClass) {
    const {family,lengths,p,lambda}=query;
    if (family==="B" || (family==="F" && lengths[0]>0)) return bSection(lengths,p,lambda,oracle);
    if (family==="G") return oracle.section(lengths,p,lambda);
    if (family==="C") return cSection(lengths,p,lambda,oracle,wholeClass);
    return exact(radial.circleCoverage(...lengths,p,lambda),"Exact wrist-shell intervals");
  }

  root.PointingFamiliesSections={section,measure,angle};
})(globalThis);
