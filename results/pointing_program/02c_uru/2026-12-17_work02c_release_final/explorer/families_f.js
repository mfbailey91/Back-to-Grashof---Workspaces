/* Family F (R-S-R): exact offset-circle feasibility and a physical ZYX lift. */
"use strict";

(() => {
  const B = globalThis.PointingFamiliesB;
  const {add, cross, dot, norm, scale, sub, unit} = globalThis.PointingFamiliesSource;
  const EPS = 64 * Number.EPSILON;
  const X = [1, 0, 0];
  const Y = [0, 1, 0];
  const Z = [0, 0, 1];

  function geometry(lengths, target) {
    const [a, b, c] = lengths;
    const radius = norm(target);
    if (lengths.length !== 3 || target.length !== 3 || !(a >= 0 && b > 0 && c >= 0)
        || !lengths.every(Number.isFinite) || !Number.isFinite(radius)) {
      throw new RangeError("Expected finite a,c >= 0, b > 0 and a finite Cartesian target");
    }
    const size = Math.max(a, b, c, radius);
    return {a:a/size, b:b/size, c:c/size, p:target.map(value => value/size), rho:radius/size, size};
  }

  function heading(vector) {
    const length = norm(vector);
    if (vector.length !== 3 || !(length > 0 && Number.isFinite(length))) {
      throw new RangeError("Expected a finite nonzero direction");
    }
    return vector.map(value => value / length);
  }

  function aroundZ([x, y, z], angle) {
    const c = Math.cos(angle), s = Math.sin(angle);
    return [c*x-s*y, s*x+c*y, z];
  }

  function perpendicular(vector) {
    const basis = [X, Y, Z].reduce((x, y) =>
      Math.abs(dot(x, vector)) < Math.abs(dot(y, vector)) ? x : y);
    return unit(cross(vector, basis));
  }

  // Stable angle from the attained distance b and its two circle extrema.
  // The factors are proportional to sin²(offset/2) and cos²(offset/2).
  function circleOffset(b, near, far) {
    const sin2 = Math.max(0, (b-near)*(b+near));
    const cos2 = Math.max(0, (far-b)*(far+b));
    return 2 * Math.atan2(Math.sqrt(sin2), Math.sqrt(cos2));
  }

  function lift(base, a, w, d) {
    // Work in the rotated base frame. Q has columns f,m,n. The hinge turns
    // f about m to d, while the three shoulder revolutes realize Q.
    const forearm = sub(aroundZ(w,-base), [a,0,0]);
    if (!norm(forearm)) return null;
    const f = heading(forearm);
    const local = aroundZ(d,-base);
    const normal = cross(f,local);
    const collinear = norm(normal) <= EPS;
    const m = collinear ? perpendicular(f) : unit(normal);
    const n = cross(f,m);
    const hinge = Math.atan2(-dot(n,local),dot(f,local));
    const horizontal = Math.hypot(f[0],f[1]);
    const pitch = Math.atan2(-f[2],horizontal);
    if (horizontal <= EPS) {
      // At pitch = s*pi/2 the orientation determines yaw - s*roll.
      // This parameter freedom is in physical R angles at a gimbal state.
      const pitchSign = f[2] < 0 ? 1 : -1;
      const yawMinusSignedRoll = Math.atan2(-m[0],m[1]);
      return {
        q:[base,yawMinusSignedRoll,pitch,0,hinge], collinear,
        zyxGimbal:true, gauge:{pitchSign,yawMinusSignedRoll},
      };
    }
    const yaw = Math.atan2(f[1],f[0]);
    const roll = Math.atan2(m[2],n[2]);
    return {
      q:[base,yaw,pitch,roll,hinge],
      alternateEuler:[base,yaw+Math.PI,Math.PI-pitch,roll+Math.PI,hinge],
      collinear, zyxGimbal:false,
    };
  }

  function direction(lengths, target, requested) {
    const g = geometry(lengths,target);
    const d = heading(requested);
    const w = sub(g.p,scale(d,g.c));
    const r = Math.hypot(w[0],w[1]);
    const near = Math.hypot(r-g.a,w[2]);
    const far = Math.hypot(r+g.a,w[2]);
    const margin = Math.min(g.b-near,far-g.b);
    if (margin < -EPS || far === 0) {
      return {feasible:false,q:null,singular:false,contact:false,margin:margin*g.size,assemblies:[]};
    }
    const baseFree = !g.a || !r;
    const azimuth = Math.atan2(w[1],w[0]);
    const offset = baseFree ? 0 : circleOffset(g.b,near,far);
    const bases = baseFree ? [0] : [azimuth + offset];
    if (!baseFree && offset !== 0 && offset !== Math.PI) bases.push(azimuth - offset);
    const assemblies = bases.map(base => lift(base,g.a,w,d)).filter(Boolean);
    const first = assemblies[0];
    const contact = margin <= EPS;
    return {
      feasible:true, q:first?.q ?? null, contact, margin:margin*g.size, baseFree, assemblies,
      zyxGimbal:first?.zyxGimbal ?? false,
      singular:contact || baseFree || !first || first.collinear || first.zyxGimbal,
    };
  }

  function centeredBounds(g) {
    const low = Math.abs(g.rho-g.c), high = g.rho+g.c;
    const full = Math.min(low-g.b,g.b-high);
    const reach = Math.min(g.b-low,high-g.b);
    return {low,high,full,reach};
  }

  function classify(lengths, target) {
    // The positive-offset scalar problem is identical for B and F.
    if (lengths[0] !== 0) return B.classify(lengths,target);
    const g = geometry(lengths,target);
    const {full,reach} = centeredBounds(g);
    // The common-center alternate grouping has a spherical, zero-thickness
    // wrist surface. Full at a singleton or a sphere requires exact collapse
    // of the radii; tolerances only apply to distance contact.
    const complete = (lengths[2] === 0 || target.every(x => x === 0)) && full >= -EPS;
    return {
      kind:reach < -EPS ? "NONE" : complete ? "FULL" : "PARTIAL",
      method:"ANALYTICAL_CLOSED_FORM", margin:full*g.size, reachMargin:reach*g.size,
      contact:Math.abs(full) <= EPS || Math.abs(reach) <= EPS,
    };
  }

  function witness(lengths, target) {
    if (lengths[0] !== 0) {
      // B supplies only the heading. Its physical pose is never reused.
      const seed = B.witness(lengths,target);
      if (!seed) return null;
      const pose = direction(lengths,target,seed.d);
      return pose.q ? {d:seed.d,...pose} : null;
    }
    const g = geometry(lengths,target);
    const {low,high,reach} = centeredBounds(g);
    if (reach < -EPS) return null;
    const radial = g.rho ? heading(g.p) : X;
    const offset = circleOffset(g.b,low,high);
    const d = heading(add(scale(radial,Math.cos(offset)),scale(perpendicular(radial),Math.sin(offset))));
    const pose = direction(lengths,target,d);
    return pose.q ? {d,...pose} : null;
  }

  function missingHeading(lengths, target) {
    if (lengths[0] !== 0) return B.missingHeading(lengths,target);
    const g = geometry(lengths,target);
    const radial = g.rho ? heading(g.p) : X;
    for (const d of [radial,scale(radial,-1)]) {
      if (!direction(lengths,target,d).feasible) return d;
    }
    return null;
  }

  const PointingFamiliesF = {direction,classify,witness,missingHeading};
  globalThis.PointingFamiliesF = PointingFamiliesF;
  if (typeof module !== "undefined") module.exports = {PointingFamiliesF};
})();
