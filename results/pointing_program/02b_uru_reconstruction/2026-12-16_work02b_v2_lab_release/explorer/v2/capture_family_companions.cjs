/* Replay the public offline controls and capture their actual browser output. */
"use strict";

const assert = require("node:assert/strict");
const { createHash } = require("node:crypto");
const fs = require("node:fs/promises");
const path = require("node:path");
const { pathToFileURL } = require("node:url");
const { chromium } = require(process.env.PA_POINTING_PLAYWRIGHT || "playwright");

const lab = path.resolve(process.argv[2] || __dirname);
const groups = { BCD: ["B", "C", "D"], FG: ["F", "G"] };
const selection = process.argv[4] || "BCD";
const families = groups[selection];
if (!process.argv[3] || !families) {
  throw new Error("Usage: node capture_family_companions.cjs LAB OUTPUT_DIR [BCD|FG]");
}
const out = path.resolve(process.argv[3]);
const files = [
  "index.html", "v3.css", "pointing.css", "v2_preview.css", "families.css", "families_lab.js",
  "families_panels.js", "families_draw.js", "families_atlas.js", "families_robot.js",
  "families_workspace.js", "families_source.js", "families_sections.js", "families_bd.js",
  "families_c.js", "families_c_map.js", "families_evidence.js", "pointing_math.js",
  "live_workspace_mesh.js", "workspace_atlas/mesh_view.js", "workspace_atlas/sampled_view.js",
  "families_f.js", "families_g.js", "families_fg_evidence.js"
];
const TAU = 2 * Math.PI;
const close = (a, b) => assert(Math.abs(a - b) <= 2e-10, `${a} ≠ ${b}`);
const settle = page => page.evaluate(() => new Promise(resolve =>
  requestAnimationFrame(() => requestAnimationFrame(resolve))));
const select = (page, id, value) => page.locator("#pa-" + id).selectOption(value);
const range = (page, id, value) => page.locator("#pa-" + id).evaluate((input, value) => {
  input.value = String(value);
  input.dispatchEvent(new Event("input", { bubbles: true }));
}, value);
const read = page => page.evaluate(() => ({
  state: pointingFamilyLab.getState(),
  result: pointingFamilyLab.getResult(),
  pose: pointingFamilyLab.getDisplayedPose(),
  circle: document.getElementById("pa-circle-class").textContent,
  circleMeasure: document.getElementById("pa-circle-measure").textContent,
  arm: document.getElementById("pa-arm-read").textContent
}));
const button = (page, id) => page.locator("#pa-" + id).click();

