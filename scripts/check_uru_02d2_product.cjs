"use strict";
const assert=require("node:assert/strict");
const fs=require("node:fs/promises");
const path=require("node:path");
const {createHash}=require("node:crypto");
const {pathToFileURL}=require("node:url");
const {chromium}=require(process.env.PA_POINTING_PLAYWRIGHT||"playwright");
const [rootArg,outArg]=process.argv.slice(2);
const root=path.resolve(rootArg),out=path.resolve(outArg);
const url=name=>pathToFileURL(path.join(root,name)).href;
const R=require(path.join(root,"lab/uru_request.js"));
const digest=bytes=>createHash("sha256").update(bytes).digest("hex");
async function download(page,id){
  const [item]=await Promise.all([page.waitForEvent("download"),page.locator("#"+id).click()]);
  return {bytes:await fs.readFile(await item.path()),filename:item.suggestedFilename()};
}
async function ready(page,id,regexp){
  try{
    await page.waitForFunction(({id,pattern})=>new RegExp(pattern).test(document.getElementById(id)?.textContent||""),
      {id,pattern:regexp.source},{timeout:15000});
  }catch(error){throw new Error(`${id} received ${await page.locator("#"+id).textContent()}`,{cause:error});}
}
async function main(){
  await fs.mkdir(out,{recursive:true});
  const browser=await chromium.launch({headless:true,executablePath:process.env.PA_POINTING_CHROME});
  const receipt={browser:browser.version(),offline:true,errors:[],network:[],checks:{},screenshots:[]};
  let page;
  try{
    const context=await browser.newContext({offline:true,acceptDownloads:true,viewport:{width:1410,height:1050}});
    async function fresh(entry){
      if(page)await page.close();
      page=await context.newPage();
      page.on("pageerror",error=>receipt.errors.push(error.message));
      page.on("console",event=>{if(event.type()==="error")receipt.errors.push(event.text());});
      page.on("request",request=>{if(/^https?:/i.test(request.url()))receipt.network.push(request.url());});
      await page.goto(entry);
    }
    async function capture(name){
      const file=name+".png";
      await page.screenshot({path:path.join(out,file),fullPage:true});
      receipt.screenshots.push(file);
    }
    async function review(cut){
      await fresh(url("index.html"));
      await page.selectOption("#cut",cut);
      await ready(page,"cut-title",/\S/);
    }
    const reference=()=>page.locator("#cut-table tbody tr td:nth-child(3)").allTextContents();
    const evidence=async()=>JSON.parse((await download(page,"evidence-export")).bytes.toString());
    await fresh(url("index.html"));
    assert.match(await page.title(),/02D\.2/);
    await ready(page,"method-status",/^B2/);
    assert.equal(await page.locator("#cut").inputValue(),"09-gap");
    assert.deepEqual(await reference(),["YES","NO","YES"]);
    const gap=await evidence();
    assert.deepEqual(gap.probes.map(p=>p.request.target.slice(0,2)),Array(3).fill(gap.probes[0].request.target.slice(0,2)));
    assert(gap.probes[0].request.target[2]<gap.probes[1].request.target[2]);
    assert(gap.probes[1].request.target[2]<gap.probes[2].request.target[2]);
    const canvases=["reference-section","trial-section"];
    const dimensions=await Promise.all(canvases.map(id=>page.locator("#"+id).boundingBox()));
    assert.equal(dimensions[0].width,dimensions[1].width);
    assert.equal(dimensions[0].height,dimensions[1].height);
    for(const layer of ["ideal","limited","loss","open","full"]){
      const before=await page.locator("#reference-section").evaluate(c=>c.toDataURL());
      await page.locator("#"+layer+"-layer").click();
      const after=await page.locator("#reference-section").evaluate(c=>c.toDataURL());
      if(["ideal","limited","loss"].includes(layer))assert.notEqual(before,after,layer);
      await page.locator("#"+layer+"-layer").click();
    }
    await capture("02d2-arm09-vertical-cut");
    for(const index of [0,2]){
      await page.locator("#cut-table tbody button").nth(index).click();
      assert.match(await page.locator("#pose-reason").innerText(),/Requested-heading pose/);
      assert(gap.probes[index].selected_pose.independent_error<1e-11);
      assert(gap.probes[index].selected_pose.margins_deg.every(v=>v>=0));
      const href=await page.locator("#lab-link").getAttribute("href");
      assert.deepEqual(R.fromSearch(href).target,gap.probes[index].request.target);
      await page.locator("#lab-link").click();
      await ready(page,"workspaceHeadingEvidence",/^Heading feasible$/);
      await ready(page,"workspaceReachEvidence",/^Reachable$/);
      assert.equal(await page.locator("#workspaceCompare .workspace-pane").count(),2);
      const phys=R.fromSearch(await page.locator("#uruCompare").getAttribute("href"));
      assert.deepEqual(phys.target,gap.probes[index].request.target);
      if(index===0){
        await capture("02d2-arm09-articulated-endpoint");
        await page.locator("#rho").focus();
        await page.keyboard.press("ArrowRight");
        await ready(page,"review02d2Context",/live request has changed/);
        assert(!new URL(await page.locator("#uruCompare").getAttribute("href"),page.url()).searchParams.has("review02d2"));
      } else {
        const atlas=await page.locator("#workspaceGallery").getAttribute("href");
        await page.goto(new URL(atlas,page.url()).href);
        await ready(page,"atlasReachEvidence",/^Reachable$/);
        assert.deepEqual(R.fromSearch(await page.locator("#open-lab").getAttribute("href")).target,gap.probes[index].request.target);
      }
      await page.locator("#review02d2Return").click();
      await ready(page,"method-status",/^B2/);
      assert.equal(await page.locator("#cut-table tbody button").nth(index).getAttribute("aria-pressed"),"true");
    }
    await page.locator("#cut-table tbody button").nth(1).click();
    assert.equal(await page.locator("#pose-reason").textContent(),"No verified pose for this request.");
    const checks=receipt.checks;
    checks.arm09_reference=["YES","NO","YES"];
    const methods=await page.locator("#method option").evaluateAll(items=>items.map(item=>item.value).filter(name=>name!=="Physical"));
    for(const method of methods){
      await fresh(url("index.html")+`#09-gap:${method}:52:0:4T:1`);
      const selected=await evidence();
      if(selected.method?.asset)await ready(page,"replay-status",/Selected .* OBJ SHA-256/);
      const csv=(await download(page,"section-export")).bytes.toString().trimEnd().split("\n");
      assert.equal(csv.length,4);
      const actualMethod=method==="B2-cut"?"B2":method;
      assert(csv.slice(1).every(line=>line.startsWith(actualMethod+",09,")));
      if(await page.locator("#obj-export").isDisabled()){
        assert(await page.locator("#sidecar-export").isDisabled());
        assert.match(await page.locator("#replay-status").innerText(),/unavailable|no OBJ/i);
        checks[method]={status:"UNAVAILABLE",reason:await page.locator("#method-status").innerText()};
        continue;
      }
      const artifact=await download(page,"obj-export");
      const sidecar=JSON.parse((await download(page,"sidecar-export")).bytes.toString());
      assert.equal(sidecar.sha256,digest(artifact.bytes));
      assert.equal(sidecar.method,actualMethod);
      assert.equal(sidecar.arm,"09");
      assert.deepEqual(sidecar.limits,selected.probes[0].request.limits);
      const source=selected.method.source_sidecar;
      const objectPath=source.startsWith("reference-meshes/")?source.replace(/\.json$/,".obj"):
        path.join(path.dirname(source),"surface.obj");
      assert.deepEqual(artifact.bytes,await fs.readFile(path.join(root,objectPath)));
      const input=page.locator("#reopen-obj");
      await input.setInputFiles({name:artifact.filename,mimeType:"text/plain",buffer:artifact.bytes});
      await ready(page,"replay-status",/Reopened exact OBJ/);
      const replay=await page.locator("#replay-status").innerText();
      if(method==="B2-cut"){
        assert.equal(sidecar.local_cut_only,true);
        assert.match(await page.locator("#method-status").innerText(),/Clipped local cut window/);
        await capture("02d2-arm09-b2-window-replay");
      }
      assert.equal(await page.locator("#replay-status").getAttribute("data-replay"),"MATCH");
      if(method==="A-refined"&&selected.method.status==="REFERENCE")assert.match(replay,/ · (IN|OUT|AMBIGUOUS) \/ IN \/ (IN|OUT|AMBIGUOUS) ·/);
      await fs.writeFile(path.join(out,artifact.filename),artifact.bytes);
      await input.setInputFiles({name:artifact.filename,mimeType:"text/plain",buffer:Buffer.concat([artifact.bytes,Buffer.from("\n# modified\n")])});
      await ready(page,"replay-status",/OBJ rejected/);
      assert.equal(await page.locator("#replay-status").getAttribute("data-replay"),"REJECTED");
      checks[method]={status:selected.method.status,digest:sidecar.sha256,replay};
    }
    await page.selectOption("#resolution","76");
    if(!(await evidence()).method?.asset)assert(await page.locator("#obj-export").isDisabled());
    await review("10-pocket");
    assert.deepEqual(await reference(),["YES"]);
    await capture("02d2-arm10-pocket");
    await review("W-reentry");
    assert.deepEqual(await reference(),["NO","YES","NO","YES","NO"]);
    assert.equal((await evidence()).reference_brackets.length,4);
    await capture("02d2-w-reentry");
    checks.arm10_reference="YES";checks.w_reentry_reference=["NO","YES","NO","YES","NO"];
    for(const cut of ["10-pocket","W-reentry"]){
      if(!methods.includes("B2-cut"))break;
      await fresh(url("index.html")+`#${cut}:B2-cut:52:0:4T:0`);
      const selected=await evidence();
      if(!selected.method?.asset)continue;
      await ready(page,"replay-status",/Selected B2 OBJ SHA-256/);
      const artifact=await download(page,"obj-export");
      const sidecar=JSON.parse((await download(page,"sidecar-export")).bytes.toString());
      assert.equal(sidecar.sha256,digest(artifact.bytes));
      assert.equal(sidecar.local_cut_only,true);
      assert.deepEqual(artifact.bytes,await fs.readFile(path.join(root,path.dirname(selected.method.source_sidecar),"surface.obj")));
      await page.locator("#reopen-obj").setInputFiles({name:artifact.filename,mimeType:"text/plain",buffer:artifact.bytes});
      await ready(page,"replay-status",/Reopened exact OBJ/);
      const replay=await page.locator("#replay-status").innerText();
      assert.equal(await page.locator("#replay-status").getAttribute("data-replay"),"MATCH");
      checks[`${cut}-B2-cut`]={digest:sidecar.sha256,replay};
      await fs.writeFile(path.join(out,artifact.filename),artifact.bytes);
      await capture(`02d2-${cut}-B2-window-replay`);
    }
    await review("W-59");
    const w59=await evidence();
    assert.deepEqual(w59.probes.map(probe=>probe.decision.classification),["UNKNOWN","PARTIAL"]);
    await page.locator("#editor-link").click();
    await ready(page,"fullEvidence",/^Full pointing undecided$/);
    await page.locator("#showMissing").click();
    await ready(page,"fullEvidence",/^Partial pointing$/);
    const excluded=JSON.parse((await download(page,"save")).bytes.toString());
    assert.equal(excluded.missing_heading_evidence.check.branches.length,8);
    const rewritten=await page.locator("#idealLink").getAttribute("href");
    const reopened=R.fromSearch(rewritten);
    assert.deepEqual(reopened.missing_heading.direction,excluded.request.missing_heading.direction);
    await page.goto(url("lab/uru.html")+R.toSearch(reopened));
    const same=JSON.parse((await download(page,"save")).bytes.toString());
    assert.equal(same.request_digest,excluded.request_digest);
    await page.locator("#low4").fill("-58");
    assert(await page.locator("#save").isDisabled());
    assert(await page.locator("#download").isDisabled());
    checks.w59={separate_full:["UNKNOWN","PARTIAL"],digest:same.request_digest,stale_exports_disabled:true};
    for(const cut of ["W60","W-widened","W-asymmetric","W-half","W-lifted-half","W-canonical"]){
      await review(cut);
      assert.equal((await evidence()).probes[0].decision.classification,"FULL");
    }
    checks.asymmetric="FULL reference at selected point, with original lifted intervals";
    await review("W-contact");
    assert.deepEqual(await reference(),["YES","NO","UNKNOWN"]);
    checks.contact=await reference();
    for(const [cut,disposition] of [["W60","BOUNDED"],["W-thin","WITHHELD"]]){
      await review(cut);
      const base=(await evidence()).probes[0].request;
      for(const resolution of [52,76]){
        await page.goto(url("lab/uru.html")+R.toSearch({...base,resolution}));
        const data=JSON.parse((await download(page,"save")).bytes.toString());
        const status=data.full_export?.status;
        if(disposition==="WITHHELD")assert.equal(status,"WITHHELD");
        else assert(status&&status!=="WITHHELD",`W ±60° n=${resolution} ${status}`);
        await page.locator('#layers button[data-mode="full_pointing"]').click();
        if(disposition==="WITHHELD")assert(await page.locator("#download").isDisabled());
        else assert.match((await download(page,"download")).bytes.toString(),/^f /m);
        await page.locator('#layers button[data-mode="combined"]').click();
        const combined=(await download(page,"download")).bytes.toString();
        if(disposition==="WITHHELD")assert.match(combined,/withheld/i);
        if(data.obj_artifact?.sha256)assert.equal(data.obj_artifact.sha256,digest(combined));
        const filename=`${cut}-${resolution}.obj`;
        await fs.writeFile(path.join(out,filename),combined);
        checks[`${cut}-${resolution}`]={status,sha256:digest(combined),detail:data.full_export};
      }
    }
    assert.deepEqual(receipt.errors,[]);
    assert.deepEqual(receipt.network,[]);
    receipt.status="PASS_TESTED_PREVIEW";
    console.log("PASS offline 02D.2 Atlas/Lab cuts, selected-byte replay, analytical inspections and export state");
  }catch(error){
    receipt.status="HELD";receipt.failure=String(error.stack||error);
    if(page)await page.screenshot({path:path.join(out,"browser-failure.png"),fullPage:true}).catch(()=>{});
    throw error;
  }finally{
    await fs.writeFile(path.join(out,"02d2-browser.json"),JSON.stringify(receipt,null,2)+"\n");
    await browser.close();
  }
}
main().catch(error=>{console.error(error);process.exitCode=1;});
