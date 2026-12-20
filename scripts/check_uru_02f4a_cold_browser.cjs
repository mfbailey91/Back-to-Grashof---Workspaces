"use strict";
const assert=require("node:assert/strict");
const fs=require("node:fs/promises");
const path=require("node:path");
const {spawn}=require("node:child_process");
const {pathToFileURL}=require("node:url");
const {chromium}=require("playwright");

const [python,lab,grids,physical,output]=process.argv.slice(2);
const route="/index.html?lab=v2&family=A&workspace=limited&experiment=02f4";
const timeout=60000;

async function serve(folder,name,flags,action){
  const file=await fs.open(path.join(folder,name+".log"),"w");
  const child=spawn(python,["-B",path.join(__dirname,"serve_uru_02f4.py"),"--lab",lab,"--grids",grids,"--port","0",...flags],
    {stdio:["ignore","pipe",file.fd],env:{...process.env,PYTHONDONTWRITEBYTECODE:"1",OPENBLAS_NUM_THREADS:"1"}});
  const done=new Promise(resolve=>child.on("exit",resolve));
  try {
    const origin=await new Promise((resolve,reject)=>{
      const timer=setTimeout(()=>reject(new Error("service did not start")),10000);
      child.once("error",reject);
      child.stdout.on("data",data=>{
        const m=String(data).match(/http:\/\/127\.0\.0\.1:\d+/);
        if(m){clearTimeout(timer);resolve(m[0]);}
      });
    });
    return await action(origin,child.pid);
  } finally {
    child.kill();
    await done;
    await file.close();
  }
}

function url(origin,input){
  const page=new URL(route,origin);
  if(input)page.searchParams.set("study",JSON.stringify({schema:"uru.02f4a.study.v2",input,
    view:{plane:{axis:"z",offset:0,n:27},layer:"combined",mode:"section"},policy:{assisted:false}}));
  return page.href;
}

async function inspect(page,{full,selected,clear=false}={}){
  await page.waitForFunction(({full,selected,clear})=>{
    const state=window.uru02f2Lab?.snapshot(), sphere=window.uru02f3Lab?.snapshot()?.full;
    return state?.pinState==="ready"&&sphere?.physical_id===state.record.request_id&&
      (full===undefined||sphere.strict_status===full)&&
      (!clear||state.heading===null&&state.headingRecord===null&&document.querySelector("#arm").dataset.f2Assembly==="false")&&
      (selected===undefined||state.headingRecord?.heading.strict_status===selected);
  },{full,selected,clear},{timeout});
  return page.evaluate(()=>{
    const s=uru02f2Lab.snapshot(),f=uru02f3Lab.snapshot(),pose=uru02f2Lab.presentation();
    return {heading:s.heading,grade:s.headingRecord?.heading?.strict_status,
      full:f.full.strict_status,base:f.full.base.strict_status,identity:f.full.calculation_id,
      position:s.record.position_evidence.strict_status,
      source:f.full.claims.map(c=>c.kind),point:s.record.request_id,
      arm:document.querySelector("#arm").dataset.f2Assembly,
      witness:pose.witness?.witness_id??null};
  });
}

async function save(page,control,dest){
  const [download]=await Promise.all([page.waitForEvent("download"),page.locator(control).click()]);
  await download.saveAs(dest);
  return JSON.parse(await fs.readFile(dest,"utf8"));
}

async function reopen(page,file,code=200){
  const response=page.waitForResponse(r=>new URL(r.url()).pathname.endsWith("/evidence"));
  await page.locator("#f2StudyInput").setInputFiles(file);
  const received=await response;
  assert.equal(received.status(),code,await received.text());
}

