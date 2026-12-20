#!/usr/bin/env node
"use strict";

const assert=require("node:assert/strict");
const fs=require("node:fs/promises");
const path=require("node:path");
const {pathToFileURL}=require("node:url");
const {chromium}=require(process.env.PA_POINTING_PLAYWRIGHT||"playwright");

const [live,file,out]=process.argv.slice(2);
assert.ok(live&&file&&out,"Usage: check_uru_02f5a_atlas.cjs LIVE_ATLAS_URL_OR_- LOCAL_ATLAS_INDEX OUTPUT [--atlas-only]");
const atlasOnly=process.argv.includes("--atlas-only");
const nearLeft=["-18/25","0","0"];

async function download(page,control,pathName){
  const [packet]=await Promise.all([page.waitForEvent("download"),page.locator(control).click()]);
  await packet.saveAs(pathName);
  return fs.readFile(pathName);
}

function snapshot(page){return page.evaluate(()=>window.uru5aAtlas.snapshot());}

async function ready(page,expected){
  await page.waitForFunction(filters=>{
    const s=window.uru5aAtlas?.snapshot();
    if(!s)return false;
    if(filters.profile&&s.state.profile!==filters.profile||filters.grid&&s.grid!==filters.grid||
       filters.story&&s.selection.record?.id!==filters.story||filters.full&&s.selection.fields.finite!==filters.full||
       filters.index!==undefined&&s.selection.index!==filters.index||
       filters.head&&s.selection.record?.selected!==filters.head||
       filters.plane&&s.state.plane!==filters.plane)return false;
    return !document.querySelector("#windowInfo").textContent.includes("Loading");
  },expected);
  return snapshot(page);
}

async function visitLab(page,analysis){
  const chosen=analysis.selection.record;
  assert.ok(chosen?.physical_id);
  await page.locator("#openLab").click();
  await page.waitForFunction(({physical,heading,full})=>{
    const snapshot=window.uru02f2Lab?.snapshot();
    return snapshot?.record?.request_id===physical&&snapshot?.pinState==="ready"&&
      (heading===null||snapshot?.headingState==="ready"&&snapshot?.headingRecord?.heading?.strict_status===heading)&&
      snapshot?.coverageRecord?.strict_status===full;
  },{physical:chosen.physical_id,heading:chosen.selected??null,full:chosen.full},{timeout:45000});
  const lab=await page.evaluate(()=>{
    const s=window.uru02f2Lab.snapshot();
    return {id:s.record.request_id,p:s.p,selected:s.heading,full:s.coverageRecord.strict_status,
      pose:document.querySelector("#arm").dataset.f2Assembly};
  });
  assert.equal(lab.id,chosen.physical_id);
  if(chosen.selected==="NO")assert.equal(lab.pose,"false");
  await page.getByText("Return to atlas section",{exact:true}).click();
  const returned=await ready(page,{profile:analysis.state.profile,grid:analysis.grid,
    full:chosen.full,plane:analysis.state.plane,head:chosen.selected});
  for(const k of ["index","window","plane","zoom","story","choice"])assert.equal(returned.state[k],analysis.state[k],k);
  assert.deepEqual(returned.selection.point,analysis.selection.point);
  return{lab,returned};
}

