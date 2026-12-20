"use strict";

const assert=require("node:assert/strict");
const fs=require("node:fs/promises");
const path=require("node:path");
const {pathToFileURL}=require("node:url");
const {createHash}=require("node:crypto");
const {chromium}=require(process.env.PA_POINTING_PLAYWRIGHT||"playwright");

const [origin,offline,output]=process.argv.slice(2);
const route="/index.html?lab=v2&family=A&workspace=limited&experiment=02f4";
const timeout=45000;
const bytesId=bytes=>createHash("sha256").update(bytes).digest("hex");
const write=(name,data)=>fs.writeFile(path.join(output,name),JSON.stringify(data,null,2)+"\n");
const states={};

function wait(page,{grid,full,position,heading,x,section}={}){
  return page.waitForFunction(({grid,full,position,heading,x,section})=>{
    const s=window.uru02f2Lab?.snapshot(),f=window.uru02f3Lab?.snapshot(),g=window.uru02f2Lab?.atlas();
    const u=window.Uru02F2State;
    return s?.pinState==="ready"&&f?.physical===s.record.request_id&&
      (grid===undefined||document.querySelector("#f4Controls")?.dataset.profileMatches==="true"&&grid===g?.grid)&&
      (full===undefined||f.full?.strict_status===full)&&
      (position===undefined||s.record.status===position)&&
      (heading===undefined||s.headingRecord?.heading?.strict_status===heading)&&
      (x===undefined||u.numeric(s.p[0])===x)&&
      (section===undefined||g?.axis===section);
  },{grid,full,position,heading,x,section},{timeout});
}

const read=page=>page.evaluate(()=>{
  const s=window.uru02f2Lab?.snapshot(),a=window.uru02f2Lab?.atlas(),f=window.uru02f3Lab?.snapshot();
  const w=window.uru02f2Lab?.presentation()?.witness;
  const global=window.uru02f4Atlas?.datasets?.[a?.grid]?.global;
  return {p:s?.p,target:window.pointingLab?.getPointing().target,ray:s?.heading,atlas:a,
    counts:window.uru02f4Atlas?.datasets?.[a?.grid]?.status_counts,global:global?.status,
    position:s?.record?.strict_status,head:s?.headingRecord?.heading?.strict_status,full:f?.full?.status,
    point_id:s?.record?.request_id,proof:f?.full?.sha256,selectedElbow:w?.elbow_sign,
    assembly:w?{id:w.witness_id,physical:w.physical,source:w.source,stop_clearance:w.stop_clearance,
      position_residuals:[w.fk_error,w.independent_error],direction_residuals:w.direction_residuals}:null,
    arm:document.querySelector("#arm")?.dataset.f2Assembly,
    camera:window.pointingLab?.getView().cam,
    shown:{total:document.querySelector("#f4Summary")?.textContent,
      global:document.querySelector("#f4Global")?.textContent,center:document.querySelector("#f4Row")?.textContent}};
});
const capture=(page,name)=>page.screenshot({path:path.join(output,name+".png"),fullPage:true,animations:"disabled"});
async function exactPin(page,id,expected){
  await page.locator("#f4Pins").selectOption(id);
  await page.locator("#f4UsePin").click();
  await wait(page,expected);
  return read(page);
}
async function yaw(page,n){
  await page.locator("#f2Q1Lower").fill(String(-n));
  await page.locator("#f2Q1Upper").fill(String(n));
  await page.locator("#f2ApplyProfile").click();
}
async function download(page,selector,name){
  const [file]=await Promise.all([page.waitForEvent("download"),page.locator(selector).click()]);
  const destination=path.join(output,name);
  await file.saveAs(destination);
  const bytes=await fs.readFile(destination);
  return {destination,bytes,id:bytesId(bytes)};
}
async function gate(browser,id,offlineMode,run){
  const context=await browser.newContext({offline:offlineMode,viewport:{width:1440,height:900},acceptDownloads:true});
  const page=await context.newPage();
  page.setDefaultTimeout(timeout);
  const trace={errors:[],requested:[]};
  page.on("pageerror",error=>trace.errors.push(String(error)));
  page.on("request",request=>trace.requested.push(request.url()));
  try{
    states[id]={gate:"PASS",...(await run(page)),trace};
    assert.deepEqual(trace.errors,[]);
    if(offlineMode)assert.ok(trace.requested.every(url=>!/^https?:/.test(url)));
  }catch(error){
    states[id]={gate:"HOLD",error:String(error),state:await read(page).catch(()=>null),trace};
    await capture(page,id+"-failure").catch(()=>{});
  }finally{await context.close();}
}

