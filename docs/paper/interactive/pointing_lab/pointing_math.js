/* Exact structured 5R shell and source-arm model. All analytical angles are radians. */
"use strict";

const PointingMath = (() => {
  const TAU = 2 * Math.PI;
  const EPS = 64 * Number.EPSILON;
  const ROUND_EPS = 8 * Number.EPSILON;

  // Decision inputs have explicit provenance. Strings are authored decimal
  // values; binary64() retains the exact IEEE-754 payload used by nextafter
  // fixtures. Bare numbers retain their shortest decimal spelling for legacy
  // slider/source callers; bit-sensitive work must opt into binary64().
  const binary64 = value => {
    if (!Number.isFinite(value)) throw new RangeError("Expected a finite binary64 value");
    const buffer = new ArrayBuffer(8), view = new DataView(buffer);
    view.setFloat64(0,value,false);
    return Object.freeze({kind:"binary64",value,bits:view.getBigUint64(0,false)
      .toString(16).padStart(16,"0")});
  };
  const derived = (value, lower = value, upper = value, reason = "derived input") => {
    if (![value,lower,upper].every(Number.isFinite) || lower > value || value > upper) {
      throw new RangeError("Invalid derived-value enclosure");
    }
    return Object.freeze({kind:"derived",value,lower,upper,reason});
  };
  const cardinal = quarterTurns => {
    if (!Number.isInteger(quarterTurns)) throw new RangeError("Cardinal angle needs integer quarter turns");
    return Object.freeze({kind:"cardinal",quarterTurns:((quarterTurns%4)+4)%4,
      value:quarterTurns*Math.PI/2});
  };
  const directionProvenance=new WeakMap();

  const absBig = n => n < 0n ? -n : n;
  function gcd(a,b) {
    a=absBig(a); b=absBig(b);
    while (b) [a,b]=[b,a%b];
    return a || 1n;
  }
  function rat(n,d=1n) {
    if (!d) throw new RangeError("Zero rational denominator");
    if (d<0n) { n=-n; d=-d; }
    if (!n) return {n:0n,d:1n};
    const g=gcd(n,d);
    return {n:n/g,d:d/g};
  }
  const rneg = x => ({n:-x.n,d:x.d});
  const radd = (x,y) => rat(x.n*y.d+y.n*x.d,x.d*y.d);
  const rsub = (x,y) => rat(x.n*y.d-y.n*x.d,x.d*y.d);
  const rmul = (x,y) => rat(x.n*y.n,x.d*y.d);
  const rdiv = (x,y) => {
    if (!y.n) throw new RangeError("Zero rational divisor");
    return rat(x.n*y.d,x.d*y.n);
  };
  const rsquare = x => rat(x.n*x.n,x.d*x.d);
  const rcmp = (x,y) => {
    const delta=x.n*y.d-y.n*x.d;
    return delta<0n?-1:delta>0n?1:0;
  };
  const RZERO=rat(0n), RONE=rat(1n), RTWO=rat(2n), RFOUR=rat(4n);
  const rationalText = x => x.d===1n ? String(x.n) : `${x.n}/${x.d}`;

  function decimalRational(token) {
    const match=String(token).trim().match(/^([+-]?)(?:(\d+)(?:\.(\d*))?|\.(\d+))(?:e([+-]?\d+))?$/i);
    if (!match) throw new RangeError("Expected a finite authored decimal token");
    const sign=match[1]==="-"?-1n:1n;
    const whole=match[2]||"0", fraction=match[3]??match[4]??"";
    const exponent=Number(match[5]||0)-fraction.length;
    if (!Number.isSafeInteger(exponent) || Math.abs(exponent)>4096) {
      throw new RangeError("Authored decimal exponent is out of range");
    }
    let n=sign*BigInt(whole+fraction), d=1n;
    if (exponent>=0) n*=10n**BigInt(exponent);
    else d=10n**BigInt(-exponent);
    return rat(n,d);
  }

  function binaryRational(value) {
    const buffer=new ArrayBuffer(8), view=new DataView(buffer);
    view.setFloat64(0,value,false);
    const bits=view.getBigUint64(0,false);
    const sign=bits>>63n?-1n:1n;
    const exponent=Number((bits>>52n)&0x7ffn);
    const fraction=bits&((1n<<52n)-1n);
    if (exponent===0x7ff) throw new RangeError("Expected finite binary64 input");
    if (!exponent && !fraction) return RZERO;
    const significand=exponent ? (1n<<52n)|fraction : fraction;
    const power=exponent ? exponent-1023-52 : -1074;
    return power>=0 ? rat(sign*significand*(1n<<BigInt(power)))
      : rat(sign*significand,1n<<BigInt(-power));
  }

  function scalarInfo(input) {
    if (typeof input==="string") {
      const value=Number(input);
      if (!Number.isFinite(value)) throw new RangeError("Authored decimal is outside binary64 display range");
      return {value,exact:decimalRational(input),kind:"decimal",token:input};
    }
    if (typeof input==="number") {
      if (!Number.isFinite(input)) throw new RangeError("Expected finite numeric input");
      // Compatibility callers originate in decimal controls and source
      // literals. Treat their shortest round-trip spelling as the authored
      // token; bit-sensitive fixtures must opt into binary64().
      return {value:input,exact:decimalRational(String(input)),kind:"implicit-decimal",
        token:String(input)};
    }
    if (input?.kind==="binary64") {
      return {value:input.value,exact:binaryRational(input.value),kind:"binary64",bits:input.bits};
    }
    if (input?.kind==="derived") {
      return {value:input.value,exact:null,kind:"derived",lower:input.lower,
        upper:input.upper,reason:input.reason};
    }
    throw new TypeError("Expected decimal string, number, binary64(), or derived() scalar");
  }
  const scalarNumber = input => scalarInfo(input).value;

  function pointScalarInfos(point) {
    const infos=point.map(scalarInfo);
    if (!point.every(value=>typeof value==="number")) return infos;
    const scale=Math.max(...infos.map(item=>Math.abs(item.value)));
    if (!scale) return infos;
    return infos.map(item=>Math.abs(item.value)<=ROUND_EPS*scale
      ? scalarInfo(0):item);
  }

  function cardinalIndex(input) {
    if (input?.kind==="cardinal") return input.quarterTurns;
    if (typeof input!=="number") return null;
    if (Object.is(input,-0) || input===0 || input===TAU || input===-TAU) return 0;
    if (input===Math.PI/2 || input===-3*Math.PI/2) return 1;
    if (input===Math.PI || input===-Math.PI) return 2;
    if (input===3*Math.PI/2 || input===-Math.PI/2) return 3;
    return null;
  }
  const angleNumber = input => input?.kind==="cardinal"
    ? input.quarterTurns*Math.PI/2 : scalarNumber(input);

  function planeBasis(lambda) {
    const q=cardinalIndex(lambda);
    if (q!==null) {
      const values=[[1,0],[0,1],[-1,0],[0,-1]][q];
      return {cos:values[0],sin:values[1],cosExact:rat(BigInt(values[0])),
        sinExact:rat(BigInt(values[1])),cardinal:q,uncertain:false};
    }
    const value=angleNumber(lambda), cos=Math.cos(value), sin=Math.sin(value);
    const inputRadius=lambda?.kind==="derived"
      ? Math.max(value-lambda.lower,lambda.upper-value):0;
    const trigError=inputRadius+32*Number.EPSILON;
    return {cos,sin,cosExact:binaryRational(cos),sinExact:binaryRational(sin),
      cosBounds:[Math.max(-1,cos-trigError),Math.min(1,cos+trigError)],
      sinBounds:[Math.max(-1,sin-trigError),Math.min(1,sin+trigError)],
      cardinal:null,uncertain:true,
      uncertaintyReason:lambda?.kind==="derived"?lambda.reason:"rounded trigonometric projection"};
  }

  function positiveRatioNumber(n,d) {
    if (n<0n || d<=0n) throw new RangeError("Expected nonnegative rational ratio");
    if (!n) return 0;
    const nBits=n.toString(2).length, dBits=d.toString(2).length;
    const ns=Math.max(0,nBits-54), ds=Math.max(0,dBits-54);
    const leading=Number(n>>BigInt(ns))/Number(d>>BigInt(ds));
    return leading*2**(ns-ds);
  }
  function positiveRatRatio(x,y) {
    if (x.n<0n || y.n<=0n) throw new RangeError("Expected positive rational denominator");
    return positiveRatioNumber(x.n*y.d,x.d*y.n);
  }

  function integerSqrt(value) {
    if (value<0n) throw new RangeError("Expected a nonnegative integer");
    if (value<2n) return value;
    let estimate=1n<<BigInt(Math.ceil(value.toString(2).length/2));
    while (true) {
      const next=(estimate+value/estimate)>>1n;
      if (next>=estimate) return estimate;
      estimate=next;
    }
  }

  function exactRationalSqrt(value) {
    if (value.n<0n) return null;
    const numerator=integerSqrt(value.n),denominator=integerSqrt(value.d);
    return numerator*numerator===value.n&&denominator*denominator===value.d
      ? rat(numerator,denominator):null;
  }
  function signedRootRatio(x,S) {
    if (!S.n) return x.n===0n?0:(x.n<0n?-Infinity:Infinity);
    const magnitude=Math.sqrt(positiveRatRatio(rsquare(x),S));
    return x.n<0n?-magnitude:magnitude;
  }
  function cmpRoot(x,S) {
    if (x.n<0n) return -1;
    if (!x.n) return S.n? -1:0;
    return rcmp(rsquare(x),S);
  }
  const cmpNegRoot = (x,S) => -cmpRoot(rneg(x),S);

  function classifySet(lower,upper,S) {
    if (!S.n) {
      const feasible=rcmp(lower,RZERO)<=0&&rcmp(upper,RZERO)>=0;
      return {status:feasible?"full":"none",constant:true,
        boundaryKind:feasible
          ? rcmp(lower,RZERO)===0?"all-turn-outer-contact"
            :rcmp(upper,RZERO)===0?"all-turn-inner-contact":"constant-interior"
          :rcmp(lower,RZERO)>0?"outside-outer":"inside-inner"};
    }
    if (cmpNegRoot(upper,S)<0) return {status:"none",constant:false,boundaryKind:"inside-inner"};
    if (cmpRoot(lower,S)>0) return {status:"none",constant:false,boundaryKind:"outside-outer"};
    if (cmpNegRoot(lower,S)<=0&&cmpRoot(upper,S)>=0) {
      return {status:"full",constant:false,boundaryKind:"attainable-range-contained"};
    }
    const lowerActive=cmpNegRoot(lower,S)>0;
    const upperActive=cmpRoot(upper,S)<0;
    const singleton=cmpRoot(lower,S)===0||cmpNegRoot(upper,S)===0;
    return {status:"partial",constant:false,boundaryKind:singleton
      ? (cmpRoot(lower,S)===0?"outer-contact-singleton":"inner-contact-singleton")
      :lowerActive&&upperActive?"outer-and-inner-limited"
      :lowerActive?"outer-limited":"inner-limited"};
  }

  function exactTerms(aInfo,bInfo,cInfo,pInfo) {
    const all=[aInfo,bInfo,cInfo,...pInfo];
    if (all.some(item=>!item.exact)) return null;
    const [a,b,c]=[aInfo.exact,bInfo.exact,cInfo.exact];
    const p2=pInfo.map(item=>rsquare(item.exact)).reduce(radd,RZERO);
    const A=radd(p2,rsquare(c));
    const lower=rsub(A,rsquare(radd(a,b)));
    const upper=rsub(A,rsquare(rsub(a,b)));
    return {a,b,c,p:pInfo.map(item=>item.exact),p2,A,lower,upper};
  }

  function nextAfter(value,toward) {
    if (value===toward) return toward;
    if (value===0) return toward>0?Number.MIN_VALUE:-Number.MIN_VALUE;
    const buffer=new ArrayBuffer(8), view=new DataView(buffer);
    view.setFloat64(0,value,false);
    let bits=view.getBigUint64(0,false);
    bits+=((toward>value)===(value>0))?1n:-1n;
    view.setBigUint64(0,bits,false);
    return view.getFloat64(0,false);
  }
  const outwardUnit = value => Number.isFinite(value)
    ? [Math.max(0,nextAfter(value,-Infinity)),Math.min(1,nextAfter(value,Infinity))]
    : [0,1];

  function expanded(value,steps=8) {
    if (!Number.isFinite(value)) return [-Infinity,Infinity];
    let lo=value,hi=value;
    for (let i=0;i<steps;i++) {
      lo=nextAfter(lo,-Infinity); hi=nextAfter(hi,Infinity);
    }
    return [lo,hi];
  }
  const intervalAdd = ([alo,ahi],[blo,bhi]) => [alo+blo,ahi+bhi];
  const intervalMul = ([alo,ahi],[blo,bhi]) => {
    const values=[alo*blo,alo*bhi,ahi*blo,ahi*bhi];
    return [Math.min(...values),Math.max(...values)];
  };
  function squaredInterval([lo,hi]) {
    const minimum=lo<=0&&hi>=0?0:Math.min(lo*lo,hi*hi);
    return [minimum,Math.max(lo*lo,hi*hi)];
  }
  function rationalNumber(x) {
    if (!x.n) return 0;
    const value=positiveRatioNumber(absBig(x.n),x.d);
    return x.n<0n?-value:value;
  }
  function enclosedSetStatus(lower,upper,qBounds) {
    const [ll,lh]=expanded(rationalNumber(lower));
    const [ul,uh]=expanded(rationalNumber(upper));
    const [ql,qh]=qBounds;
    if (uh < -qh || ll > qh) return "none";
    if (lh <= -qh && ul >= qh) return "full";
    const nonempty=ul >= -ql && lh <= ql;
    const proper=ll > -ql || uh < ql;
    return nonempty&&proper?"partial":"unknown";
  }
  const add = (a, b) => a.map((x, i) => x + b[i]);
  const sub = (a, b) => a.map((x, i) => x - b[i]);
  const mul = (a, s) => a.map(x => s * x);
  const norm = a => Math.hypot(...a);
  const wrap = a => {
    const remainder=a%TAU;
    return remainder<0?remainder+TAU:remainder;
  };
  const clamp = (x, low, high) => Math.max(low, Math.min(high, x));

  function direction(lambda, beta) {
    const lq=cardinalIndex(lambda), bq=cardinalIndex(beta);
    if (lq!==null&&bq!==null) {
      if (bq===0) return [0,0,1];
      if (bq===2) return [0,0,-1];
      const basis=[[1,0],[0,1],[-1,0],[0,-1]][lq];
      const sign=bq===1?1:-1;
      return [sign*basis[0],sign*basis[1],0];
    }
    const lam=angleNumber(lambda), bet=angleNumber(beta), radial=Math.sin(bet);
    const result=[Math.cos(lam)*radial,Math.sin(lam)*radial,Math.cos(bet)];
    const lambdaRadius=lambda?.kind==="derived"
      ? Math.max(lam-lambda.lower,lambda.upper-lam):0;
    const betaRadius=beta?.kind==="derived"
      ? Math.max(bet-beta.lower,beta.upper-bet):0;
    const planarError=64*Number.EPSILON+2*(lambdaRadius+betaRadius);
    const polarError=32*Number.EPSILON+betaRadius;
    const decisionBounds=[
      [result[0]-planarError,result[0]+planarError],
      [result[1]-planarError,result[1]+planarError],
      [result[2]-polarError,result[2]+polarError],
    ];
    const provenance={lambda,beta,decisionBounds,
      uncertaintyReason:"rounded trigonometric direction"};
    directionProvenance.set(result,provenance);
    Object.defineProperty(result,"slice",{enumerable:false,configurable:false,
      value:function(...args) {
        const copy=Array.prototype.slice.apply(this,args);
        if (copy.length===result.length&&copy.every((value,index)=>value===result[index])) {
          directionProvenance.set(copy,provenance);
          Object.defineProperty(copy,"slice",Object.getOwnPropertyDescriptor(result,"slice"));
        }
        return copy;
      }});
    return result;
  }

  function polar(d, previousAzimuth = 0) {
    const projected = Math.hypot(d[0], d[1]);
    return [Math.atan2(projected, d[2]),
      projected <= EPS ? previousAzimuth : Math.atan2(d[1], d[0])];
  }

  function shell(a, b, c, p, d) {
    const provenance=directionProvenance.get(d)||null;
    const directionBounds=provenance?.decisionBounds||null;
    const aInfo=scalarInfo(a),bInfo=scalarInfo(b),cInfo=scalarInfo(c);
    const pInfo=pointScalarInfos(p),dInfo=d.map(scalarInfo);
    const av=aInfo.value,bv=bInfo.value,cv=cInfo.value;
    const pv=pInfo.map(item=>item.value),dv=dInfo.map(item=>item.value);
    const W = sub(pv,mul(dv,cv));
    const L = norm(W);
    const inner = Math.abs(av-bv);
    const outer = av+bv;
    const scale = Math.max(outer,cv,norm(pv));
    const tol = EPS*scale;
    const terms=exactTerms(aInfo,bInfo,cInfo,pInfo);
    let decision="unknown",boundaryKind="unresolved",qExact=null,qBounds=null;
    let constructedContact=false,circleCertificate=null;
    if (terms&&provenance) {
      const section=circleCoverage(a,b,c,p,provenance.lambda);
      if (section.status!=="unknown") {
        const beta=canonicalPhase(angleNumber(provenance.beta));
        const inside=contains(section,provenance.beta);
        const detail=section.contactDetails?.find(row=>row.beta===beta);
        const closedEndpoint=beta!==0&&section.intervals.some(([lo,hi])=>beta===lo||beta===hi);
        if (section.status==="full") {
          decision="yes"; boundaryKind="interior";
        } else if (section.status==="none") {
          decision="no"; boundaryKind="excluded-by-circle";
        } else if (inside&&(detail||closedEndpoint)) {
          decision="yes"; constructedContact=true;
          boundaryKind=detail?`${detail.boundary}-contact`:"constructed-shell-contact";
        }
        circleCertificate={status:section.status,beta,inside,
          boundary:detail?.boundary||null};
      }
    }
    if (decision==="unknown"&&terms&&directionBounds) {
      const pBounds=terms.p.map(value=>expanded(rationalNumber(value)));
      let dotBounds=[0,0];
      for (let i=0;i<3;i++) {
        dotBounds=intervalAdd(dotBounds,intervalMul(pBounds[i],directionBounds[i]));
      }
      qBounds=intervalMul([2,2],intervalMul(expanded(rationalNumber(terms.c)),dotBounds));
      const [ll,lh]=expanded(rationalNumber(terms.lower));
      const [ul,uh]=expanded(rationalNumber(terms.upper));
      if (lh<=qBounds[0]&&qBounds[1]<=ul) {
        decision="yes"; boundaryKind="interior";
      } else if (qBounds[1]<ll) {
        decision="no"; boundaryKind="outside-outer";
      } else if (qBounds[0]>uh) {
        decision="no"; boundaryKind="inside-inner";
      }
    } else if (decision==="unknown"&&terms&&dInfo.every(item=>item.exact)) {
      const dot=terms.p.map((value,index)=>rmul(value,dInfo[index].exact)).reduce(radd,RZERO);
      qExact=rmul(rmul(RTWO,terms.c),dot);
      const lowerCmp=rcmp(qExact,terms.lower),upperCmp=rcmp(qExact,terms.upper);
      decision=lowerCmp>=0&&upperCmp<=0?"yes":"no";
      boundaryKind=decision==="yes"
        ? lowerCmp===0&&upperCmp===0?"outer-and-inner-contact"
          :lowerCmp===0?"outer-contact":upperCmp===0?"inner-contact":"interior"
        :lowerCmp<0?"outside-outer":"inside-inner";
    }
    const p2=pv.reduce((sum,value)=>sum+value*value,0);
    const A=p2+cv*cv;
    const lowerScalar=A-outer*outer, upperScalar=A-inner*inner;
    const directionScalar=2*cv*pv.reduce((sum,value,index)=>sum+value*dv[index],0);
    const numericalFeasible=L>=inner-tol&&L<=outer+tol;
    const exactContact=decision==="yes"&&(constructedContact||boundaryKind.includes("contact"));
    // `contact` is the historical drawing/IK diagnostic. The authoritative
    // equality is `referenceContact`/`exactContact`; never use the former to
    // turn an excluded direction into a YES decision.
    const numericalContact=Math.abs(L-inner)<=tol||Math.abs(L-outer)<=tol;
    const support=terms&&qExact?{lower:rationalText(terms.lower),q:rationalText(qExact),
      upper:rationalText(terms.upper),comparison:`${rationalText(terms.lower)} <= ${rationalText(qExact)} <= ${rationalText(terms.upper)}`}
      :terms&&qBounds?{lower:rationalText(terms.lower),qBounds,upper:rationalText(terms.upper)}:null;
    return {W,L,inner,outer,tol,referenceTol:0,contactSnapTol:0,
      lowerScalar,upperScalar,directionScalar,support,boundaryKind,circleCertificate,
      analyticalStatus:decision==="unknown"?null:decision,numericalStatus:numericalFeasible?"yes":"no",
      uncertaintyReason:decision==="unknown"&&directionBounds
        ? provenance?.uncertaintyReason||"derived direction":null,
      undecidedInequality:decision==="unknown"&&directionBounds
        ? "lower <= 2c(p dot d) <= upper":null,
      referenceFeasible:decision==="yes",feasible:decision==="yes",
      referenceDecision:decision,decision,referenceContact:exactContact,exactContact,
      numericalContact,contact:numericalContact,
      unitNormError:Math.abs(dv.reduce((sum,value)=>sum+value*value,0)-1)};
  }

  function radialCoverage(a, b, c, p) {
    const av=scalarNumber(a),bv=scalarNumber(b),cv=scalarNumber(c);
    const pv=p.map(scalarNumber);
    const rho = norm(pv);
    const min = Math.abs(rho-cv);
    const max = rho+cv;
    const inner = Math.abs(av-bv);
    const outer = av+bv;
    const tol = EPS * Math.max(outer, max);
    if (min >= inner - tol && max <= outer + tol) return "full";
    return max < inner - tol || min > outer + tol ? "none" : "partial";
  }

  function directionCoverage(a, b, c, p) {
    const aInfo=scalarInfo(a),bInfo=scalarInfo(b),cInfo=scalarInfo(c),pInfo=pointScalarInfos(p);
    const terms=exactTerms(aInfo,bInfo,cInfo,pInfo);
    const numericalStatus=radialCoverage(a,b,c,p);
    if (!terms) return {status:"unknown",referenceStatus:null,numericalStatus,
      analyticalStatus:null,cosineInterval:[],fraction:null,fractionInterval:[0,1],
      areaSteradians:null,rawCosineBounds:null,rawCosineUncertaintyBound:null,
      conditioningOverflow:false,constant:false,constantContact:false,
      boundaryKind:"unresolved",uncertaintyReason:"derived sphere input",
      undecidedInequality:"lower <= q <= upper"};
    const S=rmul(rmul(RFOUR,rsquare(terms.c)),terms.p2);
    const classification=classifySet(terms.lower,terms.upper,S);
    let interval=[],fraction=0,raw=null;
    if (classification.status==="full") { interval=[-1,1]; fraction=1; }
    else if (classification.status==="partial") {
      raw=[signedRootRatio(terms.lower,S),signedRootRatio(terms.upper,S)];
      interval=[cmpNegRoot(terms.lower,S)<=0?-1:raw[0],
        cmpRoot(terms.upper,S)>=0?1:raw[1]];
      fraction=Math.max(0,(interval[1]-interval[0])/2);
    } else if (S.n) raw=[signedRootRatio(terms.lower,S),signedRootRatio(terms.upper,S)];
    let fractionExact=null;
    let fractionInterval=[fraction,fraction];
    if (classification.status==="partial") {
      const root=exactRationalSqrt(S);
      if (root) {
        const lower=cmpNegRoot(terms.lower,S)<=0?rneg(RONE):rdiv(terms.lower,root);
        const upper=cmpRoot(terms.upper,S)>=0?RONE:rdiv(terms.upper,root);
        const exact=rdiv(rsub(upper,lower),RTWO);
        fraction=rationalNumber(exact);
        const rounded=binaryRational(fraction),comparison=rcmp(rounded,exact);
        fractionInterval=comparison===0?[fraction,fraction]
          :comparison<0?[fraction,nextAfter(fraction,Infinity)]
          :[nextAfter(fraction,-Infinity),fraction];
        fractionExact=rationalText(exact);
      } else {
        let lo=fraction,hi=fraction;
        for (let step=0;step<16;step++) {
          lo=nextAfter(lo,-Infinity); hi=nextAfter(hi,Infinity);
        }
        fractionInterval=[Math.max(0,lo),Math.min(1,hi)];
      }
    }
    const constantContact=classification.status==="full"&&classification.constant
      && (rcmp(terms.lower,RZERO)===0||rcmp(terms.upper,RZERO)===0);
    return {status:classification.status,decisionStatus:classification.status,
      analyticalStatus:classification.status,referenceStatus:classification.status,numericalStatus,
      boundaryKind:classification.boundaryKind,cosineInterval:interval,fraction,fractionInterval,
      fractionExact,
      areaSteradians:4*Math.PI*fraction,rawCosineBounds:raw,
      rawCosineUncertaintyBound:0,conditioningOverflow:false,
      constant:classification.constant,constantContact,contactToleranceLength:0,
      support:{lower:rationalText(terms.lower),upper:rationalText(terms.upper),
        squaredAmplitude:rationalText(S)}};
  }

  function stableAcosRatio(x,S) {
    const plus=cmpRoot(x,S),minus=cmpNegRoot(x,S);
    if (plus===0) return 0;
    if (minus===0) return Math.PI;
    const square=rsquare(x),remainder=rsub(S,square);
    if (remainder.n<0n) throw new Error("Boundary lies outside attainable scalar range");
    const cosine=Math.sqrt(positiveRatRatio(square,S))*(x.n<0n?-1:1);
    const sine=Math.sqrt(positiveRatRatio(remainder,S));
    return Math.atan2(sine,cosine);
  }

  function phaseCenter(k,z) {
    if (!k.n) return z.n<0n?Math.PI:0;
    if (!z.n) return k.n<0n?3*Math.PI/2:Math.PI/2;
    return wrap(Math.atan2(positiveRatioNumber(absBig(k.n)*z.d,k.d*absBig(z.n))
      *(k.n<0n?-1:1),z.n<0n?-1:1));
  }

  function canonicalPhase(value) {
    const result=wrap(value);
    return Object.is(result,-0)||result===TAU?0:result;
  }

  function splitClosedArc(lo,hi) {
    if (!(hi>=lo) || hi-lo>TAU) throw new Error("Invalid periodic arc");
    const shift=Math.floor(lo/TAU);
    lo-=shift*TAU; hi-=shift*TAU;
    if (lo<0) { lo+=TAU; hi+=TAU; }
    if (hi<=TAU) return [[lo,hi]];
    return [[0,hi-TAU],[lo,TAU]];
  }

  function circleCoverage(a, b, c, p, lambda) {
    const aInfo=scalarInfo(a),bInfo=scalarInfo(b),cInfo=scalarInfo(c),pInfo=pointScalarInfos(p);
    const terms=exactTerms(aInfo,bInfo,cInfo,pInfo),basis=planeBasis(lambda);
    const av=aInfo.value,bv=bInfo.value,cv=cInfo.value,pv=pInfo.map(item=>item.value);
    const kValue=pv[0]*basis.cos+pv[1]*basis.sin,zValue=pv[2];
    const qAmplitude=2*Math.abs(cv)*Math.hypot(kValue,zValue);
    const AValue=pv.reduce((sum,value)=>sum+value*value,0)+cv*cv;
    const wristRange=[Math.sqrt(Math.max(0,AValue-qAmplitude)),
      Math.sqrt(Math.max(0,AValue+qAmplitude))];
    if (!terms) return {status:"unknown",decisionStatus:"unknown",referenceStatus:null,
      analyticalStatus:null,numericalStatus:"unknown",intervals:[],closedIntervals:[],
      contacts:[],contactDetails:[],singletons:[],measure:0,fraction:0,fractionInterval:[0,1],
      uncertaintyReason:"derived circle input",undecidedInequality:"lower <= q(beta) <= upper",
      boundaryKind:"unresolved",constantContact:false,wristRange};

    const k=radd(rmul(terms.p[0],basis.cosExact),rmul(terms.p[1],basis.sinExact));
    const R2=radd(rsquare(k),rsquare(terms.p[2]));
    const S=rmul(rmul(RFOUR,rsquare(terms.c)),R2);
    const classification=classifySet(terms.lower,terms.upper,S);
    const numericalStatus=classification.status;
    let projectionBounds=null,amplitudeBounds=null;
    let status=classification.status;
    if (basis.uncertain) {
      const pxBounds=expanded(rationalNumber(terms.p[0]));
      const pyBounds=expanded(rationalNumber(terms.p[1]));
      projectionBounds=intervalAdd(intervalMul(pxBounds,basis.cosBounds),
        intervalMul(pyBounds,basis.sinBounds));
      const zBounds=expanded(rationalNumber(terms.p[2]));
      const r2Bounds=intervalAdd(squaredInterval(projectionBounds),squaredInterval(zBounds));
      const cBounds=expanded(Math.abs(rationalNumber(terms.c)));
      const nominalBounds=[2*Math.max(0,cBounds[0])*Math.sqrt(Math.max(0,r2Bounds[0])),
        2*cBounds[1]*Math.sqrt(Math.max(0,r2Bounds[1]))];
      amplitudeBounds=[Math.max(0,nextAfter(nominalBounds[0],-Infinity)),
        nextAfter(nominalBounds[1],Infinity)];
      status=enclosedSetStatus(terms.lower,terms.upper,amplitudeBounds);
    }
    const uncertain=status==="unknown";
    const center=S.n?phaseCenter(k,terms.p[2]):0;
    let intervals=[],contacts=[],contactDetails=[],singletons=[],measure=0;
    let alphaLo=null,alphaHi=null;

    const contactRoots=(value,boundary) => {
      if (cmpRoot(value,S)>0||cmpNegRoot(value,S)<0) return [];
      const angle=stableAcosRatio(value,S);
      const roots=angle===0||angle===Math.PI
        ? [canonicalPhase(center+angle)]
        : [canonicalPhase(center-angle),canonicalPhase(center+angle)].sort((x,y)=>x-y);
      roots.forEach(beta=>contactDetails.push({beta,boundary,closed:true}));
      return roots;
    };

    if (classification.status==="full") {
      intervals=[[0,TAU]]; measure=TAU;
      if (S.n) {
        if (cmpNegRoot(terms.lower,S)>=0&&cmpRoot(terms.lower,S)<=0) {
          contacts.push(...contactRoots(terms.lower,"outer"));
        }
        if (cmpNegRoot(terms.upper,S)>=0&&cmpRoot(terms.upper,S)<=0) {
          contacts.push(...contactRoots(terms.upper,"inner"));
        }
      }
    } else if (classification.status==="partial") {
      const outerSingleton=cmpRoot(terms.lower,S)===0;
      const innerSingleton=cmpNegRoot(terms.upper,S)===0;
      if (outerSingleton||innerSingleton) {
        const point=canonicalPhase(center+(innerSingleton?Math.PI:0));
        singletons=[point]; contacts=[point];
        contactDetails=[{beta:point,boundary:innerSingleton?"inner":"outer",closed:true}];
      } else {
        alphaLo=cmpRoot(terms.upper,S)>=0?0:stableAcosRatio(terms.upper,S);
        alphaHi=cmpNegRoot(terms.lower,S)<=0?Math.PI:stableAcosRatio(terms.lower,S);
        if (alphaLo===0) intervals=splitClosedArc(center-alphaHi,center+alphaHi);
        else if (alphaHi===Math.PI) {
          intervals=splitClosedArc(center+alphaLo,center+TAU-alphaLo);
        } else {
          intervals=[...splitClosedArc(center+alphaLo,center+alphaHi),
            ...splitClosedArc(center-alphaHi,center-alphaLo)];
        }
        intervals.sort((left,right)=>left[0]-right[0]);
        measure=2*(alphaHi-alphaLo);
        if (cmpNegRoot(terms.lower,S)>=0&&cmpRoot(terms.lower,S)<=0) {
          contacts.push(...contactRoots(terms.lower,"outer"));
        }
        if (cmpNegRoot(terms.upper,S)>=0&&cmpRoot(terms.upper,S)<=0) {
          contacts.push(...contactRoots(terms.upper,"inner"));
        }
        contacts=[...new Set(contacts)].sort((x,y)=>x-y);
      }
    }
    const fraction=measure/TAU;
    const fractionInterval=uncertain||basis.uncertain&&status==="partial"?[0,1]
      :classification.status==="partial"&&!singletons.length?outwardUnit(fraction):[fraction,fraction];
    const constantContact=classification.status==="full"&&classification.constant
      && (rcmp(terms.lower,RZERO)===0||rcmp(terms.upper,RZERO)===0);
    return {status,decisionStatus:status,
      referenceStatus:basis.cardinal!==null?classification.status:null,
      analyticalStatus:basis.cardinal!==null?classification.status:null,numericalStatus,
      intervals,closedIntervals:intervals.map(([lo,hi])=>({lo,hi,loClosed:true,hiClosed:true})),
      contacts,contactDetails,singletons,measure,fraction,fractionInterval,
      uncertaintyReason:uncertain?basis.uncertaintyReason:null,
      inputUncertainty:basis.uncertain?basis.uncertaintyReason:null,
      undecidedInequality:uncertain?"derived plane projection versus closed shell bounds":null,
      boundaryKind:uncertain?"unresolved":classification.boundaryKind,constantContact,wristRange,
      support:{lower:rationalText(terms.lower),upper:rationalText(terms.upper),
        squaredAmplitude:rationalText(S),projection:rationalText(k),
        projectionBounds,amplitudeBounds},
      center,alphaLo,alphaHi};
  }

  function contains(result, beta) {
    const b=canonicalPhase(angleNumber(beta));
    const includes=value=>result.intervals.some(([lo,hi])=>value>=lo&&value<=hi)
      ||result.singletons.some(point=>value===point);
    return includes(b)||(b===0&&includes(TAU));
  }

  const ry = ([x,y,z], q) => [Math.cos(q)*x + Math.sin(q)*z, y, -Math.sin(q)*x + Math.cos(q)*z];
  const rz = ([x,y,z], q) => [Math.cos(q)*x - Math.sin(q)*y, Math.sin(q)*x + Math.cos(q)*y, z];

  function sourceKinematics(a, b, c, [q1,q2,q3,q4,q5], withFrames) {
    // Same home axes as build_positive_control_arm: shoulder z/y, elbow y,
    // wrist z/y, home pointing +x. Apply the local rotations right-to-left.
    const proximal = v => rz(ry(v, q2+q3), q1);
    const E = rz(ry([a,0,0], q2), q1);
    const W = add(E, proximal([b,0,0]));
    const d = proximal(rz(ry([1,0,0], q5), q4));
    const result = { E, W, P: add(W, mul(d,c)), d };
    if (withFrames) {
      const O = [0,0,0];
      const yaw = v => rz(v,q1);
      const shoulder = v => yaw(ry(v,q2));
      const wrist = v => proximal(rz(v,q4));
      const frames = [v => v, yaw, shoulder, proximal, wrist, v => wrist(ry(v,q5))];
      const world = [[1,0,0],[0,1,0],[0,0,1]];
      const anchors = [O,O,E,W,W];
      const homeAxis = [2,1,1,2,1];
      result.joints = anchors.map((anchor,i) => ({
        anchor, axis: frames[i](world[homeAxis[i]]),
        upstreamBasis: world.map(frames[i]), basis: world.map(frames[i+1]),
      }));
    }
    return result;
  }

  const sourceFK = (a,b,c,q) => sourceKinematics(a,b,c,q,false);
  const sourceFrames = (a,b,c,q) => sourceKinematics(a,b,c,q,true);

  function pose(a,b,c,p,d,elbowSign=1) {
    if (elbowSign !== 1 && elbowSign !== -1) throw new RangeError("Elbow sign must be +1 or -1");
    const candidate = shell(a,b,c,p,d);
    if (candidate.decision!=="yes") return {...candidate, valid:false};
    const av=scalarNumber(a),bv=scalarNumber(b),cv=scalarNumber(c);
    const pv=p.map(scalarNumber),dv=d.map(scalarNumber);
    const [x,y,z] = candidate.W;
    const h = Math.hypot(x,y);
    const R = candidate.L;
    const q1 = h <= candidate.tol ? 0 : Math.atan2(y,x);
    const s = av+bv;
    const lo = Math.abs(av-bv);
    const factor = [s-R,s+R,R-lo,R+lo].reduce((product,f) => product * Math.max(f,0), 1);
    const q3 = Math.atan2(elbowSign*Math.sqrt(factor),R*R-av*av-bv*bv);
    const folded = R <= candidate.tol && lo <= candidate.tol;
    const q2 = folded ? 0 : Math.atan2(-z,h)-Math.atan2(bv*Math.sin(q3),av+bv*Math.cos(q3));
    const local = ry(rz(dv,-q1),-q2-q3);
    const wristProjection = Math.hypot(local[0],local[1]);
    const q4 = wristProjection <= EPS ? 0 : Math.atan2(local[1],local[0]);
    const q5 = Math.atan2(-local[2],wristProjection);
    const jointAngles = [q1,q2,q3,q4,q5];
    const fk = sourceFK(av,bv,cv,jointAngles);
    const positionError = norm(sub(fk.P,pv));
    const pointingError = norm(sub(fk.d,dv));
    return {...candidate,...fk,jointAngles,positionError,pointingError,
      singular: folded || candidate.contact || wristProjection <= EPS || h <= candidate.tol,
      valid: positionError <= 1e-10*Math.max(s,cv,norm(pv)) && pointingError <= 1e-10 };
  }

  // These ordered contrasts use physical a,b,c and then virtual ground rho.
  // The exact affine intersection uses the same forms with integer numerators.
  const uForm = (a,b,c,r) => a+b-c-r;
  const vForm = (a,b,c,r) => a-b+c-r;
  const wForm = (a,b,c,r) => a-b-c+r;
  function atlasMembership(a,b,c,r) {
    const total = a+b+c+r;
    if (!(a>0 && b>0 && c>=0 && r>=0 && Number.isFinite(total))) return 0;
    if (Math.max(a,b,c,r)/total > .5+EPS) return 0;
    const u = uForm(a,b,c,r)/total, v = vForm(a,b,c,r)/total, w = wForm(a,b,c,r)/total;
    return u>=-EPS && Math.min(v,w)<=EPS && Math.max(v,w)>=-EPS ? 3 : 1;
  }

  function atlas(a,b,c,r) {
    const total = a+b+c+r;
    const x = [a,b,c,r].map(length => length/total);
    const u = uForm(a,b,c,r)/total, v = vForm(a,b,c,r)/total, w = wForm(a,b,c,r)/total;
    const membership = atlasMembership(a,b,c,r);
    const assembly = Boolean(membership & 1), full = Boolean(membership & 2);
    const ordered = [...x].sort((left,right) => left-right);
    const grashofMargin = ordered[1]+ordered[2]-ordered[0]-ordered[3];
    return {x,u,v,w,assembly,full,origin:r===0,
      assemblyBoundary:assembly && Math.abs(ordered[3]-.5)<=EPS,
      taskEquality:full && [u,v,w].some(value => Math.abs(value)<=EPS),
      grashof:!assembly ? "unassemblable" : Math.abs(grashofMargin)<=EPS
        ? "equality" : grashofMargin>0 ? "strict" : "non-grashof"};
  }

  function decimalParts(value) {
    // Slider numbers use their shortest round-trip decimal representation.
    // Frozen decimal strings go through without a binary conversion.
    const match = String(value).match(/^(\d+)(?:\.(\d*))?(?:e([+-]?\d+))?$/i);
    if (!match || !Number.isFinite(Number(value))) {
      throw new RangeError("Expected finite nonnegative decimal lengths");
    }
    const fraction = match[2] || "";
    return [BigInt(match[1]+fraction), Number(match[3] || 0)-fraction.length];
  }

  function workspaceIntervals(a,b,c) {
    const parts = [a,b,c].map(decimalParts);
    const power = Math.min(...parts.map(([,exp]) => exp));
    const lengths = parts.map(([n,exp]) => n*10n**BigInt(exp-power));
    const [A,B,C] = lengths, total = A+B+C;
    if (A<=0n || B<=0n) throw new RangeError("Proximal lengths must be positive");
    const home = [A,B,C,0n], end = [0n,0n,0n,total];
    const // eta = n/d. Each form below is affine in eta.
      assemblyPlanes = home.flatMap((_,i) => [
        x => x[i], x => 2n*x[i]-total,
      ]);
    const forms = [...assemblyPlanes, ...[uForm,vForm,wForm].map(form => x => form(...x))];
    const breaks = [[0n,1n],[1n,1n]];
    for (const form of forms) {
      let n = form(home), d = n-form(end);
      if (d<0n) { n=-n; d=-d; }
      if (n>0n && n<d) breaks.push([n,d]);
    }
    const compare = ([n,d],[m,e]) => n*e-m*d;
    breaks.sort((left,right) => Math.sign(Number(compare(left,right))));
    const knots = breaks.filter((value,i) => !i || compare(value,breaks[i-1])!==0n);
    const membership = ([n,d]) => {
      const r = total*n;
      const x = lengths.map(value => value*(d-n)).concat(r);
      if (x.some(value => value<0n || 2n*value>total*d)) return 0;
      const u = uForm(...x), v = vForm(...x), w = wForm(...x);
      return u>=0n && ((v<=0n && w>=0n) || (v>=0n && w<=0n)) ? 3 : 1;
    };
    const cells = [[],[]];
    function accept(bits,lo,hi) {
      cells.forEach((intervals,i) => {
        if (!(bits & (1 << i))) return;
        const previous = intervals[intervals.length-1];
        if (previous && compare(previous[1],lo)===0n) previous[1] = hi;
        else intervals.push([lo,hi]);
      });
    }
    knots.forEach((left,i) => {
      accept(membership(left),left,left);
      const right = knots[i+1];
      if (right) {
        const [n,d] = left, [m,e] = right;
        accept(membership([n*e+m*d,2n*d*e]),left,right);
      }
    });
    // Invert eta and round the rational radius only at the API boundary.
    function radius([n,d]) {
      const a = total*n, b = d-n;
      const whole = a/b, remainder = a%b;
      if (!remainder) return Number(`${whole}e${power}`);
      const digits = 24 + Math.max(0,b.toString().length-a.toString().length);
      return Number(`${a*10n**BigInt(digits)/b}e${power-digits}`);
    }
    const [reachable,full] = cells.map(intervals => intervals.map(pair => pair.map(radius)));
    return {reachable,full};
  }

  function radialIntervals(a,b,c) {
    const maximum = a+b-c;
    const gap = Math.abs(a-b);
    const tol = EPS*Math.max(a+b,c);
    if (maximum < -tol) return [];
    const intervals = [];
    const innerEnd = Math.min(c-gap,maximum);
    if (innerEnd >= -tol) intervals.push([0,Math.max(0,innerEnd)]);
    const outerStart = c+gap;
    if (outerStart <= maximum+tol) intervals.push([outerStart,Math.max(outerStart,maximum)]);
    if (intervals.length===2 && intervals[0][1]+tol>=intervals[1][0]) {
      return [[0,intervals[1][1]]];
    }
    return intervals;
  }

  return { TAU, EPS, binary64, derived, cardinal, direction, polar, shell,
    radialCoverage, directionCoverage,
    circleCoverage, contains,
    sourceFK, sourceFrames, pose, atlas, atlasMembership, workspaceIntervals, radialIntervals };
})();

if (typeof module !== "undefined") module.exports = PointingMath;
