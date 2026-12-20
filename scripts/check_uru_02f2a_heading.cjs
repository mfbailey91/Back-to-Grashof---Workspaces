"use strict";
const assert=require("node:assert/strict");
const fs=require("node:fs/promises");
const path=require("node:path");
const {chromium}=require("playwright");
const [origin, output, phase]=process.argv.slice(2);
const profile=yaw=>[[-yaw,yaw],null,[80,140],null,null];
const nominal=[[-60,60],[-135,120],[15,145],[-90,90],[-165,165]];
const blocked=["9/41","-40/41",0];
const main=async()=>{
  await fs.mkdir(output,{recursive:true});
  const browser=await chromium.launch({headless:true,executablePath:process.env.PA_POINTING_CHROME});
  const page=await browser.newPage({viewport:{width:1440,height:900}});
  const requests=[], errors=[];
  page.on("pageerror",error=>errors.push(String(error)));
  page.on("request",r=>{
    const route=new URL(r.url()).pathname;
    if(route.startsWith("/api/02f2/"))requests.push({route,body:r.postDataJSON()});
  });
  const urls=(target,stops,heading)=>{
    const url=new URL("/index.html?lab=v2&family=A&workspace=limited&experiment=02f2&example=W",origin);
    url.searchParams.set("target",target.join(","));
    url.searchParams.set("stops",JSON.stringify(stops));
    if(heading)url.searchParams.set("direction",heading.join(","));
    return url.href;
  };
  const row=()=>page.evaluate(()=>{
    const s=uru02f2Lab.snapshot(), visible=(id)=>document.getElementById(id).dataset.f2Status;
    return {p:s.p,stops:s.stops,heading:s.heading,headingState:s.headingState,record:s.record,
      assembly:document.getElementById("arm").dataset.f2WitnessId, headingPose:uru02f2Lab.presentation()?.kind,
      grid:s.section?.grid?.grid_id, coverageRecord:s.coverageRecord, activeHeading:s.headingRecord,
      displayed:[visible("workspaceReachEvidence"),visible("workspaceHeadingEvidence"),visible("workspaceFullEvidence")]};
  });
  const wait=(status,coverage,heading,grid=false)=>page.waitForFunction(({status,coverage,heading,grid})=>{
    const s=window.uru02f2Lab?.snapshot();
    return !!s?.record&&s.record.status===status&&(!grid||s.gridState==="ready")&&
      (coverage==null||document.querySelector("#workspaceFullEvidence")?.dataset.f2Status===coverage)&&
      (heading==null||document.querySelector("#workspaceHeadingEvidence")?.dataset.f2Status===heading)&&
      (status!=="YES"||document.querySelector("#arm")?.dataset.f2WitnessId===uru02f2Lab.presentation()?.witness?.witness_id);
  },{status,coverage,heading,grid},{timeout:120000});
  const enter=async heading=>{
    for(const [i, item] of heading.entries())await page.locator("#f2Heading"+"XYZ"[i]).fill(String(item));
    await page.locator("#f2CheckHeading").click();
  };
  const capture=name=>page.screenshot({path:path.join(output,name+".png"),animations:"disabled",fullPage:true});
  const grids=()=>requests.filter(r=>r.route.endsWith("/grid")).length;
  const pins=()=>requests.filter(r=>r.route.endsWith("/point")).length;
  try{
    if(phase!=="red"){
      await page.goto(urls([1,0,0],profile(15),[1,0,0]));
      await wait("YES","YES","YES",true);
      const before=await row();
      await capture("01-wide-position-heading-full");
      await page.locator("#f2Q1Lower").fill("-14");
      await page.locator("#f2Q1Upper").fill("14");
      await page.locator("#f2ApplyProfile").click();
      await wait("YES","NO","YES",true);
      const narrow=await row();
      assert.deepEqual(narrow.p,before.p);
      await capture("02-same-tip-full-pointing-lost");
      const pinsBefore=pins(), gridsBefore=grids(), camera=await page.evaluate(()=>window.pointingLab.getView().cam);
      await page.locator("[data-camera=side]").click();
      assert.notDeepEqual(await page.evaluate(()=>window.pointingLab.getView().cam),camera);
      assert.deepEqual([pins(),grids()],[pinsBefore,gridsBefore]);
      assert.deepEqual((await row()).record.identities,narrow.record.identities);
      await page.locator("#f2Plane").selectOption("y");
      await page.waitForFunction(()=>{
        const view=uru02f2Lab.snapshot();
        return view.plane.axis==="y"&&view.gridState==="ready"&&view.referenceState==="ready";
      },{},{timeout:120000});
      assert.equal(pins(),pinsBefore);
      assert.ok(grids()>gridsBefore);
      assert.notEqual((await row()).grid,narrow.grid);
      assert.deepEqual((await row()).record.identities,narrow.record.identities);
      const n=grids();
      assert.deepEqual(narrow.p,[1,0,0]);
      assert.notEqual(narrow.record.request_id,before.record.request_id);
      assert.equal(narrow.headingPose,"heading-witness");
      await capture("02-narrow-still-legal");
      const headingPins=pins();
      await enter(blocked);
      await wait("YES","NO","NO");
      const missing=await row();
      assert.deepEqual(missing.heading,blocked);
      assert.equal(missing.record.request_id,narrow.record.request_id);
      assert.equal(missing.record.calculation_id,narrow.record.calculation_id);
      assert.equal(missing.headingPose,"witness");
      assert.equal(grids(),n);
      assert.equal(pins(),headingPins+1);
      await capture("03-narrow-exact-blocked-heading");
      await page.locator("#f2ClearHeading").click();
      await wait("YES","NO","MISSING");
      const cleared=await row();
      assert.equal(cleared.activeHeading,null);
      assert.equal(cleared.heading,null);
      assert.equal(grids(),n);
      assert.equal(pins(),headingPins+1);
      await enter([1,0,0]);
      await wait("YES","NO","YES");
      await page.locator("#f2UndoProfile").click();
      await wait("YES","YES","YES",true);
      const undo=await row();
      assert.equal(undo.record.request_id,before.record.request_id);
      assert.equal(undo.record.evidence_hash,before.record.evidence_hash);
      assert.equal(undo.activeHeading.direction_evidence_hash,before.activeHeading.direction_evidence_hash);
      assert.equal(undo.assembly,before.assembly);
      await fs.writeFile(path.join(output,"pointing-transition.json"),JSON.stringify({before,narrow,missing,cleared,undo},null,2));
    }
    await page.goto(urls([0,.5,1],nominal));
    await wait("YES",null,null,true);
    await enter([1,0,0]);
    await wait("YES",null,"NO");
    const active=await row();
    await page.locator("#f2ClearHeading").click();
    const cleared=await row();
    assert.equal(cleared.heading,null);
    assert.equal(cleared.activeHeading,null);
    assert.deepEqual(active.p,cleared.p);
    await fs.writeFile(path.join(output,"clear-regression.json"),JSON.stringify({active,cleared},null,2));
    if(phase==="red"){
      assert.equal(cleared.displayed[1],"NO","expected old stale NO");
      console.log("RED: cleared W heading still paints NO with null selection");
      return;
    }
    assert.equal(cleared.displayed[1],"MISSING");
    assert.equal(cleared.headingPose,"witness");
    await capture("04-cleared-nominal-heading");
    let release,responseCaptured, finished;
    const held=new Promise(resolve=>{ release=resolve; });
    const ready=new Promise(resolve=>{ responseCaptured=resolve; });
    const late=new Promise(resolve=>{ finished=resolve; });
    await page.route("**/api/02f2/point",async route=>{
      if(!route.request().postDataJSON().request.heading){await route.continue();return;}
      const response=await route.fetch();
      responseCaptured();
      await held;
      try{await route.fulfill({response});}catch{}
      finished();
    });
    await enter([1,0,0]);
    await ready;
    await page.locator("#f2ClearHeading").click();
    release();
    await late;
    await wait("YES",null,"MISSING");
    const afterLate=await row();
    assert.equal(afterLate.heading,null);
    assert.equal(afterLate.activeHeading,null);
    assert.equal(afterLate.displayed[1],"MISSING");
    assert.equal(afterLate.assembly,cleared.record.witness.witness_id);
    await page.unroute("**/api/02f2/point");
    await page.locator("#f2ResetProfile").click();
    await wait("YES",null,"MISSING",true);
    assert.deepEqual((await row()).stops[3],[-165,165]);
    await page.locator("#f2UndoProfile").click();
    await page.waitForFunction(()=>uru02f2Lab.snapshot().stops[3].join(",")==="-90,90");
    await wait("YES",null,"MISSING",true);
    assert.equal((await row()).heading,null);
    assert.deepEqual(errors,[]);
    await fs.writeFile(path.join(output,"browser.json"),JSON.stringify({gate:"PASS",engine:browser.version(),requests,afterLate,afterUndo:await row()},null,2));
    console.log("PASS: fixed-tip full-pointing transition, heading clear, delayed reply, reset and undo");
  }catch(error){
    const state=await row().catch(()=>null);
    await fs.writeFile(path.join(output,"failure-state.json"),JSON.stringify({state,requests,errors},null,2));
    throw error;
  }finally{await browser.close();}
};
main().catch(error=>{console.error(error);process.exitCode=1;});
