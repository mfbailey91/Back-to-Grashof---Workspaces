"use strict";
const assert=require("node:assert/strict");
const fs=require("node:fs/promises");
const path=require("node:path");
const {pathToFileURL}=require("node:url");
const {chromium}=require(process.env.PA_POINTING_PLAYWRIGHT||"playwright");
const R=require("./uru_request");

const lab=path.resolve(process.argv[2]||__dirname);
const output=process.argv[3]&&path.resolve(process.argv[3]);
const mount=name=>pathToFileURL(path.join(lab,name)).href;
const W=[1,1,.25], locked=[null,null,null,null,[0,0]], target=[.24999999999999997,0,0];
const query=(input={})=>R.create({geometry_id:"W",lengths:W,target:[1.7,0,0],
  direction:[.25/1.7,0,Math.sqrt(1-(.25/1.7)**2)],
  target_provenance:"authored-decimal",direction_provenance:"derived-test",
  limits:[null,null,null,null,[-45,45]],resolution:12,direction_count:126,...input});

async function download(page,locator){
  const [result]=await Promise.all([page.waitForEvent("download"),locator.click()]);
  return {name:result.suggestedFilename(),text:await fs.readFile(await result.path(),"utf8")};
}

async function main(){
  if(output)await fs.mkdir(output,{recursive:true});
  const browser=await chromium.launch({headless:true,executablePath:process.env.PA_POINTING_CHROME});
  const pageErrors=[],network=[],captures=[],checks={};
  try{
    const context=await browser.newContext({offline:true,acceptDownloads:true,viewport:{width:1440,height:980}});
    const page=await context.newPage();
    page.on("pageerror",error=>pageErrors.push(error.message));
    page.on("console",message=>{if(message.type()==="error")pageErrors.push(message.text());});
    page.on("request",request=>{if(/^https?:/i.test(request.url()))network.push(request.url());});
    async function capture(name){
      if(!output)return;
      const file=name+".png";
      await page.screenshot({path:path.join(output,file),fullPage:true});
      captures.push(file);
    }
    async function open(request){
      await page.goto(mount("uru.html")+R.toSearch(request));
      await page.waitForFunction(()=>Boolean(document.querySelector("#lstate")?.dataset.kind));
    }
    const q=query();
    await open(q);
    assert.equal(await page.locator("#lstate").getAttribute("data-kind"),"PARTIAL");
    assert.match(await page.locator("#caution").innerText(),/radial and transverse/);
    const {text:obj}=await download(page,page.locator("#download"));
    const meta=JSON.parse(obj.split("\n")[1].slice(2));
    assert.equal(meta.full_status,"PROVED_EMPTY");
    assert.equal(meta.effective_resolution,12);
    assert.equal(meta.requested_directions,126);
    assert.deepEqual(meta.limits_degrees,q.limits);
    assert.match(obj,/^g reachable_estimate$/m);
    assert.match(obj,/^f \d+ \d+ \d+$/m);
    const data=JSON.parse((await download(page,page.locator("#save"))).text);
    assert.equal(data.full_layer,"EXCLUDED");
    assert.equal(data.mesh_volumes.limited[1],0);
    assert.equal(data.section_samples.full,0);
    assert.match(data.request_digest,/^[0-9a-f]{8}$/);
    checks.w45={position:data.position_evidence.decision,classification:data.limited,
      full_layer:data.full_layer,mesh_faces:obj.split("\n").filter(line=>line.startsWith("f ")).length};
    await capture("uru-02d-w45-full-excluded");
    await page.locator("#low4").fill("-60");
    assert(await page.locator("#download").isDisabled());
    assert(await page.locator("#save").isDisabled());
    checks.stale_export_blocked=true;

    for(const source of ["authored-decimal","derived-section","unspecified"]){
      const request=query({target,direction:[0,0,1],limits:locked,target_provenance:source});
      await open(request);
      const expected=source==="authored-decimal"?"NONE":"UNKNOWN";
      assert.equal(await page.locator("#lstate").getAttribute("data-kind"),expected);
      const saved=JSON.parse((await download(page,page.locator("#save"))).text);
      assert.deepEqual(saved.request.target,target);
      assert.equal(saved.limited,expected);
      const href=await page.locator("#idealLink").getAttribute("href");
      await page.goto(new URL(href,mount("uru.html")).href);
      await page.waitForFunction(()=>Boolean(document.querySelector("#workspaceLimitedState")?.dataset.kind));
      assert.equal(await page.locator("#workspaceLimitedState").getAttribute("data-kind"),expected);
      assert.equal(await page.locator("#workspaceCompare .workspace-pane").count(),2);
      const back=R.fromSearch(await page.locator("#uruCompare").getAttribute("href"));
      assert.deepEqual(back.target,target);
      assert.equal(back.target_provenance,source);
      const gallery=await page.locator("#workspaceGallery").getAttribute("href");
      await page.goto(new URL(gallery,mount("index.html")).href);
      await page.waitForFunction(()=>document.querySelector("#route-status")?.textContent.includes("linked W control"));
      assert.match(await page.locator("#route-status").innerText(),new RegExp("pointing "+expected));
      checks[source]={decision:expected,exact_target:back.target};
      if(source==="derived-section")await capture("uru-02d-w-locked-provenance");
    }
    await page.goto(mount("uru.html")+R.toSearch(query({resolution:52}))+"&view=atlas");
    await page.waitForFunction(()=>!document.querySelector("#csv").disabled);
    assert.match(await page.locator("#atlasMethod").innerText(),/Requested 52 divisions. Preview uses 40/);
    const csv=(await download(page,page.locator("#csv"))).text.trimEnd().split(/\r?\n/);
    assert.equal(csv.length,12);
    const columns=csv[0].split(","),w=csv[1].split(",");
    const cell=name=>w[columns.indexOf(name)];
    assert.equal(cell("case"),"W");
    assert.equal(cell("requested_cells"),"52");
    assert.equal(cell("preview_cells"),"40");
    assert.equal(cell("full_status"),"PROVED_EMPTY");
    assert.equal(cell("limited_full_mesh_estimate"),"0");
    checks.atlas={rows:csv.length-1,requested_cells:52,preview_cells:40,w_status:"PROVED_EMPTY"};
    assert.deepEqual(pageErrors,[]);
    assert.deepEqual(network,[]);
    if(output)await fs.writeFile(path.join(output,"track-d-browser.json"),
      JSON.stringify({browser:browser.version(),checks,captures,console_errors:pageErrors,network},null,2)+"\n");
    console.log("PASS Work 02D offline point, section, mesh, Lab and Atlas evidence with exact provenance");
  }finally{
    await browser.close();
  }
}

main().catch(error=>{console.error(error);process.exitCode=1;});