async function live(page){
  await page.goto(new URL(route,origin).href);
  await wait(page,{grid:"w5-15-27",full:"YES",position:"YES",heading:"YES",x:1});
  const wide=await read(page);
  assert.equal(wide.counts.FULL,6);
  assert.equal(wide.arm,"true");
  await capture(page,"01-w5-15-global");
  await yaw(page,14);
  await wait(page,{grid:"w5-14-27",full:"NO",position:"YES",heading:"YES",x:1});
  const narrow=await read(page);
  assert.equal(narrow.counts.FULL,0);
  assert.equal(narrow.global,"PROVED_NONEMPTY");
  assert.match(narrow.shown.global,/proved nonempty/i);
  assert.deepEqual(narrow.camera,wide.camera);
  await capture(page,"02-w5-14-global");
  await page.locator("#f4Grid").selectOption("w5-14-41");
  await wait(page,{grid:"w5-14-41",full:"NO",x:1});
  const finer=await read(page);
  assert.equal(finer.counts.FULL,0);
  assert.equal(finer.global,"PROVED_NONEMPTY");
  const local=await exactPin(page,"w5-local",{grid:"w5-14-local",full:"YES",heading:"YES",x:1.034});
  assert.equal(local.p[0],"517/500");
  assert.equal(local.target[0],1.034);
  assert.ok(local.counts.FULL>0);
  assert.equal(local.arm,"true");
  await page.locator("#f4Index").fill("7320");
  await page.locator("#f4UseIndex").click();
  await page.waitForFunction(()=>/Center 7320/.test(document.querySelector("#f4Row")?.textContent));
  await wait(page,{grid:"w5-14-local",full:"YES",heading:"YES",x:1.034});
  const localCenter=await read(page);
  assert.equal(localCenter.atlas.index,7320);
  assert.equal(localCenter.atlas.axis,"z");
  assert.match(localCenter.shown.center,/Ideal FULL · Limited FULL/);
  await page.locator("#f4Layer").selectOption("difference");
  await capture(page,"03-w5-14-local");
  const saved=await download(page,"#f2ExportStudy","w5-local.study.json");
  const study=JSON.parse(saved.bytes);
  assert.equal(study.input.p[0],"517/500");
  assert.equal(study.atlas.grid,"w5-14-local");
  assert.equal(study.atlas.index,7320);
  assert.equal(study.atlas.layer,"difference");
  assert.ok(study.atlas.proof_id);
  assert.equal((study.evidence.sphere_json?JSON.parse(study.evidence.sphere_json):JSON.parse(study.evidence.point_json).sphere).sha256,localCenter.proof);
  const csv=await download(page,"#f4Csv","w5-local-centers.csv.gz");
  assert.equal(csv.bytes[0],0x1f);
  assert.equal(csv.bytes[1],0x8b);
  await page.locator("#workspaceGallery").click();
  await page.waitForSelector("#f4OpenLab");
  await page.locator("#f4ImportStudy").setInputFiles(saved.destination);
  await page.waitForFunction(()=>/Center 7320/.test(document.querySelector("#f4Row")?.textContent));
  assert.match(await page.locator("#f4Row").textContent(),/Ideal FULL · Limited FULL/);
  await capture(page,"04-gallery-local");
  await page.locator("#f4OpenLab").click();
  await wait(page,{grid:"w5-14-local",full:"YES",heading:"YES",x:1.034});
  const roundTrip=await read(page);
  assert.equal(roundTrip.atlas.layer,"difference");
  assert.equal(roundTrip.atlas.proof_id,localCenter.atlas.proof_id);
  assert.equal(roundTrip.point_id,localCenter.point_id);
  await page.locator("#f4Grid").selectOption("w5-14-27");
  await wait(page,{grid:"w5-14-27",full:"YES",x:1.034});
  await page.locator("#f4Undo").click();
  await wait(page,{grid:"w5-14-local",full:"YES",x:1.034});
  const empty=await exactPin(page,"w5-13",{grid:"w5-13-27",full:"NO",position:"YES",heading:"YES",x:1});
  assert.equal(empty.counts.FULL,0);
  assert.equal(empty.global,"PROVED_EMPTY");
  assert.match(empty.shown.global,/proved empty/i);
  await capture(page,"05-w5-13-empty");
  const nominal={};
  for(const id of ["09","10","W"]){
    nominal[id]=await exactPin(page,id,{grid:id+"-released-27",full:"NO",position:"YES",heading:"YES",x:1});
    assert.equal(nominal[id].global,"PROVED_EMPTY");
    assert.equal(nominal[id].arm,"true");
    assert.ok(nominal[id].assembly.id);
    assert.ok(nominal[id].assembly.position_residuals.every(value=>value<1e-10));
    assert.ok(nominal[id].assembly.direction_residuals.every(value=>value<1e-10));
    assert.ok(nominal[id].assembly.stop_clearance.every(value=>value===null||value>=0));
    assert.deepEqual(nominal[id].ray,id==="09"?[0,1,0]:[1,0,0]);
    await page.locator("#f4Axis").selectOption("x");
    await wait(page,{section:"x"});
    await capture(page,"06-nominal-"+id);
    await page.locator("#f4Axis").selectOption("y");
    await wait(page,{section:"y"});
    await page.locator("#f4Axis").selectOption("z");
    await wait(page,{section:"z"});
  }
  const back=await exactPin(page,"w5-15",{grid:"w5-15-27",full:"YES",heading:"YES",x:1});
  await page.locator("#f3Positive").click();
  await page.locator("#f3DPlus").click();
  await wait(page,{full:"NO",heading:"NO",x:1});
  const positive=await read(page);
  assert.equal(positive.arm,"false");
  await capture(page,"07-positive-elbow-hole");
  await page.locator("#f3Both").click();
  await wait(page,{grid:"w5-15-27",full:"YES",heading:"YES",x:1});
  const union=await read(page);
  assert.equal(union.selectedElbow,-1);
  assert.deepEqual(union.ray,positive.ray);
  assert.deepEqual(union.camera,back.camera);
  await capture(page,"08-admitted-union");
  await page.locator("#f3Negative").click();
  await page.locator("#f3DMinus").click();
  await wait(page,{full:"NO",heading:"NO",x:1});
  const negative=await read(page);
  assert.equal(negative.arm,"false");
  await capture(page,"09-negative-elbow-hole");
  return {wide,narrow,finer,local,localCenter,roundTrip,empty,nominal,positive,negative,union,
    exports:{study:saved.id,csv:csv.id}};
}

