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
  const started = performance.now();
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
    const jointOrder = [0, 1, 3, 4];
    for (let frame = 0; frame < 64; frame++) {
      const phase = frame / 64;
      await page.evaluate(phase => pointingLab.scrub(phase), phase);
      const snapshot = await current(page);
      assert.ok(snapshot.pose.valid, `assembled FK demonstration at phase ${phase}`);
      const demoStamp = await page.locator('#jointDemoStamp').innerText();
      assert.match(demoStamp, new RegExp(`R${jointOrder[Math.floor(frame / 16)] + 1}`));
      const { a, b, c } = await page.evaluate(() => pointingLab.getState());
      samples.push({ id: `articulation-${frame}`, lengths: [a, b, c], p: snapshot.target,
        d: snapshot.direction, q: snapshot.pose.jointAngles, W: snapshot.pose.W });
      await physical.screenshot({ path: path.join(frames, `${String(frame).padStart(3, '0')}.png`), animations: 'disabled' });
    }
    jointOrder.forEach((joint, index) => {
      assert.deepEqual(samples[16 * index].q, samples[0].q);
      const middle = samples[16 * index + 8];
      const changed = middle.q.flatMap((angle, i) => angle === samples[0].q[i] ? [] : [i]);
      assert.deepEqual(changed, [joint]);
      assert.notDeepEqual(middle.p, samples[0].p, 'articulation changes the FK target');
    });
    await page.evaluate(() => pointingLab.setAnimationMode('great'));
    assert.deepEqual(await current(page), original, 'leaving the FK demonstration restores the original fixed query');
    await page.setViewportSize({ width: 1360, height: 930 });
    for (const [id, length] of [['a', 1.55], ['b', 1.4], ['c', .05]]) {
      await page.locator(`#${id}`).evaluate((input, value) => {
        input.value = value;
        input.dispatchEvent(new Event('input', { bubbles: true }));
      }, length);
    }
    const short = await current(page);
    assert.ok(short.pose.valid, 'capture requires a valid short-link case');
    assert.deepEqual(short.target, original.target, 'physical length edits preserve the Cartesian target');
    const { a, b, c } = await page.evaluate(() => pointingLab.getState());
    assert.deepEqual([a, b, c], [1.55, 1.4, .05]);
    const toolOffset = Math.hypot(...short.pose.P.map((x, i) => x - short.pose.W[i]));
    assert.ok(Math.abs(toolOffset - c) < 1e-12);
    await page.locator('#housingScale').selectOption({ label: 'Compact' });
    assert.deepEqual(await current(page), short, 'cosmetic dimensions preserve source pose and query');
    await page.locator('#armaxes').uncheck();
    await shot(physical, 'articulated-short-terminal');
    assert.deepEqual(errors, []);
    await fs.writeFile(path.join(out, 'articulation-poses.json'), JSON.stringify(samples));
    console.log(`Chrome ${browser.version()} captured three physical views, synchronized decompositions and ${samples.length} FK articulation frames in ${((performance.now() - started) / 1000).toFixed(2)} s.`);
  } finally {
    await browser.close();
  }
}

main().catch(error => {
  console.error(error);
  process.exitCode = 1;
});
