/* Shared controls and SVG renderers for the Stage 2 standalone demonstration. */
(() => {
  "use strict";
  const { PI, TAU } = Atlas;
  const $ = (id) => document.getElementById(id);
  const exporting = new URLSearchParams(location.search).has("animation");
  const ink = "#203943";
  const muted = "#526b77";
  const green = "#097668";
  const amber = "#a4641c";
  const purple = "#7156a3";
  const links = ["#25485f", "#2879a3", "#a03267"];
  const presets = {
    partial: [[1.2, 1, .6], 1.9, .58],
    complete: [[1.2, 1, .6], 1.2, .58],
    "role-a": [[1, 3, 2], 2.5, 1.43],
    "role-b": [[2, 3, 1], 2.5, 1.43],
  };
  const sliderIDs = ["link1", "link2", "link3"];
  const coverageNames = {
    incomplete: "Restricted headings", "full-boundary": "Full heading · singular boundary",
    "full-strict": "Full heading · nonsingular",
  };
  const assemblyNames = {
    interior: "Assemblable interior", "assembly-boundary": "Collinear assembly",
    "degenerate-ground": "Coincident ground", "non-assemblable": "Outside position workspace",
  };
  const grashofNames = {
    grashof: "Strict Grashof", "non-grashof": "Non-Grashof", "change-point": "Change point",
  };
  const fmt = (x, places = 2) => Number(x.toFixed(places)).toString();
  const deg = (phi) => Atlas.signed(phi) * 180 / PI;
  const pointColor = (point) => point.coverage !== "incomplete" ? green
    : point.grashof === "grashof" ? amber : point.grashof === "non-grashof" ? purple : ink;

  function svg(tag, attrs, contents = "") {
    const fields = Object.entries(attrs).map(([k, v]) => " " + k + '="' + v + '"').join("");
    return "<" + tag + fields + ">" + contents + "</" + tag + ">";
  }
  const circle = ([cx, cy], r, attrs) => svg("circle", { cx, cy, r, ...attrs });
  const line = ([x1, y1], [x2, y2], attrs) => svg("line", { x1, y1, x2, y2, ...attrs });
  const text = ([x, y], value, attrs = {}) => svg("text", { x, y, ...attrs }, value);
  const path = (points, attrs) => svg("polyline", { points: points.map((p) => p.join(",")).join(" "), ...attrs });
  const stroke = (color, width, extra = {}) => ({ stroke: color, "stroke-width": width,
    "stroke-linecap": "round", fill: "none", ...extra });
  const marker = (xy, color) => circle(xy, 5.5, { fill: color, stroke: "white", "stroke-width": 1.7 });
  const geometryKey = ({ lengths, r }) => [...lengths, r].join(",");

  function setDiagram(id, state, contents) {
    const el = $(id);
    el.dataset.mechanism = geometryKey(state);
    el.innerHTML = contents;
    return el;
  }

  function physicalProject(state, x) {
    const scale = 99 / (exporting ? 2.8 : Math.max(state.r, state.radial.reachable[1]));
    return { project: ([px, py]) => [x + scale * px, 115 - scale * py], scale };
  }
  function axes(project) {
    const [x, y] = project([0, 0]);
    return line([72, y], [389, y], stroke("#dce4e7", 1))
      + line([x, 12], [x, 207], stroke("#dce4e7", 1));
  }
  function terminalArrow(a, b) {
    const vector = b.map((value, i) => value - a[i]);
    const tip = a.map((value, i) => value + .86 * vector[i]);
    const norm = Math.hypot(...vector);
    if (norm < 1) return "";
    const [x, y] = vector.map((value) => value / norm);
    const rear = [tip[0] - 7 * x, tip[1] - 7 * y];
    return svg("polygon", { points: [tip, [rear[0] - 3 * y, rear[1] + 3 * x],
      [rear[0] + 3 * y, rear[1] - 3 * x]].map((p) => p.join(",")).join(" "), fill: "white" });
  }

  function armPanel(state) {
    const { lengths, r, point, domain } = state;
    const l3 = lengths[2];
    const horizontal = [Math.min(-lengths[0], r - l3), Math.max(lengths[0], r + l3)];
    const scale = exporting ? 64 : Math.min(78 / Math.max(lengths[0], l3), 260 / (horizontal[1] - horizontal[0]));
    const origin = exporting ? 167 : 227 - scale * (horizontal[0] + horizontal[1]) / 2;
    const project = ([x, y]) => [origin + scale * x, 111 - scale * y];
    const target = project([r, 0]);
    const base = project([0, 0]);
    let contents = axes(project)
      + circle(target, scale * l3, stroke(muted, 1.1, { "stroke-dasharray": "2 4" }))
      + line(base, target, stroke(muted, 1.3, { "stroke-dasharray": "5 4" }));
    for (const [low, high] of domain.arcs) {
      const locus = Array.from({ length: 121 }, (_, i) => {
        const heading = low + (high - low) * i / 120;
        return project([r - l3 * Math.cos(heading), -l3 * Math.sin(heading)]);
      });
      contents += high === low ? circle(locus[0], 2.6, { fill: green })
        : path(locus, stroke(green, 2.7));
    }
    const solved = Atlas.currentPose(state);
    if (solved) {
      const joints = solved.joints.map(project);
      const offsets = [[-15, -11], [-10, 21], [14, 15]];
      const labels = [];
      links.forEach((color, i) => {
        const [a, b] = joints.slice(i, i + 2);
        contents += line(a, b, stroke(color, 4)) + circle(a, 3.5, { fill: color });
        const xy = a.map((v, j) => (v + b[j]) / 2 + offsets[i][j]);
        labels.push(text(xy, "Link " + (i + 1), { class: "label-glow", "text-anchor": "middle" }));
      });
      contents += terminalArrow(joints[2], joints[3]) + labels.join("");
    }
    const toolY = r === 0 ? 79 : 69;
    const barLength = scale > 56 ? .5 : 1;
    contents += marker(target, pointColor(point))
      + line(target, [target[0] + 23, toolY + 5], stroke("#9aadb3", 1))
      + text([target[0] + 27, toolY], r === 0 ? "Base and tool" : "Fixed tool", { class: "label-glow" })
      + text([72, 213], "Virtual ground r = " + fmt(r) + " m")
      + line([369 - barLength * scale, 209], [369, 209], stroke(ink, 1.8))
      + text([375, 213], barLength + " m");
    if (!solved) contents += text([72, 220], "No solved pose at this target");
    const el = setDiagram("arm", state, contents);
    el.dataset.joints = solved ? JSON.stringify(solved.joints) : "";
    el.dataset.heading = solved ? String(Atlas.signed(state.heading)) : "";
  }

  function annulus([cx, cy], low, high, scale, fill, edge) {
    if (low === high) return circle([cx, cy], high * scale, stroke(edge, 1.5));
    if (low <= 0) return circle([cx, cy], high * scale, { fill, stroke: edge });
    const ring = (r) => "M" + (cx + r) + " " + cy + " a" + r + " " + r
      + " 0 1 0 " + (-2 * r) + " 0 a" + r + " " + r + " 0 1 0 " + (2 * r) + " 0z ";
    return svg("path", { d: ring(high * scale) + ring(low * scale), fill, "fill-rule": "evenodd", stroke: edge });
  }
  function workspacePanel(state) {
    const { project, scale } = physicalProject(state, 230);
    const base = project([0, 0]);
    const target = project([state.r, 0]);
    let contents = axes(project)
      + annulus(base, ...state.radial.reachable, scale, "#e9eff0", "#74929a");
    for (const pair of state.radial.full) contents += annulus(base, ...pair, scale, "#bde6d9", green);
    contents += line(base, target, stroke(muted, 1.2, { "stroke-dasharray": "5 4" }))
      + marker(target, pointColor(state.point))
      + text([target[0] + 10, target[1] - 10], "r = " + fmt(state.r) + " m", { class: "label-glow" })
      + text([390, 121], "x (m)") + text([234, 16], "y (m)");
    setDiagram("workspace", state, contents).dataset.target = state.r;
    $("radial-intervals").textContent = state.radial.full.length
      ? state.radial.full.map(([lo, hi]) => "[" + fmt(lo, 3) + ", " + fmt(hi, 3) + "]").join(" ∪ ") + " m"
      : "No full-heading radii";
  }

  const projectAtlas = ([a, b, c]) => [225 + 126 * a - 105 * b, 114 + 54 * a + 38 * b - 86 * c];
  function atlasFaces() {
    const faces = [];
    for (const u of [-1, 1]) for (const v of [-1, 1]) for (const w of [-1, 1]) {
      const canonical = [[u, 0, 0], [0, v, 0], [0, 0, w]];
      const vertices = canonical.map(Atlas.display);
      const [a, b, c, r] = Atlas.fromContrasts([u / 4, v / 4, w / 4]);
      const point = Atlas.classify([a, b, c], r);
      const color = point.coverage === "full-strict" ? "#bde6d9"
        : point.grashof === "grashof" ? "#f2d7aa" : "#ddd2ed";
      faces.push({ canonical, vertices, color, depth: vertices.reduce((sum, v) => sum + v[0] + v[1], 0) });
    }
    return faces.sort((a, b) => a.depth - b.depth);
  }
  const faces = atlasFaces();

  function armPath(state, project, at) {
    const [min, max] = state.radial.reachable;
    let contents = line(project(at(0)), project(at(Math.max(state.r, max))),
      stroke(muted, 1.5, { "stroke-dasharray": "4 3" }))
      + line(project(at(min)), project(at(max)), stroke(ink, 2.15));
    for (const interval of state.radial.full) {
      contents += line(...interval.map((r) => project(at(r))), stroke(green, 4));
      for (const r of interval) contents += circle(project(at(r)), 2.3, { fill: "white", stroke: green });
    }
    return contents;
  }

  const dot = (a, b) => a.reduce((sum, v, i) => sum + v * b[i], 0);
  const minus = (a, b) => a.map((v, i) => v - b[i]);
  const cross = ([a, b, c], [x, y, z]) => [b * z - c * y, c * x - a * z, a * y - b * x];
  const unit = (v) => v.map((x) => x / Math.hypot(...v));

  function slicePanel(state) {
    // Same section as the paper figure: the plane of the fixed-arm line and
    // chart origin. An equal-link arm passes through the origin, so use a
    // fixed auxiliary direction to select one of its infinitely many planes.
    const at = (r) => Atlas.classify(state.lengths, r).uvw;
    const origin = at(0);
    const direction = minus(Atlas.toContrasts([0, 0, 0, 1]), origin);
    let normal = cross(origin, direction);
    if (Math.hypot(...normal) < Atlas.TOL) normal = cross([1, 0, 0], direction);
    const transverse = unit(cross(normal, direction));
    normal = unit(normal);
    const longitudinal = unit(direction);
    const coordinates = (point) => {
      const delta = minus(point, origin);
      return [dot(delta, longitudinal), dot(delta, transverse)];
    };

    const sectors = faces.flatMap(({ canonical, color }) => {
      const vertices = [[0, 0, 0], ...canonical];
      const distances = vertices.map((v) => dot(v, normal));
      const cut = vertices.filter((_, i) => Math.abs(distances[i]) <= Atlas.TOL);
      for (let i = 0; i < vertices.length; i++) {
        for (let j = i + 1; j < vertices.length; j++) {
          const [a, b] = [distances[i], distances[j]];
          if ((a < -Atlas.TOL && b > Atlas.TOL) || (b < -Atlas.TOL && a > Atlas.TOL)) {
            cut.push(vertices[i].map((v, k) => v + a / (a - b) * (vertices[j][k] - v)));
          }
        }
      }
      if (cut.length < 3) return [];
      const polygon = cut.map(coordinates);
      const center = [0, 1].map((i) => polygon.reduce((sum, p) => sum + p[i], 0) / polygon.length);
      const angle = ([x, y]) => Math.atan2(y - center[1], x - center[0]);
      polygon.sort((a, b) => angle(a) - angle(b));
      return [{ polygon, color }];
    });
    const reach = state.radial.reachable[1];
    const points = [coordinates(origin), coordinates(at(reach * 1.17)),
      ...sectors.flatMap(({ polygon }) => polygon)];
    const x = points.map((p) => p[0]);
    const y = points.map((p) => p[1]);
    const [left, right] = [Math.min(...x), Math.max(...x)];
    const [bottom, top] = [Math.min(...y), Math.max(...y)];
    const scale = Math.min(312 / (right - left), 173 / (top - bottom));
    const fromChart = ([s, h]) => [230 + scale * (s - (left + right) / 2),
      96 - scale * (h - (top + bottom) / 2)];
    const project = (point) => fromChart(coordinates(point));
    let contents = sectors.map(({ polygon, color }) => svg("polygon", {
      points: polygon.map((p) => fromChart(p).join(",")).join(" "), fill: color,
      stroke: "#81949b", "stroke-width": 1,
    })).join("");
    contents += armPath(state, project, at);
    const [mx, my] = project(state.point.uvw);
    contents += marker([mx, my], pointColor(state.point))
      + text([mx + 9, my - 9], "Current", { class: "label-glow" });
    const span = Math.hypot(...direction);
    const yAxis = 202;
    const ticks = [0, .25, .5].map((t) => fromChart([span * t, 0])[0]);
    contents += line([ticks[0], yAxis], [ticks[2], yAxis], stroke(muted, 1));
    ticks.forEach((px, i) => {
      contents += line([px, yAxis - 3], [px, yAxis + 3], stroke(muted, 1))
        + text([px, yAxis + 16], [0, "0.25", "0.5"][i], { "text-anchor": "middle" });
    });
    contents += text([ticks[2] + 13, yAxis + 4], "t");
    const el = setDiagram("slice", state, contents);
    el.dataset.point = JSON.stringify(coordinates(state.point.uvw));
    el.dataset.path = JSON.stringify([origin, at(reach), normal]);
    el.dataset.t = String(state.point.x[3]);
    $("slice-region").textContent = [
      grashofNames[state.point.grashof] || assemblyNames[state.point.assembly],
      state.point.assembly !== "non-assemblable" && coverageNames[state.point.coverage],
      "Path parameter t = " + fmt(state.point.x[3], 3),
    ].filter(Boolean).join(" · ");
  }

  function atlasPanel(state) {
    const at = (r) => Atlas.classify(state.lengths, r).abc;
    const [, max] = state.radial.reachable;
    let contents = faces.map(({ vertices, color }) => svg("polygon", {
      points: vertices.map((v) => projectAtlas(v).join(",")).join(" "), fill: color,
      "fill-opacity": .53, stroke: "#81949b", "stroke-width": 1,
    })).join("");
    for (const [axis, name, length] of [[0, "A", .6], [1, "B", .66], [2, "C", 1.1]]) {
      const tip = [0, 0, 0];
      tip[axis] = length;
      const end = projectAtlas(tip);
      contents += line(projectAtlas(tip.map((x) => -x)), end, stroke(muted, 1, { "stroke-dasharray": "2 3" }))
        + text([end[0] + 4, end[1] - 3], name, { class: "label-glow" });
    }
    const p0 = at(0);
    const p1 = at(max);
    contents += armPath(state, projectAtlas, at);
    const current = projectAtlas(state.point.abc);
    contents += marker(current, pointColor(state.point))
      + text([current[0] + 11, current[1] - 10], "Current", { class: "label-glow" });
    const el = setDiagram("bipyramid", state, contents);
    el.dataset.point = JSON.stringify(state.point.abc);
    el.dataset.path = JSON.stringify([p0, p1]);
    el.dataset.coverage = state.point.coverage;
    const abc = state.point.abc.map((value, i) => "ABC"[i] + " " + fmt(value, 4)).join(" · ");
    const region = grashofNames[state.point.grashof];
    const equality = state.point.planes.length && state.point.grashof === "change-point"
      ? " (" + state.point.planes.join(", ") + " = 0)" : "";
    const ground = state.point.degenerateGround && state.point.assembly !== "degenerate-ground"
      ? "Coincident ground" : "";
    $("metrics").textContent = [assemblyNames[state.point.assembly], ground, region && region + equality, abc]
      .filter(Boolean).join("  /  ");
  }

  let state = Atlas.view(...presets.partial);
  let playing = false;
  let frame = 0;
  let last = 0;
  let direction = 1;

  function headingUI() {
    const [lo, hi] = state.domain.tracks[state.component] || [0, 0];
    const control = $("heading");
    control.disabled = hi <= lo;
    control.value = hi > lo ? Math.round(1000 * (state.heading - lo) / (hi - lo)) : 0;
    const shown = state.domain.tracks.length ? fmt(deg(state.heading), 1) + "°" : "Unavailable";
    $("heading-value").value = shown;
    control.setAttribute("aria-valuetext", shown);
    $("play").disabled = control.disabled;
    $("play").textContent = playing ? "Pause headings" : "Play headings";
    $("play").setAttribute("aria-pressed", String(playing));
  }
  function updateGeometry() {
    const max = state.radial.reachable[1];
    $("radius").max = Math.ceil(1.16 * max * 100) / 100;
    $("radius").value = state.r;
    $("radius-value").value = fmt(state.r) + " m";
    sliderIDs.forEach((id, i) => {
      $(id).value = state.lengths[i];
      $(id + "-value").value = fmt(state.lengths[i]) + " m";
    });
    const tag = $("coverage");
    tag.className = "tag " + (state.point.coverage === "incomplete" ? "partial" : "complete");
    tag.textContent = state.point.assembly === "non-assemblable" ? "Target unreachable"
      : coverageNames[state.point.coverage];
    const selection = $("component");
    selection.replaceChildren(...state.domain.tracks.map(([lo, hi], i) => {
      const option = document.createElement("option");
      option.value = i;
      option.textContent = "Arc " + (i + 1) + " · " + fmt(deg(lo), 1) + "° to " + fmt(deg(hi), 1) + "°";
      return option;
    }));
    selection.hidden = state.domain.tracks.length < 2;
    selection.value = state.component;
    document.querySelectorAll("[data-preset]").forEach((button) => {
      const [lengths, r] = presets[button.dataset.preset];
      button.setAttribute("aria-pressed", String(geometryKey(state) === [...lengths, r].join(",")));
    });
    headingUI();
    armPanel(state);
    workspacePanel(state);
    slicePanel(state);
    atlasPanel(state);
  }
  function stop() {
    playing = false;
    cancelAnimationFrame(frame);
    last = 0;
  }
  function select(lengths, r, requested, message) {
    stop();
    direction = 1;
    state = Atlas.view(lengths, r, requested);
    $("status").textContent = message;
    updateGeometry();
  }
  document.querySelectorAll("[data-preset]").forEach((button) => button.addEventListener("click", () => {
    const [lengths, r, heading] = presets[button.dataset.preset];
    select(lengths, r, heading, "Example selected. The arm is paused.");
  }));
  $("radius").addEventListener("input", ({ currentTarget }) => {
    select(state.lengths, Number(currentTarget.value), Atlas.signed(state.heading),
      "New target on the same fixed-arm line. Playback paused.");
  });
  sliderIDs.forEach((id) => $(id).addEventListener("input", () => {
    const lengths = sliderIDs.map((slider) => Number($(slider).value));
    const limit = Math.ceil(1.16 * lengths.reduce((a, b) => a + b, 0) * 100) / 100;
    select(lengths, Math.min(state.r, limit), Atlas.signed(state.heading),
      "Arm design changed. The normalized line has been recomputed.");
  }));
  $("heading").addEventListener("input", ({ currentTarget }) => {
    stop();
    const [lo, hi] = state.domain.tracks[state.component];
    const progress = Number(currentTarget.value) / 1000;
    state.heading = progress === 1 ? hi : lo + (hi - lo) * progress;
    headingUI();
    armPanel(state);
  });
  $("component").addEventListener("change", ({ currentTarget }) => {
    stop();
    state.component = Number(currentTarget.value);
    const [lo, hi] = state.domain.tracks[state.component];
    state.heading = (lo + hi) / 2;
    $("status").textContent = "Selected a different feasible heading arc. Playback paused.";
    headingUI();
    armPanel(state);
  });
  function play(now) {
    if (!playing) return;
    const result = Atlas.advance(state, direction, last ? Math.min((now - last) / 1000, .05) * 1.2 : 0);
    state.heading = result.heading;
    direction = result.direction;
    last = now;
    headingUI();
    armPanel(state);
    frame = requestAnimationFrame(play);
  }
  $("play").addEventListener("click", () => {
    if (playing) {
      stop();
      $("status").textContent = "Paused at the current feasible heading.";
    } else {
      playing = true;
      $("status").textContent = "Tool point and geometry fixed. Sweeping feasible headings on this arc.";
      frame = requestAnimationFrame(play);
    }
    headingUI();
  });
  if (exporting) {
    document.body.classList.add("animation");
    window.paintPlanarFrame = ({ index, lengths, radius, heading, label }) => {
      select(lengths, radius, Atlas.signed(heading), label);
      const solved = Atlas.currentPose(state);
      const angularError = Math.atan2(Math.sin(state.heading - heading), Math.cos(state.heading - heading));
      if (!solved || Math.abs(angularError) > Atlas.TOL) {
        throw new Error("Frame " + index + " has no pose at the prescribed heading");
      }
      const identities = ["arm", "workspace", "slice", "bipyramid"].map((id) => $(id).dataset.mechanism);
      if (identities.some((id) => id !== geometryKey(state))) throw new Error("Frame panels disagree");
      $("animation-phase").textContent = label;
      $("animation-values").textContent = "Link 1 = " + fmt(lengths[0], 3)
        + "  ·  Link 2 = " + fmt(lengths[1], 3) + "  ·  Link 3 = " + fmt(lengths[2], 3)
        + "  ·  Virtual ground r = " + fmt(radius, 3) + " m";
      return { ...state.point, joints: solved.joints, residual: solved.residual };
    };
  }
  updateGeometry();
})();
