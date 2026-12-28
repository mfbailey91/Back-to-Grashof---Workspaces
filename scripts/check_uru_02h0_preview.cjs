"use strict";

const assert = require("node:assert/strict");
const fs = require("node:fs/promises");
const path = require("node:path");
const {pathToFileURL} = require("node:url");
const {chromium} = require("playwright");

const [folder, output] = process.argv.slice(2);
const examples = [
  {name: "rear-equality", p: ["-1.4", "0", "1.6"], reach: "YES", full: "NO"},
  {name: "rear-equality-reflected", p: ["-1.4", "0", "-1.6"], reach: "YES", full: "NO"},
  {name: "rear-equality-exterior", p: ["-1.4000000000000000000000000001", "0", "1.6"], reach: "NO", full: "NO"},
  {name: "cap-neighbor", p: ["-1.399", "0", "1.65"], reach: "YES", full: "NO"},
  {name: "cap-neighbor-reflected", p: ["-1.399", "0", "-1.65"], reach: "YES", full: "NO"},
  {name: "rear-y-gap", p: ["-.99", ".2", "1.6"], reach: "YES", full: "NO"},
  {name: "rear-y-gap-reflected", p: ["-.99", "-.2", "1.6"], reach: "YES", full: "NO"},
  {name: "full-pointing", p: ["-1", "0", "1.6"], reach: "YES", full: "YES"},
  {name: "outside", p: ["3.000001", "0", "0"], reach: "NO", full: "NO"},
];

async function run() {
  assert.ok(folder && output, "Pass the extracted preview folder and a fresh output folder");
  await fs.mkdir(output);
  const browser = await chromium.launch({
    executablePath: process.env.PA_POINTING_CHROME,
    headless: true,
    timeout: 15000,
  });
  try {
    const context = await browser.newContext({offline: true, acceptDownloads: true});
    const page = await context.newPage();
    const remote = [];
    const errors = [];
    page.on("request", request => {
      if (/^https?:/.test(request.url())) remote.push(request.url());
    });
    page.on("pageerror", error => errors.push(error.message));
    page.on("console", message => {
      if (message.type() === "error") errors.push(message.text());
    });
    await page.goto(pathToFileURL(path.resolve(folder, "index.html")).href);
    assert.equal(await page.locator("#stops tr").count(), 6);
    assert.match(await page.locator("#stops").innerText(), /J3\s+Y\s+\[-135, 135\]/);
    assert.match(await page.locator("#stops").innerText(), /J5\s+Y\s+\[-120, 120\]/);
    const reports = [];
    for (const example of examples) {
      for (let i = 0; i < 3; i++) {
        await page.getByLabel("XYZ"[i], {exact: true}).fill(example.p[i]);
      }
      await page.getByRole("button", {name: "Check tip", exact: true}).press("Enter");
      assert.equal(await page.locator("#verdict").getAttribute("data-reach"), example.reach, example.name);
      assert.equal(await page.locator("#verdict").getAttribute("data-full"), example.full, example.name);
      const [download] = await Promise.all([
        page.waitForEvent("download"),
        page.getByRole("button", {name: "Download point JSON"}).click(),
      ]);
      const file = example.name + ".json";
      await download.saveAs(path.join(output, file));
      const packet = JSON.parse(await fs.readFile(path.join(output, file), "utf8"));
      assert.equal(packet.reach, example.reach);
      assert.equal(packet.full_pointing, example.full);
      if (example.reach === "YES") {
        assert.equal(packet.position_witness.q_deg.length, 6, example.name);
        assert.equal(await page.locator("#robot").getAttribute("data-pose"), "witness");
      } else {
        assert.equal(packet.position_witness, null);
        assert.equal(await page.locator("#robot").getAttribute("data-pose"), "reference");
      }
      reports.push({file, submitted_tip: example.p, reach: packet.reach, full_pointing: packet.full_pointing});
      if (example.name === "cap-neighbor") {
        await page.screenshot({path: path.join(output, "cap-neighbor.png"), fullPage: true});
      }
    }
    assert.deepEqual(errors, []);
    assert.deepEqual(remote, []);
    await fs.writeFile(path.join(output, "browser.json"), JSON.stringify({
      browser: browser.version(), offline: true, errors, remote, downloads: reports,
    }, null, 2) + "\n");
    console.log("Saved", reports.length, "actual offline browser downloads");
  } finally {
    await browser.close();
  }
}

run().catch(error => {
  console.error(error);
  process.exitCode = 1;
});
