/* Offline numerical adapter for the PA-02A planar atlas and planar 2R wrist solve. */
const Atlas = (() => {
  "use strict";
  const TOL = 1e-12;
  const PI = Math.PI;
  const TAU = 2 * PI;
  const sum = (values) => values.reduce((a, b) => a + b, 0);
  const clamp = (value, min, max) => Math.max(min, Math.min(max, value));
  const signed = (phi) => phi > PI ? phi - TAU : phi < -PI ? phi + TAU : phi;

  function toContrasts([a, b, c, d]) {
    return [a + b - (c + d), a + c - (b + d), a + d - (b + c)];
  }

  function fromContrasts([u, v, w]) {
    return [(1 + u + v + w) / 4, (1 + u - v - w) / 4,
      (1 - u + v - w) / 4, (1 - u - v + w) / 4];
  }

  const display = ([u, v, w]) => [(v + w) / 2, (v - w) / 2, u];
  const wristAnnulus = ([l1, l2]) => [Math.abs(l1 - l2), l1 + l2];

  function classify(lengths, r) {
    if (lengths.length !== 3 || lengths.some((l) => !Number.isFinite(l) || l <= 0)
        || !Number.isFinite(r) || r < 0) {
      throw new RangeError("Expected three positive lengths and a nonnegative radius");
    }
    const perimeter = sum(lengths) + r;
    if (!Number.isFinite(perimeter)) throw new RangeError("Perimeter must be finite");
    const x = [...lengths, r].map((l) => l / perimeter);
    const uvw = toContrasts(x);
    const assemblyMargin = 1 - 2 * Math.max(...x);
    const assemblyBoundary = Math.abs(assemblyMargin) <= TOL;
    const degenerateGround = r === 0;
    const assembly = assemblyMargin < -TOL ? "non-assemblable"
      : assemblyBoundary ? "assembly-boundary" : degenerateGround ? "degenerate-ground" : "interior";
    const planes = ["u", "v", "w"].filter((_, i) => Math.abs(uvw[i]) <= TOL);
    const grashof = degenerateGround || assembly === "non-assemblable" ? "not-applicable"
      : planes.length ? "change-point"
        : uvw.filter((value) => value < 0).length % 2 ? "grashof" : "non-grashof";
    const l3 = lengths[2];
    const [inner, outer] = wristAnnulus(lengths);
    const lengthTol = TOL * perimeter;
    const innerMargin = Math.abs(r - l3) - inner;
    const outerMargin = outer - (r + l3);
    const margin = Math.min(innerMargin, outerMargin);
    const coverage = assembly === "non-assemblable" || margin < -lengthTol ? "incomplete"
      : margin > lengthTol ? "full-strict" : "full-boundary";
    return {
      perimeter, x, uvw, abc: display(uvw), assembly, grashof, coverage, assemblyBoundary,
      degenerateGround, planes, innerBoundary: Math.abs(innerMargin) <= lengthTol,
      outerBoundary: Math.abs(outerMargin) <= lengthTol,
      continuousNonsingularTraversal: coverage === "full-strict",
    };
  }

  function radialIntervals(lengths) {
    const [inner, outer] = wristAnnulus(lengths);
    const arm = sum(lengths);
    const l3 = lengths[2];
    // Match PA-02A's two-ULP allowance for endpoint roundoff, independent of TOL.
    const allowance = 2 ** (Math.floor(Math.log2(arm)) - 51);
    const maxR = outer - l3;
    const end = Math.min(l3 - inner, maxR);
    const start = l3 + inner;
    const full = [];
    if (end >= -allowance) full.push([0, Math.max(0, end)]);
    if (start <= maxR + allowance) {
      if (full.length && start <= full[0][1] + allowance) {
        full[0][1] = Math.max(full[0][1], maxR);
      } else if (maxR < start) {
        const r = maxR + (start - maxR) / 2;
        full.push([r, r]);
      } else {
        full.push([start, maxR]);
      }
    }
    const longest = Math.max(...lengths);
    return { reachable: [Math.max(0, longest - (arm - longest)), arm], full };
  }

  const wrist = (l3, r, phi) => [
    r - l3 + 2 * l3 * Math.sin(phi / 2) ** 2, -l3 * Math.sin(phi),
  ];

  function headingDomain(lengths, r, point) {
    if (point.assembly === "non-assemblable") return { arcs: [], tracks: [], fold: false };
    const [inner, outer] = wristAnnulus(lengths);
    const l3 = lengths[2];
    const fold = r === l3 && lengths[0] === lengths[1];
    if (point.coverage !== "incomplete") {
      // At a coincident wrist the two one-sided elbows differ by pi. Reflect
      // playback at that singular heading to keep the displayed branch continuous.
      return { arcs: [[-PI, PI]], tracks: [[0, TAU]], cycle: !fold, fold };
    }
    if (r === 0) return { arcs: [], tracks: [], fold };
    const min = Math.abs(r - l3);
    const max = r + l3;
    const distanceTol = TOL * point.perimeter;
    if (inner > max + distanceTol || outer < min - distanceTol) {
      return { arcs: [], tracks: [], fold };
    }
    // On the positive half-circle d² = (r-l3)² + 4*r*l3*sin²(phi/2).
    // This is the existing four-bar input-angle bound after reversing its vector.
    const angle = (d) => 2 * Math.asin(Math.sqrt(clamp(
      (d - min) * (d + min) / (4 * r * l3), 0, 1,
    )));
    const low = inner <= min ? 0 : angle(inner);
    const high = outer >= max ? PI : angle(outer);
    if (high < low) return { arcs: [], tracks: [], fold };
    if (low === 0) {
      const tracks = fold ? [[-high, 0], [0, high]] : [[-high, high]];
      return { arcs: [[-high, high]], tracks, fold };
    }
    const arcs = [[-high, -low], [low, high]];
    const tracks = high === PI ? [[low, TAU - low]] : arcs;
    return { arcs, tracks, fold };
  }

  function pose(lengths, r, heading, foldSide = 1) {
    const [l1, l2, l3] = lengths;
    const [inner, outer] = wristAnnulus(lengths);
    const phi = signed(heading);
    const target = [r, 0];
    const tip = wrist(l3, r, phi);
    const d = Math.hypot(...tip);
    const tol = TOL * (sum(lengths) + r);
    if (d < inner - tol || d > outer + tol) return null;
    let elbow;
    if (d === 0) {
      if (l1 !== l2) return null;
      elbow = [foldSide * l1, 0];
    } else {
      const cosElbow = ((l1 - l2) * (l1 + l2) + d * d) / (2 * l1 * d);
      const q1 = Math.atan2(tip[1], tip[0]) + Math.acos(clamp(cosElbow, -1, 1));
      elbow = [l1 * Math.cos(q1), l1 * Math.sin(q1)];
    }
    const joints = [[0, 0], elbow, tip, target];
    // Check the three link vectors and independent forward reconstruction.
    let fk = [0, 0];
    for (let i = 0; i < lengths.length; i++) {
      const [a, b] = [joints[i], joints[i + 1]];
      const vector = [b[0] - a[0], b[1] - a[1]];
      if (Math.abs(Math.hypot(...vector) - lengths[i]) > tol) return null;
      const angle = Math.atan2(vector[1], vector[0]);
      fk = [fk[0] + lengths[i] * Math.cos(angle), fk[1] + lengths[i] * Math.sin(angle)];
    }
    const residual = Math.hypot(fk[0] - r, fk[1]);
    if (residual > tol) return null;
    return { joints, residual };
  }

  function trackAt(domain, requested) {
    let best = { component: 0, heading: 0, distance: Infinity };
    domain.tracks.forEach(([low, high], component) => {
      for (const phi of [requested, requested - TAU, requested + TAU]) {
        const heading = clamp(phi, low, high);
        const distance = Math.abs(heading - phi);
        if (distance < best.distance) best = { component, heading, distance };
      }
    });
    return best;
  }

  function view(lengths, r, requested) {
    const point = classify(lengths, r);
    const domain = headingDomain(lengths, r, point);
    const selected = trackAt(domain, requested);
    return { lengths, r, point, domain, radial: radialIntervals(lengths),
      component: selected.component, heading: selected.heading };
  }

  function currentPose(state) {
    const { domain, component, heading } = state;
    const track = domain.tracks[component];
    if (!track) return null;
    if (heading < track[0] || heading > track[1]) return null;
    const foldSide = domain.fold && heading === track[1] ? -1 : 1;
    return pose(state.lengths, state.r, heading, foldSide);
  }

  function advance(state, direction, step) {
    const track = state.domain.tracks[state.component];
    if (!track || track[1] === track[0]) return { heading: state.heading, direction };
    const [low, high] = track;
    const proposed = state.heading + direction * step;
    if (state.domain.cycle) {
      return { heading: low + (((proposed - low) % TAU) + TAU) % TAU, direction };
    }
    if (proposed >= high) return { heading: high, direction: -1 };
    if (proposed <= low) return { heading: low, direction: 1 };
    return { heading: proposed, direction };
  }

  return { TOL, PI, TAU, signed, toContrasts, fromContrasts, display, classify,
    radialIntervals, headingDomain, pose, view, currentPose, advance };
})();

if (typeof module !== "undefined") module.exports = Atlas;
