"use strict";

const assert=require("node:assert/strict");
const fs=require("node:fs/promises");
const path=require("node:path");
const {createHash}=require("node:crypto");
const {pathToFileURL}=require("node:url");
const {chromium}=require(process.env.PA_POINTING_PLAYWRIGHT||"playwright");

const [entry,output,release="02f5a"]=process.argv.slice(2);
const pins=["B01","A01","A04","A05","A06","A02","A03"];
const angles=[0,90,180,270];
const sum=bytes=>createHash("sha256").update(bytes).digest("hex");
const deadline={timeout:20000};
const result={};
const root=pathToFileURL(entry);
assert.ok(["02f5a","02f5b"].includes(release),"Choose a supported featured release.");
root.search="?lab=v2&family=A&workspace=limited&experiment=02f4&research="+release;

async function waitForPin(page,pin){
  await page.waitForFunction(wanted=>{
    const s=window.uru02f2Lab?.snapshot(),f=window.uru02f3Lab?.snapshot();
    return document.getElementById("f5Guide")?.dataset.pin===wanted&&s?.pinState==="ready"&&
      s.headingState==="ready"&&s.record.request_id===f?.physical&&
      s.record.request_id===document.getElementById("f5Guide").dataset.physical&&
      s.headingRecord?.effective_full?.calculation_id===f?.full?.calculation_id;
  },pin,deadline);
}

async function displayedSection(page,angle){
  await page.locator("#lambda").evaluate((control,value)=>{
    control.value=String(value);
    control.dispatchEvent(new Event("input",{bubbles:true}));
  },angle);
  await page.waitForFunction(value=>{
    const f=window.uru02f3Lab?.snapshot(),s=window.uru02f2Lab?.snapshot();
    return f?.circle?.record_json&&String(f.circle.azimuth_degrees)===String(value)&&
      f.circle.physical_id===s?.record?.request_id&&
      document.getElementById("circleArc")?.textContent.includes("Source plane λ "+value+"°")&&
      !document.getElementById("f3Export").disabled;
  },angle,deadline);
  return page.evaluate(()=>{
    const s=uru02f2Lab.snapshot(),f=uru02f3Lab.snapshot(),w=uru02f2Lab.presentation()?.witness;
    return {request:s.record.request_id,effective:f.full.calculation_id,grade:f.full.strict_status,
      selected:s.headingRecord.heading.strict_status,ray:s.heading,witness:w?.witness_id??null,
      measured:w?{source:w.source,physical:w.physical,fk:w.fk_error,independent:w.independent_error}:null,
      assembled:document.getElementById("arm").dataset.f2Assembly,
      circle:{id:f.circle.calculation_id,proof:f.circle.sha256,state:f.circle.trace_status,
        json:f.circle.record_json,azimuth:f.circle.azimuth_degrees}};
  });
}

async function save(page,control,file){
  const [download]=await Promise.all([
    page.waitForEvent("download",deadline),page.locator(control).click(deadline),
  ]);
  await download.saveAs(file);
  const bytes=await fs.readFile(file);
  return {name:path.basename(file),sha256:sum(bytes),body:JSON.parse(bytes)};
}

