"use strict";
const assert=require("node:assert/strict");
const fs=require("node:fs/promises");
const path=require("node:path");
const {chromium}=require(process.env.PA_POINTING_PLAYWRIGHT||"playwright");
const [origin,output]=process.argv.slice(2);

async function main(){
  await fs.mkdir(output,{recursive:true});
  const browser=await chromium.launch({headless:true,executablePath:process.env.PA_POINTING_CHROME});
  const context=await browser.newContext({viewport:{width:1440,height:920},acceptDownloads:true});
  const page=await context.newPage(),errors=[],network=[],records={};
  page.on("pageerror",e=>errors.push(String(e)));
  page.on("request",r=>{const p=new URL(r.url());if(p.pathname.startsWith("/api/"))network.push({route:p.pathname,body:r.postDataJSON()});});
  const capture=name=>page.screenshot({path:path.join(output,name+".png"),animations:"disabled",fullPage:true});
  const read=()=>page.evaluate(()=>{
    const s=uru02f2Lab.snapshot(), f=uru02f3Lab.snapshot(), shown=uru02f2Lab.presentation();
    return {target:s.p,stops:s.stops,ray:s.heading,point:s.record.status,position_id:s.record.request_id,
      heading:s.headingRecord?.heading??null,full:f.full,circle:f.circle,branch:f.branch,map:f.map,headingState:s.headingState,
      pose:{kind:shown.kind,witness:shown.witness?.witness_id,elbow:shown.witness?.elbow_sign,source:shown.witness?.source},
      arm:document.querySelector("#arm").dataset.f2Assembly, cam:pointingLab.getView().cam,
      label:document.querySelector("#workspaceFullEvidence").textContent,
      selectedLabel:document.querySelector("#workspaceHeadingEvidence").textContent};
  });
  async function expectState(full, heading, elbow){
    await page.waitForFunction(({full,heading})=>{
      const s=window.uru02f2Lab?.snapshot(),f=window.uru02f3Lab?.snapshot();
      if(s?.record?.status!=="YES"||f?.full?.status!==full)return false;
      if(heading===null)return s.heading===null&&s.headingRecord===null;
      if(s.headingRecord?.heading?.strict_status!==heading)return false;
      return document.querySelector("#arm")?.dataset.f2Assembly===(heading==="YES"?"true":"false");
    },{full,heading},{timeout:35000});
    const row=await read();
    assert.deepEqual(row.target,[1,0,0]);
    if(elbow!==undefined)assert.equal(row.pose.elbow,elbow);
    if(heading==="NO")assert.equal(row.pose.kind,"unavailable");
    if(heading==="YES")assert.equal(row.pose.kind,"heading-witness");
    return row;
  }
  async function plane(angle, verdict, contact){
    await page.evaluate(deg=>pointingLab.setSweep(deg,90),angle);
    await page.waitForFunction(({angle,verdict})=>{
      const s=window.uru02f3Lab?.snapshot().circle;
      return s?.azimuth_degrees===String(angle)&&s.trace_status===verdict;
    },{angle,verdict},{timeout:35000});
    const s=await read();
    assert.equal(s.circle.contacts.length,contact);
    return s;
  }
  async function yaw(width){
    await page.locator("#f2Q1Lower").fill(String(-width));
    await page.locator("#f2Q1Upper").fill(String(width));
    await page.locator("#f2ApplyProfile").click();
  }
  async function download(id,name){
    const [file]=await Promise.all([page.waitForEvent("download"),page.locator(id).click()]);
    const destination=path.join(output,name);
    await file.saveAs(destination);
    return {destination,contents:JSON.parse(await fs.readFile(destination,"utf8"))};
  }
  try{
    await page.goto(new URL("/index.html?lab=v2&family=A&workspace=limited&experiment=02f3",origin).href);
    records.union=await expectState("YES","YES");
    await capture("01-w5-union-full");
    await page.locator("#f3Positive").click();
    records.positiveX=await expectState("NO","YES",1);
    await page.locator("#f3DPlus").click();
    records.positiveBlocked=await expectState("NO","NO");
    assert.deepEqual(records.positiveBlocked.heading.exact_ray.squares,["-9/64","0","55/64"]);
    await page.locator("#f3Map").click();
    await page.waitForFunction(()=>Boolean(uru02f3Lab.snapshot().map?.certificate),null,{timeout:35000});
    records.positiveMap=(await read()).map;
    await capture("02-w5-positive-exclusion");
    await page.locator("#f3Both").click();
    records.unionRecovered=await expectState("YES","YES",-1);
    assert.deepEqual(records.unionRecovered.ray,records.positiveBlocked.ray);
    await capture("03-w5-union-recovers-negative");
    const selectedId=records.unionRecovered.position_id,fullId=records.unionRecovered.full.calculation_id;
    await page.locator("#f3Branch").selectOption("negative");
    await page.waitForFunction(()=>Boolean(uru02f3Lab.snapshot().map),null,{timeout:35000});
    const inspected=await read();
    assert.equal(inspected.position_id,selectedId);
    assert.equal(inspected.full.calculation_id,fullId);
    assert.equal(inspected.full.status,"YES");
    await page.locator("#f3Branch").selectOption("union");
    await page.locator("#f3Negative").click();
    records.negativeAllows=await expectState("NO","YES",-1);
    await page.locator("#f3DMinus").click();
    records.negativeBlocked=await expectState("NO","NO");
    assert.deepEqual(records.negativeBlocked.heading.exact_ray.squares,["-9/64","0","-55/64"]);
    await capture("04-w5-negative-exclusion");
    await page.locator("#f3Both").click();
    records.recoveredPositive=await expectState("YES","YES",1);
    const saved=await download("#f2ExportStudy","w5-negative-z-selected.study.json");
    assert.equal(saved.contents.schema,"uru.02f3a.study.v1");
    assert.equal(JSON.parse(saved.contents.evidence.sphere_json).status,"YES");
    assert.deepEqual(saved.contents.input.heading.squares,["-9/64","0","-55/64"]);
    await page.locator("#f2StudyInput").setInputFiles(saved.destination);
    await page.waitForFunction(()=>/reopened with the same/i.test(document.querySelector("#f2StudyReadout")?.textContent));
    assert.equal((await expectState("YES","YES",1)).pose.witness,records.recoveredPositive.pose.witness);
    await page.locator("#f3PlusX").click();
    const wide=await expectState("YES","YES");
    await yaw(14);
    records.narrow=await expectState("NO","YES");
    assert.deepEqual(records.narrow.pose.source,wide.pose.source);
    assert.deepEqual(records.narrow.cam,wide.cam);
    assert.equal(records.narrow.stops[0][1],14);
    await capture("05-w5-narrow-fixed-pose");
    await page.locator("#f3Tangent").click();
    records.tangent=await expectState("NO","NO");
    assert.deepEqual(records.tangent.heading.exact_ray.squares,["81/1681","-1600/1681","0"]);
    await page.locator("#f2UndoProfile").click();
    records.restored=await expectState("YES","YES");
    assert.equal(records.restored.full.calculation_id,wide.full.calculation_id);
    await page.locator("#f3Control").selectOption("Wfree");
    await expectState("YES","YES");
    records.freeWideX=await plane(0,"FULL",0);
    records.freeWideY=await plane(90,"FULL",0);
    await yaw(14);
    await page.waitForFunction(()=>uru02f3Lab.snapshot().full?.status==="NO");
    records.freeNarrowX=await plane(0,"FULL",0);
    await capture("06-wfree-xz-full");
    records.freeNarrowY=await plane(90,"PARTIAL",4);
    assert.equal(records.freeNarrowY.circle.excluded_intervals.length,2);
    assert.equal(records.freeNarrowY.circle.open_intervals.length,0);
    assert.ok(records.freeNarrowY.circle.contacts.every(c=>c.status==="YES"&&c.exact));
    await capture("07-wfree-yz-closed-contacts");
    const exported=await download("#f3Export","wfree-yz-direction-evidence.json");
    assert.equal(exported.contents.circle.sha256,records.freeNarrowY.circle.sha256);
    assert.equal(exported.contents.full.status,"NO");
    assert.equal(exported.contents.circle.contacts.length,4);
    assert.equal(JSON.parse(exported.contents.checked.circle_json).sha256,records.freeNarrowY.circle.sha256);
    const cv=page.locator("#sphere"),rect=await cv.boundingBox();
    await cv.click({position:{x:rect.width/2,y:rect.height*.51}});
    await page.waitForFunction(()=>uru02f2Lab.snapshot().headingState==="ready"&&Array.isArray(uru02f2Lab.snapshot().heading));
    records.clicked=await read();
    assert.equal(records.clicked.heading.physical_id,records.clicked.position_id);
    await page.locator("#f2ClearHeading").click();
    records.cleared=await expectState("NO",null);
    assert.match(records.cleared.selectedLabel,/No heading selected/);
    assert.ok(!network.some(p=>p.route.endsWith("/grid")));
    assert.deepEqual(errors,[]);
    await fs.writeFile(path.join(output,"browser.json"),JSON.stringify({gate:"PASS",engine:browser.version(),records,network},null,2));
    console.log("PASS: original V2 fixed tip, both exact elbow obstructions, union pose, 15→14→undo, two exact circles, map view and study download");
  }catch(error){
    const state=await read().catch(()=>null);
    await fs.writeFile(path.join(output,"failure.json"),JSON.stringify({state,network,errors},null,2));
    throw error;
  }finally{await browser.close();}
}
main().catch(e=>{console.error(e);process.exitCode=1;});
