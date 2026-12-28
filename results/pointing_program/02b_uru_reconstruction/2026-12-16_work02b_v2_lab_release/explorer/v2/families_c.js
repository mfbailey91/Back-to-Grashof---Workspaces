/* U-U-R analytical direction test and independent FK witness check. */
(() => {
  "use strict";

  const polyTol = 64 * Number.EPSILON;
  const geometryTol = 2e-12;
  const fkTol = 2e-10;
  const dot = (a, b) => a.reduce((sum, x, i) => sum + x * b[i], 0);
  const cross = (a, b) => [
    a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]
  ];
  const norm = (v) => Math.hypot(...v);
  const mul = (v, s) => v.map((x) => x * s);
  const sub = (a, b) => a.map((x, i) => x - b[i]);
  const azimuth = (v) => Math.atan2(v[1], v[0]);
  const pitch = (v) => Math.atan2(-v[2], v[0]);
  const zhat = [0, 0, 1];
  const xhat = [1, 0, 0];

  function geometry(lengths, p) {
    if (p.length !== 3 || lengths.length !== 3 ||
        ![...lengths, ...p].every(Number.isFinite) ||
        lengths[0] <= 0 || lengths[1] <= 0 || lengths[2] < 0) {
      throw new RangeError("Family C expects finite a,b > 0, c ≥ 0 and a Cartesian target");
    }
    const scale = Math.max(...lengths, ...p.map(Math.abs));
    return [lengths.map((x) => x / scale), p.map((x) => x / scale)];
  }

  function armAngles(a, b, wrist, d, u) {
    const forearm = sub(wrist, mul(u, a)).map((x) => x / b);
    let normal = cross(forearm, d);
    const horizontal = Math.hypot(u[0], u[1]);
    const vertical = horizontal < geometryTol;
    let q1 = azimuth(u);
    const q2 = vertical ? (u[2] > 0 ? -Math.PI / 2 : Math.PI / 2) :
      Math.atan2(-u[2], horizontal);
    if (vertical) {
      const n = cross(zhat, normal);
      q1 = norm(n) > geometryTol ? azimuth(n) : 0;
      if (q2 < 0) q1 += Math.PI;
    }
    const c1 = Math.cos(q1), s1 = Math.sin(q1), c2 = Math.cos(q2), s2 = Math.sin(q2);
    const shoulder = [[c1 * c2, s1 * c2, -s2], [-s1, c1, 0], [c1 * s2, s1 * s2, c2]];
    if (norm(normal) <= polyTol) {
      normal = cross(shoulder[2], forearm);
      if (norm(normal) <= polyTol) normal = shoulder[1];
    }
    const q3 = Math.atan2(-dot(shoulder[0], normal), dot(shoulder[1], normal));
    const x3 = shoulder[0].map((value, i) =>
      Math.cos(q3) * value + Math.sin(q3) * shoulder[1][i]);
    const toForearm = (v) => [dot(x3, v), 0, dot(shoulder[2], v)];
    const q4 = pitch(toForearm(forearm));
    return { q: [q1, q2, q3, q4, pitch(toForearm(d)) - q4], vertical };
  }

  function trig(a, wrist, d, center, e1, e2) {
    const normal = cross(wrist, d);
    const z0 = center[2], z1 = e1[2], z2 = e2[2];
    const n1 = dot(normal, e1), n2 = dot(normal, e2);
    return [
      normal[2] - a * cross(center, d)[2] - (z1 * n1 + z2 * n2) / 2,
      -a * cross(e1, d)[2] - z0 * n1,
      -a * cross(e2, d)[2] - z0 * n2,
      -(z1 * n1 - z2 * n2) / 2,
      -(z1 * n2 + z2 * n1) / 2
    ];
  }

  function polynomial(c, x) {
    return c.reduceRight((sum, v) => sum * x + v, 0);
  }

  function partitions(p) {
    return [...new Set([-1, ...roots(p.slice(1).map((x, i) => x * (i + 1))), 1])]
      .sort((a, b) => a - b);
  }

  function roots(c) {
    while (c.length > 0 && c[c.length - 1] === 0) c.pop();
    if (c.length < 2) return [];
    const scale = Math.max(...c.map(Math.abs));
    const p = c.map((x) => x / scale);
    const pieces = partitions(p);
    const candidates = pieces.filter((x) => Math.abs(polynomial(p, x)) <= polyTol);
    for (let i = 0; i < pieces.length - 1; i++) {
      let left = pieces[i], right = pieces[i + 1];
      const fl = polynomial(p, left), fr = polynomial(p, right);
      if (!((fl < 0 && fr > 0) || (fl > 0 && fr < 0))) continue;
      for (let iteration = 0; iteration < 55; iteration++) {
        const m = (left + right) / 2, fm = polynomial(p, m);
        if (fm === 0) {
          left = right = m;
          break;
        }
        if ((fm < 0) === (fl < 0)) left = m;
        else right = m;
      }
      candidates.push((left + right) / 2);
    }
    return candidates;
  }

  function quartic(c0, c1, s1, c2, s2) {
    return [c0 + c1 + c2, 2 * s1 + 4 * s2, 2 * c0 - 6 * c2, 2 * s1 - 4 * s2, c0 - c1 + c2];
  }

  function angleCandidates(terms) {
    if (Math.max(...terms.map(Math.abs)) <= polyTol) return [0, Math.PI / 2, Math.PI, -Math.PI / 2];
    const [c0, c1, s1, c2, s2] = terms;
    const polys = [quartic(...terms), quartic(c0, -c1, -s1, c2, s2)];
    const angles = polys.flatMap((poly, i) =>
      roots(poly.slice()).map((x) => i * Math.PI + 2 * Math.atan(x)));
    if (angles.length > 0) return angles;
    const unresolved = polys.some((poly) =>
      partitions(poly).some((x) => Math.abs(polynomial(poly, x)) <= 4 * geometryTol));
    return unresolved ? null : [];
  }

  function direction(lengths, p, d) {
    const [scaled, target] = geometry(lengths, p), [a, b, c] = scaled;
    const dn = norm(d);
    if (d.length !== 3 || !Number.isFinite(dn) || Math.abs(dn - 1) > geometryTol) {
      throw new RangeError("Family C expects a unit pointing vector");
    }
    const pointing = mul(d, 1 / dn);
    const wrist = sub(target, mul(pointing, c));
    const rho = norm(wrist), delta = Math.abs(a - b);
    if (rho < delta - geometryTol || rho > a + b + geometryTol) {
      return { feasible: false, q: null, singular: false };
    }
    const singular = rho <= geometryTol || Math.abs(rho - delta) <= geometryTol ||
      Math.abs(rho - a - b) <= geometryTol;
    if (rho < delta || rho > a + b) return { feasible: null, q: null, singular: true };
    let candidates;
    if (rho === 0) {
      candidates = a === b ? [pointing] : [];
    } else {
      const axis = wrist.map((x) => x / rho);
      const h = Math.max(-1, Math.min(1, (rho + (a - b) * (a + b) / rho) / (2 * a)));
      const meridian = cross(axis, Math.abs(axis[2]) < 0.8 ? zhat : xhat);
      const e1 = mul(meridian, Math.sqrt(Math.max(0, 1 - h * h)) / norm(meridian));
      const e2 = cross(axis, e1);
      const center = mul(axis, h);
      const angles = angleCandidates(trig(a, wrist, pointing, center, e1, e2));
      if (angles === null) return { feasible: null, q: null, singular };
      candidates = angles.map((angle) => center.map((x, i) =>
        x + Math.cos(angle) * e1[i] + Math.sin(angle) * e2[i]));
    }
    for (const u of candidates) {
      const { q, vertical } = armAngles(a, b, wrist, pointing, u);
      const pose = globalThis.PointingFamiliesSource.fk("C", scaled, q);
      if (norm(sub(pose.position, target)) <= fkTol &&
          norm(sub(pose.direction, pointing)) <= fkTol) {
        return { feasible: true, q, singular: singular || vertical };
      }
    }
    return { feasible: candidates.length > 0 || singular ? null : false, q: null, singular };
  }

  function inner(a, b, c, rho) {
    const low = c - rho, high = c + rho;
    if (low < Math.abs(a - b) || high > a + b) return null;
    if (a === b) return 2 * a * c - rho * rho - c * c - 2 * Math.abs(a - c) * rho;
    if (low === 0) return null;
    const projection = (w) => Math.abs(w + (b - a) * (b + a) / w) / (2 * b);
    return low / high - Math.max(projection(low), projection(high));
  }

  function missing(a, c, r, z) {
    const wrist2 = r * r + c * c + 1.6 * r * c + z * z;
    if (wrist2 > (2 * a) ** 2) return Math.sqrt(wrist2) - 2 * a;
    const circle = Math.sqrt(Math.max(0, 1 - wrist2 / (2 * a) ** 2));
    const height = Math.abs(z);
    return 0.3 * r - a * circle - (height / (2 * a) + circle) * circle * (0.6 * r + height);
  }

  function classify(lengths, p) {
    const [[a, b, c], target] = geometry(lengths, p);
    const r = Math.hypot(target[0], target[1]), z = target[2], rho = Math.hypot(r, z);
    const total = a + b + c;
    const reach = Math.min(total - rho, rho - Math.max(0, 2 * Math.max(a, b, c) - total));
    const full = Math.min(a + b - c - rho, Math.abs(rho - c) - Math.abs(a - b));
    if (reach < -geometryTol) return { kind: "NONE", method: "ANALYTICAL_CLOSED_FORM", margin: -reach };
    if (reach < 0) return { kind: "UNKNOWN", method: "UNKNOWN" };
    if (full < -geometryTol) return { kind: "PARTIAL", method: "ANALYTICAL_CLOSED_FORM", margin: -full };
    if (r === 0 && full >= 0) return { kind: "FULL", method: "ANALYTICAL_CLOSED_FORM", margin: full };
    const margin = inner(a, b, c, rho);
    if (margin !== null && margin >= 0) {
      return { kind: "FULL", method: "CERTIFIED_BOUND", margin: Math.min(margin, Math.max(0, full)) };
    }
    if (a === b && c > 0) {
      const bound = missing(a, c, r, z);
      if (bound > geometryTol) return { kind: "PARTIAL", method: "CERTIFIED_BOUND", margin: bound };
    }
    return { kind: "UNKNOWN", method: "UNKNOWN" };
  }

  globalThis.PointingFamiliesC = Object.freeze({ direction, classify });
})();
