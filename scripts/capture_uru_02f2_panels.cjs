"use strict";
const assert=require("node:assert/strict");
const fs=require("node:fs/promises");
const path=require("node:path");
const {chromium}=require(process.env.PA_POINTING_PLAYWRIGHT||"playwright");
const [origin,out]=process.argv.slice(2);
const examples=[
  {id:"W",grades:[["YES","YES"],["NO","NO"]],axis:"x"},
  {id:"09",grades:[["NO","NO"],["YES","OPEN"]],axis:"y"},
  {id:"10",grades:[["YES","OPEN"],["NO","NO"]],axis:"z"}
];
const route="/index.html?lab=v2&family=A&workspace=limited&experiment=02f2";

async function main(){
  if(!origin||!out)throw Error("Use capture_uru_02f2_panels.cjs BASE_URL NEW_OUTPUT");
  await fs.mkdir(out,{recursive:true});
  const fixtures=JSON.parse(await fs.readFile(path.join(__dirname,"../configs/uru_02f2/studies.json"),"utf8"));
  const browser=await chromium.launch({headless:true,executablePath:process.env.PA_POINTING_CHROME});
  const context=await browser.newContext({viewport:{width:1440,height:1000},acceptDownloads:true});
  const page=await context.newPage();
  const errors=[], captures=[];
  page.on("pageerror",e=>errors.push(String(e)));
  try {
    for(const [i,example] of examples.entries()){
      for(const j of [0,1]){
        const fixture=fixtures[2*i+j];
        const axes=j===0?["x","y","z"]:[example.axis];
        for(const axis of axes){
          const study={...fixture,view:{...fixture.view,plane:{axis,offset:0,n:27}}};
          const url=new URL(route,origin);
          url.searchParams.set("study",JSON.stringify(study));
          await page.goto(url.href);
          await page.waitForFunction(ref=>{
            const s=window.uru02f2Lab?.snapshot();
            return s?.record&&s.gridState==="ready"&&(!ref||s.referenceState==="ready");
          },Boolean(study.reference),{timeout:180000,polling:100});
          const state=await page.evaluate(()=>{
            const s=window.uru02f2Lab.snapshot();
            return {abc:s.abc,p:s.p,stops:s.stops,grid:s.section.grid.grid_id,axis:s.plane.axis,
              n:s.plane.n,offset:s.plane.offset,counts:s.counts,reference:s.reference?.grid.grid_id,
              ...s.differences,pose:document.querySelector("#arm").dataset.f2WitnessId,
              point:s.record.request_id,status:s.record.status,strict:s.record.strict_status};
          });
          assert.deepEqual([state.status,state.strict],example.grades[j]);
          assert.deepEqual(state.p,study.input.p);
          assert.deepEqual(state.stops,study.input.stops);
          assert.equal(state.axis,axis);
          assert.equal(state.counts.MISSING,0);
          const name=example.id+"-"+axis+"-"+(j===0?"baseline":"edited");
          await page.locator(".workspace-panel").screenshot({path:path.join(out,name+".png"),animations:"disabled"});
          const [csv]=await Promise.all([page.waitForEvent("download"),page.locator("#downloadWorkspaceMesh").click()]);
          await csv.saveAs(path.join(out,name+".csv"));
          if(axis===example.axis) {
            await page.locator("#arm").locator("xpath=ancestor::section[contains(@class,'panel')][1]")
              .screenshot({path:path.join(out,name+"-assembly.png"),animations:"disabled"});
          }
          captures.push({name,label:fixture.label,...state});
          console.log(name,state.status,state.strict);
        }
      }
    }
    assert.deepEqual(errors,[]);
    assert.equal(captures.length,12);
    await fs.writeFile(path.join(out,"panels.json"),JSON.stringify({engine:browser.version(),captures,errors},null,2)+"\n");
    console.log("PASS: twelve isolated workspace panels, six physical configurations and per-section native CSV exports.");
  } finally {await browser.close();}
}
main().catch(e=>{console.error(e);process.exitCode=1;});

