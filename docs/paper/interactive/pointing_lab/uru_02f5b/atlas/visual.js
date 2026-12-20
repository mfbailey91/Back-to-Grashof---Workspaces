"use strict";

(() => {
  const M=globalThis.Uru5bAtlasModel;
  const palette=Object.freeze({
    yes:"#138576",free:"#2588a6",ideal:"#6789a6",open:"#c39837",loss:"#b45836",
    no:"#aebfc7",position:"#497e6a",uncomputed:"#dce6eb",conflict:"#88345a"
  });

  function setup(canvas){
    const {width,height}=canvas.getBoundingClientRect();
    const ratio=Math.min(2.5,window.devicePixelRatio||1);
    if(!width||!height)return null;
    const w=Math.round(width),h=Math.round(height);
    const backingWidth=Math.round(w*ratio),backingHeight=Math.round(h*ratio);
    if(canvas.width!==backingWidth||canvas.height!==backingHeight){
      canvas.width=backingWidth;
      canvas.height=backingHeight;
    }
    const c=canvas.getContext("2d");
    c.setTransform(ratio,0,0,ratio,0,0);
    c.clearRect(0,0,w,h);
    c.font="11px system-ui,sans-serif";
    return{c,w,h};
  }

  function color(code,layer){
    if(code==="Y")return palette[{ideal:"ideal",free:"free",finite:"yes",position:"position"}[layer]];
    return palette[({N:"no",L:"loss",O:"open",U:"uncomputed",C:"conflict",X:"conflict",A:"yes",B:"loss",D:"no"})[code]];
  }

  function mark(c,x,y,offgrid=false){
    c.globalAlpha=1;
    c.beginPath();
    if(offgrid){
      c.moveTo(x,y-8);c.lineTo(x+8,y);c.lineTo(x,y+8);c.lineTo(x-8,y);c.closePath();
    }else c.arc(x,y,5.6,0,Math.PI*2);
    c.strokeStyle="#fff";c.lineWidth=4;c.stroke();
    c.strokeStyle="#193a48";c.lineWidth=1.6;c.stroke();
  }

  function extent(values){
    const lo=values[0],hi=values.at(-1);
    if(values.length===1)return [lo-1,hi+1];
    return [lo-(values[1]-lo)*.5,hi+(hi-values.at(-2))*.5];
  }

  function segment(c,a,b,tint,width=1){
    c.beginPath();c.moveTo(...a);c.lineTo(...b);c.strokeStyle=tint;c.lineWidth=width;c.stroke();
  }

  function box(c,w,h,world){
    const points=[];
    for(const x of world.x)for(const y of world.y)for(const z of world.z)points.push([x,y,z]);
    for(let a=0;a<points.length;a++)for(let b=a+1;b<points.length;b++){
      if(points[a].reduce((n,value,i)=>n+(value===points[b][i]?0:1),0)!==1)continue;
      segment(c,w(points[a]).slice(0,2),w(points[b]).slice(0,2),h);
    }
  }

  function cloud(canvas,grid,state,indices,selected){
    const scene=setup(canvas);
    if(!scene)return;
    const {c,w,h}=scene;
    const limits=Object.fromEntries(M.axes.map(a=>[a,extent(grid.axes[a])]));
    const center=M.axes.map(a=>(limits[a][0]+limits[a][1])/2);
    const span=Math.max(...M.axes.map(a=>limits[a][1]-limits[a][0]));
    const scale=Math.min(w-42,h-42)/(span*1.41)*state.zoom/100;
    const ca=Math.cos(state.rotation),sa=Math.sin(state.rotation),cb=Math.cos(state.tilt),sb=Math.sin(state.tilt);
    function project(point){
      const [x,y,z]=point.map((value,i)=>value-center[i]);
      const across=x*ca-y*sa,depth=x*sa+y*ca;
      return [w/2+across*scale,h/2-(z*cb+depth*sb)*scale,depth*cb-z*sb];
    }
    box(c,project,"#d4e0e4",limits);
    c.fillStyle="#4a6876";
    for(let k=0;k<3;k++){
      const start=[0,0,0],end=[0,0,0];
      start[k]=limits[M.axes[k]][0];end[k]=limits[M.axes[k]][1];
      const tip=project(end);
      segment(c,project(start).slice(0,2),tip.slice(0,2),"#8daab4");
      c.fillText("+"+M.axes[k].toUpperCase(),tip[0]+3,tip[1]-4);
    }
    const fixed=M.axes.find(axis=>!state.plane.includes(axis));
    const cut=M.digits(grid,state.index)[fixed];
    const screen=[];
    for(const index of indices){
      const at=M.digits(grid,index);
      if(state.clip&&at[fixed]>cut)continue;
      const [x,y,depth]=project(M.ticks(grid,at));
      if(x<0||x>w||y<0||y>h)continue;
      screen.push([x,y,depth,M.code(grid,index,state.layer)]);
    }
    screen.sort((a,b)=>a[2]-b[2]);
    const side=Math.min(5,Math.max(1.5,scale*span/72));
    for(const [x,y,,code] of screen){
      c.globalAlpha=code==="U"?.55:code==="N"?.42:.64;
      c.fillStyle=color(code,state.layer);
      c.fillRect(x-side/2,y-side/2,side,side);
    }
    c.globalAlpha=1;
    if(selected) {
      const value=project(selected.map(v=>M.number(v)*grid.denominator));
      mark(c,value[0],value[1],state.offgrid);
    }
    c.fillStyle="#4a6876";
    c.fillText("Z up",10,17);
    if(!screen.length){c.textAlign="center";c.fillText("No sampled centers in the visible grades",w/2,h-18);c.textAlign="start";}
  }

  function ticksAt(values,i) {
    const a=values[i];
    if(values.length===1)return[a-1,a+1];
    return [i===0?a-(values[1]-a)*.5:(values[i-1]+a)*.5,
            i===values.length-1?a+(a-values[i-1])*.5:(a+values[i+1])*.5];
  }

  function traceDomain(c,state,grid,active,tx,ty,frame){
    const domain=state.domain;
    if(!domain)return;
    const fixed=M.number(active.coordinate);
    const R=M.number(domain.outer_radius),finger=M.number(domain.finger);
    const yaw=M.number(domain.yaw_degrees)*Math.PI/180;
    const s=Math.sin(yaw),cs=Math.cos(yaw);
    if(![fixed,R,finger,s,cs].every(Number.isFinite)||R<=0||s<=0||cs<=0||Math.abs(fixed)>R)return;
    const horizontalRadius=Math.sqrt(Math.max(0,R*R-fixed*fixed));
    const circle=u=>Math.sqrt(Math.max(0,horizontalRadius*horizontalRadius-u*u));
    let domains=[],extentAt;
    if(state.plane==="xy"||state.plane==="xz"){
      const clearance=(finger+(state.plane==="xy"?0:Math.abs(fixed)*cs))/s;
      if(clearance>horizontalRadius)return;
      domains=[[-horizontalRadius,-clearance],[clearance,horizontalRadius]];
      extentAt=state.plane==="xy"?x=>Math.min(circle(x),(Math.abs(x)*s-finger)/cs):circle;
    }else{
      const allowed=Math.min(horizontalRadius,(Math.abs(fixed)*s-finger)/cs);
      if(allowed<0)return;
      domains=[[-allowed,allowed]];
      extentAt=circle;
    }
    c.save();c.beginPath();c.rect(...frame);c.clip();
    c.setLineDash([5,3]);c.strokeStyle="#184b5a";c.lineWidth=1.5;
    for(const [lo,hi] of domains){
      c.beginPath();
      for(let side=0;side<2;side++)for(let i=0;i<=192;i++){
        const t=i/192,x=side?hi-t*(hi-lo):lo+t*(hi-lo);
        const y=Math.max(0,extentAt(x))*(side?-1:1);
        const coord=[tx(x*grid.denominator),ty(y*grid.denominator)];
        if(!side&&!i)c.moveTo(...coord);else c.lineTo(...coord);
      }
      c.closePath();c.stroke();
    }
    c.restore();
  }

  function section(canvas,grid,state,active,selected){
    const scene=setup(canvas);
    if(!scene)return null;
    const {c,w,h}=scene,[u,v]=state.plane,fixed=active.fixed;
    const hs=grid.axes[u],vs=grid.axes[v],H=extent(hs),V=extent(vs);
    let sx=(w-83)/(H[1]-H[0]),sy=(h-51)/(V[1]-V[0]);
    if(state.aspect==="equal")sx=sy=Math.min(sx,sy);
    const width=(H[1]-H[0])*sx,height=(V[1]-V[0])*sy;
    const left=(w-width)/2+8,top=(h-height)/2-4;
    const tx=x=>left+(x-H[0])*sx;
    const ty=y=>top+(V[1]-y)*sy;
    c.fillStyle="#fff";c.fillRect(left,top,width,height);
    for(const idx of active.rows){
      const a=M.digits(grid,idx),[x0,x1]=ticksAt(hs,a[u]),[y0,y1]=ticksAt(vs,a[v]);
      const code=M.code(grid,idx,state.layer);
      if(!state.enabled.has(code))continue;
      c.fillStyle=color(code,state.layer);
      c.globalAlpha="NU".includes(code)?.55:.86;
      const pad=tx(x1)-tx(x0)>5&&ty(y0)-ty(y1)>5?.55:0;
      c.fillRect(tx(x0),ty(y1),tx(x1)-tx(x0)-pad,ty(y0)-ty(y1)-pad);
    }
    c.globalAlpha=1;
    traceDomain(c,state,grid,active,tx,ty,[left,top,width,height]);
    if(H[0]<=0&&H[1]>=0)segment(c,[tx(0),top],[tx(0),top+height],"#58708166");
    if(V[0]<=0&&V[1]>=0)segment(c,[left,ty(0)],[left+width,ty(0)],"#58708166");
    c.strokeStyle="#7693a6";
    c.strokeRect(left,top,width,height);
    c.fillStyle="#405b6b";c.textAlign="center";
    c.fillText(u.toUpperCase(),left+width/2,top+height+19);
    c.fillText(M.exact(hs[0],grid.denominator),left,top+height+18);
    c.fillText(M.exact(hs.at(-1),grid.denominator),left+width,top+height+18);
    c.textAlign="end";
    c.fillText(M.exact(vs[0],grid.denominator),left-5,top+height);
    c.fillText(M.exact(vs.at(-1),grid.denominator),left-5,top+9);
    c.fillText(v.toUpperCase(),left-6,top+height/2+4);
    c.textAlign="start";
    if(selected){
      const raw=Object.fromEntries(M.axes.map((a,i)=>[a,M.number(selected[i])*grid.denominator]));
      const samePlane=Math.abs(raw[fixed]-grid.axes[fixed][active.i])<1e-8;
      if(samePlane&&raw[u]>=H[0]&&raw[u]<=H[1]&&raw[v]>=V[0]&&raw[v]<=V[1])mark(c,tx(raw[u]),ty(raw[v]),state.offgrid);
    }
    return event=>{
      const bounds=canvas.getBoundingClientRect();
      const x=(event.clientX-bounds.left)*w/bounds.width,y=(event.clientY-bounds.top)*h/bounds.height;
      if(x<left||x>left+width||y<top||y>top+height)return null;
      function nearest(values,at){
        let i=0;
        while(i+1<values.length&&at>(values[i]+values[i+1])*.5)i++;
        return i;
      }
      const a=nearest(hs,H[0]+(x-left)/sx),b=nearest(vs,V[1]-(y-top)/sy);
      return M.indexOf(grid,{[fixed]:active.i,[u]:a,[v]:b});
    };
  }

  function parameters(canvas,cells,profiles,focus,choose){
    const scene=setup(canvas);
    if(!scene)return null;
    const {c,w,h}=scene,left=56,top=18,right=w-19,bottom=h-44;
    const x0=.09,x1=.91,y0=0,y1=.28;
    const sx=x=>left+(x-x0)/(x1-x0)*(right-left);
    const sy=y=>bottom-(y-y0)/(y1-y0)*(bottom-top);
    c.fillStyle="#fff";c.fillRect(left,top,right-left,bottom-top);
    for(const cell of cells){
      const {share,finger,status}=cell;
      if(!Array.isArray(share)||!Array.isArray(finger))continue;
      const xx=share.map(M.number),yy=finger.map(M.number);
      if(![...xx,...yy].every(Number.isFinite))continue;
      const plot=[sx(xx[0]),sy(yy[1]),sx(xx[1])-sx(xx[0]),sy(yy[0])-sy(yy[1])];
      c.fillStyle=({MIXED:palette.open,NONEMPTY:palette.yes,EMPTY:palette.loss,OPEN:palette.uncomputed})[status]??palette.uncomputed;
      c.globalAlpha=focus===cell.id?.45:.16;
      c.fillRect(...plot);
      c.globalAlpha=.9;c.strokeStyle=cell.traced?"#426e81":"#9bb3be";c.setLineDash(cell.traced?[]:[2,2]);c.strokeRect(...plot);c.setLineDash([]);
      for(const cut of cell.raw?.cuts??[]){
        const f=M.number(cut.finger);
        for(const interval of cut.possible??[])segment(c,[sx(M.number(interval[0])),sy(f)],[sx(M.number(interval[1])),sy(f)],palette.open,1);
        for(const interval of cut.included??[])segment(c,[sx(M.number(interval[0])),sy(f)],[sx(M.number(interval[1])),sy(f)],palette.yes,1.4);
      }
    }
    c.globalAlpha=1;
    for(const p of profiles){
      const a=M.number(p.abc[0]),b=M.number(p.abc[1]),x=a/(a+b),y=2*M.number(p.abc[2])/(a+b);
      if(!Number.isFinite(x)||!Number.isFinite(y)||x<x0||x>x1||y<y0||y>y1)continue;
      c.fillStyle=({EMPTY:palette.loss,NONEMPTY:palette.yes,OPEN:palette.open})[p.status]??palette.uncomputed;
      c.beginPath();c.arc(sx(x),sy(y),3.5,0,Math.PI*2);c.fill();
      if(focus===p.id)mark(c,sx(x),sy(y));
    }
    c.strokeStyle="#7394a3";c.strokeRect(left,top,right-left,bottom-top);
    c.fillStyle="#405b6b";c.textAlign="center";
    for(const x of [.1,.2,.3,.4,.5,.6,.7,.8,.9])c.fillText(String(x),sx(x),bottom+13);
    for(const y of [.05,.10,.15,.20,.25])c.fillText(y.toFixed(2),left-20,sy(y)+4);
    c.fillText("Ordered share a/(a+b)",(left+right)/2,h-12);
    c.save();c.translate(15,(top+bottom)/2);c.rotate(-Math.PI/2);c.fillText("Scaled finger 2c/(a+b)",0,0);c.restore();
    c.textAlign="start";
    return event=>{
      const r=canvas.getBoundingClientRect();
      const x=(event.clientX-r.left)*w/r.width,y=(event.clientY-r.top)*h/r.height;
      const found=profiles.find(p=>{
        const a=M.number(p.abc[0]),b=M.number(p.abc[1]);
        return Math.hypot(sx(a/(a+b))-x,sy(2*M.number(p.abc[2])/(a+b))-y)<8;
      });
      if(found)return choose(found);
      const zone=cells.find(cell=>cell.share&&cell.finger&&x>=sx(M.number(cell.share[0]))&&
        x<=sx(M.number(cell.share[1]))&&y>=sy(M.number(cell.finger[1]))&&y<=sy(M.number(cell.finger[0])));
      if(zone)choose(zone);
    };
  }
  function inset(canvas,cut){
    const scene=setup(canvas);
    if(!scene)return;
    const {c,w,h}=scene, possible=cut.possible.flat().map(M.number);
    const start=Math.min(...possible),end=Math.max(...possible);
    const extra=Math.max(.002,(end-start)*1.1);
    const low=start-extra,high=end+extra, left=20,right=w-20;
    const scale=x=>left+(x-low)/(high-low)*(right-left);
    const center=h/2-3;
    segment(c,[left,center],[right,center],palette.loss,5);
    for(const [a,b] of cut.possible)segment(c,[scale(M.number(a)),center],[scale(M.number(b)),center],palette.open,11);
    for(const [a,b] of cut.included)segment(c,[scale(M.number(a)),center],[scale(M.number(b)),center],palette.yes,8);
    c.fillStyle="#405b6b";c.textAlign="center";
    for(const x of [start,end]){
      segment(c,[scale(x),center-10],[scale(x),center+12],"#436370");
      c.fillText(x.toFixed(8),scale(x),center+26);
    }
    c.fillText("c = "+M.number(cut.finger)+" · ordered share",w/2,16);
  }

  globalThis.Uru5bAtlasVisual=Object.freeze({palette,color,cloud,section,parameters,inset});
})();
