/* Audit the serialized OBJ, independently of the mesh builder's node decisions. */
"use strict";
const fs = require("node:fs");
const path = require("node:path");
const [repo, objDir, runs] = process.argv.slice(2);
const P = require(path.join(repo, "docs/paper/interactive/pointing_lab/uru_position.js"));
const inputs = fs.readFileSync(runs, "utf8").trim().split("\n").map(JSON.parse);

function audit(row) {
  const vertices = [], faces = [];
  for (const line of fs.readFileSync(path.join(objDir, row.outfile), "utf8").split("\n")) {
    if (line.startsWith("v ")) vertices.push(line.slice(2).split(" ").map(Number));
    else if (line.startsWith("f ")) faces.push(line.slice(2).split(" ").map(x => Number(x) - 1));
  }
  const tally = () => ({YES: 0, NO: 0, UNKNOWN: 0});
  const counts = {vertices: tally(), midpoints: tally(), centers: tally(),
    barycentric: tally(), area_uniform: tally()};
  const decide = p => P.decide(row.lengths, p, row.stops, {maxBoxes: 65536}).decision;
  const vertexVotes = vertices.map(p => {
    const vote = decide(p);
    counts.vertices[vote]++;
    return vote;
  });
  const edgeVotes = new Map(), areas = [];
  let area = 0, flaggedArea = 0, flaggedFaces = 0, creaseFaces = 0;
  let worstCreasePoint = null;
  const weights = [[1/3, 1/3, 1/3], [.6, .2, .2], [.2, .6, .2], [.2, .2, .6]];
  for (const face of faces) {
    const [a, b, c] = face.map(i => vertices[i]);
    const ab = b.map((v, i) => v - a[i]), ac = c.map((v, i) => v - a[i]);
    const triangleArea = Math.hypot(ab[1]*ac[2]-ab[2]*ac[1], ab[2]*ac[0]-ab[0]*ac[2],
      ab[0]*ac[1]-ab[1]*ac[0])/2;
    area += triangleArea;
    areas.push(area);
    let failed = face.some(i => vertexVotes[i] === "NO");
    for (let i = 0; i < 3; i++) {
      const u = face[i], v = face[(i + 1) % 3];
      const key = Math.min(u, v) * vertices.length + Math.max(u, v);
      if (!edgeVotes.has(key)) {
        const p = vertices[u].map((x, j) => (x + vertices[v][j]) / 2);
        const vote = decide(p);
        counts.midpoints[vote]++;
        edgeVotes.set(key, vote);
      }
      failed ||= edgeVotes.get(key) === "NO";
    }
    for (const [index, [u, v, w]] of weights.entries()) {
      const point = a.map((x, j) => u*x + v*b[j] + w*c[j]);
      const vote = decide(point);
      counts[index === 0 ? "centers" : "barycentric"][vote]++;
      failed ||= vote === "NO";
      if (index === 0 && vote === "NO" && Math.min(a[0],b[0],c[0]) < 0
          && Math.max(a[0],b[0],c[0]) > 0) {
        creaseFaces++;
        worstCreasePoint = point;
      }
    }
    if (failed) {
      flaggedArea += triangleArea;
      flaggedFaces++;
    }
  }
  let seed = 20261217;
  const random = () => ((seed = (Math.imul(1664525, seed) + 1013904223) >>> 0) / 2**32);
  for (let i = 0; i < 20000; i++) {
    const choice = area * random();
    let lo = 0, hi = areas.length - 1;
    while (lo < hi) {
      const mid = (lo + hi) >> 1;
      if (areas[mid] <= choice) lo = mid + 1;
      else hi = mid;
    }
    const [a, b, c] = faces[lo].map(i => vertices[i]);
    const root = Math.sqrt(random()), v = random();
    counts.area_uniform[decide(a.map((x, j) => (1-root)*x + root*(1-v)*b[j] + root*v*c[j]))]++;
  }
  return {outfile: row.outfile, n: row.n, phase: row.phase, vertices: vertices.length,
    faces: faces.length, counts, area, flaggedArea, flaggedFaces,
    flaggedFraction: flaggedArea / area, creaseFaces, creaseExample: worstCreasePoint,
    scope: "flagged face area counts each face once; sampled defects only"};
}

for (const input of inputs) console.log(JSON.stringify(audit(input)));
