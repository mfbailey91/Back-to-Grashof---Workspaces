"use strict";

const assert=require("node:assert/strict");
const fs=require("node:fs/promises");
const path=require("node:path");
const {pathToFileURL}=require("node:url");
const {chromium}=require(process.env.PA_POINTING_PLAYWRIGHT||"playwright");

const [live,offline,output]=process.argv.slice(2);
const params="?lab=v2&family=A&workspace=limited&experiment=02f4&research=02f5";
const requiredAxes=["1,0,0","-1,0,0","0,1,0","0,-1,0","0,0,1","0,0,-1"];
const states={};

function inspect(page){
  return page.evaluate(()=>{
    const s=window.uru02f2Lab?.snapshot(),study=window.uru02f2Lab?.study(),f=window.uru02f3Lab?.snapshot();
    const witness=window.uru02f2Lab?.presentation()?.witness;
    const node=id=>document.getElementById(id);
    return {pin:node("f5Guide")?.dataset.pin,physical:node("f5Guide")?.dataset.physical,
      exact:study?.input,original:node("f5Original")?.textContent,current:node("f5Current")?.textContent,
      shown:{full:node("f5Full")?.dataset.status,head:node("f5Heading")?.dataset.status,
        position:node("f5Position")?.dataset.status},
      raw:{full:f?.full?.strict_status,head:s?.headingRecord?.heading?.strict_status,
        position:s?.record?.strict_status},
      identity:s?.record?.request_id,heading:s?.heading,assembly:node("arm")?.dataset.f2Assembly,
      witness:witness&&{source:witness.source,physical:witness.physical,heading:witness.heading,
        fk:witness.fk_error,independent:witness.independent_error,selected:witness.direction_residuals,
        id:witness.witness_id},
      links:Array.from(node("f5Links")?.querySelectorAll("a")??[],a=>({label:a.textContent,href:a.href})),
      size:[node("arm")?.clientWidth,node("arm")?.clientHeight]};
  });
}
async function wait(page,expected){
  await page.waitForFunction(({pin,full,head,ray})=>{
    const s=window.uru02f2Lab?.snapshot(),f=window.uru02f3Lab?.snapshot();
    const guide=document.getElementById("f5Guide");
    return s?.pinState==="ready"&&s.headingState==="ready"&&
      f?.physical===s.record.request_id&&guide?.dataset.physical===s.record.request_id&&guide.dataset.pin===pin&&
      document.getElementById("f5Full")?.dataset.status===full&&
      document.getElementById("f5Heading")?.dataset.status===head&&
      document.getElementById("arm")?.dataset.f2Assembly===String(head==="YES")&&
      (!ray||Array.isArray(s.heading)&&s.heading.join(",")===ray);
  },expected,{timeout:60000});
  const state=await inspect(page);
  assert.equal(state.shown.full,state.raw.full);
  assert.equal(state.shown.head,state.raw.head);
  assert.equal(state.shown.position,state.raw.position);
  if(expected.head==="NO")assert.equal(state.witness,undefined);
  if(expected.head==="YES"){
    assert.equal(state.witness.source.length,5);
    assert.ok(state.witness.fk<=1e-10&&state.witness.independent<=1e-10);
  }
  return state;
}

function route(base,isOffline,research=true){
  const url=isOffline?pathToFileURL(base):new URL("index.html",base);
  url.search=research?params:params.replace("&research=02f5","");
  return url.href;
}

