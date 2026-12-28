#!/usr/bin/env node
"use strict";

const assert = require("node:assert/strict");
const fs = require("node:fs");
const vm = require("node:vm");
const exact = require("./families_b_atlas_exact.js");

const rings = exact.rayAtlas([5, 7, 5], 0);
assert.deepEqual(rings.fullIntervals, []);
assert.deepEqual(rings.fullPoints.map(event => event.radius), [1, 7]);
assert.deepEqual(rings.fullPoints.map(event => event.normalizedRadius), [1 / 18, 7 / 24]);
assert.ok(rings.fullPoints.every(event => event.dimension === 0));
assert.ok(rings.fullPoints.every(event => event.revolvedDimension === 1));
assert.ok(rings.fullPoints.every(event => event.inclusion === "closed"));

const scaledRings = exact.rayAtlas([0.5, 0.7, 0.5], 0).fullPoints;
assert.deepEqual(scaledRings.map(event => event.radius), [0.1, 0.7]);
const irrationalRing = exact.rayAtlas([3, 4, 3], 0).fullPoints;
const irrationalEvent = irrationalRing.find(event => event.algebraicRadiusSquared !== null);
assert.ok(irrationalEvent);
assert.ok(Math.abs(irrationalEvent.radius - Math.sqrt(2)) < 2e-16);
assert.equal(irrationalEvent.algebraicRadiusSquared, "2");
assert.deepEqual(irrationalEvent.algebraicConditions, [
  "inclination=0", "0<=r2<c2", "r2<=a2", "b2=a2+c2-r2",
]);
assert.equal(exact.classify([3, 4, 3], [1, 1, 0]).kind, "FULL");

let exceptionalExpected = 0, exceptionalFound = 0;
for (let a = 1; a <= 12; a++) for (let b = 1; b <= 12; b++) for (let c = 1; c <= 12; c++) {
  const radiusSquared = a * a + c * c - b * b;
  if (!(radiusSquared > 0 && radiusSquared < Math.min(a * a, c * c))) continue;
  exceptionalExpected++;
  if (exact.rayAtlas([a, b, c], 0).fullPoints.some(
    event => Math.abs(event.radius - Math.sqrt(radiusSquared)) <= 1e-13 * Math.sqrt(radiusSquared)
  )) exceptionalFound++;
}
assert.equal(exceptionalExpected, 81);
assert.equal(exceptionalFound, exceptionalExpected);

const near = exact.classify([5, 7, 5], [7, 0, 1e-12]);
assert.equal(near.kind, "PARTIAL");
assert.equal(near.fullMarginsSquared[1], "-1/1000000000000000000000000");
assert.equal(near.fullMarginsSquared[2], "1/1000000000000000000000000");

const noncardinal = exact.classify([0.5, 1, 0.2], [0.5, 0.5, 0]);
assert.equal(noncardinal.kind, "FULL");
assert.equal(noncardinal.method, "EXACT_CARTESIAN_QUADRATIC_SURD_SIGNS");
assert.equal(noncardinal.fullMarginsSquared[1].kind, "quadratic-surd");
assert.equal(noncardinal.fullMarginsSquared[2].kind, "quadratic-surd");
assert.equal(noncardinal.fullMarginsSquared[1].radicand, "1/2");
assert.equal(noncardinal.fullMarginsSquared[1].sign, 1);
assert.equal(noncardinal.fullMarginsSquared[2].sign, 1);

const origin = exact.classify([3, 5, 4], [0, 0, 0]);
assert.equal(origin.kind, "FULL");
assert.equal(origin.branch, "exceptional-r<c");

const nominal = exact.rayAtlas([0.5, 1, 0.2], 0);
assert.equal(nominal.fullIntervals.length, 1);
assert.ok(Math.abs(nominal.fullIntervals[0].lowerRadius - 0.7) < 2e-15);
assert.ok(Math.abs(nominal.fullIntervals[0].upperRadius - 1.3) < 2e-15);
assert.equal(nominal.fullIntervals[0].lowerInclusive, true);
assert.equal(nominal.fullIntervals[0].upperInclusive, true);
assert.equal(exact.classify([0.5, 1, 0.2], [0, 0, 0.8]).kind, "PARTIAL");
const switchContact = exact.classify([0.5, 0.6, 0.2], [0.2, 0, 0]);
assert.equal(switchContact.branch, "ordinary-r>=c");
assert.ok(switchContact.generators.includes("branch:r=c"));

