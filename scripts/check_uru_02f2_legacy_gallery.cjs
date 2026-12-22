"use strict";
const assert=require("node:assert/strict");
const fs=require("node:fs/promises");
const path=require("node:path");
const {pathToFileURL}=require("node:url");
const {chromium}=require("playwright");
const [lab,output]=process.argv.slice(2);
const artifact=pathToFileURL(path.join(lab,"workspace_atlas/index.html")).href;
const close=(actual,expected)=>actual.forEach((value,i)=>assert.ok(Math.abs(value-expected[i])<=1e-10));
async function main(){
  const browser=await chromium.launch({executablePath:process.env.PA_POINTING_CHROME,headless:true});
  const context=await browser.newContext({offline:true,viewport:{width:1440,height:900},deviceScaleFactor:1});
  const page=await context.newPage();
  const errors=[],requests=[];
  page.on("pageerror",e=>errors.push(String(e)));page.on("request",r=>requests.push(r.url()));
  try {
    await page.goto(artifact);
    await page.waitForSelector("body[data-ready=true]");
    assert.equal(await page.locator(".case-row").count(),10);
    assert.equal(await page.locator(".view-grid canvas").count(),40);
    assert.equal(await page.locator(".sections canvas").count(),10);
    const rows=[];
    for(let i=1;i<=10;i++){
      const id=String(i).padStart(2,"0");
      await page.locator("#example").selectOption(id);
      const current=await page.evaluate(id=>{
        const href=document.querySelector("#open-lab").href;
        const url=new URL(href);
        const query=UruRequest.fromSearch(url.search);
        const source=WorkspaceGalleryData.cases.find(r=>r.id===id);
        const fk=PointingMath.sourceFK(...source.lengths,source.pose.joint_angles);
        return {query,href,expected:{P:fk.P,d:fk.d,lengths:source.lengths},
          solved:PointingMath.pose(...query.lengths,query.target,query.direction),
          flat:["target","direction","example"].map(key=>url.searchParams.has(key))};
      },id);
      assert.equal(current.query.geometry_id,id);
      assert.equal(current.flat.some(Boolean),false);
      assert.equal(current.solved.valid,true);
      close(current.query.target,current.expected.P);
      close(current.query.direction,current.expected.d);
      close(current.query.lengths,current.expected.lengths);
      close(current.solved.P,current.expected.P);
      close(current.solved.d,current.expected.d);
      rows.push({arm:id,...current.query,href:current.href});
    }
    await page.getByRole("link",{name:"Open this query in the lab",exact:true}).click();
    await page.waitForFunction(()=>!!window.pointingLab?.getState);
    const rendered=await page.evaluate(()=>({point:pointingLab.getPointing(),state:pointingLab.getState(),
      query:UruRequest.fromSearch(location.search)}));
    close(rendered.point.target,rendered.query.target);
    close(rendered.point.direction,rendered.query.direction);
    close([rendered.state.a,rendered.state.b,rendered.state.c],rendered.query.lengths);
    assert.equal(rendered.query.geometry_id,"10");
    assert.deepEqual(errors,[]);
    assert.equal(requests.some(url=>/^https?:/.test(url)),false);
    await fs.writeFile(output,JSON.stringify({status:"PASS",engine:browser.version(),rows,opened:rendered.query,errors},null,2)+"\n");
    console.log("PASS: all ten gallery queries preserved by the current request envelope, and actual Lab handoff verified.");
  }finally{await browser.close();}
}
main().catch(error=>{console.error(error);process.exitCode=1;});