async function oneRun(browser,id,base,isOffline){
  const context=await browser.newContext({
    offline:isOffline,viewport:{width:1440,height:1000},acceptDownloads:true,
  });
  const page=await context.newPage();
  const errors=[],requests=[],steps={};
  page.on("pageerror",err=>errors.push(String(err)));
  page.on("request",req=>requests.push(req.url()));
  const screenshot=label=>page.screenshot({path:path.join(output,id+"-"+label+".png"),animations:"disabled"});
  const armScreen=label=>page.locator("#arm").screenshot({
    path:path.join(output,id+"-"+label+"-arm.png"),animations:"disabled",
  });
  try{
    await page.goto(route(base,isOffline));
    steps.start=await wait(page,{pin:"B01",full:"NO",head:"YES",ray:requiredAxes[0]});
    steps.axes=[];
    for(const ray of requiredAxes){
      await page.locator('#f5Rays [data-ray="'+ray+'"]').click();
      steps.axes.push(await wait(page,{pin:"B01",full:"NO",head:"YES",ray}));
    }
    await page.locator("#f5Oblique").click();
    steps.oblique=await wait(page,{pin:"B01",full:"NO",head:"NO",ray:"1,-4,0"});
    assert.equal(steps.oblique.physical,steps.start.physical);
    assert.equal(steps.oblique.exact.p[0],"7/8");
    await page.locator("#f5Guide").scrollIntoViewIfNeeded();
    await screenshot("B01-oblique");
    await armScreen("B01-oblique");
    await page.locator("#f5Next").click();
    steps.A01=await wait(page,{pin:"A01",full:"YES",head:"YES"});
    assert.equal(steps.A01.exact.p[0],"19/20");
    await page.locator("#f5Swap").click();
    steps.A04=await wait(page,{pin:"A04",full:"NO",head:"NO"});
    assert.deepEqual(steps.A04.exact.p,steps.A01.exact.p);
    assert.deepEqual(steps.A04.exact.stops,steps.A01.exact.stops);
    assert.deepEqual(steps.A04.exact.abc,[steps.A01.exact.abc[1],steps.A01.exact.abc[0],steps.A01.exact.abc[2]]);
    await page.locator("#f5Joint").selectOption("3");
    await page.locator("#f5Stop").fill("175");
    await page.locator("#f5ApplyStop").click();
    steps.A05=await wait(page,{pin:"A05",full:"NO",head:"NO"});
    await page.locator("#f5Stop").fill("165");
    await page.locator("#f5ApplyStop").click();
    await wait(page,{pin:"A04",full:"NO",head:"NO"});
    await page.locator("#f5Joint").selectOption("4");
    await page.locator("#f5Stop").fill("175");
    await page.locator("#f5ApplyStop").click();
    steps.A06=await wait(page,{pin:"A06",full:"YES",head:"YES"});
    await screenshot("A06-restored");
    await armScreen("A06-restored");
    await page.setViewportSize({width:1060,height:780});
    const narrow=await wait(page,{pin:"A06",full:"YES",head:"YES"});
    assert.equal(narrow.physical,steps.A06.physical);
    await page.setViewportSize({width:1440,height:1000});
    await page.locator("#f5Pin").selectOption("A02");
    steps.A02=await wait(page,{pin:"A02",full:"NO",head:"NO"});
    assert.equal(steps.A02.exact.p[0],"-19/20");
    await page.locator("#f5Joint").selectOption("1");
    await page.locator("#f5Stop").fill("175");
    await page.locator("#f5ApplyStop").click();
    steps.A03=await wait(page,{pin:"A03",full:"YES",head:"YES"});
    await screenshot("A03-reflected");
    await armScreen("A03-reflected");
    const [download]=await Promise.all([
      page.waitForEvent("download"),page.locator("#f2ExportStudy").click(),
    ]);
    const saved=path.join(output,id+"-A03.study.json");
    await download.saveAs(saved);
    await page.locator("#f5Restore").click();
    await wait(page,{pin:"A02",full:"NO",head:"NO"});
    await page.locator("#f2StudyInput").setInputFiles(saved);
    steps.reopened=await wait(page,{pin:"A03",full:"YES",head:"YES"});
    assert.equal(steps.reopened.identity,steps.A03.identity);
    await page.locator("#workspaceRoute").selectOption("section");
    await page.locator("#f5Guide").waitFor({state:"hidden"});
    await page.locator("#workspaceRoute").selectOption("limited");
    await page.locator("#f5Guide").waitFor({state:"visible"});
    await page.goto(route(base,isOffline,false));
    await page.waitForSelector("#f2Profile");
    assert.equal(await page.locator("#f5Guide").count(),0);
    assert.deepEqual(errors,[]);
    if(isOffline)assert.ok(requests.every(url=>!/^https?:/.test(url)));
    states[id]={gate:"PASS",steps,errors,requests};
  }catch(error){
    const state=await inspect(page).catch(()=>null);
    states[id]={gate:"HOLD",steps,error:String(error),state,errors,requests};
    await screenshot("failure").catch(()=>{});
  }finally{
    await context.close();
  }
}

async function main(){
  assert.ok(live&&offline&&output,"usage: node check_uru_02f5_browser.cjs LIVE_OR_- OFFLINE_INDEX_OR_- OUTPUT_DIR");
  await fs.mkdir(output,{recursive:true});
  const executablePath=process.env.PA_POINTING_CHROME;
  const browser=await chromium.launch({headless:true,...(executablePath?{executablePath}:{}),
    args:["--allow-file-access-from-files"]});
  try{
    const tasks=[];
    if(live!=="-")tasks.push(oneRun(browser,"live",live,false));
    if(offline!=="-")tasks.push(oneRun(browser,"offline",offline,true));
    await Promise.all(tasks);
  }finally{await browser.close();}
  await fs.writeFile(path.join(output,"browser.json"),JSON.stringify(states,null,2)+"\n");
  const status=Object.fromEntries(Object.entries(states).map(([id,value])=>[id,value.gate]));
  process.stdout.write(JSON.stringify(status)+"\n");
  assert.ok(Object.keys(status).length&&Object.values(status).every(value=>value==="PASS"));
}
main().catch(error=>{console.error(error);process.exitCode=1;});
