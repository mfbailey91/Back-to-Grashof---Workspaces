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
  function extractGrid(values, extent, n) {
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

    const vertices = [], faces = [];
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
      const t = Math.max(1e-4, Math.min(1-1e-4, ratio));
      const x = start % m, y = Math.floor(start / m) % m, z = Math.floor(start / plane);
      const v = [
        axis[x] + (delta & 1 ? t*(axis[x+1]-axis[x]) : 0),
        axis[y] + (delta & 2 ? t*(axis[y+1]-axis[y]) : 0),
        axis[z] + (delta & 4 ? t*(axis[z+1]-axis[z]) : 0)
      ];
      cache[key] = vertices.push(v);
      return cache[key] - 1;
    }

    let volume6 = 0, area2 = 0;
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
            const a = vertices[ia], b = vertices[ib], c = vertices[ic];
            const ux=b[0]-a[0], uy=b[1]-a[1], uz=b[2]-a[2];
            const vx=c[0]-a[0], vy=c[1]-a[1], vz=c[2]-a[2];
            const nx=uy*vz-uz*vy, ny=uz*vx-ux*vz, nz=ux*vy-uy*vx;
            volume6 += a[0]*nx + a[1]*ny + a[2]*nz;
            area2 += Math.sqrt(nx*nx + ny*ny + nz*nz);
          }
        }
      }
    }
    return {vertices, faces, volume:volume6/6, area:area2/2};
  }
  return Object.freeze({extract, extractGrid});
});
