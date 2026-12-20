"use strict";
const assert=require("node:assert/strict");
const fs=require("node:fs");
const path=require("node:path");
const {fileURLToPath,pathToFileURL}=require("node:url");
const {chromium}=require("playwright");
const root=path.resolve(process.argv[2]);
const artifacts=process.argv[3]?path.resolve(process.argv[3]):null;

async function inspect(){
  if(artifacts)fs.mkdirSync(artifacts,{recursive:true});
  const browser=await chromium.launch({
    headless:true,executablePath:process.env.PA_POINTING_CHROME||undefined,
    args:["--disable-background-networking","--no-first-run"],
  });
  const context=await browser.newContext({offline:true,acceptDownloads:true,viewport:{width:1470,height:1040},deviceScaleFactor:2});
  const page=await context.newPage();
  const outside=[], network=[], errors=[], requested=new Set();
  page.on("request",r=>{
    const url=new URL(r.url());
    if(url.protocol==="file:"){
      const filename=fileURLToPath(url);
      requested.add(filename);
      if(!filename.startsWith(root+path.sep))outside.push(r.url());
    }
    if(["http:","https:"].includes(url.protocol))network.push(r.url());
  });
  page.on("pageerror",err=>errors.push(String(err)));
  const state=()=>page.evaluate(()=>window.uru02f1Inspection.exportRecord());
  const sectionMarks=()=>page.evaluate(()=>window.uru02f1Inspection.sectionMarks());
  const clickAt=(mark,dx=0,dy=0)=>page.locator("#section").click({
    position:{x:mark.x+dx,y:mark.y+dy},
  });
  const edit=async width=>{
    await page.locator("#wrist").fill(String(width));
    await page.locator('#profile-form button[type="submit"], #profile-form button:not([type])').click();
    return await state();
  };
  const capture=async name=>{if(artifacts)await page.screenshot({path:path.join(artifacts,name+".png"),fullPage:true});};
  try{
    await page.goto(pathToFileURL(path.join(root,"index.html")).href);
    await page.getByRole("link",{name:"Open the 02F1 Pointing Lab"}).click();
    await page.waitForFunction(()=>Boolean(window.uru02f1Inspection));
    const header=await page.evaluate(()=>({
      publication:window.uru02f1.publication,release:window.uru02f1.release,
      n:Object.values(window.uru02f1.arms).reduce((n,a)=>n+a.pilot.length,0),
    }));
    assert.equal(header.n,2187);
    assert.equal(await page.locator(".pilot-grid canvas").count(),3);
    await capture("pilot");
    const misses=await page.locator("#pilot-misses button").count();
    if(header.publication==="verified")assert.equal(misses,8);
    for(const item of await page.locator("#pilot-misses button").all()){
      await item.click();
      assert.equal((await state()).locator.kind,"pilot");
    }
    const arm=page.locator("#arm");
    await arm.selectOption("10");await arm.selectOption("09");
    const id=["arm09-lower","arm09-gap","arm09-upper"];
    const expected=["YES","NO","YES"];
    const named=[];
    for(const pin of id){
      if(await page.locator('#pin option[value="'+pin+'"]').count()){
        await page.locator("#pin").selectOption(pin);
        const record=await state();
        assert.equal(record.locator.id,pin);
        named.push([pin,record.position_status]);
      }
    }
    if(header.publication==="verified")assert.deepEqual(named.map(x=>x[1]),expected);
    const click=[];
    if(await page.locator('#mode option[value="meridian"]:not(:disabled)').count()){
      await page.locator("#mode").selectOption("meridian");
      for(let zoom of [1,1.7]){
        await page.locator("#section-zoom").evaluate((el,value)=>{
          el.value=String(value);el.dispatchEvent(new Event("input"));
        },zoom);
        for(const [i,pin] of id.entries()){
          const marker=(await sectionMarks()).find(m=>m.id===pin);
          if(!marker)continue;
          const bounds=await page.locator("#section").evaluate(el=>({w:el.width,h:el.height,cw:el.clientWidth,ch:el.clientHeight}));
          await clickAt({x:marker.x*bounds.cw/bounds.w,y:marker.y*bounds.ch/bounds.h},zoom===1?0:.35,zoom===1?0:.3);
          const record=await state();
          assert.equal(record.locator.id,pin,"nearest displayed marker must win");
          if(header.publication==="verified")assert.equal(record.position_status,expected[i]);
          click.push([zoom,pin,record.position_status]);
        }
      }
    }
    const hasGap=await page.locator('#pin option[value="arm09-gap"]').count();
    if(hasGap){
      await page.locator("#pin").selectOption("arm09-gap");
      const original=await state();
      const widened=await edit(166);
      assert.equal(widened.position_status,"OPEN");
      assert.equal(widened.strict_status,"OPEN");
      assert.equal(widened.evidence,null);
      assert.equal(widened.chart,null);
      assert.equal(await page.locator("#receipt button").count(),0);
      const [download]=await Promise.all([page.waitForEvent("download"),page.locator("#export").click()]);
      const stored=await download.path();
      assert.deepEqual(JSON.parse(fs.readFileSync(stored)),widened);
      if(artifacts)await download.saveAs(path.join(artifacts,"edited-open.json"));
      await page.locator("#import").setInputFiles(stored);
      await page.waitForFunction(()=>/Reopened|File rejected/.test(document.querySelector("#status").textContent));
      assert.match(await page.locator("#status").textContent(),/Reopened/);
      const bad={...widened,evidence:original.evidence??{wrong:"earlier NO"}};
      await page.locator("#import").setInputFiles({name:"wrong.json",mimeType:"application/json",buffer:Buffer.from(JSON.stringify(bad))});
      await page.waitForFunction(()=>document.querySelector("#status").textContent.startsWith("File rejected"));
      const back=await edit(165);
      assert.equal(back.position_status,original.position_status);
      assert.deepEqual(back.evidence,original.evidence);
      await capture("arm09-gap");
    }
    if(await page.locator('#pin option[value="arm09-upper"]').count()){
      await page.locator("#pin").selectOption("arm09-upper");
      const rec=await state();
      const draw=await page.evaluate(()=>window.uru02f1Inspection.drawn());
      if(rec.selected){
        assert.deepEqual(draw.source,rec.selected.source);
        assert(draw.tip.every((x,k)=>Math.abs(x-rec.target[k])<1e-9));
      }else assert.equal(draw,null);
      await capture("arm09-upper");
    }
    const exercised={}, auxiliary=[];
    for(const key of ["09","10","W"]){
      await arm.selectOption(key);
      const ids=await page.locator("#pin option").evaluateAll(values=>values.map(x=>x.value).filter(Boolean));
      exercised[key]=[];
      for(const pin of ids){
        await page.locator("#pin").selectOption(pin);
        const packet=await state();
        const drawn=await page.evaluate(()=>window.uru02f1Inspection.drawn());
        assert.equal(packet.locator.id,pin);
        if(packet.selected){
          assert.deepEqual(drawn.source,packet.selected.source);
          if(packet.evidence?.schema==="uru.02f1.receipt.v1")
            assert.equal(packet.evidence.lanes.combined.witness?.witness_id,packet.selected.witness_id);
        }else assert.equal(drawn,null);
        if(packet.auxiliary_chart){
          await page.locator("#chart-view").selectOption("auxiliary");
          assert.match(await page.locator("#xs-caption").textContent(),new RegExp("Auxiliary "+packet.auxiliary_chart.relation));
          assert.deepEqual((await state()).selected,packet.selected);
          auxiliary.push(pin);
          if(pin==="arm09-gap"||pin==="w-ray-2.22")await capture(pin+"-auxiliary");
          await page.locator("#chart-view").selectOption("original");
        }
        exercised[key].push(pin);
      }
      for(const size of ["27","41"]){
        if(await page.locator("#n").isDisabled())continue;
        await page.locator("#n").selectOption(size);
        for(const plane of ["xy","xz","yz","meridian","detail"]){
          await page.locator("#mode").selectOption(plane);
          assert(await page.locator("#slice-value").textContent());
        }
      }
    }
    if(header.publication==="verified")assert.equal(Object.values(exercised).flat().length,16);
    await arm.selectOption("09");
    if(await page.locator('#pin option[value="arm09-upper"]').count()){
      await page.locator("#pin").selectOption("arm09-upper");
      const primary=await state();
      if(await page.locator("#pose option").count()>1){
        await page.locator("#pose").selectOption("1");
        const alternate=await state();
        assert.notEqual(alternate.selected.witness_id,primary.selected.witness_id);
        assert(alternate.evidence.evidence.some(v=>v.witness?.witness_id===alternate.selected.witness_id));
        assert.deepEqual(await page.evaluate(()=>window.uru02f1Inspection.drawn().source),alternate.selected.source);
        await capture("arm09-upper-alternate");
      }
    }
    const legacy=[
      ["02e","Arm 09 · 02E section","uru-02e-inspection-v1","section-data.js"],
      ["02f","02F · Joint-limit explorer","uru.02f.inspection.v1","data.js"],
      ["02f1","02F.1 · Analytical closure","uru.02f1.inspection.v1","data.js"],
    ];
    const routes={};
    for(const [milestone,link,schema,asset] of legacy){
      await page.goto(pathToFileURL(path.join(root,"lab/workspace_atlas/index.html")).href);
      await page.getByRole("link",{name:link,exact:true}).click();
      await page.waitForFunction(value=>{
        const records={
          "02e":()=>window.uru02eInspection?.request(),
          "02f":()=>window.uru02fInspection?.exportRecord(),
          "02f1":()=>window.uru02f1Inspection?.exportRecord(),
        };
        return records[value[0]]()?.schema===value[1];
      },[milestone,schema]);
      assert.equal(fileURLToPath(new URL(page.url())),path.join(root,"lab","uru_"+milestone,"index.html"));
      assert(requested.has(path.join(root,"lab","uru_"+milestone,asset)),"missing archive data request at "+milestone);
      routes[milestone]=schema;
    }
    assert.deepEqual(errors,[]);
    assert.deepEqual(network,[]);
    assert.deepEqual(outside,[]);
    console.log(JSON.stringify({status:"PASS",engine:browser.version(),...header,misses,named,click,exercised,auxiliary,routes,
      editedReceiptReopen:Boolean(hasGap),network,outside,errors}));
  }finally{await browser.close();}
}
inspect().catch(error=>{console.error(error);process.exitCode=1;});
