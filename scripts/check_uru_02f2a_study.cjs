"use strict";

const assert=require("node:assert/strict");
const fs=require("node:fs/promises");
const path=require("node:path");
const {createHash}=require("node:crypto");
const {chromium}=require(process.env.PA_POINTING_PLAYWRIGHT||"playwright");
const [origin,output,fixtures]=process.argv.slice(2);
const url="/index.html?lab=v2&family=A&workspace=limited&experiment=02f2";
const stops=[[-60,60],[-135,120],[15,145],[-90,90],[-165,165]];
const losses=path.join(fixtures??"","w_lost.csv");
const target=[0,.5,1];
const plane={axis:"x",offset:0,n:27};
const baseStudy={
  schema:"uru.02f2a.study.v1",input:{abc:[1,1,.25],p:target,stops,heading:null},
  view:{plane,layer:"combined",mode:"section",clip:false},policy:{assisted:false},
};
const save=(file,value)=>fs.writeFile(path.join(output,file),JSON.stringify(value,null,2)+"\n");
const hash=value=>createHash("sha256").update(value).digest("hex");
const openURL=(study,route=url)=>{
  const link=new URL(route,origin);
  link.searchParams.set("study",JSON.stringify(study));return link.href;
};
const parsed=url=>JSON.parse(new URL(url).searchParams.get("study"));
const snapshot=tab=>tab.evaluate(()=>window.uru02f2Lab.snapshot());
const strictState=(tab,width,count)=>tab.waitForFunction(({width,count})=>{
  const s=window.uru02f2Lab?.snapshot();
  return s?.section?.complete&&s.referenceState==="ready"&&s.counts.YES===count&&s.stops[3][1]===width&&s.record;
},{width,count},{timeout:90000});
const fig=tab=>tab.locator('figure:has(canvas[aria-label="Joint-limited workspace section"]) figcaption');
const capture=(page,file)=>page.screenshot({path:path.join(output,file),fullPage:true,animations:"disabled"});

function csv(raw){
  const rows=[];
  for(const line of raw.trimEnd().split(/\r?\n/)){
    const values=[];
    const pattern=/(?:^|,)(?:"((?:[^"]|"")*)"|([^,]*))/g;
    let part;
    while((part=pattern.exec(line))){
      values.push(part[1]===undefined?part[2]:part[1].replaceAll('""','"'));
      if(pattern.lastIndex===0)throw Error("invalid CSV row");
    }
    rows.push(values);
  }
  const headers=rows.shift();
  return rows.map(row=>{
    assert.equal(row.length,headers.length,"complete CSV record");
    return Object.fromEntries(headers.map((key,i)=>[key,row[i]]));
  });
}

async function download(tab,button,name){
  const event=tab.waitForEvent("download");
  await tab.locator(button).click();
  const copy=path.join(output,name);
  await (await event).saveAs(copy);
  return fs.readFile(copy,"utf8");
}

