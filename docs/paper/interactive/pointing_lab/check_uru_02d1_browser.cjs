"use strict";
const assert=require("node:assert/strict");
const fs=require("node:fs/promises");
const path=require("node:path");
const {pathToFileURL}=require("node:url");
const {chromium}=require(process.env.PA_POINTING_PLAYWRIGHT||"playwright");
const R=require("./uru_request");
const lab=path.resolve(process.argv[2]||__dirname),output=process.argv[3]&&path.resolve(process.argv[3]);
const mount=name=>pathToFileURL(path.join(lab,name)).href;
const w={geometry_id:"W",lengths:[1,1,.25],target:[1.74,0,0],direction:[0,0,1],
  limits:[null,null,null,null,[-59,59]],target_provenance:"authored-decimal",
  direction_provenance:"authored-cardinal",resolution:12,direction_count:54,coverage_mode:"heading-only"};

async function expect(page,id,text){
  try {
    await page.waitForFunction(({id,text})=>document.getElementById(id)?.textContent===text,{id,text},
      {timeout:8000});
  }catch(error){
    throw new Error(id+" expected "+text+", received "+await page.locator("#"+id).textContent(),{cause:error});
  }
}
async function download(page,id){
  const [file]=await Promise.all([page.waitForEvent("download"),page.locator("#"+id).click()]);
  return JSON.parse(await fs.readFile(await file.path(),"utf8"));
}
async function main(){
  if(output)await fs.mkdir(output,{recursive:true});
  const browser=await chromium.launch({headless:true,executablePath:process.env.PA_POINTING_CHROME});
  const errors=[],network=[],checks={},captures=[];
  try{
    const context=await browser.newContext({offline:true,acceptDownloads:true,viewport:{width:1340,height:1010}});
    const page=await context.newPage();
    page.on("pageerror",error=>errors.push(error.message));
    page.on("console",message=>{if(message.type()==="error")errors.push(message.text());});
    page.on("request",request=>{if(/^https?:/i.test(request.url()))network.push(request.url());});
    async function open(query) {
      await page.goto(mount("uru.html")+R.toSearch(query));
      await page.waitForFunction(()=>Boolean(document.querySelector("#headingEvidence")?.textContent));
    }
    async function capture(name){
      if(!output)return;
      const file=name+".png";
      await page.screenshot({path:path.join(output,file),fullPage:true});
      captures.push(file);
    }
    await open(w);
    await page.locator("#nextOpen").click();
    const selected=R.fromSearch(await page.locator("#idealLink").getAttribute("href"));
    assert.equal(selected.target_provenance,"derived-section");
    assert.equal(selected.target_construction.kind,"section-grid");
    assert.deepEqual(R.fromSearch(R.toSearch(selected)).target,selected.target);
    checks.section_grid="selected unresolved point retained its exact grid construction";
    await open(w);
    await expect(page,"reachEvidence","Reachable");
    await expect(page,"headingEvidence","Heading feasible");
    await expect(page,"fullEvidence","Full pointing undecided");
    await expect(page,"sampleEvidence","Untested");
    assert.match(await page.locator("#sectionText").innerText(),/Heading untested/);
    assert.match(await page.locator("#sectionCounts").innerText(),/[1-9][\d,]* full pointing undecided/);
    await page.locator("#checkSamples").evaluate(button=>{
      button.click();
      document.getElementById("cancelEvidence").click();
    });
    await expect(page,"sampleEvidence","Untested");
    checks.cancelled="queued sample test left point evidence unchanged";
    await page.locator("#checkSamples").click();
    await expect(page,"sampleEvidence","54 of 54 sampled directions passed · PASS");
    await expect(page,"fullEvidence","Full pointing undecided");
    checks.initial={position:"YES",heading:"YES",coverage:"UNKNOWN",sample_count:54};
    await page.locator("#showMissing").click();
    await expect(page,"headingEvidence","Heading forbidden");
    await expect(page,"fullEvidence","Partial pointing");
    const missing=await download(page,"save");
    const vector=missing.missing_heading_evidence.direction;
    assert(Math.abs(vector[0]-.25/1.74)<1e-13&&vector[1]===0&&vector[2]>.98);
    assert.equal(missing.missing_heading_evidence.check.branches.length,8);
    assert(missing.missing_heading_evidence.check.minimum_violation_deg>.4);
    assert.equal(missing.finite_sample.status,"PASS");
    await page.locator("#replayLegal").click();
    assert.match(await page.locator("#evidenceTask").innerText(),/Replaying the checked pose/);
    await capture("02d1-w-59-counterexample");

    for(const [index,value] of ["0","0","1"].entries())await page.locator("#direction input").nth(index).fill(value);
    await page.getByRole("button",{name:"Test request",exact:true}).click();
    await expect(page,"headingEvidence","Heading feasible");
    await expect(page,"fullEvidence","Partial pointing");
    const retained=await download(page,"save");
    assert.deepEqual(retained.request.direction,[0,0,1]);
    assert.deepEqual(retained.request.missing_heading.direction,vector);
    checks.retained={position:"YES",heading:"YES",coverage:"PARTIAL",branches:8,
      minimum_violation_deg:missing.missing_heading_evidence.check.minimum_violation_deg};
    const labHref=await page.locator("#idealLink").getAttribute("href");
    await page.goto(new URL(labHref,mount("uru.html")).href);
    await expect(page,"workspaceReachEvidence","Reachable");
    await expect(page,"workspaceHeadingEvidence","Heading feasible");
    await expect(page,"workspaceFullEvidence","Partial pointing");
    const gallery=await page.locator("#workspaceGallery").getAttribute("href");
    await page.goto(new URL(gallery,mount("index.html")).href);
    await expect(page,"atlasReachEvidence","Reachable");
    await expect(page,"atlasHeadingEvidence","Heading feasible");
    await expect(page,"atlasFullEvidence","Partial pointing");
    const fromAtlas=R.fromSearch(await page.locator("#open-limits").getAttribute("href"));
    assert.deepEqual(fromAtlas.target,w.target);
    assert.deepEqual(fromAtlas.missing_heading.direction,vector);
    checks.roundtrip="editor → articulated Lab → Atlas → editor request";

    await open({...w,coverage_mode:null,limits:[null,null,null,null,[-1,90]]});
    await expect(page,"fullEvidence","Full pointing");
    await page.locator("#low4").fill("-2");
    assert(await page.locator("#save").isDisabled());
    assert(await page.locator("#download").isDisabled());
    checks.edits="old actions disabled until rebuild";
    const locked={...w,coverage_mode:null,limits:[null,null,null,null,[0,0]]};
    for(const provenance of ["derived-section","authored-decimal"]){
      await open({...locked,target:[.24999999999999997,0,0],target_provenance:provenance});
      await expect(page,"reachEvidence",provenance==="derived-section"?"Reach unresolved":"Unreachable");
    }
    const exact={kind:"rational-xyz",numerators:[1,0,0],denominator:4};
    await open({...locked,target:[.25,0,0],target_provenance:"constructed-exact",target_construction:exact});
    await expect(page,"reachEvidence","Reachable");
    const saved=await download(page,"save");
    assert.deepEqual(saved.request.target_construction,exact);
    const exactLink=await page.locator("#idealLink").getAttribute("href");
    await page.goto(new URL(exactLink,mount("uru.html")).href);
    await expect(page,"workspaceReachEvidence","Reachable");
    const back=R.fromSearch(await page.locator("#uruCompare").getAttribute("href"));
    assert.deepEqual(back.target_construction,exact);
    checks.provenance={computed_one_ulp:"UNKNOWN",authored_one_ulp:"NO",documented_quarter:"YES"};
    assert.deepEqual(errors,[]);
    assert.deepEqual(network,[]);
    if(output)await fs.writeFile(path.join(output,"02d1-pointing-browser.json"),
      JSON.stringify({browser:browser.version(),checks,errors,network,captures},null,2)+"\n");
    console.log("PASS 02D.1 offline sample, missing heading, retained exclusion, proof, and exact provenance round trips");
  }finally{await browser.close();}
}
main().catch(error=>{console.error(error);process.exitCode=1;});
