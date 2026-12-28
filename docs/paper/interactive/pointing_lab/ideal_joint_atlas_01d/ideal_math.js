/* Browser preview and pose witnesses for unrestricted Family A. Named angles and
   motion classifications are supplied by the reviewed source export. */
"use strict";
const IdealMath = (() => {
  const tau=2*Math.PI, eps=128*Number.EPSILON, pi=Math.PI;
  const wrap=t=>{const k=t%tau;return k<0?k+tau:k;};
  const angleError=(a,b)=>Math.abs(Math.atan2(Math.sin(a-b),Math.cos(a-b)));
  const clamp=(x,min,max)=>Math.max(min,Math.min(max,x));
  const norm=v=>Math.hypot(...v);
  const add=(a,b)=>a.map((x,i)=>x+b[i]);
  const sub=(a,b)=>a.map((x,i)=>x-b[i]);
  const dot=(a,b)=>a.reduce((sum,x,i)=>sum+x*b[i],0);
  const mul=(v,t)=>v.map(x=>t*x);
  const cross=([a,b,c],[d,e,f])=>[b*f-c*e,c*d-a*f,a*e-b*d];
  const cos=t=>Math.abs(Math.cos(t))<eps?0:Math.cos(t);
  const sin=t=>Math.abs(Math.sin(t))<eps?0:Math.sin(t);
  const sign=x=>x<0?-1:1;
  const arg=v=>Math.atan2(v[1],v[0]);
  const unique=(values,tolerance=eps)=>values.sort((a,b)=>a-b).filter((x,i,list)=>i===0||x-list[i-1]>tolerance);
  const vector=v=>Array.isArray(v)&&v.length===3&&v.every(Number.isFinite);
  const classify=(arcs,joint,reason)=>{
    const ordered=[...arcs].sort((a,b)=>a[0]-b[0]);
    const merged=[];
    for(const [lo,hi] of ordered){
      if(lo>hi)continue;
      const previous=merged.at(-1);
      if(previous&&lo<=previous[1])previous[1]=Math.max(previous[1],hi);
      else merged.push([lo,hi]);
    }
    const measure=merged.reduce((sum,[lo,hi])=>sum+hi-lo,0);
    const full=merged.length===1&&merged[0][0]===0&&merged[0][1]===tau;
    const kind=full?"FULL":!merged.length?"EMPTY":measure?"ARCS":"FINITE";
    const pieces=merged.length-(merged.length>1&&merged[0][0]===0&&merged.at(-1)[1]===tau?1:0);
    const state=kind==="EMPTY"?"NOT_APPLICABLE":"UNKNOWN";
    return {joint,kind,arcs:merged,measure,pieces,reason,
      motion:{component:state,closed_winding:state,one_turn:state,monotone:state,regular:state}};
  };
  function split(center,radius){
    if(radius>=pi)return [[0,tau]];
    center=wrap(center);
    const lo=center-radius,hi=center+radius;
    if(lo<0)return [[0,hi],[lo+tau,tau]];
    if(hi>tau)return [[0,hi-tau],[lo,tau]];
    return [[lo,hi]];
  }
  const cones=(center,half)=>half>=pi/2?[[0,tau]]:split(center,half).concat(split(center+pi,half));
  function foldedInterval(lo,hi){
    if(hi<lo)return [];
    if(lo===0&&hi===pi)return [[0,tau]];
    return [[lo,hi],[tau-hi,tau-lo]].map(([a,b])=>a===tau?[0,0]:[a,b]);
  }
  function query(lengths,target,exact=null){
    const scale=lengths.reduce((a,b)=>a+b,0);
    if(!vector(lengths)||!vector(target)||lengths[0]<=0||lengths[1]<=0||lengths[2]<0||!Number.isFinite(scale)){
      throw RangeError("Enter finite base XYZ coordinates and positive a and b, with c ≥ 0.");
    }
    const [a,b,c]=mul(lengths,1/scale),p=mul(target,1/scale),r=Math.hypot(p[0],p[1]),rho=norm(p);
    const theta=r?Math.atan2(p[1],p[0]):0;
    return {lengths,target,scale,a,b,c,p,r,rho,theta,m:Math.abs(a-b),M:a+b,exact};
  }
  function proximal(q,j){
    const {rho,c}=q;
    if(j>Math.min(rho,c)+eps)return null;
    const ell=Math.sqrt(Math.max(0,(c-j)*(c+j))),g=Math.sqrt(Math.max(0,(rho-j)*(rho+j)));
    const lo=Math.max(q.m,g+ell?Math.abs((rho-c)*(rho+c))/(g+ell):0),hi=Math.min(q.M,g+ell);
    if(lo>hi+eps)return null;
    return {lo:Math.min(lo,hi),hi,g,ell};
  }
  function elbow(q,bounds){
    if(!bounds)return [];
    const {lo,hi}=bounds;
    const lift=R=>Math.acos(clamp((R*R-q.a*q.a-q.b*q.b)/(2*q.a*q.b),-1,1));
    return foldedInterval(hi===q.M?0:lift(hi),lo===q.m?pi:lift(lo));
  }
  function yawBounds(q){
    if(!proximal(q,0))return [];
    if(!q.r||proximal(q,q.r))return [[0,tau]];
    const limit=Math.min(q.c,q.r);
    let lo=0,hi=limit;
    if(proximal(q,hi))lo=hi;
    else for(let i=0;i<55;i++){
      const mid=(lo+hi)/2;
      if(proximal(q,mid))lo=mid;else hi=mid;
    }
    if(!proximal(q,eps)||lo<eps)lo=0;
    return cones(q.theta,Math.asin(clamp(lo/q.r,0,1)));
  }
  const sinusoid=(a,b,c,goal)=>{
    const reach=Math.hypot(b,c);
    if(!reach)return [];
    const k=(goal-a)/reach;
    if(k>1+eps||k< -1-eps)return [];
    const base=Math.atan2(c,b),delta=Math.acos(clamp(k,-1,1));
    return [wrap(base-delta),wrap(base+delta)];
  };
  function pitchBounds(q){
    const {p,r,rho,a,b,c}=q,z=p[2];
    const A=rho*rho+a*a,B=2*a*r,C=2*a*z;
    const targets=[Math.abs(b-c)**2,(b+c)**2];
    const events=unique([0,tau,...targets.flatMap(level=>[...sinusoid(A,B,C,level),...sinusoid(A,-B,C,level)])]);
    const passes=t=>{
      const d1=Math.sqrt(Math.max(0,A+B*cos(t)+C*sin(t))),d2=Math.sqrt(Math.max(0,A-B*cos(t)+C*sin(t)));
      return Math.min(Math.abs(d1-b),Math.abs(d2-b))<=c+eps&&c<=b+Math.max(d1,d2)+eps;
    };
    const arcs=events.filter(passes).map(t=>[t,t]);
    for(let i=1;i<events.length;i++)if(passes((events[i-1]+events[i])/2))arcs.push([events[i-1],events[i]]);
    return arcs;
  }
  const polynomial=([a,b,c],x)=>(a*x+b)*x+c;
  function roots(a,b,c){
    if(!a)return b?[-c/b]:[];
    const delta=b*b-4*a*c;
    if(delta< -eps*Math.max(1,b*b,4*Math.abs(a*c)))return [];
    const main=(-b-sign(b)*Math.sqrt(Math.max(0,delta)))/2;
    return main?[main/a,c/main]:[-b/(2*a)];
  }
  function wrist(q){
    const {a,b,c,r,rho}=q,B=(rho*rho+a*a-b*b-c*c)/2,D=Math.abs(B);
    const cancellation=D-a*rho;
    const lo=q.exact?.wristOrigin===true?0:Math.max(0,cancellation/b),hi=Math.min(c,(D+a*rho)/b);
    if(lo>hi+eps)return null;
    const active=[[-((b/a)**2),2*b*D/(a*a),rho*rho-(D/a)**2],[0,0,r*r],[-1,0,c*c]];
    const evalQ=x=>Math.max(0,Math.min(...active.map(f=>polynomial(f,x))));
    const crossings=[];
    for(let i=0;i<active.length;i++)for(let j=0;j<i;j++)crossings.push(...roots(...sub(active[i],active[j])));
    for(const [A,B,C] of active){
      if(A!==-1)crossings.push(-B/(2*(1+A)));
      if(B)crossings.push(-2*C/B);
    }
    const xs=[lo,hi,...crossings.filter(x=>Number.isFinite(x)&&x>lo&&x<hi)];
    let max=0,far=lo,ratio=0;
    for(const x of xs){
      const y=evalQ(x),r2=x*x+y;
      if(r2>max){max=r2;far=x;}
      if(x>0)ratio=Math.max(ratio,y/(x*x));
    }
    const high=Math.min(c,Math.sqrt(Math.max(0,max)));
    const x0=sign(B)*lo,x1=sign(B)*far,y1=Math.sqrt(evalQ(far));
    const origin=q.exact?.wristOrigin??lo===0;
    return {B,lo,hi:high,bearing:origin?pi/2:Math.atan(Math.sqrt(ratio)),near:[x0,0],far:[x1,y1]};
  }
  function wristSet(q,w){
    if(!q.c)return [[[0,tau]],[[0,tau]]];
    if(!w)return [[],[]];
    const lo=w.hi>=q.c-eps?0:Math.acos(clamp(w.hi/q.c,0,1));
    const hi=w.lo<=eps?pi/2:Math.acos(clamp(w.lo/q.c,0,1));
    const pitch=lo===0&&hi===pi/2?[[0,tau]]:
      [[lo,hi],[pi-hi,pi-lo],[pi+lo,pi+hi],[tau-hi,tau-lo]].map(([a,b])=>a===tau?[0,0]:[a,b]);
    return [cones(0,w.bearing),pitch];
  }
  const jointsReason=["Projected terminal and ground intervals must overlap the elbow diagonal.",
    "The target-to-wrist distance swing must contain c at that pitch.",
    "The wrist-center diagonal must lie in both closed radial intervals.",
    "The signed diameter must intersect the disk, lateral strip and ellipse.",
    "The radius c|cos q5| must intersect the signed wrist region."];
  function analyze(lengths,target,exact=null){
    const q=query(lengths,target,exact);
    if(exact&&typeof IdealMarginals!=="undefined"){
      const images=IdealMarginals.classify(q).map((entry,i)=>{
        const im=classify(entry.arcs||[],i+1,jointsReason[i]);
        if(entry.open||entry.narrow&&im.kind==="FULL")return {...im,kind:"OPEN",arcs:[],measure:0,pieces:0,
          reason:"The exact input does not support resolving this angular boundary with binary64 endpoints.",
          motion:Object.fromEntries(Object.keys(im.motion).map(k=>[k,"UNKNOWN"]))};
        return im;
      });
      return {tool:exact.tool,images};
    }
    const w=wrist(q),bounds=proximal(q,0);
    const numericalTool=bounds?PointingMath.directionCoverage(...lengths,target).status.toUpperCase():"EMPTY";
    const tool=exact?.tool||(numericalTool==="NONE"?bounds?"PARTIAL":"EMPTY":numericalTool);
    const [yaw,pitch]=wristSet(q,w);
    let arcs=bounds?[yawBounds(q),pitchBounds(q),elbow(q,bounds),yaw,pitch]:[[],[],[],[],[]];
    if(exact){
      if(!exact.reachable)arcs=[[],[],[],[],[]];
      else if(exact.externalStraight){
        const beta=Math.atan2(q.p[2],q.r),angles=t=>[[wrap(t),wrap(t)],[wrap(t+pi),wrap(t+pi)]];
        arcs=[q.r?angles(q.theta):[[0,tau]],[[wrap(-beta),wrap(-beta)],[wrap(pi+beta),wrap(pi+beta)]],
          [[0,0]],q.c?angles(0):[[0,tau]],q.c?angles(0):[[0,tau]]];
      }else if(exact.elbowFull)arcs[2]=[[0,tau]];
      else if(exact.lowerVsM===0)arcs[2]=[[0,0]];
      else if(exact.upperVsm===0)arcs[2]=[[pi,pi]];
      else if(exact.elbowRadiusSingleton){
        const R=q.rho===0?q.c:q.rho;
        const bend=stableTriangle(q.a,q.b,R);
        if(bend!==null)arcs[2]=foldedInterval(bend,bend);
      }else if(bounds&&(exact.lowerVsm===0||exact.upperVsM===0)){
        arcs[2]=elbow(q,{lo:exact.lowerVsm===0?q.m:bounds.lo,hi:exact.upperVsM===0?q.M:bounds.hi});
      }
    }
    const images=arcs.map((v,i)=>classify(v,i+1,jointsReason[i]));
    if(exact?.reachable&&!exact.externalStraight&&!bounds){
      for(const im of images)if(im.kind==="EMPTY")Object.assign(im,{kind:"OPEN",reason:"The decimal reach test passes. The floating angular boundary is unresolved."});
    }
    if(exact?.reachable&&exact.wristOrigin===false&&w&&w.lo===0&&!exact.externalStraight)
      Object.assign(images[3],{kind:"OPEN",arcs:[],pieces:0,measure:0,reason:"The center is strictly outside the ellipse, with unresolved numerical cone width."});
    return {tool,images};
  }
  function rank(source){
    const columns=source.joints.map(j=>cross(j.axis,sub(source.P,j.anchor)));
    const largest=Math.max(...columns.map(norm));
    if(largest===0)return 0;
    const tol=2e-10*largest;
    const basis=[];
    for(const col of columns){
      let out=col;
      for(const b of basis)out=sub(out,mul(b,dot(b,out)));
      const length=norm(out);
      if(length>tol)basis.push(mul(out,1/length));
    }
    return basis.length;
  }
  function checked(q,angles,source={}){
    if(!Array.isArray(angles)||angles.length!==5||!angles.every(Number.isFinite))return null;
    const sourcePose=PointingMath.sourceFrames(...q.lengths,angles);
    const residual=norm(sub(sourcePose.P,q.target))/q.scale;
    return residual<=1e-10?{...source,angles,points:[[0,0,0],sourcePose.E,sourcePose.W,sourcePose.P],
      direction:sourcePose.d,residual,rank:source.rank??rank(sourcePose)}:null;
  }
  function wristAngles(q,yaw,shoulder,el,free=[]){
    const tip=[yaw,shoulder,el,0,0];
    const wrist=PointingMath.sourceFK(q.a,q.b,q.c,tip).W;
    if(q.c===0)return [{angles:tip,free:[...free,4,5],branch:"zero terminal offset"}];
    const [dx,dy,dz]=mul(sub(q.p,wrist),1/q.c);
    const along=dx*cos(yaw)+dy*sin(yaw),Y=-dx*sin(yaw)+dy*cos(yaw),s=shoulder+el;
    const X=along*cos(s)-dz*sin(s),Z=along*sin(s)+dz*cos(s);
    const h=Math.hypot(X,Y);
    if(h<eps)return [{angles:[...tip.slice(0,3),0,-sign(Z)*pi/2],free:[...free,4],branch:"wrist pole"}];
    const q4=Math.atan2(Y,X),q5=Math.atan2(-Z,h);
    return [{angles:[...tip.slice(0,3),q4,q5],free,branch:"wrist representation 1"},
      {angles:[...tip.slice(0,3),q4+pi,pi-q5],free,branch:"wrist representation 2"}];
  }
  function yawElbow(q,yaw,el){
    const {a,b,p}=q,[x,y,z]=p;
    const H=x*cos(yaw)+y*sin(yaw),J=-x*sin(yaw)+y*cos(yaw);
    const bounds=proximal(q,Math.abs(J));
    if(!bounds)return [];
    const G=[H,-z],g=norm(G),K=[a+b*cos(el),b*sin(el)],R=norm(K);
    if(R<eps)return Math.abs(g-bounds.ell)<eps?wristAngles(q,yaw,0,el,[2]):[];
    if(g<eps)return Math.abs(R-bounds.ell)<eps?wristAngles(q,yaw,0,el,[2]):[];
    const alpha=(g*g+R*R-bounds.ell**2)/(2*g*R);
    if(alpha< -1-eps||alpha>1+eps)return [];
    const d=Math.acos(clamp(alpha,-1,1));
    return unique([-d,d]).flatMap((v,i)=>wristAngles(q,yaw,arg(G)+v-arg(K),el)
      .map(row=>({...row,branch:`planar assembly ${i+1} · ${row.branch}`})));
  }
  function onSweep(start,end,roots){
    const stop=start+Math.atan2(sin(end-start),cos(end-start));
    const lo=Math.min(start,stop),hi=Math.max(start,stop);
    return roots.flatMap(x=>[-2,-1,0,1,2].map(k=>x+k*tau)).filter(x=>x>=lo-eps&&x<=hi+eps);
  }
  function pitchLift(q,s){
    const {a,b,c,p,theta}=q;
    const paths=[theta,theta+pi].map(yaw=>{
      const g=[p[0]*cos(yaw)+p[1]*sin(yaw),-p[2]];
      const v=sub(g,[a*cos(s),a*sin(s)]);
      return {yaw,t:arg(v),min:Math.abs(norm(v)-b),max:norm(v)+b};
    });
    const near=paths.reduce((a,b)=>a.min<b.min?a:b),far=paths.reduce((a,b)=>a.max>b.max?a:b);
    if(near.min>c+eps||far.max<c-eps)return [];
    const distal=far.t+pi;
    const dist=(yaw,t)=>norm(sub(p,PointingMath.sourceFK(a,b,0,[yaw,s,t-s,0,0]).W))**2;
    const solve=(f,start,stop)=>{
      const A=(f(0)+f(pi))/2,B=f(0)-A,C=f(pi/2)-A;
      const out=onSweep(start,stop,sinusoid(A,B,C,c*c));
      for(const t of [start,stop])if(Math.abs(f(t)-c*c)<eps)out.push(t);
      return out;
    };
    const points=solve(t=>dist(near.yaw,t),near.t,distal).map(t=>[near.yaw,t]);
    points.push(...solve(y=>dist(y,distal),near.yaw,far.yaw).map(y=>[y,distal]));
    return points.flatMap(([yaw,t])=>wristAngles(q,yaw,s,t-s));
  }
  const wristXY=(q,t,s)=>[q.c*cos(t)*cos(s),q.c*sin(t)*cos(s)];
  function stableTriangle(a,b,g){
    const upper=a+b,lower=Math.abs(a-b),insideOuter=upper-g,insideInner=g-lower;
    if(insideOuter<0||insideInner<0)return null;
    return 2*Math.atan2(Math.sqrt(insideOuter*(upper+g)),Math.sqrt(insideInner*(g+lower)));
  }
  function straightRepresentatives(q){
    if(!q.exact?.externalStraight)return [];
    const beta=Math.atan2(q.p[2],q.r);
    const shoulders=[[q.theta,-beta],[q.theta+pi,pi+beta]];
    const wrists=q.c?[[0,0],[pi,pi]]:[[0,0]];
    return shoulders.flatMap(([yaw,pitch])=>wrists.map(([wristYaw,wristPitch])=>({
      angles:[yaw,pitch,0,wristYaw,wristPitch],branch:"exact straight reach contact",free:q.c?[]:[4,5],chart:"closed radial contact"})));
  }
  function wristPair(q,t,s,event=null){
    if(q.c===0){
      const elbows=elbow(q,proximal(q,0));
      return elbows.flatMap(([lo,hi])=>yawElbow(q,q.theta,(lo+hi)/2)).map(row=>
        ({...row,angles:[...row.angles.slice(0,3),t,s]}));
    }
    const [X,Y]=event?.xy||wristXY(q,t,s),Z=-q.c*sin(s);
    if(Math.abs(Y)>q.r+eps)return [];
    const inverse=q.r?Math.asin(clamp(Y/q.r,-1,1)):0;
    const yaws=q.r?unique([wrap(q.theta-inverse),wrap(q.theta-pi+inverse)]):[0];
    const effective=[q.b+X,-Z],h=norm(effective);
    return yaws.flatMap(yaw=>{
      const g=[q.p[0]*cos(yaw)+q.p[1]*sin(yaw),-q.p[2]],G=norm(g),free=q.r?[]:[1];
      if(h<eps)return Math.abs(G-q.a)<=eps?[{angles:[yaw,arg(g),0,t,s],free:[...free,3],branch:"zero effective forearm"}]:[];
      if(G<eps)return Math.abs(h-q.a)<=eps?[{angles:[yaw,0,pi-arg(effective),t,s],free:[...free,2],branch:"coincident effective circles"}]:[];
      const elbow=event?event.outer?0:pi:stableTriangle(q.a,h,G);
      if(elbow===null)return [];
      return unique([-elbow,elbow]).map((bend,i)=>({angles:[yaw,arg(g)-Math.atan2(h*sin(bend),q.a+h*cos(bend)),
        bend-arg(effective),t,s],free,branch:`effective triangle ${i+1}`}));
    });
  }
  function canonicalStrip(q,t){
    const event=q.exact?.stripEvent;
    if(!event)return [];
    const {x,y,outer}=event;
    const out=[];
    for(const side of [-1,1]){
      const angle=Math.atan2(side*y,x);
      for(const sheet of [-1,1]){
        const yaw=angle+(sheet<0?pi:0);
        // The public numeric angle represents a canonical periodic event.
        // A few ulps cover conversion to a supplied degree or whole-turn lift.
        if(angleError(yaw,t)>2e-15)continue;
        const s=Math.acos(clamp(sheet*Math.hypot(x,y)/(q.c*q.scale),-1,1));
        for(const pitch of unique([-s,s]))out.push({yaw,pitch,xy:[x/q.scale,side*y/q.scale],outer});
      }
    }
    return out;
  }
  function diameter(q,t,B){
    const ci=cos(t),si=sin(t),{a,b,c,r,rho}=q;
    const cap=Math.min(c,si?r/Math.abs(si):c);
    const limits=roots(b*b*ci*ci+a*a*si*si,-2*b*B*ci,B*B-a*a*rho*rho).sort((x,y)=>x-y);
    if(!limits.length)return [];
    const lo=Math.max(-cap,limits[0]),hi=Math.min(cap,limits.at(-1));
    if(lo>hi+eps)return [];
    return unique([(lo+hi)/2,lo,hi,...(lo<=0&&hi>=0?[0]:[])]);
  }
  function radialPoint(q,w,value){
    if(value<w.lo-eps||value>w.hi+eps)return null;
    if(value<eps)return [0,0];
    let lo=0,hi=1,segment=sub(w.far,w.near);
    for(let i=0;i<52;i++){
      const x=(lo+hi)/2;
      if(norm(add(w.near,mul(segment,x)))>=value)hi=x;else lo=x;
    }
    return add(w.near,mul(segment,(lo+hi)/2));
  }
  function deduplicate(poses){
    const output=[];
    for(const pose of poses){
      if(pose&&!output.some(previous=>pose.angles.every((t,i)=>angleError(t,previous.angles[i])<1e-9)))output.push(pose);
    }
    return output;
  }
  const cardinalExcluded=(q,j,t)=>j===3&&q.exact&&(
    angleError(t,pi)<=1e-15&&q.exact.lowerVsm>0||angleError(t,0)<=1e-15&&q.exact.upperVsM<0);
  function lift(q,j,t){
    if(cardinalExcluded(q,j,t)||q.exact?.reachable===false)return [];
    let raw=[];
    const chart=j>3?"wrist pair":"yaw–elbow";
    const straight=straightRepresentatives(q);
    if(straight.length){
      raw=straight.map(row=>{
        if((j===1&&q.r===0)||row.free.includes(j)){
          const angles=[...row.angles];angles[j-1]=t;return {...row,angles};
        }
        return row;
      });
    }else if(j===1){
      const bounds=proximal(q,Math.abs(q.r*sin(q.theta-t)));
      raw=elbow(q,bounds).flatMap(([a,b])=>yawElbow(q,t,(a+b)/2));
    }else if(j===2)raw=pitchLift(q,t);
    else if(j===3)raw=[q.theta,q.theta+pi].flatMap(yaw=>yawElbow(q,yaw,t));
    else if(!q.c)raw=wristPair(q,j===4?t:0,j===5?t:0);
    else{
      const w=wrist(q);
      if(!w)return [];
      if(j===4){
        const events=canonicalStrip(q,t);
        raw=events.length?events.flatMap(event=>wristPair(q,event.yaw,event.pitch,event)):
          diameter(q,t,w.B).flatMap(lambda=>unique([-1,1].map(s=>s*Math.acos(clamp(lambda/q.c,-1,1))))
          .flatMap(s=>wristPair(q,t,s)));
      }else{
        const point=radialPoint(q,w,q.c*Math.abs(cos(t)));
        if(point){
          const yaw=norm(point)?arg(mul(point,sign(cos(t)))):0;
          raw=wristPair(q,yaw,t);
        }
      }
    }
    return deduplicate(raw.filter(row=>angleError(row.angles[j-1],t)<=1e-10)
      .map(row=>checked(q,row.angles,{...row,chart})));
  }
  function chartPair(q,first,second,wristChart){
    const indices=wristChart?[3,4]:[0,2];
    const candidates=straightRepresentatives(q).flatMap(row=>{
      const angles=[...row.angles];
      for(const [i,t] of [first,second].entries()){
        const k=indices[i];
        if((k===0&&q.r===0)||row.free.includes(k+1))angles[k]=t;
        else if(angleError(t,angles[k])>1e-10)return [];
      }
      return [{...row,angles}];
    });
    const event=wristChart?canonicalStrip(q,first).find(row=>angleError(row.pitch,second)<2e-15):null;
    const raw=candidates.length?candidates:wristChart?event?wristPair(q,event.yaw,event.pitch,event):wristPair(q,first,second):
      yawElbow(q,first,second);
    return deduplicate(raw.map(row=>checked(q,row.angles,{...row,chart:wristChart?"wrist pair":"yaw–elbow"})));
  }
  const includes=(image,value)=>{
    const t=wrap(value);
    return image.kind==="FULL"||image.arcs.some(([a,b])=>{
      if(a!==b)return t>=a-eps&&t<=b+eps||t<eps&&b>=tau-eps;
      const turns=Math.round((value-a)/tau);
      return t===a||t===0&&a===tau||Number.isSafeInteger(turns)&&value===a+turns*tau;
    });
  };
  return {tau,pi,wrap,norm,add,sub,mul,dot,cross,query,analyze,proximal,elbow,wrist,wristXY,checked,stableTriangle,
    chartPair,lift,includes,angleError,jointsReason,cardinalExcluded};
})();
