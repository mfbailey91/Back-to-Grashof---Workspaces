"use strict";

const assert=require("node:assert/strict");
const {spawn}=require("node:child_process");
const {createHash}=require("node:crypto");
const fs=require("node:fs/promises");
const path=require("node:path");
const {pathToFileURL}=require("node:url");
const {chromium}=require(process.env.PA_POINTING_PLAYWRIGHT||"playwright");

const [python,contract,output,legacyStudy]=process.argv.slice(2);
const root=path.resolve(__dirname,"..");
const lab=path.join(root,"docs/paper/interactive/pointing_lab");
const route="/index.html?lab=v2&family=A&workspace=limited&experiment=02f3";
const timeout=30000;
const caseFilter=new Set((process.env.URU_BROWSER_CASES??"").split(",").filter(Boolean));
const save=(folder,name,value)=>fs.writeFile(path.join(folder,name),JSON.stringify(value,null,2)+"\n");
const seal=bytes=>createHash("sha256").update(bytes).digest("hex");
const apiPath=response=>new URL(response.url()).pathname;
const study=request=>({schema:"uru.02f3a.study.v1",input:{...request,heading:request.heading??null},
  view:{plane:{axis:"x",offset:0,n:27},layer:"combined",mode:"section"},policy:{assisted:false}});

async function service(folder,tag,options,run){
  const fd=await fs.open(path.join(folder,tag+"-service.log"),"wx");
  const child=spawn(python,["-B",path.join(root,"scripts/serve_uru_02f3.py"),"--port","0",...options],
    {cwd:root,env:{...process.env,PYTHONPATH:path.join(root,"src")},stdio:["ignore","pipe",fd.fd]});
  const ended=new Promise(resolve=>child.once("close",resolve));
  try{
    const origin=await new Promise((resolve,reject)=>{
      let banner="";
      const timer=setTimeout(()=>reject(Error("Service did not start")),timeout);
      child.on("error",error=>{clearTimeout(timer);reject(error);});
      child.once("exit",status=>{clearTimeout(timer);reject(Error("Service exited with "+status));});
      child.stdout.on("data",chunk=>{
        banner+=chunk;
        const address=/http:\/\/127\.0\.0\.1:[0-9]+/.exec(banner);
        if(address){clearTimeout(timer);resolve(address[0]);}
      });
    });
    return await run(origin,child.pid);
  }finally{
    child.kill("SIGTERM");
    await ended;
    await fd.close();
  }
}

async function tab(browser,folder,tag,run,offline=false){
  const context=await browser.newContext({acceptDownloads:true,offline,viewport:{width:1440,height:920}});
  const page=await context.newPage();
  page.setDefaultTimeout(timeout);
  const trace={errors:[],requests:[],responses:[]};
  page.on("pageerror",error=>trace.errors.push(String(error)));
  page.on("request",request=>{const route=apiPath(request);
    if(route.startsWith("/api/"))trace.requests.push({route,body:request.postDataJSON()?.evidence?
      {request:request.postDataJSON().request,evidence_sha256:seal(request.postDataJSON().evidence)}:
      request.postDataJSON()});});
  page.on("response",response=>{const route=apiPath(response);
    if(route.startsWith("/api/"))trace.responses.push({route,status:response.status()});});
  try{
    const result=await run(page,trace);
    assert.deepEqual(trace.errors,[]);
    return result;
  }catch(error){
    const state=await Promise.race([read(page).catch(()=>null),
      new Promise(resolve=>setTimeout(()=>resolve(null),3000))]);
    await save(folder,tag+"-failed-state.json",{error:String(error),state});
    await capture(page,folder,tag+"-failed.png").catch(()=>{});
    throw error;
  }finally{
    await save(folder,tag+"-network.json",trace);
    await context.close();
  }
}

function open(page,origin,input){
  const url=new URL(route,origin);
  if(input)url.searchParams.set("study",JSON.stringify(study(input)));
  return page.goto(url.href);
}

