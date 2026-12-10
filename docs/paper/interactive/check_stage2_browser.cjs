"use strict";

const assert = require("node:assert/strict");
const fs = require("node:fs/promises");
const path = require("node:path");
const { pathToFileURL } = require("node:url");
const { chromium } = require(process.env.PA02B_PLAYWRIGHT_MODULE || "playwright");

const artifact = process.argv[2] || path.join(__dirname, "planar_parameter_space.html");
const screenshots = process.argv[3];
const url = pathToFileURL(path.resolve(artifact)).href;
const panels = ["arm", "workspace", "slice", "bipyramid"];

async function snapshot(page) {
  return page.evaluate((panels) => {
    const elements = panels.map((id) => document.getElementById(id));
    const [arm, workspace, slice, atlas] = elements.map((el) => el.dataset);
    return {
      identities: elements.map((el) => el.dataset.mechanism),
      joints: arm.joints ? JSON.parse(arm.joints) : null,
      heading: Number(arm.heading),
      target: Number(workspace.target),
      slicePoint: JSON.parse(slice.point),
      slicePath: JSON.parse(slice.path),
      t: Number(slice.t),
      atlasPoint: JSON.parse(atlas.point),
      atlasPath: JSON.parse(atlas.path),
      coverage: atlas.coverage,
    };
  }, panels);
}

function checkPose(state) {
  assert.ok(state.joints, "the displayed arm has a solved pose");
  assert.ok(state.identities.every((id) => id === state.identities[0]));
  const parameters = state.identities[0].split(",").map(Number);
  assert.ok(Math.abs(state.slicePoint[1]) < 1e-11, "the slice marker lies on the arm line");
  assert.ok(Math.abs(state.t - state.target / parameters.reduce((a, b) => a + b, 0)) < 1e-11);
  assert.equal(state.target, parameters[3]);
  assert.deepEqual(state.joints[3], [state.target, 0]);
  for (let i = 0; i < 3; i++) {
    const [x, y] = state.joints[i + 1].map((v, j) => v - state.joints[i][j]);
    assert.ok(Math.abs(Math.hypot(x, y) - parameters[i]) < 1e-11);
  }
}

function fixedGeometry(before, after) {
  checkPose(after);
  assert.deepEqual(before.identities, after.identities);
  assert.deepEqual(before.slicePoint, after.slicePoint);
  assert.deepEqual(before.slicePath, after.slicePath);
  assert.deepEqual(before.atlasPoint, after.atlasPoint);
  assert.deepEqual(before.atlasPath, after.atlasPath);
  assert.equal(before.target, after.target);
}

async function setRadius(page, r) {
  await page.locator("#radius").evaluate((el, value) => {
    el.value = value;
    el.dispatchEvent(new Event("input", { bubbles: true }));
  }, r);
}

