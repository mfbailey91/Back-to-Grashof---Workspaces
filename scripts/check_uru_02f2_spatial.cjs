"use strict";
const assert=require("node:assert/strict");
const fs=require("node:fs/promises");
const path=require("node:path");
const {chromium}=require(process.env.PA_POINTING_PLAYWRIGHT||"playwright");
const [origin,out]=process.argv.slice(2);

async function main(){
  if(!origin||!out)throw Error("Use check_uru_02f2_spatial.cjs BASE_URL NEW_OUTPUT");
  await fs.mkdir(out,{recursive:true});
  const browser=await chromium.launch({headless:true,executablePath:process.env.PA_POINTING_CHROME});
  const page=await browser.newPage({viewport:{width:1440,height:900},acceptDownloads:true});
  const errors=[], requests=[];
  page.on("pageerror",error=>errors.push(String(error)));
  page.on("request",r=>{
    const route=new URL(r.url()).pathname;
    if(route.startsWith("/api/02f2/"))requests.push({route,body:r.postDataJSON()});
  });
  const state=()=>page.evaluate(()=>window.uru02f2Lab.snapshot());
  const ready=({axis,n,xyz,complete=true})=>page.waitForFunction(({axis,n,xyz,complete})=>{
    const s=window.uru02f2Lab?.snapshot();
    return s?.record&&s.plane.axis===axis&&s.plane.n===n&&
      s.p.every((x,i)=>window.Uru02F2State.numeric(x)===xyz[i])&&(!complete||s.gridState==="ready");
  },{axis,n,xyz,complete},{timeout:240000});
  const number=value=>String(value).includes("/")?String(value).split("/").map(Number).reduce((a,b)=>a/b):Number(value);
  const compare=(left,right)=>left.forEach((value,i)=>assert.ok(Math.abs(number(value)-right[i])<1e-12));
  const captures=[];
  const shot=async name=>{
    const file=path.join(out,name+".png");
    await page.screenshot({path:file,fullPage:true,animations:"disabled"});
    captures.push(file);
  };
  const clickGrid=async(u,v)=>{
    const pane=page.locator("#workspace");
    const [w,h]=await pane.evaluate(el=>[el.clientWidth,el.clientHeight]);
    const scale=Math.min(w,h)*.46/(2.25*1.12);
    await pane.click({position:{x:w/2+u*scale,y:h/2-v*scale}});
  };
  const probe=async expected=>{
    const current=await state();
    compare(current.p,expected);
    compare(current.record.p,expected);
    const check=await page.evaluate(()=>({
      exact:document.querySelector("#f2TableTarget").textContent,
      grid:document.querySelector("#f2TableCenter").textContent,
      request:document.querySelector("#workspaceReachEvidence").dataset.f2RequestId,
      combined:document.querySelector("#workspace").dataset.threeD,
      ideal:document.querySelector("#workspaceIdeal").dataset.threeD
    }));
    assert.equal(check.request,current.record.request_id);
    assert.equal(check.combined,check.ideal);
    return check;
  };
  try{
    const xyz=[0,.5,1];
    await page.goto(new URL("/index.html?lab=v2&family=A&workspace=limited&experiment=02f2",origin).href);
    await ready({axis:"x",n:27,xyz});
    const pin=await probe(xyz);
    const revision=(await state()).revision;
    const sectionVisits=[];
    for(const axis of ["y","z","x"]){
      await page.locator("#f2Plane").selectOption(axis);
      await ready({axis,n:27,xyz});
      const current=await state();
      assert.equal(current.revision,revision);
      assert.equal(current.record.request_id,pin.request);
      const data=await probe(xyz);
      sectionVisits.push({axis,counts:current.counts,marker:data});
      await shot("plane-"+axis);
    }
    assert.notEqual(sectionVisits[0].marker.exact,sectionVisits[0].marker.grid);
    await page.locator("#f2Plane").selectOption("z");
    await ready({axis:"z",n:27,xyz});
    await clickGrid(.5,0);
    const xyPoint=[.5,0,0];
    await ready({axis:"z",n:27,xyz:xyPoint});
    const selection=await probe(xyPoint);
    assert.equal(selection.ideal,"false");
    await page.locator("#f2Plane").selectOption("x");
    await ready({axis:"x",n:27,xyz:xyPoint});
    await clickGrid(.5,1);
    await ready({axis:"x",n:27,xyz});
    await page.locator("#f2Display").selectOption("volume");
    await ready({axis:"volume",n:27,xyz,complete:false});
    await page.waitForFunction(()=>window.uru02f2Lab.snapshot().section?.rows?.some(Boolean),null,{timeout:120000});
    const volume27=await probe(xyz);
    assert.equal(volume27.combined,"true");
    assert.equal(volume27.request,(await state()).record.request_id);
    await page.locator("#f2Resolution").selectOption("41");
    await ready({axis:"volume",n:41,xyz,complete:false});
    await page.waitForFunction(()=>window.uru02f2Lab.snapshot().section?.rows?.some(Boolean),null,{timeout:120000});
    const volume41=await probe(xyz);
    assert.equal(volume41.request,volume27.request);
    assert.notEqual(volume27.grid,volume41.grid);
    await shot("volume-41-exact-target");
    const beforeSwitch=await state();
    assert.equal(beforeSwitch.gridState,"pending");
    const geometry=page.locator("#workspaceExample");
    if(!await geometry.count())throw Error("Native arm selector unavailable");
    await geometry.selectOption("10");
    await page.waitForFunction(()=>{
      const s=window.uru02f2Lab.snapshot();
      return String(s.abc)==="1.55,1.4,0.05" && (!s.record || String(s.record.profile_id)!=="");
    },null,{timeout:30000});
    const immediate=await state();
    assert.notDeepEqual(immediate.abc,beforeSwitch.abc);
    if(immediate.record)assert.notEqual(immediate.record.profile_id,beforeSwitch.record.profile_id);
    if(!immediate.record)assert.equal(await page.locator("#f2PinReceipt").isDisabled(),true);
    if(!immediate.section)assert.equal(await page.locator("#downloadWorkspaceMesh").isDisabled(),true);
    if(immediate.section)compare(immediate.section.grid.abc,[1.55,1.4,.05]);
    await page.waitForFunction(()=>{const s=window.uru02f2Lab.snapshot();return s.record&&s.pinState==="ready";},null,{timeout:120000});
    const switched=await state();
    assert.notEqual(switched.record.request_id,beforeSwitch.record.request_id);
    if(switched.section)compare(switched.section.grid.abc,[1.55,1.4,.05]);
    assert.deepEqual(errors,[]);
    await fs.writeFile(path.join(out,"spatial-browser.json"),JSON.stringify({status:"PASS",engine:browser.version(),
      sectionVisits,selection,volume27,volume41,old:beforeSwitch.abc,active:switched.abc,
      newRequest:switched.record.request_id,captures,errors,requests},null,2)+"\n");
    console.log("PASS: XY/XZ/YZ keep exact target, volume resolution keeps pin and updates projected center, arm switch cannot retain prior proof.");
  }finally{await browser.close();}
}
main().catch(error=>{console.error(error);process.exitCode=1;});

