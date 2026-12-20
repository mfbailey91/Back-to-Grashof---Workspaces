"use strict";
const assert = require("node:assert/strict");
const fs = require("node:fs/promises");
const path = require("node:path");
const {chromium} = require(process.env.PA_POINTING_PLAYWRIGHT || "playwright");
const [origin, out, expected] = process.argv.slice(2);
const baseline=[[-60,60],[-135,120],[15,145],[-165,165],[-165,165]];
const cases=[
  ["q1-45",0,[-45,45]],["q1-59",0,[-59,59]],["q1-75",0,[-75,75]],
  ["q2-90",1,[-90,90]],["q3-15-100",2,[15,100]],["q4-89",3,[-89,89]],
  ["q4-90",3,[-90,90]],["q5-60",4,[-60,60]]
];

function selectors(j) {
  return j===3?["#f2WristLower","#f2WristUpper"]:["#f2Q"+(j+1)+"Lower","#f2Q"+(j+1)+"Upper"];
}

async function main(){
  if(!origin||!out||!expected)throw new Error("usage: check_uru_02f2_s2.cjs BASE_URL NEW_OUTPUT EXPECTED_W_SECTIONS");
  await fs.mkdir(out,{recursive:true});
  const browser=await chromium.launch({headless:true,executablePath:process.env.PA_POINTING_CHROME,
    args:["--disable-background-networking","--no-first-run"]});
  const ctx=await browser.newContext({viewport:{width:1440,height:900},deviceScaleFactor:1,acceptDownloads:true});
  const page=await ctx.newPage();
  const errors=[],outside=[];
  const base=new URL(origin);
  page.on("pageerror",error=>errors.push(String(error)));
  page.on("request",r=>{const u=new URL(r.url());if(/^https?:$/.test(u.protocol)&&u.origin!==base.origin)outside.push(u.href);});
  const observed=()=>page.evaluate(()=>window.uru02f2Lab.snapshot());
  const completed=async(revision, plane=true)=>{
    await page.waitForFunction(({revision,plane})=>{
      const state=window.uru02f2Lab?.snapshot();
      return state?.revision>revision&&state.record&&(!plane||state.section?.complete);
    },{revision,plane},{timeout:240000});
    return await observed();
  };
  const change=async(i,range)=>{
    const [lower,upper]=selectors(i);
    await page.locator(lower).fill(String(range[0]));
    await page.locator(upper).fill(String(range[1]));
  };
  const apply=()=>page.locator("#f2ApplyProfile").click();
  const poseFiles=[];
  const savePoint=async(name)=>{
    const file=path.join(out,name+".json");
    const [download]=await Promise.all([page.waitForEvent("download"),page.locator("#f2PinReceipt").click()]);
    await download.saveAs(file);
    poseFiles.push(file);
  };
  const results={};
  const rect=()=>page.locator("#workspace").evaluate(el=>[el.clientWidth,el.clientHeight]);
  const close=(a,b)=>assert.deepEqual(a,b);
  function collect(name,state){
    assert.equal(state.section.rows.length,729);
    assert.equal(state.section.grid.total,729);
    assert.equal(state.section.grid.axis,"x");
    assert.equal(Number(state.section.grid.offset),0);
    assert.equal(state.counts.OUTSIDE_IDEAL,152);
    assert.equal(state.counts.MISSING,0);
    assert.equal(state.counts.CONFLICT,0);
    assert.equal(new Set(state.section.rows.map(v=>v.index)).size,729);
    results[name]={stops:state.stops,p:state.p,counts:state.counts,differences:state.differences,
      status:state.record.status,strict:state.record.strict_status,request:state.record.request_id,
      rows:state.section.rows.map(row=>({index:row.index,p:row.p,state:row.status,strict:row.strict_status,
        method:row.method,physical:row.request_id,proof:row.evidence_hash}))};
  }
  try{
    const url=new URL("/index.html?lab=v2&family=A&workspace=limited&experiment=02f2",base);
    await page.goto(url.href);
    let anchor=await completed(-1);
    close(anchor.p,[0,.5,1]);
    close(anchor.stops,baseline);
    collect("released",anchor);
    await savePoint("released-point");
    for(const [name,i,range] of cases){
      close(anchor.stops,baseline);
      const selected=anchor.p;
      await change(i,range);
      assert.equal((await observed()).record,null,"the draft retained earlier position evidence");
      assert.equal(await page.locator("#downloadWorkspaceMesh").isDisabled(),true);
      assert.equal(await page.locator("#f2PinReceipt").isDisabled(),true);
      let want=selected;
      if(i===1){
        const [w,h]=await rect(), scale=Math.min(w,h)*.46/(2.25*1.12);
        await page.locator("#workspace").click({position:{x:w/2-.5*scale,y:h/2-scale}});
        want=[0,-.5,1];
        close((await observed()).p,want);
        close(await Promise.all(selectors(i).map(s=>page.locator(s).inputValue())),range.map(String));
        assert.equal((await observed()).record,null);
      }
      await apply();
      let state=await completed(anchor.revision);
      close(state.p,want);
      state.stops.forEach((s,j)=>{
        if(i===j)close(s.map(Number),range);
        else close(s,baseline[j]);
      });
      collect(name,state);
      await savePoint(name+"-point");
      if(i===1 || i===4) await page.screenshot({path:path.join(out,name+".png"),fullPage:true,animations:"disabled"});
      await page.locator("#f2ResetProfile").click();
      anchor=await completed(state.revision);
      close(anchor.stops,baseline);
      close(anchor.p,want);
    }

    await fs.writeFile(path.join(out,"s2-captured-sections.json"),JSON.stringify(results)+"\n");
    // Independently compare the resulting per-index physical answers only
    // after all variants have been exercised and their results written.
    const reference=JSON.parse(await fs.readFile(expected,"utf8"));
    const discrepancies=[];
    assert.equal(Object.keys(reference).length,9);
    for(const [name,result] of Object.entries(results)){
      assert.equal(reference[name].length,result.rows.length);
      for(const row of result.rows){
        const old=reference[name][row.index];
        if(row.state!==old.state||row.strict!==old.strict)discrepancies.push({name,index:row.index,p:row.p,
          expected:[old.state,old.strict],actual:[row.state,row.strict],methods:[old.method,row.method]});
      }
    }
    await fs.writeFile(path.join(out,"s2-section-score.json"),JSON.stringify({
      status:discrepancies.length?"HELD":"PASS",compared:6561,discrepancies},null,2)+"\n");
    assert.deepEqual(discrepancies,[]);
    await page.locator("#f2Q5Enable").uncheck();
    await apply();
    let free=await completed(anchor.revision,false);
    assert.equal(free.stops[4],null);
    close(free.p,anchor.p);
    await page.locator('[data-f2-restore="4"]').click();
    await apply();
    let restored=await completed(free.revision,false);
    close(restored.stops.map(x=>x?.map(Number)),baseline);
    await change(3,[360,370]);
    await page.locator('[data-f2-lock="3"]').click();
    await apply();
    let locked=await completed(restored.revision,false);
    close(locked.stops[3].map(Number),[360,360]);
    await savePoint("q4-locked-360");
    await change(3,[0,0]);
    await apply();
    let locked0=await completed(locked.revision,false);
    close(locked0.stops[3].map(Number),[0,0]);
    assert.notEqual(locked0.record.profile_id,locked.record.profile_id);
    await savePoint("q4-locked-0");
    await change(3,[170,190]);
    await apply();
    let seam=await completed(locked0.revision,false);
    close(seam.stops[3].map(Number),[170,190]);
    await savePoint("q4-lifted-seam");
    await change(3,[20,10]);
    await apply();
    await page.waitForFunction(()=>/order|lower|revers|invalid/i.test(document.querySelector("#workread").textContent));
    const rejected=await observed();
    assert.equal(rejected.revision,seam.revision);
    assert.equal(rejected.record,null);
    assert.equal(await page.locator("#f2PinReceipt").isDisabled(),true);
    assert.deepEqual(errors,[]);
    assert.deepEqual(outside,[]);
    await fs.writeFile(path.join(out,"s2-browser.json"),JSON.stringify({status:"PASS",engine:browser.version(),
      sections:Object.fromEntries(Object.entries(results).map(([key,r])=>[key,{stops:r.stops,p:r.p,
        counts:r.counts,status:r.status,strict:r.strict}])),checkedCenters:6561,
      draftPointPreserved:true,freeRestored:true,lockedTurns:{q4zero:locked0.record.profile_id,
        q4turn:locked.record.profile_id},liftedSeam:seam.stops[3],invalidRejected:true,poseFiles,errors},null,2)+"\n");
    console.log("PASS: all five physical controls, nine W section profiles, point pick during shoulder edit, free/lock, lifted seam and invalid range.");
  }finally{await browser.close();}
}
main().catch(error=>{console.error(error);process.exitCode=1;});