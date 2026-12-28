/* Physical workspace views, geometry-keyed caches and offline exports for B–D. */
(() => {
  "use strict";

  const S = PointingFamiliesSource;
  const TAU = 2 * Math.PI;
  const orange = "#b87927";
  const layers = ["reachable", "full_pointing", "unresolved"];
  const colors = {reachable:[110,136,155],full_pointing:[17,135,119],unresolved:[133,111,172]};
  const display = {reachable:"Reachable", full_pointing:"Full pointing", combined:"Combined"};
  const round = value => Number(value.toPrecision(5)).toString();
  const radialSet = intervals => intervals.map(([lo,hi]) => lo === hi
    ? "{"+round(lo)+"}" : "["+round(lo)+", "+round(hi)+"]").join(" ∪ ") || "∅";
  const gapControl = {lengths:[1,1,.5],p:[1.99-56/113,7.5/113,0],d:[-112/113,15/113,0]};
  const example = (id,name,lengths,p,d=[1,0,0]) => ({id,name,lengths,p,d});
  const examples = {
    B:[
      example("full","Offset shoulder · full control",[.5,1,.2],[.8,0,0],[.2,.3,Math.sqrt(.87)]),
      example("partial","Outer limit · partial control",[.5,1,.2],[1.4,0,0],[-1,0,0]),
      example("central-hole","Separated orbital hole",[.9,.35,.2],[.88,0,.1]),
      example("axial","Axial query at wrist-shell height",[.5,1,.2],[0,0,Math.sqrt(.75)]),
      example("zero-offset","Coincident wrist and tool",[.65,1.25,0],[.9,0,.3]),
      example("unreachable","Beyond maximum reach",[.5,1,.2],[1.9,0,.2]),
      example("short-terminal","Short terminal link",[.5,1.1,.08],[.8,0,.2]),
      example("equal-offsets","Equal orbital and forearm lengths",[.8,.8,.18],[.8,0,.15]),
      example("terminal-dominated","Terminal-dominated source",[.4,.7,.95],[.5,0,.1]),
      example("meridian-pair","Same radius as the full control on the axis",[.5,1,.2],[0,0,.8])
    ],
    C:[
      example("full","Certified central ball",[1,1,.5],[.05,0,0],[.2,.3,Math.sqrt(.87)]),
      {id:"partial",name:"Missing direction inside the A/D envelope",...gapControl},
      example("axial","Exact axial coverage",[1,1,.5],[0,0,1.2]),
      example("unequal","Unequal proximal links",[1.25,.9,.6],[.16,0,.12]),
      example("unknown","Unresolved off-axis query",[1,1,.5],[1,0,.2]),
      example("unreachable","Beyond maximum reach",[1,1,.5],[2.7,0,.1]),
      example("folded","Coincident wrist at central query",[1,1,.5],[.5,0,0]),
      example("short-terminal","Short terminal link",[1,1,.12],[.1,0,0]),
      example("inner-hole","Unequal lengths with an inner positional hole",[1.6,.65,.2],[.25,0,.2]),
      example("zero-offset","Terminal hinge at tool point",[1,1,0],[.75,0,.2])
    ],
    D:[
      example("full","Spherical shoulder · full control",[1,1,.5],[1.2,0,0],[.2,.3,Math.sqrt(.87)]),
      example("partial","Outer shell · partial control",[1,1,.5],[1.7,0,0],[-1,0,0]),
      {id:"comparison",name:"Full at Family C’s discriminating query",...gapControl},
      example("ball-shell","Separated ball and shell",[1,.75,.4],[.15,0,0]),
      example("equality","Isolated origin and spherical shell",[1.5,.75,.75],[1.5,0,0]),
      example("unreachable","Beyond maximum reach",[1,1,.5],[2.7,0,.1]),
      example("short-terminal","Short terminal link",[1.6,1.2,.2],[1.8,0,.15]),
      example("terminal-dominated","Central ball with terminal-dominated lengths",[.9,.7,1.4],[.1,0,0]),
      example("empty-full","Exact empty full-pointing set",[1.6,.6,.8],[1.3,0,.2]),
      example("zero-offset","Coincident wrist and tool",[1.1,.75,0],[.8,0,.2])
    ]
  };

  // Matched B/F examples exercise equal output sets with different physical chains.
  examples.F=examples.B.map(x=>({...x,name:x.id==="full"?"Offset spherical joint · full control":x.name}));
  examples.F[4]=example("zero-base","Coincident base and spherical centers",[0,1,.2],[.95,0,0]);
  examples.G=[
    example("regular","Regular internal wrist roll",[1,.6,.3],[1.7,.2,.2],[1/3,2/3,2/3]),
    example("unreachable","Beyond the ordinary workspace",[1,.6,.3],[3,0,0]),
    example("singleton","Full pointing only at the origin",[0,1,1],[0,0,0]),
    example("zero-tool","Full pointing on the wrist surface",[1,.6,0],[1.6,0,0]),
    example("section","Full meridian, partial sphere",[1,.6,.6],[1,0,0],[0,0,1]),
    example("spindle","Negative signed-radius spindle branch",[.3,.7,.2],[.6,0,0]),
    example("horn","Horn-axis contact",[.6,.6,.3],[0,0,.3],[0,0,1]),
    example("ring-hole","Unreachable central hole",[1,.6,.3],[0,0,0]),
    example("off-singleton","Away from the full-pointing singleton",[0,1,1],[1,0,0],[.5,Math.sqrt(.75),0]),
    example("off-surface","Inside the tube, off the wrist surface",[1,.6,0],[1.5,0,0])
  ];

  const compare = (a,b) => a.length === b.length && a.every((x,i) => x === b[i]);
  const size = lengths => lengths.reduce((a,b) => a+b,0);
  const positionEnvelope = lengths => [[Math.max(0,2*Math.max(...lengths)-size(lengths)),size(lengths)]];
  const inside = (intervals,x,open=false) => intervals.some(([a,b]) => open ? x>a && x<b : x>=a && x<=b);
  const prettyRoute = route => route==="section" ? "Meridional section" :
    route==="sampled" ? "Sampled mesh" : "Analytical workspace";

  function cInnerRadius(lengths) {
    if (compare(lengths,[1,1,.5])) return .5;
    const c = lengths[2];
    if (!c) return 0;
    // At nonzero equatorial radius, CERTIFIED_BOUND uses the uniform
    // sufficient ball criterion (not the axial full-pointing rule).
    const proved = radius => {
      const s = PointingFamiliesC.classify(lengths,[radius,0,0]);
      return s.kind==="FULL" && s.method==="CERTIFIED_BOUND";
    };
    let low=0, high=c;
    for (let i=0;i<46;i++) {
      const mid=(low+high)/2;
      if (proved(mid)) low=mid;
      else high=mid;
    }
    // Leave a floating-point inset at a custom-length boundary.
    return Math.max(0,low-size(lengths)*1e-10);
  }

  function cCellGrid(lengths) {
    const data = globalThis.PointingFamiliesCMap;
    if (!data || !compare(lengths,data.lengths)) return null;
    const states=data.rows.flatMap(row=>[
      [...row].flatMap(code=>[code,code]),[...row].flatMap(code=>[code,code])
    ]);
    for (const [j,i,labels] of data.refinements) for (let k=0;k<4;k++) {
      states[2*j+(k>>1)][2*i+(k%2)]=labels[k];
    }
    return {states,step:data.step/2,z0:data.z0};
  }

  // Indexed surface of revolution. The ordered (r,z) segment leaves the
  // occupied meridional region on its left. Every ring has a single seam.
  function revolve(segments,steps=48) {
    const vertex=[], indices=[], rings=new Map();
    function ring([radius,z]) {
      const key=radius.toPrecision(15)+","+z.toPrecision(15);
      if (rings.has(key)) return rings.get(key);
      const pole=radius===0;
      const start=vertex.length/3;
      for (let i=0;i<(pole?1:steps);i++) {
        const angle=TAU*i/steps;
        vertex.push(radius*Math.cos(angle),radius*Math.sin(angle),z);
      }
      const result=i=>start+(pole?0:i%steps);
      rings.set(key,result);
      return result;
    }
    for (const [first,last] of segments) {
      if (!first[0] && !last[0]) continue;
      const a=ring(first),b=ring(last);
      for (let i=0;i<steps;i++) {
        if (a(i)!==a(i+1)) indices.push(a(i),a(i+1),b(i+1));
        if (b(i)!==b(i+1)) indices.push(a(i),b(i+1),b(i));
      }
    }
    return {position:Float32Array.from(vertex),indices:Uint32Array.from(indices)};
  }

  function meridionalContour(lengths, field, nr=40) {
    const edge=size(lengths)*16/15, step=edge/nr;
    const points=Array.from({length:2*nr+1},(_,j)=>Array.from({length:nr+1},(_,i)=>
      [i*step,(j-nr)*step]));
    const positive=points.map(row=>row.map(field));
    const corners=[[0,0],[1,0],[1,1],[0,1]], edges=new Map();
    function crossing(i,j,k) {
      let [di,dj]=corners[k], [ei,ej]=corners[(k+1)%4];
      let x=i+di,y=j+dj,u=i+ei,v=j+ej;
      // Canonical edge order gives exactly shared crossing vertices.
      if (x>u || y>v) [x,y,u,v]=[u,v,x,y];
      const key=x+","+y+","+u+","+v;
      if (!edges.has(key)) {
        let a=points[y][x],b=points[v][u];
        const sign=positive[y][x];
        for (let h=0;h<23;h++) {
          const mid=[(a[0]+b[0])/2,(a[1]+b[1])/2];
          if (field(mid)===sign) a=mid;
          else b=mid;
        }
        edges.set(key,[(a[0]+b[0])/2,(a[1]+b[1])/2]);
      }
      return edges.get(key);
    }
    const segments=[];
    for (let j=0;j<2*nr;j++) for (let i=0;i<nr;i++) {
      const occupied=corners.map(([di,dj])=>positive[j+dj][i+di]);
      const hits=corners.flatMap((_,k)=>occupied[k]!==occupied[(k+1)%4]?[k]:[]);
      if (hits.length===2) {
        hits.sort((a,b)=>Number(occupied[b])-Number(occupied[a]));
        segments.push(hits.map(k=>crossing(i,j,k)));
      } else if (hits.length===4) {
        for (const k of hits.filter(k=>occupied[k])) {
          segments.push([crossing(i,j,k),crossing(i,j,(k+3)%4)]);
        }
      }
    }
    return revolve(segments);
  }

  function cellBoundary(grid, code) {
    const {states,step,z0}=grid;
    const points=(r,z)=>[r*step,z0+z*step];
    const segments=[];
    for (const [j,row] of states.entries()) for (const [i,state] of row.entries()) {
      if (state!==code) continue;
      const [tl,tr,br,bl]=[points(i,j+1),points(i+1,j+1),points(i+1,j),points(i,j)];
      if (states[j+1]?.[i]!==code) segments.push([tr,tl]);
      if (row[i+1]!==code) segments.push([br,tr]);
      if (states[j-1]?.[i]!==code) segments.push([bl,br]);
      if (i>0 && row[i-1]!==code) segments.push([tl,bl]);
    }
    return revolve(segments,36);
  }

  function cutOutInner(intervals,radius) {
    return intervals.flatMap(([lo,hi])=>hi<=radius?[]:[[Math.max(lo,radius),hi]]);
  }

  // The signed meridian crosses the symmetry axis in spindle geometry.
  // Insert these axis vertices explicitly, then mirror each negative branch.
  function wristMeridian([a,b]) {
    const roots=a<=b ? [Math.acos(-a/b),TAU-Math.acos(-a/b)] : [];
    const angles=[...new Set([...Array.from({length:97},(_,i)=>i*TAU/96),...roots])]
      .sort((x,y)=>x-y);
    const at=theta=>{
      if (theta===TAU) theta=0;
      return [roots.includes(theta)?0:a+b*Math.cos(theta),-b*Math.sin(theta)];
    };
    return angles.slice(1).map((hi,i)=>{
      const a0=at(angles[i]),a1=at(hi);
      const pair=[a0,a1].map(([r,z])=>[Math.abs(r),z]);
      return a0[0]+a1[0]<0 ? pair.reverse() : pair;
    });
  }

  function gGeometry(lengths) {
    const oracle=globalThis.PointingFamiliesG;
    const strata=oracle.fullWorkspace(lengths);
    const empty=()=>({position:new Float32Array(),indices:new Uint32Array()});
    if (strata.kind==="surface") {
      const meridian=wristMeridian(lengths),surface=revolve(meridian);
      return {strata,meridian,mesh:{reachable:surface,full_pointing:surface}};
    }
    const reachable=meridionalContour(lengths,([r,z])=>oracle.classify(lengths,[r,0,z]).reachMargin>0);
    const full=strata.kind==="singleton" ?
      {position:new Float32Array([0,0,0]),indices:new Uint32Array(),points:[0]} : empty();
    return {strata,mesh:{reachable,full_pointing:full}};
  }

  function analytic(family,lengths) {
    const exact=intervals=>{
      const raw=LiveWorkspaceMesh.exact(intervals);
      return {...raw,position:Float32Array.from(raw.position),indices:Uint32Array.from(raw.indices)};
    };
    const oracle=globalThis["PointingFamilies"+family];
    if (family==="D") {
      const radial=oracle.intervals(lengths);
      return {...radial,mesh:{reachable:exact(radial.reachable),full_pointing:exact(radial.full)}};
    }
    if (family==="G") return gGeometry(lengths);
    if (family==="B" || family==="F") {
      return {mesh:{
        reachable:meridionalContour(lengths,([r,z])=>oracle.classify(lengths,[r,0,z]).reachMargin>0),
        full_pointing:meridionalContour(lengths,([r,z])=>oracle.classify(lengths,[r,0,z]).margin>0)
      }};
    }
    const grid=cCellGrid(lengths);
    const radius=cInnerRadius(lengths);
    const reachable=positionEnvelope(lengths);
    const full=radius?[[0,radius]]:[];
    // The D radial predicate is necessary for C. Its complement can never
    // contain a full-pointing query. Only the C certificate contributes teal.
    const outer=PointingFamiliesD.intervals(lengths).full;
    const unresolved=cutOutInner(outer,radius);
    return {reachable,full,grid,radius,outer,unresolved,mesh:{
      reachable:exact(reachable),
      full_pointing:exact(full),
      unresolved:grid ? cellBoundary(grid,"U") : exact(unresolved)
    }};
  }

  function sample(family,lengths,n=41) {
    const extent=size(lengths)*16/15, spacing=2*extent/(n-1);
    if (family==="G" && lengths[2]===0) {
      // Equality cannot be rasterized as a filled Cartesian solid.
      return {...gGeometry(lengths),n,extent,spacing};
    }
    const masks={reachable:new Uint8Array(n**3), full_pointing:new Uint8Array(n**3)};
    if (family==="C") masks.unresolved=new Uint8Array(n**3);
    const analyticRadial=family==="D"?PointingFamiliesD.intervals(lengths):null;
    const cReach=family==="C"?positionEnvelope(lengths):null;
    const oracle=globalThis["PointingFamilies"+family];
    const pos=i=>(i-(n-1)/2)*spacing;
    // Independent Cartesian lattice with a symmetry cache for B/C samples.
    // The integer squared xy index keeps rotationally equal samples equal.
    const classAt=new Map(), half=(n-1)/2;
    let index=0;
    for (let i=0;i<n;i++) for (let j=0;j<n;j++) for (let k=0;k<n;k++,index++) {
      const r2=(i-half)**2+(j-half)**2, r=Math.sqrt(r2)*spacing, z=pos(k), rho=Math.hypot(r,z);
      if (analyticRadial) {
        masks.reachable[index]=Number(inside(analyticRadial.reachable,rho,true));
        masks.full_pointing[index]=Number(inside(analyticRadial.full,rho,true));
        continue;
      }
      const key=r2*n+k;
      if (!classAt.has(key)) classAt.set(key,oracle.classify(lengths,[r,0,z]));
      const cls=classAt.get(key);
      if (family==="B" || family==="F" || family==="G") {
        masks.reachable[index]=Number(cls.reachMargin>0);
        if (family!=="G") masks.full_pointing[index]=Number(cls.margin>0);
      } else {
        masks.reachable[index]=Number(inside(cReach,rho,true));
        // An axial singleton is a valid query result but has no sampled volume.
        let full=cls.kind==="FULL" && cls.method==="CERTIFIED_BOUND";
        if (!r && cls.kind==="FULL") {
          const nearby=oracle.classify(lengths,[spacing*1e-5,0,z]);
          full=nearby.kind==="FULL" && nearby.method==="CERTIFIED_BOUND";
        }
        masks.full_pointing[index]=Number(full && masks.reachable[index]);
        masks.unresolved[index]=Number(cls.kind==="UNKNOWN" && masks.reachable[index]);
      }
    }
    const mesh=Object.fromEntries(Object.entries(masks).map(([name,mask])=>
      [name,LiveWorkspaceMesh.contour(mask,n,extent)]));
    if (family==="G" && oracle.fullWorkspace(lengths).kind==="singleton") {
      mesh.full_pointing={position:new Float32Array([0,0,0]),indices:new Uint32Array(),points:[0]};
    }
    return {mesh,n,extent,spacing};
  }

  function markRequest(g,[x,y],kind) {
    const color={FULL:"#087b71",PARTIAL:"#a95d2b",NONE:"#a5293f",UNKNOWN:"#78599c"}[kind];
    g.save();
    g.lineWidth=2;g.strokeStyle=color;g.fillStyle=color;g.beginPath();
    if (kind==="NONE") {
      g.moveTo(x-5,y-5);g.lineTo(x+5,y+5);g.moveTo(x+5,y-5);g.lineTo(x-5,y+5);g.stroke();
    } else {
      if (kind==="FULL") g.arc(x,y,5.5,0,TAU);
      else if (kind==="PARTIAL") {
        g.moveTo(x,y-6);g.lineTo(x+6,y);g.lineTo(x,y+6);g.lineTo(x-6,y);g.closePath();
      } else g.rect(x-5,y-5,10,10);
      g.fill();
      g.fillStyle="#fff";g.beginPath();g.arc(x,y,1.8,0,TAU);g.fill();
    }
    g.restore();
  }

  function appendSection(g,w,h,family,query,{mode,extent,targetMarker},data) {
    const center=[w/2,h/2], factor=Math.min(w,h)*.44/extent;
    const {lengths,p}=query;
    const world=([x,z])=>[center[0]+factor*x,center[1]-factor*z];
    const paint=(rgb,alpha)=>"rgba("+rgb.join(",")+","+alpha+")";
    function bands(intervals, layer, opacity=.65) {
      for (const [lo,hi] of intervals) {
        if (!hi) {
          WorkspaceMeshView.mark(g,center,paint(colors[layer],1),4.4);
          continue;
        }
        g.beginPath();
        g.arc(...center,hi*factor,0,TAU);
        if (lo===hi) g.setLineDash([4,4]);
        else {
          if (lo) {
            g.moveTo(center[0]+lo*factor,center[1]);
            g.arc(...center,lo*factor,0,TAU,true);
          }
          g.fillStyle=paint(colors[layer],opacity);
          g.fill("evenodd");
        }
        g.strokeStyle=paint(colors[layer],.9);
        g.lineWidth=1.1;
        g.stroke();
        g.setLineDash([]);
      }
    }
    g.clearRect(0,0,w,h);
    if (data?.meridian) {
      g.beginPath();
      for (const sign of [-1,1]) for (const [[ra,za],[rb,zb]] of data.meridian) {
        g.moveTo(...world([sign*ra,za]));
        g.lineTo(...world([sign*rb,zb]));
      }
      g.strokeStyle=paint(colors[mode==="reachable"?"reachable":"full_pointing"],1);
      g.lineWidth=2;
      g.stroke();
    } else if (family==="B" || family==="F" || family==="G") {
      const classifier=globalThis["PointingFamilies"+family].classify;
      // Raster sample of meridional sections, independent of mesh topology.
      const n=76, step=extent*2/n, pixel=step*factor;
      for (let j=0;j<n;j++) for (let i=0;i<n/2;i++) {
        const r=(i+.5)*step,z=(j+.5)*step-extent;
        const {kind}=classifier(lengths,[r,0,z]);
        if (kind==="NONE" || (kind!=="FULL" && mode==="full_pointing") ||
            (family==="G" && mode==="full_pointing")) continue;
        const layer=kind==="FULL" && mode!=="reachable" && family!=="G" ? "full_pointing" : "reachable";
        g.fillStyle=paint(colors[layer],.67);
        for (const x of [i*step,-(i+1)*step]) {
          const [left,top]=world([x,z+step/2]);
          g.fillRect(left,top,pixel+.14,pixel+.14);
        }
      }
    } else {
      if (mode!=="full_pointing") bands(data.reachable,"reachable",.43);
      if (mode!=="reachable") {
        if (family==="C" && data.grid) {
          const {states,step,z0}=data.grid;
          g.fillStyle=paint(colors.unresolved,.28);
          for (const [j,row] of states.entries()) for (const [i,k] of row.entries()) {
            if (k!=="U") continue;
            for (const x of [i*step,-(i+1)*step]) {
              const [left,top]=world([x,z0+(j+1)*step]);
              g.fillRect(left,top,step*factor+.12,step*factor+.12);
            }
          }
        } else if (family==="C") bands(data.unresolved,"unresolved",.2);
        bands(data.full,"full_pointing",.67);
      }
    }
    g.beginPath();
    g.moveTo(12,center[1]); g.lineTo(w-12,center[1]);
    g.moveTo(center[0],15); g.lineTo(center[0],h-15);
    g.strokeStyle="#718997"; g.lineWidth=.85; g.setLineDash([3,4]); g.stroke(); g.setLineDash([]);
    g.fillStyle="#486475"; g.font="12px system-ui";
    g.fillText("z",center[0]+6,18);
    g.fillText("horizontal @ target azimuth",w-174,h-10);
    WorkspaceMeshView.mark(g,center,"#263c50",2.7);
    if (data?.strata?.kind==="singleton" && mode!=="reachable") {
      WorkspaceMeshView.mark(g,center,paint(colors.full_pointing,1),6);
    }
    const target=world([Math.hypot(p[0],p[1]),p[2]]);
    if (targetMarker) targetMarker(g,target); else WorkspaceMeshView.mark(g,target,orange,4.7);
  }

  const triangleCache=new WeakMap();
  function triangles(mesh) {
    if (!triangleCache.has(mesh)) {
      const vertex=i=>[mesh.position[3*i],mesh.position[3*i+1],mesh.position[3*i+2]];
      const data=[];
      for (let i=0;i<mesh.indices.length;i+=3) {
        const points=[vertex(mesh.indices[i]),vertex(mesh.indices[i+1]),vertex(mesh.indices[i+2])];
        const centroid=points[0].map((v,j)=>(v+points[1][j]+points[2][j])/3);
        const n=S.cross(S.sub(points[1],points[0]),S.sub(points[2],points[0]));
        if (!S.norm(n)) continue;
        const shade=.70+.30*Math.abs(S.dot(S.unit(n),[.23,-.39,.89]));
        data.push({points,centroid,shade});
      }
      triangleCache.set(mesh,data);
    }
    return triangleCache.get(mesh);
  }

  function paintTriangles(g,project,toward,az,mesh,chosen,{cutaway,wire,overlay=false}) {
    const polygons=[];
    const cutX=Math.cos(az), cutY=Math.sin(az);
    for (const name of chosen) {
      const opaque=overlay ? (name==="full_pointing"?.18:.14) :
        name==="full_pointing"?.90 : name==="unresolved"?.26 : chosen.length>1?.22:.82;
      for (const {points,centroid,shade} of triangles(mesh[name])) {
        const [x,y]=centroid;
        if (cutaway && cutX*x+cutY*y>Math.SQRT1_2*Math.hypot(x,y)) continue;
        const rgb=colors[name].map(v=>Math.round(v*shade));
        polygons.push({points,depth:S.dot(centroid,toward),fill:"rgba("+rgb.join(",")+","+opaque+")"});
      }
    }
    polygons.sort((a,b)=>a.depth-b.depth);
    for (const poly of polygons) {
      g.beginPath();
      poly.points.forEach((point,i)=>i?g.lineTo(...project(point)):g.moveTo(...project(point)));
      g.closePath();
      g.fillStyle=poly.fill;
      g.fill();
      if (wire) {
        g.lineWidth=.45;
        g.strokeStyle="rgba(44,71,84,.37)";
        g.stroke();
      }
    }
  }

  function drawTriangles(g,w,h,camera,mode,mesh,{extent,target,cutaway,wire,targetMarker}) {
    const {project,toward}=WorkspaceMeshView.projection(w,h,camera,extent);
    g.clearRect(0,0,w,h);
    const chosen=layers.filter(name=>mesh[name] && (mode==="combined" || name===mode ||
      (mode==="full_pointing" && name==="unresolved")));
    paintTriangles(g,project,toward,camera.azimuth,mesh,chosen,{cutaway,wire});
    for (const group of chosen) for (const point of mesh[group].points || []) {
      const xyz=Array.from(mesh[group].position.slice(3*point,3*point+3));
      WorkspaceMeshView.mark(g,project(xyz),"rgb("+colors[group].join(",")+")",4);
    }
    WorkspaceMeshView.mark(g,project([0,0,0]),"#263c50",2.7);
    if (target) {
      const at=project(target);
      if (targetMarker) targetMarker(g,at); else WorkspaceMeshView.mark(g,at,orange,4.7);
    }
    if (chosen.every(name=>!mesh[name].indices.length && !mesh[name].points?.length)) {
      WorkspaceMeshView.label(g,w,h,"No surface in this view");
    }
  }

  function save(filename,content,mime="text/plain") {
    const url=URL.createObjectURL(new Blob([content],{type:mime}));
    const link=document.createElement("a");
    link.href=url;
    link.download=filename;
    link.click();
    setTimeout(()=>URL.revokeObjectURL(url),1000);
  }

  function create(family,{cacheSize=3,gridSize=41}={}) {
    const aCache=new Map(), sCache=new Map();
    const key=lengths=>lengths.join(",");
    function cached(cache,lengths,build) {
      const id=key(lengths);
      if (!cache.has(id)) {
        cache.set(id,build(family,lengths));
        if (cache.size>cacheSize) cache.delete(cache.keys().next().value);
      }
      return cache.get(id);
    }
    const direct=lengths=>cached(aCache,lengths,analytic);
    const generate=lengths=>cached(sCache,lengths,(id,values)=>sample(id,values,gridSize));
    const ready=lengths=>sCache.has(key(lengths));

    function readout(lengths,route) {
      if (family==="G") {
        const strata=globalThis.PointingFamiliesG.fullWorkspace(lengths);
        const full={empty:"Full pointing ∅", singleton:"Full pointing at O · 0D",
          surface:"Full pointing on wrist surface · 2D"}[strata.kind];
        if (route==="sampled" && !ready(lengths)) return "Build the sampled mesh for these lengths. "+full+".";
        const reach=strata.kind==="surface"
          ? "Wrist surface rendered as a surface in each mesh route."
          : "Ordinary reachability from the exact sphere-to-wrist-surface distance interval. Meshes are display approximations.";
        return full+" · "+reach;
      }
      if (route==="sampled") {
        const data=sCache.get(key(lengths));
        if (!data) return "Build the sampled mesh for these lengths.";
        return "Approximate "+data.n+"³ Cartesian solid boundary · grid spacing "+round(data.spacing)+
          " physical units. "+(family==="C" ? "Teal samples satisfy the C certificate. Purple samples are unresolved." :
          "Isolated equalities are available in the analytical view when present.");
      }
      if (family==="B" || family==="F") return "Exact query predicate from meridional sphere extrema. "+
        (route==="section" ? "Section raster" : "Refined 40 × 80 meridional contour revolved into a mesh")+
        " is a display approximation. Equality sets may have zero volume.";
      if (family==="D") {
        const a=direct(lengths);
        return "Reachable ρ "+radialSet(a.reachable)+" · full pointing ρ "+radialSet(a.full)+
          ". "+(route==="section"?"Exact central meridional bands.":"Analytical radius tessellation.")+
          " Singular surfaces and points have zero volume.";
      }
      const a=direct(lengths);
      return "Exact position shell ρ "+radialSet(a.reachable)+" · certified full inner band ρ "+
        radialSet(a.full)+". "+(a.grid ? "Purple marks unresolved rational map cells. " :
          "Purple marks the unresolved part of the necessary outer bound. ")+
        "This view reports bounds for C’s full-pointing set.";
    }

    function draw(canvas,query,cam,options={}) {
      const {route="section",mode="combined",cutaway=true,wire=false}=options;
      const {lengths,p:target}=query;
      const {width:w,height:h}=canvas;
      const g=canvas.getContext("2d");
      const camera={azimuth:cam.yaw,elevation:cam.pitch,zoom:cam.zoom??1};
      const extent=options.extent || 1.12*Math.max(size(lengths),Math.hypot(...target));
      const targetMarker=options.targetKind ?
        (ctx,position)=>markRequest(ctx,position,options.targetKind) : undefined;
      const renderOpts={extent,target,cutaway,wire,targetMarker};
      if (route==="section") {
        appendSection(g,w,h,family,query,{mode,extent,targetMarker},family==="B" || family==="F"?null:direct(lengths));
      } else if (route==="sampled") {
        const data=sCache.get(key(lengths));
        if (!data) {
          g.clearRect(0,0,w,h);
          WorkspaceMeshView.label(g,w,h,"Build a Cartesian sampled mesh");
        } else if (family==="G" || !SampledWorkspaceView.draw(g,w,h,camera,mode,data.mesh,renderOpts)) {
          drawTriangles(g,w,h,camera,mode,data.mesh,renderOpts);
        }
      } else if (family==="D") {
        const {reachable,full}=direct(lengths);
        WorkspaceMeshView.draw(g,w,h,camera,{reachable,full_pointing:full},mode,renderOpts);
      } else {
        const {mesh}=direct(lengths);
        if (family==="G" || !SampledWorkspaceView.draw(g,w,h,camera,mode,mesh,renderOpts)) {
          drawTriangles(g,w,h,camera,mode,mesh,renderOpts);
        }
      }
    }

    function object(lengths,route,mode) {
      const meshRoute=route==="sampled"?"sampled":"analytical";
      const data=meshRoute==="sampled"?sCache.get(key(lengths)):direct(lengths);
      if (!data) return null;
      const ordered=Object.fromEntries(layers.filter(name=>data.mesh[name] &&
        (mode==="combined" || name===mode || name==="unresolved" && mode==="full_pointing"))
        .map(name=>[name,data.mesh[name]]));
      return ["# Family "+family,"# Material groups identify evidence layers.","mtllib pointing-family-workspace.mtl",
        LiveWorkspaceMesh.obj(ordered,display[mode]+" · "+prettyRoute(meshRoute)+" · a,b,c="+lengths.join(",")
          +" · "+readout(lengths,meshRoute)).replace(/^g (\w+)$/gm,"g $1\nusemtl $1")].join("\n");
    }

    function download(lengths,route,mode) {
      const output=object(lengths,route,mode);
      if (output) save("pointing-"+family.toLowerCase()+"-"+mode+"-"+
        (route==="sampled"?"sampled":"analytical")+".obj",output);
    }

    function overlay(lengths,{reachable=false,full_pointing=false,cutaway=true,wire=false}={}) {
      const chosen=[...(reachable?["reachable"]:[]),...(full_pointing?["full_pointing"]:[])];
      if (!chosen.length) return null;
      const {mesh}=direct(lengths);
      return (g,project,toward,azimuth)=>{
        paintTriangles(g,project,toward,azimuth,mesh,chosen,{cutaway,wire,overlay:true});
        if (family==="G" && full_pointing && mesh.full_pointing.points?.length) {
          WorkspaceMeshView.mark(g,project([0,0,0]),"rgb("+colors.full_pointing.join(",")+")",5);
        }
      };
    }

    function manifest(lengths,route) {
      const rec=route==="sampled"?sCache.get(key(lengths)):direct(lengths);
      return {
        family,physical_lengths:[...lengths],angle_and_length_convention:"world z up, physical length units",
        route,readout:readout(lengths,route),
        extraction: family==="G" && lengths[2]===0 ? {method:"Analytic wrist surface tessellation"} :
          route==="sampled" ?
            {method:"Cartesian contour",grid_size:rec?.n ?? null,spacing:rec?.spacing ?? null} :
            {method:family==="C"?"certified and necessary bounds":family==="D"?"exact radius tessellation":
              "meridional contour and revolution",meridional_bins:family==="D" || family==="C"?null:[40,80]},
        full_pointing_stratum:family==="G"?globalThis.PointingFamiliesG.fullWorkspace(lengths):null,
        radial:rec?.reachable ? {reachable:rec.reachable,full:rec.full,necessary_outer:rec.outer ?? null}:null,
        unresolved:family==="C"?(rec?.grid?"rational meridional map cells":"certification gap"):null,
        geometry:rec ? Object.fromEntries(Object.entries(rec.mesh).map(([name,m])=>
          [name,{vertices:m.position.length/3,triangles:m.indices.length/3,points:m.points?.length || 0}])) : null
      };
    }

    return {draw,readout,ready,generate,download,object,analytic:direct,overlay,manifest};
  }

  const material=() => layers.map(layer=>"newmtl "+layer+"\nKd "+
    colors[layer].map(x=>(x/255).toFixed(3)).join(" ")+"\nd "+
    (layer==="unresolved"?.28:layer==="reachable"?.58:1)).join("\n\n")+"\n";
  globalThis.PointingFamiliesWorkspace={create,examples,save,material,prettyRoute,markRequest};
})();
