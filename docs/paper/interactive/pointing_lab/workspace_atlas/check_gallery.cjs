"use strict";

const assert = require("node:assert/strict");
const fs = require("node:fs/promises");
const path = require("node:path");
const {performance} = require("node:perf_hooks");
const {pathToFileURL} = require("node:url");
const {chromium} = require(process.env.PA_POINTING_PLAYWRIGHT || "playwright");

const artifact = pathToFileURL(path.join(__dirname,"index.html")).href;
const out = process.argv[2] && path.resolve(process.argv[2]);
const snapshot = locator => locator.evaluate(canvas => canvas.toDataURL());
const closeVector = (actual,expected) => actual.forEach((x,i) => assert.ok(Math.abs(x-expected[i])<=1e-10));
const set = (page,id,value,event) => page.locator("#"+id).evaluate((node,{value,type}) => {
  node.value = value;
  node.dispatchEvent(new Event(type,{bubbles:true}));
},{value,type:event});

function signedVolumes(obj) {
  const vertices = [], volumes = new Map();
  let group;
  for (const line of obj.split("\n")) {
    const [record,...args] = line.split(" ");
    if (record === "g") {
      group = args[0];
      volumes.set(group,0);
    } else if (record === "v") {
      vertices.push(args.map(Number));
    } else if (record === "f") {
      const [a,b,c] = args.map(index => vertices[Number(index)-1]);
      const sixVolume = a[0]*(b[1]*c[2]-b[2]*c[1]) + a[1]*(b[2]*c[0]-b[0]*c[2])
        + a[2]*(b[0]*c[1]-b[1]*c[0]);
      volumes.set(group,volumes.get(group)+sixVolume/6);
    }
  }
  return volumes;
}

