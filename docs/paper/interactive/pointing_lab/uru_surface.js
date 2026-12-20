/* Volumetric boundary of a sampled positive-inside field. No DOM or dependencies. */
(function (root, factory) {
  "use strict";
  if (typeof module === "object" && module.exports) module.exports = factory();
  else root.UruSurface = factory();
})(typeof globalThis === "object" ? globalThis : this, function () {
  "use strict";

  // Freudenthal subdivision. The cube corner bits stand for x, y, z.
  // All six tetrahedra [0, ring[i], ring[i+1], 7] are right handed.
  // Every shared square is split along the same global diagonal on both sides.
  const ring = [1, 3, 2, 6, 4, 5, 1];
  // Edges AB, AC, AD, BC, BD, CD. Bits A..D are 1 for interior.
  // Outward triangles for masks 0..7. Complement masks reverse winding.
  const triangles = [
    [], [0,1,2], [0,4,3], [1,2,4, 1,4,3],
    [1,3,5], [2,0,3, 2,3,5], [0,5,1, 0,4,5], [2,4,5]
  ];
  function edgeCode(a, b) {
    // Endpoints are comparable along each coordinate in this subdivision.
    return (Math.min(a, b) << 3) | (a ^ b);
  }
  const cases = Array.from({length: 256}, (_, mask) => {
    const out = [];
    for (let i = 0; i < 6; ++i) {
      const b = ring[i], c = ring[i+1];
      const edges = [edgeCode(0,b), edgeCode(0,c), edgeCode(0,7),
                     edgeCode(b,c), edgeCode(b,7), edgeCode(c,7)];
      const bits = (mask & 1) | (((mask >> b) & 1) << 1) |
                   (((mask >> c) & 1) << 2) | ((mask >> 4) & 8);
      const t = triangles[bits < 8 ? bits : 15 - bits];
      for (let j = 0; j < t.length; j += 3) {
        out.push(edges[t[j]], edges[t[j + (bits < 8 ? 1 : 2)]],
                 edges[t[j + (bits < 8 ? 2 : 1)]]);
      }
    }
    return out;
  });

  function gridAxis(extent, n) {
    if (!Number.isFinite(extent) || extent <= 0 || !Number.isSafeInteger(n)
        || n < 2 || n % 2 || (n + 1) ** 3 > 0x7fffffff) {
      throw new RangeError("Use a finite positive extent and an even subdivision count.");
    }
    return Float64Array.from({length:n+1}, (_, i) => ((i - n/2) / (n/2)) * extent);
  }

  function extract(field, extent, n) {
    const axis = gridAxis(extent, n);
    const data = new Float64Array((n+1) ** 3);
    let index = 0;
    for (let k = 0; k <= n; ++k)
      for (let j = 0; j <= n; ++j)
        for (let i = 0; i <= n; ++i)
          data[index++] = field(axis[i], axis[j], axis[k]);
    return extractGrid(data, extent, n);
  }

  // Layout values[x + (n+1) * (y + (n+1) * z)]. The box must enclose the solid.
  // The closed analytic set may also have zero-volume components. Keep those in
  // the analytical layer. Exact zero by itself does not seed a volume here.
  function extractGrid(values, extent, n, options=null) {
    // Optional pointwise bracket refinement. Callers supply a signed grid in
    // which positive means YES for the confirmed envelope, YES or UNKNOWN for
    // the possible envelope. Movement stays on shared tetrahedron edges.
    // A bounded transition bracket is not a bound on the rest of an edge,
    // on a triangle chord or on the continuous volume inside any grid cell.
    const decide=options?.decide, iterations=options?.iterations??7,
          mode=options?.mode??"confirmed";
    const chordPasses=options?.chordPasses??(mode==="confirmed"?4:0);
    if(options && (typeof decide!=="function"||!["possible","confirmed"].includes(mode)
        ||!Number.isInteger(iterations)||iterations<1||iterations>12
        ||!Number.isInteger(chordPasses)||chordPasses<0||chordPasses>4))
      throw new RangeError("Expected a decision function, confirmed or possible mode and 1–12 iterations, and 0–4 chord passes.");
    const refinement=options?{mode,iterations,evaluations:0,unknown_probes:0,
      unknown_edges:0,guard_probes:0,unverified_guard_vertices:0,
      max_transition_width:0,chord_passes:0,moved_vertices:0,max_inset:0,
      centroid_audit:null,scope:"Sampled edge transitions only. Continuous containment unresolved."}:null;
    const axis = gridAxis(extent, n);
    const m = n + 1, plane = m * m;
    if (!values || values.length !== m * plane) throw new RangeError("Grid length mismatch.");
    for (let i = 0; i < values.length; ++i) {
      if (!Number.isFinite(values[i])) throw new RangeError("Non-finite field at grid index " + i);
      if (values[i] > 0 && (i < plane || i >= n*plane || i % m === 0 || i % m === n ||
                           i % plane < m || i % plane >= n*m)) {
        throw new RangeError("Positive field on grid boundary. Increase the sampling extent.");
      }
    }

    const vertices = [], faces = [], innerNodes=[];
    function admitted(x,y,z) {
      const result=decide(x,y,z);
      refinement.evaluations++;
      if(result==="YES")return true;
      if(result==="NO")return false;
      if(result!=="UNKNOWN")throw new Error("Expected YES, NO or UNKNOWN.");
      refinement.unknown_probes++;
      return mode==="possible";
    }
    const corner = new Int32Array(8);
    // Each edge belongs to its lower endpoint and one of 7 positive offsets.
    // Two planes suffice for caching shared vertex indices, stored one-based.
    const cache = new Int32Array(14 * plane);
    function vertex(code) {
      const delta = code & 7, lo = code >> 3;
      const start = corner[lo], end = corner[lo | delta];
      const key = (start % (2 * plane)) * 7 + delta - 1;
      if (cache[key]) return cache[key] - 1;
      const a = Math.abs(values[start]), b = Math.abs(values[end]);
      const ratio = Number.isFinite(a+b) ? a / (a+b) : (a/2) / (a/2+b/2);
      // Keep a contact at a grid node from collapsing incident triangles.
      // The maximum displacement is 1e-4 of that edge, also after STL rounding
      // at typical lab resolutions. This mesh is for display and quadrature.
      let t = Math.max(1e-4, Math.min(1-1e-4, ratio));
      const x = start % m, y = Math.floor(start / m) % m, z = Math.floor(start / plane);
      const dx=delta&1?axis[x+1]-axis[x]:0,dy=delta&2?axis[y+1]-axis[y]:0,
            dz=delta&4?axis[z+1]-axis[z]:0;
      if(refinement){
        const before=refinement.unknown_probes;
        const inside=u=>admitted(axis[x]+u*dx,axis[y]+u*dy,axis[z]+u*dz);
        if(chordPasses)innerNodes.push(values[start]>0?start:end);
        let hit=values[start]>0?0:1,miss=1-hit;
        for(let k=0;k<iterations;k++){
          const u=(hit+miss)/2;
          if(inside(u))hit=u;else miss=u;
        }
        // Place the vertex on the admitted side of the transition. If all
        // probes missed, retain a distinct vertex even at a nodal contact
        // and report any remaining unverified offset explicitly.
        t=hit;
        if(hit===0||hit===1){
          t=hit===0?1e-4:1-1e-4;
          refinement.guard_probes++;
          if(!inside(t))refinement.unverified_guard_vertices++;
        }
        if(before!==refinement.unknown_probes)refinement.unknown_edges++;
        refinement.max_transition_width=Math.max(refinement.max_transition_width,
          Math.hypot(dx,dy,dz)*Math.abs(hit-miss));
      }
      const v = [axis[x]+t*dx,axis[y]+t*dy,axis[z]+t*dz];
      cache[key] = vertices.push(v);
      return cache[key] - 1;
    }


    for (let z = 0; z < n; ++z) {
      const next = ((z+1) & 1) * 7 * plane;
      cache.fill(0, next, next + 7 * plane);
      for (let y = 0; y < n; ++y) {
        for (let x = 0, i = z*plane + y*m; x < n; ++x, ++i) {
          const j = i + plane;
          const mask = (values[i] > 0) | ((values[i+1] > 0) << 1) |
            ((values[i+m] > 0) << 2) | ((values[i+m+1] > 0) << 3) |
            ((values[j] > 0) << 4) | ((values[j+1] > 0) << 5) |
            ((values[j+m] > 0) << 6) | ((values[j+m+1] > 0) << 7);
          if (mask === 0 || mask === 255) continue;
          corner[0]=i; corner[1]=i+1; corner[2]=i+m; corner[3]=i+m+1;
          corner[4]=j; corner[5]=j+1; corner[6]=j+m; corner[7]=j+m+1;
          const t = cases[mask];
          for (let q = 0; q < t.length; q += 3) {
            const ia = vertex(t[q]), ib = vertex(t[q+1]), ic = vertex(t[q+2]);
            faces.push([ia,ib,ic]);
          }
        }
      }
    }
    if(refinement&&chordPasses) {
      // An edge hit does not imply that chords across concave regions lie in
      // the workspace. Pull only failed faces' vertices toward their incident
      // inside nodes, by at most 15/128 edge lengths. Require each new vertex
      // to be admitted. Recheck all touched faces, including their neighbors.
      const initial=vertices.slice(),dirty=new Uint8Array(vertices.length).fill(1),
        flags=new Uint8Array(faces.length);
      const spacing=extent/(n/2);
      for(let pass=0;pass<=chordPasses;pass++){
        let no=0,unknown=0;
        const marked=new Set();
        for(let index=0;index<faces.length;index++){
          const [i,j,k]=faces[index];
          if(dirty[i]||dirty[j]||dirty[k]){
            const a=vertices[i],b=vertices[j],c=vertices[k];
            const prior=refinement.unknown_probes;
            const hit=admitted((a[0]+b[0]+c[0])/3,(a[1]+b[1]+c[1])/3,(a[2]+b[2]+c[2])/3);
            flags[index]=prior!==refinement.unknown_probes?2:(hit?0:1);
          }
          if(flags[index]===2)unknown++;
          else if(flags[index]===1)no++;
          if(flags[index]===1||(mode==="confirmed"&&flags[index]===2)){
            marked.add(i);marked.add(j);marked.add(k);
          }
        }
        refinement.centroid_audit={yes:faces.length-no-unknown,no,unknown};
        if(!marked.size||pass===chordPasses)break;
        refinement.chord_passes++;
        dirty.fill(0);
        for(const i of marked){
          const idx=innerNodes[i],p=initial[i],anchor=[axis[idx%m],
            axis[Math.floor(idx/m)%m],axis[Math.floor(idx/plane)]];
          const d=p.map((x,j)=>x-anchor[j]),len=Math.max(...d.map(Math.abs));
          const fraction=Math.min(spacing*((2**(pass+1)-1)/128),len-1e-4*spacing)/len;
          if(!(fraction>0))continue;
          const next=p.map((x,j)=>x-fraction*d[j]);
          if(!admitted(...next))continue;
          if(vertices[i]===p)refinement.moved_vertices++;
          vertices[i]=next;dirty[i]=1;
          refinement.max_inset=Math.max(refinement.max_inset,Math.hypot(...d)*fraction);
        }
      }
    }
    let volume6=0,area2=0;
    for(const [ia,ib,ic] of faces){
      const a=vertices[ia],b=vertices[ib],c=vertices[ic];
      const ux=b[0]-a[0],uy=b[1]-a[1],uz=b[2]-a[2];
      const vx=c[0]-a[0],vy=c[1]-a[1],vz=c[2]-a[2];
      const nx=uy*vz-uz*vy,ny=uz*vx-ux*vz,nz=ux*vy-uy*vx;
      volume6+=a[0]*nx+a[1]*ny+a[2]*nz;
      area2+=Math.sqrt(nx*nx+ny*ny+nz*nz);
    }
    const mesh={vertices, faces, volume:volume6/6, area:area2/2};
    if(refinement)mesh.refinement=refinement;
    return mesh;
  }
  const dot=(u,v)=>u[0]*v[0]+u[1]*v[1]+u[2]*v[2];
  const subtract=(u,v)=>u.map((value,i)=>value-v[i]);
  const cross=(u,v)=>[u[1]*v[2]-u[2]*v[1],u[2]*v[0]-u[0]*v[2],u[0]*v[1]-u[1]*v[0]];
  function segmentMinNorm(origin,tangent){
    const t=Math.max(0,Math.min(1,-dot(tangent,origin)/dot(tangent,tangent)));
    return Math.hypot(...origin.map((value,i)=>value+t*tangent[i]));
  }
  function radialExtrema(a,b,c){
    const u=subtract(b,a),v=subtract(c,a),normal=cross(u,v);
    const denominator=dot(normal,normal),signed=dot(normal,a);
    if(!(denominator>0))return null;
    const s=dot(cross(a,v),normal)/(-denominator),t=dot(cross(u,a),normal)/(-denominator);
    const lower=s>=0&&t>=0&&s+t<=1?Math.abs(signed)/Math.sqrt(denominator):
      Math.min(segmentMinNorm(a,u),segmentMinNorm(a,v),segmentMinNorm(b,subtract(c,b)));
    return {lower,upper:Math.max(Math.hypot(...a),Math.hypot(...b),Math.hypot(...c)),signed};
  }

  // This checks the generated latitude-longitude template. Within each
  // azimuth wedge a gnomonic projection sends its row edges to distinct
  // parallel lines, with the polar fans outside the extreme rows. The
  // template has disjoint radial face interiors. Extrema additionally
  // check that different surfaces have disjoint radial ranges.
  function auditSpherical(mesh,bands,scale,contacts=[]){
    const errors=[],edges=new Map(),uniqueFaces=new Set(),uniqueVertices=new Set();
    const guard=128*Number.EPSILON*scale;
    let worst=0,worstRatio=0,strictIncursions=0,collapsed=0,wrongWinding=0,contactIntersections=0;
    let previousUpper=-Infinity;
    for(const p of mesh.vertices){
      if(!p.every(Number.isFinite))errors.push("Nonfinite vertex");
      uniqueVertices.add(p.join(" "));
    }
    const duplicateVertices=mesh.vertices.length-uniqueVertices.size;
    if(duplicateVertices)errors.push("Coincident vertices");
    for(const band of bands){
      let bandLower=Infinity,bandUpper=-Infinity,outerLower=Infinity,innerUpper=0;
      for(const {start,end,radius,inner} of band.boundaries){
        for(let index=start;index<end;index++){
          const face=mesh.faces[index];
          uniqueFaces.add([...face].sort((a,b)=>a-b).join(","));
          for(let j=0;j<3;j++){
            const a=face[j],b=face[(j+1)%3],key=Math.min(a,b)*mesh.vertices.length+Math.max(a,b);
            const edge=edges.get(key)||[0,0];
            edge[0]++;edge[1]+=a<b?1:-1;
            edges.set(key,edge);
          }
          const range=radialExtrema(...face.map(vertex=>mesh.vertices[vertex]));
          if(!range){collapsed++;continue;}
          if((inner?-1:1)*range.signed<=0)wrongWinding++;
          const error=Math.max(Math.abs(range.lower-radius),Math.abs(range.upper-radius));
          worst=Math.max(worst,error);worstRatio=Math.max(worstRatio,(error+guard)/band.limit);
          if(range.lower<band.lower-guard||range.upper>band.upper+guard)strictIncursions++;
          bandLower=Math.min(bandLower,range.lower);
          bandUpper=Math.max(bandUpper,range.upper);
          if(inner)innerUpper=Math.max(innerUpper,range.upper);
          else outerLower=Math.min(outerLower,range.lower);
        }
      }
      if(outerLower<=innerUpper+guard||bandLower<=previousUpper+guard)
        errors.push("Boundary radial ranges intersect");
      contactIntersections+=contacts.filter(radius=>radius>=bandLower-guard&&radius<=bandUpper+guard).length;
      previousUpper=bandUpper;
    }
    const duplicateFaces=mesh.faces.length-uniqueFaces.size;
    let badEdges=0;
    for(const [count,winding] of edges.values())if(count!==2||winding!==0)badEdges++;
    if(duplicateFaces||collapsed||wrongWinding||badEdges)errors.push("Invalid boundary topology");
    if(contactIntersections)errors.push("A zero-volume contact intersects a solid approximation");
    if(worstRatio>1)errors.push("Continuous triangle bound exceeded");
    return {worst_error:worst,worst_error_ratio:worstRatio,strict_incursions:strictIncursions,
      duplicate_vertices:duplicateVertices,duplicate_faces:duplicateFaces,collapsed_faces:collapsed,
      orientation_errors:wrongWinding,invalid_edges:badEdges,contact_intersections:contactIntersections,
      containment_guard:guard,errors};
  }
  return Object.freeze({extract, extractGrid,radialExtrema,auditSpherical});
});
