/* Canvas views for the opt-in family panels. All plots share world +z as up. */
(function (root) {
  "use strict";
  const S = root.PointingFamiliesSource;
  const colors = {FULL:"#177b76",PARTIAL:"#9a582b",NONE:"#eaf0f3",UNKNOWN:"#81769c"};
  const fills = {FULL:"#cae8e0",PARTIAL:"#f1dbbc",NONE:"#f5f8fa",UNKNOWN:"#e4dfee"};
  const pale = {FULL:"rgba(24,135,120,.23)",PARTIAL:"rgba(196,126,61,.18)",
    UNKNOWN:"rgba(128,112,168,.16)"};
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

  function worldAxes(g,project,length) {
    for (const [i,name] of ["x","y","z"].entries()) {
      const axis=[0,0,0]; axis[i]=length;
      const a=project([0,0,0]),b=project(axis);
      segment(g,a,b,"#9db3bb",1.2);
      label(g,name,[b[0]+5,b[1]+5],muted);
    }
  }

  function arrow(g,a,b,color,dash=[]) {
    segment(g,a,b,color,2.5,dash);
    const v=Math.atan2(b[1]-a[1],b[0]-a[0]);
    for (const side of [-1,1]) segment(g,b,
      [b[0]-8*Math.cos(v+side*.48),b[1]-8*Math.sin(v+side*.48)],color,2.5);
  }

  function arm(canvas,query,camera,layers,pose,comparison=null,virtual=null) {
    const {w,h,g}=base(canvas);
    const armLength=query.lengths.reduce((a,b) => a+b,0);
    const [a,b,c]=query.lengths,rho=S.norm(query.p);
    const occupiedRadius=Math.max(a,rho,Math.min(a+b,rho+c),.55*armLength);
    const extent=layers?.length ? Math.max(armLength,rho) : occupiedRadius;
    const {point:proj}=projection(camera,[w*.46,h*.53],Math.min(w,h)*.43/extent);
    if (layers?.length) mesh(g,proj,layers,camera);
    worldAxes(g,proj,.34*armLength);
    const origin=proj([0,0,0]),target=proj(query.p);
    segment(g,origin,target,gold,2,[7,6]);
    label(g,"O",[origin[0]-20,origin[1]-12]);
    const endpoint=S.add(query.p,S.scale(query.d,.17*armLength));
    arrow(g,target,proj(endpoint),pose?.kind === "requested" ? "#177b76" : "#9a442e",
      pose?.kind === "requested" ? [] : [5,4]);
    if (comparison) {
      const line=comparison.centers.map(proj);
      for (let i=0;i<3;i++) segment(g,line[i],line[i+1],"rgba(78,147,154,.36)",9,[6,4]);
    }
    if (pose) {
      const points=pose.centers.map(proj);
      const paints=["#416980","#ba8a45","#177b76"];
      for (let i=0;i<3;i++) {
        segment(g,points[i],points[i+1],"#203745",13);
        segment(g,points[i],points[i+1],paints[i],8);
        const mid=[(points[i][0]+points[i+1][0])/2,(points[i][1]+points[i+1][1])/2];
        g.font="13px system-ui";
        label(g,["a","b","c"][i],[mid[0]+6,mid[1]-8]);
      }
      points.slice(0,3).forEach(p => marker(g,p,"#d8e2e7",6,ink));
      // Spread axis labels at compound joints while keeping their lines at the true axis points.
      const offsets=[[14,-15],[16,16],[-35,-20],[-32,21],[15,-42],[-36,42],[7,49]];
      const occupied=[[origin[0]-20,origin[1]-12],[target[0]+12,target[1]+20],
        [target[0]+11,target[1]-9]];
      for (const [i,axis] of pose.axes.entries()) {
        const pin=pose.axisPoints[i],tip=proj(S.add(pin,S.scale(axis,.09*armLength)));
        const start=proj(S.sub(pin,S.scale(axis,.04*armLength)));
        segment(g,start,tip,purple,2);
        const order=[offsets[i],...offsets.filter((_,j)=>j!==i)];
        const labels=order.map(o=>[limit(tip[0]+o[0],7,w-26),limit(tip[1]+o[1],16,h-9)]);
        const t=labels.find(p=>occupied.every(o=>Math.abs(p[0]-o[0])>23 || Math.abs(p[1]-o[1])>16))
          || labels[0];
        segment(g,tip,[t[0]-2,t[1]-3],"#aa99c2");
        label(g,"J"+(i+1),t,purple);
        occupied.push(t);
      }
      if (pose.kind !== "requested") {
        arrow(g,target,proj(S.add(pose.position,S.scale(pose.direction,.16*armLength))),"#177b76");
      }
    }
    if (virtual) {
      const bend=[-Math.sin(virtual.lambda),Math.cos(virtual.lambda),0];
      const axes=virtual.kind==="S" ? [[0,0,1],bend,virtual.d] : [bend,virtual.d];
      for (const axis of axes) {
        const end=proj(S.add(query.p,S.scale(axis,.12*armLength)));
        segment(g,target,end,purple,3);
      }
      label(g,virtual.kind==="S" ? "Sᵥ" : "Uᵥ",[target[0]+11,target[1]-9],purple);
    }
    marker(g,target,gold,6);
    label(g,"P",[target[0]+12,target[1]+20],gold);
    if (!pose) label(g,"No verified pose shown",[16,h-16],muted);
    if (pose?.kind === "leaf") label(g,"Saved child sample",[16,h-16],purple);
  }

  function displayGrid(query,oracle,useCache) {
    const {lengths,family}=query, max=lengths.reduce((a,b) => a+b,0);
    const scoped=useCache && root.PointingFamiliesCMap;
    if (family === "C" && scoped && lengths.every((x,i) => x===scoped.lengths[i])) {
      const codes={F:"FULL",P:"PARTIAL",W:"PARTIAL",N:"NONE",U:"UNKNOWN"};
      const width=scoped.columns*2,height=scoped.rows.length*2,step=scoped.step/2;
      const states=Array.from({length:height},(_,j) => Array.from({length:width},(_,i) =>
        codes[scoped.rows[j >> 1][i >> 1]]));
      for (const [j,i,labels] of scoped.refinements) for (let k=0;k<4;k++) {
        states[2*j+(k >> 1)][2*i+(k%2)]=codes[labels[k]];
      }
      return {width,height,dr:step,dz:step,z0:scoped.z0,edge:width*step,states,certified:true};
    }
    const width=34,height=68,edge=1.05*max,step=edge/width,z0=-edge;
    const states=Array.from({length:height},(_,j) => Array.from({length:width},(_,i) =>
      oracle.classify(lengths,[(i+.5)*step,0,z0+(j+.5)*step]).kind));
    return {width,height,dr:step,dz:step,z0,edge,states,certified:false};
  }

  function section(canvas,query,grid,normalized) {
    const {w,h,g}=base(canvas),{lengths,p}=query;
    const scale=lengths.reduce((a,b) => a+b,0);
    const transform=(r,z) => {
      const size=scale+Math.hypot(r,z);
      return normalized ? [r/size,z/size] : [r,z];
    };
    const bound=normalized ? transform(grid.edge,0)[0] : grid.edge;
    const factor=Math.min((w-90)/(normalized ? bound : 2*bound),(h-78)/(2*bound));
    const origin=normalized ? [(w-factor*bound)/2,h/2] : [w/2,h/2];
    const coord=(r,z) => {
      const [x,y]=transform(r,z);
      return [origin[0]+factor*x,origin[1]-factor*y];
    };
    for (let j=0;j<grid.height;j++) for (let i=0;i<grid.width;i++) {
      const state=grid.states[j][i],r=i*grid.dr,z=grid.z0+j*grid.dz;
      if (!state || state==="NONE") continue;
      const signs=normalized ? [1] : [-1,1];
      for (const sign of signs) polygon(g,[
        coord(sign*r,z),coord(sign*(r+grid.dr),z),
        coord(sign*(r+grid.dr),z+grid.dz),coord(sign*r,z+grid.dz)
      ],fills[state]);
    }
    const start=coord(normalized?0:-grid.edge,0),end=coord(grid.edge,0);
    segment(g,start,end,"#8fa5ad");
    segment(g,coord(0,-grid.edge),coord(0,grid.edge),"#8fa5ad");
    if (!normalized) {
      for (const amount of [-.5,.5]) {
        label(g,(grid.edge*amount).toFixed(2),[origin[0]+factor*grid.edge*amount-12,origin[1]+20],muted);
        label(g,(grid.edge*amount).toFixed(2),[origin[0]+4,origin[1]-factor*grid.edge*amount+4],muted);
      }
    }
    label(g,normalized?"r / s":"horizontal @ target azimuth",[Math.max(12,end[0]-174),h-13],muted);
    label(g,normalized?"z / s":"z",[origin[0]+9,19],muted);
    const r=Math.hypot(p[0],p[1]),z=p[2];
    if (normalized) {
      const theta=Math.atan2(z,r);
      const far=grid.edge/Math.max(Math.abs(Math.cos(theta)),Math.abs(Math.sin(theta)));
      segment(g,origin,coord(far*Math.cos(theta),far*Math.sin(theta)),gold,2,[5,4]);
    }
    const at=coord(r,z);
    if (r<=grid.edge && Math.abs(z)<=grid.edge) {
      marker(g,at,gold,6);
      label(g,"P",[limit(at[0]+8,8,w-22),limit(at[1]-9,18,h-18)],gold);
    } else label(g,"Target beyond plotted section",[12,h-35],gold);
  }

  function radial(canvas,query,intervals) {
    const {w,h,g}=base(canvas), p=query.p, len=query.lengths.reduce((a,b) => a+b,0);
    const rho=S.norm(p), at=r=>r/(len+r), k=w-90;
    const X=r=>45+k*at(r)/Math.max(.5,at(rho));
    const y=h*.47;
    segment(g,[45,y],[w-45,y],"#98aeb6",1.5);
    for (const [category,spans] of Object.entries(intervals)) {
      const a=category==="full";
      const Y=y+(a?25:-25);
      const color=a?colors.FULL:"#647b87";
      for (const [lo,hi] of spans) {
        segment(g,[X(lo),Y],[X(hi),Y],color,10);
        marker(g,[X(lo),Y],color,4);
        marker(g,[X(hi),Y],color,4);
      }
      label(g,a?"Full pointing":"Position reachable",[45,Y-14],color);
    }
    segment(g,[X(rho),y-42],[X(rho),y+43],gold,1.5,[4,3]);
    marker(g,[X(rho),y],gold,5);
    label(g,"ρ / (a + b + c + ρ)",[45,y+75],muted);
    label(g,"P",[Math.min(w-18,X(rho)+7),y+45],gold);
  }

  function facesFromGrid(grid,lengths,family) {
    const faces=[],sides=36;
    const state=(i,j) => grid.states[j]?.[i];
    const outer=lengths.reduce((a,b)=>a+b,0),inner=Math.max(0,2*Math.max(...lengths)-outer);
    const reached=(i,j) => {
      if (i<0 || j<0 || i>=grid.width || j>=grid.height) return false;
      if (family!=="C") return ["FULL","PARTIAL"].includes(state(i,j));
      const rho=Math.hypot((i+.5)*grid.dr,(j+.5)*grid.dz+grid.z0);
      return rho>=inner && rho<=outer;
    };
    const pt=(r,z,index) => {
      const angle=index*TAU/sides;
      return [r*Math.cos(angle),r*Math.sin(angle),z];
    };
    for (const layer of ["reach","full","unknown"]) {
      const inLayer=(i,j) => layer==="reach" ? reached(i,j) :
        state(i,j)===(layer==="full" ? "FULL" : "UNKNOWN");
      for (let j=0;j<grid.height;j++) for (let i=0;i<grid.width;i++) {
        if (!inLayer(i,j)) continue;
        const r=i*grid.dr,z=grid.z0+j*grid.dz,rb=r+grid.dr,zb=z+grid.dz;
        const edges=[];
        if (i && !inLayer(i-1,j)) edges.push([r,z,r,zb]);
        if (!inLayer(i+1,j)) edges.push([rb,z,rb,zb]);
        if (!inLayer(i,j-1)) edges.push([r,z,rb,z]);
        if (!inLayer(i,j+1)) edges.push([r,zb,rb,zb]);
        for (const [a,b,c,d] of edges) for (let k=0;k<sides;k+=2) {
          faces.push({layer,points:[pt(a,b,k),pt(a,b,k+2),pt(c,d,k+2),pt(c,d,k)]});
        }
      }
    }
    return faces;
  }

  function mesh(g,proj,faces,camera) {
    const clip=(camera.yaw-.55);
    const drawn=[];
    for (const face of faces) {
      const center=face.points.reduce((v,p) => S.add(v,S.scale(p,.25)),[0,0,0]);
      const bearing=Math.atan2(center[1],center[0])-clip;
      if (Math.cos(bearing)>.83) continue; // display cutaway toward the camera
      const points=face.points.map(proj);
      drawn.push([points,points.reduce((v,p) => v+p[2],0),face.layer]);
    }
    drawn.sort((a,b) => a[1]-b[1]);
    for (const [points,,layer] of drawn) polygon(g,points,
      layer==="reach" ? "rgba(96,129,146,.11)" : pale[layer==="full"?"FULL":"UNKNOWN"]);
  }

  function workspace3d(canvas,query,grid,faces,camera) {
    const {w,h,g}=base(canvas);
    const {point:proj}=projection(camera,[w*.5,h*.5],.42*Math.min(w,h)/grid.edge);
    mesh(g,proj,faces,camera);
    worldAxes(g,proj,.55*grid.edge);
    const at=proj(query.p);
    if (Math.hypot(query.p[0],query.p[1])<=grid.edge && Math.abs(query.p[2])<=grid.edge) {
      marker(g,at,gold,7); label(g,"P",[at[0]+11,at[1]+7],gold);
    } else label(g,"Target beyond display extent",[14,h-15],gold);
  }

  const direction=(longitude,latitude) => [
    Math.cos(latitude)*Math.cos(longitude),Math.cos(latitude)*Math.sin(longitude),Math.sin(latitude)
  ];
  const meridian=(lambda,beta) => [
    Math.cos(lambda)*Math.sin(beta),Math.sin(lambda)*Math.sin(beta),Math.cos(beta)
  ];

  function sphereSamples(query,oracle) {
    const faces=[],cols=36,rows=18;
    for (let j=0;j<rows;j++) for (let i=0;i<cols;i++) {
      const lon=i*TAU/cols,lat=j*Math.PI/rows-Math.PI/2;
      const dl=TAU/cols,dt=Math.PI/rows,normal=direction(lon+dl/2,lat+dt/2);
      const value=oracle.direction(query.lengths,query.p,normal).feasible;
      faces.push({
        normal,value,points:[direction(lon,lat),direction(lon+dl,lat),
          direction(lon+dl,lat+dt),direction(lon,lat+dt)]
      });
    }
    return faces;
  }

  function sphere(canvas,camera,faces,q,kind,exact,sampled,traceDirections,shown,missing) {
    const {w,h,g}=base(canvas);
    const {point:proj,depth}=projection(camera,[w*.50,h*.49],.40*Math.min(w,h));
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

  function circle(canvas,q,values,traceSamples,selected) {
    const {w,h,g}=base(canvas);
    const center=[w/2,h*.46],radius=Math.min(w,h)*.34;
    const coord=beta=>[center[0]+radius*Math.sin(beta),center[1]-radius*Math.cos(beta)];
    const divisions=values.length;
    for (const [i,v] of values.entries()) {
      segment(g,coord(i*TAU/divisions),coord((i+1)*TAU/divisions),
        v===true?colors.FULL:v===false?"#c7d5db":colors.UNKNOWN,7);
    }
    for (const s of traceSamples) {
      const p=coord(s.beta);
      const inner=[center[0]+.88*(p[0]-center[0]),center[1]+.88*(p[1]-center[1])];
      marker(g,inner,purple,2.8,"rgba(255,255,255,.8)");
    }
    if (selected) marker(g,coord(selected.beta),purple,7);
    label(g,"β = 0",[center[0]-18,center[1]-radius-13],ink);
    label(g,"π",[center[0]-4,center[1]+radius+20],ink);
    label(g,"λ = "+Math.round(q.lambda*180/Math.PI)+"°",[center[0]-28,center[1]+4],muted);
  }

  root.PointingFamiliesDraw={arm,colors,displayGrid,section,radial,facesFromGrid,workspace3d,
    direction,meridian,sphereSamples,sphere,circle};
})(globalThis);
