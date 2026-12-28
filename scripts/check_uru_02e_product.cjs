"use strict";
const assert=require("node:assert/strict");
const fs=require("node:fs");
const path=require("node:path");
const crypto=require("node:crypto");
const {pathToFileURL,fileURLToPath}=require("node:url");
const {chromium}=require(process.env.PA_POINTING_PLAYWRIGHT||"playwright");

const hypot=(a,b)=>Math.hypot(...a.map((v,i)=>v-b[i]));
function independent(l,q){
  const rz=([x,y,z],t)=>[x*Math.cos(t)-y*Math.sin(t),x*Math.sin(t)+y*Math.cos(t),z];
  const ry=([x,y,z],t)=>[x*Math.cos(t)+z*Math.sin(t),y,-x*Math.sin(t)+z*Math.cos(t)];
  const add=(a,b)=>a.map((x,i)=>x+b[i]);
  const E=rz(ry([l[0],0,0],q[1]),q[0]);
  const W=add(E,rz(ry([l[1],0,0],q[1]+q[2]),q[0]));
  const d=rz(ry(rz(ry([1,0,0],q[4]),q[3]),q[1]+q[2]),q[0]);
  return {E,W,d,P:add(W,d.map(x=>x*l[2]))};
}

async function main(){
  const root=path.resolve(process.argv[2]), output=path.resolve(process.argv[3]);
  fs.mkdirSync(output,{recursive:false});
  const browser=await chromium.launch({headless:true,executablePath:process.env.PA_POINTING_CHROME||undefined,
      args:["--disable-background-networking","--no-first-run"]});
  const context=await browser.newContext({offline:true,acceptDownloads:true,viewport:{width:1510,height:1210}});
  const page=await context.newPage(), errors=[], network=[], inputs=new Set(), actions={}, images=[];
  page.on("pageerror",e=>errors.push(e.message));
  page.on("request",req=>{
    const u=new URL(req.url());
    if(["http:","https:"].includes(u.protocol))network.push(req.url());
    if(u.protocol==="file:")inputs.add(fileURLToPath(u));
  });
  const snapshot=async()=>page.evaluate(()=>({
    request:window.uru02eInspection.request(), drawn:window.uru02eInspection.drawn(),
    state:document.getElementById("robot").dataset.limited,
    source:window.uru02eInspection.drawn()&&PointingMath.sourceFrames(
      ...window.uru02e.lengths,window.uru02eInspection.drawn().angles),
    note:document.getElementById("notice").innerText,
  }));
  const click=async id=>page.locator("#"+id).click();
  const selectCase=id=>page.locator('[data-case="arm09-'+id+'"]').click();
  const capture=async name=>{const file=name+".png";await page.screenshot({path:path.join(output,file),fullPage:true});images.push(file);};
  function pose(row){
    const w=row.request.selected;
    assert(w&&row.drawn&&row.state==="true");
    assert.deepEqual(row.drawn.angles,w.source);
    const l=row.request.request.lengths, p=row.request.request.target;
    const truth=independent(l,w.source);
    for(const [actual,expected] of [[p,truth.P],[row.drawn.endpoint,truth.P],
        [row.drawn.elbow,truth.E],[row.drawn.wrist,truth.W],[row.source.P,truth.P],[w.heading,truth.d]]){
      assert(hypot(actual,expected)/l.reduce((a,b)=>a+b,0)<=1e-10);
    }
    const limits=row.request.request.limits;
    w.physical.forEach((t,i)=>assert(t>=limits[i][0]*Math.PI/180-1e-14&&t<=limits[i][1]*Math.PI/180+1e-14));
    return {q:w.source,tip:truth.P,heading:truth.d,branch:w.branch,wrist:w.wrist};
  }
  try{
    await page.goto(pathToFileURL(path.join(root,"index.html")).href);
    await page.getByRole("link",{name:"Open the articulated Pointing Lab"}).click();
    await page.waitForURL(/\/uru_02e\/index\.html/);
    await page.waitForFunction(()=>!!window.uru02eInspection);
    let lower=await snapshot();
    assert.equal(lower.request.decision,"YES");
    actions.lower=pose(lower);await capture("01-arm09-lower");
    await selectCase("gap");
    const gap=await snapshot();
    assert.equal(gap.request.decision,"NO");assert.equal(gap.drawn,null);
    assert.equal(gap.request.selected,null);assert.equal(gap.state,"false");
    assert.equal(await page.locator("#yaw").inputValue(),"");assert.equal(await page.locator("#pitch").inputValue(),"");
    actions.gap={position:gap.request.decision,ghost:true,cell:gap.request.cell?.s};await capture("02-arm09-gap");
    await selectCase("upper");
    let upper=await snapshot();
    assert.equal(upper.request.decision,"YES");actions.upper=pose(upper);assert.equal(upper.request.selected.wrist,-1);
    await page.locator("#pitch-view").selectOption("low");await capture("03-arm09-upper");
    const alternate=await page.locator("#branch option").count();
    assert(alternate>=2);
    await page.locator("#branch").selectOption("1");pose(await snapshot());
    actions.switch_assembly=true;
    await page.locator("#branch").selectOption("0");upper=await snapshot();
    await page.locator("#yaw").fill("190");await page.locator("#pitch").fill("175");
    await page.locator("#pair-form button").click();
    assert.deepEqual((await snapshot()).drawn,upper.drawn);
    actions.rejected_pair_retained=true;
    await page.locator("#heading").fill(upper.request.selected.heading.join(","));
    await page.locator("#heading-form button").click();
    await page.waitForFunction(()=>window.uru02eInspection.request().requested_heading!=="Checking");
    assert.equal((await snapshot()).request.requested_heading,"YES");
    assert.deepEqual((await snapshot()).drawn,upper.drawn);
    actions.requested_heading=true;
    const download=page.waitForEvent("download");await click("download");
    const artifact=await download, file=path.join(output,"selected-upper.json");
    await artifact.saveAs(file);
    assert.deepEqual(JSON.parse(fs.readFileSync(file)).selected.source,upper.drawn.angles);
    await selectCase("lower");pose(await snapshot());
    await page.locator("#reopen").setInputFiles(file);
    await page.waitForFunction(()=>document.getElementById("notice").innerText.startsWith("Reopened"));
    assert.deepEqual((await snapshot()).drawn,upper.drawn);
    actions.download_reopen=true;
    const stale=JSON.parse(fs.readFileSync(file));stale.section="mismatched-section";
    await page.locator("#reopen").setInputFiles({name:"mutated.json",mimeType:"application/json",buffer:Buffer.from(JSON.stringify(stale))});
    await page.waitForFunction(()=>document.getElementById("notice").innerText.startsWith("File rejected"));
    assert.deepEqual((await snapshot()).drawn,upper.drawn);actions.rejected_file=true;
    await page.locator("#wrist-limit").fill("1");await page.locator("#profile-form button").first().click();
    const edited=await snapshot();
    assert.equal(edited.request.cell,null);assert.equal(edited.request.selected,null);assert.equal(edited.drawn,null);
    await click("reset-profile");assert.deepEqual((await snapshot()).drawn,upper.drawn);actions.profile_invalidates=true;
    await page.evaluate(()=>{
      document.querySelector("#heading-form button").click();
      document.querySelector('[data-case="arm09-gap"]').click();
    });
    const changed=await snapshot();
    assert.equal(changed.request.requested_heading,"Untested");assert.equal(changed.drawn,null);
    actions.stale_request=true;
    await selectCase("lower");
    lower=await snapshot();assert.deepEqual(lower.drawn.angles,actions.lower.q);
    await page.goBack();
    assert(new URL(page.url()).pathname.endsWith("/index.html")&&!page.url().includes("/uru_02e/"));
    actions.back_navigation=true;
    assert.deepEqual(errors,[]);assert.deepEqual(network,[]);
    const files={};
    for(const file of [...inputs].sort())if(file.startsWith(root+path.sep)&&fs.existsSync(file)&&fs.statSync(file).isFile()){
      files[path.relative(root,file)]=crypto.createHash("sha256").update(fs.readFileSync(file)).digest("hex");
    }
    fs.writeFileSync(path.join(output,"browser.json"),JSON.stringify({
      schema:"uru.02e.browser.v1",status:"PASS",browser:browser.version(),offline:true,
      actions,executed_files:files,network,errors,screenshots:images,
    },null,2)+"\n");
    console.log("PASS offline articulated 02E arm 09 and direct FK");
  }finally{await browser.close();}
}
main().catch(e=>{console.error(e);process.exitCode=1;});
