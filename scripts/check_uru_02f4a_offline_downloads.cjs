"use strict";

const assert=require("node:assert/strict");
const fs=require("node:fs/promises");
const path=require("node:path");
const {pathToFileURL}=require("node:url");
const {spawn}=require("node:child_process");
const {chromium}=require(process.env.PA_POINTING_PLAYWRIGHT||"playwright");

const [viewer,requests,output,live,python,grids]=process.argv.slice(2);
const isolated=live==="--fresh";
if(!output||isolated&&(!python||!grids))
  throw new Error("Usage: check_uru_02f4a_offline_downloads.cjs VIEWER PHYSICAL_REQUESTS OUTPUT [--fresh PYTHON GRIDS | LIVE_ORIGIN]");
function labRoute(origin){
  const route=origin?new URL("/index.html",origin):pathToFileURL(path.join(viewer,"lab","index.html"));
  route.search="?lab=v2&family=A&workspace=limited&experiment=02f4";
  return route;
}
const AZIMUTHS=[0,90,180,270];
const states=[];
const hold=live?90000:20000;
const minimalStudy=request=>({
  schema:"uru.02f3.study.v1",input:request,policy:{assisted:false},
  view:{plane:{axis:"z",offset:0,n:27},layer:"full_pointing",mode:"section",clip:false}
});
const state=page=>page.evaluate(()=>{
  const s=window.uru02f2Lab.snapshot(), f=window.uru02f3Lab.snapshot();
  const point=s.headingRecord??s.record;
  return {selected:s.heading, physical:f.physical, full:f.full?.strict_status, base:point?.base_full?.strict_status,
    status:point?.heading?.strict_status??null, effective:f.full?.calculation_id, sphere:f.full?.sha256,
    selectedId:point?.identities?.selected_heading_id, algebraicRay:point?.identities?.selected_ray,
    witnessed:window.uru02f2Lab.presentation()?.witness?.witness_id??null,
    assembly:document.querySelector("#arm").dataset.f2Assembly,
    circle:f.circle?.sha256, azimuth:f.circle?.azimuth_degrees,
    message:document.querySelector("#f2StudyReadout")?.textContent};
});
const ready=(page,requested,physical=null)=>page.waitForFunction(({requested,physical})=>{
  const s=window.uru02f2Lab?.snapshot(),f=window.uru02f3Lab?.snapshot(),M=window.Uru02F2State;
  return s?.record&&s.pinState==="ready"&&f?.physical===s.record.request_id&&f.full?.calculation_id&&
    (physical===null||f.physical===physical)&&M.stable(s.heading)===M.stable(requested)&&
    (requested===null?s.headingRecord===null:s.headingState==="ready"&&s.headingRecord?.heading);
},{requested,physical},{timeout:hold});

async function save(page,button,directory,name){
  const [download]=await Promise.all([page.waitForEvent("download",{timeout:hold}),page.locator(button).click()]);
  const target=path.join(directory,name);
  await download.saveAs(target);
  return {target,record:JSON.parse(await fs.readFile(target,"utf8"))};
}

async function service(directory,name,run){
  if(!isolated)return run(labRoute(live),null);
  const log=await fs.open(path.join(directory,name+"-service.log"),"w");
  const child=spawn(python,["-B",path.join(__dirname,"serve_uru_02f4.py"),"--lab",path.join(viewer,"lab"),
    "--grids",grids,"--port","0"],{stdio:["ignore","pipe",log.fd],
    env:{...process.env,PYTHONDONTWRITEBYTECODE:"1",OPENBLAS_NUM_THREADS:"1"}});
  const done=new Promise(resolve=>child.once("close",resolve));
  try{
    const origin=await new Promise((resolve,reject)=>{
      const timer=setTimeout(()=>reject(new Error("Fresh Pointing Lab service did not start.")),10000);
      child.once("error",reject);
      child.stdout.on("data",message=>{
        const address=String(message).match(/http:\/\/127\.0\.0\.1:\d+/);
        if(address){clearTimeout(timer);resolve(address[0]);}
      });
    });
    return await run(labRoute(origin),child.pid);
  }finally{
    child.kill();
    await done;
    await log.close();
  }
}