async function main() {
  const browser = await chromium.launch({
    executablePath: process.env.PA02B_CHROME_PATH, headless: true,
  });
  try {
    const context = await browser.newContext({ viewport: { width: 1440, height: 1030 }, offline: true });
    const page = await context.newPage();
    const errors = [];
    const requests = [];
    page.on("pageerror", (error) => errors.push(error.message));
    page.on("request", (request) => requests.push(request.url()));
    await page.goto(url);
    assert.equal(await page.title(), "Planar workspace atlas");
    assert.equal(await page.locator(".panels svg").count(), 4);
    assert.equal(await page.getByRole("heading", { name: "2D slice through the arm path" }).count(), 1);
    assert.equal(await page.getByRole("heading", { name: "Assemblable ratios: a square bipyramid" }).count(), 1);

    const partial = await snapshot(page);
    checkPose(partial);
    assert.equal(partial.coverage, "incomplete");
    assert.equal(partial.target, 1.9);
    if (screenshots) {
      await fs.mkdir(screenshots, { recursive: true });
      await page.screenshot({ path: path.join(screenshots, "partial.png"), fullPage: true });
    }

    await page.getByRole("slider", { name: "Feasible heading" }).press("End");
    const crest = await snapshot(page);
    fixedGeometry(partial, crest);
    assert.ok(crest.heading > 0 && crest.heading < Math.PI);
    await page.getByRole("button", { name: "Play headings" }).click();
    await page.waitForFunction((bound) => Number(document.querySelector("#arm").dataset.heading) < bound - 0.02,
      crest.heading);
    const descending = await snapshot(page);
    fixedGeometry(crest, descending);
    await page.getByRole("button", { name: "Pause headings" }).click();
    const paused = await snapshot(page);
    await page.waitForTimeout(90);
    assert.deepEqual(await snapshot(page), paused, "pause holds the illustrated pose");

    await page.getByRole("slider", { name: "Target radius" }).press("ArrowLeft");
    const moved = await snapshot(page);
    checkPose(moved);
    assert.equal(moved.target, 1.89);
    assert.deepEqual(moved.atlasPath, partial.atlasPath);
    assert.notDeepEqual(moved.atlasPoint, partial.atlasPoint);
    assert.deepEqual(moved.slicePath, partial.slicePath);
    assert.notDeepEqual(moved.slicePoint, partial.slicePoint);

    await page.getByRole("button", { name: "Full heading", exact: true }).click();
    const complete = await snapshot(page);
    checkPose(complete);
    assert.equal(complete.coverage, "full-strict");
    assert.equal(complete.target, 1.2);
    assert.deepEqual(complete.atlasPath, partial.atlasPath);
    assert.deepEqual(complete.slicePath, partial.slicePath);
    if (screenshots) {
      await page.screenshot({ path: path.join(screenshots, "complete.png"), fullPage: true });
    }

    await page.getByRole("slider", { name: "Feasible heading" }).evaluate((el) => {
      el.value = 498;
      el.dispatchEvent(new Event("input", { bubbles: true }));
    });
    assert.ok((await snapshot(page)).heading > 3);
    await page.getByRole("button", { name: "Play headings" }).click();
    await page.waitForFunction(() => Number(document.querySelector("#arm").dataset.heading) < -3);
    fixedGeometry(complete, await snapshot(page));
    await page.getByRole("button", { name: "Pause headings" }).click();

    let previous = complete;
    for (let i = 1; i <= 3; i++) {
      await page.getByRole("slider", { name: "Link " + i }).press("ArrowRight");
      const design = await snapshot(page);
      checkPose(design);
      assert.notDeepEqual(design.atlasPath, previous.atlasPath);
      assert.notDeepEqual(design.slicePath, previous.slicePath);
      assert.equal(design.target, complete.target);
      previous = design;
    }

    await page.getByRole("button", { name: "Full heading", exact: true }).click();
    await setRadius(page, 1.6);
    assert.equal((await snapshot(page)).coverage, "full-boundary");
    assert.match(await page.locator("#metrics").textContent(), /Change point/);
    await setRadius(page, 0);
    checkPose(await snapshot(page));
    assert.match(await page.locator("#metrics").textContent(), /Coincident ground/);
    await setRadius(page, 2.8);
    checkPose(await snapshot(page));
    assert.match(await page.locator("#metrics").textContent(), /Collinear assembly/);
    await setRadius(page, 3);
    assert.equal((await snapshot(page)).joints, null);
    assert.ok(await page.getByRole("button", { name: "Play headings" }).isDisabled());

    await page.getByRole("button", { name: "Role comparison A" }).click();
    const roleA = await snapshot(page);
    assert.equal(roleA.coverage, "incomplete");
    assert.match(await page.locator("#metrics").textContent(), /Strict Grashof/);
    const selector = page.getByRole("combobox", { name: "Feasible heading arc" });
    assert.ok(await selector.isVisible());
    const current = await selector.inputValue();
    await selector.selectOption(current === "0" ? "1" : "0");
    const otherArc = await snapshot(page);
    fixedGeometry(roleA, otherArc);
    assert.ok(roleA.heading * otherArc.heading < 0);
    await page.getByRole("button", { name: "Role comparison B" }).click();
    assert.equal((await snapshot(page)).coverage, "full-strict");
    assert.match(await page.locator("#metrics").textContent(), /Strict Grashof/);

    for (const index of [1, 2, 3]) {
      await page.locator("#link" + index).evaluate((el) => {
        el.value = 1;
        el.dispatchEvent(new Event("input", { bubbles: true }));
      });
    }
    await setRadius(page, 1);
    checkPose(await snapshot(page));
    assert.ok(await page.locator("#slice polygon").count() > 0, "equal-arm slice has valid regions");
    assert.match(await page.locator("#slice-region").textContent(), /Change point/);

    await page.setViewportSize({ width: 390, height: 844 });
    await page.getByRole("button", { name: "Restricted headings" }).click();
    const widths = await page.evaluate(() => [document.documentElement.scrollWidth, innerWidth]);
    assert.ok(widths[0] <= widths[1], "no horizontal overflow at 390px");
    const [arm, workspace] = await Promise.all(panels.slice(0, 2).map((id) => page.locator("#" + id).boundingBox()));
    assert.ok(workspace.y > arm.y + arm.height, "mobile diagrams stack");
    if (process.env.PA02B_MOBILE_PROOF) {
      await page.screenshot({ path: process.env.PA02B_MOBILE_PROOF, fullPage: true });
    }
    assert.deepEqual(errors, []);
    assert.ok(requests.length > 0 && requests.every((request) => request === url),
      "the offline artifact only requested the HTML file");
    console.log("Chrome " + browser.version() + " passed offline load, pose synchronization, controls,"
      + " playback reversal/wrap/pause, boundary states, role presets, and 390px layout.");
  } finally {
    await browser.close();
  }
}

main().catch((error) => {
  console.error(error);
  process.exitCode = 1;
});
