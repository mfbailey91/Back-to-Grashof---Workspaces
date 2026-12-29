/* 02H.0 point packet writer. The frozen classifier and inverse stay separate. */
"use strict";
(function(root) {
  const A = root.UruAnalysis;
  const Inverse = root.UruInverse;
  const Graphics = root.UruGraphics;
  const STOP = [[-170, 170], [-90, 90], [-135, 135], [-180, 180], [-120, 120], [-360, 360]];
  const SCHEMA = "uru.02h.point.v1";
  const DEG = 180 / Math.PI;
  const TOLERANCE = 2e-10;
  const SQUARE = value => value * value;
  const wrap = angle => angle > 180 ? angle - 360 : angle < -180 ? angle + 360 : angle;

  function reduced(n, d) {
    let left = n < 0n ? -n : n, right = d;
    while (right) [left, right] = [right, left % right];
    return A.canonical([n / left, d / left]);
  }

  function exactGeometry(p, lengths, chart) {
    // Keep authored coordinates, the two polar radii, and the meridian
    // guard in a common integer scale. Do not decide equality through sqrt.
    const terms = [...p, ...lengths];
    const scale = terms.reduce((denominator, [, d]) => denominator * d, 1n);
    const [x, y, z, a, b, c] = terms.map(([n, d]) => n * (scale / d));
    const h2 = SQUARE(x) + SQUARE(y);
    const r2 = h2 + SQUARE(z);
    const height = (z < 0n ? -z : z) - a;
    const polar2 = h2 + SQUARE(height);
    const radiusSlack = SQUARE(a + b + c) - r2;
    const fullSlack = SQUARE(a + b - c) - r2;
    const capOuter = SQUARE(b + c) - polar2;
    const capInner = polar2 - SQUARE(b - c);
    const hasArc = polar2 > 0n && (height >= 0n || polar2 >= 2n * SQUARE(height));
    const capAdmits = hasArc && capOuter >= 0n && capInner >= 0n;
    const signs = z === 0n ? [1, -1] : z < 0n ? [-1] : [1];
    const [sn, sd] = A.evidenceExact(chart.sin[0]);
    const [cn, cd] = A.evidenceExact(chart.cos[1]);
    const yMagnitude = y < 0n ? -y : y;
    const sideExcluded = x < 0n && -x * sn * cd - yMagnitude * cn * sd > c * sd * cd;
    // When the outward square comparison excludes the cap, also rule out
    // all other meridian candidates before replacing an inconclusive rounded
    // result. The join's horizontal coordinate is <= b, and the folded
    // radius is < a in this ordered-length scope. The two horizontal bounds
    // exclude both the join and the axial segment.
    const rearExterior = capOuter < 0n && sideExcluded && h2 > SQUARE(b + c) && r2 > SQUARE(a + c);

    const activeFeatures = [];
    if (radiusSlack === 0n) activeFeatures.push("outer-reach-contact");
    if (fullSlack === 0n) activeFeatures.push("outer-full-contact");
    if (hasArc) {
      for (const sign of signs) activeFeatures.push(sign > 0 ? "positive-cap-arc" : "negative-cap-arc");
      if (capOuter === 0n) activeFeatures.push("cap-outer-contact");
      if (capInner === 0n) activeFeatures.push("cap-inner-contact");
    }
    const slacks = [["outer-reach", radiusSlack], ["outer-full", fullSlack]];
    if (hasArc) slacks.push(["cap-inner", capInner], ["cap-outer", capOuter]);
    const clearance = slacks.map(([feature, slack]) => {
      const value = reduced(slack, SQUARE(scale));
      return {feature, quantity: "squared-radius-slack", units: "model^2", enclosure: [value, value]};
    });
    return {capAdmits, rearExterior, capOuterContact: capAdmits && capOuter === 0n, signs,
      activeFeatures: activeFeatures.sort(), clearance};
  }

  function unit(vector) {
    const norm = Math.hypot(...vector);
    return norm > 0 && Number.isFinite(norm) ? vector.map(value => value / norm) : null;
  }

  function witness(lengths, p, geometry, stops) {
    function verified(angles, direction) {
      if (!angles.every((q, i) => stops[i][0] <= q && q <= stops[i][1])) return null;
      const {tip, tool_axis: axis} = Graphics.fk(lengths, angles);
      const delta = (u, v) => Math.hypot(...u.map((value, i) => value - v[i]));
      if (delta(tip, p) > TOLERANCE * lengths.reduce((a, b) => a + b, 0)
          || delta(axis, direction) > TOLERANCE) return null;
      return {q_deg: angles, direction, tip, axis};
    }

    function solve(direction) {
      // The inherited inverse checks both shoulder sheets, both elbow signs,
      // both wrist sheets and periodic lifts in the literal closed domains.
      const hit = Inverse.solve(lengths, p, direction, stops.slice(0, 5));
      return hit.status === "YES" ? verified([...hit.q.map(q => q * DEG), 0], direction) : null;
    }

    const horizontal = Math.hypot(p[0], p[1]);
    const radial = unit(p);
    if (radial) {
      const straight = [Math.atan2(p[1], p[0]) * DEG, -Math.atan2(p[2], horizontal) * DEG, 0, 0, 0, 0];
      const direct = verified(straight, radial);
      if (direct) return direct;
    }
    if (geometry.capAdmits) {
      for (const sign of geometry.signs) {
        const direction = unit([p[0], p[1], p[2] - sign * lengths[0]]);
        if (!direction) continue;
        if (geometry.capOuterContact) {
          // At exact outer polar contact, place the shoulder at its closed
          // pitch stop and align the two distal links with the cap radius.
          const pitch = -sign * 90;
          const h = Math.hypot(direction[0], direction[1]);
          const bearing = h ? Math.atan2(direction[1], direction[0]) * DEG : 0;
          for (const sheet of [1, -1]) {
            const yaw = wrap(bearing + (sheet < 0 ? 180 : 0));
            const elbow = wrap(Math.atan2(-direction[2], sheet * h) * DEG - pitch);
            const contact = verified([yaw, pitch, elbow, 0, 0, 0], direction);
            if (contact) return contact;
          }
        }
        const cap = solve(direction);
        if (cap) return cap;
      }
    }

    // In the rear yaw gap, intersect the radius-c wrist sphere with the
    // nearer closed sagittal plane. The two radial extremes on that circle
    // give constructive wrist candidates even when the heading cone is tiny.
    // A candidate still has to pass the inverse, all stops and FK.
    const c = lengths[2];
    const yawGap = (180 - stops[0][1]) / DEG;
    const normal = [-Math.sin(yawGap), (p[1] < 0 ? 1 : -1) * Math.cos(yawGap), 0];
    const side = p[0] * normal[0] + p[1] * normal[1];
    if (side > 0 && side <= c) {
      const along = unit(p.map((value, i) => value - side * normal[i]));
      const span = Math.sqrt((c - side) * (c + side));
      if (along) {
        for (const sign of [-1, 1]) {
          const direction = unit(normal.map((value, i) => side * value + sign * span * along[i]));
          const hit = solve(direction);
          if (hit) return hit;
        }
      }
    }

    const directions = [[-1, 0, 0], [1, 0, 0], [0, 1, 0], [0, -1, 0], [0, 0, 1], [0, 0, -1]];
    if (radial) directions.unshift(radial, radial.map(value => -value));
    for (let i = 0; i < 64; i++) {
      const z = 1 - 2 * (i + .5) / 64;
      const phi = i * Math.PI * (3 - Math.sqrt(5));
      const r = Math.sqrt(1 - SQUARE(z));
      directions.push([r * Math.cos(phi), r * Math.sin(phi), z]);
    }
    for (const direction of directions) {
      const hit = solve(unit(direction));
      if (hit) return hit;
    }
    return null;
  }

  function inspect(row, values) {
    if (!Array.isArray(values) || values.length !== 3 || row.chart?.kind !== "typical90"
        || JSON.stringify(row.physical?.stops_deg) !== JSON.stringify(STOP)
        || row.physical.family !== "A" || JSON.stringify(row.physical.axes) !== '["Z","Y","Y","Z","Y","X"]'
        || JSON.stringify(row.physical.slots) !== "[0,0,1,2,2,3]"
        || row.physical.task !== "tip + unit tool axis, roll free"
        || row.physical.flange !== "coaxial with local +X at the tip, no lateral offset")
      throw Error("Use three coordinates with the admitted Family A Typical90 mechanism.");
    const canonical = values.map(A.exact);
    const tip = canonical.map(A.canonical);
    const p = canonical.map(A.number);
    if (canonical.some(([n, d]) => n < -1000000n * d || n > 1000000n * d))
      throw Error("Coordinates exceed the admitted point domain.");
    const exactLengths = row.physical.abc.map(A.exact);
    if (JSON.stringify(exactLengths.map(A.canonical)) !== JSON.stringify(row.chart.abc))
      throw Error("The analytical chart changed the ordered physical lengths.");
    const lengths = exactLengths.map(A.number);
    const [a, b, c] = lengths;
    if (!(a >= b && b > c && c > 0)) throw Error("The signed cap scope is not admitted.");
    const geometry = exactGeometry(canonical, exactLengths, row.chart);
    const grades = A.rangeDecision(row.chart, values);
    const reach = geometry.capAdmits ? "YES" : geometry.rearExterior ? "NO" : grades.reach;
    const fullPointing = grades.full;
    const block = row.blocked.find(record => record.tip.every((value, i) => value === tip[i])) ?? null;
    if (fullPointing === "YES" && (reach === "NO" || block))
      throw Error("Analytical full pointing conflicts with position or heading evidence.");
    const hit = reach === "YES" ? witness(lengths, p, geometry, row.physical.stops_deg) : null;
    const complete = reach !== "OPEN" && fullPointing !== "OPEN" && (reach !== "YES" || hit !== null);
    return {schema: SCHEMA, case: row.case, physical_id: row.physical_id, physical: row.physical, tip,
      task: "full-pointing", frame: "shoulder-xyz", units: "model", reach, full_pointing: fullPointing,
      status: complete ? "COMPLETE" : "INCOMPLETE", active_features: geometry.activeFeatures,
      clearance: geometry.clearance,
      authority: {reach: "typical90-closed-cap-and-meridian.v1", full_pointing: "typical90-closed-radial-angular.v1",
        missing_heading: block ? "strict-all-branches.v1" : null},
      full_certificate: fullPointing === "YES" ? row.chart_evidence : null,
      missing_heading: block, position_witness: hit};
  }

  root.UruPointReceipts = Object.freeze({inspect});
})(globalThis);
