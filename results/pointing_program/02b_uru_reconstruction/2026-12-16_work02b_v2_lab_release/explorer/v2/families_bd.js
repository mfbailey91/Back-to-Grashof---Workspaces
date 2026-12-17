/* Family B (R-U-U) and D (S-R-R) analytical controls. This module has no DOM. */
"use strict";

(() => {
  const EPS = 64 * Number.EPSILON;
  const X = [1, 0, 0];
  const Y = [0, 1, 0];
  const Z = [0, 0, 1];
  const norm = v => Math.hypot(...v);
  const dot = (v, w) => v.reduce((sum, x, i) => sum + x * w[i], 0);
  const cross = ([x, y, z], [a, b, c]) => [y*c-z*b, z*a-x*c, x*b-y*a];
  const mul = (v, s) => v.map(x => s * x);
  const add = (v, w) => v.map((x, i) => x + w[i]);
  const sub = (v, w) => v.map((x, i) => x - w[i]);
  const unit = v => mul(v, 1 / norm(v));
  const clamp = x => Math.max(-1, Math.min(1, x));
  const ry = ([x,y,z], q) => [Math.cos(q)*x + Math.sin(q)*z, y, -Math.sin(q)*x + Math.cos(q)*z];
  const rz = ([x,y,z], q) => [Math.cos(q)*x - Math.sin(q)*y, Math.sin(q)*x + Math.cos(q)*y, z];

  function perpendicular(v) {
    const basis = [X, Y, Z].reduce((left, right) =>
      Math.abs(dot(v, left)) <= Math.abs(dot(v, right)) ? left : right);
    return unit(cross(v, basis));
  }

  function normalize(lengths, p) {
    const [a,b,c] = lengths;
    const rho = norm(p);
    if (lengths.length !== 3 || p.length !== 3 || !(a > 0 && b > 0 && c >= 0)
      || !lengths.every(Number.isFinite) || !Number.isFinite(rho)) {
      throw new RangeError("Expected finite a,b > 0, c ≥ 0 and a finite Cartesian target");
    }
    const scale = Math.max(a,b,c,rho);
    const points = p.map(x => x / scale);
    return {a:a/scale, b:b/scale, c:c/scale, p:points, rho:rho/scale, scale};
  }

  function heading(vector) {
    const magnitude = norm(vector);
    if (vector.length !== 3 || !(magnitude > 0 && Number.isFinite(magnitude))) {
      throw new RangeError("Expected a finite nonzero direction");
    }
    return vector.map(x => x / magnitude);
  }

  function twoR(v) {
    const radial = Math.hypot(v[0], v[1]);
    return [radial > EPS ? Math.atan2(v[1], v[0]) : 0, Math.atan2(-v[2], radial)];
  }

  // Axis points O, A, A, W, W. Joint axes z, z, y, z, y in each home frame.
  function bDirection(lengths, p, requested) {
    const g = normalize(lengths, p);
    const d = heading(requested);
    const [x,y,z] = sub(g.p, mul(d,g.c));
    const r = Math.hypot(x,y);
    const near = Math.hypot(r-g.a,z);
    const far = Math.hypot(r+g.a,z);
    const margin = Math.min(g.b-near,far-g.b);
    if (margin < -EPS) return {feasible:false,q:null,singular:false,margin:margin*g.scale};
    // Cosine law written via half-angle factors. It has no 1/R division and
    // retains the physical distinction between nearest and farthest tangency.
    const minimum = Math.max(0, (g.b-near)*(g.b+near));
    const maximum = Math.max(0, (far-g.b)*(far+g.b));
    const offset = 2 * Math.atan2(Math.sqrt(minimum), Math.sqrt(maximum));
    const q1 = r > EPS ? Math.atan2(y,x) + offset : 0;
    const f = sub(rz([x,y,z],-q1),[g.a,0,0]);
    // twoR also accepts a vector with physical scale. Normalize f to retain
    // the yaw of a forearm that is small compared with the base offset.
    const [q2,q3] = norm(f) ? twoR(heading(f)) : [0,0];
    const local = ry(rz(d,-q1-q2),-q3);
    const [q4,q5] = twoR(local);
    const contact = margin <= EPS;
    const singular = contact || r <= EPS || Math.hypot(local[0],local[1]) <= EPS;
    return {feasible:true,q:[q1,q2,q3,q4,q5],singular,contact,margin:margin*g.scale};
  }

  function meridionalExtrema(a, r, z, c, sign) {
    const center = sign * a;
    let low = {distance:Infinity,point:null};
    let high = {distance:-Infinity,point:null};
    function candidate(R, Z) {
      if (R < -EPS) return;
      R = Math.max(0,R);
      const distance = Math.hypot(R-center,Z);
      if (distance < low.distance) low = {distance,point:[R,Z]};
      if (distance > high.distance) high = {distance,point:[R,Z]};
    }
    if (c === 0) {
      candidate(r,z);
      return {low,high};
    }
    // The two circle boundaries of K keep their entire R >= 0 arcs.
    for (const R0 of (r === 0 ? [r] : [r,-r])) {
      const dx = center-R0, dz = -z;
      const l = Math.hypot(dx,dz);
      if (l === 0) {
        candidate(R0+c,z);
      } else {
        const tx = (dx/l)*c, tz = (dz/l)*c;
        candidate(R0+tx,z+tz);
        candidate(R0-tx,z-tz);
      }
    }
    // Both inequalities coincide on the vertical axis. Only circle/axis
    // intersections are in K there, never a nontrivial straight segment.
    if (r <= c) {
      const h = Math.sqrt((c-r)*(c+r));
      candidate(0,z-h);
      candidate(0,z+h);
    }
    if (center >= 0 && Math.hypot(center-r,z) <= c
        && Math.hypot(center+r,z) >= c) candidate(center,0);
    return {low,high};
  }

  function bBounds(lengths, p) {
    const g = normalize(lengths,p);
    const r = Math.hypot(g.p[0],g.p[1]);
    const near = meridionalExtrema(g.a,r,g.p[2],g.c,1);
    const far = meridionalExtrema(g.a,r,g.p[2],g.c,-1);
    return {
      g,r,near,far,
      fullMargin:Math.min(g.b-near.high.distance,far.low.distance-g.b),
      reachMargin:Math.min(g.b-near.low.distance,far.high.distance-g.b),
    };
  }

  function classification(full, reachable, scale, method) {
    return {
      kind: reachable < -EPS ? "NONE" : full >= -EPS ? "FULL" : "PARTIAL",
      method, margin:full*scale, reachMargin:reachable*scale,
      contact:Math.abs(full) <= EPS || Math.abs(reachable) <= EPS,
    };
  }

  function bClassify(lengths, p) {
    const {g,fullMargin,reachMargin} = bBounds(lengths,p);
    return classification(fullMargin,reachMargin,g.scale,"EXACT_IMPLICIT");
  }

  function bMeridionalHeading(g, r, [R,Z]) {
    if (!g.c) return X;
    const dz = Z-g.p[2];
    if (r <= EPS*g.c) return heading([-R,0,-dz]);
    // Reconstruct a point of the original sphere from its projected
    // meridional coordinates. dx,dy,dz are relative to the sphere center.
    const dx = ((R-r)*(R+r) + (dz-g.c)*(dz+g.c)) / (2*r);
    const dy2 = (g.c-dz)*(g.c+dz)-dx*dx;
    const dy = dy2 <= EPS*g.c*g.c ? 0 : Math.sqrt(dy2);
    return rz(heading([-dx,-dy,-dz]),Math.atan2(g.p[1],g.p[0]));
  }

  function bMissingHeading(lengths, p) {
    const {g,r,near,far,fullMargin} = bBounds(lengths,p);
    if (fullMargin >= -EPS) return null;
    for (const point of [near.high.point,far.low.point]) {
      const d = bMeridionalHeading(g,r,point);
      if (!bDirection(lengths,p,d).feasible) return d;
    }
    return null;
  }

  function bWitness(lengths, p) {
    const {g,r,near,far,reachMargin} = bBounds(lengths,p);
    if (reachMargin < -EPS) return null;
    const dLow = bMeridionalHeading(g,r,near.low.point);
    const dHigh = bMeridionalHeading(g,r,far.high.point);
    for (const d of [X,Y,Z,dLow,dHigh]) {
      const pose = bDirection(lengths,p,d);
      if (pose.feasible) return {d,...pose};
    }
    // If the two extremizers are both infeasible, continuity implies that
    // the far distance crosses b along their connecting sphere arc.
    const projection = sub(dHigh,mul(dLow,dot(dLow,dHigh)));
    const tangent = norm(projection) > EPS ? unit(projection) : perpendicular(dLow);
    let lo = 0, hi = Math.atan2(norm(projection),dot(dLow,dHigh));
    for (let i = 0; i < 60; i++) {
      const angle = (lo+hi)/2;
      const d = heading(add(mul(dLow,Math.cos(angle)),mul(tangent,Math.sin(angle))));
      const pose = bDirection(lengths,p,d);
      if (pose.feasible) return {d,...pose};
      const [x,y,z] = sub(g.p,mul(d,g.c));
      if (Math.hypot(Math.hypot(x,y)+g.a,z) < g.b) lo = angle;
      else hi = angle;
    }
    // In floating point an exact contact may be too small to recover. An
    // unavailable witness cannot convert an otherwise valid query to NONE.
    return null;
  }

  function dMargins(g) {
    const inner = Math.abs(g.a-g.b), outer = g.a+g.b;
    const low = Math.abs(g.rho-g.c), high = g.rho+g.c;
    return {
      inner,outer,low,high,
      full:Math.min(low-inner,outer-high),
      reachable:Math.min(high-inner,outer-low),
    };
  }

  function dClassify(lengths, p) {
    const g = normalize(lengths,p);
    const {full,reachable} = dMargins(g);
    return classification(full,reachable,g.scale,"ANALYTICAL_CLOSED_FORM");
  }

  function dIntervals(lengths) {
    const {a,b,c,scale} = normalize(lengths,[0,0,0]);
    const inner = Math.abs(a-b), outer = a+b;
    const reachable = [[Math.max(0,inner-c,c-outer)*scale,(outer+c)*scale]];
    const limit = outer-c;
    const full = [];
    function interval(lo, hi) {
      if (hi < lo-EPS) return;
      if (hi < lo) hi = lo = (hi+lo)/2;
      full.push([Math.max(0,lo*scale),Math.max(0,hi*scale)]);
    }
    if (inner === 0) {
      interval(0,limit);
    } else {
      interval(0,Math.min(limit,c-inner));
      interval(c+inner,limit);
    }
    return {reachable,full};
  }

  function zyz(x, y, z) {
    const radial = Math.hypot(z[0],z[1]);
    if (radial > EPS) {
      return [Math.atan2(z[1],z[0]),Math.atan2(radial,z[2]),Math.atan2(y[2],-x[2])];
    }
    const sign = z[2] < 0 ? -1 : 1;
    return [Math.atan2(sign*x[1],sign*x[0]),sign < 0 ? Math.PI : 0,0];
  }

  // Axis points O, O, O, E, W. Joint axes z, y, z, y, y in each home frame.
  function dDirection(lengths, p, requested) {
    const g = normalize(lengths,p);
    const d = heading(requested);
    const w = sub(g.p,mul(d,g.c));
    const r = norm(w);
    const {inner,outer} = dMargins(g);
    const margin = Math.min(r-inner,outer-r);
    if (margin < -EPS) return {feasible:false,q:null,singular:false,margin:margin*g.scale};
    const along = r > EPS ? unit(w) : d;
    const wCrossD = cross(along,d);
    const plane = norm(wCrossD) > EPS ? unit(wCrossD) : perpendicular(along);
    const across = cross(plane,along);
    // Triangle sine from Heron's factors remains defined at both tangencies.
    const cos = r > EPS ? clamp((r*r + (g.a-g.b)*(g.a+g.b))/(2*g.a*r)) : 1;
    const sin = r > EPS
      ? Math.sqrt(Math.max(0,(outer-r)*(outer+r)*(r-inner)*(r+inner))) / (2*g.a*r)
      : 0;
    const upper = heading(add(mul(along,cos),mul(across,sin)));
    const localZ = cross(upper,plane);
    const f = sub(w,mul(upper,g.a));
    const q4 = Math.atan2(-dot(f,localZ),dot(f,upper));
    const elbowTool = Math.atan2(-dot(d,localZ),dot(d,upper));
    const shoulder = zyz(upper,plane,localZ);
    const contact = margin <= EPS;
    const singular = contact || norm(wCrossD) <= EPS || Math.abs(Math.sin(shoulder[1])) <= EPS;
    return {
      feasible:true,q:[...shoulder,q4,elbowTool-q4],singular,contact,margin:margin*g.scale,
    };
  }

  function dMissingHeading(lengths, p) {
    const g = normalize(lengths,p);
    const radial = g.rho ? unit(g.p) : X;
    for (const d of [radial,mul(radial,-1)]) {
      if (!dDirection(lengths,p,d).feasible) return d;
    }
    return null;
  }

  function dWitness(lengths, p) {
    const g = normalize(lengths,p);
    const {inner,outer,low,high,reachable} = dMargins(g);
    if (reachable < -EPS) return null;
    const radial = g.rho ? unit(g.p) : X;
    const oppos = mul(radial,-1);
    const candidates = [radial,oppos];
    if (g.rho && g.c) {
      const r = (Math.max(inner,low)+Math.min(outer,high))/2;
      const cosine = clamp((g.rho*g.rho+g.c*g.c-r*r)/(2*g.rho*g.c));
      candidates.push(add(mul(radial,cosine),mul(perpendicular(radial),Math.sqrt(1-cosine*cosine))));
    }
    for (const d of candidates) {
      const pose = dDirection(lengths,p,d);
      if (pose.feasible) return {d,...pose};
    }
    return null;
  }

  const PointingFamiliesB = {
    direction:bDirection,classify:bClassify,witness:bWitness,missingHeading:bMissingHeading,
  };
  const PointingFamiliesD = {
    direction:dDirection,classify:dClassify,witness:dWitness,
    missingHeading:dMissingHeading,intervals:dIntervals,
  };
  Object.assign(globalThis,{PointingFamiliesB,PointingFamiliesD});
  if (typeof module !== "undefined") module.exports = {PointingFamiliesB,PointingFamiliesD};
})();
