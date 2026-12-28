"use strict";
const assert=require("node:assert/strict");
const crypto=require("node:crypto");
const fs=require("node:fs/promises");
const path=require("node:path");
const {pathToFileURL}=require("node:url");
const {chromium}=require("playwright");

const [origin,offline,output,version="02f5a",legacyStudy]=process.argv.slice(2);
const old=version==="02f5";
const axes=["1,0,0","-1,0,0","0,1,0","0,-1,0","0,0,1","0,0,-1"];
const result={};
const comparisonPanels={"XY section":"XY","XZ section":"XZ","Parameter plot":"ORDERED_SHARE","P047 proved domain":"P047_DOMAIN"};
const current=page=>page.evaluate(()=>{
  const s=window.uru02f2Lab?.snapshot(),study=window.uru02f2Lab?.study(),record=s?.headingRecord??s?.record;
  return {input:study?.input,view:study?.view,physical:record?.request_id,
    proof:record?.effective_full?.sha256,strict:record?.strict_status,
    effective:record?.position_evidence?.strict_status,
    claims:record?.effective_full?.claims?.filter(item=>item.kind==="selected").length,
    full:record?.effective_full?.strict_status,head:record?.heading?.strict_status,
    assembly:document.querySelector("#arm")?.dataset.f2Assembly,
    effectiveText:document.querySelector("#f5Position")?.dataset.status,
    baseText:document.querySelector("#f5BasePosition")?.dataset.status,
    readout:document.querySelector("#f2StudyReadout")?.textContent??""};
});
function entry(base,noNetwork,{study}={}){
  const url=noNetwork?pathToFileURL(base):new URL("index.html",base);
  url.searchParams.set("lab","v2");
  url.searchParams.set("family","A");
  url.searchParams.set("workspace","limited");
  url.searchParams.set("experiment","02f4");
  url.searchParams.set("research",version);
  if(study)url.searchParams.set("study",JSON.stringify(study));
  return url.href;
}
async function wait(page,ray){
  const literal=JSON.stringify(ray);
  await page.waitForFunction(expected=>{
    const s=window.uru02f2Lab?.snapshot();
    return s?.pinState==="ready"&&JSON.stringify(s.heading)===expected&&
      (s.heading==null||s.headingState==="ready");
  },literal,{timeout:30000});
  await page.evaluate(()=>new Promise(done=>requestAnimationFrame(()=>requestAnimationFrame(done))));
  return current(page);
}
async function select(page,ray){
  await page.locator('#f5Rays [data-ray="'+ray+'"]').click();
  return wait(page,ray.split(",").map(Number));
}
async function save(page,name){
  const file=path.join(output,name+".json");
  const [d]=await Promise.all([page.waitForEvent("download"),page.locator("#f2ExportStudy").click()]);
  await d.saveAs(file);
  return {file,raw:JSON.parse(await fs.readFile(file,"utf8"))};
}
async function figures(page,context,check){
  const assets=await page.locator("#f5Links a").evaluateAll(links=>links
    .filter(a=>["XY section","XZ section","Parameter plot","P047 proved domain"].includes(a.textContent))
    .map(a=>({name:a.textContent,url:a.href,sha:a.dataset.sha256,panel:a.dataset.panel})));
  const proof=[];
  for(const asset of assets){
    const tab=await context.newPage();
    try{
      const response=await tab.goto(asset.url);
      const status=response?.status()??200;
      const pixels=await tab.locator("img").first().evaluate(img=>img.decode().then(()=>[img.naturalWidth,img.naturalHeight]),{},{timeout:4000}).catch(()=>null);
      const bytes=asset.url.startsWith("file:")?await fs.readFile(new URL(asset.url)).catch(()=>null):
        response?.ok()?await response.body():null;
      const sha=bytes&&crypto.createHash("sha256").update(bytes).digest("hex");
      proof.push({...asset,status,pixels,bytesMatch:sha===asset.sha});
    }finally{await tab.close();}
  }
  const expected=version==="02f5b"?4:3;
  check(proof.length===expected&&proof.every(a=>a.status===200&&a.pixels?.every(v=>v>0)&&a.bytesMatch)&&
    proof.every(a=>comparisonPanels[a.name]===a.panel)&&
    new Set(proof.map(a=>a.sha)).size===expected,"figure status, decoding and intended panel");
  return proof;
}
async function run(browser,name,base,noNetwork){
  const context=await browser.newContext({offline:noNetwork,acceptDownloads:true,viewport:{width:1280,height:900}});
  const errors=[],network=[],failures=[],checks={};
  const check=(ok,why)=>{if(!ok)failures.push(why);};
  const page=await context.newPage();
  page.on("pageerror",e=>errors.push(String(e)));
  context.on("request",r=>network.push(r.url()));
  async function test(name,fn){
    try{checks[name]=await fn();}
    catch(e){failures.push(name+": "+String(e));}
  }
  try{
    await page.goto(entry(base,noNetwork));
    const first=await wait(page,[1,0,0]);
    let importFile;
    await test("history",async()=>{
      const seq=[];
      for(const ray of axes)seq.push(await select(page,ray));
      const blocked=await select(page,"1,-4,0");
      check(blocked.assembly==="false"&&blocked.head==="NO","blocked ray must clear pose");
      seq.push(blocked);
      await page.locator("#arm").screenshot({path:path.join(output,name+"-B01-blocked.png")});
      const saved=await save(page,name+"-b01");
      importFile=saved.file;
      await page.locator("#f2ClearHeading").click();
      const clear=await wait(page,null);
      check(clear.physical===first.physical&&clear.claims===7&&clear.effective==="YES"&&clear.full==="NO",
        "B01 keeps seven independent selected claims and effective reach after clear");
      const cleared=await save(page,name+"-clear");
      const isolated=await browser.newContext({offline:noNetwork,acceptDownloads:true});
      let reopened;
      try{
        const restart=await isolated.newPage();
        await restart.goto(entry(base,noNetwork));
        await wait(restart,[1,0,0]);
        await restart.locator("#f2StudyInput").setInputFiles(cleared.file);
        reopened=await wait(restart,null).catch(()=>null);
      }finally{await isolated.close();}
      check(reopened?.claims===7&&reopened?.proof===clear.proof,"B01 cleared aggregate reopens with exact history");
      return {seq,clear,reopened};
    });
    await test("figures",()=>figures(page,context,check));
    if(!noNetwork&&!old)await test("badFigure",async()=>{
      const xy=await page.getByRole("link",{name:"XY section",exact:true}).getAttribute("href");
      const xz=await page.getByRole("link",{name:"XZ section",exact:true}).getAttribute("href");
      const bytes=await (await context.request.get(xz)).body();
      await context.route(xy,route=>route.fulfill({status:200,contentType:"image/png",body:bytes}));
      try{
        const gates=[];
        const changed=await figures(page,context,ok=>gates.push(ok));
        check(gates[0]===false&&changed[0]?.status===200&&changed[0]?.pixels&&changed[0]?.bytesMatch===false,
          "a valid but wrong XZ image cannot validate as the XY panel");
        return changed;
      }finally{await context.unroute(xy);}
    });
    await test("restore",async()=>{
      await page.locator("#f5Pin").selectOption("A01");
      const a01=await wait(page,[-1,0,0]);
      check(a01.effective==="YES"&&a01.effectiveText==="YES"&&a01.baseText==="OPEN","A01 effective and solver status are separate");
      check(Boolean(importFile),"restore control must have an actual native download");
      if(!importFile)return {a01};
      await page.locator("#f2StudyInput").setInputFiles(importFile);
      const imported=await wait(page,[1,-4,0]);
      await page.locator("#f5Swap").click();
      await page.waitForFunction(()=>window.uru02f2Lab.study().input.abc[0]==="4/5");
      await page.locator("#f5Restore").click();
      const restored=await wait(page,old?[-1,0,0]:[1,-4,0]).catch(()=>current(page));
      check(restored.physical===imported.physical&&JSON.stringify(restored.input)===JSON.stringify(imported.input)&&
        JSON.stringify(restored.view)===JSON.stringify(imported.view),"restore recovers verified externally imported B01 input, ray and view");
      return {a01,imported,restored};
    });
    if(!old)await test("effectiveReach",async()=>{
      const cases={};
      for(const namePin of ["A01","A03","A06"]){
        await page.locator("#f5Pin").selectOption(namePin);
        const point=await wait(page,[-1,0,0]);
        check(point.full==="YES"&&point.effective==="YES"&&point.strict==="OPEN"&&
          point.effectiveText==="YES"&&point.baseText==="OPEN"&&point.assembly==="true",
          namePin+" shows separately verified reach and the active admissible arm pose");
        cases[namePin]=point;
      }
      await page.locator("#arm").screenshot({path:path.join(output,name+"-A06-verified.png")});
      return cases;
    });
    if(!noNetwork&&!old)await test("delayed",async()=>{
      let release,observe;
      const held=new Promise(resolve=>{release=resolve;});
      let timer;
      const ready=new Promise((resolve,reject)=>{
        observe=resolve;timer=setTimeout(()=>reject(new Error("The delayed point was not intercepted")),15000);
      });
      const pattern="**/api/"+version+"/point";
      async function delay(route){
        if(route.request().postDataJSON()?.request?.abc?.[1]!=="1/8")return route.continue();
        const response=await route.fetch();
        observe(true);
        await held;
        await route.fulfill({response}).catch(()=>{});
      }
      await page.route(pattern,delay);
      try{
        await page.locator("#f5Pin").selectOption("A01");
        await ready;
        await page.locator("#f5Pin").selectOption("B01");
        const before=await wait(page,[1,0,0]);
        release();
        await page.evaluate(()=>new Promise(done=>requestAnimationFrame(()=>requestAnimationFrame(done))));
        const after=await current(page);
        check(before.physical===after.physical&&before.proof===after.proof&&after.input.p[0]==="7/8"&&after.assembly==="true",
          "late A01 response does not draw a stale pose or replace B01");
        return {before,after};
      }finally{clearTimeout(timer);release();await page.unroute(pattern,delay);}
    });
    if(!old)await test("w5History",async()=>{
      const input={abc:[1,1,.25],p:[1,0,0],stops:[[-14,14],[-170,170],[[-140,-100],[100,140]],[-165,165],[-165,165]],heading:[1,0,0]};
      const source={schema:"uru.02f4a.study.v2",input,policy:{assisted:false},
        view:{plane:{axis:"z",offset:0,n:27},layer:"combined",mode:"section",clip:false}};
      await page.goto(entry(base,noNetwork,{study:source}));
      const axial=await wait(page,[1,0,0]);
      const ray=["9/41","-40/41",0];
      await page.locator("#f3Tangent").click();
      const blocked=await wait(page,ray);
      await page.locator("#f2ClearHeading").click();
      const clear=await wait(page,null);
      check(axial.physical===blocked.physical&&blocked.physical===clear.physical&&blocked.head==="NO"&&
        blocked.assembly==="false"&&clear.claims===2&&clear.effective==="YES"&&clear.full==="NO",
        "W5 keeps strict reach and two selected claims through a blocked ray and clear");
      const bundle=await save(page,name+"-w5-cleared");
      const isolated=await browser.newContext({offline:noNetwork,acceptDownloads:true});
      let reopened;
      try{
        const fresh=await isolated.newPage();
        await fresh.goto(entry(base,noNetwork));
        await wait(fresh,[1,0,0]);
        await fresh.locator("#f2StudyInput").setInputFiles(bundle.file);
        reopened=await wait(fresh,null).catch(()=>null);
      }finally{await isolated.close();}
      check(reopened?.proof===clear.proof&&reopened?.claims===2,"W5 two-claim history reopens exactly");
      return {axial,blocked,clear,reopened};
    });
    if(legacyStudy)await test("allowlist",async()=>{
      const raw=JSON.parse(await fs.readFile(legacyStudy,"utf8"));
      await page.locator("#f2StudyInput").setInputFiles(legacyStudy);
      await wait(page,raw.input.heading);
      const good=await current(page);
      const rejects={};
      for(const kind of ["extra","noIndex"]){
        const modified=structuredClone(raw);
        if(kind==="extra")modified.evidence.selected_json="not a proof";
        else delete modified.atlas.index;
        const before=(await current(page)).readout;
        await page.locator("#f2StudyInput").setInputFiles({
          name:kind+".json", mimeType:"application/json",buffer:Buffer.from(JSON.stringify(modified))
        });
        await page.waitForFunction(prior=>document.querySelector("#f2StudyReadout")?.textContent!==prior,before,{timeout:3000}).catch(()=>{});
        const after=await current(page);
        rejects[kind]=after.readout;
        const refused=kind==="extra"?/Unexpected study evidence attachment/i:
          /saved atlas view does not match|invalid atlas|missing (atlas|index)|requires.*index/i;
        check(after.physical===good.physical&&after.proof===good.proof&&refused.test(after.readout),
          "typed refusal with unchanged state: "+kind);
      }
      return {good,rejects};
    });
    check(errors.length===0,"no browser errors");
    if(noNetwork)check(network.every(url=>!/^https?:/.test(url)),"disconnected browser made a network request");
  }finally{await context.close();result[name]={checks,failures,errors,network};}
}
(async()=>{
  await fs.mkdir(output,{recursive:true});
  const browser=await chromium.launch({headless:true,executablePath:process.env.PA_POINTING_CHROME,args:["--allow-file-access-from-files"]});
  try{await Promise.all([origin!=="-"&&run(browser,"live",origin,false),offline!=="-"&&run(browser,"offline",offline,true)]);}
  finally{await browser.close();await fs.writeFile(path.join(output,"lab.json"),JSON.stringify(result,null,2)+"\n");}
  const failures=Object.fromEntries(Object.entries(result).map(([k,v])=>[k,v.failures]));
  console.log(JSON.stringify(failures));
  assert(Object.values(failures).every(x=>x.length===0));
})().catch(err=>{console.error(err);process.exitCode=1;});
