"use strict";
const data = window.Uru02D1Data;
const at = id => document.getElementById(id);
const phase = at("phase"), heading = at("heading");
const number = value => new Intl.NumberFormat("en-US", {maximumFractionDigits: 6}).format(value);
let currentDownload;

function request(arm, profile, point, direction, limits, evidenceId) {
  return "uru02b=" + encodeURIComponent(JSON.stringify({geometry_id: arm, profile,
    lengths: data.arms[arm], target: point, direction, limits,
    target_provenance: "authored-decimal", direction_provenance: "derived-test",
    direction_count: 126, resolution: 52, frame: "base_xyz",
    units: "common_length_and_degrees", solver_version: "uru-02c-direct-position-v3",
    evidence_id: evidenceId}));
}

function showHeading() {
  const row = data.heading[Number(heading.value)];
  const q = request("W", "custom", [1.74,0,0], row.direction, data.w59, "02D1-W59");
  const host = at("w-result");
  host.replaceChildren();
  for (const [key, val] of [["Tip position", row.position], ["Requested heading", row.heading],
                            ["Full pointing", row.coverage]]) {
    const term = document.createElement("dt"), value = document.createElement("dd");
    term.textContent = key;
    value.textContent = val;
    host.append(term, value);
  }
  at("w-editor").href = "lab/uru.html?" + q;
  at("w-lab").href = "lab/index.html?lab=v2&family=A&" + q;
}

function draw(id, entries) {
  const canvas = at(id), ctx = canvas.getContext("2d");
  const target = data.target, zoom = at("zoom").checked, showOpen = at("open").checked;
  const center = zoom ? target : [0,0];
  const scale = Math.min(canvas.width, canvas.height) / (zoom ? .16 : 6.2);
  const p = (r, a) => [canvas.width / 2 + (r*Math.cos(a) - center[0]) * scale,
    canvas.height / 2 - (r*Math.sin(a) - center[1]) * scale];
  const [tx, ty] = p(Math.hypot(target[0], target[1]), Math.atan2(target[1], target[0]));
  function sector(lo, hi, alpha, beta, fill) {
    if (zoom) {
      const radial = Math.hypot(target[0], target[1]);
      const angle = Math.atan2(target[1], target[0]);
      if (radial < lo-.18 || radial > hi+.18 ||
          ![angle,angle+2*Math.PI,angle-2*Math.PI].some(v => v >= alpha-.12 && v <= beta+.12)) return;
    }
    const n = Math.max(1, Math.ceil((beta-alpha) * (zoom ? 75 : 25)));
    ctx.beginPath();
    ctx.moveTo(...p(lo, alpha));
    for (let i=0;i<=n;i++) ctx.lineTo(...p(hi, alpha + (beta-alpha)*i/n));
    for (let i=n;i>=0;i--) ctx.lineTo(...p(lo, alpha + (beta-alpha)*i/n));
    ctx.closePath();
    ctx.fillStyle = fill;
    ctx.fill();
  }
  ctx.clearRect(0, 0, canvas.width, canvas.height);
  if (showOpen) for (const [lo,hi,a,b] of entries.outer) sector(lo,hi,a,b,"#f3ce85");
  for (const [lo,hi,a,b] of entries.inner) sector(lo,hi,a,b,"#258074");
  ctx.strokeStyle = "#972715"; ctx.lineWidth = 2;
  ctx.beginPath(); ctx.arc(tx,ty,7,0,2*Math.PI); ctx.stroke();
  ctx.fillStyle = "#153f3b"; ctx.font = "14px system-ui";
  ctx.fillText("base XYZ · z = " + target[2].toFixed(8), 14, 21);
}

function replaceDownload(row) {
  if (currentDownload) URL.revokeObjectURL(currentDownload);
  currentDownload = URL.createObjectURL(new Blob([JSON.stringify(row,null,2)+"\n"],
    {type:"application/json"}));
  at("download-section").href = currentDownload;
}

function showSection() {
  const row = data.sections[Number(phase.value)];
  draw("b0", data.b0);
  draw("b1", row.cells);
  at("b0-label").textContent = "02D world cells · target OPEN · " + number(data.b0.evaluations) + " evaluations";
  at("b1-label").textContent = "B1 · target " + row.summary.decision + " · " +
    number(row.summary.evaluations) + " evaluations · open area " + number(row.summary.open_area);
  replaceDownload({method:"B1", target:data.target, stops:data.five, ...row});
}

at("disposition").textContent = data.disposition;
data.sections.forEach((row,index) => phase.add(new Option(
  row.summary.divisions + " strips · " + (row.summary.shift ? "half-shifted radial"
    : row.summary.seam > -Math.PI ? "rotated seam" : "centered"),index)));
phase.value="1";
for (const id of ["phase","zoom","open"]) at(id).addEventListener("change",showSection);
heading.addEventListener("change",showHeading);
at("download-table").href = URL.createObjectURL(new Blob([data.csv],{type:"text/csv"}));
at("arm10-editor").href = "lab/uru.html?" + request("10","five",data.target,[0,0,1],data.five,"02D1-10-cut");
at("arm09-editor").href = "lab/uru.html?" + request("09","five",data.gap,[0,0,1],data.five,"02D1-09-gap");
const table = document.createElement("table");
const titles = table.createTHead().insertRow();
for (const label of ["Method","Arm","Work quota","Physical probes","Build seconds","Surface"])
  titles.append(Object.assign(document.createElement("th"),{textContent:label}));
for (const row of data.pilots) {
  const tr = table.insertRow();
  for (const value of [row.method,row.arm,row.quota,row.controls?.map(x=>x.decision).join(" / ") || "—",
    number(row.elapsed_s),row.surface]) tr.insertCell().textContent=value;
}
at("pilot").append(table);
at("surface-reason").textContent = data.surfaceReason;
showHeading();
showSection();
