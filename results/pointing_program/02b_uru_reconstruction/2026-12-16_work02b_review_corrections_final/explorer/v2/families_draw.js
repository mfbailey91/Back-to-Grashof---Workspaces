/* Canvas views for the opt-in family panels. All plots share world +z as up. */
(function (root) {
  "use strict";
  const S = root.PointingFamiliesSource;
  const ink="#294656", muted="#526975", gold="#b58218", purple="#6f4c9a";
  const TAU=2*Math.PI;
  const limit=(x,lo,hi) => Math.min(hi,Math.max(lo,x));
  const label=(g,text,p,color=ink) => {g.fillStyle=color; g.fillText(text,p[0],p[1]);};
  const segment=(g,a,b,color,width=1,dash=[]) => {
    g.beginPath(); g.setLineDash(dash); g.lineWidth=width; g.strokeStyle=color;
    g.moveTo(a[0],a[1]); g.lineTo(b[0],b[1]); g.stroke(); g.setLineDash([]);
  };
  const marker=(g,p,fill,r=4,stroke="white") => {
    g.beginPath(); g.fillStyle=fill; g.arc(p[0],p[1],r,0,TAU); g.fill();
    g.lineWidth=1.4; g.strokeStyle=stroke; g.stroke();
  };
  const polygon=(g,points,fill) => {
    g.beginPath(); g.moveTo(points[0][0],points[0][1]);
    for (const p of points.slice(1)) g.lineTo(p[0],p[1]);
    g.closePath(); g.fillStyle=fill; g.fill();
  };
  function base(canvas) {
    const w=canvas.width,h=canvas.height,g=canvas.getContext("2d");
    g.clearRect(0,0,w,h);
    g.font="15px system-ui, sans-serif"; g.lineCap="round"; g.lineJoin="round";
    return {w,h,g};
  }

  function projection(camera,center,factor) {
    const {yaw,pitch}=camera;
    const right=[-Math.sin(yaw),Math.cos(yaw),0];
    const depth=[Math.cos(yaw)*Math.cos(pitch),Math.sin(yaw)*Math.cos(pitch),Math.sin(pitch)];
    const up=S.cross(depth,right);
    return {
      depth, point:p => [center[0]+factor*S.dot(p,right),center[1]-factor*S.dot(p,up),S.dot(p,depth)]
    };
  }

  function arrow(g,a,b,color,dash=[]) {
    segment(g,a,b,color,2.5,dash);
    const v=Math.atan2(b[1]-a[1],b[0]-a[0]);
    for (const side of [-1,1]) segment(g,b,
      [b[0]-8*Math.cos(v+side*.48),b[1]-8*Math.sin(v+side*.48)],color,2.5);
  }

  const direction=(longitude,latitude) => [
    Math.cos(latitude)*Math.cos(longitude),Math.cos(latitude)*Math.sin(longitude),Math.sin(latitude)
  ];
  const meridian=(lambda,beta) => [
    Math.cos(lambda)*Math.sin(beta),Math.sin(lambda)*Math.sin(beta),Math.cos(beta)
  ];

  function sphereSamples(query,oracle,proof,quick=false) {
    const faces=[],cols=quick?24:36,rows=quick?12:18;
    for (let j=0;j<rows;j++) for (let i=0;i<cols;i++) {
      const lon=i*TAU/cols,lat=j*Math.PI/rows-Math.PI/2;
      const dl=TAU/cols,dt=Math.PI/rows,normal=direction(lon+dl/2,lat+dt/2);
      const value=proof===undefined?oracle.direction(query.lengths,query.p,normal).feasible:proof;
      faces.push({
        normal,value,points:[direction(lon,lat),direction(lon+dl,lat),
          direction(lon+dl,lat+dt),direction(lon,lat+dt)]
      });
    }
    return faces;
  }

  function sphere(canvas,camera,faces,q,kind,exact,sampled,traceDirections,shown,missing,section,locus=null) {
    const {w,h,g}=base(canvas);
    const {point:proj,depth}=projection(camera,[w*.50,h*.49],.40*Math.min(w,h)*(camera.zoom || 1));
    const origin=proj([0,0,0]);
    const opaque=exact && (kind==="FULL" || kind==="NONE");
    for (const face of faces) {
      const u=S.dot(depth,face.normal);
      if (u<-.08) continue;
      const value=opaque ? kind==="FULL" : sampled ? face.value : null;
      const level=.58+.42*Math.max(0,u);
      const rgb=value===true ? [36,150,135] : value===false ? [159,176,184] : [169,157,190];
      polygon(g,face.points.map(proj),"rgb("+rgb.map(c => Math.round(c*level+245*(1-level))).join(",")+")");
    }
    let previous=null;
    for (let i=0;i<=120;i++) {
      const d=meridian(q.lambda,i*TAU/120);
      const at=proj(d);
      if (previous && at[2]>0 && previous[2]>0) segment(g,previous,at,"#ffffff",1.7);
      previous=at;
    }
    if (section) {
      const onSphere=beta=>proj(meridian(q.lambda,beta));
      drawSectionArcs(g,onSphere,section,3,true);
    }
    // Lines and points on the direction sphere carry no area.
    if (locus) {
      for (const curve of locus.lines || []) {
        for (let i=1;i<curve.length;i++) {
          const a=proj(curve[i-1]),b=proj(curve[i]);
          if (a[2]>=0 && b[2]>=0) segment(g,a,b,"#087e75",2.8);
        }
      }
      for (const d of locus.points || []) {
        const at=proj(d);
        if (at[2]>=0) marker(g,at,"#13776e",3.8);
      }
    }
    for (const d of traceDirections) {
      const at=proj(d);
      if (at[2]>=0) marker(g,at,purple,2.5,"rgba(255,255,255,.65)");
    }
    const requestedMissing=missing && S.norm(S.sub(missing,q.d))<1e-7;
    if (missing && !requestedMissing) {
      const m=proj(missing);
      marker(g,m,"#a33d32",5);
      label(g,"missing",[limit(m[0]+8,12,w-55),m[1]-5],"#a33d32");
    }
    if (shown) marker(g,proj(shown),"#15736b",5);
    const requested=proj(q.d);
    arrow(g,origin,requested,gold,requested[2]<0?[4,4]:[]);
    marker(g,requested,requestedMissing?"#a33d32":gold,6,requestedMissing?gold:"white");
    const requestLabel=requestedMissing ? "requested · infeasible" : "requested";
    label(g,requestLabel,[limit(requested[0]+8,12,w-161),requested[1]-9],
      requestedMissing?"#8e312b":gold);
    label(g,"+z",[proj([0,0,1])[0]+9,proj([0,0,1])[1]+5],ink);
  }

  const arcPaint={intervals:"#138578",blocked:"#a8563b",unresolved:"#8d78a6"};
  function drawSectionArcs(g,map,set,width,hideBack=false) {
    for (const [key,color] of Object.entries(arcPaint)) {
      for (const [lo,hi] of set[key]) {
        const n=Math.max(1,Math.ceil((hi-lo)*45));
        let a=map(lo);
        for (let i=1;i<=n;i++) {
          const b=map(lo+i*(hi-lo)/n);
          if (!hideBack || (a[2]>=0 && b[2]>=0)) segment(g,a,b,color,width,
            key==="blocked"?[4,3]:[]);
          a=b;
        }
      }
    }
    for (const t of set.contacts) {
      const at=map(t);
      if (!hideBack || at[2]>=0) marker(g,at,"#e1b34a",4,ink);
    }
  }

  function circle(canvas,q,set,trace,active) {
    const {w,h,g}=base(canvas),center=[w/2,h*.46],r=Math.min(w,h)*.34;
    const coord=(beta,radius=r)=>[center[0]+radius*Math.sin(beta),center[1]-radius*Math.cos(beta)];
    segment(g,coord(0),coord(Math.PI),"#cad7db");
    segment(g,coord(Math.PI/2),coord(3*Math.PI/2),"#cad7db");
    drawSectionArcs(g,coord,set,6);
    for (const sample of set.samples) if (sample.feasible!==null) {
      marker(g,coord(sample.beta,r*.79),sample.feasible?arcPaint.intervals:arcPaint.blocked,1.7);
    }
    for (const sample of trace) marker(g,coord(sample.beta,r*.89),purple,2.6);
    if (active!==null) {
      arrow(g,center,coord(active),gold);
      marker(g,coord(active),gold,5);
    }
    const v=coord(Math.PI/2),u=coord(3*Math.PI/2);
    label(g,"90°",[v[0]+8,v[1]+5],muted);
    label(g,"270°",[u[0]-40,u[1]+5],muted);
    label(g,"0° / 360°",[center[0]-31,center[1]-r-13],ink);
    label(g,"180°",[center[0]-16,center[1]+r+21],ink);
    label(g,"λ "+(q.lambda*180/Math.PI).toFixed(1)+"°",[center[0]+10,center[1]+24],muted);
  }

  function intervalStrip(canvas,set,active,trace) {
    const visibleWidth=canvas.clientWidth;
    if (visibleWidth>0 && canvas.width!==visibleWidth) canvas.width=visibleWidth;
    const {w,h,g}=base(canvas);
    const at=(beta,y)=>[30+(w-60)*beta/TAU,y];
    const y=h*.43;
    drawSectionArcs(g,beta=>at(beta,y),set,5);
    for (const sample of set.samples) if (sample.feasible!==null) {
      marker(g,at(sample.beta,y-10),sample.feasible?arcPaint.intervals:arcPaint.blocked,1.8);
    }
    for (const sample of trace) marker(g,at((sample.beta%TAU+TAU)%TAU,y+9),purple,2.1);
    for (let i=0;i<=4;i++) {
      const t=i*TAU/4,[x]=at(t,y);
      segment(g,[x,y+14],[x,y+18],"#829aa3");
      g.font="12px system-ui";
      label(g,i*90+"°",[x-10,h-7],muted);
    }
    if (active!==null) {
      segment(g,at(active,5),at(active,y+5),gold,2);
      marker(g,at(active,5),gold,3.8);
    }
  }

  root.PointingFamiliesDraw={direction,meridian,sphereSamples,sphere,circle,intervalStrip};
})(globalThis);
