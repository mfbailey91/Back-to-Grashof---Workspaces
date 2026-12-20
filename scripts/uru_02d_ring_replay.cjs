/* Independently replay the 02D cylindrical angular estimates against 02C point decisions. */
"use strict";
const fs = require("node:fs");
const path = require("node:path");
const [repo, input] = process.argv.slice(2);
const P = require(path.join(repo, "docs/paper/interactive/pointing_lab/uru_position.js"));
const {stops, rings} = JSON.parse(fs.readFileSync(input));
const results = [];
for (const ring of rings) {
  const counts = {YES: 0, NO: 0, UNKNOWN: 0};
  let disagreements = 0, open = 0;
  const examples = [];
  const inside = (arcs, angle) => arcs.some(([lo, hi]) => lo <= angle && angle <= hi);
  for (let i = 0; i < 7200; i++) {
    const angle = (2 * Math.PI * i) / 7200;
    const target = [ring.radius * Math.cos(angle), ring.radius * Math.sin(angle), ring.height];
    const checked = P.decide(ring.lengths, target, stops).decision;
    counts[checked]++;
    const estimate = inside(ring.inner, angle) ? "YES" : inside(ring.outer, angle) ? "UNKNOWN" : "NO";
    if (estimate === "UNKNOWN") open++;
    if (checked !== estimate) {
      disagreements++;
      if (examples.length < 10) examples.push({angle, target, checked, estimate});
    }
  }
  results.push({arm: ring.arm, height: ring.height, radius: ring.radius,
    queries: 7200, counts, disagreements, open, examples});
}
console.log(JSON.stringify({scope: "finite agreement on four regression rings", results}, null, 2));
if (results.some(row => row.disagreements > 0)) process.exitCode = 1;
