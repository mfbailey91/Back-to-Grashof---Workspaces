"use strict";
const assert=require("node:assert/strict");
const fs=require("node:fs/promises");
const path=require("node:path");
const {chromium}=require(process.env.PA_POINTING_PLAYWRIGHT||"playwright");
const [origin,out]=process.argv.slice(2);

const stops=[[-60,60],[-135,120],[15,145],["-89.00","89.00"],[-165,165]];
const study={
  schema:"uru.02f2.study.v1",
  input:{abc:[1,1,.25],p:[0,.5,1],stops,angles:{units:"degrees",signs:[1,1,1,1,1]},heading:[0,0,1]},
  view:{plane:{axis:"z",offset:.125,n:27},layer:"reachable",mode:"section"},
  reference:{stops:[[-60,60],[-135,120],[15,145],[-90,90],[-165,165]]},
  policy:{assisted:false},
};
const make=(p,query)=>{const url=new URL(p,origin);url.searchParams.set("study",JSON.stringify(query));return url.href;};
const gallery="/workspace_atlas/index.html?experiment=02f2";
const lab="/index.html?lab=v2&family=A&workspace=limited&experiment=02f2";
const parse=url=>JSON.parse(new URL(url).searchParams.get("study"));
function physical(value){
  assert.ok(["uru.02f2.study.v1","uru.02f2a.study.v1"].includes(value.schema),"supported study schema");
  return {input:{...value.input,units:value.input.units??"model",heading:value.input.heading??null},
    view:{plane:value.view.plane,layer:value.view.layer,mode:value.view.mode},reference:value.reference?{abc:value.input.abc,...value.reference}:undefined,policy:value.policy};
}

