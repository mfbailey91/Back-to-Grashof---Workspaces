"use strict";
const {cases, phases, sectionCsv} = window.Uru02DReview;
const byId = id => document.getElementById(id);
const arm = byId("case"), probe = byId("point"), quantity = byId("quantity");
const active = layer => byId("layers").querySelector('[data-layer="' + layer + '"]').checked;
let selectedFile = null;
let selectedArm = null;
let meshRequest = 0;
const names = {"10-pocket":"10 · hidden pocket", "09-gap":"09 · false bridge",
  "W-reentry":"W · separated intervals", "06-edge":"06 · edge-midpoint defects",
  "02-crease":"02 · yaw crease", "10-thin":"10 · narrow free wrist"};
const descriptions = {
  "10-pocket": "All eight old cell corners were excluded. Both prototypes find a positive-width local neighborhood here. Broad blind discovery still reaches its budget.",
  "09-gap": "The two allowed endpoints flank an excluded midpoint. Both frozen meshes bridge the gap.",
  "W-reentry": "From the origin the ray enters, leaves, re-enters and leaves. The tight Cartesian replay has budget exits at five endpoints.",
  "06-edge": "The 02C refined mesh had zero excluded centers and 315 excluded edge midpoints.",
  "02-crease": "The phase sweep exposes a sensitivity to grids shifted across x = 0.",
  "10-thin": "Six free-wrist cell controls find interior. The cylindrical reduction is unsupported for this profile.",
};

function lineText(host, title, value) {
  const term = document.createElement("dt"), detail = document.createElement("dd");
  term.textContent = title;
  detail.textContent = value;
  host.append(term, detail);
}

function chart(record, row) {
  const canvas = byId("cut"), ctx = canvas.getContext("2d");
  const {width, height} = canvas;
  const size = record.lengths.reduce((a,b) => a+b, 0);
  const limit = size * 1.05;
  const scale = Math.min(width, height) / (2 * limit);
  const px = x => width / 2 + x * scale;
  const py = y => height / 2 - y * scale;
  ctx.clearRect(0, 0, width, height);
  ctx.strokeStyle = "#d1ded9"; ctx.lineWidth = 1; ctx.setLineDash([]);
  ctx.beginPath(); ctx.moveTo(0, py(0)); ctx.lineTo(width, py(0));
  ctx.moveTo(px(0), 0); ctx.lineTo(px(0), height); ctx.stroke();
  ctx.fillStyle = "#173c40"; ctx.font = "15px system-ui";
  ctx.fillText("+x", width - 29, py(0) - 7); ctx.fillText("+y", px(0) + 7, 18);
  const reach = quantity.value === "reach", section = row.cutaway;
  const traceContour = (segments, color, dash) => {
    ctx.strokeStyle = color; ctx.lineWidth = 2; ctx.setLineDash(dash);
    ctx.beginPath();
    for (const [[x,y],[u,v]] of segments) {
      ctx.moveTo(px(x), py(y)); ctx.lineTo(px(u), py(v));
    }
    ctx.stroke();
  };
  if (section && active("ideal")) traceContour(reach ? section.ideal_reach : section.ideal_full, "#69878d", [5, 4]);
  if (section && reach && active("limited")) {
    traceContour(section.A_fast, "#5a88a4", [2, 3]);
    traceContour(section.A_refined, "#277e75", []);
  }
  const defect = reach && ((row.reference === "YES" && row["A-refined"] === "OUT") ||
                           (row.reference === "NO" && row["A-refined"] === "IN"));
  if ((defect && (active("defects") || active("lost"))) ||
      (!defect && (active("limited") || active("contacts") || active("unresolved")))) {
    ctx.fillStyle = defect ? "#bc5034" : row.reference === "YES" ? "#14816e" : "#93591c";
    ctx.beginPath(); ctx.arc(px(row.x), py(row.y), 7, 0, 2*Math.PI); ctx.fill();
  }
  byId("cut-caption").textContent = section
    ? "Base XY at z = " + section.z.toPrecision(7) + ". Gray dashed ideal. Blue dotted A-fast. Teal A-refined."
    : "Target locator in base XY for the narrow free-wrist control.";
}

function showTrace(record) {
  const host = byId("trace"), trace = record.section;
  host.replaceChildren();
  if (quantity.value !== "reach") {
    host.textContent = record.id === "10-thin"
      ? "Use the Lab for the free-wrist profile's point coverage."
      : "The standard five-stop proof excludes full pointing across this profile.";
    return;
  }
  if (trace) {
    const p = document.createElement("p"), bar = document.createElement("span");
    p.textContent = "B " + (record.id === "09-gap" ? "height" : "radial") +
      " sweep · " + trace.transitions.length + " bracketed transitions";
    bar.className = "track";
    const [lo, hi] = trace.formal_outer;
    bar.setAttribute("aria-label", "Green estimated interior, hatched open, gray estimated exterior");
    for (const kind of ["outer", "inner"]) {
      if (kind === "outer" && !active("unresolved")) continue;
      for (const [a, b] of trace[kind]) {
        const mark = document.createElement("i");
        mark.className = kind;
        mark.style.left = 100 * (a - lo) / (hi - lo) + "%";
        mark.style.width = 100 * (b - a) / (hi - lo) + "%";
        bar.append(mark);
      }
    }
    host.append(p, bar);
  }
  if (record.rings) {
    const rings = document.createElement("p");
    const show = arcs => arcs.map(pair => pair.map(v => (v * 180 / Math.PI).toFixed(3) + "°").join(" to ")).join(" · ");
    rings.textContent = "r = 1.2, z = 0. Local inner arcs " + show(record.rings[0].local_inner) +
      ". After base yaw " + show(record.rings[0].limited_inner) + ".";
    host.append(rings);
  }
}

