"use strict";

const assert=require("node:assert/strict");
const fs=require("node:fs/promises");
const path=require("node:path");
const {chromium}=require(process.env.PA_POINTING_PLAYWRIGHT||"playwright");

const [base,output]=process.argv.slice(2);
if(!output)throw new Error("Usage: check_uru_02f4a_revisions.cjs LIVE_ORIGIN OUTPUT");
const home=new URL("/index.html?lab=v2&family=A&workspace=limited&experiment=02f4",base).href;
const snapshot=page=>page.evaluate(()=>{
  const s=window.uru02f2Lab.snapshot(), f=window.uru02f3Lab.snapshot();
  return {p:s.p,physical:f.physical,effective:f.full?.calculation_id,full:f.full?.strict_status,
    circleParent:f.circle?.physical_id,circle:f.circle?.sha256,mapParent:f.map?.parent_id,
    map:f.map?.certificate?.sha256,selected:s.heading,selection:s.selection,
    arm:document.querySelector("#arm").dataset.f2Assembly,
    note:document.querySelector("#f2StudyReadout").textContent};
});
const ready=(page,grade,heading)=>page.waitForFunction(([grade,heading])=>{
  const s=window.uru02f2Lab?.snapshot(), f=window.uru02f3Lab?.snapshot();
  return s?.pinState==="ready"&&f?.physical===s.record?.request_id&&f?.full?.strict_status===grade&&
    s.headingRecord?.heading?.strict_status===heading;
},[grade,heading]);
async function freezeNext(page,kind){
  let release,observe;
  const gate=new Promise(resolve=>{release=resolve;});
  const packet=new Promise(resolve=>{observe=resolve;});
  const pattern="**/api/02f4/"+kind;
  let held=false;
  await page.route(pattern,async route=>{
    if(held){
      await route.continue();
      return;
    }
    held=true;
    try{
      const response=await route.fetch();
      const answer=await response.json();
      observe(answer.record);
      await gate;
      await route.fulfill({response});
    }catch(error){
      // Selection can abort the original fetch before the old response is released.
      observe({error:String(error)});
    }
  });
  return {packet,complete:async()=>{release(); await page.unroute(pattern);}};
}
const setAzimuth=(page,angle)=>page.locator("#lambda").evaluate((input,angle)=>{
  input.value=String(angle);
  input.dispatchEvent(new Event("input",{bubbles:true}));
},angle);

(async()=>{
  await fs.mkdir(output,{recursive:true});
  const browser=await chromium.launch({headless:true,executablePath:process.env.PA_POINTING_CHROME});
  const ctx=await browser.newContext({viewport:{width:1440,height:900},acceptDownloads:true});
  const page=await ctx.newPage();
  const report={};
  try{
    await page.goto(home);
    await ready(page,"YES","YES");
    const before=await snapshot(page);
    const pending=await freezeNext(page,"circle");
    await setAzimuth(page,180);
    const prior=await pending.packet;
    assert.equal(prior.physical_id,before.physical);
    await page.locator("#f3Positive").click();
    await page.locator("#f3DPlus").click();
    await ready(page,"NO","NO");
    await page.waitForFunction(()=>window.uru02f3Lab.snapshot().circle?.physical_id===window.uru02f3Lab.snapshot().physical);
    const updated=await snapshot(page);
    assert.notEqual(updated.physical,before.physical);
    assert.equal(updated.circleParent,updated.physical);
    assert.equal(updated.arm,"false");
    await pending.complete();
    const circle=await snapshot(page);
    assert.deepEqual(circle,updated);
    report.circle={before,prior:prior.sha256,after:circle};

    await page.locator("#f3Both").click();
    await ready(page,"YES","YES");
    const admitted=await snapshot(page);
    const mapFlight=await freezeNext(page,"map");
    await page.locator("#f3Branch").selectOption("positive");
    const priorMap=await mapFlight.packet;
    assert.equal(priorMap.parent_id,admitted.physical);
    assert.equal(priorMap.branch,"positive");
    await page.locator("#f3Negative").click();
    await ready(page,"NO","YES");
    const restricted=await snapshot(page);
    assert.notEqual(restricted.physical,admitted.physical);
    await mapFlight.complete();
    const map=await snapshot(page);
    assert.notEqual(map.mapParent,admitted.physical);
    assert.equal(map.physical,restricted.physical);
    report.map={before:admitted,prior:priorMap.certificate.sha256,after:map};

    await page.locator("#f3Branch").selectOption("union");
    await page.locator("#f3Both").click();
    await ready(page,"YES","YES");
    const [file]=await Promise.all([page.waitForEvent("download"),page.locator("#f2ExportStudy").click()]);
    const authentic=path.join(output,"revision-control.study.json");
    await file.saveAs(authentic);
    const changed=JSON.parse(await fs.readFile(authentic,"utf8"));
    changed.evidence.evidence_hash="0".repeat(64);
    const active=await snapshot(page);
    const request=page.waitForResponse(response=>response.url().endsWith("/api/02f4/evidence"));
    await page.locator("#f2StudyInput").setInputFiles({
      name:"unauthenticated.json",mimeType:"application/json",buffer:Buffer.from(JSON.stringify(changed))
    });
    const response=await request;
    assert.equal(response.status(),400);
    await page.waitForFunction(()=>/differ|rejected|did not reopen|unchanged|not verify/i.test(
      document.querySelector("#f2StudyReadout").textContent));
    const after=await snapshot(page);
    for(const key of ["physical","effective","full","selected","arm"])
      assert.deepEqual(after[key],active[key],key);
    report.rejectedImport={before:active,after,response:await response.json()};
    console.log("PASS: late valid circle and map cannot overwrite newer physical queries. Altered study rejected.");
  }finally{
    await fs.writeFile(path.join(output,"revision-results.json"),JSON.stringify(report,null,2)+"\n");
    await browser.close();
  }
})().catch(error=>{console.error(error);process.exitCode=1;});
