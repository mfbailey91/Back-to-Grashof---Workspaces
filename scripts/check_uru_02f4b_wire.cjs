"use strict";
const assert=require("node:assert/strict");
const fs=require("node:fs/promises");
const path=require("node:path");
const net=require("node:net");
const {spawn}=require("node:child_process");
const {chromium}=require("playwright");

const [python,lab,grids,output]=process.argv.slice(2);
const limit=2*1024*1024, fileLimit=16*1024*1024, timeout=90000;
const request={abc:[1,1,.25],p:[.9,0,0],stops:[[-180,180],[-180,180],[-140,140],[-200,200],[-200,200]]};
const authored={schema:"uru.02f4a.study.v2",input:request,
  view:{plane:{axis:"z",offset:0,n:27},layer:"combined",mode:"section"},policy:{assisted:false}};
const ray=i=>[-1000,10,i];
const suite=async (name,run)=>{
  const log=await fs.open(path.join(output,name+".log"),"w");
  const server=spawn(python,["-B",path.join(__dirname,"serve_uru_02f4.py"),"--lab",lab,"--grids",grids,"--port","0"],
    {stdio:["ignore","pipe",log.fd],env:{...process.env,PYTHONDONTWRITEBYTECODE:"1",OPENBLAS_NUM_THREADS:"1"}});
  const done=new Promise(resolve=>server.once("close",resolve));
  let browser;
  try {
    const origin=await new Promise((resolve,reject)=>{
      const deadline=setTimeout(()=>reject(new Error("Service did not start.")),10000);
      server.once("error",reject);
      server.stdout.on("data",data=>{
        const detected=String(data).match(/http:\/\/127\.0\.0\.1:\d+/);
        if(detected){clearTimeout(deadline);resolve(detected[0]);}
      });
    });
    browser=await chromium.launch({headless:true,executablePath:process.env.PA_POINTING_CHROME});
    const page=await browser.newPage({acceptDownloads:true});
    page.setDefaultTimeout(timeout);
    const url=new URL("/index.html?lab=v2&family=A&workspace=limited&experiment=02f4",origin);
    url.searchParams.set("study",JSON.stringify(authored));
    await page.goto(url.href);
    return await run(page,origin,server.pid);
  } finally {
    if(browser)await browser.close();
    server.kill();
    await done;
    await log.close();
  }
};

