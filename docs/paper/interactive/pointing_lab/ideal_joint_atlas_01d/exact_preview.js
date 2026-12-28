/* Keep authored decimals and fixed-radius target constructions separate. */
"use strict";
const IdealExact=(()=>{
  const abs=n=>n<0n?-n:n;
  function rational(n,d=1n){
    if(d===0n)throw RangeError("zero rational denominator");
    if(d<0n){n=-n;d=-d;}
    if(!n)return [0n,1n];
    let a=abs(n),b=d;
    while(b){[a,b]=[b,a%b];}
    return [n/a,d/a];
  }
  const plus=([a,b],[c,d])=>rational(a*d+b*c,b*d);
  const minus=([a,b],[c,d])=>rational(a*d-b*c,b*d);
  const times=([a,b],[c,d])=>rational(a*c,b*d);
  const divide=([a,b],[c,d])=>rational(a*d,b*c);
  const squared=([a,b])=>rational(a*a,b*b);
  const half=([a,b])=>rational(a,b*2n);
  const magnitude=([a,b])=>[abs(a),b];
  const compare=([a,b],[c,d])=>{const x=a*d-b*c;return x===0n?0:x<0n?-1:1;};
  const encode=([n,d])=>({numerator:n.toString(),denominator:d.toString()});
  const decode=({numerator,denominator})=>rational(BigInt(numerator),BigInt(denominator));
  const norm2=values=>values.map(squared).reduce(plus,[0n,1n]);
  const zero=[0n,1n],compareRoot=(sq,x)=>x[0]<0n?1:compare(sq,squared(x));
  function parse(value){
    const token=String(value).trim();
    const fraction=token.match(/^([+-]?\d+)\/(\d+)$/);
    if(fraction)return rational(BigInt(fraction[1]),BigInt(fraction[2]));
    const m=token.match(/^([+-]?)(\d*)(?:\.(\d*))?(?:e([+-]?\d+))?$/i);
    if(!m||!(m[2]||m[3]))throw RangeError("Use a finite authored decimal.");
    const decimals=m[3]||"";
    const exponent=Number(m[4]||0)-decimals.length;
    if(!Number.isSafeInteger(exponent)||Math.abs(exponent)>4096)throw RangeError("Decimal exponent is out of range.");
    const n=BigInt(m[2]+decimals)*(m[1]==="-"?-1n:1n);
    return exponent<0?rational(n,10n**BigInt(-exponent)):rational(n*10n**BigInt(exponent));
  }
  function elevation(radius,elevationDegrees,azimuth,horizontalRadius=null){
    const value=Number(elevationDegrees),r2=decode(radius),a=Math.abs(value);
    const zSq=a===45?half(r2):a===0?zero:a===90?r2:null;
    return {kind:"fixed-radius-elevation",radius_squared:radius,
      horizontal_squared:zSq?encode(minus(r2,zSq)):null,vertical_squared:zSq?encode(zSq):null,
      elevation_degrees:String(elevationDegrees),height_sign:Math.sign(value),azimuth_radians:azimuth,
      display_radius:horizontalRadius};
  }
  function geometry(lengths,target,construction=null){
    const [a,b,c]=lengths.map(parse);
    const rho2=construction?decode(construction.radius_squared):norm2(target.map(parse));
    const horizontal=construction?.horizontal_squared?decode(construction.horizontal_squared):
      construction?null:norm2(target.slice(0,2).map(parse));
    const vertical=construction?.vertical_squared?decode(construction.vertical_squared):
      construction?null:squared(parse(target[2]));
    const m=magnitude(minus(a,b)),M=plus(a,b),B0=half(minus(plus(rho2,squared(a)),plus(squared(b),squared(c))));
    const upper=t=>compareRoot(rho2,minus(t,c));
    const lower=t=>compareRoot(rho2,c)>=0?compareRoot(rho2,plus(c,t)):-compareRoot(rho2,minus(c,t));
    const lowM=lower(M),highm=upper(m),lowm=lower(m),highM=upper(M);
    const reachable=lowM<=0&&highm>=0;
    let stripEvent=null;
    if(!construction&&horizontal&&horizontal[0]>0n&&c[0]&&B0[0]){
      const z=magnitude(parse(target[2])),D=magnitude(B0),aZ=times(a,z);
      const x=divide(minus(D,aZ),b);
      // At the ellipse/strip intersection, require the circle to be inactive
      // and the ellipse's squared bearing ratio to be ascending on its left.
      const increasing=compare(times(D,z),times(a,rho2))>=0;
      if(x[0]>0n&&increasing&&compare(plus(squared(x),horizontal),squared(c))<=0){
        stripEvent={x:toNumber(x)*(B0[0]<0n?-1:1),y:Math.sqrt(toNumber(horizontal)),
          outer:B0[0]>0n&&compare(z,a)>=0};
      }
    }
    return {lengths:[a,b,c].map(encode),rho2:encode(rho2),horizontal:horizontal?encode(horizontal):null,vertical:vertical?encode(vertical):null,
      reachable,tool:!reachable?"EMPTY":lowm>=0&&highM<=0?"FULL":"PARTIAL",
      elbowFull:reachable&&lowm<=0&&highM>=0,lowerVsM:lowM,upperVsm:highm,
      lowerVsm:lowm,upperVsM:highM,elbowRadiusSingleton:!rho2[0]||!c[0],
      wristOrigin:compare(squared(B0),times(squared(a),rho2))<=0,
      wristOriginComparison:compare(squared(B0),times(squared(a),rho2)),
      externalStraight:compareRoot(rho2,plus(M,c))===0,
      axial:Boolean(horizontal&&horizontal[0]===0n),stripEvent};
  }
  const toNumber=([n,d])=>Number(n)/Number(d);
  return {parse,encode,decode,compare,elevation,geometry,toNumber,rational,plus,minus,times,divide,squared,magnitude,half};
})();