async function capture() {
  await fs.mkdir(out, { recursive: true });
  const browser = await chromium.launch({ headless: true, executablePath: process.env.PA_POINTING_CHROME });
  const queryPoses = [];
  const run = { chrome: browser.version(), gifFrameDurationMs: 120,
    sourcesSha256: {}, captures: {} };
  try {
    for (const file of files) {
      run.sourcesSha256[file] = createHash("sha256").update(await fs.readFile(path.join(lab, file))).digest("hex");
    }
    const page = await browser.newPage({ viewport: { width: 1290, height: 970 },
      deviceScaleFactor: 1, offline: true, reducedMotion: "reduce" });
    const errors = [];
    page.on("pageerror", err => errors.push(err.message));
    page.on("requestfailed", req => errors.push(req.url()));
    page.on("request", req => {
      if (!req.url().startsWith("file:") && !req.url().startsWith("blob:")) errors.push(req.url());
    });

    function record(id, item) {
      const { state, pose } = item;
      if (!pose?.q) return;
      queryPoses.push({ label: id, family: state.family, lengths: state.lengths,
        p: pose.position, d: pose.direction, q: pose.q, kind: pose.kind });
    }

    for (const family of families) {
      const folder = path.join(out, family);
      const frames = path.join(folder, "plane");
      const joints = path.join(folder, "joint");
      await fs.mkdir(frames, { recursive: true });
      await fs.mkdir(joints, { recursive: true });
      const url = pathToFileURL(path.join(lab, "index.html"));
      url.search = "?lab=v2&family=" + family;
      await page.goto(url.href);
      await page.waitForFunction(() => window.pointingFamilyLab?.getResult());
      const sectionPreset = family === "G" ? "section" : "partial";
      await page.locator('[data-family-preset="'+sectionPreset+'"]').click();
      await button(page, "slides");
      for (let i = 0; i < 5; i++) await button(page, "slide-next");
      await select(page, "direction-mode", "sweep");
      await settle(page);
      const initial = await read(page);
      assert.equal(initial.state.family, family);
      assert.equal(initial.state.slide, 5);
      assert.equal(initial.result.classification.kind, "PARTIAL");
      const pane = page.locator("#pa-heading-panel");
      assert(await pane.isVisible());

      const sweeps = [];
      for (let index = 0; index < 2; index++) {
        if (family === "C" && index === 1) await button(page, "align-plane");
        else await range(page, "lambda", family === "C" || index === 1 ? 90 : 0);
        await settle(page);
        const first = await read(page);
        const expected = family === "G" ? (index ? "partial" : "full") :
          (index ? "full" : "partial");
        assert.equal(first.result.section.status, expected);
        if (family === "G" && index === 1) {
          assert.equal(first.result.section.measure, 0);
          assert.deepEqual(first.result.section.singletons, [0, Math.PI]);
          assert.equal(first.result.section.unresolved.length, 0);
        }
        assert.equal(first.state.directionMode, "sweep");
        const lambda = first.state.lambda;
        const heading = { lambdaDegrees: lambda * 360 / TAU, sectionStatus: first.result.section.status,
          sectionMethod: first.result.section.method,
          lowerDegrees: first.result.section.measure * 360 / TAU,
          upperDegrees: first.result.section.upperMeasure * 360 / TAU,
          continuous: first.result.section.continuous,
          intervalCount: first.result.section.intervals.length,
          unresolvedCount: first.result.section.unresolved.length,
          contactDegrees: first.result.section.singletons.map(beta => beta * 360 / TAU),
          statusLabel: first.circle, extentLabel: first.circleMeasure };
        sweeps.push(heading);
        for (let i = 0; i < 32; i++) {
          const frame = 32 * index + i;
          await range(page, "beta", 360 * i / 32);
          await settle(page);
          const item = await read(page);
          const { state, result, pose } = item;
          assert.deepEqual(state.lengths, initial.state.lengths);
          assert.deepEqual(state.p, initial.state.p);
          close(state.lambda, lambda);
          assert.equal(state.trace, null);
          assert.equal(result.classification.kind, initial.result.classification.kind);
          assert.equal(result.section.status, heading.sectionStatus);
          if (result.requested.feasible !== true) assert.notEqual(pose?.kind, "requested");
          record(family + "-section-" + frame, item);
          await pane.screenshot({ path: path.join(frames, `${String(frame).padStart(3, "0")}.png`),
            animations: "disabled" });
        }
      }

      // Print the selected nontrivial comparison at a feasible direction.
      // On G's second meridian beta=0 is its north-pole contact.
      const printableBetaDegrees = family === "G" ? 0 : 60;
      await range(page, "beta", printableBetaDegrees);
      await settle(page);
      assert.equal((await read(page)).result.requested.feasible, true);
      await page.pdf({ path: path.join(folder, "pointing-slide.pdf"), printBackground: true,
        preferCSSPageSize: true });

      await button(page, "dashboard");
      const articulationPreset = family === "G" ? "regular" : "full";
      await page.locator('[data-family-preset="'+articulationPreset+'"]').click();
      await button(page, "slides");
      for (let i = 0; i < 5; i++) await button(page, "slide-prev");
      await page.locator("#pa-axes").check();
      await select(page, "animation", "joint");
      await settle(page);
      assert.equal((await read(page)).state.slide, 0);
      const hardware = page.locator('.pa-main > .panel[data-pa-slide="0"]');
      const articulationLengths = (await read(page)).state.lengths;
      await range(page, "progress", 0);
      await settle(page);
      const nominal = (await read(page)).pose.q;
      for (let i = 0; i < 60; i++) {
        // Sample inside each 12-frame interval so an exact rounded boundary
        // cannot be attributed to either of the two equal neutral poses.
        const phase = Math.round((i + .25) * 1000 / 60);
        const active = Math.floor(i / 12);
        await range(page, "progress", phase);
        await settle(page);
        const item = await read(page);
        const { state, pose } = item;
        assert.equal(state.animation.mode, "joint");
        assert.equal(state.trace, null);
        assert.deepEqual(state.lengths, articulationLengths);
        assert.equal(pose?.kind, "demo");
        assert(item.arm.includes("Source FK · R" + (active + 1)));
        assert.deepEqual(state.p, pose.position);
        assert.deepEqual(state.d, pose.direction);
        for (const [axis, angle] of pose.q.entries()) if (axis !== active) close(angle, nominal[axis]);
        if (i % 12 === 6) assert(Math.abs(pose.q[active] - nominal[active]) > .8);
        record(family + "-articulation-" + i, item);
        await hardware.screenshot({ path: path.join(joints, `${String(i).padStart(3, "0")}.png`),
          animations: "disabled" });
      }
      run.captures[family] = {
        entry: url.search, sphere: initial.result.classification.kind,
        lengths: initial.state.lengths, target: initial.state.p, sweeps,
        planeFrames: 64, jointFrames: 60, articulationLengths,
        joints: ["R1", "R2", "R3", "R4", "R5"], printableBetaDegrees
      };
      console.log(`Captured Family ${family}: 64 section frames, 60 FK frames and one printable pointing slide.`);
    }
    assert.deepEqual(errors, []);
    for (const file of files) {
      const now = createHash("sha256").update(await fs.readFile(path.join(lab, file))).digest("hex");
      assert.equal(now, run.sourcesSha256[file], file + " changed during capture");
    }
    await fs.writeFile(path.join(out, "capture-run.json"), JSON.stringify(run, null, 2) + "\n");
    await fs.writeFile(path.join(out, "browser-poses.json"), JSON.stringify(queryPoses) + "\n");
    console.log(`Captured ${queryPoses.length} rendered poses in offline Chrome ${browser.version()}.`);
  } finally {
    await browser.close();
  }
}
capture().catch(error => { console.error(error); process.exitCode = 1; });
