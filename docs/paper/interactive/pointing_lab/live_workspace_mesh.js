/* Slider-defined display/export meshes for the structured 5R control. */
"use strict";
const LiveWorkspaceMesh = (() => {
  const corners = [[0,0,0],[1,0,0],[1,1,0],[0,1,0],[0,0,1],[1,0,1],[1,1,1],[0,1,1]];
  const sides = [[0,1,2,3],[4,5,6,7],[0,1,5,4],[3,2,6,7],[0,3,7,4],[1,2,6,5]];
  const adjacent = (a,b) => a.map((v,i) => v+b[i]);
  const sub = (a,b) => a.map((v,i) => v-b[i]);
  const dot = (a,b) => a.reduce((s,v,i) => s+v*b[i],0);
  const cross = (a,b) => [a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]];

  function contour(mask,n,extent) {
    const spacing = 2*extent/(n-1);
    const stride = corners.map(([i,j,k]) => (i*n+j)*n+k);
    const vertices = [], triangles = [], edgeVertices = new Map();
    const world = index => [Math.floor(index/(n*n)),Math.floor(index/n)%n,index%n]
      .map(i => (i-(n-1)/2)*spacing);
    function vertex(u,v) {
      const key = Math.min(u,v)*mask.length+Math.max(u,v);
      if (!edgeVertices.has(key)) {
        edgeVertices.set(key,vertices.length);
        vertices.push(adjacent(world(u),world(v)).map(value => value/2));
      }
      return edgeVertices.get(key);
    }
    for (let x=0;x<n-1;x++) for (let y=0;y<n-1;y++) for (let z=0;z<n-1;z++) {
      const base = (x*n+y)*n+z;
      const occupied = stride.map(offset => mask[base+offset]);
      if (!occupied.some(Boolean) || occupied.every(Boolean)) continue;
      // March cube faces at 0.5. Resolve alternating sign faces around each
      // occupied corner, consistently across the two cubes sharing the face.
      const links = new Map(), outward = new Map();
      function connect(u,v) {
        if (!links.has(u)) links.set(u,[]);
        if (!links.has(v)) links.set(v,[]);
        links.get(u).push(v);
        links.get(v).push(u);
      }
      for (const side of sides) {
        const edges = side.map((u,i) => {
          const v = side[(i+1)%4];
          if (occupied[u]===occupied[v]) return -1;
          const id = vertex(base+stride[u],base+stride[v]);
          outward.set(id,occupied[u] ? sub(corners[v],corners[u]) : sub(corners[u],corners[v]));
          return id;
        });
        const crossings = edges.filter(id => id>=0);
        if (crossings.length===2) connect(...crossings);
        if (crossings.length===4) side.forEach((corner,i) => {
          if (occupied[corner]) connect(edges[(i+3)%4],edges[i]);
        });
      }
      const visited = new Set();
      for (const first of links.keys()) {
        if (visited.has(first)) continue;
        const loop = [];
        let cursor = first, previous = -1;
        while (!visited.has(cursor)) {
          loop.push(cursor);
          visited.add(cursor);
          const next = links.get(cursor).find(other => other!==previous);
          previous = cursor;
          cursor = next;
        }
        const [a,b,c] = loop.map(index => vertices[index]);
        const normal = cross(sub(b,a),sub(c,a));
        const direction = loop.map(index => outward.get(index)).reduce(adjacent);
        if (dot(normal,direction)<0) loop.reverse();
        for (let j=1;j<loop.length-1;j++) triangles.push(loop[0],loop[j],loop[j+1]);
      }
    }
    return {position:Float32Array.from(vertices.flat()),indices:Uint32Array.from(triangles)};
  }

  function build(lengths,n=41) {
    const [a,b,c] = lengths;
    const extent = (a+b+c)*16/15;
    const spacing = 2*extent/(n-1);
    const {full} = PointingMath.workspaceIntervals(...lengths);
    const solids = full.filter(([lo,hi]) => lo<hi);
    const positions = Array.from({length:n},(_,i) => ((i-(n-1)/2)*spacing)**2);
    const reach = new Uint8Array(n**3), complete = new Uint8Array(n**3);
    let i = 0;
    for (const x of positions) for (const y of positions) for (const z of positions) {
      const r = Math.sqrt(x+y+z);
      const membership = PointingMath.atlasMembership(a,b,c,r);
      reach[i] = membership & 1;
      const tol = PointingMath.EPS*(a+b+c+r);
      complete[i++] = (membership & 2) && solids.some(([lo,hi]) => r>=lo-tol && r<=hi+tol) ? 1 : 0;
    }
    return {reachable:contour(reach,n,extent),full_pointing:contour(complete,n,extent),n,extent,spacing};
  }

  function exact(bands) {
    const positions = [], faces = [], points = [];
    function sphere(radius,reverse) {
      const lon = 48, lat = 24;
      const start = positions.length/3;
      positions.push(0,0,radius);
      for (let i=1;i<lat;i++) for (let j=0;j<lon;j++) {
        const theta = Math.PI*i/lat, phi = 2*Math.PI*j/lon;
        positions.push(radius*Math.sin(theta)*Math.cos(phi),
          radius*Math.sin(theta)*Math.sin(phi),radius*Math.cos(theta));
      }
      const bottom = positions.length/3;
      positions.push(0,0,-radius);
      function face(a,b,c) { faces.push(a,reverse?c:b,reverse?b:c); }
      for (let j=0;j<lon;j++) {
        const next = (j+1)%lon;
        face(start,start+1+j,start+1+next);
        for (let i=0;i<lat-2;i++) {
          const a = start+1+i*lon+j, b = start+1+i*lon+next;
          face(a,a+lon,b+lon);
          face(a,b+lon,b);
        }
        const last = bottom-lon;
        face(bottom,last+next,last+j);
      }
    }
    for (const [lo,hi] of bands) {
      if (!hi) { points.push(positions.length/3); positions.push(0,0,0); }
      if (hi>0) sphere(hi,false);
      if (lo>0 && lo<hi) sphere(lo,true);
    }
    return {position:positions,indices:faces,points};
  }

  function obj(layers,description) {
    const lines = ["# Structured 5R pointing workspace", "# "+description,
      "# Combined view overlays the two groups. Coordinates in physical length units."];
    let offset = 1;
    for (const [name,{position,indices,points=[]}] of Object.entries(layers)) {
      lines.push("g "+name);
      for (let i=0;i<position.length;i+=3) {
        lines.push("v "+[position[i],position[i+1],position[i+2]].join(" "));
      }
      for (let i=0;i<indices.length;i+=3) {
        lines.push("f "+[indices[i],indices[i+1],indices[i+2]].map(id => id+offset).join(" "));
      }
      points.forEach(id => lines.push("p "+(id+offset)));
      offset += position.length/3;
    }
    return lines.join("\n")+"\n";
  }

  return {build,contour,exact,obj};
})();

if (typeof module !== "undefined") module.exports = LiveWorkspaceMesh;
