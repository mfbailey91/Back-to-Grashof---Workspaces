/* Orthographic display tessellation of closed radial sets, in physical units. */
"use strict";

const WorkspaceMeshView = (() => {
  const TAU = 2 * Math.PI;
  const origin = [0, 0, 0];
  const reach = [120, 139, 159];
  const full = [9, 120, 109];
  const dot = (a, b) => a[0]*b[0] + a[1]*b[1] + a[2]*b[2];
  const camera3D = Object.freeze({azimuth: .92, elevation: .37, zoom: 1});

  function projection(width, height, camera = camera3D, extent = 3.35) {
    const {azimuth, elevation, zoom} = camera;
    const right = [-Math.sin(azimuth), Math.cos(azimuth), 0];
    const toward = [Math.cos(azimuth)*Math.cos(elevation), Math.sin(azimuth)*Math.cos(elevation),
      Math.sin(elevation)];
    const up = [-Math.cos(azimuth)*Math.sin(elevation), -Math.sin(azimuth)*Math.sin(elevation),
      Math.cos(elevation)];
    const scale = Math.min(width, height) / (2*extent) * zoom;
    const project = point => [width/2 + scale*dot(right, point), height/2 - scale*dot(up, point)];
    return {project, toward, right, up, scale};
  }

  const unitPoint = (theta, phi, radius = 1) => [radius*Math.sin(theta)*Math.cos(phi),
    radius*Math.sin(theta)*Math.sin(phi), radius*Math.cos(theta)];
  const spherePatches = new Map();

  function spherePatch(azimuth, cutaway) {
    const start = cutaway ? azimuth + Math.PI/4 : 0;
    const span = cutaway ? 3*Math.PI/2 : TAU;
    const key = cutaway ? start : "closed";
    if (spherePatches.has(key)) return spherePatches.get(key);
    const patches = [];
    const lat = 24, lon = cutaway ? 36 : 48;
    for (let i = 0; i < lat; i++) {
      const t1 = Math.PI * i / lat, t2 = Math.PI * (i + 1) / lat;
      for (let j = 0; j < lon; j++) {
        const p1 = start + span * j / lon, p2 = start + span * (j + 1) / lon;
        patches.push({vertices: [unitPoint(t1, p1), unitPoint(t1, p2), unitPoint(t2, p2),
          unitPoint(t2, p1)], normal: unitPoint((t1+t2)/2, (p1+p2)/2)});
      }
    }
    if (spherePatches.size >= 3) spherePatches.clear();
    spherePatches.set(key, patches);
    return patches;
  }

  function cutFaces(lo, hi, azimuth) {
    const faces = [];
    for (const angle of [azimuth - Math.PI/4, azimuth + Math.PI/4]) {
      for (let i = 0; i < 36; i++) {
        const t1 = Math.PI * i / 36, t2 = Math.PI * (i + 1) / 36;
        faces.push([unitPoint(t1, angle, lo), unitPoint(t1, angle, hi), unitPoint(t2, angle, hi),
          unitPoint(t2, angle, lo)]);
      }
    }
    return faces;
  }

  // Used only to paint disjoint fills on the two exposed planes.
  function partialCut(reachable, fullPointing) {
    const pieces = [];
    for (const [lo, hi] of reachable) {
      let start = lo;
      for (const [a, b] of fullPointing) {
        if (a === b || b <= start || a >= hi) continue;
        if (a > start) pieces.push([start, a]);
        start = b;
      }
      if (start < hi) pieces.push([start, hi]);
    }
    return pieces;
  }

  function label(g, width, height, message) {
    g.fillStyle = "#52687d";
    g.font = "600 13px system-ui";
    g.textAlign = "center";
    g.fillText(message, width/2, height*.6);
    g.textAlign = "start";
  }

  function mark(g, screen, color, radius, edge = "#fff") {
    g.beginPath();
    g.arc(...screen, radius, 0, TAU);
    g.fillStyle = color;
    g.fill();
    g.strokeStyle = edge;
    g.lineWidth = 1;
    g.stroke();
  }

  function draw(g, width, height, camera, data, mode, options = {}) {
    const {cutaway = true, wire = false, extent = 3.35, target = null, originMark = true, clip = null} = options;
    const {reachable, full_pointing: fullPointing} = data;
    const {project, toward, scale} = projection(width, height, camera, extent);
    g.clearRect(0, 0, width, height);
    if (mode === "full_pointing" && !fullPointing.length) {
      label(g, width, height, "∅  Empty full-pointing set");
      if (target && options.targetMarker) options.targetMarker(g,project(target));
      return;
    }
    const polys = [];
    function addSurface(radius, rgb, alpha, inner, singleton) {
      if (!radius) return;
      for (const face of spherePatch(camera.azimuth, cutaway)) {
        const points=face.vertices.map(v=>v.map(x=>x*radius));
        if(clip&&points.some(p=>p[clip.axis]>clip.offset))continue;
        const shade = .71 + .29*Math.abs(dot(face.normal, [.23, -.39, .89]));
        polys.push({
          points,
          depth: radius*dot(face.normal, toward),
          color: `rgba(${rgb.map(c => Math.round(c*shade))},${alpha})`,
          edge: singleton ? "#056e63" : inner ? "rgba(29,59,76,.24)" : "rgba(28,57,71,.18)",
          singleton,
        });
      }
    }
    function addLayer(intervals, rgb, alpha) {
      for (const [lo, hi] of intervals) {
        addSurface(hi, rgb, lo === hi ? .7 : alpha, false, lo === hi);
        if (lo !== hi) addSurface(lo, rgb, alpha, true, false);
      }
    }
    function addCuts(intervals, color, edge) {
      if (!cutaway) return;
      for (const [lo, hi] of intervals) {
        if (lo === hi) continue;
        for (const points of cutFaces(lo, hi, camera.azimuth)) {
          if(clip&&points.some(p=>p[clip.axis]>clip.offset))continue;
          const depth = points.reduce((sum, point) => sum + dot(point, toward), 0) / points.length;
          polys.push({points, color, depth, edge, cap:true});
        }
      }
    }
    if (mode === "reachable") {
      addLayer(reachable, reach, .94);
      addCuts(reachable, "#d8e0e7", "rgba(55,80,103,.16)");
    } else if (mode === "full_pointing") {
      addLayer(fullPointing, full, .98);
      addCuts(fullPointing, "#a8d9cd", "rgba(5,96,83,.21)");
    } else {
      addLayer(reachable, reach, .2);
      addLayer(fullPointing, full, .95);
      addCuts(partialCut(reachable, fullPointing), "#dee5eb", "rgba(55,80,103,.15)");
      addCuts(fullPointing, "#a8d9cd", "rgba(5,96,83,.21)");
    }
    polys.sort((a, b) => a.depth - b.depth);
    for (const face of polys) {
      const points = face.points.map(project);
      g.beginPath();
      g.moveTo(...points[0]);
      for (const point of points.slice(1)) g.lineTo(...point);
      g.closePath();
      g.fillStyle = face.color;
      g.fill();
      if (face.cap) {
        g.strokeStyle = face.color;
        g.lineWidth = .75;
        g.stroke();
      }
      if (wire || face.singleton) {
        g.strokeStyle = face.edge;
        g.lineWidth = face.singleton ? .45 : .55;
        g.stroke();
      }
    }
    if (mode === "combined") {
      g.setLineDash([3,3]);
      g.strokeStyle = "#086d63";
      g.lineWidth = 1.3;
      for (const [lo,hi] of fullPointing) {
        if (lo !== hi || !hi) continue;
        g.beginPath();
        g.arc(...project(origin),hi*scale,0,TAU);
        g.stroke();
      }
      g.setLineDash([]);
    }
    const hasOrigin = mode !== "reachable" && fullPointing.some(([lo, hi]) => lo === 0 && hi === 0);
    if (hasOrigin || originMark) mark(g, project(origin), hasOrigin ? "#087e72" : "#263c50",
      hasOrigin ? 4.2 : 2.7);
    if (target) {
      if (options.targetMarker) options.targetMarker(g,project(target));
      else mark(g, project(target), "#c57524", 4);
    }
  }

  function drawSamples(g,width,height,camera,data,options={}){
    const {extent,cutaway=false,wire=false,clip=null,target,filter=()=>true,ideal=false,highlight=new Set()}=options;
    const view=projection(width,height,camera,extent);
    const rgb={YES:[19,133,118],NO:[174,86,58],OPEN:[182,146,57],CONFLICT:[141,59,135]};
    const shown=[];
    const pointSize=Math.max(1,Math.min(7,view.scale*extent*1.05/(data?.grid.n??27)));
    if(data){
      for(const row of data.rows){
        if(!row||!row.ideal||!filter(row))continue;
        const xyz=row.p.map(globalThis.Uru02F2State?.numeric??Number);
        const depth=dot(xyz,view.toward);
        if((cutaway&&depth>1e-14)||(clip&&xyz[clip.axis]>clip.offset))continue;
        shown.push({row,screen:view.project(xyz),depth});
      }
    }
    shown.sort((a,b)=>a.depth-b.depth);
    g.save();
    for(const {row,screen} of shown){
      const [x,y]=screen, favorite=highlight.has(row.index);
      const color=ideal?[120,139,159]:favorite?rgb.NO:rgb[row.status]??[131,144,157];
      const opacity=ideal ? .2 : favorite ? .88 : row.status==="NO" ? .34 : .57;
      g.fillStyle="rgba("+color.join(",")+","+opacity+")";
      g.fillRect(x-pointSize/2,y-pointSize/2,pointSize,pointSize);
      if(wire||favorite){
        g.strokeStyle="rgba("+color.join(",")+",.78)";g.lineWidth=.5;
        g.strokeRect(x-pointSize/2,y-pointSize/2,pointSize,pointSize);
      }
    }
    mark(g,view.project(origin),"#263c50",2.2);
    if(target)mark(g,view.project(target),"#c57524",4.6);
    g.restore();
    return {shown,pointSize,projection:view};
  }

  function drawSection(g, size, data, targetRadius = null) {
    const mid = size / 2, scale = size / 7.2;
    const {reachable, full_pointing: fullPointing} = data;
    g.clearRect(0, 0, size, size);
    function band(lo, hi, fill, stroke) {
      g.beginPath();
      g.arc(mid,mid,hi*scale,0,TAU);
      if (lo) {
        g.moveTo(mid+lo*scale,mid);
        g.arc(mid,mid,lo*scale,0,TAU,true);
      }
      g.fillStyle = fill;
      g.strokeStyle = stroke;
      g.fill("evenodd");
      g.lineWidth = 1.1;
      g.stroke();
    }
    for (const [lo,hi] of reachable) band(lo,hi,"#d6dfe8","#73899d");
    for (const [lo,hi] of fullPointing) {
      if (lo !== hi) band(lo,hi,"#73beb1","#076e64");
      else if (hi) {
        g.beginPath();
        g.arc(mid,mid,hi*scale,0,TAU);
        g.strokeStyle = "#086d63";
        g.lineWidth = 2;
        g.setLineDash([4,3]);
        g.stroke();
        g.setLineDash([]);
      }
    }
    g.beginPath();
    g.moveTo(mid-3.25*scale,mid);
    g.lineTo(mid+3.25*scale,mid);
    g.moveTo(mid,mid-3.25*scale);
    g.lineTo(mid,mid+3.25*scale);
    g.strokeStyle = "rgba(38,60,80,.48)";
    g.setLineDash([2,3]);
    g.lineWidth = 1;
    g.stroke();
    g.setLineDash([]);
    const originIsolated = fullPointing.some(([a,b]) => a === 0 && b === 0);
    mark(g, [mid, mid], originIsolated ? "#087e72" : "#263c50", originIsolated ? 4 : 2.6);
    if (targetRadius !== null) {
      mark(g, [mid + targetRadius*scale, mid], "#c57524", 3.7);
    }
  }

  return {camera3D, projection, draw, drawSection, drawSamples, mark, label};
})();

if (typeof module !== "undefined") module.exports = WorkspaceMeshView;
