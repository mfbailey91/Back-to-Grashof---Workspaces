const fs=require("node:fs"), path=require("node:path"), {pathToFileURL}=require("node:url"), {chromium}=require("playwright"), assert=require("node:assert/strict");
const [root,out,mode]=process.argv.slice(2);
(async()=> {
 const results={};
 const browser=await chromium.launch({headless:true,executablePath:process.env.PA_POINTING_CHROME});
 try {
 const context=await browser.newContext({offline:true,acceptDownloads:true});
 const page=await context.newPage();
 const url=pathToFileURL(path.join(root,"index.html"));
 url.searchParams.set("state",JSON.stringify({profile:"P046",window:"detail",point:["9/25","1/25","-22/25"],stage:"finite",pane:"workspace"}));
 const proof=()=>page.locator("#inspection dt").filter({hasText:/^Proof$/}).locator("+ dd").innerText();
 await page.goto(url.href);
 await page.waitForFunction(()=>globalThis.uru5cSheet?.snapshot().inspection.selected_index===10043 &&
    globalThis.uru5cSheet.snapshot().inspection.physical_id);
 const row=await page.evaluate(()=>uru5cSheet.snapshot().inspection);
 const choose=async (pane)=> { await page.locator('[data-pane="'+pane+'"]').click(); await page.waitForFunction(p=>uru5cSheet.snapshot().state.pane===p && uru5cSheet.snapshot().inspection.physical_id,pane); };
 results.finalCold=await proof();
 await choose("evidence");
 results.finalEvidence=await proof();
 await choose("workspace");
 results.finalWarm=await proof();
 const stage=page.locator("#stage");
 await stage.selectOption("finite_disk");
 await page.waitForFunction(()=>uru5cSheet.snapshot().state.stage==="finite_disk" && uru5cSheet.snapshot().inspection.physical_id);
 results.diskWarm=await proof();
 const restored=await page.evaluate(()=>uru5cSheet.snapshot().liveLink);
 await page.goto(restored);
 await page.waitForFunction(()=>uru5cSheet.snapshot().inspection.selected_index===10043 && uru5cSheet.snapshot().inspection.physical_id);
 results.diskCold=await proof();
 const downloaded=page.waitForEvent("download");
 await page.locator("#exportJson").click();
 const exported=JSON.parse(fs.readFileSync(await (await downloaded).path(),"utf8"));
 results.exportedCitation=exported.citation??null;
 await choose("disk");
 results.geometricLabels=[await page.locator('label:has(#disk-plus)').innerText(), await page.locator('label:has(#disk-minus)').innerText()];
 results.expected={blocker:row.proof_refs.blocker.proof,disk:row.proof_refs.disk.proof};
 if(mode==="red"){
   assert.equal(results.finalCold,results.expected.disk);
   assert.equal(results.finalEvidence,results.expected.blocker);
   assert.equal(results.diskWarm,results.expected.blocker);
   assert.ok(results.geometricLabels.every(s=>s.includes("elbow")&&!s.includes("ε")));
 } else {
   for(const x of ["finalCold","finalEvidence","finalWarm"]) assert.equal(results[x],results.expected.blocker,x);
   for(const x of ["diskWarm","diskCold"]) assert.equal(results[x],results.expected.disk,x);
   assert.equal(results.exportedCitation.proof,results.expected.disk);
   assert.equal(results.exportedCitation.stage,"finite_disk");
   assert.ok(results.geometricLabels.every(s=>s.includes("ε")));
   await page.goBack();
   await page.waitForFunction(()=>uru5cSheet.snapshot().state.pane==="workspace" &&
      uru5cSheet.snapshot().state.stage==="finite_disk" && uru5cSheet.snapshot().inspection.physical_id);
   results.historyBack=await proof();
   assert.equal(results.historyBack,results.expected.disk,"history restored the selected stage and proof");
   const forged={...exported,citation:{...exported.citation,proof:results.expected.blocker}};
   await page.locator("#importJson").setInputFiles({name:"forged-citation.json",mimeType:"application/json",
      buffer:Buffer.from(JSON.stringify(forged))});
   await page.waitForFunction(()=>document.getElementById("notice").textContent.includes("citation differs"));
   results.forgedExportRejected=true;
 }
 fs.writeFileSync(out,JSON.stringify(results,null,2)+"\n");
 console.log(mode, JSON.stringify(results));
 } finally {await browser.close();}
})().catch(error=>{console.error(error);process.exitCode=1;});