async function offlineReplay(page){
  const url=pathToFileURL(path.join(offline,"lab","index.html")).href;
  await page.goto(url+route.slice(route.indexOf("?")));
  await wait(page,{grid:"w5-15-27",full:"YES",heading:"YES",x:1});
  const wide=await read(page);
  await exactPin(page,"w5-14",{grid:"w5-14-27",full:"NO",heading:"YES",x:1});
  const local=await exactPin(page,"w5-local",{grid:"w5-14-local",full:"YES",heading:"YES",x:1.034});
  assert.equal(local.p[0],"517/500");
  await page.locator("#f4Index").fill("7320");
  await page.locator("#f4UseIndex").click();
  await page.waitForFunction(()=>/Center 7320/.test(document.querySelector("#f4Row")?.textContent));
  await wait(page,{grid:"w5-14-local",full:"YES",heading:"YES",x:1.034});
  const saved=await download(page,"#f2ExportStudy","w5-offline.study.json");
  await page.locator("#f2StudyInput").setInputFiles(saved.destination);
  await wait(page,{grid:"w5-14-local",full:"YES",heading:"YES",x:1.034});
  await page.waitForFunction(()=>/reopened with the same/i.test(document.querySelector("#f2StudyReadout")?.textContent));
  const reopened=await read(page);
  await capture(page,"10-offline-replay");
  await page.locator("#workspaceGallery").click();
  await page.waitForSelector("#f4OpenLab");
  await page.waitForFunction(()=>/Center 7320/.test(document.querySelector("#f4Row")?.textContent));
  await page.locator("#f4OpenLab").click();
  await wait(page,{grid:"w5-14-local",full:"YES",heading:"YES",x:1.034});
  assert.equal((await read(page)).point_id,reopened.point_id);
  const nominal={};
  for(const id of ["09","10","W"]){
    nominal[id]=await exactPin(page,id,{grid:id+"-released-27",full:"NO",position:"YES",heading:"YES",x:1});
    assert.equal(nominal[id].arm,"true");
    assert.ok(nominal[id].assembly.direction_residuals.every(value=>value<1e-10));
  }
  await page.goto(url+"?lab=v2&family=A");
  await page.waitForFunction(()=>Boolean(window.pointingLab?.getPointing));
  assert.equal(await page.locator("#f4Controls").count(),0);
  return {wide,local,reopened,nominal,study:saved.id};
}

async function main(){
  if(!origin||!offline||!output)throw Error("Use check_uru_02f4_browser.cjs LIVE_ORIGIN EXTRACTED_ROOT NEW_OUTPUT");
  await fs.mkdir(output);
  const browser=await chromium.launch({headless:true,executablePath:process.env.PA_POINTING_CHROME});
  try{
    if(origin!=="-")await gate(browser,"live",false,live);
    await gate(browser,"offline",true,offlineReplay);
    const result={engine:browser.version(),cases:states};
    await write("browser.json",result);
    console.log(JSON.stringify(Object.fromEntries(Object.entries(states).map(([id,item])=>[id,item.gate])),null,2));
    if(Object.values(states).some(row=>row.gate!=="PASS"))process.exitCode=1;
  }finally{await browser.close();}
}
main().catch(error=>{console.error(error);process.exitCode=1;});
