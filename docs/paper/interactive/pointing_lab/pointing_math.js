/* Exact structured 5R shell and source-arm model. All analytical angles are radians. */
"use strict";

const PointingMath = (() => {
  const TAU = 2 * Math.PI;
  const EPS = 64 * Number.EPSILON;
  const add = (a, b) => a.map((x, i) => x + b[i]);
  const sub = (a, b) => a.map((x, i) => x - b[i]);
  const mul = (a, s) => a.map(x => s * x);
  const norm = a => Math.hypot(...a);
  const wrap = a => ((a % TAU) + TAU) % TAU;
  const clamp = (x, low, high) => Math.max(low, Math.min(high, x));

  function direction(lambda, beta) {
    const radial = Math.sin(beta);
    return [Math.cos(lambda) * radial, Math.sin(lambda) * radial, Math.cos(beta)];
  }

  function polar(d, previousAzimuth = 0) {
    const projected = Math.hypot(d[0], d[1]);
    return [Math.atan2(projected, d[2]),
      projected <= EPS ? previousAzimuth : Math.atan2(d[1], d[0])];
  }

  function shell(a, b, c, p, d) {
    const W = sub(p, mul(d, c));
    const L = norm(W);
    const inner = Math.abs(a - b);
    const outer = a + b;
    const tol = EPS * Math.max(outer, c, norm(p));
    return { W, L, inner, outer, tol, feasible: L >= inner - tol && L <= outer + tol,
      contact: Math.abs(L - inner) <= tol || Math.abs(L - outer) <= tol };
  }

  function radialCoverage(a, b, c, p) {
    const rho = norm(p);
    const min = Math.abs(rho - c);
    const max = rho + c;
    const inner = Math.abs(a - b);
    const outer = a + b;
    const tol = EPS * Math.max(outer, max);
    if (min >= inner - tol && max <= outer + tol) return "full";
    return max < inner - tol || min > outer + tol ? "none" : "partial";
  }

  function circleCoverage(a, b, c, p, lambda) {
    const inner = Math.abs(a - b);
    const outer = a + b;
    // Work in characteristic-length units. The perpendicular component and
    // differences of radii remain accurate near folds and tangencies.
    const scale = Math.max(outer, c, norm(p));
    const [x, y, z] = p.map(value => value / scale);
    const t = c / scale;
    const lo = inner / scale;
    const hi = outer / scale;
    const cos = Math.cos(lambda);
    const sin = Math.sin(lambda);
    const k = x * cos + y * sin;
    const R = Math.hypot(k, z);
    const perp = -x * sin + y * cos;
    const rmin = Math.hypot(R - t, perp);
    const rmax = Math.hypot(R + t, perp);
    const feasible = r => r >= lo - EPS && r <= hi + EPS;
    const contact = r => Math.abs(r - lo) <= EPS || Math.abs(r - hi) <= EPS;
    const full = feasible(rmin) && feasible(rmax);
    const none = rmax < lo - EPS || rmin > hi + EPS;
    const build = (status, intervals, contacts = [], singletons = [], constantContact = false) => {
      const measure = intervals.reduce((sum, pair) => sum + pair[1] - pair[0], 0);
      return { status, intervals, contacts, singletons, measure, fraction: measure / TAU,
        constantContact, wristRange: [rmin * scale, rmax * scale] };
    };
    if (t === 0 || R <= EPS * Math.hypot(x, y, z) || rmax - rmin <= EPS) {
      const radius = rmin + (rmax-rmin)/2;
      return feasible(radius)
        ? build("full", [[0, TAU]], [], [], contact(radius))
        : build("none", []);
    }
    if (none) return build("none", []);

    const center = Math.atan2(k, z);
    const roots = [];
    for (const boundary of [lo, hi]) {
      if (boundary < rmin - EPS || boundary > rmax + EPS) continue;
      if (Math.abs(boundary - rmin) <= EPS) roots.push(wrap(center));
      else if (Math.abs(boundary - rmax) <= EPS) roots.push(wrap(center + Math.PI));
      else {
        // sin²((beta-center)/2) = (boundary²-rmin²)/(4*c*R).
        const value = (boundary - rmin) * (boundary + rmin) / (4 * t * R);
        if (value < -EPS || value > 1 + EPS) throw new Error("Inconsistent circle boundary");
        const half = 2 * Math.asin(Math.sqrt(clamp(value, 0, 1)));
        roots.push(wrap(center - half), wrap(center + half));
      }
    }
    const unique = values => values.sort((x1, x2) => x1 - x2)
      .filter((value, i, sorted) => i === 0 || value - sorted[i - 1] > EPS);
    const contacts = unique(roots.map(root => root < EPS || TAU - root < EPS ? 0 : root));
    if (full) return build("full", [[0, TAU]], contacts);
    const breaks = unique([0, ...contacts, TAU]);
    const pieces = [];
    const wrist = beta => {
      const d = direction(lambda, beta);
      return Math.hypot(x - t*d[0], y - t*d[1], z - t*d[2]);
    };
    for (let i = 1; i < breaks.length; i++) {
      const left = breaks[i - 1], right = breaks[i];
      if (!feasible(wrist((left + right) / 2))) continue;
      const previous = pieces[pieces.length - 1];
      if (previous && previous[1] === left) previous[1] = right;
      else pieces.push([left, right]);
    }
    const singletons = contacts.filter(root => !pieces.some(([left, right]) =>
      (root >= left && root <= right) || (root === 0 && right === TAU)));
    return build("partial", pieces, contacts, singletons);
  }

  function contains(result, beta) {
    const b = wrap(beta);
    return result.intervals.some(([lo, hi]) => (b >= lo - EPS && b <= hi + EPS)
        || (b <= EPS && TAU - hi <= EPS))
      || result.singletons.some(point => Math.min(Math.abs(point-b), TAU-Math.abs(point-b)) <= EPS);
  }

  const ry = ([x,y,z], q) => [Math.cos(q)*x + Math.sin(q)*z, y, -Math.sin(q)*x + Math.cos(q)*z];
  const rz = ([x,y,z], q) => [Math.cos(q)*x - Math.sin(q)*y, Math.sin(q)*x + Math.cos(q)*y, z];

  function sourceKinematics(a, b, c, [q1,q2,q3,q4,q5], withFrames) {
    // Same home axes as build_positive_control_arm: shoulder z/y, elbow y,
    // wrist z/y, home pointing +x. Apply the local rotations right-to-left.
    const proximal = v => rz(ry(v, q2+q3), q1);
    const E = rz(ry([a,0,0], q2), q1);
    const W = add(E, proximal([b,0,0]));
    const d = proximal(rz(ry([1,0,0], q5), q4));
    const result = { E, W, P: add(W, mul(d,c)), d };
    if (withFrames) {
      const O = [0,0,0];
      const yaw = v => rz(v,q1);
      const shoulder = v => yaw(ry(v,q2));
      const wrist = v => proximal(rz(v,q4));
      const frames = [v => v, yaw, shoulder, proximal, wrist, v => wrist(ry(v,q5))];
      const world = [[1,0,0],[0,1,0],[0,0,1]];
      const anchors = [O,O,E,W,W];
      const homeAxis = [2,1,1,2,1];
      result.joints = anchors.map((anchor,i) => ({
        anchor, axis: frames[i](world[homeAxis[i]]),
        upstreamBasis: world.map(frames[i]), basis: world.map(frames[i+1]),
      }));
    }
    return result;
  }

  const sourceFK = (a,b,c,q) => sourceKinematics(a,b,c,q,false);
  const sourceFrames = (a,b,c,q) => sourceKinematics(a,b,c,q,true);

  function pose(a,b,c,p,d) {
    const candidate = shell(a,b,c,p,d);
    if (!candidate.feasible) return {...candidate, valid: false};
    const [x,y,z] = candidate.W;
    const h = Math.hypot(x,y);
    const R = candidate.L;
    const q1 = h <= candidate.tol ? 0 : Math.atan2(y,x);
    const s = a+b;
    const lo = Math.abs(a-b);
    const factor = [s-R,s+R,R-lo,R+lo].reduce((product,f) => product * Math.max(f,0), 1);
    const q3 = Math.atan2(Math.sqrt(factor), R*R-a*a-b*b);
    const folded = R <= candidate.tol && lo <= candidate.tol;
    const q2 = folded ? 0 : Math.atan2(-z,h) - Math.atan2(b*Math.sin(q3),a+b*Math.cos(q3));
    const local = ry(rz(d,-q1),-q2-q3);
    const wristProjection = Math.hypot(local[0],local[1]);
    const q4 = wristProjection <= EPS ? 0 : Math.atan2(local[1],local[0]);
    const q5 = Math.atan2(-local[2],wristProjection);
    const jointAngles = [q1,q2,q3,q4,q5];
    const fk = sourceFK(a,b,c,jointAngles);
    const positionError = norm(sub(fk.P,p));
    const pointingError = norm(sub(fk.d,d));
    return {...candidate,...fk,jointAngles,positionError,pointingError,
      singular: folded || candidate.contact || wristProjection <= EPS || h <= candidate.tol,
      valid: positionError <= 1e-10*Math.max(s,c,norm(p)) && pointingError <= 1e-10 };
  }

  // These ordered contrasts use physical a,b,c and then virtual ground rho.
  // The exact affine intersection uses the same forms with integer numerators.
  const uForm = (a,b,c,r) => a+b-c-r;
  const vForm = (a,b,c,r) => a-b+c-r;
  const wForm = (a,b,c,r) => a-b-c+r;
  function atlasMembership(a,b,c,r) {
    const total = a+b+c+r;
    if (!(a>0 && b>0 && c>=0 && r>=0 && Number.isFinite(total))) return 0;
    if (Math.max(a,b,c,r)/total > .5+EPS) return 0;
    const u = uForm(a,b,c,r)/total, v = vForm(a,b,c,r)/total, w = wForm(a,b,c,r)/total;
    return u>=-EPS && Math.min(v,w)<=EPS && Math.max(v,w)>=-EPS ? 3 : 1;
  }

  function atlas(a,b,c,r) {
    const total = a+b+c+r;
    const x = [a,b,c,r].map(length => length/total);
    const u = uForm(a,b,c,r)/total, v = vForm(a,b,c,r)/total, w = wForm(a,b,c,r)/total;
    const membership = atlasMembership(a,b,c,r);
    const assembly = Boolean(membership & 1), full = Boolean(membership & 2);
    const ordered = [...x].sort((left,right) => left-right);
    const grashofMargin = ordered[1]+ordered[2]-ordered[0]-ordered[3];
    return {x,u,v,w,assembly,full,origin:r===0,
      assemblyBoundary:assembly && Math.abs(ordered[3]-.5)<=EPS,
      taskEquality:full && [u,v,w].some(value => Math.abs(value)<=EPS),
      grashof:!assembly ? "unassemblable" : Math.abs(grashofMargin)<=EPS
        ? "equality" : grashofMargin>0 ? "strict" : "non-grashof"};
  }

  function decimalParts(value) {
    // Slider numbers use their shortest round-trip decimal representation.
    // Frozen decimal strings go through without a binary conversion.
    const match = String(value).match(/^(\d+)(?:\.(\d*))?(?:e([+-]?\d+))?$/i);
    if (!match || !Number.isFinite(Number(value))) {
      throw new RangeError("Expected finite nonnegative decimal lengths");
    }
    const fraction = match[2] || "";
    return [BigInt(match[1]+fraction), Number(match[3] || 0)-fraction.length];
  }

  function workspaceIntervals(a,b,c) {
    const parts = [a,b,c].map(decimalParts);
    const power = Math.min(...parts.map(([,exp]) => exp));
    const lengths = parts.map(([n,exp]) => n*10n**BigInt(exp-power));
    const [A,B,C] = lengths, total = A+B+C;
    if (A<=0n || B<=0n) throw new RangeError("Proximal lengths must be positive");
    const home = [A,B,C,0n], end = [0n,0n,0n,total];
    const // eta = n/d. Each form below is affine in eta.
      assemblyPlanes = home.flatMap((_,i) => [
        x => x[i], x => 2n*x[i]-total,
      ]);
    const forms = [...assemblyPlanes, ...[uForm,vForm,wForm].map(form => x => form(...x))];
    const breaks = [[0n,1n],[1n,1n]];
    for (const form of forms) {
      let n = form(home), d = n-form(end);
      if (d<0n) { n=-n; d=-d; }
      if (n>0n && n<d) breaks.push([n,d]);
    }
    const compare = ([n,d],[m,e]) => n*e-m*d;
    breaks.sort((left,right) => Math.sign(Number(compare(left,right))));
    const knots = breaks.filter((value,i) => !i || compare(value,breaks[i-1])!==0n);
    const membership = ([n,d]) => {
      const r = total*n;
      const x = lengths.map(value => value*(d-n)).concat(r);
      if (x.some(value => value<0n || 2n*value>total*d)) return 0;
      const u = uForm(...x), v = vForm(...x), w = wForm(...x);
      return u>=0n && ((v<=0n && w>=0n) || (v>=0n && w<=0n)) ? 3 : 1;
    };
    const cells = [[],[]];
    function accept(bits,lo,hi) {
      cells.forEach((intervals,i) => {
        if (!(bits & (1 << i))) return;
        const previous = intervals[intervals.length-1];
        if (previous && compare(previous[1],lo)===0n) previous[1] = hi;
        else intervals.push([lo,hi]);
      });
    }
    knots.forEach((left,i) => {
      accept(membership(left),left,left);
      const right = knots[i+1];
      if (right) {
        const [n,d] = left, [m,e] = right;
        accept(membership([n*e+m*d,2n*d*e]),left,right);
      }
    });
    // Invert eta and round the rational radius only at the API boundary.
    function radius([n,d]) {
      const a = total*n, b = d-n;
      const whole = a/b, remainder = a%b;
      if (!remainder) return Number(`${whole}e${power}`);
      const digits = 24 + Math.max(0,b.toString().length-a.toString().length);
      return Number(`${a*10n**BigInt(digits)/b}e${power-digits}`);
    }
    const [reachable,full] = cells.map(intervals => intervals.map(pair => pair.map(radius)));
    return {reachable,full};
  }

  function radialIntervals(a,b,c) {
    const maximum = a+b-c;
    const gap = Math.abs(a-b);
    const tol = EPS*Math.max(a+b,c);
    if (maximum < -tol) return [];
    const intervals = [];
    const innerEnd = Math.min(c-gap,maximum);
    if (innerEnd >= -tol) intervals.push([0,Math.max(0,innerEnd)]);
    const outerStart = c+gap;
    if (outerStart <= maximum+tol) intervals.push([outerStart,Math.max(outerStart,maximum)]);
    if (intervals.length===2 && intervals[0][1]+tol>=intervals[1][0]) {
      return [[0,intervals[1][1]]];
    }
    return intervals;
  }

  return { TAU, EPS, direction, polar, shell, radialCoverage, circleCoverage, contains,
    sourceFK, sourceFrames, pose, atlas, atlasMembership, workspaceIntervals, radialIntervals };
})();

if (typeof module !== "undefined") module.exports = PointingMath;