const read=page=>page.evaluate(()=>{
  const s=window.uru02f2Lab?.snapshot(),f=window.uru02f3Lab?.snapshot(),w=window.uru02f2Lab?.presentation()?.witness;
  return {target:s?.p,physical:s?.record?.request_id,stops:s?.stops,angles:s?.angles,ray:s?.heading,
    pin:s?.pinState,headingState:s?.headingState,position:s?.record?.strict_status,
    selected:s?.headingRecord?.heading?.strict_status??null,
    base:f?.full?.base?.strict_status,effective:f?.full?.strict_status,fullProof:f?.full?.sha256,
    claims:f?.full?.claims?.map(c=>c.kind),missing:f?.full?.missing_ray,
    circle:f?.circle?.trace_status,circleProof:f?.circle?.sha256,
    map:f?.map?.status,mapId:f?.map?.parent_id,
    witness:w?{id:w.witness_id,elbow:w.elbow_sign,physical:w.physical,stop_clearance:w.stop_clearance}:null,
    q3:Array.from(document.querySelectorAll("#f2PoseIntervals tr:nth-child(3) td"),cell=>cell.textContent),
    headingLabel:document.querySelector("#workspaceHeadingEvidence")?.textContent,
    fullLabel:document.querySelector("#workspaceFullEvidence")?.textContent,
    studyNote:document.querySelector("#f2StudyReadout")?.textContent,
    arm:document.querySelector("#arm")?.dataset.f2Assembly};
});
const capture=(page,folder,name)=>page.screenshot({path:path.join(folder,name),fullPage:true,animations:"disabled"});
const ready=(page,{status,cleared=false,target,strictHeading}={})=>
  page.waitForFunction(({status,cleared,target,strictHeading})=>{
    const s=window.uru02f2Lab?.snapshot(),f=window.uru02f3Lab?.snapshot();
    const heading=s?.headingRecord?.heading?.strict_status;
    return s?.pinState==="ready" && f?.physical===s.record.request_id &&
      (status===undefined||f.full?.strict_status===status) &&
      (!target||JSON.stringify(target)===JSON.stringify(s.p)) &&
      (!cleared||s.heading===null&&s.headingRecord===null) &&
      (strictHeading===undefined||s.headingState==="ready"&&heading===strictHeading);
  },{status,cleared,target,strictHeading},{timeout});

async function download(page,folder,button,name){
  const [file]=await Promise.all([page.waitForEvent("download"),page.locator(button).click()]);
  const destination=path.join(folder,name);
  await file.saveAs(destination);
  const bytes=await fs.readFile(destination);
  return {destination,json:JSON.parse(bytes),bytes:bytes.length,sha256:seal(bytes)};
}

async function upload(page,file,expected){
  const response=page.waitForResponse(r=>apiPath(r)==="/api/02f3/evidence");
  await page.locator("#f2StudyInput").setInputFiles(file);
  const imported=await response;
  assert.equal(imported.status(),expected);
  return imported.json();
}

function checkMap(page,scope){
  return page.waitForFunction(scope=>window.uru02f3Lab?.snapshot().map?.branch===scope&&
    Boolean(window.uru02f3Lab.snapshot().map.certificate),scope,{timeout});
}

function checkPositiveX(proof){
  const cells=proof.leaves.filter(row=>row.face===0&&(!row.path||row.path.split("").slice(1)
    .every(child=>child===String(3-Number(row.path[0])))));
  assert.ok(cells.length>0);
  assert.ok(cells.every(row=>row.state!=="EXCLUDED"));
  return cells;
}

