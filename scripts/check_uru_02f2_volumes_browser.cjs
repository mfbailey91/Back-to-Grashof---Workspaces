"use strict";
const assert=require("node:assert/strict");
const fs=require("node:fs/promises");
const path=require("node:path");
const {chromium}=require(process.env.PA_POINTING_PLAYWRIGHT||"playwright");
const [origin,out]=process.argv.slice(2);
const edited=process.argv[4]==="edited";
const known={
  "09":{p:[-.35826923076923073,-.47769230769230764,.17913461538461536],counts:[[7187,3208],[25208,10929]]},
  "10":{p:[1.3764856629687632,-2.399637607348719,1.0875148128250753],counts:[[4529,5865],[15938,20198]]},
  W:{p:[0,.5,1],counts:[[5995,4400],[20941,15196]]}
};
const comparisons={
  "09":{lower:"#f2Q2Lower",upper:"#f2Q2Upper",interval:["-135","122"],n:[27],
    pin:"YES",strict:"OPEN",gains:[62],lost:[0],open:[2],reach:[7249],excluded:[3144]},
  "10":{lower:"#f2Q1Lower",upper:"#f2Q1Upper",interval:["-59","59"],n:[27],
    pin:"NO",strict:"NO",gains:[0],lost:[34],open:[0],reach:[4495],excluded:[5899]},
  W:{lower:"#f2WristLower",upper:"#f2WristUpper",interval:["-89","89"],n:[27,41],
    pin:"NO",strict:"NO",gains:[0,0],lost:[36,8],open:[0,0],reach:[5959,20933],excluded:[4436,15204]}
};
const lab="/index.html?lab=v2&family=A&workspace=limited&experiment=02f2";
const requestId=page=>page.evaluate(()=>window.uru02f2Lab.snapshot().record.request_id);
const raster=page=>page.locator("#workspace").evaluate(canvas=>canvas.toDataURL());
const center=page=>page.locator("#f2TableCenter").textContent();
const done=(page,n,xyz)=>page.waitForFunction(({n,xyz})=>{
  const s=window.uru02f2Lab?.snapshot();
  return s?.record&&s.gridState==="ready"&&s.plane.axis==="volume"&&s.plane.n===n&&
    JSON.stringify(s.p)===JSON.stringify(xyz);
},{n,xyz},{timeout:120000,polling:100});