async function browse(browser,run){
  const context=await browser.newContext({offline:!live,acceptDownloads:true,viewport:{width:1440,height:900}});
  const page=await context.newPage();
  const remote=[],errors=[];
  page.on("request",request=>{if(/^https?:/i.test(request.url()))remote.push(request.url());});
  page.on("pageerror",error=>errors.push(String(error)));
  page.setDefaultTimeout(hold);
  try{
    const result=await run(page);
    if(!live)assert.deepEqual(remote,[],"replay must remain offline");
    assert.deepEqual(errors,[],"native page errors");
    return result;
  }finally{
    await context.close();
  }
}

async function openInput(page,route,request){
  const link=new URL(route);
  link.searchParams.set("study",JSON.stringify(minimalStudy(request)));
  await page.goto(link.href);
  await ready(page,request.heading);
}

async function coldImport(browser,file,target,raw){
  return service(path.dirname(file),"cold",async(route,pid)=>browse(browser,async page=>{
    if(isolated)await openInput(page,route,{...raw,heading:null});
    else{
      await page.goto(route.href);
      await ready(page,[1,0,0]);
    }
    const response=live?page.waitForResponse(r=>new URL(r.url()).pathname==="/api/02f4/evidence"):null;
    await page.locator("#f2StudyInput").setInputFiles(file);
    if(response){
      const transaction=await response;
      assert.equal(transaction.status(),200,await transaction.text());
    }
    await ready(page,target.selected,target.physical);
    await page.waitForFunction(()=>/Study reopened with the same checked point receipt/.test(
      document.querySelector("#f2StudyReadout")?.textContent??""),null,{timeout:hold});
    const actual=await state(page);
    for(const key of ["physical","selected","selectedId","status","full","effective","sphere","witnessed"])
      assert.deepEqual(actual[key],target[key],key);
    return {...actual,service:pid};
  }));
}

async function captureCase(browser,row){
  const folder=path.join(output,row.id);
  await fs.mkdir(folder,{recursive:true});
  const result={id:row.id,request:row.request,phase:"study",directions:[]};
  try{
    const file=await service(folder,"capture",async(route,pid)=>browse(browser,async page=>{
      result.captureService=pid;
      await openInput(page,route,row.request);
      const before=result.before=await state(page);
      assert.deepEqual(before.selected,row.request.heading);
      const saved=await save(page,"#f2ExportStudy",folder,"download.study.json");
      const detached=await save(page,"#f2PinReceipt",folder,"checked-point.json");
      const whole=saved.record.evidence.sphere_json?JSON.parse(saved.record.evidence.sphere_json):
        JSON.parse(saved.record.evidence.point_json).sphere;
      assert.equal(await fs.readFile(detached.target,"utf8"),whole.position.record.receipt_json);
      assert.equal(whole.sha256,before.sphere);
      assert.deepEqual(saved.record.input.heading,before.selected);
      result.phase="directions";
      for(const azimuth of AZIMUTHS){
        try{
          await page.locator("#lambda").evaluate((input,angle)=>{
            input.value=String(angle);
            input.dispatchEvent(new Event("input",{bubbles:true}));
          },azimuth);
          await page.waitForFunction(angle=>{
            const f=window.uru02f3Lab?.snapshot();
            return f?.circle?.record_json&&f.circle.azimuth_degrees===String(angle);
          },azimuth,{timeout:hold});
          const shown=await state(page);
          assert.deepEqual(shown.selected,before.selected);
          assert.equal(shown.selectedId,before.selectedId);
          assert.equal(shown.effective,before.effective);
          const {record}=await save(page,"#f3Export",folder,"direction-"+azimuth+".json");
          assert.deepEqual(record.selected,before.selected);
          assert.equal(record.effective_id,before.effective);
          assert.equal(String(record.azimuth),String(azimuth));
          assert.equal(record.circle.sha256,shown.circle);
          result.directions.push({azimuth,proof:shown.circle,gate:"PASS"});
        }catch(error){
          result.directions.push({azimuth,gate:"HOLD",error:String(error),shown:await state(page).catch(()=>null)});
        }
      }
      return saved.target;
    }));
    result.phase="cold-import";
    result.reopened=await coldImport(browser,file,result.before,row.request);
    if(isolated)assert.notEqual(result.captureService,result.reopened.service);
    result.gate=result.directions.every(check=>check.gate==="PASS")?"PASS":"HOLD";
  }catch(error){result.gate="HOLD";result.error=String(error);}
  return result;
}