async function signed(browser,folder,origin,row,angle,grade){
  return tab(browser,folder,"signed",async page=>{
    await open(page,origin);
    const input=path.join(folder,"inputs.study.json");
    await save(folder,"inputs.study.json",study(row.request));
    await page.locator("#f2StudyInput").setInputFiles(input);
    await ready(page,{strictHeading:"YES",target:row.request.p});
    await page.locator("#f3Branch").selectOption(row.branch);
    await checkMap(page,row.branch);
    const signed=await page.evaluate(()=>uru02f3Lab.snapshot().map);
    assert.equal(signed.status,grade);
    assert.equal(signed.projection.branch,row.branch);
    assert.deepEqual(checkPositiveX(signed.certificate).map(c=>c.state),Array(4).fill("COVERED"));
    const shown=await read(page);
    assert.equal(shown.witness.elbow,row.branch==="positive"?1:-1);
    assert.ok(Math.abs(shown.witness.physical[2]*180/Math.PI-angle)<1e-8);
    assert.equal(Number(shown.q3[1]),Number(angle.toFixed(6)));
    const margins=shown.q3[3].split(" / ").map(Number);
    assert.ok(Math.abs(Math.min(...margins)-shown.witness.stop_clearance[2]*180/Math.PI)<1e-6);
    assert.equal(shown.arm,"true");
    await capture(page,folder,"signed-arm-and-stops.png");
    const record=await download(page,folder,"#f3Export","signed-direction-evidence.json");
    const exported=JSON.parse(record.json.checked.map_json);
    assert.equal(exported.certificate.sha256,signed.certificate.sha256);
    assert.equal(exported.parent_id,shown.physical);
    return {shown,map:exported.status,mapProof:exported.certificate.sha256,exportSha256:record.sha256};
  });
}

async function coldRoundTrip(browser,folder,row,args,expected){
  const initial={...row.request,heading:null};
  const original=await service(folder,"produce",args,(origin,pid)=>tab(browser,folder,"produce",async page=>{
    await open(page,origin,initial);
    await ready(page,{cleared:true,target:initial.p});
    const clean=await read(page);
    if(expected==="YES"){
      await page.locator("#f3PlusX").click();
      await ready(page,{strictHeading:"YES"});
      await page.locator("#f3Map").click();
      await checkMap(page,"union");
      await ready(page,{status:"YES"});
    }else{
      assert.equal(clean.base,"OPEN");
      for(let i=0;i<3;i++)await page.locator("#f2Heading"+"XYZ"[i]).fill(String(row.request.heading[i]));
      await page.locator("#f2CheckHeading").click();
      await ready(page,{status:"NO",strictHeading:"NO"});
    }
    const selected=await read(page);
    const clearing=page.waitForResponse(r=>apiPath(r)==="/api/02f3/point"&&
      r.request().postDataJSON().request.heading===undefined);
    await page.locator("#f2ClearHeading").click();
    assert.equal((await clearing).status(),200);
    await ready(page,{status:expected,cleared:true});
    const clear=await read(page);
    assert.equal(clear.physical,selected.physical);
    assert.equal(clear.fullProof,selected.fullProof);
    assert.equal(clear.arm,"false");
    assert.match(clear.headingLabel,/No heading selected/);
    const saved=await download(page,folder,"#f2ExportStudy","cleared.study.json");
    assert.equal(saved.json.input.heading,null);
    const sphere=JSON.parse(saved.json.evidence.sphere_json);
    assert.equal(sphere.sha256,clear.fullProof);
    assert.equal(sphere.status,expected);
    const point=await download(page,folder,"#f2PinReceipt","checked-point.json");
    assert.equal(point.sha256,seal(saved.json.evidence.receipt_json));
    const direction=await download(page,folder,"#f3Export","checked-direction.json");
    assert.equal(direction.json.selected,null);
    assert.equal(JSON.parse(direction.json.checked.sphere_json).sha256,sphere.sha256);
    await capture(page,folder,"before-restart.png");
    return {pid,clean,selected,clear,saved:saved.destination,saveBytes:saved.bytes,saveSha256:saved.sha256};
  }));
  const recovered=await service(folder,"recover",args,(origin,pid)=>tab(browser,folder,"recover",async page=>{
    await open(page,origin,initial);
    await ready(page,{cleared:true,target:initial.p});
    const empty=await read(page);
    assert.equal(empty.fullProof,original.clean.fullProof);
    const replay=await upload(page,original.saved,200);
    await save(folder,"cold-service-import.json",{status:replay.record.strict_status,proof:replay.record.sha256});
    assert.equal(replay.record.strict_status,expected);
    assert.equal(replay.record.sha256,original.clear.fullProof);
    await ready(page,{status:expected,cleared:true,target:initial.p});
    await page.waitForFunction(()=>Boolean(document.querySelector("#f2StudyReadout")?.textContent));
    const shown=await read(page);
    await save(folder,"cold-ui-import.json",shown);
    assert.match(shown.studyNote,/reopened with the same/i);
    assert.equal(shown.fullProof,original.clear.fullProof);
    assert.equal(shown.physical,original.clear.physical);
    assert.equal(shown.arm,"false");
    await capture(page,folder,"after-restart.png");
    if(expected==="YES")return {pid,empty,shown};
    await page.locator("#f2Q1Lower").fill("70");
    await page.locator("#f2Q1Upper").fill("110");
    await page.locator("#f2ApplyProfile").click();
    await page.waitForFunction(id=>uru02f2Lab.snapshot()?.record?.request_id&&
      uru02f2Lab.snapshot().record.request_id!==id,shown.physical);
    await ready(page,{cleared:true});
    const changed=await read(page);
    assert.notEqual(changed.fullProof,shown.fullProof);
    assert.ok(!changed.claims.includes("selected"));
    const stale=JSON.parse(await fs.readFile(original.saved,"utf8"));
    stale.input.stops=changed.stops;
    const alternate=path.join(folder,"wrong-stops.study.json");
    await save(folder,"wrong-stops.study.json",stale);
    await upload(page,alternate,400);
    assert.equal((await read(page)).physical,changed.physical);
    return {pid,empty,shown,changed,staleImport:"rejected"};
  }));
  assert.notEqual(original.pid,recovered.pid);
  return {original,recovered};
}