async function main() {
  const started = performance.now();
  if (out) await fs.mkdir(out,{recursive:true});
  const browser = await chromium.launch({executablePath:process.env.PA_POINTING_CHROME,
    headless:true,args:["--enable-unsafe-swiftshader"]});
  try {
    const context = await browser.newContext({viewport:{width:1280,height:1000},deviceScaleFactor:2,offline:true});
    const page = await context.newPage();
    const errors = [], requests = [];
    page.on("pageerror",error => errors.push(error.message));
    page.on("request",request => requests.push(request.url()));
    await page.goto(artifact);
    await page.waitForSelector("body[data-ready=true]");
    assert.equal(await page.locator(".case-row").count(),10);
    assert.equal(await page.locator(".view-grid canvas").count(),40);
    assert.equal(await page.locator(".sections canvas").count(),10);
    for (let i=1; i<=10; i++) {
      const id = String(i).padStart(2,"0");
      await set(page,"example",id,"change");
      const url = new URL(await page.locator("#open-lab").getAttribute("href"));
      const {lengths,pose} = await page.evaluate(key => WorkspaceGalleryData.cases.find(test => test.id === key),id);
      const {target,direction,geometry_id} = await page.evaluate(search=>UruRequest.fromSearch(search),url.search);
      assert.equal(geometry_id,id);
      const read = await page.evaluate(({lengths,target,direction}) => PointingMath.pose(...lengths,target,direction),
        {lengths,target,direction});
      const source = await page.evaluate(({lengths,jointAngles}) => PointingMath.sourceFK(...lengths,jointAngles),
        {lengths,jointAngles:pose.joint_angles});
      assert.equal(read.valid,true);
      closeVector(source.P,target);
      closeVector(source.d,direction);
      closeVector(read.P,target);
      closeVector(read.d,direction);
    }
    assert.match(await page.locator("#case-09 .case-head").innerText(),/spherical surface · zero volume/);
    assert.match(await page.locator("#case-07 .case-head").innerText(),/Empty full-pointing set/);
    await set(page,"example","01","change");
    const first = page.locator("#case-01 .reachable canvas");
    const third = page.locator("#case-02 .reachable canvas");
    const baseline = await snapshot(first);
    await page.locator("#camera-top").click();
    await page.waitForFunction(original =>
      original !== document.querySelector("#case-01 .reachable canvas").toDataURL(),baseline);
    const rotated = await snapshot(first);
    const thirdBefore = await snapshot(third);
    await page.locator("#linked").uncheck();
    await page.locator("#camera-front").click();
    await page.waitForFunction(original =>
      original !== document.querySelector("#case-01 .reachable canvas").toDataURL(),rotated);
    assert.equal(await snapshot(third),thirdBefore);
    const box = await first.boundingBox();
    await page.mouse.move(box.x+box.width/2,box.y+box.height/2);
    await page.mouse.down();
    await page.mouse.move(box.x+box.width/2+23,box.y+box.height/2+18);
    await page.mouse.up();
    await set(page,"rho-01","3.19","input");
    assert.match(await page.locator("#case-01 .query-label").innerText(),/Unreachable/);
    const pEdited = new URL(await page.locator("#case-01 .query a").getAttribute("href"));
    const editedTarget=await page.evaluate(search=>UruRequest.fromSearch(search).target,pEdited.search);
    assert.ok(Math.abs(Math.hypot(...editedTarget)-3.19)<=1e-10);
    await page.locator("#robot").uncheck();
    assert.equal(await page.locator("#case-01 .query a").getAttribute("href"),pEdited.href);
    await page.locator("#robot").check();
    await page.locator("#linked").check();
    await page.locator("#camera-3d").click();

    await page.goto(artifact + "?example=09&target=0,0,0&direction=0,0,1");
    await page.waitForSelector("body[data-ready=true]");
    assert.match(await page.locator("#case-09 .query-label").innerText(),/ρ 0.000 · Ideal Full pointing/);
    const exactDownload = page.waitForEvent("download");
    await set(page,"export","full_pointing","change");
    await page.locator("#download").click();
    const exact = await exactDownload;
    const obj = await fs.readFile(await exact.path(),"utf8");
    assert.match(exact.suggestedFilename(),/arm_09_full_pointing_atlas_boundary/);
    assert.match(obj,/^p 1$/m);
    assert.match(obj,/g full_pointing_component_2_isolated_sphere/);
    assert.equal((obj.match(/^f /gm) || []).length,5120);
    await set(page,"example","02","change");
    const shellDownload = page.waitForEvent("download");
    await page.locator("#download").click();
    const shell = await shellDownload;
    const shellVolumes = signedVolumes(await fs.readFile(await shell.path(),"utf8"));
    assert.ok(shellVolumes.get("full_pointing_component_1_outer")>0);
    assert.ok(shellVolumes.get("full_pointing_component_1_cavity")<0);
    const materialsDownload = page.waitForEvent("download");
    await page.locator("#materials").click();
    const mtl = await materialsDownload;
    assert.match(await fs.readFile(await mtl.path(),"utf8"),/newmtl full_pointing/);

    await set(page,"example","03","change");
    const sampledStart = performance.now();
    await set(page,"route","sampled","change");
    await page.waitForFunction(() => document.querySelector("#route-status").textContent.includes("0.08-unit"));
    const counts = await page.evaluate(async () => {
      const [ball,shell,degenerate] = await Promise.all([
        SampledWorkspaceView.mesh("03","reachable"),SampledWorkspaceView.mesh("03","full_pointing"),
        SampledWorkspaceView.mesh("09","full_pointing"),
      ]);
      checkIndices(ball);
      return [ball.indices.length/3,shell.indices.length/3,degenerate.indices.length/3];
      function checkIndices(mesh) {
        if (mesh.indices.some(index => index*3>=mesh.position.length)) throw Error("Index outside mesh");
      }
    });
    assert.ok(counts[0]>30000 && counts[1]>5000 && counts[2]===0);
    const sampledDownload = page.waitForEvent("download");
    await page.locator("#download").click();
    const sampled = await sampledDownload;
    assert.equal((await fs.readFile(await sampled.path(),"utf8")).match(/^f /gm).length,counts[1]);
    await page.locator("#cutaway").uncheck();
    await page.locator("#wire").check();
    const sampledElapsed = performance.now()-sampledStart;
    if (out) {
      await page.locator("#case-03").screenshot({path:path.join(out,"sampled-case-03.png")});
    }

    await page.setViewportSize({width:390,height:840});
    await page.goto(artifact);
    await page.waitForSelector("body[data-ready=true]");
    assert.equal(await page.evaluate(() => document.documentElement.scrollWidth),390);
    if (out) await page.screenshot({path:path.join(out,"gallery-narrow.png")});
    assert.deepEqual(errors,[]);
    assert.ok(requests.every(url => url.startsWith("file:")));

    const printStart = performance.now();
    await page.setViewportSize({width:1100,height:900});
    await page.goto(artifact + "?print&raster=2");
    await page.waitForSelector("body[data-ready=true]");
    if (out) {
      for (const id of ["plate-1","plate-2","section-plate"]) {
        const filename = id === "section-plate" ? "cross-sections" : id;
        await page.locator("#"+id).screenshot({path:path.join(out,filename+".png")});
      }
      await page.pdf({path:path.join(out,"comparison.pdf"),printBackground:true,preferCSSPageSize:true});
    } else {
      await page.emulateMedia({media:"print"});
      assert.equal(await page.locator(".plate-title:visible").count(),2);
    }
    assert.deepEqual(errors,[]);
    const report = {
      cases:10, workspaceCanvases:30, cartesianSections:10,
      sampledCase03Triangles:{reachable:counts[0],fullPointing:counts[1]},
      exactCase09:{isolatedPoint:true,isolatedSphereTriangles:5120},
      checkedObjCavityWinding:true,
      desktopNarrowAndPrint:true, externalRequests:0, browserErrors:0,
      timingsMs:{sampledCheck:Math.round(sampledElapsed),print:Math.round(performance.now()-printStart),
        total:Math.round(performance.now()-started)},
    };
    if (out) await fs.writeFile(path.join(out,"gallery-validation.json"),JSON.stringify(report,null,2)+"\n");
    console.log(JSON.stringify(report));
  } finally {
    await browser.close();
  }
}

main().catch(error => { console.error(error); process.exitCode=1; });
