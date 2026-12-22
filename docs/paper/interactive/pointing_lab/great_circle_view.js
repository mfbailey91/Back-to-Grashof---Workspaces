/* The three views share one analytical interval result. Angular samples only draw curves. */
"use strict";

const arcColors = { feasible: "#006e68", blocked: "#b15b35", unknown: "#ad9a45",
  contact: "#9a731f", request: "#202b61" };

function sampledPath(ctx, low, high, project, color, width, dash = []) {
  const steps = Math.max(2, Math.ceil(96 * (high - low) / TWO));
  ctx.save();
  ctx.strokeStyle = color;
  ctx.lineWidth = width;
  ctx.setLineDash(dash);
  ctx.beginPath();
  for (let i = 0; i <= steps; i++) {
    const pos = project(low + (high - low) * i / steps);
    if (i === 0) ctx.moveTo(...pos);
    else ctx.lineTo(...pos);
  }
  ctx.stroke();
  ctx.restore();
}

function drawSelectedArcs(g, project, set) {
  sampledPath(g, 0, TWO, project, set.checked?"#bdcbd0":arcColors.blocked, 2, [5, 4]);
  for(const [lo,hi] of set.excluded??[])sampledPath(g,lo,hi,project,arcColors.blocked,4);
  for(const [lo,hi] of set.open??[])sampledPath(g,lo,hi,project,arcColors.unknown,2,[5,4]);
  const selectedColor=set.status==="unknown"&&!set.checked?arcColors.unknown:arcColors.feasible;
  for (const [low, high] of set.intervals) {
    sampledPath(g, low, high, project, selectedColor, 4);
  }
  // Contacts are analytical boundary markers; sampledPath only draws between
  // the already-classified endpoints and never decides feasibility.
  for (const contact of set.contacts) {
    circle(g, project(contact), 3.4, "#fff");
    circle(g, project(contact), 3.4, arcColors.contact, false);
  }
  for (const blocked of set.blockedContacts??[])circle(g,project(blocked),4.2,arcColors.blocked);
  for (const singleton of set.singletons) circle(g, project(singleton), 4.2, arcColors.contact);
}

function arrow(g, a, b, color) {
  line(g, a, b, color, 1.7);
  const theta = Math.atan2(b[1]-a[1], b[0]-a[0]);
  for (const delta of [-.48,.48]) {
    line(g, b, [b[0]-7*Math.cos(theta+delta), b[1]-7*Math.sin(theta+delta)], color, 1.7);
  }
}

function plotDirectionSphere(g, w, h, basis, zoom, lambda, d, set, saved) {
  const radius = Math.min(w,h)*.34*zoom;
  const P = v => [w/2 + radius*dot(v,basis.right), h*.51 - radius*dot(v,basis.up)];
  circle(g, [w/2,h*.51], radius, "#f7fafb");
  circle(g, [w/2,h*.51], radius, "#bfcdd5", false);
  for (let i = 0; i < 6; i++) {
    sampledPath(g,0,TWO,b => P(PointingMath.direction(i*PI/6,b)),"#dce4e8",.7);
  }
  for (const latitude of [-PI/4,0,PI/4]) {
    sampledPath(g,0,TWO,x => P([Math.cos(latitude)*Math.cos(x),
      Math.cos(latitude)*Math.sin(x), Math.sin(latitude)]),"#dce4e8",.8);
  }
  const inPlane = beta => P(PointingMath.direction(lambda,beta));
  g.beginPath();
  for (let i=0;i<=96;i++) {
    const p = inPlane(i*TWO/96);
    if (i===0) g.moveTo(...p);
    else g.lineTo(...p);
  }
  g.closePath();
  g.fillStyle = "rgba(89,82,155,.11)";
  g.fill();
  drawSelectedArcs(g,inPlane,set);
  if (saved) {
    g.fillStyle = "#202b61";
    for (const point of saved) {
      const [x,y] = P(point.d);
      g.fillRect(x-.7,y-.7,1.4,1.4);
    }
  }
  arrow(g,P([0,0,0]),P(d),arcColors.request);
  circle(g,P(d),4.5,arcColors.request);
  for (const [point,label] of [[[0,0,1],"+z"],[[0,0,-1],"−z"]]) {
    const [x,y] = P(point);
    text(g,label,x+7,y+4,"#465b69",11);
  }
}

function plotFaceCircle(g,w,h,set,beta) {
  const radius=Math.min(w,h)*.32, cx=w/2, cy=h*.51;
  const P=t=>[cx+radius*Math.sin(t),cy-radius*Math.cos(t)];
  circle(g,[cx,cy],radius,"#f6faf9");
  line(g,[cx-radius,cy],[cx+radius,cy],"#d0dcdd");
  line(g,[cx,cy-radius],[cx,cy+radius],"#d0dcdd");
  drawSelectedArcs(g,P,set);
  text(g,"0° / 360°  +z",cx,cy-radius-13,"#465b69",11,"center");
  text(g,"180°  −z",cx,cy+radius+20,"#465b69",11,"center");
  text(g,"90°",cx+radius+9,cy+4,"#465b69",11);
  text(g,"270°",cx-radius-9,cy+4,"#465b69",11,"right");
  arrow(g,P(.43),P(.58),arcColors.request);
  if (beta !== null) {
    arrow(g,[cx,cy],P(beta),arcColors.request);
    circle(g,P(beta),4.5,arcColors.request);
  }
}

function plotIntervalStrip(g,w,h,set,beta) {
  const pad=26, y=h*.40, X=a=>pad+(w-2*pad)*a/TWO;
  line(g,[X(0),y],[X(TWO),y],set.checked?"#bdcbd0":arcColors.blocked,2,[4,3]);
  for(const [lo,hi] of set.excluded??[])line(g,[X(lo),y],[X(hi),y],arcColors.blocked,5);
  for(const [lo,hi] of set.open??[])line(g,[X(lo),y],[X(hi),y],arcColors.unknown,2,[4,3]);
  const selectedColor=set.status==="unknown"&&!set.checked?arcColors.unknown:arcColors.feasible;
  for (const [lo,hi] of set.intervals) line(g,[X(lo),y],[X(hi),y],selectedColor,6);
  for (const contact of set.contacts) {
    circle(g,[X(contact),y],3,arcColors.contact);
    if (contact === 0) circle(g,[X(TWO),y],3,arcColors.contact);
  }
  for (const blocked of set.blockedContacts??[])circle(g,[X(blocked),y],4,arcColors.blocked);
  for (let i=0;i<=4;i++) {
    const x = X(i*PI/2);
    line(g,[x,y+5],[x,y+10],"#84939b");
    text(g,i*90+"°",x,h-7,"#465b69",11,"center");
  }
  if (beta !== null) {
    const x = X(beta);
    line(g,[x,4],[x,y+3],arcColors.request,2);
    circle(g,[x,5],3,arcColors.request);
  }
}
