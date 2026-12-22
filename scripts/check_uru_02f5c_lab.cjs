"use strict";
const assert=require("node:assert/strict");
const fs=require("node:fs");
const path=require("node:path");
const {pathToFileURL}=require("node:url");
const {chromium}=require("playwright");
const [folder, origin, results, fixture]=process.argv.slice(2);
const profiles=["P001","P046","P047","P154","P155","P163","W5-13","W5-14","W5-15"];
async function run(browser,mode,url) {
  const target=path.join(results,mode);
  fs.mkdirSync(target,{recursive:true});
  const context=await browser.newContext({offline:mode==="offline",viewport:{width:1390,height:940},acceptDownloads:true});
  const page=await context.newPage(), errors=[];
  page.on("pageerror",e=>errors.push(String(e)));
  page.on("request",req=>{if(mode==="offline"&&/^https?:/.test(req.url()))errors.push(req.url());});
  const open=query=>page.goto(url+(query?"?"+query:""));
  const snapshot=()=>page.evaluate(()=>uru5cSheet.snapshot());
  const ready=grid=>page.waitForFunction(id=>window.uru5cSheet?.snapshot()?.grid===id&&window.uru5cSheet.snapshot().inspection.physical_id,grid);
  const exact=async coords=>{
    for(const [i,axis] of ["x","y","z"].entries())await page.locator("#"+axis).fill(coords[i]);
    await page.locator("#exact button").click();
    await page.waitForFunction(expected=>JSON.stringify(uru5cSheet.snapshot().state.point)===JSON.stringify(expected)&&
      !!uru5cSheet.snapshot().inspection.physical_id,coords);
  };
  const setInput=(id,value)=>page.locator("#"+id).evaluate((e,v)=>{e.value=v;e.dispatchEvent(new Event("input",{bubbles:true}));},value);
  const button=pane=>page.locator('[data-pane="'+pane+'"]').click();
  const shot=name=>page.screenshot({path:path.join(target,name+".png"),fullPage:true});
  async function download(id,name) {
    const event=page.waitForEvent("download");
    await page.locator("#"+id).click();
    const result=await event;
    const dest=path.join(target,name);
    await result.saveAs(dest);
    return fs.readFileSync(dest);
  }
  try {
    await open("");
    await ready("P155-detail");
    const home=await snapshot();
    assert.equal(home.state.pane,"workspace");
    assert.equal(home.inspection.selected_index,76793);
    assert.deepEqual(home.state.point,["-89/100","0","1/25"]);
    assert.equal(home.state.layers.reach,true);
    assert.equal(home.state.layers.full,true);
    await shot("workspace-P155");
    await open("profile=P047&window=detail&index=11870");
    await ready("P047-detail");
    const before=await snapshot();
    assert.deepEqual(before.state.point,["-89/100","0","-17/50"]);
    assert.equal(before.inspection.selected_index,11870);
    await page.selectOption("#window","overview");
    await ready("P047-overview");
    const overview=await snapshot();
    assert.deepEqual(overview.state.point,before.state.point);
    assert.equal(overview.inspection.selected_index,null);
    assert.equal(overview.inspection.physical_id,before.inspection.physical_id);
    await page.selectOption("#window","detail");
    await ready("P047-detail");
    assert.equal((await snapshot()).inspection.selected_index,11870);
    await open("profile=P155&window=detail&plane=XZ&index=76793");
    await ready("P155-detail");
    await page.locator("#farSlice").click();
    await ready("P155-detail");
    const cut=await snapshot();
    assert.equal(cut.inspection.selected_index,76793);
    assert.equal(cut.inspection.section.offset,"1/400");
    assert.match(await page.locator("#inspection").innerText(),/off section/);
    const inspection=JSON.parse(await download("exportJson","inspection.json"));
    assert.deepEqual(inspection,cut.inspection);
    await page.locator("#nearSlice").click();
    await page.locator("#importJson").setInputFiles(path.join(target,"inspection.json"));
    await page.waitForFunction(()=>uru5cSheet.snapshot().state.cut==="1/400"&&uru5cSheet.snapshot().inspection.physical_id);
    assert.deepEqual((await snapshot()).inspection,inspection);
    for(const [name, mutate, reason] of [
      ["units",x=>x.input.units="radians",/units or mechanism changed/],
      ["cut",x=>x.section.offset="0",/differs from the exact registration/],
      ["review",x=>x.authority="retrospective",/different result or evidence scope/],
      ["coordinate",x=>x.input.p[0]="0",/units or mechanism changed/],
    ]) {
      const wrong=structuredClone(inspection);
      mutate(wrong);
      await page.locator("#importJson").setInputFiles({name:name+".json",mimeType:"application/json",buffer:Buffer.from(JSON.stringify(wrong))});
      await page.waitForFunction(r=>new RegExp(r).test(document.querySelector("#notice").textContent),reason.source);
      assert.deepEqual((await snapshot()).inspection,inspection);
    }
    await setInput("zoom",144);
    await setInput("opacity",22);
    await button("disk");
    await page.waitForFunction(()=>uru5cSheet.snapshot().inspection.physical_id);
    const zoom=await snapshot();
    assert.equal(zoom.state.zoom,144);
    assert.equal(zoom.state.opacity,22);
    assert.deepEqual(zoom.state.point,cut.state.point);
    const saved=new URL(zoom.liveLink);
    assert.equal(JSON.parse(saved.searchParams.get("state")).zoom,144);
    await button("boundary");
    await page.goBack();
    await page.waitForFunction(()=>uru5cSheet.snapshot().state.pane==="disk"&&uru5cSheet.snapshot().inspection.physical_id);
    assert.equal((await snapshot()).state.zoom,144);
    await shot("disk-P155");
    await button("workspace");
    const csv=(await download("exportCsv","P155-XZ.csv")).toString("utf8");
    assert.match(csv,/registration,center,x,y,z,position_direct,position_implied,position_effective/);
    assert.match(csv,/,1\/400,model,/);
    const png=await download("exportPng","P155-XZ.png");
    assert.equal(png.subarray(1,4).toString(),"PNG");
    const image=await page.evaluate(async (data)=>{
      const rendered=document.querySelector("#primary"), bmp=new Image();
      bmp.src=data;await bmp.decode();
      const expected=document.createElement("canvas"), received=document.createElement("canvas");
      expected.width=received.width=rendered.width;expected.height=received.height=rendered.height;
      const ctx=expected.getContext("2d"), actual=received.getContext("2d");
      ctx.fillStyle="#fff";ctx.fillRect(0,0,expected.width,expected.height);ctx.drawImage(rendered,0,0);
      actual.drawImage(bmp,0,-110);
      const a=ctx.getImageData(0,0,expected.width,expected.height).data;
      const b=actual.getImageData(0,0,expected.width,expected.height).data;
      let delta=0;for(let k=0;k<a.length;k++)delta=Math.max(delta,Math.abs(a[k]-b[k]));
      return {width:bmp.width,height:bmp.height,delta};
    },"data:image/png;base64,"+png.toString("base64"));
    assert.equal(image.delta,0,"PNG is not the exported current section");
    await page.locator("#pair").check();
    await page.waitForFunction(()=>uru5cSheet.snapshot().pair==="P047-detail");
    assert.equal((await snapshot()).state.cut,"1/400");
    await shot("paired-P155-P047");
    await page.locator("#swap").click();
    await ready("P047-detail");
    assert.deepEqual((await snapshot()).state.point,cut.state.point);
    await page.locator("#pair").uncheck();
    await page.selectOption("#profile","P060");
    await ready(null);
    const unmatched=await snapshot();
    assert.equal(unmatched.state.profile,"P060");
    assert.equal(unmatched.inspection.selected_index,null);
    assert.equal(await page.locator("#exportCsv").isDisabled(),true);
    assert.equal(await page.locator("#exportPng").isDisabled(),true);
    assert.deepEqual(unmatched.state.point,cut.state.point);
    const visited=[];
    for(const arm of profiles) {
      await page.selectOption("#profile",arm);
      for(const window of (arm==="W5-14"?["detail","overview","lens"]:["detail","overview"])) {
        await page.selectOption("#window",window);
        await ready(arm+"-"+window);
        const s=await snapshot();
        assert.deepEqual(s.state.point,cut.state.point);
        visited.push(s.grid);
      }
    }
    assert.equal(new Set(visited).size,19);
    await page.selectOption("#profile","P046");
    await page.selectOption("#window","detail");
    await ready("P046-detail");
    await exact(["9/25","-1/25","-24/25"]);
    const blocker=await snapshot();
    assert.equal(blocker.inspection.selected_index,6749);
    assert.equal(blocker.inspection.physical_id,"ca96e913cf141dc691ff6fea21d02a879f46779871106c3d1bebd6f88373ee80");
    assert.equal(blocker.inspection.fields.finite_5b,"O");
    assert.equal(blocker.inspection.fields.finite,fixture?"O":"N");
    if(!fixture) {
      assert.equal(blocker.inspection.fields.position_effective,"Y");
      assert.ok(blocker.inspection.proof_refs?.blocker);
      await button("disk");
      await page.waitForFunction(()=>!!document.querySelector("#selected-ray"));
      const choices=await page.locator("#selected-ray option").allTextContents();
      assert(choices.some(x=>x.includes("NO")));
      assert(choices.some(x=>x.includes("YES")));
      await shot("disk-P046-blocker");
    }
    await button("boundary");
    await shot("boundary");
    if(!fixture) assert.match(await page.locator("#boundary-domain").innerText(),/P155 positive X · VERIFIED/);
    await button("evidence");
    assert.match(await page.locator("#cross").innerText(),/Reach × Full pointing/);
    assert.match(await page.locator("#cohorts").innerText(),/994/);
    await shot("evidence");
    await page.setViewportSize({width:390,height:844});
    for (const pane of ["workspace","disk","boundary","evidence"]) {
      await button(pane);
      assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+2),pane+" exceeds viewport");
    }
    await button("workspace");
    await shot("phone");
    assert.deepEqual(errors,[]);
    return {mode,fixture:!!fixture,home,oldWindow:before.inspection,overview:overview.inspection,
      exported:inspection,restoredZoom:zoom.state.zoom,visited,blocker:blocker.inspection,
      noForeignGrid:unmatched.inspection,rejectedImports:4,image,errors};
  } finally {
    await context.close();
  }
}
async function stale(browser,url) {
  const ctx=await browser.newContext();
  const page=await ctx.newPage();
  let release;
  const wait=new Promise(resolve=>{release=resolve;});
  let requested;
  const arrived=new Promise(resolve=>{requested=resolve;});
  await page.route("**/data/P047-detail.js",async route=>{requested();await wait;await route.continue();});
  try {
    await page.goto(url);
    await page.waitForFunction(()=>uru5cSheet.snapshot().grid==="P155-detail");
    await page.selectOption("#profile","P047");
    await arrived;
    await page.selectOption("#profile","P060");
    await page.waitForFunction(()=>uru5cSheet.snapshot().state.profile==="P060"&&uru5cSheet.snapshot().grid===null);
    release();
    await page.waitForLoadState("networkidle");
    const snapshot=await page.evaluate(()=>uru5cSheet.snapshot());
    assert.equal(snapshot.state.profile,"P060");
    assert.equal(snapshot.grid,null);
    assert.equal(snapshot.inspection.proof_refs,null);
    assert.equal(await page.locator("#exportPng").isDisabled(),true);
    return {requested:"P047-detail",active:snapshot.state.profile,grid:snapshot.grid};
  } finally {release();await ctx.close();}
}
(async()=>{
  const browser=await chromium.launch({headless:true,executablePath:process.env.PA_POINTING_CHROME||process.env.CHROME_BIN});
  fs.mkdirSync(results,{recursive:true});
  try {
    const runs=[];
    runs.push(await run(browser,"offline",pathToFileURL(path.join(folder,"index.html")).href));
    if(origin!=="-")runs.push(await run(browser,"served",origin+"/index.html"));
    const delayed=origin!=="-"?await stale(browser,origin+"/index.html"):null;
    fs.writeFileSync(path.join(results,"browser.json"),JSON.stringify({gate:"PASS",runs,delayed},null,2)+"\n");
    console.log("PASS "+runs.length+" modes; exact inspection, all 19 windows, exports, camera and narrow views");
  } finally {await browser.close();}
})().catch(error=>{console.error(error);process.exitCode=1;});