async function staleMap(browser,folder,origin){
  return tab(browser,folder,"delay",async(page,trace)=>{
    await open(page,origin);
    await ready(page,{target:[1,0,0]});
    let release,started;
    const held=new Promise(resolve=>{release=resolve;});
    const fetching=new Promise(resolve=>{started=resolve;});
    await page.route("**/api/02f3/map",async route=>{
      started(route.request().postDataJSON());
      await held;
      await route.continue().catch(()=>{});
    });
    try{
      await page.locator("#f3Map").click();
      const old=await fetching;
      const before=await read(page);
      const canceled=page.waitForRequest(r=>apiPath(r)==="/api/02f2/cancel"&&r.postDataJSON().job===old.job);
      await page.evaluate(()=>pointingLab.setExample("W",{target:[.8,0,0]}));
      await canceled;
      await page.waitForFunction(id=>Boolean(uru02f2Lab.snapshot()?.record?.request_id)&&
        uru02f2Lab.snapshot().record.request_id!==id,before.physical);
      await ready(page);
      release();
      await page.waitForFunction(()=>Boolean(uru02f3Lab.snapshot().circle?.physical_id));
      const after=await read(page);
      assert.notEqual(after.physical,before.physical);
      assert.equal(after.mapId,undefined);
      assert.equal(trace.requests.filter(p=>p.route==="/api/02f3/map").length,1);
      await capture(page,folder,"tip-changed-map-discarded.png");
      return {before,after,canceled:old.job};
    }finally{release();}
  });
}

async function sectionOrder(browser,folder,rows){
  const result={};
  for(const [id,first] of [["R010","point"],["R011","circle"]]){
    result[id]=await service(folder,id,[],origin=>tab(browser,folder,id,async page=>{
      const row=rows[id], packet={numeric:"binary64",request:row.request,azimuth:String(row.azimuth),revision:0};
      const early=await page.request.post(origin+"/api/02f3/"+first,{data:packet});
      assert.equal(early.status(),200);
      const initial=(await early.json()).record;
      assert.equal(initial.strict_status,"NO");
      await open(page,origin,row.request);
      await ready(page,{status:"NO",cleared:true,target:row.request.p});
      await page.evaluate(angle=>pointingLab.setSweep(angle,90),row.azimuth);
      await page.waitForFunction(angle=>uru02f3Lab.snapshot().circle?.azimuth_degrees===String(angle)&&
        uru02f3Lab.snapshot().circle.trace_status==="EMPTY",row.azimuth);
      const shown=await read(page);
      const circle=await page.evaluate(()=>uru02f3Lab.snapshot().circle);
      assert.equal(shown.position,"NO");
      assert.equal(circle.physical_id,shown.physical);
      assert.equal(circle.strict_status,"NO");
      assert.equal(circle.method,"checked-position-exclusion");
      if(first==="circle")assert.equal(circle.sha256,initial.sha256);
      return {first,earlyProof:initial.sha256??initial.evidence_hash,shown};
    }));
  }
  assert.equal(result.R010.shown.circleProof,result.R011.shown.circleProof);
  return result;
}

