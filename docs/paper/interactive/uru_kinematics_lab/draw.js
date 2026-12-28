"use strict";
globalThis.Uru5cDraw = (() => {
  const M = globalThis.Uru5cModel;
  const colors = { reach: "#4f789b", full: "#138576", loss: "#a85133", open: "#b57c20", rOpen: "#79608a", rUnknown: "#8095a3" };
  const signs = { "-1": "#577ca7", "1": "#138576", OPEN: "#ad741f", EXTERIOR: "#e3ebee" };
  const pretty = value => Number(value.toPrecision(5)).toString();
  function context(canvas) {
    const rect = canvas.getBoundingClientRect(), scale = Math.min(2, devicePixelRatio || 1);
    const width = Math.max(1, Math.floor(rect.width)), height = Math.max(1, Math.floor(rect.height));
    canvas.width = width * scale;
    canvas.height = height * scale;
    const g = canvas.getContext("2d");
    g.scale(scale, scale);
    return [g, width, height];
  }
  function basis(state) {
    if (state.plane !== "3D") {
      const [u, v] = M.planes[state.plane];
      return [u, v].map(i => [0, 1, 2].map(j => +(i === j)));
    }
    const [y, t] = [state.yaw, state.tilt], cos = Math.cos, sin = Math.sin;
    return [[cos(y), sin(y), 0], [-sin(y)*sin(t), cos(y)*sin(t), cos(t)]];
  }
  const dot = (u, p) => u[0]*p[0] + u[1]*p[1] + u[2]*p[2];
  function iterable(grid, section, callback) {
    const [xs, ys, zs] = M.axes.map(name => grid.axes[name]);
    const range = [xs, ys, zs].map((a, k) => section?.axis === k ? [section.i, section.i+1] : [0, a.length]);
    const [[ix, endX], [iy, endY], [iz, endZ]] = range, d = grid.denominator;
    for (let k = iz; k < endZ; k++) {
      const z = zs[k]/d;
      for (let j = iy; j < endY; j++) {
        const y = ys[j]/d;
        for (let i = ix; i < endX; i++) callback((k*ys.length+j)*xs.length+i, xs[i]/d, y, z);
      }
    }
  }
  function fit(grids, state) {
    const [u, v] = basis(state), extents = [Infinity, -Infinity, Infinity, -Infinity];
    const add = p => {
      const [x,y] = [dot(u,p), dot(v,p)];
      extents[0] = Math.min(extents[0], x);
      extents[1] = Math.max(extents[1], x);
      extents[2] = Math.min(extents[2], y);
      extents[3] = Math.max(extents[3], y);
    };
    for (const grid of grids.filter(Boolean)) {
      const section = M.slice(grid,state.plane,state.cut);
      if (state.fit === "grid") {
        const ends = M.axes.map((name,i) => section?.axis === i ? [M.number(section.offset)] :
          [grid.axes[name][0]/grid.denominator, grid.axes[name].at(-1)/grid.denominator]);
        for (const a of ends[0]) for (const b of ends[1]) for (const c of ends[2]) add([a,b,c]);
      } else {
        const field = state.fit === "full" ? grid.fields[state.stage] : grid.fields.position_effective;
        iterable(grid,section,(i,x,y,z) => {if (field[i] === "Y") add([x,y,z]);});
      }
    }
    return Number.isFinite(extents[0]) ? extents : [-1.2,1.2,-1.2,1.2];
  }
  function measure(g, w, h, x0, y0, scale) {
    let step = 10**Math.floor(Math.log10(90/scale));
    if (step*scale < 30) step *= 5;
    else if (step*scale < 58) step *= 2;
    g.beginPath();
    for (let a = x0%(step*scale); a<w; a+=step*scale) { g.moveTo(a,0); g.lineTo(a,h); }
    for (let a = y0%(step*scale); a<h; a+=step*scale) { g.moveTo(0,a); g.lineTo(w,a); }
    g.lineWidth = .8;
    g.strokeStyle = "#dce8e9";
    g.stroke();
    g.beginPath();
    g.moveTo(14,h-17);
    g.lineTo(14+step*scale,h-17);
    g.lineWidth = 2;
    g.strokeStyle = "#173946";
    g.stroke();
    g.font = "11px sans-serif";
    g.fillStyle = "#173946";
    g.fillText(pretty(step)+" model units",14,h-23);
  }
  function key(fields, i, stage) {
    const r = fields.position_effective[i], f = fields[stage][i];
    return [r === "Y" ? "reach" : r === "O" ? "rOpen" : r === "U" ? "rUnknown" : null,
      f === "Y" ? "full" : r === "Y" && f === "N" ? "loss" : f === "O" ? "open" : null];
  }
  function workspace(canvas, grid, state, selected, extents) {
    const [g,w,h] = context(canvas);
    if (!grid) {
      g.fillStyle = "#526d78";
      g.fillText("No registered geometry for this view.",14,34);
      return { pixels:[], counts:{} };
    }
    const [u,v] = basis(state), [xmin,xmax,ymin,ymax] = extents, zoom = state.zoom * .01;
    const span = Math.max(xmax-xmin,ymax-ymin,1e-9);
    const scale = .81*zoom*Math.min(w/Math.max(span/15,xmax-xmin),h/Math.max(span/15,ymax-ymin));
    const x0 = w/2-scale*(xmax+xmin)/2, y0 = h/2+scale*(ymax+ymin)/2;
    measure(g,w,h,x0,y0,scale);
    const section = M.slice(grid,state.plane,state.cut), counts = {}, pixels = [];
    const reachSize = section ? 2.3 : 1.8;
    const psize = section ? 4 : 3.1;
    const drawn = { reach:[], full:[], loss:[], open:[], rOpen:[], rUnknown:[] };
    if (!section || section.offset === state.cut) iterable(grid,section,(i,x,y,z) => {
      const labels = key(grid.fields,i,state.stage), p=[x,y,z], px=x0+scale*dot(u,p), py=y0-scale*dot(v,p);
      for (const label of labels) if (label) {
        counts[label]=(counts[label]??0)+1;
        if (state.layers[label] && px >= 0 && px <= w && py >= 0 && py <= h) drawn[label].push(px,py);
      }
      if (labels.some(label => label && state.layers[label]) && px>=0 && py>=0 && px<=w && py<=h) pixels.push([px,py,i]);
    });
    for (const [label,path] of Object.entries(drawn)) {
      if (!path.length) continue;
      g.globalAlpha = label === "reach" ? state.opacity*.01 : 1;
      g.fillStyle = colors[label];
      const edge = label === "reach" ? reachSize : psize;
      for (let i=0;i<path.length;i+=2) {
        const [x,y] = [path[i],path[i+1]];
        if (label === "rOpen" || label === "rUnknown") {
          g.strokeStyle = colors[label];
          g.lineWidth = .8;
          g.strokeRect(x-edge/2,y-edge/2,edge,edge);
        } else if (label === "open") {
          g.beginPath();
          g.arc(x,y,edge*.46,0,2*Math.PI);
          g.fill();
        } else g.fillRect(x-edge/2,y-edge/2,edge,edge);
      }
    }
    g.globalAlpha = 1;
    if (!section || state.cut === selected[section.axis]) {
      const p=selected.map(M.number), x=x0+scale*dot(u,p), y=y0-scale*dot(v,p);
      g.strokeStyle="#fff"; g.lineWidth=4;
      g.beginPath();g.arc(x,y,7,0,2*Math.PI);g.stroke();
      g.strokeStyle="#173946";g.lineWidth=1.6;g.stroke();
    }
    if (section) {
      g.fillStyle="#173946";
      g.fillText(M.axes[M.planes[state.plane][0]].toUpperCase(),w-18,Math.min(h-10,Math.max(15,y0-5)));
      g.fillText(M.axes[M.planes[state.plane][1]].toUpperCase(),Math.max(7,Math.min(w-15,x0+5)),15);
    }
    if (section && section.offset !== state.cut) g.fillText("Cut absent from this registration.",15,21);
    return {pixels,counts,section};
  }
  function pick(points, x, y, distance=14) {
    let found=null, best=distance;
    for (const [px,py,i] of points) {
      const n=Math.hypot(px-x,py-y);
      if (n<=best) {found=i;best=n;}
    }
    return found;
  }
  function bounds(address) {
    if (Array.isArray(address)) address = address.join("");
    if (typeof address !== "string" || !/^[0-3]*$/.test(address)) return null;
    let lo=-1, bottom=-1, span=2;
    for (const digit of address) {
      span*=.5;
      if (+digit&1) lo+=span;
      if (+digit&2) bottom+=span;
    }
    return [lo,bottom,span];
  }
  function disk(canvas, leaves, ray, visibility) {
    const [g,w,h]=context(canvas), rad=.43*Math.min(w,h), x=w/2,y=h/2;
    g.beginPath();g.arc(x,y,rad,0,2*Math.PI);g.fillStyle="#eff5f5";g.fill();
    g.save();g.clip();
    for (const leaf of leaves) {
      const sign=String(leaf.sign??leaf.elbow??leaf.branch??"OPEN");
      if (!visibility[sign] || !signs[sign]) continue;
      const box = leaf.box ?? bounds(leaf.path??leaf.address);
      if (!box) continue;
      const [a,b,length]=box;
      const [left,top]=[x+a*rad,y-(b+length)*rad];
      g.globalAlpha=.24;g.fillStyle=signs[sign];g.fillRect(left,top,length*rad,length*rad);
      g.globalAlpha=.7;g.strokeStyle=signs[sign];g.lineWidth=.65;g.strokeRect(left,top,length*rad,length*rad);
      if (leaf.predicate && Math.abs(+sign)===1 && length*rad>12 && (visibility.shoulder||visibility.wrist)) {
        const code=leaf.predicate.charCodeAt(0)-"a".charCodeAt(0);
        const name=(visibility.shoulder?(code%6<3?"S-fwd":"S-sin"):"")+
          (visibility.shoulder&&visibility.wrist?" / ":"")+
          (visibility.wrist?["W-fwd","W-pitch","W-yaw"][code%3]:"");
        g.fillStyle="#173946";g.font="9px sans-serif";g.globalAlpha=1;g.fillText(name,left+3,top+10,length*rad-5);
      }
    }
    g.restore();
    g.lineWidth=1;g.strokeStyle="#799099";g.stroke();
    g.beginPath();g.moveTo(x-rad,y);g.lineTo(x+rad,y);g.moveTo(x,y-rad);g.lineTo(x,y+rad);g.stroke();
    g.fillStyle="#173946";g.font="13px sans-serif";g.fillText("A",x+rad+6,y+4);g.fillText("B",x+5,y-rad-5);
    if (ray) {
      g.strokeStyle="#a85133";g.lineWidth=2;
      g.beginPath();g.arc(x+ray[0]*rad,y-ray[1]*rad,6,0,2*Math.PI);g.stroke();
    }
    return [x,y,rad];
  }
  function sections(canvas, grids, state, point, decisions) {
    const [g,w,h]=context(canvas), xoff=w/2, rad=1.23, size=.76*Math.min(h,w/2);
    const scale=size/(2*rad);
    const pins=[];
    grids.forEach((grid,k) => {
      if (!grid) return;
      const x=(k+.5)*xoff, y=h*.56;
      const section=M.slice(grid,"XZ","0");
      g.strokeStyle="#dce8e9";g.lineWidth=1;
      g.beginPath();g.moveTo(k*xoff+6,y);g.lineTo((k+1)*xoff-6,y);g.moveTo(x,35);g.lineTo(x,h-12);g.stroke();
      const statuses={P047:decisions.P047?.status,P155:decisions.P155_positive?.grade??decisions.P155_positive?.status};
      if(statuses[grid.profile]==="VERIFIED") {
        const finger=M.number(grid.abc[2]), angle=grid.stops[0][1]*Math.PI/180;
        const a=M.number(grid.abc[0]),b=M.number(grid.abc[1]),e=grid.stops[2].at(-1)[0]*Math.PI/180;
        const h0=finger/Math.sin(angle), radius=Math.sqrt(a*a+b*b+2*a*b*Math.cos(e))-finger;
        const beta=Math.acos(h0/radius);
        g.strokeStyle="#176c75";g.setLineDash([4,3]);
        for(const side of grid.profile==="P047"?[-1,1]:[1]){
          const theta=side===1?0:Math.PI;
          g.beginPath();g.arc(x,y,radius*scale,theta-beta,theta+beta);g.closePath();g.stroke();
        }
        g.setLineDash([]);
      }
      const pixels=[];
      iterable(grid,section,(i,a,b,c) => {
        if (grid.fields.free[i]!=="Y") return;
        g.fillStyle={Y:colors.full,N:colors.loss,O:colors.open}[grid.fields[state.stage][i]];
        g.fillRect(x+a*scale-1.8,y-c*scale-1.8,3.6,3.6);pixels.push([x+a*scale,y-c*scale,i]);
      });
      g.fillStyle="#173946";g.font="14px sans-serif";g.fillText(grid.profile+" · XZ at y = 0", k*xoff+11,20);
      if (grid.profile==="P155") for (const c of [-.04,.04]) {
        g.beginPath();g.arc(x-.89*scale,y-c*scale,5,0,2*Math.PI);g.strokeStyle=colors.loss;g.stroke();
      }
      if (point[1]==="0") {
        g.beginPath();g.arc(x+M.number(point[0])*scale,y-M.number(point[2])*scale,7,0,2*Math.PI);g.strokeStyle="#173946";g.stroke();
      }
      pins.push({ grid, pixels });
    });
    return pins;
  }
  function pose(canvas, abc, readback) {
    const q=readback?.q_model_rad??readback?.q_model??readback?.source??readback?.q??readback?.configuration;
    if (!Array.isArray(q) || q.length!==5 || q.some(v=>!Number.isFinite(+v))) {canvas.hidden=true;return false;}
    canvas.hidden=false;
    const [g,w,h]=context(canvas), [a,b,c]=abc.map(M.number), [t,u,v,r,j]=q.map(Number);
    const q23=u+v, cos=Math.cos,sin=Math.sin;
    const turn=(x,y,z)=>[cos(t)*x-sin(t)*y,sin(t)*x+cos(t)*y,z];
    const elbow=[a*cos(u),0,-a*sin(u)];
    const wrist=[elbow[0]+b*cos(q23),0,elbow[2]-b*sin(q23)];
    const d=[cos(q23)*cos(r)*cos(j)-sin(q23)*sin(j),sin(r)*cos(j),-sin(q23)*cos(r)*cos(j)-cos(q23)*sin(j)];
    const nodes=[[0,0,0],turn(...elbow),turn(...wrist),turn(...wrist.map((n,i)=>n+c*d[i]))];
    const scale=.42*Math.min(w,h)/(a+b+c);
    const coords=nodes.map(([x,y,z])=>[w/2+scale*(x+.3*y),h/2-scale*(z-.2*y)]);
    for (let i=1;i<coords.length;i++) {
      g.beginPath();g.moveTo(...coords[i-1]);g.lineTo(...coords[i]);
      g.lineWidth=3;g.strokeStyle=i===3?colors.full:"#31586b";g.stroke();
    }
    for (const [x,y] of coords) {
      g.beginPath();g.arc(x,y,4,0,2*Math.PI);g.fillStyle="#f4f8f8";g.fill();g.lineWidth=1;g.stroke();
    }
    return true;
  }
  function captioned(canvas, title, rows) {
    const output=document.createElement("canvas");
    output.width=canvas.width;
    const head=110;
    output.height=canvas.height+head;
    const g=output.getContext("2d");
    g.fillStyle="#fff";g.fillRect(0,0,output.width,output.height);g.drawImage(canvas,0,head);
    g.fillStyle="#173946";g.font="bold 20px sans-serif";g.fillText(title,14,25);
    g.font="12px monospace";rows.forEach((line,i)=>g.fillText(line,14,47+i*15));
    return output;
  }
  return { colors, fit, workspace, pick, disk, bounds, sections, pose, captioned, iterable };
})();