const zeroTool = exact.rayAtlas([0.5, 1, 0], 0);
assert.equal(zeroTool.fullIntervals.length, 1);
assert.ok(Math.abs(zeroTool.fullIntervals[0].lowerRadius - 0.5) < 2e-15);
assert.ok(Math.abs(zeroTool.fullIntervals[0].upperRadius - 1.5) < 2e-15);

for (const scale of [0.01, 1, 100]) {
  const lengths = [0.5 * scale, scale, 0.2 * scale];
  for (const point of [[0.8 * scale, 0, 0], [0, 0.8 * scale, 0], [-0.8 * scale, -0, 0]]) {
    assert.equal(exact.classify(lengths, point).kind, "FULL");
  }
  assert.equal(
    exact.classify(lengths, [0.78 * scale, 0, 0.35 * scale]).kind,
    exact.classify(lengths, [0, 0.78 * scale, -0.35 * scale]).kind,
  );
}

for (const angle of [0.2, 0.7, 1.4]) {
  const point = [0.8 * Math.cos(angle), 0.8 * Math.sin(angle), 0];
  assert.equal(exact.classify([0.5, 1, 0.2], point).kind, "FULL");
}
assert.deepEqual(
  exact.classify([0.5, 1, 0.2], [-0.8, 0, 0]),
  exact.classify([0.5, 1, 0.2], [-0.8, -0, 0]),
);

const upper = exact.rayAtlas([0.5, 1, 0.2], Math.PI / 2);
const lower = exact.rayAtlas([0.5, 1, 0.2], -Math.PI / 2);
assert.deepEqual(
  upper.events.map(event => [event.radius, event.kind, event.revolvedDimension]),
  lower.events.map(event => [event.radius, event.kind, event.revolvedDimension]),
);
assert.ok(upper.events.every(event => event.revolvedDimension === 0));
assert.ok(upper.intervals.every(interval => interval.revolvedDimension === 1));
assert.ok(nominal.intervals.every(interval => interval.revolvedDimension === 2));

let gridCount = 0;
for (let a = 1; a <= 5; a++) for (let b = 1; b <= 7; b++) for (let c = 0; c <= 5; c++) {
  for (let i = 0; i <= 36; i++) for (let j = -12; j <= 12; j++) {
    const radial = i / 2, height = j / 2;
    const nearDistance = Math.hypot(radial - a, height);
    const farDistance = Math.hypot(radial + a, height);
    const reachable = nearDistance <= b + c && farDistance >= Math.abs(b - c);
    const full = radial >= c ? nearDistance + c <= b && b + c <= farDistance :
      height === 0 && radial <= a && b * b === a * a + c * c - radial * radial;
    assert.equal(
      exact.classify([a, b, c], [radial, 0, height]).kind,
      full ? "FULL" : reachable ? "PARTIAL" : "NONE",
    );
    gridCount++;
  }
}
assert.equal(gridCount, 194250);

// Exercise the browser-global path without loading or changing the Lab DOM.
const browserContext = vm.createContext({});
vm.runInContext(
  fs.readFileSync(require.resolve("./families_b_atlas_exact.js"), "utf8"),
  browserContext,
  {filename:"families_b_atlas_exact.js"},
);
assert.equal(typeof browserContext.PointingFamiliesBAtlasExact?.rayAtlas, "function");
assert.deepEqual(
  JSON.parse(JSON.stringify(
    browserContext.PointingFamiliesBAtlasExact.rayAtlas([5, 7, 5], 0).fullPoints,
  )).map(event => event.radius),
  [1, 7],
);

assert.throws(() => exact.classify([1, 1, 0], [Infinity, 0, 0]), /finite/);
assert.throws(() => exact.rayAtlas([1, 1, 0], Math.PI), /inclination/);

process.stdout.write(`${JSON.stringify({
  status:"PASS",
  rings:rings.fullPoints,
  nearOuterKind:near.kind,
  noncardinalQuadraticSurd:noncardinal.fullMarginsSquared.slice(1),
  nominalFullInterval:nominal.fullIntervals[0],
  analyticalGridComparisons:gridCount,
  claimBoundary:rings.claimBoundary,
}, null, 2)}\n`);