async function main(){
  assert.ok(origin&&output&&fixtures,"Use check_uru_02f2a_study.cjs URL NEW_OUTPUT KIT_EXPECTED");
  await fs.mkdir(output);
  const expected=csv(await fs.readFile(losses,"utf8")).map(row=>Number(row.index));
  assert.equal(expected.length,36,"independent loss fixture");
  const browser=await chromium.launch({headless:true,executablePath:process.env.PA_POINTING_CHROME,
    args:["--disable-background-networking","--no-first-run"]});
  const context=await browser.newContext({viewport:{width:1440,height:900},acceptDownloads:true});
  const fresh=await browser.newContext({viewport:{width:1440,height:900},acceptDownloads:true});
  const page=await context.newPage(), clean=await fresh.newPage();
  const errors=[];
  for(const tab of [page,clean])tab.on("pageerror",error=>errors.push(error.message));
  try{
    await page.goto(openURL(baseStudy));
    await strictState(page,90,143);
    const before=await snapshot(page);
    assert.equal(before.record.strict_status,"YES");
    assert.deepEqual(before.p,target);
    await capture(page,"01-automatic-reference.png");
    const baselineCSV=await download(page,"#downloadWorkspaceMesh","02-baseline-section.csv");
    const baselineReceipt=await download(page,"#f2PinReceipt","03-baseline-receipt.json");
    const edit=await page.locator("#uruProfile").getAttribute("href");
    assert.equal(new URL(edit).hash,"#f2Profile");
    assert.deepEqual(parsed(edit).input.stops,stops);
    assert.equal(parsed(edit).input.heading,null);
    await page.locator("#uruProfile").click();
    assert.equal(await page.locator(":focus").getAttribute("id"),"f2Q1Enable");
    assert.equal(new URL(page.url()).pathname,"/index.html");

    await page.locator("#f2WristLower").fill("-89");
    await page.locator("#f2WristUpper").fill("89");
    await page.locator("#f2ApplyProfile").click();
    await strictState(page,89,107);
    const edited=await snapshot(page);
    assert.equal(edited.record.strict_status,"NO");
    assert.deepEqual(edited.p,target);
    assert.deepEqual(edited.section.grid.ideal_id,before.section.grid.ideal_id);
    assert.deepEqual(edited.section.rows.map(r=>r.ideal),before.section.rows.map(r=>r.ideal));
    assert.deepEqual(edited.differences.lost,expected);
    assert.deepEqual(edited.differences.gains,[]);
    const raw=await download(page,"#f2ExportStudy","04-edited-study.json");
    const study=JSON.parse(raw);
    assert.equal(study.schema,"uru.02f2a.study.v1");
    assert.deepEqual(study.reference,{abc:[1,1,.25],stops});
    assert.deepEqual(study.input.p,target);
    assert.equal(study.input.heading,null);
    assert.deepEqual(study.view.plane,plane);
    assert.equal(study.grid.id,edited.section.grid.grid_id);
    assert.equal(study.grid.reference_id,before.reference.grid.grid_id);
    assert.equal(study.grid.grid_calculation_id,edited.section.grid.grid_calculation_id);
    assert.equal(study.grid.reference_calculation_id,before.reference.grid.reference_calculation_id);
    assert.equal(study.identities.physical_request_id,edited.record.request_id);
    assert.equal(study.identities.position_calculation_id,edited.record.calculation_id);
    assert.equal(study.identities.selected_heading_id,null);
    assert.equal(study.input.units,"model");
    assert.deepEqual(study.grid.completed_ranges,[[0,729]]);
    const section=await download(page,"#downloadWorkspaceMesh","05-edited-section.csv");
    const armCSV=csv(section);
    assert.equal(armCSV.length,729);
    assert.deepEqual(armCSV.filter(row=>row.difference==="lost").map(row=>Number(row.index)),expected);
    const fixture=await context.request.post(new URL("/api/02f2/grid",origin).href,{data:{
      ...plane,abc:study.input.abc,stops:study.input.stops,
      revision:1,job:"a2-independent-browser-download",numeric:"binary64",
    }});
    assert.ok(fixture.ok(),await fixture.text());
    const reopened=await fixture.json();
    assert.equal(reopened.grid.grid_id,study.grid.id);
    assert.equal(reopened.rows.length,729);
    reopened.rows.forEach((row,i)=>{
      const file=armCSV[i];
      assert.deepEqual(["x","y","z"].map(axis=>Number(file[axis])),row.p);
      assert.equal(file.position_id??file.physical_id,row.request_id);
      assert.equal(file.profile_id,row.profile_id);
      assert.equal(file.calculation_id,row.calculation_id);
      assert.equal(file.position_status,row.ideal?row.status:"OUTSIDE_IDEAL");
      assert.equal(file.strict_status,row.strict_status);
      assert.equal(file.evidence_hash,row.evidence_hash);
    });
    await save("06-independent-service-section.json",reopened);
    await capture(page,"07-edited-automatic-reference.png");

    await page.locator("#f2UndoProfile").click();
    await strictState(page,90,143);
    assert.equal(await download(page,"#downloadWorkspaceMesh","08-undo-section.csv"),baselineCSV);
    assert.equal(await download(page,"#f2PinReceipt","09-undo-receipt.json"),baselineReceipt);
    assert.equal((await snapshot(page)).record.request_id,before.record.request_id);
    await page.locator("#f2SetReference").click();
    await page.locator("#f2WristLower").fill("-89");await page.locator("#f2WristUpper").fill("89");
    await page.locator("#f2ApplyProfile").click();
    await strictState(page,89,107);
    assert.deepEqual((await snapshot(page)).differences.lost,expected,"explicit reference");

    const compare=page.locator("#uruCompare");
    const capturedLink=await compare.getAttribute("href");
    const carried=parsed(capturedLink);
    assert.deepEqual(carried.input,study.input);
    assert.deepEqual(carried.reference,study.reference);
    assert.deepEqual(carried.grid,study.grid);
    await compare.click();
    await fig(page).filter({hasText:"36 lost"}).waitFor({timeout:90000});
    assert.match(await fig(page).textContent(),/107 reachable/);
    await capture(page,"10-native-gallery-reference.png");
    const galleryReturn=parsed(await page.locator("#f2AtlasOpen").getAttribute("href"));
    assert.deepEqual(galleryReturn,carried);
    await page.locator("#f2AtlasOpen").click();
    await strictState(page,89,107);
    const returned=await snapshot(page);
    assert.deepEqual(returned.differences.lost,expected);
    assert.equal(await download(page,"#downloadWorkspaceMesh","11-gallery-roundtrip.csv"),section);

    await clean.goto(openURL(baseStudy));
    await strictState(clean,90,143);
    await clean.locator("#f2StudyInput").setInputFiles(path.join(output,"04-edited-study.json"));
    await strictState(clean,89,107);
    assert.deepEqual((await snapshot(clean)).differences.lost,expected);
    assert.equal(await download(clean,"#downloadWorkspaceMesh","12-clean-import-section.csv"),section);
    await capture(clean,"13-clean-import.png");

    // Saved metadata remains an assertion about the download, never proof of a
    // matching profile, grid, or complete section.
    const badGrid={...study,
      grid:{...study.grid,id:"0".repeat(64),reference_id:"1".repeat(64),grid_calculation_id:"2".repeat(64)},
      identities:{...study.identities,full_pointing_id:"3".repeat(64)}};
    await clean.goto(openURL(badGrid));
    await strictState(clean,89,107);
    await clean.getByText(/saved grid identity changed/i).waitFor();
    await clean.getByText(/saved point, heading or full-pointing identity changed/i).waitFor();
    assert.equal((await snapshot(clean)).section.grid.grid_id,study.grid.id);

    const unavailable=await fresh.newPage();
    unavailable.on("pageerror",error=>errors.push(error.message));
    await unavailable.route("**/api/02f2/grid",async route=>{
      const req=route.request().postDataJSON();
      if(!req.job.startsWith("reference:"))return route.continue();
      await route.fulfill({status:409,json:{error:"Requested reference profile unavailable."}});
    });
    await unavailable.goto(openURL(study));
    await unavailable.waitForFunction(()=>window.uru02f2Lab?.snapshot().referenceState==="unavailable",{},{timeout:90000});
    const absent=await snapshot(unavailable);
    assert.equal(absent.counts.YES,107);
    assert.equal(absent.differences.comparable,false);
    assert.equal(absent.differences.lost.length,0);
    await unavailable.getByText(/reference needs a matching calculation/i).waitFor();

    const truncated=await fresh.newPage();
    truncated.on("pageerror",error=>errors.push(error.message));
    await truncated.route("**/api/02f2/grid",async route=>{
      const req=route.request().postDataJSON();
      if(req.start!==192||req.job.startsWith("reference:"))return route.continue();
      const response=await route.fetch(), body=await response.json();
      if(body.rows)body.rows.pop();
      await route.fulfill({response,json:body});
    });
    await truncated.goto(openURL(study));
    await truncated.waitForFunction(()=>window.uru02f2Lab?.snapshot().gridState==="unavailable",{},{timeout:90000});
    const partial=await snapshot(truncated);
    assert.equal(partial.counts.MISSING,537);
    assert.equal(partial.section.complete,false);
    assert.equal(partial.differences.comparable,false);
    const partialCSV=csv(await download(truncated,"#downloadWorkspaceMesh","14-truncated-section.csv"));
    assert.equal(partialCSV.filter(row=>row.position_status==="MISSING").length,537);
    const signed={...baseStudy,input:{abc:[1,1,.25],p:[1,0,0],
      stops:[["-15.0","15.0"],null,[80,140],null,null],
      heading:["2","0","0"],angles:{units:"degrees",signs:[1,-1,1,-1,1],offsets:[0,5,0,-3,0]}},
      view:{plane:{axis:"y",offset:"0.125",span:"2.75",n:27},layer:"reachable",mode:"section",clip:true}};
    await clean.goto(openURL(signed));
    await clean.waitForFunction(()=>{
      const s=window.uru02f2Lab?.snapshot();
      return s?.headingState==="ready"&&s.section?.complete&&s.referenceState==="ready"&&
        document.querySelector("#f2WitnessChoice").options.length>1;
    },{},{timeout:90000});
    const options=await clean.locator("#f2WitnessChoice option").evaluateAll(items=>items.map(item=>item.value));
    const selected=options[1];
    await clean.locator("#f2WitnessChoice").selectOption(selected);
    await clean.waitForFunction(w=>document.querySelector("#arm").dataset.f2WitnessId===w,selected);
    const signedLink=parsed(await clean.locator("#uruCompare").getAttribute("href"));
    assert.deepEqual(signedLink.input,{...signed.input,units:"model"});
    assert.deepEqual(signedLink.view.plane,signed.view.plane);
    assert.equal(signedLink.view.clip,true);
    assert.equal(signedLink.selection.witness_id,selected);
    assert.deepEqual(signedLink.identities.selected_ray,{
      schema:"uru.02f2a.normalized-ray.v1",ratios:["1","0","0"],norm_squared:"1"});
    await download(clean,"#f2ExportStudy","15-calibrated-selected-study.json");
    await clean.locator("#uruCompare").click();
    await clean.waitForFunction(w=>document.querySelector("#f2AtlasArm")?.dataset.f2WitnessId===w,selected);
    await clean.locator("#f2AtlasOpen").click();
    await clean.waitForFunction(w=>document.querySelector("#arm")?.dataset.f2WitnessId===w,selected);
    const rechecked=await snapshot(clean);
    assert.deepEqual(rechecked.p,signed.input.p);
    assert.deepEqual(rechecked.angles,signed.input.angles);
    assert.deepEqual(rechecked.heading,signed.input.heading);
    assert.equal(rechecked.headingRecord.identities.selected_heading_id,signedLink.identities.selected_heading_id);
    assert.equal(rechecked.headingRecord.identities.full_pointing_id,signedLink.identities.full_pointing_id);
    assert.deepEqual(rechecked.plane,signed.view.plane);
    assert.equal(await clean.locator("#f2Clip").isChecked(),true);
    await capture(clean,"16-selected-calibrated-assembly.png");
    const stale=await fresh.newPage();
    stale.on("pageerror",error=>errors.push(error.message));
    const oldPoint=await context.request.post(new URL("/api/02f2/point",origin).href,{data:{
      request:{abc:baseStudy.input.abc,p:target,stops},revision:0,selection:0,numeric:"binary64",
    }});
    assert.ok(oldPoint.ok(),await oldPoint.text());
    const staleRecord=(await oldPoint.json()).record;
    assert.equal(staleRecord.status,"YES");
    await stale.route("**/api/02f2/point",async route=>{
      const {revision,selection}=route.request().postDataJSON();
      await route.fulfill({status:200,json:{revision,selection,record:staleRecord}});
    });
    await stale.goto(openURL(study,"/workspace_atlas/index.html?experiment=02f2"));
    await stale.locator("#f2AtlasStatus").filter({hasText:"another authored physical request"}).waitFor();
    assert.equal(await stale.locator("#f2AtlasArm").getAttribute("data-f2-assembly"),"false");
    assert.deepEqual(errors,[]);
    await save("study-browser.json",{gate:"PASS",engine:browser.version(),target,
      baseline:before.counts.YES,edited:edited.counts.YES,losses:expected,ideal:before.section.grid.ideal_id,
      baselineGrid:before.section.grid.grid_id,editedGrid:edited.section.grid.grid_id,
      undoCSV:hash(baselineCSV),undoReceipt:hash(baselineReceipt),editedCSV:hash(section),
      changedGridHeld:true,staleGalleryProfileHeld:true,referenceUnavailable:true,truncatedMissing:partial.counts.MISSING,
      selected,calibrated:signedLink.input.angles,exactRay:signedLink.identities.selected_ray,
      editor:edit,compare:capturedLink,errors});
    console.log("PASS: exact W navigation, automatic and explicit reference, unchanged ideal/pin, 36 losses, real CSV service readback, undo, clean reload and stale/incomplete controls");
  }finally{await browser.close();}
}
main().catch(error=>{console.error(error);process.exitCode=1;});