function render() {
  const record = cases[Number(arm.value)], row = record.points[Number(probe.value)];
  const q = row.request, reach = quantity.value === "reach";
  byId("description").textContent = descriptions[record.id];
  byId("profile").textContent = "Lengths " + record.lengths.join(", ") + " · lifted stops " +
    record.stops.map((s,i) => "q" + (i+1) + " " + (s ? s.join("…") + "°" : "free")).join(" · ") +
    " · requested " + q.requested_grid + " / effective " + q.effective_grid + " divisions for A";
  const host = byId("evidence");
  host.replaceChildren();
  lineText(host, "Target, base XYZ", q.target.join(", "));
  lineText(host, "Independent point replay", row.reference + " · " + row.reference_evidence.reason);
  if (reach) {
    lineText(host, "Serialized A-fast / A-refined membership", row["A-fast"] + " / " + row["A-refined"]);
    lineText(host, "Cylindrical cell", row["B-cell"] + " estimate · " + row.cylindrical_cell.reason);
    lineText(host, "Cartesian cell", row["C-cell"] + " estimate · " + row.cartesian_cell.reason);
  } else {
    lineText(host, "Full pointing", record.id === "10-thin" ? "See per-target Lab evidence."
      : "EXCLUDED for the standard five-stop profile");
  }
  const witness = row.cylindrical_validated_witness || row.cartesian_validated_witness ||
    row.reference_evidence.witness;
  if (witness) lineText(host, "Legal lift, independently replayed",
    witness.q_deg.map(v => v.toFixed(5) + "°").join(", "));
  const request = {geometry_id:record.arm, lengths:record.lengths, target:q.target,
    direction:q.direction, profile:record.id === "10-thin" ? "custom" : "five", limits: record.stops,
    target_provenance:q.provenance, direction_provenance:q.direction_provenance,
    resolution:q.effective_grid, direction_count:q.heading_count,
    solver_version:q.solver, evidence_id:q.request_id, frame:q.frame, units:q.units};
  const encoded = "uru02b=" + encodeURIComponent(JSON.stringify(request));
  byId("editor").href = "lab/uru.html?" + encoded;
  byId("robot").href = "lab/index.html?lab=v2&family=A&" + encoded;
  if (selectedFile) URL.revokeObjectURL(selectedFile);
  selectedFile = URL.createObjectURL(new Blob([JSON.stringify(row, null, 2) + "\n"],
    {type: "application/json"}));
  byId("json").href = selectedFile;
  byId("json").download = record.id + "-" + row.index + ".json";
  const obj = byId("obj");
  selectedArm = record.id === "10-thin" ? null : record.arm;
  meshRequest++;
  obj.hidden = record.id === "10-thin";
  if (!obj.hidden) obj.href = "meshes/" + selectedArm + "_A-refined.obj";
  else obj.removeAttribute("href");
  chart(record, row);
  showTrace(record);
}

function resetTargets() {
  probe.replaceChildren();
  for (const p of cases[Number(arm.value)].points) {
    probe.add(new Option("#" + (p.index + 1) + " · " + p.reference, p.index));
  }
  render();
}
cases.forEach((record, index) => arm.add(new Option(names[record.id], index)));
arm.addEventListener("change", resetTargets);
probe.addEventListener("change", render);
quantity.addEventListener("change", render);
byId("layers").addEventListener("change", render);
byId("section-csv").href = URL.createObjectURL(new Blob([sectionCsv], {type: "text/csv"}));
byId("obj").addEventListener("click", event => {
  event.preventDefault();
  if (!selectedArm) return;
  const armId = selectedArm, requestId = ++meshRequest;
  const script = document.createElement("script");
  script.src = "meshes/" + armId + "_A-refined.download.js";
  script.onload = () => {
    const text = window.uru02dMeshDownload;
    delete window.uru02dMeshDownload;
    script.remove();
    if (requestId !== meshRequest || typeof text !== "string") return;
    const url = URL.createObjectURL(new Blob([text], {type: "text/plain"}));
    const download = document.createElement("a");
    download.href = url;
    download.download = armId + "_A-refined.obj";
    download.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  };
  script.onerror = () => { script.remove(); };
  document.head.append(script);
});
const table = document.createElement("table");
const head = table.createTHead().insertRow();
for (const text of ["Divisions", "Grid offset (steps)", "Triangles", "Excluded centers", "Flagged area", "Crease center failures"]) {
  const th = document.createElement("th"); th.textContent = text; head.append(th);
}
for (const item of phases) {
  const row = table.insertRow();
  for (const text of [item.n, item.phase.join(", "), item.faces, item.counts.centers.NO,
    (100 * item.flaggedFraction).toFixed(3) + "%", item.creaseFaces]) {
    row.insertCell().textContent = text;
  }
}
byId("phases").append(table);
resetTargets();
