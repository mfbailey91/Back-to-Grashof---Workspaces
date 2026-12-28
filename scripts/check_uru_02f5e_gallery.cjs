"use strict";
const { chromium } = require("playwright");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const { pathToFileURL } = require("node:url");
const [, , root, output, served] = process.argv;
const atlas = JSON.parse(fs.readFileSync(path.join(root, "atlas.json")));
const url = pathToFileURL(path.join(root, "index.html"));
const expected = atlas.pilot ? 4 : 10;
fs.mkdirSync(output);
const external=[], errors=[], records=[];
async function model(page, row){
  await page.locator("#model[data-pivots]").waitFor();
  let loaded = await page.locator("#glb").isVisible();
  if (loaded) {
    await page.waitForFunction(() => document.getElementById("model").dataset.mode !== "kinematic");
  }
  const actual=await page.locator("#model").evaluate(c=>({
    pivots:JSON.parse(c.dataset.pivots), tool:JSON.parse(c.dataset.axis), mode:c.dataset.mode,
    error:Number(c.dataset.pivotError)
  }));
  for(const [i,p] of actual.pivots.entries())for(const [j,v] of p.entries()){
    assert.ok(Math.abs(v-row.poses[0].pivots[i][j])<1e-6);
  }
  assert.ok(Math.hypot(...actual.tool.map((v,i)=>v-row.poses[0].tool_axis[i]))<1e-6);
  assert.ok(actual.error<1e-6);
  return {case:row.case,mode:actual.mode,error:actual.error};
}
async function fileDownload(page, name){
  const download=page.waitForEvent("download");
  await page.locator(name).click();
  const file=await download;
  return await file.path();
}
(async()=>{
  const browser=await chromium.launch({headless:true,executablePath:process.env.PA_POINTING_CHROME,
    args:["--enable-webgl","--use-gl=angle","--use-angle=swiftshader","--enable-unsafe-swiftshader"]});
  try{
    const offline=await browser.newContext({offline:true,acceptDownloads:true,viewport:{width:1340,height:1020}});
    const page=await offline.newPage();
    page.on("request",req=>{if(/^https?:/.test(req.url()))external.push(req.url());});
    page.on("pageerror",error=>errors.push(String(error)));
    await page.goto(url.href,{waitUntil:"domcontentloaded"});
    assert.equal(await page.locator(".atlas-row").count(),expected);
    const engine=await page.locator("body").getAttribute("data-renderer");
    await page.locator("[data-case='04-wide'] canvas[data-loaded]").waitFor();
    await page.screenshot({path:path.join(output,"gallery.png"),animations:"disabled"});
    const controls=await page.locator("#control").count();assert.equal(controls,1);
    for(const row of atlas.cases){
      await page.goto(url.href+"#case="+encodeURIComponent(row.case),{waitUntil:"domcontentloaded"});
      await page.locator("#detail:visible").waitFor();
      assert.match(await page.locator("#stops").innerText(),new RegExp(row.physical.abc[2].replace("/","\\/")));
      assert.equal(await page.locator("#views .pane").count(),4);
      records.push(await model(page,row));
    }
    await page.goto(url.href+"#case=02-narrow",{waitUntil:"domcontentloaded"});
    await page.waitForFunction(()=>document.getElementById("known").options.length>1);
    const options=await page.locator("#known option").evaluateAll(nodes=>nodes.map(e=>[e.value,e.textContent]));
    const yes=options.find(([value,text])=>value&&text.endsWith("YES"));
    const no=options.find(([value,text])=>value&&text.endsWith("NO"));
    assert.ok(yes&&no);
    await page.locator("#known").selectOption(yes[0]);
    await page.waitForFunction(()=>document.getElementById("pose").value==="witness");
    assert.match(await page.locator("#query").innerText(),/Reach YES/);
    await page.locator("#known").selectOption(no[0]);
    await page.waitForFunction(()=>document.getElementById("query").textContent.includes(") NO"));
    assert.equal(await page.locator("#pose").inputValue(),"0");
    const reference=atlas.cases.find(row=>row.case==="02-narrow").poses[0].pivots;
    const restored=JSON.parse(await page.locator("#model").getAttribute("data-pivots"));
    assert.ok(restored.every((p,i)=>p.every((v,j)=>Math.abs(v-reference[i][j])<1e-6)),
      "A blocked ray must actually restore the reference pose, including its physical pivots");
    await page.locator("#joints input").nth(2).fill("0");
    await page.locator("#joints input").nth(2).press("Tab");
    assert.match(await page.locator("#query").innerText(),/outside/);
    await page.locator("#plane").selectOption("YZ");
    await page.locator("#offset").fill("-0.125");
    const cut=JSON.parse(fs.readFileSync(await fileDownload(page,"#section-save")));
    assert.equal(cut.offset,-.125);assert.equal(cut.sections.FL.axis,0);
    for(const value of Object.values(cut.sections))for(const edge of value.segments)
      assert.ok(edge.every(p=>p[0]===-.125));
    const obj=fs.readFileSync(await fileDownload(page,"#obj"));
    assert.deepEqual(obj,fs.readFileSync(path.join(root,"geometry/02-narrow.obj")));
    await page.screenshot({path:path.join(output,"02-narrow-inspection.png"),animations:"disabled"});
    await page.goto(url.href+"?canvas=1#case=09-wide",{waitUntil:"domcontentloaded"});
    assert.equal(await page.locator("body").getAttribute("data-renderer"),"canvas");
    await page.locator("#plane").selectOption("XY");
    const center=JSON.parse(fs.readFileSync(await fileDownload(page,"#section-save")));
    assert.deepEqual(center.sections.F0.points,[[0,0,0]]);
    assert.ok(center.sections.F0.segments.every(([a,b])=>Math.hypot(...a.map((v,j)=>v-b[j]))>1e-9));
    await page.screenshot({path:path.join(output,"09-canvas-contact.png"),animations:"disabled"});
    if(atlas.references.some(r=>r.case==="W5-14")){
      await page.goto(url.href+"#case=W5-14",{waitUntil:"domcontentloaded"});
      await page.locator("#plane").selectOption("YZ");
      await page.locator("#center-feature").click();
      const a=JSON.parse(fs.readFileSync(await fileDownload(page,"#section-save")));
      await page.locator("#center-feature").click();
      const b=JSON.parse(fs.readFileSync(await fileDownload(page,"#section-save")));
      assert.ok(a.offset*b.offset<0&&a.sections.FL.segments.length&&b.sections.FL.segments.length);
      fs.writeFileSync(path.join(output,"W5-signed-cuts.json"),JSON.stringify({a,b}));
    }
    const mobile=await browser.newContext({offline:!served,viewport:{width:390,height:844}});
    const narrow=await mobile.newPage();narrow.on("pageerror",e=>errors.push(String(e)));
    await narrow.goto(served||url.href,{waitUntil:"domcontentloaded"});
    await narrow.getByRole("button",{name:"Shoulder controls"}).focus();
    await narrow.keyboard.press("Enter");
    assert.equal(await narrow.locator(".atlas-row").count(),expected);
    assert.ok(await narrow.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
    await narrow.screenshot({path:path.join(output,"mobile.png"),animations:"disabled"});
    assert.deepEqual(external,[]);assert.deepEqual(errors,[]);
    fs.writeFileSync(path.join(output,"browser.json"),JSON.stringify({gate:"PASS",engine,canvas:true,
      offline:true,mobile:true,models:records,visibleSignedOffset:cut.offset,arm09Point:center.sections.F0.points},null,2)+"\n");
    console.log("Offline gallery, every modeled row, live sections, canvas and mobile verified",records.length);
  }finally{await browser.close();}
})().catch(error=>{console.error(error);process.exitCode=1;});