async function inspect(page,selected=null){
  await page.waitForFunction(expected=>{
    const s=window.uru02f2Lab?.snapshot(), f=window.uru02f3Lab?.snapshot();
    return s?.pinState==="ready"&&f?.full?.physical_id===s.record.request_id&&
      (expected===null ? s.heading===null&&s.headingRecord===null :
        s.headingState==="ready"&&s.headingRecord?.heading?.strict_status==="YES"&&
        s.heading?.every((component,k)=>Number(component)===expected[k]));
  },selected,{timeout});
  return page.evaluate(()=>{
    const s=uru02f2Lab.snapshot(), f=uru02f3Lab.snapshot().full;
    return {ray:s.heading,selected:s.headingRecord?.heading.strict_status??null,position:s.record.position_evidence.strict_status,
      full:f.strict_status,identity:f.calculation_id,sha256:f.sha256,count:f.claims.length,
      claim_count:new Set(f.claims.map(c=>JSON.stringify(c.proof))).size};
  });
}
async function select(page,i){
  for(const [k,d] of ray(i).entries())await page.locator("#f2Heading"+"XYZ"[k]).fill(String(d));
  await page.locator("#f2CheckHeading").click();
  return inspect(page,ray(i));
}
async function save(page,name){
  const [download]=await Promise.all([page.waitForEvent("download"),page.locator("#f2ExportStudy").click()]);
  const location=path.join(output,name);
  await download.saveAs(location);
  const bytes=(await fs.stat(location)).size;
  const study=JSON.parse(await fs.readFile(location,"utf8"));
  assert.equal(study.schema,"uru.02f4b.study.v3");
  assert(!("sphere_json" in study.evidence));
  assert(!("receipt_json" in study.evidence));
  return {location,study,bytes};
}
async function upload(page,file,expected){
  const response=page.waitForResponse(r=>new URL(r.url()).pathname==="/api/02f4/evidence");
  await page.locator("#f2StudyInput").setInputFiles(file);
  const actual=await response;
  assert.equal(actual.status(),expected,await actual.text());
  return actual.request().postDataBuffer();
}
async function partial(origin,body){
  const target=new URL(origin);
  return new Promise((resolve,reject)=>{
    const socket=net.connect(Number(target.port),target.hostname);
    const data=[];
    socket.setTimeout(8000,()=>socket.destroy(new Error("Partial-transfer verification timed out")));
    socket.on("error",reject);
    socket.on("data",bytes=>data.push(bytes));
    socket.on("close",()=>resolve(Buffer.concat(data).toString("utf8")));
    socket.on("connect",()=>socket.end("POST /api/02f4/evidence HTTP/1.0\r\nHost: "+target.host+
      "\r\nContent-Type: application/json\r\nContent-Length: "+body.length+"\r\n\r\n"+body.subarray(0,256)));
  });
}
(async()=>{
  if(!output)throw new Error("usage: check_uru_02f4b_wire.cjs PYTHON LAB GRIDS NEW_OUTPUT");
  await fs.mkdir(output);
  const sequence=Array.from({length:27},(_,i)=>i);
  const forward=()=>suite("forward-service",async(page,origin,pid)=>{
    const initial=await inspect(page),history=[],stages={};
    for(const i of sequence){
      const state=await select(page,i);
      assert.equal(state.count,Math.min(i+1,24));
      assert.equal(state.count,state.claim_count);
      history.push(state);
      if([17,18,24,27].includes(i+1)){
        const file=await save(page,"selected-"+(i+1)+".json");
        const body=await upload(page,file.location,200);
        await fs.writeFile(path.join(output,"post-"+(i+1)+".json"),body);
        assert(body.length<limit);
        assert.deepEqual(JSON.parse(body),{numeric:"binary64",study:file.study});
        assert.deepEqual(await inspect(page,ray(i)),state);
        stages[i+1]={bytes:file.bytes,post_bytes:body.length,selected_rays:i+1,retained_claims:state.count};
      }
    }
    assert.deepEqual(await select(page,26),history.at(-1));
    await page.screenshot({path:path.join(output,"native-27.png"),fullPage:true});
    return {pid,initial,history,stages};
  });
  const reverse=()=>suite("reverse-service",async(page,origin,pid)=>{
    await inspect(page);
    const history=[];
    for(const i of [...sequence].reverse())history.push(await select(page,i));
    const matching=await select(page,26);
    await save(page,"reverse-final.json");
    return {pid,history,matching};
  });
  const first=await forward();
  const reversed=await reverse();
  assert.deepEqual(reversed.matching,first.history.at(-1));
  const cold=await suite("cold-service",async(page,origin,pid)=>{
    const initial=await inspect(page);
    assert.equal(initial.count,0);
    const body=await upload(page,path.join(output,"selected-27.json"),200);
    assert.equal(body.length,first.stages[27].post_bytes);
    const replay=await inspect(page,ray(26));
    assert.deepEqual(replay,first.history.at(-1));
    await page.locator("#f2ClearHeading").click();
    const clear=await inspect(page);
    assert.equal(clear.sha256,replay.sha256);
    assert.equal(clear.count,24);
    await save(page,"cleared.json");
    assert.deepEqual(await select(page,26),replay);
    const file=await save(page,"reexport.json");
    const before=JSON.parse(await fs.readFile(path.join(output,"selected-27.json"),"utf8"));
    assert.deepEqual(file.study,before);
    const endpoint=new URL("/api/02f4/evidence",origin).href;
    const header={headers:{"Content-Type":"application/json"}};
    const padding=" ".repeat(limit-body.length);
    const exact=(await page.request.post(endpoint,{...header,data:body.toString()+padding})).status();
    const above=(await page.request.post(endpoint,{...header,data:body.toString()+padding+" "})).status();
    const incomplete=await partial(origin,body);
    assert.equal(exact,200);
    assert.equal(above,413);
    assert.match(incomplete,/HTTP\/1\.0 400/);
    assert.deepEqual(await inspect(page,ray(26)),replay);
    const other=JSON.parse(await fs.readFile(path.join(output,"selected-17.json"),"utf8"));
    const stale=structuredClone(file.study);
    stale.evidence.point_json=other.evidence.point_json;
    const staleFile=path.join(output,"stale.json");
    await fs.writeFile(staleFile,JSON.stringify(stale));
    await upload(page,staleFile,400);
    assert.deepEqual(await inspect(page,ray(26)),replay);
    const bytes=Buffer.from(JSON.stringify(authored));
    const paddedFile=path.join(output,"exact-file-limit.json");
    const validFile=Buffer.alloc(fileLimit,32);
    Buffer.from(JSON.stringify(file.study)).copy(validFile);
    await fs.writeFile(paddedFile,validFile);
    const normalized=await upload(page,paddedFile,200);
    assert.deepEqual(JSON.parse(normalized),{numeric:"binary64",study:file.study});
    await fs.unlink(paddedFile);
    assert.deepEqual(await inspect(page,ray(26)),replay);
    const generous=Buffer.alloc(fileLimit+1,32);
    bytes.copy(generous);
    const large=path.join(output,"over-file-limit.json");
    await fs.writeFile(large,generous);
    let posted=0;
    page.on("request",request=>{if(new URL(request.url()).pathname==="/api/02f4/evidence")posted++;});
    await page.locator("#f2StudyInput").setInputFiles(large);
    await page.waitForFunction(()=>/16 MiB file limit/.test(document.querySelector("#f2StudyReadout").textContent));
    assert.equal(posted,0);
    await fs.unlink(large);
    assert.deepEqual(await inspect(page,ray(26)),replay);
    await page.screenshot({path:path.join(output,"native-cold.png"),fullPage:true});
    return {pid,initial,replay,clear,exact:{bytes:limit,status:exact},above:{bytes:limit+1,status:above},
      partial:"400",stale:"400",file_limit:{exact_bytes:fileLimit,exact_status:200,oversize_bytes:fileLimit+1,posted}};
  });
  assert.equal(new Set([first.pid,reversed.pid,cold.pid]).size,3);
  const evidence={forward:first,reverse:reversed,cold};
  await fs.writeFile(path.join(output,"wire.json"),JSON.stringify(evidence,null,2)+"\n");
  console.log(JSON.stringify({stages:first.stages,cold},null,2));
})().catch(error=>{console.error(error);process.exitCode=1;});