async function main(){
  if(!origin||!out)throw Error("Use check_uru_02f2_s6.cjs BASE_URL NEW_OUTPUT");
  await fs.mkdir(out,{recursive:true});
  const browser=await chromium.launch({headless:true,executablePath:process.env.PA_POINTING_CHROME});
  const context=await browser.newContext({viewport:{width:1440,height:900},acceptDownloads:true});
  const page=await context.newPage();
  const fresh=await browser.newContext({viewport:{width:390,height:844},acceptDownloads:true});
  const isolation=await fresh.newPage();
  const errors=[], requests=[], queueRejected=[];
  for(const tab of [page,isolation]){
    tab.on("pageerror",error=>errors.push(String(error)));
    tab.on("request",r=>{if(new URL(r.url()).pathname.startsWith("/api/02f2/"))requests.push(r.url());});
    tab.on("response",r=>{if(r.status()===429)queueRejected.push({url:r.url(),request:r.request().postDataJSON()});});
  }
  const box=page.locator("#f2AtlasStudy");
  const available=JSON.parse(await fs.readFile(path.join(__dirname,"../configs/uru_02f2/studies.json"),"utf8"));
  const unresolved=available.find(row=>row.label.includes("unresolved edited-profile center"));
  assert.ok(unresolved);
  const galleryGrade=async status=>{
    await page.waitForFunction(expected=>document.querySelector("#f2AtlasStatus")?.dataset.f2Status===expected,status);
    await page.waitForFunction(()=>document.querySelector("#f2AtlasArm")?.dataset.f2Assembly!==undefined);
    return page.locator("#f2AtlasStatus").evaluate(element=>({...element.dataset,text:element.textContent}));
  };
  const labGrade=async(tab,status)=>{
    await tab.waitForFunction(expected=>window.uru02f2Lab?.snapshot().record?.status===expected,status,{timeout:60000});
    return tab.evaluate(()=>window.uru02f2Lab.snapshot());
  };
  const grab=async selector=>{
    const url=await page.locator(selector).getAttribute("href");
    assert.ok(parse(url),"missing the complete study");
    return url;
  };
  try{
    await page.goto(make(gallery,study));
    await box.waitFor();
    const reach=await galleryGrade("NO");
    assert.equal(reach.f2Strict,"NO");
    assert.equal(await page.locator("#f2AtlasArm").getAttribute("data-f2-assembly"),"false");
    assert.equal(await page.locator(".case-row").count(),10);
    assert.deepEqual(await page.locator(".case-row").evaluateAll(rows=>rows.map(row=>row.id)),
      Array.from({length:10},(_,i)=>"case-"+String(i+1).padStart(2,"0")));
    await page.waitForFunction(()=>!!document.querySelector('canvas[aria-label="Joint-limited workspace section"]')?.dataset.f2GridId);
    await page.screenshot({path:path.join(out,"01-gallery-excluded.png"),animations:"disabled"});
    const oldLink=await grab("#open-lab");
    assert.deepEqual(physical(parse(oldLink)),physical(study));
    const beforeCamera=requests.length;
    await page.locator("#camera-side").click();
    assert.equal(await grab("#open-lab"),oldLink);
    assert.equal(requests.length,beforeCamera);
    await page.locator("#open-lab").click();
    const reopened=await labGrade(page,"NO");
    assert.deepEqual(reopened.p,study.input.p);
    assert.deepEqual(reopened.stops,study.input.stops);
    assert.deepEqual(reopened.angles,study.input.angles);
    assert.equal(reopened.record.request_id,reach.f2RequestId);
    assert.equal(await page.locator("#arm").getAttribute("data-f2-assembly"),"false");
    assert.deepEqual(physical(parse(await grab("#workspaceGallery"))),physical(study));
    await page.locator("#workspaceGallery").click();
    await galleryGrade("NO");
    assert.deepEqual(physical(parse(await grab("#f2AtlasOpen"))),physical(study));

    // Change to an arm with no packaged limited gallery record. Exact authored
    // stops, calibration and display state still pass through the unsolved entry.
    await page.locator("#example").selectOption("01");
    const unsolved=await galleryGrade("MISSING");
    assert.match(unsolved.text,/unavailable/i);
    const unsolvedLink=await grab("#f2AtlasOpen");
    const unsolvedStudy=parse(unsolvedLink);
    assert.notDeepEqual(unsolvedStudy.input.abc,study.input.abc);
    assert.deepEqual(unsolvedStudy.input.stops,study.input.stops);
    assert.deepEqual(unsolvedStudy.input.angles,study.input.angles);
    await page.locator("#f2AtlasOpen").click();
    await page.waitForFunction(()=>window.uru02f2Lab?.snapshot());
    assert.deepEqual(physical(parse(await grab("#workspaceGallery"))),physical(unsolvedStudy));
    await page.locator("#workspaceGallery").click();
    await galleryGrade("MISSING");
    assert.deepEqual(physical(parse(await grab("#f2AtlasOpen"))),physical(unsolvedStudy));

    // The gallery must not map a custom decimal geometry to W, even when
    // the values happen to round to the same browser rendering coordinates.
    const nearby={...study,input:{...study.input,abc:["1.000000000000000000001",1,.25]}};
    await page.goto(make(gallery,nearby));
    await galleryGrade("MISSING");
    assert.equal(await box.getAttribute("data-f2-arm"),"custom");
    assert.deepEqual(physical(parse(await grab("#f2AtlasOpen"))),physical(nearby));

    await page.goto(make(gallery,unresolved));
    const closedGrade=await galleryGrade("NO");
    assert.equal(closedGrade.f2Strict,"NO");
    assert.match(closedGrade.text,/component-refinement-cover/);
    assert.equal(await page.locator("#f2AtlasArm").getAttribute("data-f2-assembly"),"false");
    await page.locator("#f2AtlasOpen").click();
    const closedQuery=await labGrade(page,"NO");
    assert.equal(closedQuery.record.request_id,closedGrade.f2RequestId);
    assert.equal(closedQuery.record.strict_status,"NO");
    assert.deepEqual(physical(parse(await grab("#workspaceGallery"))),physical(unresolved));
    await page.locator("#workspaceGallery").click();
    await galleryGrade("NO");
    assert.deepEqual(physical(parse(await grab("#f2AtlasOpen"))),physical(unresolved));

    const positive={...study,input:{...study.input,stops:study.reference.stops},
      view:{...study.view,plane:{axis:"x",offset:0,n:27}}};
    const malicious={...positive,evidence:{status:"NO",witness:{source:[0,0,0,0,0]}}};
    await isolation.goto(make(lab,malicious));
    const witness=await labGrade(isolation,"YES");
    assert.equal(witness.record.strict_status,"YES");
    assert.ok(witness.record.witness.witness_id);
    assert.deepEqual(witness.p,positive.input.p);
    assert.deepEqual(witness.stops,positive.input.stops);
    assert.equal(await isolation.locator("#arm").getAttribute("data-f2-witness-id"),witness.record.witness.witness_id);
    await isolation.locator("#workspaceGallery").click();
    await isolation.waitForFunction(()=>document.querySelector("#f2AtlasArm")?.dataset.f2Assembly==="true");
    assert.equal(await isolation.locator("#f2AtlasArm").getAttribute("data-f2-witness-id"),witness.record.witness.witness_id);
    assert.equal(parse(await isolation.locator("#f2AtlasOpen").getAttribute("href")).evidence,undefined);
    await isolation.screenshot({path:path.join(out,"02-clean-profile-surviving-witness.png"),animations:"disabled"});
    assert.deepEqual(errors,[]);
    assert.deepEqual(queueRejected,[],"navigation must not leave the request queue saturated");
    await fs.writeFile(path.join(out,"s6-gallery-browser.json"),JSON.stringify({
      status:"PASS",engine:browser.version(),excluded:reach,excludedRequest:reopened.record.request_id,
      unsolved:unsolvedStudy.input,custom:nearby.input,resolvedHistoric:closedGrade,
      restoredWitness:witness.record.witness.witness_id,errors,queueRejected
    },null,2)+"\n");
    console.log("PASS: excluded, newly resolved Arm 09, and unavailable round trips, exact geometry matching, original ten cards, camera zero requests, clean-profile checked witness and untrusted evidence discarded.");
  }finally{await browser.close();}
}
main().catch(error=>{console.error(error);process.exitCode=1;});

