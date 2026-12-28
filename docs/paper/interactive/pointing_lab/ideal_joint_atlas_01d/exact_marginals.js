/* Exact authored signs for the browser marginal images. Plot angles remain binary64. */
"use strict";
const IdealMarginals=(()=>{
  const E=IdealExact,{plus:add,minus:sub,times:mul,divide:div,squared:sq,compare:cmp,rational:R,
    toNumber:num,magnitude:abs,half,decode}=E;
  const pi=Math.PI,tau=pi*2,Z=R(0n),O=R(1n),N=R(-1n),T=R(2n),F=R(4n);
  const neg=x=>mul(N,x), min=(a,b)=>cmp(a,b)<0?a:b,max=(a,b)=>cmp(a,b)<0?b:a;
  const sign=x=>cmp(x,Z), sqrt=x=>Math.sqrt(num(x));
  const wrap=t=>{const k=t%tau;return k<0?k+tau:k;};
  const full=[[0,tau]];
  const fold=(lo,hi)=>lo===0&&hi===pi?full:[[lo,hi],hi===0?[0,0]:[tau-hi,tau-lo]];
  function isqrt(n){
    if(n<2n)return n;
    let x=1n<<BigInt(Math.ceil(n.toString(2).length/2));
    for(;;){const y=(x+n/x)>>1n;if(y>=x)return x;x=y;}
  }
  function root(a,b=Z,d=Z){
    if(!b[0]||!d[0])return [a,Z,Z];
    const u=isqrt(d[0]),v=isqrt(d[1]);
    return u*u===d[0]&&v*v===d[1]?[add(a,mul(b,R(u,v))),Z,Z]:[a,b,d];
  }
  function rootSign([a,b,d]){
    if(!a[0])return sign(b);
    if(!b[0]||sign(a)===sign(b))return sign(a);
    return sign(a)*sign(sub(sq(a),mul(sq(b),d)));
  }
  const rootShift=([a,b,d],x)=>[add(a,x),b,d];
  const rootScale=([a,b,d],x)=>[mul(a,x),mul(b,x),d];
  const rootSquare=([a,b,d])=>[add(sq(a),mul(sq(b),d)),mul(T,mul(a,b)),d];
  function rootAdd(a,b){
    if(!a[1][0])return rootShift(b,a[0]);
    if(!b[1][0])return rootShift(a,b[0]);
    return [add(a[0],b[0]),add(a[1],b[1]),a[2]];
  }
  function rootDiv(x,y){
    if(!y[1][0])return rootScale(x,div(O,y[0]));
    const [a,b,d]=x,[c,e]=y,denom=sub(sq(c),mul(sq(e),d));
    return [div(sub(mul(a,c),mul(mul(b,e),d)),denom),div(sub(mul(b,c),mul(a,e)),denom),d];
  }
  function rootCompare(a,b){
    const u=rootShift(a,neg(b[0])),left=rootSign(u),right=sign(b[1]);
    if(left!==right)return Math.sign(left-right);
    return left*rootSign(rootShift(rootSquare(u),neg(mul(sq(b[1]),b[2]))));
  }
  const lesser=(a,b)=>rootCompare(a,b)<=0?a:b;
  function rootValue([a,b,d]){
    const left=num(a),right=num(b)*sqrt(d);
    if(a[0]&&b[0]&&sign(a)!==sign(b))return num(sub(sq(a),mul(sq(b),d)))/(left-right);
    return left+right;
  }
  function polynomial([a,b,c],x){return rootShift(rootAdd(rootScale(rootSquare(x),a),rootScale(x,b)),c);}
  function roots([a,b,c]){
    if(!a[0])return b[0]?[root(div(neg(c),b))]:[];
    const D=sub(sq(b),mul(F,mul(a,c)));
    if(sign(D)<0)return [];
    const d=div(O,mul(T,a)),center=mul(neg(b),d);
    return D[0]?[root(center,d,D),root(center,neg(d),D)]:[root(center)];
  }
  function cones(theta,halfwidth){
    if(halfwidth===pi/2)return full;
    return [theta,theta+pi].flatMap(center=>{
      const lo=wrap(center-halfwidth),hi=wrap(center+halfwidth);
      return lo<=hi?[[lo,hi]]:[[lo,tau],[0,hi]];
    });
  }
  function yaw(a,b,c,R2,r2,theta){
    const m=abs(sub(a,b)),c2=sq(c),delta=sub(R2,c2),cap=min(c2,r2);
    const demand=max(m,div(abs(delta),add(a,b))),G2=sub(R2,cap),L2=sub(c2,cap);
    const gap=sub(sub(sq(demand),G2),L2);
    const limit=sign(gap)<=0||cmp(sq(gap),mul(F,mul(G2,L2)))<=0?cap:
      sub(c2,sq(half(sub(demand,div(delta,demand)))));
    const side=cmp(limit,r2);
    if(side===0)return {arcs:full};
    if(sign(limit)<0||side>0)return {open:true};
    const phi=Math.atan2(sqrt(div(limit,r2)),sqrt(div(sub(r2,limit),r2)));
    return phi===pi/2||phi===0&&limit[0]!==0n?{open:true}:{arcs:cones(theta,phi)};
  }
  function elbow(a,b,c,R2,exact){
    if(exact.elbowFull)return {arcs:full};
    const base=div(sub(add(R2,sq(c)),add(sq(a),sq(b))),mul(T,mul(a,b))),slope=div(c,mul(a,b));
    const angle=d=>{
      const Hi=root(add(O,base),d,R2),Lo=root(sub(O,base),neg(d),R2);
      if(rootSign(Hi)<=0)return pi;
      if(rootSign(Lo)<=0)return 0;
      const h=rootValue(Hi),l=rootValue(Lo);
      return Math.atan2(Math.sqrt(h)*Math.sqrt(l),(h-l)/2);
    };
    const lo=angle(slope),hi=angle(neg(slope));
    if(lo===0&&hi===pi)return {open:true};
    return {arcs:fold(lo,hi)};
  }
  function exactFullPitch(a,b,c,R2,r2,z2){
    const delta=div(abs(sub(add(sq(b),sq(c)),add(R2,sq(a)))),mul(T,a)),k=div(mul(b,c),a);
    if(cmp(k,delta)<0||cmp(z2,sq(sub(k,delta)))>0)return false;
    if(cmp(b,c)<=0)return true;
    const limit=sq(add(k,delta));
    if(cmp(r2,limit)>0)return false;
    if(z2[0]&&cmp(sq(delta),z2)<=0&&cmp(mul(r2,sub(z2,sq(delta))),mul(sq(k),z2))>0)return false;
    return cmp(sq(z2),mul(sq(delta),R2))>0||cmp(R2,limit)<=0;
  }
  function pitch(a,b,c,R2,r2,z2,z){
    if(!R2[0]||exactFullPitch(a,b,c,R2,r2,z2))return {arcs:full};
    const amplitude=mul(F,mul(sq(a),R2)),base=add(R2,sq(a));
    const lowsq=sq(sub(b,c)),highsq=sq(add(b,c));
    const events=[];
    for(const side of [-1,1]){
      const H=side*sqrt(r2),center=Math.atan2(z,H);
      for(const bound of [lowsq,highsq]){
        const change=sub(bound,base),ratio=div(sq(change),amplitude),test=cmp(ratio,O);
        if(test===0)events.push(wrap(sign(change)<0?Math.atan2(-z,-H):center));
        else if(test<0){
          const width=Math.atan2(sqrt(sub(O,ratio)),(sign(change)<0?-1:1)*sqrt(ratio));
          events.push(wrap(center-width),wrap(center+width));
        }
      }
    }
    const ordered=[...new Set(events)].sort((a,b)=>a-b);
    const arcs=ordered.map(value=>[value,value]);
    const accepted=t=>{
      const scale=add(add(a,b),c),se=sinCosFixed(t),A=fixed(div(a,scale));
      const r=sqrtFixed(div(r2,sq(scale))),height=(z<0?-1n:1n)*sqrtFixed(div(z2,sq(scale)));
      const cs=A*se[1]/precision,ss=A*se[0]/precision;
      const dist=side=>(side*r-cs)**2n+(height+ss)**2n;
      const low=fixed(div(lowsq,sq(scale)))*precision,high=fixed(div(highsq,sq(scale)))*precision;
      const left=dist(-1n),right=dist(1n);
      if(cmp(b,c)>0)return left>=low&&left<=high||right>=low&&right<=high;
      return (left>=low||right>=low)&&(left<=high||right<=high);
    };
    if(!ordered.length)return {open:true};
    if(c[0]){
      for(let i=1;i<ordered.length;i++){
        const [lo,hi]=ordered.slice(i-1,i+1);
        if(accepted(lo+(hi-lo)/2))arcs.push([lo,hi]);
      }
      const first=ordered[0],last=ordered.at(-1);
      if(accepted(last+(tau-last+first)/2))arcs.push([last,tau],[0,first]);
    }
    return {arcs,narrow:true};
  }
  const precision=10n**50n;
  const fixed=([a,b])=>a*precision/b;
  const sqrtFixed=([a,b])=>isqrt(a*precision*precision/b);
  const storage=new DataView(new ArrayBuffer(8));
  function binary(x){
    storage.setFloat64(0,x,false);
    const bits=storage.getBigUint64(0,false),negative=bits>>63n,exponent=Number((bits>>52n)&2047n);
    const mantissa=(bits&((1n<<52n)-1n))+(exponent?(1n<<52n):0n);
    const shift=exponent?exponent-1075:-1074;
    const n=negative?-mantissa:mantissa;
    return shift<0?R(n,1n<<BigInt(-shift)):R(n<<BigInt(shift));
  }
  function sinCosFixed(angle){
    const x=angle>pi?angle-tau:angle;
    if(x===0)return [0n,precision];
    if(Math.abs(x)===pi)return [0n,-precision];
    if(Math.abs(x)===pi/2)return [x<0?-precision:precision,0n];
    const u=fixed(binary(x)),u2=-(u*u)/precision;
    let s=u,c=precision,si=u,co=precision;
    for(let i=1n;i<=50n;i++){
      si=si*u2/(precision*2n*i*(2n*i+1n));
      co=co*u2/(precision*2n*i*(2n*i-1n));
      s+=si;c+=co;if(!si&&!co)break;
    }
    return [s,c];
  }
  function wrist(a,b,c,R2,r2){
    if(!c[0])return [{arcs:full},{arcs:full}];
    const c2=sq(c),offset=half(sub(add(R2,sq(a)),add(sq(b),c2))),d=abs(offset);
    const lower=root(div(d,b),div(neg(a),b),R2),limit=root(div(d,b),div(a,b),R2);
    const lo=rootSign(lower)>0?lower:root(Z),hi=lesser(root(c),limit);
    if(rootCompare(lo,hi)>0)return [{open:true},{open:true}];
    const bc=div(b,a),D=div(d,a);
    const pieces=[[neg(sq(bc)),mul(T,mul(bc,D)),sub(R2,sq(D))],[Z,Z,r2],[N,Z,c2]];
    const events=[lo,hi];
    for(let i=0;i<3;i++)for(let j=0;j<i;j++)events.push(...roots(pieces[i].map((x,k)=>sub(x,pieces[j][k]))));
    const norms=[...events],ratios=[...events];
    for(const [u,v,w] of pieces){
      if(cmp(u,N)!==0)norms.push(root(div(neg(v),mul(T,add(u,O)))));
      if(v[0])ratios.push(root(div(mul(neg(T),w),v)));
    }
    const selected=list=>list.filter(x=>rootCompare(x,lo)>=0&&rootCompare(x,hi)<=0);
    const value=x=>pieces.map(piece=>polynomial(piece,x)).reduce(lesser);
    let far=rootSquare(lo),ratio=root(Z);
    for(const x of selected(norms)){
      const candidate=rootAdd(rootSquare(x),value(x));
      if(rootCompare(candidate,far)>0)far=candidate;
    }
    let yaw=full;
    if(rootSign(lo)>0){
      for(const x of selected(ratios)){
        const candidate=rootDiv(value(x),rootSquare(x));
        if(rootCompare(candidate,ratio)>0)ratio=candidate;
      }
      const width=Math.atan(Math.sqrt(Math.max(0,rootValue(ratio))));
      yaw=width===pi/2?null:cones(0,width);
    }
    const turn=(r2,closest)=>{
      const gap=rootShift(root(c2),Z),difference=rootAdd(gap,rootScale(r2,N));
      return Math.atan2(Math.sqrt(Math.max(0,rootValue(difference))),Math.sqrt(Math.max(0,rootValue(r2))));
    };
    const near2=rootSquare(lo),small=turn(far,false),large=turn(near2,true);
    const same=rootCompare(near2,far)===0;
    const loAngle=same?large:small;
    const exactFull=rootSign(lo)===0&&rootCompare(far,root(c2))===0;
    const pitch=exactFull?full:loAngle===0&&large===pi/2?null:
      [[loAngle,large],[pi-large,pi-loAngle],[pi+loAngle,pi+large],[tau-large,tau-loAngle]]
        .map(([a,b])=>a===tau?[0,0]:[a,b]);
    return [yaw?{arcs:yaw}:{open:true},pitch?{arcs:pitch}:{open:true}];
  }
  function classify(q){
    const x=q.exact;
    if(!x?.lengths)return null;
    if(!x.reachable)return Array.from({length:5},()=>({arcs:[]}));
    const [a,b,c]=x.lengths.map(decode),R2=decode(x.rho2);
    if(!x.horizontal||!x.vertical)return [{open:true},{open:true},elbow(a,b,c,R2,x),x.wristOrigin?{arcs:full}:{open:true},{open:true}];
    const r2=decode(x.horizontal),z2=decode(x.vertical);
    const height=sqrt(z2)*(q.target[2]<0?-1:1);
    return [yaw(a,b,c,R2,r2,q.theta),pitch(a,b,c,R2,r2,z2,height),elbow(a,b,c,R2,x),...wrist(a,b,c,R2,r2)];
  }
  return {classify};
})();
