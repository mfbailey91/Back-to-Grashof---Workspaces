/* Verify the extended gallery, dimensional exports, and captured artifact bytes. */
"use strict";

const assert = require("node:assert/strict");
const fs = require("node:fs/promises");
const path = require("node:path");
const {createHash} = require("node:crypto");
const {fileURLToPath,pathToFileURL} = require("node:url");
const {chromium} = require(process.env.PA_POINTING_PLAYWRIGHT || "playwright");

const lab = __dirname;
const atlas = path.join(lab,"workspace_atlas");
const plateDir = path.join(atlas,"family_plates_six");
const motionDir = path.join(lab,"family_captures_six");
const digest = data => createHash("sha256").update(data).digest("hex");
const delayFrame = page => page.evaluate(() => new Promise(resolve =>
  requestAnimationFrame(() => requestAnimationFrame(resolve))));

async function artifacts() {
  const gallery=JSON.parse(await fs.readFile(path.join(plateDir,"assets.json"),"utf8"));
  const motion=JSON.parse(await fs.readFile(path.join(motionDir,"manifest.json"),"utf8"));
  assert.deepEqual(gallery.query.family,["F","G"]);
  assert.equal(gallery.assets.length,8);
  assert.deepEqual(Object.keys(motion.captures),["F","G"]);
  assert.equal(Object.keys(motion.artifacts).length,6);
  for (const {name,sha256,width,height,pages} of gallery.assets) {
    const data=await fs.readFile(path.join(plateDir,name));
    assert.equal(digest(data),sha256,name);
    if (pages) {
      assert.equal(pages,3);
      assert.equal((data.toString("latin1").match(/\/Type\s*\/Page(?!s)\b/g)||[]).length,pages);
    } else {
      assert.equal(width,data.readUInt32BE(16));
      assert.equal(height,data.readUInt32BE(20));
    }
  }
  for (const [name,{sha256,frames,pages,widthPx,heightPx}] of Object.entries(motion.artifacts)) {
    const data=await fs.readFile(path.join(motionDir,name));
    assert.equal(digest(data),sha256,name);
    if (pages) assert.equal((data.toString("latin1").match(/\/Type\s*\/Page(?!s)\b/g)||[]).length,1);
    else {
      assert.equal(frames,name.includes("joint")?60:64);
      assert.equal(widthPx,data.readUInt16LE(6));
      assert.equal(heightPx,data.readUInt16LE(8));
    }
  }
  const g=motion.captures.G.sweeps;
  assert.equal(g[0].sectionStatus,"full");
  assert.equal(g[1].sectionStatus,"partial");
  assert.equal(g[1].lowerDegrees,0);
  assert.deepEqual(g[1].contactDegrees,[0,180]);
}

async function download(page,selector,extension) {
  const onDownload=page.waitForEvent("download");
  await page.locator(selector).click();
  const result=await onDownload;
  assert(result.suggestedFilename().endsWith("."+extension));
  return fs.readFile(await result.path(),"utf8");
}

async function route(page,family) {
  const url=pathToFileURL(path.join(atlas,"families.html"));
  url.searchParams.set("family",family);
  await page.goto(url.href);
  await page.waitForSelector("body[data-ready=true]");
  assert.equal(await page.locator(".case-row").count(),10);
  assert.equal(await page.locator(".view-grid canvas").count(),40);
  assert.equal(await page.locator(".sections canvas").count(),10);
  assert.match(await page.locator("[aria-current=page]").innerText(),new RegExp("^"+family));
  for (const id of ["pdf-plates","png-plate-1","png-plate-2","png-sections"]) {
    const file=fileURLToPath(await page.locator("#"+id).evaluate(link=>link.href));
    assert.equal(path.dirname(file),plateDir);
    await fs.access(file);
  }
}

