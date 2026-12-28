"use strict";
const fs=require("node:fs");
const path=require("node:path");
const assert=require("node:assert/strict");
const {pathToFileURL}=require("node:url");
const {chromium}=require("playwright");
const [folder, projection, inspectionPath, destination]=process.argv.slice(2);
function query(registration,index){
  const split=registration.lastIndexOf("-");
  const [profile,window]=[registration.slice(0,split),registration.slice(split+1)];
  return pathToFileURL(path.join(folder,"index.html")).href+"?"+new URLSearchParams({profile,window,index,plane:"XZ"});
}
(async()=>{
  const browser=await chromium.launch({headless:true,executablePath:process.env.PA_POINTING_CHROME});
  fs.mkdirSync(destination,{recursive:true});
  try {
    const page=await browser.newPage({offline:true,viewport:{width:1410,height:940}});
    const errors=[];
    page.on("pageerror",e=>errors.push(String(e)));
    const reports=[];
    async function open(name,i){
      await page.goto(query(name,i));
      await page.waitForFunction(n=>window.uru5cSheet?.snapshot()?.grid===n&&window.uru5cSheet.snapshot().inspection.physical_id,name);
      return page.evaluate(()=>uru5cSheet.snapshot());
    }
    async function click(tab){await page.locator('[data-pane="'+tab+'"]').click();}
    async function take(name){await page.screenshot({path:path.join(destination,name+".png"),fullPage:true});}
    const first=JSON.parse(fs.readFileSync(inspectionPath)).rows.find(row=>row.source?.includes("outside all-direction reference"));
    const [outsideIndex,oi]=first.destinations[0];
    const outside=await open(outsideIndex,oi);
    assert.equal(outside.inspection.fields.free,"N");
    assert.equal(outside.inspection.fields.position_effective,"Y");
    assert.equal(outside.inspection.fields.finite,"N");
    assert.equal((await page.locator("#pose").isVisible()),true);
    await page.locator("#layer-loss").check();
    await take("reach-outside-reference");
    reports.push({kind:"verified reach outside Q1/Q3 reference",inspection:outside.inspection});
    let unresolved;
    for (const f of fs.readdirSync(path.join(projection,"data"))) {
      const row=JSON.parse(fs.readFileSync(path.join(projection,"data",f)));
      const index=row.fields.position_effective.indexOf("O");
      if(index!==-1){unresolved=[row.id,index];break;}
    }
    assert(unresolved);
    const opened=await open(...unresolved);
    assert.equal(opened.inspection.fields.position_effective,"O");
    assert.match(await page.locator("#inspection").innerText(),/Reach\s+OPEN/);
    const unknown=await page.selectOption("#profile","P060");
    assert.equal(unknown[0],"P060");
    await page.waitForFunction(()=>uru5cSheet.snapshot().inspection.physical_id);
    const uncomputed=await page.evaluate(()=>uru5cSheet.snapshot());
    assert.equal(uncomputed.inspection.fields.position_effective,"U");
    assert.match(await page.locator("#inspection").innerText(),/Reach\s+UNCOMPUTED/);
    reports.push({kind:"OPEN and UNCOMPUTED visibly distinct",registered:opened.inspection,pointOnly:uncomputed.inspection});
    const p046=JSON.parse(fs.readFileSync(path.join(projection,"data/P046-detail.json")));
    const featured=new Set(JSON.parse(fs.readFileSync(inspectionPath)).rows.flatMap(
      r=>r.destinations?.filter(d=>d[0]==="P046-detail").map(d=>d[1])??[]));
    const upgrade=[...p046.fields.finite].findIndex((grade,i)=>
      p046.fields.finite_5b[i]==="O"&&grade==="Y"&&!featured.has(i));
    assert(upgrade>=0);
    const full=await open("P046-detail",upgrade);
    const response=page.waitForResponse(r=>r.url().includes("/proofs/"));
    await click("disk");
    await response;
    await page.waitForFunction(()=>document.querySelector("#disk-evidence").textContent.includes("COVERED"));
    await take("autonomously-loaded-new-positive-disk");
    reports.push({kind:"nonfeatured positive lazy proof",inspection:full.inspection,
      disk:await page.locator("#disk-evidence").innerText()});
    const refused=await open("P046-detail",6749);
    await click("disk");
    await page.waitForFunction(()=>document.querySelector("#selected-ray option")!==null);
    await page.getByText("All checked inverse exclusions",{exact:true}).click();
    assert.match(await page.locator("#directions").innerText(),/bearing_sign/);
    const select=page.locator("#selected-ray");
    const yes=await select.locator("option").evaluateAll(items=>items.find(i=>i.textContent.includes("YES")&&i.textContent.includes("[1,0,0]"))?.value);
    assert(yes);
    await select.selectOption(yes);
    assert.match(await page.locator("#directions").innerText(),/Q1.*Q2/s);
    await page.getByText("Verified pose and joint-limit readback",{exact:true}).click();
    await take("legal-pose-under-same-blocked-tip");
    reports.push({kind:"legal +X and blocked automatic ray remain separate",blocker:refused.inspection,
      selected:await page.locator("#selected-ray option:checked").innerText()});
    assert.deepEqual(errors,[]);
    fs.writeFileSync(path.join(destination,"supplemental.json"),JSON.stringify({gate:"PASS",reports,errors},null,2)+"\n");
  } finally {await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1;});
