"use strict";
const assert=require("node:assert/strict");
const fs=require("node:fs/promises");
const path=require("node:path");
const {chromium}=require(process.env.PA_POINTING_PLAYWRIGHT||"playwright");
const [origin,out]=process.argv.slice(2);
const base="/index.html?lab=v2&family=A&workspace=limited&experiment=02f2&example=W&target=1,0,0";
const profile=yaw=>[[-yaw,yaw],null,[80,140],null,null];

async function main() {
  if(!origin||!out)throw Error("Use check_uru_02f2_s5.cjs BASE_URL NEW_OUTPUT");
  await fs.mkdir(out,{recursive:true});
  const browser=await chromium.launch({headless:true,executablePath:process.env.PA_POINTING_CHROME});
  const page=await browser.newPage({viewport:{width:1440,height:900},acceptDownloads:true});
  const errors=[],queries=[];
  page.on("pageerror",e=>errors.push(String(e)));
  page.on("request",r=>{
    const route=new URL(r.url()).pathname;
    if(route.startsWith("/api/02f2/"))queries.push({route,body:r.postDataJSON()});
  });
  const read=()=>page.evaluate(()=>{
    const s=window.uru02f2Lab.snapshot();
    return {p:s.p,stops:s.stops,revision:s.revision,record:s.record,heading:s.heading,
      currentHeading:s.headingRecord?.heading,counts:s.counts,section:s.section?.grid?.grid_id,
      selection:s.selection};
  });
  const capture=async name=>page.screenshot({path:path.join(out,name+".png"),fullPage:true,animations:"disabled"});
  const waitCoverage=(value,after=-1)=>page.waitForFunction(({value,after})=>{
    const state=window.uru02f2Lab?.snapshot();
    return state?.revision>after&&state.record?.status==="YES"&&state.record.full_pointing.status===value&&state.gridState==="ready";
  },{value,after},{timeout:150000});
  const waitHeading=status=>page.waitForFunction(status=>{
    const state=window.uru02f2Lab?.snapshot();
    return state?.headingState==="ready"&&state.headingRecord?.heading?.status===status;
  },status,{timeout:60000});
  const receipt=async name=>{
    const [result]=await Promise.all([page.waitForEvent("download"),page.locator("#f2PinReceipt").click()]);
    await result.saveAs(path.join(out,name+".json"));
  };
  const gridCalls=()=>queries.filter(q=>q.route.endsWith("/grid")).length;
  try {
    const config=new URL(base,origin);
    config.searchParams.set("stops",JSON.stringify(profile(15)));
    await page.goto(config.href);
    await waitCoverage("YES");
    const wide=await read();
    assert.deepEqual(wide.p,[1,0,0]);
    assert.equal(await page.locator("#arm").getAttribute("data-f2-assembly"),"true");
    await capture("01-wide-coverage");
    await page.locator("#f2Q1Lower").fill("-14");
    await page.locator("#f2Q1Upper").fill("14");
    await page.locator("#f2ApplyProfile").click();
    await waitCoverage("NO",wide.revision);
    const narrow=await read();
    assert.equal(narrow.record.status,"YES");
    assert.deepEqual(narrow.p,[1,0,0]);
    assert.equal(await page.locator("#arm").getAttribute("data-f2-assembly"),"true");
    await receipt("02-narrow-position");
    const baselineGrid=gridCalls();
    for(const [i,value] of ["1","0","0"].entries())await page.locator("#f2Heading"+"XYZ"[i]).fill(value);
    await page.locator("#f2CheckHeading").click();
    await waitHeading("YES");
    const legal=await read();
    assert.equal(legal.record.request_id,narrow.record.request_id);
    assert.equal(legal.section,narrow.section);
    assert.deepEqual(legal.counts,narrow.counts);
    assert.equal(gridCalls(),baselineGrid);
    assert.equal(await page.locator("#workspaceHeadingEvidence").getAttribute("data-f2-status"),"YES");
    assert.equal(await page.locator("#workspaceFullEvidence").getAttribute("data-f2-status"),"NO");
    await capture("03-legal-heading");
    const missing=page.locator("#f2UseMissingDirection");
    await missing.click();
    await waitHeading("NO");
    const blocked=await read();
    assert.equal(blocked.record.request_id,narrow.record.request_id);
    assert.deepEqual(blocked.p,narrow.p);
    assert.deepEqual(blocked.counts,narrow.counts);
    assert.equal(blocked.section,narrow.section);
    assert.equal(gridCalls(),baselineGrid);
    assert.equal(await page.locator("#workspaceHeadingEvidence").getAttribute("data-f2-status"),"NO");
    const number=value=>{
      const parts=String(value).split("/").map(Number);
      return parts[0]/(parts[1]??1);
    };
    assert.ok(blocked.heading.every((value,i)=>Math.abs(number(value)-[.25,-Math.sqrt(15)/4,0][i])<1e-14));
    await capture("04-blocked-heading");
    const rational=["9/41","-40/41","0"];
    for(const [i,value] of rational.entries())await page.locator("#f2Heading"+"XYZ"[i]).fill(value);
    await page.locator("#f2CheckHeading").click();
    await waitHeading("NO");
    const independent=await read();
    assert.deepEqual(independent.heading.map(number),[9/41,-40/41,0]);
    assert.equal(independent.record.request_id,narrow.record.request_id);
    assert.equal(gridCalls(),baselineGrid);
    const chart=await page.locator("#f2SignedChart").count();
    assert.equal(chart,1);
    assert.equal(await page.locator("#f2PoseIntervals").count(),1);
    assert.deepEqual(errors,[]);
    await fs.writeFile(path.join(out,"s5-browser.json"),JSON.stringify({status:"PASS",engine:browser.version(),
      wide,narrow,legal,blocked,independent,gridCalls:baselineGrid,errors},null,2)+"\n");
    console.log("PASS: position remains checked, universal coverage changes with yaw, legal/blocked headings do not touch grid, exact missing direction shown.");
  }finally{await browser.close();}
}
main().catch(e=>{console.error(e);process.exitCode=1;});