async function oldRoutes(browser,folder){
  return tab(browser,folder,"offline",async page=>{
    const base=pathToFileURL(path.join(lab,"index.html")).href;
    await page.goto(base+"?lab=v2&family=A");
    await page.waitForFunction(()=>Boolean(window.pointingLab?.getPointing));
    assert.equal(await page.locator("#f3Controls").count(),0);
    const ordinary=await page.evaluate(()=>pointingLab.getPointing().target);
    await capture(page,folder,"ordinary-v2-offline.png");
    await page.goto(base+"?lab=v2&family=A&workspace=limited&experiment=02f2");
    await page.waitForFunction(()=>Boolean(window.uru02f2Lab?.snapshot()));
    assert.equal(await page.locator("#f3Controls").count(),0);
    const earlier=await page.evaluate(()=>uru02f2Lab.study().schema);
    assert.equal(earlier,"uru.02f2a.study.v1");
    await page.goto(pathToFileURL(path.join(lab,"workspace_atlas/index.html")).href);
    await page.waitForSelector("body[data-ready=true]");
    const gallery=await page.locator(".case-row").count();
    assert.equal(gallery,10);
    await capture(page,folder,"gallery-offline.png");
    return {ordinary,earlier,gallery};
  },true);
}

async function main(){
  if(!python||!contract||!output)throw Error("Use check_uru_02f3a_browser.cjs PYTHON PHYSICAL_REQUESTS NEW_OUTPUT [HISTORICAL_STUDY]");
  await fs.mkdir(output);
  const rows=Object.fromEntries(JSON.parse(await fs.readFile(contract,"utf8")).map(row=>[row.id,row]));
  const browser=await chromium.launch({headless:true,executablePath:process.env.PA_POINTING_CHROME});
  const cases={};
  async function gate(name,run){
    if(caseFilter.size&&!caseFilter.has(name))return;
    const folder=path.join(output,name);
    await fs.mkdir(folder);
    try{cases[name]={gate:"PASS",...(await run(folder))};}
    catch(error){cases[name]={gate:"HOLD",error:String(error)};}
    await save(folder,"gate.json",cases[name]);
  }
  try{
    await gate("preserved-routes",folder=>oldRoutes(browser,folder));
    for(const [id,angle,grade] of [["R001",495.9513743259,"YES"],["R004",135.9513743259,"NO"],["R006",-465.9513743259,"YES"]])
      await gate(id,folder=>service(folder,"signed",[],origin=>signed(browser,folder,origin,rows[id],angle,grade)));
    for(const id of ["R007","R008"])
      for(const [mode,args] of [["192",["--no-refine"]],["192-to-384",[]]])
        await gate(id+"-"+mode,folder=>coldRoundTrip(browser,folder,rows[id],args,"YES"));
    await gate("R009",folder=>coldRoundTrip(browser,folder,rows.R009,["--cells","24","--general-cover","--no-probes","--no-refine"],"NO"));
    await gate("section-order",folder=>sectionOrder(browser,folder,rows));
    await gate("delayed-map",folder=>service(folder,"delay",[],origin=>staleMap(browser,folder,origin)));
    if(legacyStudy)await gate("historical-inputs",folder=>service(folder,"history",[],origin=>tab(browser,folder,"history",async page=>{
      await open(page,origin);
      await page.locator("#f2StudyInput").setInputFiles(legacyStudy);
      await page.waitForFunction(()=>/Historical 02F3.1 inputs replayed under 02F3A.1/.test(
        document.querySelector("#f2StudyReadout").textContent));
      await ready(page);
      return {shown:await read(page)};
    })));
  }finally{await browser.close();}
  const report={engine:browser.version(),cases};
  await save(output,"browser-gates.json",report);
  console.log(JSON.stringify(Object.fromEntries(Object.entries(cases).map(([id,row])=>[id,row.gate])),null,2));
  if(Object.values(cases).some(row=>row.gate!=="PASS"))process.exitCode=1;
}

main().catch(error=>{console.error(error);process.exitCode=1;});