async function cleared(browser,blocked){
  assert.ok(blocked,"a packaged blocked ray is required for the cleared control");
  const folder=path.join(output,"cleared");
  await fs.mkdir(folder,{recursive:true});
  const {file,original,cleared}=await service(folder,"capture",async(route,pid)=>browse(browser,async page=>{
    await openInput(page,route,blocked.request);
    const original=await state(page);
    assert.equal(original.status,"NO");
    await page.locator("#f2ClearHeading").click();
    await ready(page,null,original.physical);
    const cleared=await state(page);
    assert.equal(cleared.full,"NO");
    assert.equal(cleared.assembly,"false");
    assert.equal(cleared.effective,original.effective);
    const file=await save(page,"#f2ExportStudy",folder,"cleared.study.json");
    assert.equal(file.record.input.heading,null);
    return {file,original,cleared};
  }));
  return {gate:"PASS",origin:blocked.id,original,cleared,reopened:await coldImport(browser,file.target,cleared,blocked.request)};
}

async function mapDownload(browser,row){
  return service(output,"map",async(route,pid)=>browse(browser,async page=>{
    await openInput(page,route,row.request);
    await page.locator("#f3Map").click();
    await page.waitForFunction(()=>window.uru02f3Lab?.snapshot()?.map?.record_json,null,{timeout:hold});
    const {record}=await save(page,"#f3Export",output,"mapped-direction.json");
    assert.equal(record.map.branch,"union");
    assert.equal(record.map.status,"YES");
    assert.equal(record.map.parent_id,record.full.physical_id);
    return {gate:"PASS",scope:record.map.branch,proof:record.map.certificate.sha256};
  }));
}

(async()=>{
  const roster=JSON.parse(await fs.readFile(requests,"utf8"));
  const standard=roster.filter(row=>/^heading-[0-9]+$/.test(row.id));
  assert.equal(standard.length,37);
  assert.ok([37,42].includes(roster.length));
  assert.equal(new Set(roster.map(row=>row.id)).size,roster.length);
  assert.ok(roster.every(row=>row.request?.heading!=null));
  await fs.mkdir(output,{recursive:true});
  const browser=await chromium.launch({headless:true,executablePath:process.env.PA_POINTING_CHROME});
  let clearedResult,mapResult;
  try{
    const pending=roster.slice();
    const threads=Array.from({length:4},async()=>{
      while(pending.length){
        const row=pending.shift();
        const result=await captureCase(browser,row);
        states.push(result);
        console.log(row.id,result.gate,result.directions.filter(d=>d.gate==="PASS").length,result.error??"");
      }
    });
    await Promise.all(threads);
    states.sort((a,b)=>a.id.localeCompare(b.id));
    const eligible=states.filter(row=>row.gate==="PASS"&&row.before.status==="NO");
    try{clearedResult=await cleared(browser,eligible.find(row=>row.before.base==="OPEN")??eligible[0]);}
    catch(error){clearedResult={gate:"HOLD",error:String(error)};}
    try{mapResult=await mapDownload(browser,roster[0]);}
    catch(error){mapResult={gate:"HOLD",error:String(error)};}
  }finally{await browser.close();}
  const studyImports=states.filter(row=>row.reopened).length;
  const circles=states.flatMap(row=>row.directions).filter(row=>row.gate==="PASS").length;
  const blocked=states.filter(row=>/^heading-/.test(row.id)&&row.before?.status==="NO").length;
  const verified=states.filter(row=>/^heading-/.test(row.id)&&row.gate==="PASS");
  await fs.writeFile(path.join(output,"browser-controls.json"),
    JSON.stringify({studyImports,circles,blocked,standardStudies:verified.length,standardCircles:verified.flatMap(row=>row.directions).length,cleared:clearedResult,map:mapResult,states},null,2)+"\n");
  console.log(`${studyImports}/${roster.length} actual ${live?"live":"offline"} studies reimported, ${circles}/${4*roster.length} direction bundles captured, ${blocked} blocked headings.`);
  if(studyImports!==roster.length||circles!==4*roster.length||verified.length!==37||blocked!==10||clearedResult?.gate!=="PASS"||mapResult?.gate!=="PASS")process.exitCode=1;
})().catch(error=>{console.error(error);process.exitCode=1;});
