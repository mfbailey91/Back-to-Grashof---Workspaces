/* Reopen the actual offline review and validate its downloads and handoffs. */
"use strict";
const assert = require("node:assert/strict");
const fs = require("node:fs/promises");
const path = require("node:path");
const crypto = require("node:crypto");
const {pathToFileURL} = require("node:url");
const {chromium} = require(process.env.PA_POINTING_PLAYWRIGHT || "playwright");
const [root, output, entry = "index.html"] = process.argv.slice(2);

async function downloaded(page, id) {
  const [download] = await Promise.all([
    page.waitForEvent("download", {timeout: 8000}), page.locator("#" + id).click(),
  ]).catch(error => { throw new Error("Download " + id + " failed at " + page.url(), {cause: error}); });
  const file = await download.path();
  assert(file);
  return {name: download.suggestedFilename(), body: await fs.readFile(file)};
}

function request(url) {
  return JSON.parse(new URL(url).searchParams.get("uru02b"));
}

async function main() {
  await fs.mkdir(output, {recursive: true});
  const browser = await chromium.launch({headless: true, executablePath: process.env.PA_POINTING_CHROME});
  const errors = [], network = [], steps = [];
  try {
    async function open() {
      const context = await browser.newContext({offline: true, acceptDownloads: true,
        viewport: {width: 1340, height: 1000}});
      context.on("request", req => { if (/^https?:/.test(req.url())) network.push(req.url()); });
      const page = await context.newPage();
      page.on("pageerror", e => errors.push(e.message));
      page.on("console", msg => { if (msg.type() === "error") errors.push(msg.text()); });
      await page.goto(pathToFileURL(path.join(root, entry)).href);
      return page;
    }
    let page = await open();
    assert.match(await page.title(), /URU 02D/);
    for (const [index, arm] of ["10", "09", "W", "06", "02", "10"].entries()) {
      // Chromium limits repeated local downloads in a single document.
      // Open another offline session for the second set of review cases.
      if (index === 3) {
        await page.context().close();
        page = await open();
      }
      console.log("Checking " + entry + " / arm " + arm + " / case " + index);
      await page.locator("#case").selectOption(String(index));
      const editor = await page.locator("#editor").getAttribute("href");
      const expected = request(new URL(editor, page.url()));
      assert.equal(expected.geometry_id, arm);
      const evidence = await downloaded(page, "json");
      const json = JSON.parse(evidence.body);
      assert.equal(json.request_id, expected.evidence_id);
      assert.deepEqual(json.request.target, expected.target);
      assert.deepEqual(json.request.stops_deg, expected.limits);
      assert.equal(json.request.effective_grid, expected.resolution);
      if (index !== 5) {
        const obj = await downloaded(page, "obj");
        assert.equal(obj.name, arm + "_A-refined.obj");
        const record = JSON.parse((await fs.readFile(path.join(root, "meshes", arm + "_A-refined.json"), "utf8")));
        assert.equal(crypto.createHash("sha256").update(obj.body).digest("hex"), record.sha256);
        assert.deepEqual(record.stops, expected.limits);
        assert.equal(record.effective_grid, expected.resolution);
        assert.match(obj.body.toString("utf8"), /\nv [-\d.]/);
        assert.match(obj.body.toString("utf8"), /\nf \d+ \d+ \d+/);
      } else assert(await page.locator("#obj").isHidden());
      steps.push({arm, coordinates: expected.target, evidence_id: expected.evidence_id});
    }
    const [csv] = await Promise.all([page.waitForEvent("download"),
      page.getByRole("link", {name: "Download section CSV"}).click()]);
    const csvText = await fs.readFile(await csv.path(), "utf8");
    assert.match(csvText, /^case,index,x,y,z,request_id/);
    assert.equal(csvText.trim().split(/\r?\n/).length, 15);
    await page.locator("#case").selectOption("1");
    await page.locator("#point").selectOption("1");
    assert.match(await page.locator("#evidence").innerText(), /NO.*IN \/ IN/s);
    assert.match(await page.locator("#cut-caption").innerText(), /Base XY at z = 0\.1791346/);
    await page.screenshot({path: path.join(output, "02d-arm09-gap.png"), fullPage: true});
    const sectionHref = await page.locator("#editor").getAttribute("href");
    const target = request(new URL(sectionHref, page.url()));
    await page.locator("#editor").click();
    await page.locator("#answer").waitFor();
    assert.equal(await page.locator("#case").inputValue(), "09");
    assert.match(await page.locator("#witness").innerText(), /Position NO/);
    const link = await page.locator("#idealLink").getAttribute("href");
    assert.deepEqual(request(new URL(link, page.url())).target, target.target);
    await page.locator("#idealLink").click();
    await page.locator("#workspaceCompare").waitFor();
    assert.equal(await page.locator("#workspaceExample").inputValue(), "09");
    assert.equal(await page.locator("#workspaceCompare .workspace-pane").count(), 2);
    assert(await page.locator("#arm").isVisible());
    await page.screenshot({path: path.join(output, "02d-articulated-09.png"), fullPage: true});
    await page.goBack();
    assert.deepEqual(request(page.url()).target, target.target);
    await page.goBack();
    assert.match(await page.title(), /URU 02D/);
    assert.deepEqual(errors, []);
    assert.deepEqual(network, []);
    await fs.writeFile(path.join(output, "review-browser.json"),
      JSON.stringify({browser: browser.version(), entry, steps, row_count: 14,
        console_errors: errors, network_requests: network}, null, 2) + "\n");
    console.log("PASS review, 6 selections, OBJ/CSV/JSON downloads, and articulated round trip");
  } finally {
    await browser.close();
  }
}

main().catch(error => { console.error(error); process.exitCode = 1; });
