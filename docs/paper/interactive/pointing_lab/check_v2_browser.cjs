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
    assert.equal(await page.locator('#animMode option[value="targetOrbit"]').count(),0);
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
    assert.match(await page.locator(".preview-result").innerText(),
      /limited pointing.*(Closest feasible|Feasible reference) heading/s);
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
    await slide(5);
    await page.evaluate(() => pointingLab.setCamera("front"));
    const globe = page.locator("#sphere");
    const colors = () => globe.evaluate(canvas => {
      const {width,height} = canvas;
      const {data} = canvas.getContext("2d").getImageData(0,0,width,height);
      let teal = 0;
      let gray = 0;
      for (let i=0; i<data.length; i+=4) {
        if (data[i+3]<250) continue;
        const [r,g,b] = [data[i],data[i+1],data[i+2]];
        if (g-r>30 && b-r>25) teal++;
        if (r>125 && r<220 && g-r>=0 && g-r<24 && b>=g) gray++;
      }
      return {teal:teal/(width*height),gray:gray/(width*height)};
    });
    const partialGlobe = await colors();
    assert(partialGlobe.teal>.06 && partialGlobe.gray>.03,JSON.stringify(partialGlobe));
    assert(await page.locator("#faceCircle").isVisible());
    assert(await page.locator(".v2-sphere-key").isVisible());
    if (out) {
      await page.evaluate(() => pointingLab.setCamera("iso"));
      await globe.locator("xpath=ancestor::section[1]").screenshot({
        path:path.join(out,"v2-restored-direction-sphere.png"),
      });
    }
    await setRadius(.08);
    const fullGlobe = await colors();
    assert(fullGlobe.teal>partialGlobe.teal && fullGlobe.gray<.03,JSON.stringify(fullGlobe));
    await partial();
    await page.evaluate(() => pointingLab.setCamera("iso"));
    await slide(0);
    await setRadius(1.72);
    await page.evaluate(() => pointingLab.setSweep(0,270));
    assert.equal((await shown()).kind,"heading");
    await record("v2-extended-arm-nearest-heading");
    if (out) await page.locator("#arm").locator("xpath=ancestor::section[1]").screenshot({
      path:path.join(out,"v2-extended-arm-overlay.png"),
    });

    await partial();
    for (const width of [1470,1040,390]) {
      await page.setViewportSize({width,height:1080});
      await page.evaluate(() => pointingLab.setView("dashboard"));
      const measure = () => page.evaluate(() => {
        const readout = document.querySelector("#armread");
        const panel = readout.closest(".panel");
        const position = element => {
          const {x,y,width,height} = element.getBoundingClientRect();
          const bounds = panel.getBoundingClientRect();
          return [x-bounds.x,y-bounds.y,width,height];
        };
        return [position(panel),position(readout),
          ...[...readout.querySelectorAll(".preview-pose-fields dd")].map(position)
            .map(([x,y,width]) => [x,y,width])];
      });
      await setRadius(1.03);
      assert.match(await page.locator('[data-value="requested"]').innerText(),/1\.030/);
      const base = await measure();
      for (const radius of [.08,.3,1.01,1.04,1.31,1.6,2.3]) {
        await setRadius(radius);
        assert.deepEqual(await measure(),base,"Physical panel layout shifted at width "+width+", radius "+radius);
      }
    }

    await page.setViewportSize({width:1470,height:1080});
    await setRadius(1.03);
    await page.selectOption("#animMode","targetOrbit");
    const start = await raw();
    const startState = await page.evaluate(() => pointingLab.getState());
    const animate = phase => page.evaluate(t => pointingLab.scrub(t),phase);
    await animate(.25);
    const mid = await raw();
    const midState = await page.evaluate(() => pointingLab.getState());
    for (const key of ["a","b","c"]) assert.equal(midState[key],startState[key]);
    for (const key of ["rho","az","el"]) assert.notEqual(midState[key],startState[key]);
    assert(Math.abs(mid.target[2])>0);
    assert.notDeepEqual(mid.atlas,start.atlas);
    assert.deepEqual(mid.direction,start.direction);
    if (out) {
      await slide(0);
      await page.locator("#arm").locator("xpath=ancestor::section[1]").screenshot({
        path:path.join(out,"v2-moving-target.png"),
      });
    }
    await animate(1);
    assert.deepEqual((await raw()).target,start.target);
    assert.deepEqual((await raw()).direction,start.direction);
    await page.locator("#resetAnim").click();
    await page.locator("#playpause").click();
    await page.waitForFunction(() => pointingLab.getView().phase>0);
    await page.evaluate(() => pointingLab.pause());
    assert.notDeepEqual((await raw()).target,start.target);
    assert.deepEqual((await raw()).direction,start.direction);
    await page.locator("#resetAnim").click();
    assert.deepEqual((await raw()).target,start.target);
    await slide(0);

    await page.evaluate(() => pointingLab.setExample("07",{target:[1,0,0],direction:[1,0,0]}));
    assert.match(await page.locator(".preview-result").innerText(),/empty full-pointing set/);
    await page.setViewportSize({width:390,height:853});
    assert(await page.evaluate(() => document.documentElement.scrollWidth<=window.innerWidth));
    assert.deepEqual(errors,[]);
    assert(requests.every(url => url.startsWith("file:") || url.startsWith("blob:")));
    if (out) await fs.writeFile(path.join(out,"displayed-poses.json"),JSON.stringify(poses));
    console.log("V2 passed offline original-view parity, both overlays, radius changes, heading/target preview, requested markers, shaded direction sphere, stable arm readout, 3D target animation, camera and narrow layout.");
  } finally {
    await browser.close();
  }
}

test().catch(error => { console.error(error); process.exitCode=1; });
