/* Read-only adapter around the pinned 02C position field and extractor. */
"use strict";
const fs = require("node:fs");
const path = require("node:path");
const {performance} = require("node:perf_hooks");

const [root, input, destination] = process.argv.slice(2);
const lab = path.join(root, "docs/paper/interactive/pointing_lab");
const Model = require(path.join(lab, "uru_model.js"));
const Position = require(path.join(lab, "uru_position.js"));
const Surface = require(path.join(lab, "uru_surface.js"));
const config = JSON.parse(fs.readFileSync(input, "utf8"));

function build(row) {
  const {id, lengths, stops, n, phase} = row;
  const start = performance.now();
  const model = Model.fields(lengths, stops);
  const step = 2 * model.scale * 1.035 / n;
  const shift = phase.map(value => step * value);
  const padded = phase.some(value => value !== 0) ? n + 2 : n;
  const extent = padded === n ? model.scale * 1.035 : step * padded / 2;
  const values = new Float64Array((padded + 1) ** 3);
  const ledger = {YES: 0, NO: 0, UNKNOWN: 0};
  const world = (x, y, z) => [x + shift[0], y + shift[1], z + shift[2]];
  let index = 0;
  for (let z = -padded / 2; z <= padded / 2; z++) {
    for (let y = -padded / 2; y <= padded / 2; y++) {
      for (let x = -padded / 2; x <= padded / 2; x++) {
        const p = world(x * step, y * step, z * step);
        let margin = model.reach(...p);
        if (margin > 0) {
          const {decision} = Position.decide(lengths, p, stops);
          ledger[decision]++;
          margin = decision === "YES" ? Math.min(margin, step / 2) : -step / 2;
        }
        values[index++] = margin > model.eps ? margin : Math.min(margin, 0);
      }
    }
  }
  function decide(x, y, z) {
    const p = world(x, y, z);
    return model.reach(...p) < -model.eps ? "NO"
      : Position.decide(lengths, p, stops, {maxBoxes: 65536}).decision;
  }
  const options = row.refined ? {decide, iterations: 7, mode: "confirmed", chordPasses: 4} : null;
  const mesh = Surface.extractGrid(values, extent, padded, options);
  const vertices = mesh.vertices.map(p => world(...p));
  const mode = row.refined ? "A-refined" : "A-fast";
  const key = row.key || [id, mode, n, phase.join("-")].join("_");
  const buildMs = performance.now() - start;
  const header = {id, method: mode, lengths, stops, n, effective_divisions: padded,
    step, phase, shift, scope: "numerical preview", ledger};
  const lines = ["# Work 02D frozen 02C comparator", "# " + JSON.stringify(header),
    ...vertices.map(p => "v " + p.join(" ")),
    ...mesh.faces.map(face => "f " + face.map(i => i + 1).join(" "))];
  const outfile = key + ".obj";
  fs.writeFileSync(path.join(destination, outfile), lines.join("\n") + "\n", {flag: "wx"});
  const buildAndWriteMs = performance.now() - start;
  const probes = (row.probes || []).map(target => ({
    target, position: Position.decide(lengths, target, stops, {maxBoxes: 65536}).decision,
  }));
  return {...header, outfile, faces: mesh.faces.length, buildMs, buildAndWriteMs,
    peak_rss_kib: process.resourceUsage().maxRSS,
    refinement: mesh.refinement || null, probes};
}

for (const row of config) console.log(JSON.stringify(build(row)));
