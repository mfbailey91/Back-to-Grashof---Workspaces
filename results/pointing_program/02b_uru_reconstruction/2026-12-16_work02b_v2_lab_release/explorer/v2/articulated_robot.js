'use strict';

// Illustrative housing driven by the structured positive-control source frames.
// All part sizes below are display settings in the same units as the arm.
const PointingRobot = (function (math) {
  const jointNames = ['R1', 'R2', 'R3', 'R4', 'R5'];
  const jointColors = ['#59417a', '#9872be', '#127c82', '#a35f34', '#e0a355'];
  const caseColors = { metal: '#b5c1cd', sleeve: '#394b5d', trim: '#edf2f4' };
  const yawRotorColors = ['#9578b6', '#dba36a'];
  const basis0 = [[1, 0, 0], [0, 1, 0], [0, 0, 1]];
  const origin = [0, 0, 0];
  const add = (a, b) => a.map((v, i) => v + b[i]);
  const sub = (a, b) => a.map((v, i) => v - b[i]);
  const mul = (a, t) => a.map(v => t * v);
  const dot = (a, b) => a.reduce((s, v, i) => s + v * b[i], 0);
  const cross = (a, b) => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]];
  const norm = a => Math.hypot(...a);
  const unit = a => mul(a, 1 / norm(a));
  const world = ({ anchor, basis }, point) => point.reduce((p, x, i) => add(p, mul(basis[i], x)), anchor);
  const upstream = (j, i) => ({ anchor: j.anchor, basis: j.upstreamBasis, owner: i - 1 });
  const downstream = (j, i) => ({ anchor: j.anchor, basis: j.basis, owner: i });

  function geometry(lengths, q, { housingScale = 1 } = {}) {
    const [a, b, c] = lengths;
    const fk = math.sourceFrames(a, b, c, q);
    const { joints } = fk;
    const faces = [];
    const bearings = [];
    const ground = { anchor: origin, basis: basis0, owner: -1 };
    const style = Math.max(.65, Math.min(housingScale, 1.35));
    const extent = a + b + c;
    const shoulder = Math.min(.044 * extent, .24 * a) * style;
    const elbow = Math.min(.037 * extent, .24 * a, .25 * b) * style;
    // Keep the small tool offset visible in case 10. The pedestal and the
    // rotor diameters have no role in the kinematic classification.
    const wrist = Math.min(.034 * extent, .23 * b, Math.max(.008 * extent, .6 * c)) * style;

    function face(frame, points, color) {
      const vertices = points.map(point => world(frame, point));
      const normal = unit(cross(sub(vertices[1], vertices[0]), sub(vertices[2], vertices[0])));
      faces.push({ vertices, normal, color, owner: frame.owner });
    }

    // Axial sections with constant angular vertex correspondence, including
    // end caps. Each section is [axial coordinate, transverse radius 1, 2].
    function revolved(frame, axis, sections, color, n = 12, offset = origin) {
      const rings = sections.map(([z, r, t = r]) => Array.from({ length: n }, (_, i) => {
        const theta = math.TAU * (i + .5) / n;
        const point = [...offset];
        point[axis] += z;
        point[(axis + 1) % 3] += r * Math.cos(theta);
        point[(axis + 2) % 3] += t * Math.sin(theta);
        return point;
      }));
      for (let k = 0; k < rings.length - 1; k++) {
        const low = rings[k], high = rings[k + 1];
        for (let i = 0; i < n; i++) {
          const next = (i + 1) % n;
          face(frame, [low[i], low[next], high[next], high[i]], color);
        }
      }
      face(frame, rings[0].slice().reverse(), color);
      face(frame, rings.at(-1), color);
    }

    function cylinder(frame, axis, lo, hi, radius, color, n = 12, offset = origin) {
      revolved(frame, axis, [[lo, radius], [hi, radius]], color, n, offset);
    }

    function box(frame, center, half, color) {
      const v = Array.from({ length: 8 }, (_, i) => center.map((x, axis) => x + (i & 1 << axis ? 1 : -1) * half[axis]));
      const sides = [[0, 4, 6, 2], [1, 3, 7, 5], [0, 1, 5, 4], [2, 6, 7, 3], [0, 2, 3, 1], [4, 5, 7, 6]];
      for (const side of sides) face(frame, side.map(i => v[i]), color);
    }

    function bearing(i, axis, r, offset, mirror = false) {
      const joint = joints[i];
      const stationary = upstream(joint, i);
      const moving = downstream(joint, i);
      const sides = mirror ? [-1, 1] : [-1];
      const centers = [];
      for (const side of sides) {
        const spin = (frame, x1, x2, size, color, n, localOffset) => {
          const d1 = side * r * x1, d2 = side * r * x2;
          cylinder(frame, axis, Math.min(d1, d2), Math.max(d1, d2), r * size, color, n, localOffset);
        };
        const ring = offset;
        const marker = basis0[(axis + 2) % 3];
        let cap;
        if (mirror) {
          spin(stationary, ring - .29, ring + .09, .9, caseColors.sleeve, 14);
          spin(stationary, ring + .09, ring + .22, .95, caseColors.metal, 14);
          spin(moving, ring + .22, ring + .35, .77, jointColors[i], 14);
          spin(moving, ring + .35, ring + .43, .29, caseColors.trim, 10);
          spin(moving, ring + .35, ring + .43, .091, caseColors.trim, 8, mul(marker, .53 * r));
          cap = ring + .43;
        } else {
          // The pedestal-side sleeve supports an exposed yaw flange below
          // the rotating crossbar. The asymmetric flange mark rotates with it.
          spin(stationary, ring + .26, ring + .58, .94, caseColors.sleeve, 14);
          spin(stationary, ring + .21, ring + .3, 1, caseColors.metal, 14);
          spin(moving, ring - .01, ring + .21, 1.06, yawRotorColors[i === 0 ? 0 : 1], 14);
          spin(moving, ring - .12, ring - .01, .87, jointColors[i], 14);
          spin(moving, ring - .11, ring - .01, .1, caseColors.trim, 8, mul(marker, .94 * r));
          cap = ring - .12;
        }
        centers.push(add(joint.anchor, mul(joint.axis, r * side * cap)));
      }
      bearings.push({ name: jointNames[i], centers, radius: r });
    }

    function yoke(i, radius, color, z) {
      const frame = downstream(joints[i], i);
      box(frame, [0, 0, -z * radius], [.58 * radius, 1.33 * radius, .22 * radius], color);
      for (const side of [-1, 1]) {
        box(frame, [0, side * 1.11 * radius, -.54 * z * radius],
          [.43 * radius, .22 * radius, .54 * z * radius], color);
      }
    }

    function link(i, length, r, color) {
      if (length === 0) return;
      const frame = downstream(joints[i], i);
      const narrow = Math.min(r * .64, .3 * length);
      revolved(frame, 0, [
        [0, .88 * narrow, .71 * narrow],
        [length * .14, narrow, .81 * narrow],
        [length * .83, .82 * narrow, .66 * narrow],
        [length, .69 * narrow, .57 * narrow],
      ], color, 8);
      box(frame, [.48 * length, 0, .77 * narrow], [.22 * length, .44 * narrow, .04 * narrow], caseColors.metal);
    }

    revolved(ground, 2, [
      [-2.69 * shoulder, 1.48 * shoulder],
      [-2.45 * shoulder, 1.53 * shoulder],
      [-2.03 * shoulder, 1.12 * shoulder],
      [-1.72 * shoulder, .71 * shoulder],
    ], caseColors.sleeve, 14);
    bearing(0, 2, shoulder, 1.4);
    yoke(0, shoulder, jointColors[0], 1.42);
    bearing(1, 1, shoulder * .78, 1.53, true);
    link(1, a, shoulder, '#76599f');
    bearing(2, 1, elbow, .92, true);
    link(2, b, elbow, '#20828a');
    bearing(3, 2, wrist, 1.25);
    yoke(3, wrist, jointColors[3], 1.24);
    bearing(4, 1, wrist * .75, 1.55, true);
    link(4, c, wrist, '#cc8950');
    return { ...fk, faces, bearings };
  }

  function segment(g, [x1, y1], [x2, y2], color, width, dash = []) {
    g.beginPath();
    g.strokeStyle = color;
    g.lineWidth = width;
    g.setLineDash(dash);
    g.moveTo(x1, y1);
    g.lineTo(x2, y2);
    g.stroke();
    g.setLineDash([]);
  }

  function marker(g, [x, y], radius, color) {
    g.beginPath();
    g.fillStyle = color;
    g.arc(x, y, radius, 0, math.TAU);
    g.fill();
  }

  function drawLabels(g, project, toward, model, viewport, focus) {
    const stop = model.joints.map(j => project(j.anchor));
    stop.push(project(model.P));
    const boxes = stop.map(([x, y]) => [x - 4, y - 4, x + 4, y + 4]);
    const overlaps = ([l, t, r, b], [x1, y1, x2, y2]) => l < x2 && r > x1 && t < y2 && b > y1;
    g.font = '600 11px system-ui, sans-serif';
    g.textBaseline = 'middle';
    g.textAlign = 'center';
    const offsets = [[-14, 19], [15, -14], [0, 22], [17, -26], [-17, -12]];
    for (let i = 0; i < model.bearings.length; i++) {
      if (!focus.includes(i)) continue;
      const bearing = model.bearings[i];
      const center = bearing.centers.reduce((nearest, p) => dot(p, toward) > dot(nearest, toward) ? p : nearest);
      const [x, y] = project(center);
      const width = 12 + g.measureText(bearing.name).width;
      const offsetsForJoint = [offsets[i], ...offsets, [-31, 0], [31, 0], [2, 33], [-2, -33]];
      const candidates = offsetsForJoint.map(([dx, dy]) => [x + dx - width / 2, y + dy - 8, x + dx + width / 2, y + dy + 8]);
      const rect = candidates.find(b => b[0] >= 2 && b[1] >= 2 && b[2] < viewport[0] - 2 && b[3] < viewport[1] - 2
        && boxes.every(prior => !overlaps(b, prior))) || candidates[0];
      boxes.push(rect);
      const label = [(rect[0] + rect[2]) / 2, (rect[1] + rect[3]) / 2];
      segment(g, [x, y], label, jointColors[i], 1);
      g.fillStyle = 'rgba(255,255,255,.94)';
      g.fillRect(rect[0], rect[1], width, 16);
      g.fillStyle = '#273a47';
      g.fillText(bearing.name, ...label);
    }
  }

  function draw(g, project, toward, lengths, pose, options = {}) {
    if (!pose.valid) return null;
    const { showAxes = false, showLabels = true, showTool = true, focus = 'all' } = options;
    const model = geometry(lengths, pose.jointAngles, options);
    const highlight = { shoulder: [0, 1], elbow: [2], wrist: [3, 4] }[focus] || [0, 1, 2, 3, 4];
    const viewport = options.viewport || [Infinity, Infinity];
    const light = unit(add(mul(toward, .55), [-.28, -.38, .73]));
    const parts = model.faces.map(face => ({ ...face,
      depth: face.vertices.reduce((sum, p) => sum + dot(p, toward), 0) / face.vertices.length,
    })).sort((a, b) => a.depth - b.depth);
    g.save();
    g.lineJoin = 'round';
    g.lineCap = 'round';
    for (const part of parts) {
      // Closed opaque parts need only their outward-facing faces.
      if (dot(part.normal, toward) <= 1e-9) continue;
      const points = part.vertices.map(project);
      const lit = .62 + .52 * Math.max(0, dot(part.normal, light));
      const color = part.color.slice(1).match(/../g).map(s => Math.min(255, Math.round(parseInt(s, 16) * lit)));
      g.beginPath();
      g.moveTo(points[0][0], points[0][1]);
      for (const p of points.slice(1)) g.lineTo(p[0], p[1]);
      g.closePath();
      g.fillStyle = `rgb(${color.join(',')})`;
      g.fill();
      g.strokeStyle = 'rgba(24,36,55,.18)';
      g.lineWidth = .46;
      g.stroke();
    }
    if (showAxes) {
      model.joints.forEach(({ anchor, axis }, i) => {
        if (!highlight.includes(i)) return;
        const reach = mul(axis, model.bearings[i].radius * (i === 1 || i === 4 ? 2.5 : 2.3));
        segment(g, project(sub(anchor, reach)), project(add(anchor, reach)), '#ffffff', 3);
        segment(g, project(sub(anchor, reach)), project(add(anchor, reach)), jointColors[i], 1.6, [4, 2]);
        marker(g, project(anchor), 2.5, '#ffffff');
        marker(g, project(anchor), 1.5, '#273a47');
      });
    }
    if (showTool) {
      marker(g, project(model.P), 4, '#ffffff');
      marker(g, project(model.P), 2.8, '#006b68');
    }
    if (showLabels) drawLabels(g, project, toward, model, viewport, highlight);
    g.restore();
    return model;
  }

  function demo(lengths, phase) {
    const actuated = [0, 1, 3, 4];
    const progress = 4 * ((phase % 1 + 1) % 1);
    const stage = Math.floor(progress);
    const jointAngles = [.34, -.53, 1.05, .41, -.48];
    const i = actuated[stage];
    jointAngles[i] += .91 * Math.sin(Math.PI * (progress - stage)) ** 2;
    return { ...math.sourceFK(...lengths, jointAngles), jointAngles, valid: true, activeJoint: jointNames[i] };
  }

  return { geometry, draw, demo };
})(typeof module === 'undefined' ? PointingMath : require('./pointing_math.js'));

if (typeof module !== 'undefined') module.exports = PointingRobot;