async function run(browser,mode,url){
  const home=path.join(out,mode);
  await fs.mkdir(home,{recursive:true});
  const context=await browser.newContext({offline:mode==="offline",acceptDownloads:true,viewport:{width:1420,height:1000}});
  const errors=[],remote=[];
  const page=await context.newPage();
  page.on("pageerror",error=>errors.push(String(error)));
  page.on("request",request=>{if(/^https?:/i.test(request.url()))remote.push(request.url());});
  page.setDefaultTimeout(30000);
  const checks={};
  try{
    await page.goto(url);
    checks.first=await ready(page,{profile:"P046",grid:"P046-detail",index:43444,full:"YES",head:"YES"});
    assert.deepEqual(checks.first.selection.point,nearLeft);
    await page.locator("#planes [data-plane='xy']").click();
    await page.locator("#aspect").selectOption("fit");
    await page.locator("#zoom").evaluate(input=>{input.value="137";input.dispatchEvent(new Event("input",{bubbles:true}));});
    await page.locator("#swap").click();
    checks.reversed=await ready(page,{profile:"P154",grid:"P154-detail",index:43444,full:"NO",head:"YES",plane:"xy"});
    assert.deepEqual(checks.reversed.selection.point,nearLeft);
    assert.equal(checks.reversed.state.zoom,137);
    const row=checks.reversed.selection.record;
    const neg=row.choices.findIndex(x=>x.input.heading?.[0]===-1);
    assert.ok(neg>=0,"The independent −X receipt must be available.");
    await page.locator("#rayChoice").selectOption(String(neg));
    checks.blocked=await ready(page,{head:"NO",full:"NO",index:43444});
    assert.ok(checks.blocked.selection.record.missing_ray);
    const csv=await download(page,"#csv",path.join(home,"section.csv"));
    assert.match(csv.toString(),/^index,x,y,z,ideal,free,finite,position/);
    assert.match(csv.toString(),/43444,-18\/25,0,0,YES,YES,NO,YES,PROVED_LOSS/);
    const png=await download(page,"#png",path.join(home,"section.png"));
    assert.equal(png.subarray(0,8).toString("hex"),"89504e470d0a1a0a");
    assert.ok(png.readUInt32BE(16)>250&&png.readUInt32BE(20)>200);
    const decoded=await page.evaluate(async bytes=>{
      const image=new Image();image.src="data:image/png;base64,"+bytes;
      await image.decode();return [image.naturalWidth,image.naturalHeight];
    },png.toString("base64"));
    assert.deepEqual(decoded,[png.readUInt32BE(16),png.readUInt32BE(20)]);
    const checked=JSON.parse(await download(page,"#json",path.join(home,"inspection.json")));
    assert.equal(checked.grid,"P154-detail");
    assert.equal(checked.index,43444);
    assert.deepEqual(checked.input.p,nearLeft);
    assert.equal(checked.physical_id,checks.blocked.selection.record.physical_id);
    assert.equal(checked.slice,"0");
    await page.locator("#planes [data-plane='yz']").click();
    await ready(page,{plane:"yz",index:43444,full:"NO"});
    const section=await download(page,"#csv",path.join(home,"section-yz.csv"));
    assert.ok(section.toString().trim().split(/\r?\n/).slice(1).every(row=>row.split(",")[1]==="-18/25"));
    await page.locator("#planes [data-plane='xy']").click();
    if(!atlasOnly)checks.roundTrip=await visitLab(page,checks.blocked);
    await page.screenshot({path:path.join(home,"swap-verified.png"),fullPage:true});
    await page.locator("#story").selectOption("P155-NZ");
    checks.coupled=await ready(page,{story:"P155-NZ",full:"NO"});
    assert.ok(checks.coupled.selection.record.excluded_branches.length>=4);
    if(!atlasOnly)checks.coupledRoundTrip=await visitLab(page,checks.coupled);
    await page.screenshot({path:path.join(home,"coupled-exclusion.png"),fullPage:true});
    await page.locator("#story").selectOption("P158-NZ");
    const first=await ready(page,{story:"P158-NZ",full:"NO"});
    await page.locator("#story").selectOption("P161-NZ");
    const next=await ready(page,{story:"P161-NZ",full:"NO"});
    assert.notEqual(first.selection.record.physical_id,next.selection.record.physical_id);
    assert.deepEqual(first.selection.point,next.selection.point);
    checks.registeredRepeats=[first.selection.record.physical_id,next.selection.record.physical_id];
    await page.locator("#profile").selectOption("W5-14");
    await ready(page,{profile:"W5-14",grid:"W5-14-detail"});
    const wCount=await page.evaluate(()=>window.uru5aAtlasGrids["W5-14-detail"].stats.count.finite.Y??0);
    assert.equal(wCount,0);
    await page.locator("#story").selectOption("W5-14 | 517/500");
    checks.offgrid=await ready(page,{story:"W5-14 | 517/500",index:null,full:"YES"});
    assert.deepEqual(checks.offgrid.selection.point,["517/500","0","0"]);
    assert.equal(checks.offgrid.grid,"W5-14-detail");
    await page.locator("#window").selectOption("lens");
    checks.lens=await ready(page,{story:"W5-14 | 517/500",grid:"W5-14-lens",full:"YES"});
    assert.deepEqual(checks.lens.selection.point,["517/500","0","0"]);
    if(!atlasOnly)checks.lensRoundTrip=await visitLab(page,checks.lens);
    await page.screenshot({path:path.join(home,"w5-lens.png"),fullPage:true});
    await page.locator("[data-tab='profiles']").click();
    checks.profiles=await page.locator("#profileRows tr").count();
    assert.ok(checks.profiles>=189);
    await page.locator("[data-tab='parameters']").click();
    assert.match(await page.locator("#parameterInfo").textContent(),/14 traced MIXED/);
    assert.equal(await page.locator("#boundaryInset canvas").count(),2);
    assert.match(await page.locator("#disappearingCut").textContent(),/249\/1000.*certified empty/);
    await page.getByRole("button",{name:"Share 0.364"}).click();
    checks.boundary=await ready(page,{story:"boundary-0.364",full:"YES"});
    await page.locator("[data-tab='parameters']").click();
    await page.screenshot({path:path.join(home,"parameters.png"),fullPage:true});
    await page.setViewportSize({width:465,height:790});
    assert.ok(await page.evaluate(()=>document.scrollingElement.scrollWidth<=innerWidth+1));
    assert.deepEqual(errors,[]);
    if(mode==="offline")assert.deepEqual(remote,[]);
    return{gate:"PASS",checks,requests:remote.length};
  }catch(error){
    await page.screenshot({path:path.join(home,"failure.png"),fullPage:true}).catch(()=>{});
    return {gate:"HOLD",error:String(error),current:await snapshot(page).catch(()=>null),checks,errors};
  }finally{
    await context.close();
  }
}

(async()=>{
  await fs.mkdir(out,{recursive:true});
  const browser=await chromium.launch({headless:true,executablePath:process.env.PA_POINTING_CHROME});
  try{
    const jobs=[run(browser,"offline",pathToFileURL(path.resolve(file)).href)];
    if(live!=="-")jobs.push(run(browser,"live",live));
    const rows=await Promise.all(jobs);
    await fs.writeFile(path.join(out,"atlas-browser.json"),JSON.stringify(rows,null,2)+"\n");
    for(const result of rows)assert.ok(result.gate==="PASS",result.error??"");
    console.log("PASS "+rows.length+" Atlas modes with exact sections, proof exports, swaps, parameters and return navigation");
  }finally{await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1;});