async function smoke(out) {
  await artifacts();
  const browser=await chromium.launch({headless:true,executablePath:process.env.PA_POINTING_CHROME,
    args:["--enable-unsafe-swiftshader"]});
  try {
    const page=await browser.newPage({offline:true,acceptDownloads:true,viewport:{width:1280,height:920}});
    const errors=[],external=[];
    page.on("pageerror",error=>errors.push(error.message));
    page.on("requestfailed",request=>errors.push(request.url()));
    page.on("request",request=>{
      if (!request.url().startsWith("file:") && !request.url().startsWith("blob:")) external.push(request.url());
    });
    for (const family of ["F","G"]) {
      await route(page,family);
      const regular=family==="F"?"full":"regular";
      const verdict=id=>page.locator("#case-"+id+" .case-head > span").innerText();
      assert.match(await verdict(regular),family==="F"?/^FULL\b/:/^PARTIAL\b/);
      assert.match(await verdict("unreachable"),/^NONE\b/);
      const expected=family==="F"?
        ["FULL","PARTIAL","FULL","PARTIAL","PARTIAL","NONE","FULL","FULL","PARTIAL","PARTIAL"]:
        ["PARTIAL","NONE","FULL","FULL","PARTIAL","PARTIAL","PARTIAL","NONE","PARTIAL","NONE"];
      const labels=await page.locator(".case-head > span").allTextContents();
      assert.deepEqual(labels.map(line=>line.split(" ")[0]),expected);
      const open=page.locator("#case-"+(family==="F"?"zero-base":"singleton")+" .query a");
      await open.click();
      await page.waitForFunction(()=>window.pointingFamilyLab?.getResult());
      const state=await page.evaluate(()=>pointingFamilyLab.getState());
      assert.equal(state.family,family);
      assert.equal(state.lengths[0],0);
      if (family==="G") assert.equal(await page.evaluate(()=>pointingFamilyLab.getResult().classification.kind),"FULL");
      await route(page,family);
      const canvas=page.locator("#case-"+regular+" .combined canvas");
      const snapshot=()=>canvas.evaluate(el=>el.toDataURL());
      const initial=await snapshot();
      await page.locator("#wire").check();
      await delayFrame(page);
      assert.notEqual(await snapshot(),initial);
      await page.locator("#robot").uncheck();
      const arm=page.locator("#case-"+regular+" .arm canvas");
      await delayFrame(page);
      assert.equal(await arm.getAttribute("data-stage"),"axes");
      await page.locator("#robot").check();
      await page.locator('[data-gallery-camera="front"]').click();
      await delayFrame(page);
      assert.equal(await arm.getAttribute("data-stage"),"robot");
      const obj=await download(page,"#download","obj");
      assert(obj.includes("# Family "+family) && obj.includes("g reachable"));
      const material=await download(page,"#materials","mtl");
      assert.match(material,/newmtl full_pointing/);
      const report=JSON.parse(await download(page,"#provenance","json"));
      assert.equal(report.family,family);
      assert.equal(report.entries.length,10);
      if (family==="G") {
        const entry=id=>report.entries.find(row=>row.id===id);
        assert.equal(entry("regular").full_pointing_stratum.kind,"empty");
        assert.equal(entry("regular").geometry.full_pointing.triangles,0);
        assert.equal(entry("singleton").full_pointing_stratum.dimension,0);
        assert.equal(entry("singleton").geometry.full_pointing.triangles,0);
        assert.equal(entry("singleton").geometry.full_pointing.points,1);
        assert.equal(entry("zero-tool").full_pointing_stratum.dimension,2);
        assert(entry("zero-tool").geometry.full_pointing.triangles>0);
        await page.selectOption("#example","singleton");
        await page.selectOption("#group","full_pointing");
        const point=await download(page,"#download","obj");
        assert.match(point,/\np 1\n/);
        assert(!/^f /m.test(point));
        await page.selectOption("#example","regular");
        await page.selectOption("#group","combined");
      }
      await page.selectOption("#route","sampled");
      await delayFrame(page);
      const sampled=await download(page,"#download","obj");
      assert.match(sampled,/Cartesian sampled boundary|Sampled mesh/);
      if (family==="F") assert.match(sampled,/81³/);
      await page.selectOption("#route","section");
      await page.waitForFunction(()=>document.querySelector("#wire").disabled);
      await page.setViewportSize({width:380,height:820});
      assert(await page.evaluate(()=>document.documentElement.scrollWidth<=window.innerWidth));
      await page.setViewportSize({width:1280,height:920});
      await page.selectOption("#route","analytical");
      await page.waitForFunction(()=>!document.querySelector("#wire").disabled);
      if (out) await page.locator("#family-plate-1").screenshot({path:path.join(out,family+"-gallery.png")});
    }
    assert.deepEqual(errors,[]);
    assert.deepEqual(external,[]);
    console.log("Verified F/G offline gallery routes, 20 cases, zero-volume OBJ strata, and 14 capture artifacts.");
  } finally {
    await browser.close();
  }
}

const output=process.argv[2];
(async()=>{
  if (output) await fs.mkdir(output,{recursive:true});
  await smoke(output);
})().catch(error=>{console.error(error);process.exitCode=1;});
