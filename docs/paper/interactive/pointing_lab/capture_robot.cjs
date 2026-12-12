'use strict';

const assert = require('node:assert/strict');
const fs = require('node:fs/promises');
const path = require('node:path');
const { pathToFileURL } = require('node:url');
const { chromium } = require(process.env.PA_POINTING_PLAYWRIGHT || 'playwright');

const lab = path.resolve(process.argv[2] || __dirname);
const out = path.resolve(process.argv[3] || 'robot-captures');
const frames = path.join(out, 'articulation-frames');
const current = page => page.evaluate(() => {
  const { direction, target, pose } = pointingLab.getPointing();
  return { direction, target, pose };
});

async function main() {
  await fs.mkdir(frames, { recursive: true });
  const browser = await chromium.launch({ executablePath: process.env.PA_POINTING_CHROME, headless: true });
  try {
    const page = await browser.newPage({ viewport: { width: 1360, height: 930 }, deviceScaleFactor: 1, offline: true });
    const errors = [];
    page.on('pageerror', error => errors.push(error.message));
    await page.goto(pathToFileURL(path.join(lab, 'index.html')).href);
    await page.evaluate(() => {
      pointingLab.setView('slides');
      pointingLab.goToSlide(0);
      pointingLab.setSweep(57, 74);
    });
    const physical = page.locator('#arm').locator('xpath=ancestor::section[1]');
    const original = await current(page);
    assert.ok(original.pose.valid, 'capture requires an assembled arm');
    const shot = (node, name) => node.screenshot({ path: path.join(out, `${name}.png`), animations: 'disabled' });
    await shot(physical, 'articulated-five-r');
    await page.evaluate(() => pointingLab.setCamera('side'));
    await page.locator('#armaxes').check();
    assert.deepEqual(await current(page), original, 'camera and axis overlays preserve the query');
    await shot(physical, 'articulated-five-r-side');
    await page.evaluate(() => {
      pointingLab.setCamera('iso');
      pointingLab.goToSlide(1);
    });
    const decomp = page.locator('.decomp-panel');
    assert.ok(await decomp.isVisible());
    await shot(decomp, 'articulated-decompositions');
    await page.evaluate(() => {
      pointingLab.goToSlide(0);
      pointingLab.setAnimationMode('joint');
    });
    await page.setViewportSize({ width: 1000, height: 760 });
    const samples = [];
    for (let frame = 0; frame < 64; frame++) {
      const phase = frame / 64;
      await page.evaluate(phase => pointingLab.scrub(phase), phase);
      const snapshot = await current(page);
      assert.ok(snapshot.pose.valid, `assembled FK demonstration at phase ${phase}`);
      const { a, b, c } = await page.evaluate(() => pointingLab.getState());
      samples.push({ id: `articulation-${frame}`, lengths: [a, b, c], p: snapshot.target,
        d: snapshot.direction, q: snapshot.pose.jointAngles, W: snapshot.pose.W });
      await physical.screenshot({ path: path.join(frames, `${String(frame).padStart(3, '0')}.png`), animations: 'disabled' });
    }
    await page.evaluate(() => pointingLab.setAnimationMode('great'));
    assert.deepEqual(await current(page), original, 'leaving the FK demonstration restores the original fixed query');
    assert.deepEqual(errors, []);
    await fs.writeFile(path.join(out, 'articulation-poses.json'), JSON.stringify(samples));
    console.log(`Captured two physical views, synchronized decompositions and ${samples.length} FK articulation frames.`);
  } finally {
    await browser.close();
  }
}

main().catch(error => {
  console.error(error);
  process.exitCode = 1;
});
