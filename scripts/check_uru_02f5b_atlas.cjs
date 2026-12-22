"use strict";
const assert=require("node:assert/strict");
const fs=require("node:fs/promises");
const path=require("node:path");
const {chromium}=require("playwright");
const {pathToFileURL}=require("node:url");
const [live,file,out]=process.argv.slice(2);
const atlasOnly=process.argv.includes("--atlas-only");
const snap=page=>page.evaluate(()=>window.uru5bAtlas.snapshot());
async function wait(page,want){
  await page.waitForFunction(filters=>{
    const s=window.uru5bAtlas?.snapshot(), p=document.querySelector("#unsampled");
    return s&&(p.hidden||!p.textContent.includes("Loading the registered view"))&&
      Object.entries(filters).every(([k,n])=>(k==="story"?s.selection.record?.id:k==="index"?
        s.selection.index:k==="profile"?s.state.profile:k==="finite"?s.selection.fields.finite:s[k])===n);
  },want);
  return snap(page);
}
async function download(page,id,name){
  const [item]=await Promise.all([page.waitForEvent("download"),page.locator("#"+id).click()]);
  await item.saveAs(name);return fs.readFile(name);
}
async function inspectLab(page,old,folder){
  const record=old.selection.record;
  await page.locator("#openLab").click();
  await page.waitForFunction(want=>{
    const s=window.uru02f2Lab?.snapshot();
    const reviewed=(want.head===null?s?.record:s?.headingRecord)?.effective_full;
    return s?.record?.request_id===want.physical&&s?.pinState==="ready"&&s?.coverageRecord?.strict_status===want.full&&
      reviewed?.sha256===want.proof&&
      (want.head===null||s?.headingState==="ready"&&s?.headingRecord?.heading?.strict_status===want.head);
  },{physical:record.physical_id,head:record.selected??null,full:record.full,proof:record.proof});
  const pose=await page.evaluate(()=>{
    const s=uru02f2Lab.snapshot(),shown=uru02f2Lab.presentation(),witness=shown?.witness;
    const certificate=s.headingRecord?.heading?.checked_heading?.certificate;
    return {target:shown?.target,assembled:!!witness,positionError:shown?.pose?.positionError??null,
      fk:witness?.fk_error??null,independent:witness?.independent_error??null,
      branches:certificate?.branches?.length??0,blockKind:certificate?.kind,
      displayedBranches:[...document.querySelectorAll("#f5Branches li")].map(item=>item.textContent)};
  });
  assert.deepEqual(pose.target,record.input.p.map(x=>{
    const [n,d=1]=String(x).split("/").map(Number);return n/d;
  }));
  if(record.selected==="NO"){
    assert.equal(pose.assembled,false);
    assert.equal(pose.blockKind,"EXCLUDED");
    assert.equal(pose.displayedBranches.length,Math.max(1,pose.branches));
  }
  if(record.selected==="YES"){
    assert.ok(pose.assembled);
    assert.ok(Math.max(pose.positionError,pose.fk,pose.independent)<=1e-10);
  }
  const name=(record.id??"exact-point").replace(/[^A-Za-z0-9_-]+/g,"-");
  await page.locator("#arm").screenshot({path:path.join(folder,name+"-arm.png")});
  await page.getByText("Return to atlas section",{exact:true}).click();
  const current=await wait(page,{profile:old.state.profile,grid:old.grid,index:old.selection.index});
  for(const key of ["plane","window","zoom","rotation","tilt","story","choice","layer"])
    assert.equal(current.state[key],old.state[key],key);
  assert.deepEqual(current.selection.point,old.selection.point);
  return {physical:current.selection.record.physical_id,pose};
}
async function run(browser,mode,url) {
  const folder=path.join(out,mode);
  await fs.mkdir(folder,{recursive:true});
  const ctx=await browser.newContext({offline:mode==="offline",acceptDownloads:true,viewport:{width:1400,height:900}});
  const page=await ctx.newPage(),errors=[],requests=[];
  page.on("pageerror",e=>errors.push(String(e)));
  page.on("request",r=>{if(/^https?:/.test(r.url()))requests.push(r.url());});
  page.setDefaultTimeout(30000);
  const result={mode,status:"HOLD",checks:{}};
  try{
    await page.goto(url);
    const a=await wait(page,{profile:"P046",grid:"P046-detail",index:43444,finite:"YES"});
    await page.locator("[data-plane='xy']").click();
    await page.locator("#zoom").evaluate(input=>{input.value=132;input.dispatchEvent(new Event("input"));});
    await page.locator("#swap").click();
    const b=await wait(page,{profile:"P154",grid:"P154-detail",index:43444,finite:"NO"});
    assert.deepEqual(a.selection.point,b.selection.point);assert.equal(b.state.zoom,132);
    const image=await download(page,"png",path.join(folder,"P154-xy.png"));
    assert.equal(image.subarray(0,8).toString("hex"),"89504e470d0a1a0a");
    assert.ok(image.readUInt32BE(16)>100&&image.readUInt32BE(20)>100);
    const imageMatch=await page.evaluate(async uri=>{
      const displayed=document.querySelector("#section"),exported=new Image();
      exported.src=uri;await exported.decode();
      const canvas=document.createElement("canvas");
      const {width,height}=displayed;
      Object.assign(canvas,{width,height});
      canvas.getContext("2d").drawImage(exported,0,-52);
      const bytes=ctx=>ctx.getImageData(0,0,width,height).data;
      const reference=bytes(displayed.getContext("2d")),downloaded=bytes(canvas.getContext("2d"));
      let max=0;
      for(let i=0;i<reference.length;i+=4){
        const alpha=reference[i+3]/255;
        for(let channel=0;channel<3;channel++)
          max=Math.max(max,Math.abs(downloaded[i+channel]-Math.round(alpha*reference[i+channel]+(1-alpha)*255)));
      }
      return {max,dimensions:[width,height],picture:[exported.width,exported.height]};
    },"data:image/png;base64,"+image.toString("base64"));
    assert.deepEqual(imageMatch.picture,[imageMatch.dimensions[0],imageMatch.dimensions[1]+52]);
    assert.ok(imageMatch.max<=1,"The exported image differs from the displayed section.");
    result.checks.imageMatch=imageMatch;
    const csv=await download(page,"csv",path.join(folder,"P154-xy.csv"));
    const csvPosition=await page.evaluate(()=>window.Uru5bAtlasModel.grade(
      window.uru5bAtlasGrids["P154-detail"].fields.position[43444]));
    const matched=csv.toString().split(/\r?\n/).find(row=>row.startsWith("43444,"));
    assert.deepEqual(matched?.split(",").slice(0,9),["43444","-18/25","0","0","YES","YES","NO",csvPosition,"PROVED_LOSS"]);
    assert.equal(b.selection.fields.position,"YES");
    assert.equal(b.selection.record.base_position,"OPEN");
    assert.match(csv.toString().split(/\r?\n/)[0],/finite_5a,finite_b4,delta_b4,delta_b5,grid_registration,policy,plane,slice$/);
    const point=JSON.parse(await download(page,"json",path.join(folder,"P154-43444.json")));
    assert.equal(point.physical_id,b.selection.record.physical_id);
    assert.equal(point.grid,"P154-detail");assert.equal(point.index,43444);assert.equal(point.slice,"0");
    for(const plane of ["xz","yz"]){
      await page.locator("[data-plane='"+plane+"']").click();
      const section=await download(page,"csv",path.join(folder,"P154-"+plane+".csv"));
      assert.ok(section.toString().trim().split(/\r?\n/).slice(1).every(row=>row.split(",")[plane==="xz"?2:1]===(plane==="xz"?"0":"-18/25")));
    }
    await page.locator("[data-layer='change4']").click();assert.equal((await snap(page)).state.layer,"change4");
    await page.locator("[data-layer='change5']").click();assert.equal((await snap(page)).state.layer,"change5");
    await page.screenshot({path:path.join(folder,"spatial-changes.png"),fullPage:true});
    if(!atlasOnly){
      const minus=b.selection.record.choices.findIndex(x=>x.input.heading?.[0]===-1);
      await page.locator("#rayChoice").selectOption(String(minus));
      const excluded=await snap(page);
      assert.equal(excluded.selection.record.selected,"NO");
      result.checks.swapLab=await inspectLab(page,excluded,folder);
    }
    await page.locator("#profile").selectOption("W5-14");
    await wait(page,{profile:"W5-14",grid:"W5-14-detail"});
    await page.locator("#story").selectOption("W5-14 | 517/500");
    const off=await wait(page,{profile:"W5-14",grid:"W5-14-detail",story:"W5-14 | 517/500",index:null});
    assert.equal(off.state.index,null);
    const w=JSON.parse(await download(page,"json",path.join(folder,"W5-offgrid.json")));
    assert.equal(w.grid,"W5-14-detail");assert.equal(w.index,null);assert.equal(w.layer_proofs,null);
    await page.locator("#window").selectOption("lens");
    const lens=await wait(page,{grid:"W5-14-lens",story:"W5-14 | 517/500",finite:"YES"});
    const lensProof=await page.evaluate(()=>{
      const lens=window.uru5bAtlasGrids["W5-14-lens"];
      return {centers:[...lens.fields.finite].filter(ch=>ch==="Y").length,
        cube:lens.proof_scope.certified_region?.sha256??null};
    });
    assert.equal(lensProof.centers,793);
    assert.match(lensProof.cube,/^[a-f0-9]{64}$/);
    result.checks.lensProof=lensProof;
    if(!atlasOnly)result.checks.lensLab=await inspectLab(page,lens,folder);
    await page.locator("#story").selectOption("boundary-0.364");
    const boundary=await wait(page,{grid:null,profile:null,story:"boundary-0.364",index:null,finite:"YES"});
    assert.deepEqual(boundary.selection.record.input.abc,["91/125","159/125","31/125"]);
    assert.deepEqual(boundary.selection.record.input.stops[0],[-13,13]);
    assert.ok(await page.locator("#views").isHidden());
    assert.ok(await page.locator("#csv").isDisabled()&&await page.locator("#png").isDisabled());
    const exact=JSON.parse(await download(page,"json",path.join(folder,"boundary-0.364.json")));
    for(const key of ["grid","grid_id","index","plane","slice","layer_proofs"])assert.equal(exact[key],null);
    assert.equal(exact.physical_id,boundary.selection.record.physical_id);
    await page.screenshot({path:path.join(folder,"point-only.png"),fullPage:true});
    await page.reload();await wait(page,{grid:null,story:"boundary-0.364",index:null});
    await page.goBack();
    const back=await wait(page,{grid:"W5-14-lens",story:"W5-14 | 517/500"});
    assert.deepEqual(back.selection.point,lens.selection.point);
    await page.goForward();await wait(page,{grid:null,story:"boundary-0.364",index:null});
    if(!atlasOnly)result.checks.boundaryLab=await inspectLab(page,boundary,folder);
    for(const [kind,alter] of [
      ["slice",obj=>({...obj,slice:"1/100"})],
      ["units",obj=>({...obj,input:{...obj.input,units:"mm"}})]
    ]){
      await page.locator("#importInspection").setInputFiles({name:kind+".json",mimeType:"application/json",
        buffer:Buffer.from(JSON.stringify(alter(point)))});
      await page.locator("#error").filter({hasText:kind==="slice"?"section slice changed":"incomplete physical configuration"}).waitFor();
      assert.equal((await snap(page)).selection.record.id,"boundary-0.364");
      assert.equal((await snap(page)).grid,null);
      assert.ok(await page.locator("#csv").isDisabled());
    }
    await page.locator("#importInspection").setInputFiles(path.join(folder,"P154-43444.json"));
    const restored=await wait(page,{profile:"P154",grid:"P154-detail",index:43444,finite:"NO"});
    assert.equal(restored.state.plane,"xy");
    assert.equal(restored.selection.record.physical_id,point.physical_id);
    result.checks.import={rejected:["wrong slice","wrong units"],restored:restored.selection.record.physical_id};
    result.checks.identity={offgrid:off.selection.point,lens:lens.grid,exactPoint:exact.input.p,proof:exact.physical_id};
    const stories=await page.locator("#story option").evaluateAll(items=>items.slice(1).map(o=>o.value));
    if(!atlasOnly&&stories.includes("P047-coupled")){
      await page.locator("#story").selectOption("P047-coupled");
      const coupled=await wait(page,{profile:"P047",story:"P047-coupled",finite:"YES"});
      result.checks.coupledLab=await inspectLab(page,coupled,folder);
      await page.locator("#story").selectOption("P155-reversed");
      const reversed=await wait(page,{profile:"P155",story:"P155-reversed",finite:"NO"});
      assert.deepEqual(reversed.selection.point,coupled.selection.point);
      const block=reversed.selection.record.choices.findIndex(row=>row.selected==="NO");
      assert.ok(block>=0);
      await page.locator("#rayChoice").selectOption(String(block));
      result.checks.reversedLab=await inspectLab(page,await snap(page),folder);
      for(const id of ["C04-transverse","C09-transverse"]){
        await page.locator("#story").selectOption(id);
        const lateral=await wait(page,{story:id,finite:"NO"});
        assert.ok(lateral.selection.record.excluded_branches.length>0);
        const excluded=lateral.selection.record.choices.findIndex(row=>row.selected==="NO");
        assert.ok(excluded>=0);
        await page.locator("#rayChoice").selectOption(String(excluded));
        result.checks[id]=await inspectLab(page,await snap(page),folder);
      }
    }
    if(mode==="offline")stories.reverse();
    const checked=[];
    for(const id of stories){
      await page.locator("#story").selectOption(id);
      const found=await wait(page,{story:id});
      assert.equal(await page.locator("#views").isHidden(),found.grid===null);
      const request=JSON.parse(new URL(found.url).searchParams.get("study")).input;
      assert.deepEqual(request.abc,found.selection.record.input.abc);
      assert.deepEqual(request.stops,found.selection.record.input.stops);
      assert.deepEqual(request.p,found.selection.record.input.p);
      checked.push({story:id,grid:found.grid,index:found.selection.index,identity:found.selection.record.physical_id});
    }
    assert.ok(checked.length>=26);result.checks.stories=checked;
    await page.locator("#profile").selectOption("P001");
    const short=await wait(page,{profile:"P001",grid:"P001-detail"});
    await page.locator("#swap").click();
    const long=await wait(page,{profile:"P163",grid:"P163-detail"});
    assert.deepEqual(short.selection.point,long.selection.point);
    for(const key of ["plane","zoom","rotation","tilt"])
      assert.equal(short.state[key],long.state[key]);
    result.checks.secondSwap={tip:long.selection.point,profile:long.state.profile};
    await page.locator("[data-tab='profiles']").click();
    const counts=await page.evaluate(()=>{
      const profiles=window.uru5bAtlasIndex.profiles;
      return {registered:profiles.filter(row=>!row.id.startsWith("W5-")).length,
        windows:profiles.reduce((n,row)=>n+Object.keys(row.grids).length,0),
        prebuilt:profiles.filter(row=>Object.keys(row.grids).length>0).length};
    });
    assert.deepEqual(counts,{registered:189,windows:19,prebuilt:9});
    await page.locator("[data-profile='P060'] button").click();
    await wait(page,{profile:"P060",grid:null});
    assert.match(await page.locator("#unsampled").textContent(),/generate_uru_02f5b_profile.py .*--profile P060/);
    await page.locator("[data-tab='parameters']").click();
    await page.locator("#parameterInfo").filter({hasText:"traced MIXED boundaries"}).waitFor();
    await page.locator("#boundaryInset h2").filter({hasText:"Narrow survival interval"}).waitFor();
    await page.locator("[data-tab='space']").click();
    result.checks.atlasNavigation=counts;
    const overlay=await page.evaluate(()=>{
      const M=window.Uru5bAtlasModel, catalogue=window.uru5bAtlasIndex;
      const profile=catalogue.profiles.find(x=>x.id==="P047");
      const displayed=profile.spatial_domain;
      const base={scope:"whole-profile-full-pointing",status:"PROVED",proof:"f".repeat(64),
        abc:profile.abc,stops:profile.stops,outer_radius:1,yaw_degrees:13,finger:profile.abc[2]};
      const wrong=[
        {...base,status:"OPEN"},{...base,scope:"registered-center"},
        {...base,scope:"profile-existence"},{...base,abc:profile.abc.slice().reverse()},
        {...base,angles:{units:"radians"}},{...base,proof:"test"}
      ];
      return {rejected:wrong.every(packet=>!M.eligibleOverlay(packet,profile)),published:displayed?.status??null};
    });
    assert.ok(overlay.rejected);
    if(overlay.published==="PROVED"){
      await page.locator("#profile").selectOption("P047");
      await wait(page,{profile:"P047",grid:"P047-detail"});
      if(stories.includes("P047-coupled")){
        await page.locator("#story").selectOption("P047-coupled");
        await wait(page,{profile:"P047",story:"P047-coupled",finite:"YES"});
      }
      await page.locator("[data-plane='xz']").click();
      await page.locator("#overlay").check();await page.locator("#domainNote").filter({hasText:"Verified whole-profile domain"}).waitFor();
      await page.screenshot({path:path.join(folder,"P047-proved-domain.png"),fullPage:true});
      await page.locator("#swap").click();
      await wait(page,{profile:"P155",grid:"P155-detail"});
      assert.ok(await page.locator("#overlayControl").isHidden());
    }
    result.checks.overlay=overlay;
    if(mode==="live"){
      const exportPage=await ctx.newPage();
      await exportPage.goto(url);
      await wait(exportPage,{profile:"P046",grid:"P046-detail"});
      await exportPage.evaluate(()=>{
        const native=HTMLCanvasElement.prototype.toBlob;
        HTMLCanvasElement.prototype.toBlob=function(callback,...args){
          native.call(this,blob=>{window.resumeSectionExport=()=>callback(blob);},...args);
        };
      });
      await exportPage.locator("#png").click();
      await exportPage.waitForFunction(()=>window.resumeSectionExport);
      await exportPage.locator("#story").selectOption("boundary-0.364");
      await wait(exportPage,{grid:null,story:"boundary-0.364"});
      const abandoned=exportPage.waitForEvent("download",{timeout:500}).catch(()=>null);
      await exportPage.evaluate(()=>window.resumeSectionExport());
      assert.equal(await abandoned,null);
      result.checks.retiredPendingPng=true;
      await exportPage.close();
      const other=await ctx.newPage();
      let mark,release;
      const seen=new Promise(resolve=>{mark=resolve;});
      const gate=new Promise(resolve=>{release=resolve;});
      await other.route("**/data/W5-14-detail.js",async route=>{
        mark(route.request().url());await gate;await route.continue().catch(()=>{});
      });
      await other.goto(url);await wait(other,{grid:"P046-detail"});
      await other.locator("#profile").selectOption("W5-14");
      const delayed=await seen;
      assert.ok(await other.locator("#csv").isDisabled());
      await other.locator("#story").selectOption("boundary-0.364");
      await wait(other,{grid:null,story:"boundary-0.364",index:null});
      const response=other.waitForResponse(delayed);
      release();await response;
      await wait(other,{grid:null,story:"boundary-0.364",index:null});
      assert.ok(await other.locator("#csv").isDisabled());
      result.checks.releasedDelayedGrid=delayed;
      await ctx.setOffline(true);
      await other.locator("#profile").selectOption("P001");
      await other.locator("#error").filter({hasText:"could not be loaded"}).waitFor();
      assert.ok(await other.locator("#csv").isDisabled());
      await ctx.setOffline(false);
      await other.reload();
      const recovered=await wait(other,{profile:"P001",grid:"P001-detail"});
      assert.notEqual(recovered.selection.index,null);
      result.checks.reconnectedGrid=recovered.grid;
      await other.close();
    }else assert.deepEqual(requests,[]);
    assert.deepEqual(errors,[]);
    result.status="PASS";
  }catch(err){
    result.error=String(err);result.state=await snap(page).catch(()=>null);result.errors=errors;
    await page.screenshot({path:path.join(folder,"failure.png"),fullPage:true}).catch(()=>{});
  }finally{await ctx.close();}
  return result;
}
(async()=>{
  const browser=await chromium.launch({headless:true,executablePath:process.env.PA_POINTING_CHROME});
  try{
    const jobs=[run(browser,"offline",pathToFileURL(path.resolve(file)).href)];
    if(live!=="-")jobs.push(run(browser,"live",live));
    const results=await Promise.all(jobs);
    await fs.writeFile(path.join(out,"browser-5b.json"),JSON.stringify(results,null,2)+"\n");
    for(const result of results)assert.equal(result.status,"PASS",result.error);
    console.log("PASS "+results.length+" modes with exact identity, inherited stories, exports and delayed data");
  }finally{await browser.close();}
})().catch(err=>{console.error(err);process.exitCode=1;});