async function check(context, arm, {p,counts}){
  const page=await context.newPage();
  const errors=[], responseJobs=[];
  page.on("pageerror",error=>errors.push(String(error)));
  page.on("response",r=>{
    if(new URL(r.url()).pathname!=="/api/02f2/grid")return;
    const body=r.request().postDataJSON();
    if(body.axis==="volume") responseJobs.push({body,ok:r.ok(),reply:r.json()});
  });
  const press=async(id,action)=>page.locator(id)[action]();
  async function provedSource(n,stops){
    const match=responseJobs.filter(item=>item.body.n===n&&
      JSON.stringify(item.body.stops.map(j=>j?.map(Number)??null))===JSON.stringify(stops.map(j=>j?.map(Number)??null)));
    assert.ok(match.length,"no matching registered volume responses were observed");
    for(const item of match){
      assert.equal(item.ok,true);
      assert.equal((await item.reply).source,"sealed-grid");
    }
    return "sealed-grid";
  }
  try{
    const url=new URL(lab,origin);
    url.searchParams.set("example",arm);
    url.searchParams.set("target",p.join(","));
    await page.goto(url.href);
    await page.waitForFunction(()=>window.uru02f2Lab?.snapshot().record,null,{timeout:120000});
    await page.locator("#f2Display").selectOption("volume");
    await done(page,27,p);
    const runs=[];
    const pin=await requestId(page);
    for(const [i,n] of [27,41].entries()){
      if(n===41){
        await page.locator("#f2Resolution").selectOption("41");
        await done(page,n,p);
      }
      const row=await page.evaluate(()=>{const s=window.uru02f2Lab.snapshot();return {
        grid:s.section.grid,counts:s.counts,source:s.section.source,p:s.p,
        witness:s.record.witness?.witness_id,request:s.record.request_id,
        indices:s.section.rows.map(x=>x.index) };});
      row.source=await provedSource(n,row.grid.stops);
      assert.equal(row.grid.total,n**3);
      assert.deepEqual([row.counts.YES,row.counts.NO],counts[i]);
      assert.equal(Object.values(row.counts).reduce((a,b)=>a+b,0),n**3);
      assert.equal(row.counts.MISSING+row.counts.OPEN+row.counts.CONFLICT,0);
      assert.equal(row.indices.length,n**3);
      row.indices.forEach((index,j)=>assert.equal(index,j));
      assert.equal(row.request,pin);
      row.nearest=await center(page);
      const ext="viewport-"+arm+"-"+n+".png";
      await page.locator("#workspace").scrollIntoViewIfNeeded();
      await page.screenshot({path:path.join(out,ext),animations:"disabled"});
      delete row.indices;
      runs.push(row);
    }
    assert.notEqual(runs[0].nearest,runs[1].nearest);
    const before=await raster(page);
    await page.locator("#f2Clip").check();
    await page.locator("#f2Plane").selectOption("z");
    await page.locator("#f2Offset").fill("0.125");
    await page.locator("#f2Offset").dispatchEvent("change");
    const clipped=await raster(page);
    assert.notEqual(clipped,before);
    assert.equal(await requestId(page),pin);
    await page.locator("#workspaceGroup").selectOption("reachable");
    const reachable=await raster(page);
    assert.notEqual(reachable,clipped);
    const specimen=await page.evaluate(()=>{
      const current=window.uru02f2Lab.snapshot();
      const row=current.section.rows.find(row=>row.status==="YES");
      return {index:row.index,p:row.p};
    });
    const index=page.locator("#f2CenterIndex");
    await index.fill(String(specimen.index));
    await press("#f2UseCenter","click");
    await page.waitForFunction(target=>{
      const s=window.uru02f2Lab.snapshot();
      return s?.record?.status==="YES"&&JSON.stringify(s.p)===JSON.stringify(target);
    },specimen.p,{timeout:120000});
    assert.equal(await page.locator("#f2TableStatus").textContent(),"YES");
    assert.equal(await page.locator("#arm").getAttribute("data-f2-assembly"),"true");
    await page.screenshot({path:path.join(out,"inspection-"+arm+".png"),fullPage:true,animations:"disabled"});
    const changes=[];
    if(edited){
      const compare=comparisons[arm];
      const recovery=new URL(lab,origin);
      recovery.searchParams.set("example",arm);
      recovery.searchParams.set("target",p.join(","));
      await page.goto(recovery.href);
      await page.waitForFunction(()=>window.uru02f2Lab?.snapshot().record,null,{timeout:120000});
      await page.locator("#f2Display").selectOption("volume");
      const anchor=await requestId(page);
      for(const [i,n] of compare.n.entries()){
        await page.locator("#f2Resolution").selectOption(String(n));
        await done(page,n,p);
        const baseline=await page.evaluate(()=>window.uru02f2Lab.snapshot().counts);
        await page.locator(compare.lower).fill(compare.interval[0]);
        await page.locator(compare.upper).fill(compare.interval[1]);
        await page.locator("#f2ApplyProfile").click();
        await done(page,n,p);
        const observed=await page.evaluate(()=>{
          const s=window.uru02f2Lab.snapshot();
          const {gains,lost,unresolved,comparable}=s.differences;
          return {counts:s.counts,source:s.section.source,pin:s.record.status,strict:s.record.strict_status,
            request:s.record.request_id,
            gains,lost,unresolved,comparable,xyz:s.p,profile:s.stops};
        });
        observed.source=await provedSource(n,observed.profile);
        assert.equal(observed.comparable,true);
        assert.equal(observed.pin,compare.pin);
        assert.equal(observed.strict,compare.strict);
        assert.notEqual(observed.request,anchor);
        assert.equal(observed.gains.length,compare.gains[i]);
        assert.equal(observed.lost.length,compare.lost[i]);
        assert.equal(observed.counts.YES,compare.reach[i]);
        assert.equal(observed.counts.NO,compare.excluded[i]);
        assert.equal(observed.counts.OPEN,compare.open[i]);
        assert.deepEqual(observed.xyz,p);
        await page.locator("#workspaceGroup").selectOption(compare.lost[i]?"removed":"combined");
        await page.locator("#workspace").scrollIntoViewIfNeeded();
        await page.screenshot({path:path.join(out,"edited-"+arm+"-"+n+".png"),animations:"disabled"});
        changes.push({n,baseline,...observed});
        await page.locator("#f2ResetProfile").click();
        await done(page,n,p);
        assert.equal(await requestId(page),anchor);
      }
    }
    assert.deepEqual(errors,[]);
    return {arm,runs,changes,lookup:specimen,clippedCanvasChanged:true,
      serverChunks:responseJobs.length,errors};
  }finally{await page.close();}
}

async function main(){
  if(!origin||!out)throw Error("Use check_uru_02f2_volumes_browser.cjs BASE_URL NEW_OUTPUT");
  await fs.mkdir(out,{recursive:true});
  const browser=await chromium.launch({headless:true,executablePath:process.env.PA_POINTING_CHROME});
  const context=await browser.newContext({viewport:{width:1440,height:900}});
  try{
    const results=[];
    for(const [arm,value] of Object.entries(known)){
      try{results.push({status:"fulfilled",value:await check(context,arm,value)});}
      catch(reason){results.push({status:"rejected",reason});console.error(reason);}
      console.log("Arm "+arm+" "+results.at(-1).status);
    }
    await fs.writeFile(path.join(out,"six-volumes-browser.json"),JSON.stringify({
      engine:browser.version(),results:results.map(r=>r.status==="fulfilled"?r.value:{error:String(r.reason)})
    },null,2)+"\n");
    for(const result of results) if(result.status==="rejected")throw result.reason;
    assert.equal(results.flatMap(r=>r.value.runs).reduce((sum,r)=>sum+r.grid.total,0),265812);
    console.log("PASS: all six sealed volumes rendered in native views, exact point holds between resolutions, cutaway and layer work, and exact center lookup verified.");
  }finally{await browser.close();}
}
main().catch(error=>{console.error(error);process.exitCode=1;});

