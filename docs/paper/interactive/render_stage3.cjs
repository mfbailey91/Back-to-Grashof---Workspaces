"use strict";

const assert = require("node:assert/strict");
const crypto = require("node:crypto");
const fs = require("node:fs/promises");
const path = require("node:path");
const { pathToFileURL } = require("node:url");
const { chromium } = require(process.env.PA02B_PLAYWRIGHT_MODULE || "playwright");
const timeline = require("./stage3_timeline.cjs");

const WIDTH = 1280;
const HEIGHT = 780;
const hash = (bytes) => crypto.createHash("sha256").update(bytes).digest("hex");
const id = (i) => String(i).padStart(4, "0");
const json = (obj) => JSON.stringify(obj) + "\n";

async function exists(file) {
  return fs.stat(file).then(() => true, (error) => {
    if (error.code !== "ENOENT") throw error;
    return false;
  });
}
async function atomic(file, bytes) {
  await fs.writeFile(file + ".tmp", bytes);
  await fs.rename(file + ".tmp", file);
}

async function render() {
  const [html, out] = process.argv.slice(2);
  if (!html || !out) throw new Error("Usage: node render_stage3.cjs STAGE2_HTML OUTPUT_DIR");
  const ledger = timeline.verify(timeline.frames());
  const { rows, maxStep, maxResidual } = ledger;
  const browser = await chromium.launch({
    executablePath: process.env.PA02B_CHROME_PATH, headless: true,
  });
  try {
    const context = await browser.newContext({ viewport: { width: WIDTH, height: HEIGHT }, offline: true });
    const page = await context.newPage();
    const url = pathToFileURL(path.resolve(html));
    url.search = "animation";
    await page.goto(url.href);
    const sources = await Promise.all([html, __filename, require.resolve("./planar_adapter.js"),
      require.resolve("./stage3_timeline.cjs")].map(async (file) => [path.basename(file), hash(await fs.readFile(file))]));
    const identity = {
      schema: "pa02b3_planar_animation_v1", browser: browser.version(), width: WIDTH, height: HEIGHT,
      fps: timeline.FPS, frames: rows.length, cuts_s: timeline.cuts, sources: Object.fromEntries(sources),
      max_step_m: maxStep, max_fk_residual_m: maxResidual, branch: "elbow_up",
      pose_tolerance_normalized: 1e-12, arm_camera_scale: 64, workspace_camera_scale: 99 / 2.8,
    };
    const identityPath = path.join(out, "timing.json");
    const framesDir = path.join(out, "frames");
    const stillsDir = path.join(out, "stills");
    await fs.mkdir(framesDir, { recursive: true });
    await fs.mkdir(stillsDir, { recursive: true });
    if (await exists(identityPath)) {
      assert.deepEqual(JSON.parse(await fs.readFile(identityPath, "utf8")), identity, "Stale render identity");
    } else await atomic(identityPath, json(identity));
    await atomic(path.join(out, "states.ndjson"), rows.map(json).join(""));
    await page.emulateMedia({ media: "screen" });
    for (const row of rows) {
      const image = path.join(framesDir, id(row.index) + ".png");
      const checkpoint = path.join(framesDir, id(row.index) + ".sha256");
      if (await exists(checkpoint)) {
        assert.equal(hash(await fs.readFile(image)), (await fs.readFile(checkpoint, "utf8")).trim());
        if (!row.still || await exists(path.join(stillsDir, row.still + ".svg"))) continue;
      }
      const actual = await page.evaluate((frame) => window.paintPlanarFrame(frame), row);
      assert.equal(actual.coverage, row.point.coverage, "Frame classification mismatch");
      assert.equal(actual.assembly, row.point.assembly);
      assert.deepEqual(actual.x, row.point.x);
      for (let i = 0; i < 4; i++) {
        assert.ok(Math.hypot(...actual.joints[i].map((v, j) => v - row.pose.joints[i][j])) < 1e-10,
          "Frame pose differs from the sequence ledger");
      }
      const png = await page.screenshot();
      await atomic(image, png);
      if (row.still) {
        await atomic(path.join(stillsDir, row.still + ".png"), png);
        const svg = await page.evaluate(() => {
          const NS = "http://www.w3.org/2000/svg";
          const root = document.createElementNS(NS, "svg");
          root.setAttribute("xmlns", NS);
          root.setAttribute("width", innerWidth);
          root.setAttribute("height", innerHeight);
          function add(tag, attrs, value) {
            const el = document.createElementNS(NS, tag);
            Object.entries(attrs).forEach(([k, v]) => el.setAttribute(k, v));
            if (value !== undefined) el.textContent = value;
            root.append(el);
          }
          add("style", {}, "text{font:12px system-ui;fill:#203943}.label-glow{paint-order:stroke;stroke:white;stroke-width:3px;stroke-linejoin:round}");
          add("rect", { width: "100%", height: "100%", fill: "#f5f4ef" });
          for (const el of document.querySelectorAll(".card, #animation-description")) {
            const { x, y, width, height } = el.getBoundingClientRect();
            add("rect", { x, y, width, height, rx: "9", fill: getComputedStyle(el).backgroundColor,
              stroke: "#d5dedb" });
          }
          for (const el of document.querySelectorAll(".card .key i")) {
            const { x, y, width, height } = el.getBoundingClientRect();
            const style = getComputedStyle(el);
            add("rect", { x, y, width, height: Math.max(height, 1), rx: "1",
              fill: style.backgroundColor === "rgba(0, 0, 0, 0)" ? style.borderTopColor : style.backgroundColor });
          }
          for (const selector of ["h1", "#animation-phase", "#animation-values", "#coverage",
                                  ".card h2", ".card .hint", ".card .key span", "#metrics", "#slice-region"]) {
            for (const el of document.querySelectorAll(selector)) {
              const box = el.getBoundingClientRect();
              const style = getComputedStyle(el);
              add("text", { x: box.x + (el.querySelector("i") ? 21 : 0), y: box.y + parseFloat(style.fontSize), style: "font-size:"
                + style.fontSize + ";font-weight:" + style.fontWeight },
              el.textContent.trim().replace(/\s+/g, " "));
            }
          }
          for (const graph of document.querySelectorAll(".card svg")) {
            const { x, y, width, height } = graph.getBoundingClientRect();
            const copy = graph.cloneNode(true);
            Object.entries({ x, y, width, height }).forEach(([k, v]) => copy.setAttribute(k, v));
            root.append(copy);
          }
          return new XMLSerializer().serializeToString(root);
        });
        await atomic(path.join(stillsDir, row.still + ".svg"), svg + "\n");
        const printPage = await context.newPage();
        try {
          await printPage.setContent('<!doctype html><style>@page{margin:0}html,body{margin:0}svg{display:block}</style>' + svg);
          await printPage.pdf({
            path: path.join(stillsDir, row.still + ".pdf"), width: WIDTH + "px", height: HEIGHT + "px",
            printBackground: true,
          });
        } finally {
          await printPage.close();
        }
      }
      await atomic(checkpoint, hash(png) + "\n");
      if ((row.index + 1) % 180 === 0) console.log("Rendered " + (row.index + 1) + "/" + rows.length);
    }
    console.log("Verified and rendered " + rows.length + " synchronized frames.");
  } finally {
    await browser.close();
  }
}

render().catch((error) => {
  console.error(error);
  process.exitCode = 1;
});
