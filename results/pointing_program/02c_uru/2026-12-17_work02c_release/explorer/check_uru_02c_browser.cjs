/* Offline real-browser checks for the Work 02C refined-boundary review. */
"use strict";

const assert = require("node:assert/strict");
const crypto = require("node:crypto");
const fs = require("node:fs/promises");
const path = require("node:path");
const {pathToFileURL} = require("node:url");
const {chromium} = require(process.env.PA_POINTING_PLAYWRIGHT || "playwright");

const root = path.resolve(process.argv[2] || __dirname);
const output = process.argv[3] && path.resolve(process.argv[3]);
const artifact = pathToFileURL(path.join(root, "review.html")).href;

function requestFrom(href, base) {
  const encoded = new URL(href, base).searchParams.get("uru02b");
  assert(encoded, `missing URU request in ${href}`);
  return JSON.parse(encoded);
}

async function downloadedText(page, locator) {
  const [download] = await Promise.all([page.waitForEvent("download"), locator.click()]);
  const saved = await download.path();
  assert(saved, "completed download has no retained file");
  return {name: download.suggestedFilename(), text: await fs.readFile(saved, "utf8")};
}

async function alphaCensus(page, selector) {
  return page.locator(selector).evaluate(canvas => {
    const pixels = canvas.getContext("2d").getImageData(0, 0, canvas.width, canvas.height).data;
    let painted = 0;
    let translucent = 0;
    for (let index = 3; index < pixels.length; index += 4) {
      if (pixels[index]) painted++;
      if (pixels[index] > 0 && pixels[index] < 255) translucent++;
    }
    return {painted, translucent};
  });
}

async function capture(page, name, record) {
  if (!output) return;
  const destination = path.join(output, `${name}.png`);
  await page.screenshot({path: destination, animations: "disabled", fullPage: true});
  record.screenshots.push(path.basename(destination));
}

