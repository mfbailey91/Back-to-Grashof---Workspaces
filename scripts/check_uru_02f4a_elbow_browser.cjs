"use strict";
const assert=require("node:assert/strict"),fs=require("node:fs/promises"),path=require("node:path");
const {chromium}=require(process.env.PA_POINTING_PLAYWRIGHT||"playwright");
const [base,output,mode]=process.argv.slice(2);
const url=new URL("/index.html?lab=v2&family=A&workspace=limited&experiment=02f4",base).href;
const report={};
const wfree=[[-15,15],null,[80,140],null,null];
const w5=[[-15,15],[-170,170],[[-140,-100],[100,140]],[-165,165],[-165,165]];
const read=page=>page.evaluate(()=>{
  const state=window.uru02f2Lab.snapshot(), f=window.uru02f3Lab.snapshot();
  const w=window.uru02f2Lab.presentation()?.witness;
  return {preset:document.querySelector("#f3Control").value,message:document.querySelector("#f3ProfileNote")?.textContent,
    id:state.record?.request_id, profile:state.record?.profile_id, full:f.full?.strict_status,
    sphere:f.full?.calculation_id, selected:state.headingRecord?.heading?.strict_status, heading:state.heading,
    elbow:w?.elbow_sign,witness:w?.witness_id,p:state.p,stops:state.stops,angles:state.angles,
    assembly:document.querySelector("#arm").dataset.f2Assembly,camera:window.pointingLab.getView().cam,
    atlas:window.uru02f2Lab.atlas(),atlasBound:document.querySelector("#f4Controls")?.dataset.profileMatches,
    branch:f.branch,map:f.map?.status};
});
const capture=(page,name)=>page.screenshot({path:path.join(output,name+".png"),fullPage:true,animations:"disabled"});
const ready=(page,full,selected)=>page.waitForFunction(([full,selected])=>{
  const s=window.uru02f2Lab?.snapshot(),f=window.uru02f3Lab?.snapshot();
  return s?.record&&s.pinState==="ready"&&s.headingState==="ready"&&f?.physical===s.record.request_id&&
    (full===undefined||f.full?.strict_status===full)&&
    (selected===undefined||s.headingRecord?.heading?.strict_status===selected);
},[full,selected],{timeout:20000});
async function pin(page,id){
  await page.locator("#f4Pins").selectOption(id);
  await page.locator("#f4UsePin").click();
  await ready(page);
}
async function exportStudy(page,name){
  const [file]=await Promise.all([page.waitForEvent("download"),page.locator("#f2ExportStudy").click()]);
  const destination=path.join(output,name);
  await file.saveAs(destination);
  return destination;
}
function unchanged(a,b){
  for(const k of ["id","profile","full","heading","selected","p","stops","angles","camera","sphere"])
    assert.deepEqual(a[k],b[k],k);
}
function sameExperiment(a,b){
  for(const i of [0,1,3,4])assert.deepEqual(a.stops[i],b.stops[i]);
  for(const k of ["p","angles","camera"])assert.deepEqual(a[k],b[k],k);
}
(async()=>{
  await fs.mkdir(output,{recursive:true});
  const browser=await chromium.launch({headless:true,executablePath:process.env.PA_POINTING_CHROME});
  try{
    const ctx=await browser.newContext({acceptDownloads:true,viewport:{width:1440,height:900}});
    const page=await ctx.newPage();
    await page.goto(url);
    await ready(page,"YES","YES");
    await pin(page,"wfree-15");
    const prePin=await read(page);
    assert.deepEqual(prePin.stops,wfree);
    const pinFile=await exportStudy(page,"wfree-pin.study.json");
    await page.locator("#f3Positive").click();
    await ready(page);
    const afterPin=await read(page);
    report.pin={before:prePin,after:afterPin};
    unchanged(prePin,afterPin);
    if(mode==="parent")return;
    assert.equal(afterPin.preset,"Wfree");
    await page.locator("#f3Negative").click();
    await ready(page);
    const rejected=await read(page);
    unchanged(afterPin,rejected);
    assert.match(rejected.message,/no legal negative/i);
    await page.locator("#f3Both").click();
    await ready(page);
    unchanged(prePin,await read(page));
    report.rejected=rejected;
    await capture(page,"wfree-preserved");

    await pin(page,"w5-15");
    await page.locator("#f3Control").selectOption("Wfree");
    await ready(page,"YES","YES");
    const preset=await read(page);
    assert.equal(preset.id,prePin.id);
    await page.locator("#f3Positive").click();
    await ready(page,"YES","YES");
    unchanged(preset,await read(page));
    await page.locator("#f3Both").click();
    await ready(page,"YES","YES");
    unchanged(preset,await read(page));
    report.preset=preset;

    const fresh=await browser.newContext({acceptDownloads:true,viewport:{width:1440,height:900}});
    const cold=await fresh.newPage();
    await cold.goto(url);
    await ready(cold,"YES","YES");
    await cold.locator("#f2StudyInput").setInputFiles(pinFile);
    await cold.waitForFunction(id=>window.uru02f3Lab?.snapshot().physical===id,prePin.id);
    await ready(cold,"YES","YES");
    const imported=await read(cold);
    await cold.locator("#f3Positive").click();
    await ready(cold,"YES","YES");
    unchanged(imported,await read(cold));
    await cold.locator("#f3Both").click();
    await ready(cold,"YES","YES");
    unchanged(imported,await read(cold));
    report.imported=imported;
    await fresh.close();

    for(const [sign,button,ray] of [[1,"Positive","DPlus"],[-1,"Negative","DMinus"]]){
      await pin(page,"w5-15");
      const baseline=await read(page);
      await page.locator("#f3"+button).click();
      await page.locator("#f3"+ray).click();
      await ready(page,"NO","NO");
      const restricted=await read(page);
      sameExperiment(baseline,restricted);
      assert.equal(restricted.assembly,"false");
      assert.equal(restricted.atlasBound,"false");
      await exportStudy(page,button.toLowerCase()+"-restricted.study.json");
      await capture(page,button.toLowerCase()+"-restricted");
      await page.locator("#f3Both").click();
      await ready(page,"YES","YES");
      const restored=await read(page);
      assert.equal(restored.id,baseline.id);
      assert.equal(restored.elbow,-sign);
      assert.equal(restored.assembly,"true");
      assert.deepEqual(restored.heading,restricted.heading);
      sameExperiment(restricted,restored);
      await capture(page,button.toLowerCase()+"-restored");
      await page.locator("#f3Branch").selectOption(button.toLowerCase());
      await page.waitForFunction(()=>window.uru02f3Lab.snapshot().map?.status==="NO",null,{timeout:20000});
      const signed=await read(page);
      unchanged(restored,signed);
      await page.locator("#f3Branch").selectOption("union");
      report[button]={baseline,restricted,restored,signed};
    }
    await pin(page,"w5-15");
    await page.locator("#f3Positive").click();
    await ready(page,"NO","YES");
    const file=await exportStudy(page,"singleton.study.json");
    await page.locator("#f2UndoProfile").click();
    await ready(page,"YES","YES");
    assert.deepEqual((await read(page)).stops,w5);
    await page.locator("#f2StudyInput").setInputFiles(file);
    await ready(page,"NO","YES");
    const singleton=await read(page);
    await page.locator("#f3Both").click();
    await ready(page,"NO","YES");
    unchanged(singleton,await read(page));
    await page.locator("#f2Q1Lower").fill("-14");
    await page.locator("#f2Q1Upper").fill("14");
    await page.locator("#f2ApplyProfile").click();
    await ready(page,"NO","YES");
    const edited=await read(page);
    assert.deepEqual(edited.stops[0],[-14,14]);
    await page.locator("#f3Both").click();
    await ready(page,"NO","YES");
    unchanged(edited,await read(page));
    await page.locator("#f2UndoProfile").click();
    await ready(page,"NO","YES");
    const undone=await read(page);
    unchanged(singleton,undone);
    report.edit={singleton,edited,undone};

    const seam=path.join(output,"calibrated-seam-input.study.json");
    await fs.writeFile(seam,JSON.stringify({schema:"uru.02f3.study.v1",
      input:{abc:[2,1,"1/4"],p:["5/4",0,0],stops:[null,null,[172,172],null,null],
        angles:{units:"degrees",offsets:[0,0,-8,0,0]},heading:[1,0,0]},
      policy:{assisted:false},
      view:{plane:{axis:"z",offset:0,n:27},layer:"full_pointing",mode:"section",clip:false}}));
    await page.locator("#f2StudyInput").setInputFiles(seam);
    await page.waitForFunction(()=>window.uru02f2Lab?.snapshot()?.stops?.[2]?.[0]===172);
    await ready(page,"NO","YES");
    const neutral=await read(page);
    assert.equal(neutral.elbow,0);
    assert.equal(neutral.assembly,"true");
    const views={};
    for(const sign of ["positive","negative"]){
      await page.locator("#f3Branch").selectOption(sign);
      await ready(page,"NO","YES");
      views[sign]=await read(page);
      unchanged(neutral,views[sign]);
      assert.equal(views[sign].elbow,0);
      assert.equal(views[sign].witness,neutral.witness);
      assert.equal(views[sign].assembly,"true");
    }
    report.neutral={neutral,views};
    await capture(page,"calibrated-shared-elbow");
  }finally{
    await fs.writeFile(path.join(output,"physical-controls.json"),JSON.stringify(report,null,2)+"\n");
    await browser.close();
  }
})().then(()=>console.log("PASS: fixed physical elbow controls and shared signed contacts."))
  .catch(error=>{console.error(error);process.exitCode=1;});
