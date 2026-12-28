"use strict";
(function(root){
  const unit=1n<<88n;
  function gcd(a,b){a=a<0n?-a:a;while(b){const r=a%b;a=b;b=r;}return a;}
  function ratio(n,d=1n){
    if(d===0n)throw Error("Coordinates must have a nonzero denominator.");
    if(d<0n){n=-n;d=-d;}
    const g=gcd(n,d);return [n/g,d/g];
  }
  function parseExact(value,maxChars){
    const raw=String(value).trim();
    if(raw.length>maxChars||!/^[-+]?(?:\d+(?:\.\d*)?|\.\d+)(?:\/\d+)?$/.test(raw))
      throw Error("Use finite decimal or fractional coordinates.");
    const [num,den="1"]=raw.split("/"),[whole,tail=""]=num.split(".");
    const negative=whole.startsWith("-");
    const unsigned=whole.replace(/^[+-]/,"")+tail;
    return ratio(BigInt(unsigned||"0")*(negative?-1n:1n),10n**BigInt(tail.length)*BigInt(den));
  }
  const exact=value=>parseExact(value,64);
  const evidenceExact=value=>parseExact(value,512);
  function canonical([n,d]){return d===1n?String(n):n+"/"+d;}
  const number=q=>Number(q[0])/Number(q[1]);
  function add([a,b],[c,d]){return ratio(a*d+b*c,b*d);}
  function sub(x,[a,b]){return add(x,[-a,b]);}
  function mul([a,b],[c,d]){return ratio(a*c,b*d);}
  function div([a,b],[c,d]){return ratio(a*d,b*c);}
  function absolute([a,b]){return [a<0n?-a:a,b];}
  function compare([a,b],[c,d]){const x=a*d-c*b;return x<0n?-1:x>0n?1:0;}
  function floor(a,b){const m=a/b;return a%b<0n?m-1n:m;}
  const ceil=(a,b)=>-floor(-a,b);
  function imin(values){return values.reduce((a,b)=>a<b?a:b);}
  function imax(values){return values.reduce((a,b)=>a>b?a:b);}
  function positive(v){return imax([0n,v]);}
  function surround([n,d]){return [floor(n*unit,d),ceil(n*unit,d)];}
  const enclose=x=>surround(exact(x));
  function bounds(values){return [enclose(values[0])[0],enclose(values[1])[1]];}
  const plus=([a,b],[c,d])=>[a+c,b+d];
  const minus=([a,b],[c,d])=>[a-d,b-c];
  function times([a,b],[c,d]){
    const values=[a*c,a*d,b*c,b*d];
    return [floor(imin(values),unit),ceil(imax(values),unit)];
  }
  function abs([a,b]){return [imax([0n,a,-b]),imax([b,-a])];}
  function sq(value){
    const [a,b]=abs(value);return [floor(a*a,unit),ceil(b*b,unit)];
  }
  function max(...values){return [imax(values.map(([a])=>a)),imax(values.map(([,b])=>b))];}
  function integerRoot(n){
    if(n<2n)return n;
    let guess=1n<<BigInt((n.toString(2).length+1)>>1);
    while(true){const next=(guess+n/guess)>>1n;if(next>=guess)return guess;guess=next;}
  }
  function sqrt([a,b]){
    const lower=integerRoot(positive(a)*unit), upper=integerRoot(positive(b)*unit);
    return [lower,upper*upper===positive(b)*unit?upper:upper+1n];
  }
  const Z=[0n,0n], sign=([a,b])=>a>=0n?"YES":b<0n?"NO":"OPEN";
  const and=values=>values.includes("NO")?"NO":values.includes("OPEN")?"OPEN":"YES";
  const or=values=>values.includes("YES")?"YES":values.includes("OPEN")?"OPEN":"NO";
  function rangeDecision(physical, coordinates){
    const p=coordinates.map(exact);
    if(!physical?.kind||p.some(q=>Math.abs(number(q))>1e6))return {reach:"OPEN",full:"OPEN",scope:"Coordinates or physical profile outside the admitted reader."};
    const [a,b,c]=physical.abc.map(exact), [A,B,C]=physical.abc.map(enclose);
    const [x,y,z]=p.map(surround), h2=plus(sq(x),sq(y)), r2=plus(h2,sq(z)), r=sqrt(r2);
    const radiusSquared=p.map(t=>mul(t,t)).reduce(add);
    const zero=[0n,1n], c2=sq(C), outerAB=plus(A,B), m=bounds(physical.fold);
    const sine=bounds(physical.sin), cosine=bounds(physical.cos);
    if(physical.kind==="typical90"){
      const height=abs(z), horiz=sqrt(h2), h0=bounds(physical.join_h), z0=bounds(physical.join_z);
      const rearZ=minus(height,A), polar=sqrt(plus(h2,sq(rearZ)));
      const side=max(Z,minus(times(sine,minus(Z,x)),times(cosine,abs(y))));
      const projection=sqrt(minus(r2,sq(side)));
      const gap=max(Z,minus(m,projection),minus(projection,outerAB));
      const axial=max(Z,minus(m,height),minus(height,outerAB));
      const controls=[
        [minus(c2,plus(sq(side),sq(gap)))],
        [minus(r,m),minus(B,polar)],
        [minus(c2,plus(sq(minus(horiz,h0)),sq(minus(height,z0))))],
        [minus(c2,plus(h2,sq(axial)))],
        [minus(times(m,height),times(z0,r)),minus(C,abs(minus(r,m)))],
        [plus(times(B,rearZ),times(h0,polar)),minus(C,abs(minus(polar,B)))]
      ];
      let reach=or(controls.map(row=>and(row.map(sign))));
      const outerReach=add(add(a,b),c);
      const withinOuter=compare(radiusSquared,mul(outerReach,outerReach))<=0;
      // With zero distance to the allowed sagittal side, the same radial
      // wrist ray is available. Use exact squared radius at full extension.
      if(!withinOuter)reach="NO";
      else if(side[1]===0n&&sign(minus(r2,sq(max(Z,minus(m,C)))))==="YES")reach="YES";
      const radialUpper=sub(add(a,b),c), radialLow=sign(minus(r2,sq(plus(m,C))));
      const radialHigh=compare(radiusSquared,mul(radialUpper,radialUpper))<=0?"YES":"NO";
      const axialTip=p[0][0]===0n&&p[1][0]===0n;
      const uExact=div(mul(a,sub(absolute(p[2]),div(sub(sub(add(radiusSquared,mul(a,a)),mul(b,b)),mul(c,c)),mul([2n,1n],a)))),b);
      const rear=plus(times(cosine,minus(Z,x)),times(sine,abs(y)));
      const transverse=plus(times(sine,x),times(cosine,abs(y)));
      let angular="OPEN";
      if(axialTip||compare(uExact,c)>=0||rear[1]<=0n)angular="YES";
      else if(transverse[1]<=0n&&rear[0]>0n)angular="NO";
      else if(transverse[0]>0n){
        const residual=minus(plus(sq(transverse),sq(max(Z,surround(uExact)))),c2);
        if(residual[0]>=0n)angular="YES";
        else if(residual[1]<0n&&rear[0]>0n)angular="NO";
      }
      const full=and([radialLow,radialHigh,angular]);
      if(full==="YES"&&reach==="NO")throw Error("Conflicting physical grades.");
      if(full==="YES")reach="YES";
      const margin=transverse[0]>0n?minus(plus(sq(transverse),sq(max(Z,surround(uExact)))),c2):surround(sub(uExact,c));
      return {reach,full,active_chart:transverse[1]<=0n?"rear-cap":"lateral or radial",
        clearance:margin.map(v=>canonical(ratio(v,unit))),scope:full==="OPEN"?"A closed chart inequality was not separated.":"Typical90 closed radial, rear-cap and lateral conditions."};
    }
    const limit=bounds(physical.wrist_max), n=max(Z,minus(times(cosine,abs(y)),times(sine,abs(x))));
    const rho=sqrt(minus(r2,sq(n)));
    const gap=max(Z,minus(m,rho),minus(rho,limit));
    const reach=sign(minus(c2,plus(sq(n),sq(gap))));
    const wedge=minus(minus(times(sine,abs(x)),times(cosine,abs(y))),C);
    const radialSlack=sub(sub(sub(add(mul(a,a),mul(b,b)),mul(a,b)),radiusSquared),mul(c,c));
    const upper=compare(radialSlack,zero)>=0&&compare(mul(radialSlack,radialSlack),mul(mul([4n,1n],mul(c,c)),radiusSquared))>=0;
    const shortfall=minus(m,abs(minus(r,C))), innerViolation=shortfall[0]>0n;
    let full="OPEN";
    if(innerViolation||!upper||wedge[1]<0n)full="NO";
    else if(physical.kind==="narrow-clear")full=sign(wedge);
    else if(p[0][0]>0n){
      const inner=bounds(physical.full_lower);
      full=and([sign(wedge),sign(minus(r2,sq(inner)))]);
    }
    if(full==="YES"&&reach==="NO")throw Error("Conflicting physical grades.");
    return {reach:full==="YES"?"YES":reach,full,active_chart:innerViolation?"folded elbow radius":"signed radial/yaw limits",
      clearance:(innerViolation?shortfall:wedge).map(v=>canonical(ratio(v,unit))),
      scope:innerViolation?"A required heading places the wrist below the folded elbow radius.":full==="OPEN"?(p[0][0]<0n&&physical.kind==="narrow-positive"?
        "Negative-sheet full pointing has no admitted point chart.":"A closed chart inequality was not separated."):
        "Closed yaw wedge and radial envelope for the admitted signed sheet."};
  }

  // Binary64 sampling is limited to the displayed pixels. Exact downloads
  // and point judgments use rangeDecision and its outward arithmetic.
  function sample(physical, p) {
    const [a,b,c]=physical.floats.abc, [x,y,z]=p, h2=x*x+y*y, r2=h2+z*z, r=Math.sqrt(r2);
    const {sin,cos,fold:m,wrist_max:M}=physical.floats;
    if(physical.kind==="typical90"){
      const t=Math.abs(z), h=Math.sqrt(h2), polar=Math.hypot(h,t-a);
      const side=Math.max(0,-sin*x-cos*Math.abs(y)), proj=Math.sqrt(Math.max(0,r2-side*side));
      const gap=Math.max(0,m-proj,proj-a-b), axial=Math.max(0,m-t,t-a-b);
      const {join_h,join_z}=physical.floats;
      const reach=side*side+gap*gap<=c*c||(r>=m&&polar<=b)
        ||(h-join_h)**2+(t-join_z)**2<=c*c||h2+axial*axial<=c*c
        ||(m*t>=join_z*r&&Math.abs(r-m)<=c)||(b*(t-a)+join_h*polar>=0&&Math.abs(polar-b)<=c);
      const u=(t-(r2+a*a-b*b-c*c)/(2*a))*a/b;
      const front=-cos*x+sin*Math.abs(y), lateral=sin*x+cos*Math.abs(y);
      const full=r>=m+c&&r<=a+b-c&&((x===0&&y===0)||u>=c||front<=0||(lateral>0&&lateral*lateral+Math.max(0,u)**2>=c*c));
      return [reach||full,full?"YES":"NO"];
    }
    const n=Math.max(0,Math.abs(y)*cos-Math.abs(x)*sin), rho=Math.sqrt(Math.max(0,r2-n*n));
    const reachable=n*n+Math.max(0,m-rho,rho-M)**2<=c*c;
    if(Math.abs(r-c)<m||r+c>M||Math.abs(x)*sin-Math.abs(y)*cos<c)return [reachable,"NO"];
    if(physical.kind==="narrow-clear")return [true,"YES"];
    if(x<0)return [reachable,"OPEN"];
    const full=r>=physical.floats.full_lower;
    return [reachable||full,full?"YES":"NO"];
  }
  const api={exact,evidenceExact,canonical,number,rangeDecision,sample};
  if(typeof module!=="undefined")module.exports=api;else root.UruAnalysis=api;
})(globalThis);