async function caseCheck(browser,row){
  const folder=path.join(output,row.id);
  await fs.mkdir(folder);
  const raw={...row.request,heading:null};
  const selected=row.id==="R009"?"NO":"YES";
  const positivePosition=row.id==="R003";
  const full=positivePosition?"OPEN":selected;
  const flags=row.id==="R009"||positivePosition?
    ["--cells","24","--general-cover","--no-refine","--no-probes"]:["--no-refine"];
  const cleared=path.join(folder,"cleared.study.json");
  const first=await serve(folder,"first-service",flags,async(origin,pid)=>{
    const context=await browser.newContext({acceptDownloads:true});
    try{
      const page=await context.newPage();
      page.setDefaultTimeout(timeout);
      await page.goto(url(origin,raw));
      const initial=await inspect(page,{clear:true});
      if(row.id==="R009"||positivePosition){
        assert.equal(initial.full,"OPEN");
        if(positivePosition)assert.equal(initial.position,"OPEN");
        for(let i=0;i<3;i++)await page.locator("#f2Heading"+"XYZ"[i]).fill(String(row.request.heading[i]));
        await page.locator("#f2CheckHeading").click();
      }else{
        await page.locator("#f3PlusX").click();
        await inspect(page,{selected:"YES"});
        await page.locator("#f3Map").click();
        await page.waitForFunction(()=>uru02f3Lab.snapshot().map?.certificate?.status==="YES",null,{timeout});
      }
      const active=await inspect(page,{full,selected});
      if(positivePosition)assert.equal(active.position,"YES");
      if(selected==="NO")assert.equal(active.arm,"false");
      await save(page,"#f2ExportStudy",path.join(folder,"selected.study.json"));
      await save(page,"#f3Export",path.join(folder,"checked-direction.json"));
      await page.locator("#f2ClearHeading").click();
      const clear=await inspect(page,{full,clear:true});
      if(positivePosition)assert.equal(clear.position,"YES");
      assert.equal(clear.arm,"false");
      assert.equal(clear.identity,active.identity);
      await save(page,"#f2ExportStudy",cleared);
      const [receipt]=await Promise.all([page.waitForEvent("download"),page.locator("#f2PinReceipt").click()]);
      await receipt.saveAs(path.join(folder,"checked-point.json"));
      await page.screenshot({path:path.join(folder,"before-stop.png"),fullPage:true});
      return {pid,initial,active,clear};
    }finally{await context.close();}
  });
  const reopened=await serve(folder,"fresh-service",flags,async(origin,pid)=>{
    const context=await browser.newContext({acceptDownloads:true});
    try{
      const page=await context.newPage();
      page.setDefaultTimeout(timeout);
      await page.goto(url(origin,raw));
      const cold=await inspect(page,{clear:true});
      if(row.id==="R009"||positivePosition)assert.equal(cold.full,"OPEN");
      if(positivePosition)assert.equal(cold.position,"OPEN");
      await reopen(page,cleared);
      const after=await inspect(page,{full,clear:true});
      if(positivePosition){
        assert.equal(after.position,"YES");
        const resaved=await save(page,"#f2ExportStudy",path.join(folder,"reopened.study.json"));
        assert.deepEqual(resaved,JSON.parse(await fs.readFile(cleared,"utf8")));
      }
      assert.equal(after.identity,first.clear.identity);
      assert.equal(after.arm,"false");
      const wrong=JSON.parse(await fs.readFile(cleared,"utf8"));
      if(wrong.schema==="uru.02f4b.study.v3"){
        const capsule=JSON.parse(wrong.evidence.point_json);
        capsule.sphere.position.record.receipt_json="{}";
        wrong.evidence.point_json=JSON.stringify(capsule);
      }else wrong.evidence.receipt_json="{}";
      const rejected=path.join(folder,"wrong-receipt.json");
      await fs.writeFile(rejected,JSON.stringify(wrong));
      await reopen(page,rejected,400);
      assert.deepEqual(await inspect(page,{full,clear:true}),after);
      const result=await page.request.post(new URL("/api/02f4/evidence",origin).href,
        {headers:{"Content-Type":"application/json"},data:" ".repeat(2*1024*1024+1)});
      assert.equal(result.status(),413);
      assert.deepEqual(await inspect(page,{full,clear:true}),after);
      await page.screenshot({path:path.join(folder,"after-restart.png"),fullPage:true});
      return {pid,cold,after,oversize:result.status(),mutatedReceipt:400};
    }finally{await context.close();}
  });
  assert.notEqual(reopened.pid,first.pid);
  return {first,reopened};
}

async function transfer(browser){
  const folder=path.join(output,"portable");
  await fs.mkdir(folder);
  const study=path.join(folder,"portable.study.json");
  const live=await serve(folder,"portable-service",[],async origin=>{
    const context=await browser.newContext({acceptDownloads:true});
    try{
      const page=await context.newPage();
      await page.goto(url(origin));
      const active=await inspect(page,{full:"YES",selected:"YES"});
      await save(page,"#f2ExportStudy",study);
      return active;
    }finally{await context.close();}
  });
  const context=await browser.newContext({offline:true,acceptDownloads:true});
  try{
    const page=await context.newPage();
    const offline=pathToFileURL(path.join(lab,"index.html")).href+route.slice(route.indexOf("?"));
    await page.goto(offline);
    await inspect(page,{full:"YES",selected:"YES"});
    await page.locator("#f2StudyInput").setInputFiles(study);
    await page.waitForFunction(()=>/reopened with the same/i.test(document.querySelector("#f2StudyReadout")?.textContent),null,{timeout});
    assert.deepEqual(await inspect(page,{full:"YES",selected:"YES"}),live);
    return live;
  }finally{await context.close();}
}

(async()=>{
  if(!output)throw new Error("usage: check_uru_02f4a_cold_browser.cjs PYTHON LAB GRIDS REQUESTS OUTPUT");
  await fs.mkdir(output);
  const rows=JSON.parse(await fs.readFile(physical,"utf8"));
  const browser=await chromium.launch({headless:true,executablePath:process.env.PA_POINTING_CHROME});
  const outcomes={};
  try{
    for(const name of ["R003","R007","R009","portable"]){
      try{
        outcomes[name]={gate:"PASS",result:await (name==="portable"?transfer(browser):caseCheck(browser,rows.find(r=>r.id===name)))};
      }catch(error){outcomes[name]={gate:"HOLD",error:String(error),stack:error.stack};}
    }
  }finally{await browser.close();}
  await fs.writeFile(path.join(output,"browser.json"),JSON.stringify(outcomes,null,2)+"\n");
  for(const [name,result] of Object.entries(outcomes))console.log(name,result.gate,result.error??"");
  if(Object.values(outcomes).some(v=>v.gate!=="PASS"))process.exitCode=1;
})().catch(error=>{console.error(error);process.exitCode=1;});