async function main() {
  if (output) await fs.mkdir(output, {recursive: true});
  const browser = await chromium.launch({
    headless: true,
    executablePath: process.env.PA_POINTING_CHROME,
  });
  const errors = [];
  const requests = [];
  const record = {
    schema: "uru_02c_offline_browser_v1",
    model_version: "uru-02c-position-v3",
    request_solver_version: "uru-02c-direct-position-v3",
    checks: {},
    screenshots: [],
  };
  try {
    const context = await browser.newContext({
      offline: true,
      viewport: {width: 1360, height: 980},
      acceptDownloads: true,
    });
    const watch = page => {
      page.on("pageerror", error => errors.push(error.message));
      page.on("console", message => {
        if (message.type() === "error") errors.push(message.text());
      });
      page.on("request", request => requests.push(request.url()));
    };

    const review = await context.newPage();
    watch(review);
    await review.goto(artifact);
    await review.waitForFunction(() =>
      document.querySelector("#subtitle")?.textContent.includes("52 divisions"));
    assert.match(await review.title(), /URU 02C/);
    assert.equal(await review.locator("#arm").inputValue(), "09");
    assert.deepEqual(await review.locator("#stats strong").allTextContents(), ["0", "67,356", "381", "0"]);
    assert.match(await review.locator("#where").innerText(), /^Flag 1 of 381/);

    const firstHref = await review.locator("#go").getAttribute("href");
    assert(firstHref);
    const first = requestFrom(firstHref, artifact);
    assert.equal(first.geometry_id, "09");
    assert.equal(first.profile, "five");
    assert.equal(first.solver_version, "uru-02c-direct-position-v3");
    assert.equal(first.target_provenance, "derived-section");
    assert.equal(first.evidence_id, "02c-face-09-" + first.evidence_id.split("-").at(-1));
    assert.deepEqual(first.limits, [[-60, 60], [-135, 120], [15, 145], [-165, 165], [-165, 165]]);

    await review.locator("#next").click();
    const secondHref = await review.locator("#go").getAttribute("href");
    assert(secondHref && secondHref !== firstHref);
    const second = requestFrom(secondHref, artifact);
    assert.notDeepEqual(second.target, first.target);
    await review.locator("#prev").click();
    assert.equal(await review.locator("#go").getAttribute("href"), firstHref);

    const centers = await downloadedText(review, review.locator('a[download]'));
    const centerRows = centers.text.trimEnd().split(/\r?\n/);
    assert.equal(centers.name, "centroids.csv");
    assert.equal(centerRows[0], "arm,face_1_based,x,y,z,decision,reason");
    assert.equal(centerRows.length, 1859);
    assert(centerRows.slice(1).every(line => /,(NO|UNKNOWN),/.test(line)));
    await capture(review, "uru-02c-arm09-refined-review", record);
    record.checks.review = {
      default_arm: "09",
      open_grid_points: 0,
      triangles: 67356,
      excluded_centers: 381,
      downloaded_centers: centerRows.length - 1,
      exact_target: first.target,
    };

    const editor = await context.newPage();
    watch(editor);
    await editor.goto(new URL(firstHref, artifact).href);
    await editor.waitForFunction(() => document.querySelector("#case")?.value === "09");
    assert.equal(await editor.evaluate(() => UruModel.version), "uru-02c-position-v3");
    assert.equal(await editor.locator("#profile").inputValue(), "five");
    const target = (await editor.locator("#target input").all()).map((_, index) => index);
    const visibleTarget = [];
    for (const index of target) visibleTarget.push(Number(await editor.locator("#target input").nth(index).inputValue()));
    assert.deepEqual(visibleTarget, first.target);
    assert.match(await editor.locator("#witness").innerText(), /Position NO/);
    assert.equal(await editor.locator("#answer").getAttribute("data-kind"), "NO");
    const labHref = await editor.locator("#idealLink").getAttribute("href");
    assert(labHref);
    const editorRequest = requestFrom(labHref, editor.url());
    assert.equal(editorRequest.solver_version, "uru-02c-direct-position-v3");
    assert.equal(editorRequest.evidence_id, first.evidence_id);
    assert.deepEqual(editorRequest.target, first.target);
    await capture(editor, "uru-02c-arm09-section", record);
    record.checks.section_handoff = {
      geometry_id: editorRequest.geometry_id,
      decision: "NO",
      solver_version: editorRequest.solver_version,
      evidence_id: editorRequest.evidence_id,
    };

    const lab = await context.newPage();
    watch(lab);
    await lab.goto(new URL(labHref, editor.url()).href);
    await lab.waitForFunction(() => document.querySelector("#workspaceExample")?.value === "09");
    assert.equal(await lab.locator("#workspaceRoute").inputValue(), "limited");
    assert.equal(await lab.locator("#arm").isVisible(), true);
    assert.equal(await lab.locator("#workspaceCompare .workspace-pane").count(), 2);
    assert.match(await lab.locator("#workspaceCompare").innerText(), /Ideal/);
    assert.match(await lab.locator("#workspaceCompare").innerText(), /Joint-limited/);
    const idealAlpha = await alphaCensus(lab, "#workspaceIdeal");
    const limitedAlpha = await alphaCensus(lab, "#workspace");
    assert(idealAlpha.painted > 1000 && idealAlpha.translucent > 1000);
    assert(limitedAlpha.painted > 1000 && limitedAlpha.translucent > 1000);
    const returnHref = await lab.locator("#uruCompare").getAttribute("href");
    assert(returnHref);
    const roundTrip = requestFrom(returnHref, lab.url());
    assert.equal(roundTrip.geometry_id, "09");
    assert.equal(roundTrip.solver_version, "uru-02c-direct-position-v3");
    assert.equal(roundTrip.evidence_id, first.evidence_id);
    assert.deepEqual(roundTrip.target, first.target);
    await capture(lab, "uru-02c-arm09-articulated-lab", record);
    record.checks.articulated_lab = {
      robot: true,
      workspace_panes: 2,
      only_limited_route_selected: true,
      ideal_translucent_pixels: idealAlpha.translucent,
      limited_translucent_pixels: limitedAlpha.translucent,
      exact_round_trip: true,
    };

    await review.locator("#arm").selectOption("06");
    await review.waitForFunction(() =>
      document.querySelector("#where")?.textContent.startsWith("All sampled face centers passed"));
    assert.deepEqual(await review.locator("#stats strong").allTextContents(), ["0", "64,260", "0", "0"]);
    assert.equal(await review.locator("#browse").isHidden(), true);
    await capture(review, "uru-02c-arm06-clean-control", record);
    record.checks.clean_control = {arm: "06", triangles: 64260, excluded_centers: 0};

    assert.deepEqual(errors, []);
    assert.equal(requests.filter(url => /^https?:/i.test(url)).length, 0);
    record.checks.offline = {console_errors: 0, network_requests: 0, download: centers.name};
    if (output) {
      record.screenshots_sha256 = {};
      for (const name of record.screenshots) {
        const bytes = await fs.readFile(path.join(output, name));
        record.screenshots_sha256[name] = crypto.createHash("sha256").update(bytes).digest("hex");
      }
      await fs.writeFile(path.join(output, "browser-record.json"), JSON.stringify(record, null, 2) + "\n");
    }
    console.log("PASS Work 02C refined review, exact handoffs, offline download, robot panes, and clean control.");
  } finally {
    await browser.close();
  }
}

main().catch(error => {
  console.error(error);
  process.exitCode = 1;
});
