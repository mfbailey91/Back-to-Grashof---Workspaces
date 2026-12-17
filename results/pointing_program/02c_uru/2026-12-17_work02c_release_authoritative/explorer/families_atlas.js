/* Ordered mechanism ratios and live plane sections for the B–D lab routes. */
(function (root) {
  "use strict";
  const S = root.PointingFamiliesSource;
  const math = typeof PointingMath !== "undefined" ? PointingMath : require("./pointing_math.js");
  const {add,sub,scale,dot,cross,norm,unit}=S;
  const ZERO=[0,0,0], TOP=[0,0,1], BOTTOM=[0,0,-1];
  const RING=[[-.5,-.5,0],[.5,-.5,0],[.5,.5,0],[-.5,.5,0]];
  const VERTICES=[TOP,BOTTOM,...RING];
  const EDGES=RING.flatMap((_,i)=>[[0,i+2],[1,i+2],[i+2,(i+1)%4+2]]);
  const TETRA_EDGES=[[0,1],[0,2],[0,3],[1,2],[1,3],[2,3]];
  const tolerance=2e-10;
  const palette={
    FULL:"#13a090",PARTIAL:"#d99b62",NONE:"#afbec8",UNKNOWN:"#947bc3",
    OTHER:"#947bc3",OUTSIDE:"#c7d1d8",LIMIT:"#dce6e9",EQUALITY:"#c5d2dc"
  };
  const linePalette={...palette,FULL:"#087e74",PARTIAL:"#aa6447",NONE:"#899aa6",
    UNKNOWN:"#7a62a2",OUTSIDE:"#a7b3bb",LIMIT:"#a7b3bb"};
  const dark="#294755", slate="#607985", gold="#a87314";
  const clamp=(x,lo,hi)=>Math.max(lo,Math.min(x,hi));
  const blend=(a,b,t)=>add(scale(a,1-t),scale(b,t));
  const fixedCache={path:null,solid:null,section:null};

  function contrast([a,b,c,rho]) {
    return [a-b,c-rho,a+b-c-rho];
  }

  function inverse([a,b,c]) {
    return [(1+c+2*a)/4,(1+c-2*a)/4,(1-c+2*b)/4,(1-c-2*b)/4];
  }

  function envelope([a,b,c]) {
    return Math.abs(c)+2*Math.max(Math.abs(a),Math.abs(b))<=1+tolerance;
  }

  function inclinationOf(p) {
    return norm(p)===0 ? 0 : Math.atan2(p[2],Math.hypot(p[0],p[1]));
  }

  function classifyAt(point, inclination, oracle, family) {
    if (!envelope(point)) return "OUTSIDE";
    const [a,b,c,rho]=inverse(point).map(x=>Math.max(0,x));
    if (b<=tolerance || (a<=tolerance && family!=="F" && family!=="G")) return "LIMIT";
    const radial=Math.abs(inclination)===Math.PI/2 ? 0 : rho*Math.cos(inclination);
    const kind=oracle.classify([a,b,c],[radial,0,rho*Math.sin(inclination)]).kind;
    // A sampled equality must never color a positive-area G display cell.
    return family==="G" && kind==="FULL" ? "LIMIT" : kind;
  }

  function slicePlane(start,point,options) {
    if (options.mode!=="armline") {
      const height=options.follow===false && Number.isFinite(options.height) ?
        clamp(options.height,-1,1) : clamp(point[2],-1,1);
      return {kind:"horizontal",height,anchor:[0,0,height],normal:[0,0,1],u:[1,0,0],v:[0,1,0]};
    }
    const end=[0,-1,-1];
    const u=unit(sub(end,start));
    let axis=cross(start,end);
    if (norm(axis)<tolerance) axis=cross(u,[1,0,0]);
    return {kind:"armline",height:null,anchor:ZERO,normal:unit(axis),u,v:unit(cross(axis,u))};
  }

  const signed=(p,plane)=>dot(sub(p,plane.anchor),plane.normal);
  const uv=(p,plane)=>[dot(sub(p,plane.anchor),plane.u),dot(sub(p,plane.anchor),plane.v)];

  function intersection(vertices,edges,plane) {
    const points=[];
    const insert=p=>{if (points.every(q=>norm(sub(p,q))>5*tolerance)) points.push(p);};
    for (const p of vertices) if (Math.abs(signed(p,plane))<=tolerance) insert(p);
    for (const [i,j] of edges) {
      const a=vertices[i],b=vertices[j],da=signed(a,plane),db=signed(b,plane);
      if (da*db<-tolerance*tolerance) insert(blend(a,b,da/(da-db)));
    }
    if (points.length>2) {
      const center=scale(points.reduce(add,ZERO),1/points.length);
      const angle=p=>Math.atan2(dot(sub(p,center),plane.v),dot(sub(p,center),plane.u));
      points.sort((a,b)=>angle(a)-angle(b));
    }
    return points;
  }

  const sectors=[1,-1].flatMap(side=>RING.map((p,i)=>({
    face:[side>0 ? TOP : BOTTOM,p,RING[(i+1)%4]],
    kind:side>0 ? (i%2===0 ? "FULL" : "PARTIAL") : (i%2===0 ? "PARTIAL" : "OTHER")
  })));

  function exactSection(plane) {
    if (plane.kind==="horizontal" && Math.abs(plane.height)<=tolerance) {
      return RING.map((p,i)=>({points:[ZERO,p,RING[(i+1)%4]],kind:i%2===0?"FULL":"EQUALITY"}));
    }
    return sectors.map(sector=>({
      points:intersection([ZERO,...sector.face],TETRA_EDGES,plane),kind:sector.kind
    })).filter(region=>region.points.length>=3);
  }

  function triangulated(points,divisions,classify) {
    if (points.length<3) return [];
    const center=scale(points.reduce(add,ZERO),1/points.length);
    const cells=[];
    const addCell=(p,q,r)=>cells.push({points:[p,q,r],kind:classify(scale(add(add(p,q),r),1/3))});
    for (let edge=0;edge<points.length;edge++) {
      const e1=sub(points[edge],center),e2=sub(points[(edge+1)%points.length],center);
      const at=(i,j)=>add(center,add(scale(e1,i/divisions),scale(e2,j/divisions)));
      for (let i=0;i<divisions;i++) for (let j=0;j<divisions-i;j++) {
        addCell(at(i,j),at(i+1,j),at(i,j+1));
        if (i+j+2<=divisions) addCell(at(i+1,j),at(i+1,j+1),at(i,j+1));
      }
    }
    return cells;
  }

  function cached(name,key,generate) {
    const hit=fixedCache[name];
    if (hit?.key===key) return hit.value;
    const value=generate();
    fixedCache[name]={key,value};
    return value;
  }

  function gRadii(lengths,inclination,oracle) {
    const [a,b,c]=lengths;
    const workspace=oracle.fullWorkspace(lengths);
    if (workspace.kind==="singleton") return [0];
    if (workspace.kind!=="surface") return [];
    const disc=b*b-a*a*Math.sin(inclination)**2;
    if (disc < 0) return [];
    const mid=a*Math.cos(inclination), half=Math.sqrt(disc);
    return [mid-half,mid+half,-mid-half,-mid+half].filter(r=>r>=0 &&
      oracle.classify([a,b,c],[r*Math.cos(inclination),0,r*Math.sin(inclination)]).kind==="FULL");
  }

  function gStrata(inclination) {
    const singleton=contrast([0,.5,.5,0]),cos=Math.cos(inclination),sin=Math.sin(inclination);
    const curves=[];
    // c = 0. The parameter a / (a + b) gives the two meridional
    // circle branches on the edge of the geometry envelope.
    for (const baseSign of [-1,1]) for (const rootSign of [-1,1]) {
      let curve=[];
      for (let i=0;i<=128;i++) {
        const a=i/129,b=1-a,disc=b*b-a*a*sin*sin;
        const r=disc>=0 ? baseSign*a*cos+rootSign*Math.sqrt(disc) : -1;
        if (r>=0) {
          const total=1+r;
          curve.push(contrast([a/total,b/total,0,r/total]));
        } else if (curve.length) {
          curves.push(curve);curve=[];
        }
      }
      if (curve.length) curves.push(curve);
    }
    return {singleton,curves};
  }

  function drawGStrata(g,project,strata,plane=null) {
    if (!strata) return;
    const near=p=>!plane || Math.abs(signed(p,plane))<=tolerance;
    if (near(strata.singleton)) dotMarker(g,project(strata.singleton),4.4,linePalette.FULL);
    for (const curve of strata.curves) {
      for (let i=1;i<curve.length;i++) {
        const a=curve[i-1],b=curve[i];
        if (near(a) && near(b)) line(g,project(a),project(b),linePalette.FULL,1.8);
        else if (plane) {
          const da=signed(a,plane),db=signed(b,plane);
          if (da*db<0) dotMarker(g,project(blend(a,b,da/(da-db))),2.2,linePalette.FULL);
        }
      }
    }
  }

  function pathData(family,lengths,start,end,inclination,oracle) {
    const leg=lengths.reduce((a,b)=>a+b,0);
    const exact=family==="D" ? oracle.intervals(lengths) : null;
    const t=r=>r/(leg+r);
    const critical=exact ? [...new Set([0,1,...Object.values(exact).flat(2).map(t)])].sort((a,b)=>a-b) :
      Array.from({length:145},(_,i)=>i/144);
    const pieces=critical.slice(1).map((hi,i)=>{
      const lo=critical[i],mid=(lo+hi)/2;
      return {a:blend(start,end,lo),b:blend(start,end,hi),

        kind:classifyAt(blend(start,end,mid),inclination,oracle,family)};
    });
    const contacts=family==="G" ? gRadii(lengths,inclination,oracle).map(r=>blend(start,end,t(r))) :
      exact?.full.filter(([lo,hi])=>Math.abs(hi-lo)<=tolerance*leg).map(([r])=>blend(start,end,t(r))) || [];
    return {pieces,contacts};
  }

  function build(query,oracle,options={}) {
    const {family,lengths,p}=query;
    const rho=norm(p), inclination=inclinationOf(p);
    const ratio=math.atlas(...lengths,rho);
    const normalized=ratio.x;
    const point=contrast(normalized),start=contrast(math.atlas(...lengths,0).x),end=[0,-1,-1];
    const plane=slicePlane(start,point,options);
    plane.outline=intersection(VERTICES,EDGES,plane);
    plane.signedDistance=signed(point,plane);
    const exact=family==="D";
    const hue=exact ? "D" : family+":"+inclination;
    const classification=oracle.classify(lengths,p);
    const classify=x=>classifyAt(x,inclination,oracle,family);
    const solid=cached("solid",hue,()=>exact ? sectors.map(({face,kind})=>({points:face,kind})) :
      sectors.flatMap(({face})=>triangulated(face,5,classify)));
    const section=cached("section",hue+":"+plane.height+":"+plane.normal.join(","),()=>exact ?
      exactSection(plane) : triangulated(plane.outline,14,classify));
    const trajectory=cached("path",hue+":"+lengths.join(","),()=>
      pathData(family,lengths,start,end,inclination,oracle));
    return {family,normalized,rho,point,plane,inclination,classification,solid,section,trajectory,start,end,
      assembly:ratio.assembly,assemblyBoundary:ratio.assemblyBoundary,grashof:ratio.grashof,
      planes:Boolean(options.planes),exact,strata:family==="G"?cached("strata",hue,()=>gStrata(inclination)):null};
  }

  function surface(canvas) {
    const w=canvas.width,h=canvas.height,g=canvas.getContext("2d");
    g.clearRect(0,0,w,h);
    g.fillStyle="#fafcfd";g.fillRect(0,0,w,h);
    g.lineJoin="round";g.lineCap="round";
    return {w,h,g};
  }

  function text(g,s,p,fill=dark,size=15,align="left") {
    g.font=`${size}px system-ui, sans-serif`;
    g.textAlign=align;g.fillStyle=fill;g.fillText(s,p[0],p[1]);
  }

  function line(g,a,b,color,width=1,dash=[]) {
    g.beginPath();g.moveTo(...a);g.lineTo(...b);g.strokeStyle=color;g.lineWidth=width;
    g.setLineDash(dash);g.stroke();g.setLineDash([]);
  }

  function path(g,points,fill,stroke,width=1) {
    if (points.length===0) return;
    g.beginPath();g.moveTo(...points[0]);for (const p of points.slice(1)) g.lineTo(...p);
    g.closePath();
    if (fill) {g.fillStyle=fill;g.fill();}
    if (stroke) {g.lineWidth=width;g.strokeStyle=stroke;g.stroke();}
  }

  function dotMarker(g,p,r,fill,stroke="#fff") {
    g.beginPath();g.arc(...p,r,0,2*Math.PI);g.fillStyle=fill;g.fill();
    g.lineWidth=2;g.strokeStyle=stroke;g.stroke();
  }

  function radii(canvas,model) {
    const {w,h,g}=surface(canvas);
    const center=[w/2,h/2],factor=Math.min(w*.35,h*.36);
    const [a,b,c,r]=model.normalized;
    const pts=[[center[0]+a*factor,center[1]],[center[0],center[1]-c*factor],
      [center[0]-b*factor,center[1]],[center[0],center[1]+r*factor]];
    line(g,[center[0]-factor-12,center[1]],[center[0]+factor+12,center[1]],"#cedbe3");
    line(g,[center[0],center[1]-factor-12],[center[0],center[1]+factor+12],"#cedbe3");
    path(g,pts,"#deefef","#8fb9bb",1.5);
    const labels=[["a",a,"#7454a3"],["c",c,"#a05d34"],["b",b,"#127a80"],["ρ",r,gold]];
    for (const [i,p] of pts.entries()) {
      const [name,n,color]=labels[i];
      line(g,center,p,color,3.5);
      dotMarker(g,p,4,color);
      const align=i===2 ? "right" : "left";
      text(g,name+" "+n.toFixed(3),[p[0]+(i===2?-9:9),p[1]+(i===1?-10:18)],color,15,align);
    }
    dotMarker(g,center,4,dark);
    text(g,"Normalized by a + b + c + ρ", [w/2,h-16],slate,14,"center");
  }

  function drawTrajectory(g,project,model) {
    for (const seg of model.trajectory.pieces) {
      line(g,project(seg.a),project(seg.b),linePalette[seg.kind],3.5);
    }
    for (const contact of model.trajectory.contacts) dotMarker(g,project(contact),4,linePalette.FULL);
  }

  function markQuery(g,project,p,model,offPlane=false) {
    const q=project(p);
    const label=offPlane ? "Request projected" : "Request";
    const kind=model.classification.kind;
    const marker=root.PointingFamiliesWorkspace?.markRequest;
    if (marker && !offPlane) marker(g,q,kind);
    else dotMarker(g,q,6,offPlane?"#fff":linePalette[kind],gold);
    const right=q[0]+114<g.canvas.width;
    text(g,label,[q[0]+(right?10:-10),Math.max(q[1]-10,18)],dark,13,right?"left":"right");
  }

  function solid(canvas,model,camera) {
    const {w,h,g}=surface(canvas), {yaw,pitch}=camera;
    const right=[-Math.sin(yaw),Math.cos(yaw),0];
    const depth=[Math.cos(yaw)*Math.cos(pitch),Math.sin(yaw)*Math.cos(pitch),Math.sin(pitch)];
    const up=cross(depth,right);
    const factor=Math.min(w*.33,h*.38)*(camera.zoom || 1);
    const project=p=>[w/2+factor*dot(p,right),h*.48-factor*dot(p,up)];
    const sorted=model.solid.map(region=>({...region,depth:dot(scale(region.points.reduce(add,ZERO),
      1/region.points.length),depth)})).sort((a,b)=>a.depth-b.depth);
    for (const face of sorted) path(g,face.points.map(project),palette[face.kind]+(model.exact?"79":"89"),null);
    for (const [i,j] of EDGES) line(g,project(VERTICES[i]),project(VERTICES[j]),"#6c869287",1.05);
    if (model.planes) {
      for (let i=0;i<2;i++) {
        path(g,[TOP,RING[i],BOTTOM,RING[i+2]].map(project),"#738a9e16","#7a91a185");
      }
      path(g,RING.map(project),"#d7b57523","#a38d688a");
    }
    const outline=model.plane.outline.map(project);
    if (outline.length>=3) path(g,outline,"#efbe4327",gold,1.7);
    else if (outline.length===2) line(g,...outline,gold,2);
    else if (outline.length===1) dotMarker(g,outline[0],3,gold);
    for (const [axis,name] of [[[.69,0,0],"A"],[[0,.69,0],"B"],[[0,0,1.14],"C"]]) {
      const p=project(axis);
      line(g,project(ZERO),p,slate,1,[3,4]);
      text(g,name,[p[0]+6,p[1]-5],dark);
    }
    drawGStrata(g,project,model.strata);
    drawTrajectory(g,project,model);
    markQuery(g,project,model.point,model);
    text(g,model.exact?"Affine behavior sectors":"Sampled family behavior on length-envelope faces",
      [13,h-14],slate,13);
  }

  function section(canvas,model) {
    const {w,h,g}=surface(canvas), {plane}=model;
    const offPlane=Math.abs(plane.signedDistance)>tolerance;
    const projected=sub(model.point,scale(plane.normal,plane.signedDistance));
    const coords=[...plane.outline,projected,...(plane.kind==="armline"?[model.start,model.end]:[])].map(p=>uv(p,plane));
    // Preserve the aspect ratio. The origin can be on the edge of a degenerate section.
    const maxX=Math.max(.12,...coords.map(p=>Math.abs(p[0]))),maxY=Math.max(.12,...coords.map(p=>Math.abs(p[1])));
    const factor=Math.min((w-64)/(2*maxX),(h-82)/(2*maxY));
    const project=p=>{const [x,y]=uv(p,plane);return[w/2+factor*x,h*.49-factor*y];};
    const origin=project(plane.anchor);
    line(g,[16,origin[1]],[w-16,origin[1]],"#d5e0e6",1,[3,4]);
    line(g,[origin[0],20],[origin[0],h-31],"#d5e0e6",1,[3,4]);
    for (const region of model.section) path(g,region.points.map(project),palette[region.kind]+"96",null);
    const edge=plane.outline.map(project);
    if (edge.length>=3) path(g,edge,null,"#536f7c",1.7);
    else if (edge.length===2) line(g,...edge,"#536f7c",1.8);
    else if (edge.length===1) dotMarker(g,edge[0],3,slate);
    if (plane.kind==="horizontal" && plane.outline.length>1) {
      const half=(1-Math.abs(plane.height))/2;
      for (const y of [-1,1]) line(g,
        project([-half,-y*half,plane.height]),project([half,y*half,plane.height]),"#718994",1.1,[4,4]);
    }
    if (plane.kind==="armline") {
      drawTrajectory(g,project,model);
      const s=project(model.start),e=project(model.end);
      dotMarker(g,s,4,slate);dotMarker(g,e,4,slate);
      text(g,"ρ = 0",[s[0]-7,clamp(s[1]-10,19,h-31)],slate,13,"right");
      text(g,"ρ → ∞",[e[0]+7,clamp(e[1]-10,19,h-31)],slate,13);
    }
    drawGStrata(g,project,model.strata,plane);
    markQuery(g,project,projected,model,offPlane);
    text(g,plane.kind==="horizontal"?"B ↑":"Vertical = within the cutting plane",[13,20],slate,13);
    text(g,plane.kind==="horizontal"?"A = x₁ − x₂ →":"Horizontal → increasing ρ",[w-13,h-14],slate,13,"right");
  }

  function readout(model) {
    const {plane}=model;
    const section=plane.kind==="horizontal" ? "C = "+plane.height.toFixed(3)+
      " · "+(Math.abs(plane.signedDistance)<=tolerance?"request on plane":"request off plane by ΔC = "+plane.signedDistance.toFixed(3)) :
      "Fixed-arm trajectory · "+plane.outline.length+"-vertex section";
    const support=model.exact?"exact affine sectors":"sampled "+model.family+" oracle at elevation "+
      (model.inclination*180/Math.PI).toFixed(1)+"°";
    return section+" · "+support+(model.strata?" · G full set drawn only as limit curves and a point":"");
  }

  function legend(model) {
    const labels=model.exact ? [
      ["FULL","Full pointing"],["OTHER","Other Grashof"],["PARTIAL","Assemblable, non-Grashof"],
      ["EQUALITY","Length equality"]
    ] : [
      ["FULL",model.strata?"Full pointing · curves / point":"Full pointing"],
      ["PARTIAL","Partial pointing"],["NONE","Unreachable"],
      ["UNKNOWN","Unresolved"],["LIMIT","Limit geometry"]
    ];
    return labels.map(([kind,label])=>({kind,label,color:palette[kind]}));
  }

  const api={build,radii,solid,section,readout,legend,contrast,inverse,envelope,inclinationOf,classifyAt};
  root.PointingFamiliesAtlas=api;
  if (typeof module!=="undefined") module.exports=api;
})(globalThis);
