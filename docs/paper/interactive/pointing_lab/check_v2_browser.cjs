/* Offline coverage for the opt-in Pointing Laboratory V2 preview. */
"use strict";
const assert = require("node:assert/strict");
const fs = require("node:fs/promises");
const path = require("node:path");
const {pathToFileURL} = require("node:url");
const {chromium} = require(process.env.PA_POINTING_PLAYWRIGHT || "playwright");
const out = process.argv[2];

async function test() {
  if (out) await fs.mkdir(out,{recursive:true});
  const browser = await chromium.launch({
    headless:true,executablePath:process.env.PA_POINTING_CHROME,
  });
  try {
    const page = await browser.newPage({offline:true,viewport:{width:1470,height:1080}});
    const errors = [], requests = [], poses = [];
    page.on("pageerror",error => errors.push(error.message));
    page.on("requestfailed",request => errors.push(request.url()));
    page.on("request",request => requests.push(request.url()));
    const go = name => page.goto(pathToFileURL(path.join(__dirname,name)).href);
    const raw = () => page.evaluate(() => pointingLab.getPointing());
    const shown = () => page.evaluate(() => pointingLab.getDisplayedPose());
    const slide = n => page.evaluate(index => {
      pointingLab.setView("slides");
      pointingLab.goToSlide(index);
    },n);
    const toggle = (id,on=true) => page.locator("#"+id).setChecked(on);
    const canvas = () => page.locator("#arm").evaluate(el => el.toDataURL());
    const record = async id => {
      const {pose,target,direction} = await shown();
      const {a,b,c} = await page.evaluate(() => pointingLab.getState());
      assert(pose.valid);
      poses.push({id,lengths:[a,b,c],p:target,d:direction,q:pose.jointAngles,W:pose.W});
    };
    const partial = () => page.evaluate(() => {
      document.querySelector('[data-preset="partial"]').click();
      pointingLab.setSweep(0,90);
    });

    await go("index.html");
    await partial();
    const original = await raw();
    assert.equal(original.pose.valid,false);
    assert.equal(original.sphere,"partial");
    assert.equal(await page.locator("#v2ClosestPose").count(),0);
    assert.equal(await page.evaluate(() => typeof pointingLab.getDisplayedPose),"undefined");

    await go("v2.html");
    await page.waitForFunction(() => window.pointingLab?.getDisplayedPose);
    assert.match(await page.title(),/V2 preview/);
    await partial();
    await slide(0);
    assert.deepEqual(await raw(),original);
    const nearestHeading = await shown();
    assert.equal(nearestHeading.kind,"heading");
    assert.deepEqual(nearestHeading.target,original.target);
    assert.notDeepEqual(nearestHeading.direction,original.direction);
    assert.match(await page.locator(".preview-result").innerText(),/limited pointing.*Closest feasible heading/s);
    assert.equal(await page.locator("#atlasread").getAttribute("data-coverage"),"partial");
    assert.equal(await page.locator("#workread").getAttribute("data-coverage"),"partial");
    await record("v2-same-position-nearest-heading");

    const clear = await canvas();
    await toggle("v2Reachable");
    const reachOnly = await canvas();
    assert.notEqual(reachOnly,clear);
    await toggle("v2FullPointing");
    const combined = await canvas();
    assert.notEqual(combined,reachOnly);
    assert.deepEqual(await shown(),nearestHeading);
    if (out) await page.locator("#arm").locator("xpath=ancestor::section[1]").screenshot({
      path:path.join(out,"v2-overlays-and-snap.png"),
    });

    await toggle("v2ClosestPose",false);
    assert.equal((await shown()).pose.valid,false);
    await toggle("v2ClosestPose");
    await page.evaluate(() => pointingLab.setCamera("side"));
    assert.deepEqual(await raw(),original);
    assert.deepEqual(await shown(),nearestHeading);
    await page.evaluate(() => pointingLab.setCamera("iso"));
    const setRadius = value => page.locator("#rho").evaluate((el,next) => {
      el.value=String(next);
      el.dispatchEvent(new Event("input",{bubbles:true}));
    },value);
    await setRadius(.08);
    assert.equal((await raw()).sphere,"full");
    assert.equal((await shown()).kind,"requested");
    await setRadius(.3);
    assert.equal((await shown()).kind,"heading");
    await page.evaluate(() => {
      pointingLab.setSectionMode("armline");
      pointingLab.setView("dashboard");
    });
    if (out) await page.locator(".bottomgrid").screenshot({
      path:path.join(out,"v2-limited-coverage-plots.png"),
    });

    await page.evaluate(() => pointingLab.setExample("06",{
      target:[.3,0,0],direction:[1,0,0],
    }));
    assert.equal((await raw()).pose.valid,false);
    assert.deepEqual((await raw()).target,[.3,0,0]);
    const nearestTarget = await shown();
    assert.equal(nearestTarget.kind,"target");
    assert.deepEqual(nearestTarget.target,[.8,0,0]);
    assert.equal(await page.locator("#atlasread").getAttribute("data-coverage"),"unreachable");
    assert.equal(await page.locator("#workread").getAttribute("data-coverage"),"unreachable");
    await record("v2-nearest-reachable-reference");
    await slide(0);
    if (out) await page.locator("#arm").locator("xpath=ancestor::section[1]").screenshot({
      path:path.join(out,"v2-unreachable-reference.png"),
    });

    await partial();
    await setRadius(1.72);
    await page.evaluate(() => pointingLab.setSweep(0,270));
    assert.equal((await shown()).kind,"heading");
    await record("v2-extended-arm-nearest-heading");
    if (out) await page.locator("#arm").locator("xpath=ancestor::section[1]").screenshot({
      path:path.join(out,"v2-extended-arm-overlay.png"),
    });

    await page.evaluate(() => pointingLab.setExample("07",{target:[1,0,0],direction:[1,0,0]}));
    assert.match(await page.locator(".preview-result").innerText(),/empty full-pointing set/);
    await page.setViewportSize({width:390,height:853});
    assert(await page.evaluate(() => document.documentElement.scrollWidth<=window.innerWidth));
    assert.deepEqual(errors,[]);
    assert(requests.every(url => url.startsWith("file:") || url.startsWith("blob:")));
    if (out) await fs.writeFile(path.join(out,"displayed-poses.json"),JSON.stringify(poses));
    console.log("V2 passed offline original-view parity, both overlays, radius changes, heading/target preview, requested markers, camera, empty set and narrow layout.");
  } finally {
    await browser.close();
  }
}

test().catch(error => { console.error(error); process.exitCode=1; });
