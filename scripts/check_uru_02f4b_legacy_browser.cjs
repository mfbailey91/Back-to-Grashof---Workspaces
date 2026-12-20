"use strict";
const assert=require("node:assert/strict");
const fs=require("node:fs/promises");
const path=require("node:path");
const {spawn}=require("node:child_process");
const {pathToFileURL}=require("node:url");
const {chromium}=require("playwright");

const [python,lab,release,output]=process.argv.slice(2);
const search="?lab=v2&family=A&workspace=limited&experiment=02f4";
const download=name=>path.join(release,"evidence","extracted-downloads",name,"download.study.json");
const snapshot=page=>page.evaluate(()=>{
  const s=uru02f2Lab.snapshot();
  const f=uru02f3Lab.snapshot();
  return {physical:s.record.request_id, ray:s.heading, effective:f.full.calculation_id,
    pose:document.querySelector("#arm").dataset.f2Assembly};
});
const upload=(page,study)=>page.locator("#f2StudyInput").setInputFiles({
  name:"historical.study.json",mimeType:"application/json",buffer:Buffer.from(JSON.stringify(study))});
const message=page=>page.locator("#f2StudyReadout").textContent();

async function browserCases(browser,origin,genuine,damaged,offline){
  const context=await browser.newContext({offline});
  const page=await context.newPage();
  page.setDefaultTimeout(30000);
  const post=[];
  page.on("request",request=>{
    if(new URL(request.url()).pathname==="/api/02f4/evidence")post.push(request.postDataBuffer().length);
  });
  try{
    await page.goto(origin+search);
    await page.waitForFunction(()=>{
      const s=window.uru02f2Lab?.snapshot(), f=window.uru02f3Lab?.snapshot();
      return s?.headingState==="ready"&&f?.full?.physical_id===s.record.request_id;
    });
    const accepted=await snapshot(page);
    const results={};
    for(const [label,study] of Object.entries(damaged)){
      await upload(page,study);
      await page.waitForFunction(label=>{
        const message=document.querySelector("#f2StudyReadout").textContent;
        return !document.querySelector("#f2StudyInput").value&&
          (label==="adjacent_slice"?/different slice|did not reopen/.test(message):/Missing canonical point evidence/.test(message));
      },label);
      assert.deepEqual(await snapshot(page),accepted);
      results[label]=await message(page);
    }
    await upload(page,genuine);
    await page.waitForFunction(()=>/Study reopened with the same checked point receipt/.test(
      document.querySelector("#f2StudyReadout").textContent));
    assert.deepEqual(await snapshot(page),accepted);

    // Independently exercise the server reader even for malformed studies rejected by the UI.
    if(!offline){
      for(const invalid of Object.values(damaged)){
        const response=await page.request.post(new URL("/api/02f4/evidence",origin).href,
          {data:{numeric:"binary64",study:invalid}});
        assert.equal(response.status(),400,await response.text());
      }
    }
    return {accepted,results,genuine:await message(page),posts:post};
  }finally{await context.close();}
}

(async()=>{
  if(!output)throw new Error("usage: check_uru_02f4b_legacy_browser.cjs PYTHON LAB FROZEN_PARENT_RELEASE NEW_OUTPUT");
  await fs.mkdir(output);
  const genuine=JSON.parse(await fs.readFile(download("heading-01"),"utf8"));
  const grids=path.join(release,"grids");
  const grid=path.join(grids,genuine.atlas.grid);
  const registry=JSON.parse(await fs.readFile(path.join(grid,"index.json"),"utf8"));
  const index=9847;
  const shard=registry.shards.find(item=>item.start<=index&&index<item.start+item.count);
  const row=JSON.parse(await fs.readFile(path.join(grid,shard.path),"utf8")).rows[index-shard.start];
  Object.assign(genuine.atlas,{index,slice:13,proof_id:row.full.evidence_id});
  const damaged={
    blank:structuredClone(genuine),adjacent_slice:structuredClone(genuine),
    missing:structuredClone(genuine),wrong_type:structuredClone(genuine)};
  delete damaged.missing.evidence.point_json;
  damaged.blank.evidence.point_json=" ";
  damaged.wrong_type.evidence.point_json=[];
  damaged.adjacent_slice.atlas.slice=14;
  const log=await fs.open(path.join(output,"service.log"),"w");
  const child=spawn(python,["-B",path.join(__dirname,"serve_uru_02f4.py"),"--lab",lab,"--grids",grids,"--port","0"],
    {stdio:["ignore","pipe",log.fd],env:{...process.env,PYTHONDONTWRITEBYTECODE:"1",OPENBLAS_NUM_THREADS:"1"}});
  const done=new Promise(resolve=>child.once("close",resolve));
  const browser=await chromium.launch({headless:true,executablePath:process.env.PA_POINTING_CHROME});
  try{
    const origin=await new Promise((resolve,reject)=>{
      const deadline=setTimeout(()=>reject(new Error("Service did not start.")),10000);
      child.once("error",reject);
      child.stdout.on("data",data=>{
        const match=String(data).match(/http:\/\/127\.0\.0\.1:\d+/);
        if(match){clearTimeout(deadline);resolve(match[0]);}
      });
    });
    const file=pathToFileURL(path.join(lab,"index.html")).href;
    const [offline,live]=await Promise.all([
      browserCases(browser,file,genuine,damaged,true),browserCases(browser,origin+"/index.html",genuine,damaged,false)]);
    assert.equal(offline.posts.length,0);
    assert.equal(live.posts.length,2);
    const evidence={offline,live};
    await fs.writeFile(path.join(output,"legacy-browser.json"),JSON.stringify(evidence,null,2)+"\n");
    console.log(JSON.stringify(evidence,null,2));
  }finally{
    await browser.close();
    child.kill();
    await done;
    await log.close();
  }
})().catch(error=>{console.error(error);process.exitCode=1;});