async function inspect(browser,id){
  const context=await browser.newContext({offline:true,acceptDownloads:true,
    viewport:{width:1440,height:1000}});
  const page=await context.newPage();
  page.setDefaultTimeout(deadline.timeout);
  const errors=[],network=[],checks={};
  page.on("pageerror",err=>errors.push(String(err)));
  page.on("request",request=>{if(/^https?:/.test(request.url()))network.push(request.url());});
  const url=new URL(root);
  url.searchParams.set("pin",id);
  const dest=path.join(output,id);
  await fs.mkdir(dest,{recursive:true});
  try{
    await page.goto(url.href,deadline);
    await waitForPin(page,id);
    const asserted=JSON.parse(await fs.readFile(path.join(path.dirname(entry),"uru_02f5",id+".json"),"utf8"));
    const exact=await page.evaluate(()=>uru02f2Lab.study().input);
    const authored=exact.stops && {abc:exact.abc,p:exact.p,stops:exact.stops};
    assert.deepEqual(authored,asserted.request);
    for(const angle of angles){
      const before=await displayedSection(page,angle);
      assert.equal(before.request,asserted.physical_id);
      const studyFile=path.join(dest,angle+".study.json");
      const study=await save(page,"#f2ExportStudy",studyFile);
      const direction=await save(page,"#f3Export",path.join(dest,angle+".direction.json"));
      assert.deepEqual(study.body.input,exact);
      assert.equal(study.body.evidence.request_id,before.request);
      assert.equal(study.body.evidence.witness_id??null,before.witness);
      assert.equal(direction.body.effective_id,before.effective);
      assert.equal(direction.body.checked.circle_json,before.circle.json);
      assert.equal(String(direction.body.azimuth),String(angle));
      assert.deepEqual(direction.body.selected,before.ray);
      assert.equal(direction.body.circle.sha256,before.circle.proof);
      assert.equal(direction.body.circle.physical_id,before.request);
      assert.equal(before.assembled,String(before.selected==="YES"));
      if(before.measured) assert.ok(Math.max(before.measured.fk,before.measured.independent)<=1e-10);
      const other=id==="B01"?"A01":"B01";
      await page.locator("#f5Pin").selectOption(other);
      await waitForPin(page,other);
      await page.locator("#f2StudyInput").setInputFiles(studyFile);
      await waitForPin(page,id);
      await page.waitForFunction(()=>document.getElementById("f2StudyReadout")?.textContent
        .includes("Study reopened with the same checked point receipt."),null,deadline);
      const after=await displayedSection(page,angle);
      assert.deepEqual(after,before);
      const {json,...circle}=after.circle;
      checks[angle]={study:{name:study.name,sha256:study.sha256},
        direction:{name:direction.name,sha256:direction.sha256},...after,circle,reopened:true};
    }
    assert.deepEqual(errors,[]);
    assert.deepEqual(network,[]);
    result[id]={status:"PASS",checks,errors,network};
    console.log(id,"PASS",angles.length);
  }catch(error){
    const observed=await page.evaluate(()=>({
      section:window.uru02f3Lab?.snapshot()?.circle?.trace_status,
      sectionError:window.uru02f3Lab?.snapshot()?.circle?.reason,
      study:document.getElementById("f2StudyReadout")?.textContent,
      physical:window.uru02f2Lab?.snapshot()?.record?.request_id,
      shownAngle:document.getElementById("circleArc")?.textContent,
    })).catch(()=>null);
    result[id]={status:"HOLD",error:String(error),observed,checks,errors,network};
    console.log(id,"HOLD",String(error));
  }finally{
    await context.close();
  }
}

async function main(){
  assert.ok(entry&&output,"usage: node check_featured.cjs OFFLINE_LAB_INDEX NEW_OUTPUT_DIR [02f5a|02f5b]");
  await fs.mkdir(output);
  const executablePath=process.env.PA_POINTING_CHROME;
  const browser=await chromium.launch({headless:true,...(executablePath?{executablePath}:{}),
    args:["--allow-file-access-from-files"]});
  try{
    const remaining=pins.slice();
    await Promise.all(Array.from({length:3},async()=>{
      while(remaining.length)await inspect(browser,remaining.shift());
    }));
  }finally{
    await browser.close();
  }
  const completed=Object.values(result).reduce((n,row)=>n+Object.keys(row.checks).length,0);
  await fs.writeFile(path.join(output,"featured.json"),JSON.stringify({entry,completed,pins:result},null,2)+"\n");
  assert.equal(completed,pins.length*angles.length);
  assert.ok(Object.values(result).every(row=>row.status==="PASS"));
}
main().catch(error=>{console.error(error);process.exitCode=1;});
