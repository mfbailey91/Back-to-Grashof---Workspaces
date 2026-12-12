/* Articulated facsimile and closure stages driven by the Family B–D physical FK. */
(function (root) {
  "use strict";
  if (typeof module !== "undefined") require("./families_source.js");
  const S = root.PointingFamiliesSource;
  const { add, sub, scale, norm, dot, cross, unit } = S;
  const O = [0, 0, 0], Z = [0, 0, 1];
  const IDENTITY = [[1, 0, 0], [0, 1, 0], Z];
  const TAU = Math.PI * 2;
  const COLORS = ["#805eaa", "#18858a", "#cb8650"];
  const JOINTS = ["#754e9d", "#a277c5", "#167982", "#a96836", "#d49451"];
  const INK = "#2a4051", GOLD = "#a97318", TEAL = "#12736f";
  const MOUNTS = {
    A: ["Shoulder", "Elbow", "Wrist"],
    B: ["Base", "Offset shoulder", "Wrist"],
    C: ["Shoulder", "Elbow", "Terminal hinge"],
    D: ["Spherical shoulder", "Elbow", "Wrist hinge"],
    F: ["Base", "Offset spherical shoulder", "Terminal hinge"],
    G: ["Base", "Elbow", "Spherical wrist"]
  };

  function groups(family) {
    const spec = S.spec[family];
    return Array.from(spec.groups, (kind, slot) => ({
      kind, label: MOUNTS[family][slot],
      indices: spec.slots.flatMap((value, i) => value === slot ? [i] : [])
    }));
  }

  function rotate(v, axis, angle) {
    const sine = Math.sin(angle), cosine = Math.cos(angle);
    return add(add(scale(v, cosine), scale(cross(axis, v), sine)),
      scale(axis, dot(axis, v) * (1 - cosine)));
  }

  function frames(pose) {
    let basis = IDENTITY;
    return pose.q.map((angle, i) => {
      const axis = pose.axes[i], anchor = pose.axisPoints[i];
      const upstream = { basis, anchor };
      basis = basis.map(v => rotate(v, axis, angle));
      return { axis, anchor, upstream, downstream: { basis, anchor } };
    });
  }

  function geometry(family, lengths, pose, { housingScale = 1 } = {}) {
    const layout = groups(family), jointFrames = frames(pose);
    const span = lengths.reduce((a, b) => a + b, 0);
    const style = Math.max(.65, Math.min(housingScale, 1.35));
    const radii = layout.map((_, slot) => {
      const adjacent = [lengths[slot], lengths[slot - 1]].filter(x => x > 0);
      return style * Math.min(.051 * span, .3 * Math.min(...adjacent));
    });
    const faces = [], bearings = [];
    const transform = ({ anchor, basis }, p) => p.reduce((a, v, i) => add(a, scale(basis[i], v)), anchor);
    function face(frame, local, color, slot) {
      const vertices = local.map(p => transform(frame, p));
      const normal = unit(cross(sub(vertices[1], vertices[0]), sub(vertices[2], vertices[0])));
      faces.push({ vertices, normal, color, slot });
    }
    function profile(frame, axis, sections, color, slot, sides = 12, offset = O) {
      const loops = sections.map(([along, r1, r2 = r1]) => Array.from({ length: sides }, (_, i) => {
        const theta = TAU * (i + .5) / sides;
        const p = [...offset];
        p[axis] += along;
        p[(axis + 1) % 3] += r1 * Math.cos(theta);
        p[(axis + 2) % 3] += r2 * Math.sin(theta);
        return p;
      }));
      for (let k = 1; k < loops.length; k++) for (let i = 0; i < sides; i++) {
        const j = (i + 1) % sides;
        face(frame, [loops[k - 1][i], loops[k - 1][j], loops[k][j], loops[k][i]], color, slot);
      }
      face(frame, loops[0].slice().reverse(), color, slot);
      face(frame, loops.at(-1), color, slot);
    }
    const machine = { shell: "#405363", steel: "#b4c4cf", inset: "#dce6e9" };
    const mount = radii[0];
    profile({ anchor: O, basis: IDENTITY }, 2, [
      [-2.08 * mount, 1.52 * mount], [-1.83 * mount, 1.52 * mount],
      [-1.47 * mount, 1.07 * mount], [-.68 * mount, .81 * mount]
    ], machine.shell, 0, 16);
    for (const [slot, { indices }] of layout.entries()) {
      const r = radii[slot];
      for (const [member, i] of indices.entries()) {
        const { anchor, axis, upstream, downstream } = jointFrames[i];
        const localAxis = S.spec[family].axes[i] === "z" ? 2 : 1;
        const collar = r * (1 - member * .15);
        const offset = r * (indices.length === 1 ? 1.28 : 1.58 + .32 * member);
        const caps = [];
        for (const side of [-1, 1]) {
          const facing = (l1, l2, size) => {
            const x = side * l1, y = side * l2;
            return [[Math.min(x, y), size], [Math.max(x, y), size]];
          };
          // Sleeve is attached upstream. Flange and asymmetric mark move in the downstream frame.
          profile(upstream, localAxis, facing(.51 * r, offset, .79 * collar), machine.shell, slot);
          profile(upstream, localAxis, facing(offset - .11 * r, offset + .04 * r, .86 * collar),
            machine.steel, slot);
          profile(downstream, localAxis, facing(offset + .04 * r, offset + .20 * r, .73 * collar),
            JOINTS[i], slot);
          const mark = scale(IDENTITY[(localAxis + 1) % 3], .432 * collar);
          profile(downstream, localAxis, facing(offset + .20 * r, offset + .228 * r, .108 * collar),
            machine.inset, slot, 8, mark);
          caps.push(add(anchor, scale(axis, side * (offset + .23 * r))));
        }
        bearings.push({ index: i, slot, axis, anchor, caps, upstream, downstream });
      }

      const joint = jointFrames[indices.at(-1)];
      const length = lengths[slot];
      if (length === 0) continue;
      const end = slot === 2 ? .30 : .56;
      const rail = Math.min(end * r, .27 * length);
      profile(joint.downstream, 0, [
        [0, .72 * rail, .69 * rail], [.13 * length, rail, .82 * rail],
        [.84 * length, .88 * rail, .72 * rail], [length, .67 * rail, .54 * rail]
      ], COLORS[slot], slot, 10);
      if (slot === 2) {
        profile(joint.downstream, 0, [[.82 * length, .74 * rail], [.94 * length, .65 * rail]],
          machine.steel, slot, 10);
      }
    }
    return { faces, bearings, layout };
  }

  function circlePoint(lambda, beta) {
    return [Math.cos(lambda) * Math.sin(beta), Math.sin(lambda) * Math.sin(beta), Math.cos(beta)];
  }

  function closure(query, pose, trace) {
    const extent = Math.max(...query.lengths, norm(query.p));
    if (!pose || norm(sub(pose.position, query.p)) > 4e-8 * extent) return null;
    const lambda = query.lambda ?? 0;
    const bend = [-Math.sin(lambda), Math.cos(lambda), 0];
    const along = [Math.cos(lambda), Math.sin(lambda), 0];
    const chart = Math.hypot(pose.direction[0], pose.direction[1]) > 4e-8
      ? Math.atan2(pose.direction[1], pose.direction[0]) : lambda;
    const relativeAzimuth = trace ? Math.atan2(Math.sin(trace.lambda - lambda), Math.cos(trace.lambda - lambda)) : 0;
    const saved = Boolean(trace && pose.kind === "leaf"
      && Math.abs(relativeAzimuth) <= 4e-8
      && norm(sub(pose.direction, circlePoint(lambda, trace.beta))) <= 4e-8);
    return {
      parentAxes: [Z, [-Math.sin(chart), Math.cos(chart), 0], pose.direction],
      sliceAxes: [bend, pose.direction],
      along, bend, lambda, saved,
      onPlane: Math.abs(dot(bend, pose.direction)) <= 4e-8
    };
  }

  function projectFor(w, h, query, camera, pose, overlay, physicalExtent) {
    const perimeter = query.lengths.reduce((a, b) => a + b, 0);
    const { yaw, pitch, zoom = 1 } = camera;
    const right = [-Math.sin(yaw), Math.cos(yaw), 0];
    const toward = [Math.cos(yaw) * Math.cos(pitch), Math.sin(yaw) * Math.cos(pitch), Math.sin(pitch)];
    const up = cross(toward, right);
    if (physicalExtent) {
      // Match the workspace mesh projection when panels share a physical scale.
      const factor = Math.min(w, h) / (2 * physicalExtent) * zoom;
      return {
        perimeter, toward,
        project: p => [w * .5 + factor * dot(p, right), h * .5 - factor * dot(p, up), dot(p, toward)]
      };
    }
    const nominal = Math.max(.82 * perimeter, norm(query.p) + .14 * perimeter);
    const points = [O, query.p, ...(pose?.centers || [])];
    const spans = [right, up].map(dir => {
      const projections = points.map(point => dot(dir, point));
      if (overlay) projections.push(-perimeter, perimeter);
      return [Math.min(...projections), Math.max(...projections)];
    });
    const mids = spans.map(([lo, hi]) => (lo + hi) * .5);
    const fit = Math.min((w - 68) / Math.max(.25 * perimeter, spans[0][1] - spans[0][0]),
      (h - 74) / Math.max(.25 * perimeter, spans[1][1] - spans[1][0]));
    const factor = Math.min(Math.min(w, h) * .78 / nominal, fit) * zoom;
    return {
      perimeter, toward,
      project: p => [w * .5 + factor * (dot(p, right) - mids[0]),
        h * .52 - factor * (dot(p, up) - mids[1]), dot(p, toward)]
    };
  }

  function line(g, a, b, color, weight, dash = []) {
    g.beginPath();
    g.strokeStyle = color;
    g.lineWidth = weight;
    g.setLineDash(dash);
    g.moveTo(a[0], a[1]);
    g.lineTo(b[0], b[1]);
    g.stroke();
    g.setLineDash([]);
  }

  function polygon(g, points, fill, stroke) {
    g.beginPath();
    g.moveTo(points[0][0], points[0][1]);
    for (const p of points.slice(1)) g.lineTo(p[0], p[1]);
    g.closePath();
    if (fill) {
      g.fillStyle = fill;
      g.fill();
    }
    if (stroke) {
      g.strokeStyle = stroke;
      g.lineWidth = .8;
      g.stroke();
    }
  }

  function pin(g, point, radius, color) {
    g.beginPath();
    g.fillStyle = color;
    g.arc(point[0], point[1], radius, 0, TAU);
    g.fill();
    g.strokeStyle = "#fbfdff";
    g.lineWidth = 1;
    g.stroke();
  }

  function tagger(g, w, h, reserved) {
    const placed = reserved.map(([x, y]) => [x - 6, y - 6, x + 6, y + 6]);
    return (text, point, color, offset = [0, -18]) => {
      g.font = "600 12px system-ui";
      g.textAlign = "center";
      g.textBaseline = "middle";
      const size = g.measureText(text).width + 10;
      const [x, y] = point;
      const choices = [offset, [0, 21], [18, -19], [-18, -19], [28, 10], [-27, 10], [0, -34], [0, 36]];
      for (const [dx, dy] of choices) {
        const l = x + dx - .5 * size, t = y + dy - 8, r = l + size, b = t + 16;
        if (l < 2 || t < 2 || r > w - 2 || b > h - 2
          || placed.some(prior => l < prior[2] && r > prior[0] && t < prior[3] && b > prior[1])) continue;
        placed.push([l, t, r, b]);
        line(g, point, [x + dx, y + dy], color, 1);
        g.fillStyle = "#f9fcfdf2";
        g.fillRect(l, t, size, 16);
        g.fillStyle = color;
        g.fillText(text, x + dx, y + dy);
        return;
      }
    };
  }

  function body(g, model, project, toward, focusSlot) {
    const light = unit(add(scale(toward, .55), [-.29, -.32, .78]));
    const visible = model.faces.filter(face => dot(face.normal, toward) > 1e-9).map(face => ({
      ...face,
      depth: face.vertices.reduce((sum, p) => sum + dot(p, toward), 0) / face.vertices.length
    }));
    visible.sort((a, b) => a.depth - b.depth);
    for (const face of visible) {
      const lit = .61 + .46 * Math.max(0, dot(face.normal, light));
      const dim = focusSlot !== null && face.slot !== focusSlot;
      const rgb = face.color.slice(1).match(/../g).map(hex => {
        const tone = parseInt(hex, 16) * lit;
        return Math.min(255, Math.round(dim ? tone * .43 + 130 : tone));
      });
      polygon(g, face.vertices.map(project), `rgb(${rgb.join(",")})`, "#18243732");
    }
  }

  function ring(g, project, origin, normal, diameter, color) {
    const helpful = Math.abs(dot(normal, Z)) > .9 ? [1, 0, 0] : Z;
    const x = scale(unit(cross(normal, helpful)), diameter * .5);
    const y = cross(normal, x);
    const points = Array.from({ length: 40 }, (_, i) => {
      const theta = TAU * i / 40;
      return project(add(origin, add(scale(x, Math.cos(theta)), scale(y, Math.sin(theta)))));
    });
    polygon(g, points, null, color);
  }

  function draw(canvas, query, camera, pose, options = {}) {
    const { stage = "robot", focus = "all", showAxes = false, showLabels = true, housingScale = 1,
      background, trace, compact = false, physicalExtent } = options;
    const commonExtent = Number.isFinite(physicalExtent) && physicalExtent > 0 ? physicalExtent : null;
    // The gallery's workspace canvases use their supplied raster dimensions.
    const visible = !commonExtent && canvas.clientWidth > 0 && canvas.clientHeight > 0;
    const ratio = visible ? Math.min(root.devicePixelRatio || 1, 2) : 1;
    const w = visible ? canvas.clientWidth : canvas.width;
    const h = visible ? canvas.clientHeight : canvas.height;
    const pixelWidth = Math.round(w * ratio), pixelHeight = Math.round(h * ratio);
    if (canvas.width !== pixelWidth) canvas.width = pixelWidth;
    if (canvas.height !== pixelHeight) canvas.height = pixelHeight;
    const g = canvas.getContext("2d");
    g.setTransform(ratio, 0, 0, ratio, 0, 0);
    const { project, toward, perimeter } = projectFor(w, h, query, camera, pose, background, commonExtent);
    const { family, lengths, p, d } = query;
    const partition = groups(family);
    const focusSlot = ["0", "1", "2"].includes(String(focus)) ? Number(focus) : null;
    const emphasized = focusSlot === null ? partition.flatMap(group => group.indices) : partition[focusSlot].indices;
    const sliced = stage === "slice" || focus === "slice";
    const closed = (stage === "closure" || focus === "closure" || sliced) && closure(query, pose, trace);
    const casing = stage === "robot";
    const grouped = stage === "groups" || stage === "closure" || stage === "slice";
    const showGround = !compact || stage === "closure" || sliced;
    const target = project(p);
    const tag = tagger(g, w, h, [target, ...(pose?.centers || [O]).map(project)]);
    canvas.dataset.stage = stage;
    canvas.dataset.pose = pose?.kind || (pose ? "verified" : "unavailable");
    canvas.dataset.closure = !closed ? "unavailable" : !sliced ? "parent" :
      closed.saved ? "saved-child" : closed.onPlane ? "source-on-section" : "off-section";

    g.save();
    g.clearRect(0, 0, w, h);
    g.lineCap = "round";
    g.lineJoin = "round";
    const planeSpan = perimeter * .45;
    for (const k of [-1, 0, 1]) {
      const s = k * planeSpan / 2;
      line(g, project([-planeSpan, s, 0]), project([planeSpan, s, 0]), "#e1e9ee", .9);
      line(g, project([s, -planeSpan, 0]), project([s, planeSpan, 0]), "#e1e9ee", .9);
    }
    if (background) background(g, project, toward, camera.yaw);
    if (sliced && closed) {
      const horizontal = scale(closed.along, .18 * perimeter);
      const vertical = scale(Z, .19 * perimeter);
      const patch = [add(horizontal, vertical), sub(horizontal, vertical),
        scale(add(horizontal, vertical), -1), sub(vertical, horizontal)];
      polygon(g, patch.map(v => project(add(p, v))), "#d5aa5828", "#bd91468e");
    }
    if (showGround) line(g, project(O), target, GOLD, compact ? 1.65 : 2, [6, 4]);
    if (pose) {
      let model = null;
      if (casing) {
        model = geometry(family, lengths, pose, { housingScale });
        body(g, model, project, toward, focusSlot);
      } else {
        for (let slot = 0; slot < 3; slot++) {
          const from = project(pose.centers[slot]), to = project(pose.centers[slot + 1]);
          const ghost = focusSlot !== null && focusSlot !== slot;
          line(g, from, to, ghost ? "#b8c3ca" : COLORS[slot], compact ? 3 : 5.5);
          if (showLabels && !compact && !grouped && lengths[slot] > 0) {
            tag(`Link ${slot + 1}`, scale(add(from, to), .5), COLORS[slot], [0, 16]);
          }
        }
      }
      if (!casing || showAxes || focusSlot !== null) for (const i of emphasized) {
        const axis = scale(pose.axes[i], (.072 + .018 * (i % 2)) * perimeter);
        const at = pose.axisPoints[i];
        const end = project(add(at, axis));
        line(g, project(sub(at, axis)), end, JOINTS[i], compact ? 1.7 : 2, [4, 3]);
        if (!grouped && !casing && showLabels) tag("R" + (i + 1), end, JOINTS[i], [i % 2 ? 10 : -10, -16]);
      }
      if (casing && showLabels) for (const i of emphasized) {
        const bearing = model.bearings[i];
        const cap = bearing.caps.reduce((nearest, point) => dot(nearest, toward) > dot(point, toward) ? nearest : point);
        tag("R" + (i + 1), project(cap), JOINTS[i], [i % 2 ? 11 : -11, -18]);
      }
      if (!casing) for (const [slot, center] of pose.centers.slice(0, 3).entries()) {
        const at = project(center);
        pin(g, at, compact ? 3.7 : 4.3, COLORS[slot]);
        if (grouped && showLabels) tag(partition[slot].kind + " " + partition[slot].label, at, COLORS[slot]);
      }
      if (!compact && showLabels) tag("O", project(O), INK, [-14, -14]);
    }
    if (closed) {
      if (!sliced || closed.onPlane) {
        const axes = sliced ? closed.sliceAxes : closed.parentAxes;
        for (const [i, axis] of axes.entries()) ring(g, project, p, axis, (.105 + i * .016) * perimeter, GOLD);
        if (showLabels) tag(sliced ? "Uᵥ" : "Sᵥ", target, GOLD, [21, 18]);
      }
    }
    if (showGround) pin(g, target, compact ? 4 : 5, GOLD);
    if (!compact && showLabels && showGround) tag("P", target, GOLD, [20, 18]);
    const requestedEnd = project(add(p, scale(d, .135 * perimeter)));
    const matches = pose && norm(sub(pose.position, p)) <= 4e-8 * perimeter
      && norm(sub(pose.direction, d)) <= 4e-8;
    if (!compact && !matches) line(g, target, requestedEnd, "#9a442e", 1.7, [4, 3]);
    if (pose) {
      const at = project(pose.position);
      const end = project(add(pose.position, scale(pose.direction, .135 * perimeter)));
      line(g, at, end, TEAL, 2.3);
      pin(g, end, 3, TEAL);
    }
    const caption = !pose ? "No verified pose for this state" : sliced ? !closed ?
      "No fixed-position closure at P" : closed.saved ? "Saved fixed-λ child pose" :
        closed.onPlane ? "Source pose on selected section" : "Source pose lies off selected section"
      : stage === "closure" && !closed ? "No fixed-position closure at P" : "";
    if (caption) {
      g.textAlign = "left";
      g.textBaseline = "bottom";
      g.font = "600 11px system-ui";
      g.fillStyle = INK;
      g.fillText(caption, 10, h - 9, w - 18);
    }
    g.restore();
    return closed || null;
  }

  function demo(family, lengths, t) {
    const phase = 5 * ((t % 1 + 1) % 1);
    const i = Math.floor(phase);
    const q = [.34, -.53, 1.05, .41, -.48];
    q[i] += .91 * Math.sin(Math.PI * (phase - i)) ** 2;
    return { ...S.fk(family, lengths, q), q, activeJoint: "R" + (i + 1), kind: "demo" };
  }

  const api = { groups, frames, geometry, closure, draw, demo };
  root.PointingFamiliesRobot = api;
  if (typeof module !== "undefined") module.exports = api;
})(globalThis);
