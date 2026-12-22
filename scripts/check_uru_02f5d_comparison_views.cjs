"use strict";
const assert=require("node:assert/strict");
const crypto=require("node:crypto");
const fs=require("node:fs");
const path=require("node:path");
const {pathToFileURL}=require("node:url");
const {chromium}=require("playwright");

const [atlas, comparison, output]=process.argv.slice(2);
const saved=JSON.parse(fs.readFileSync(comparison));
const expected={};
for(const r of saved.rows) (expected[r.abc[2]]??=[]).push(r);
fs.mkdirSync(output,{recursive:true});

async function check(page, url, prefix) {
  await page.goto(url);
  await page.locator('button[data-group="balanced"]').click();
  const results=[];
  for(const [length, rows] of Object.entries(expected)){
    await page.locator("#mechanism").selectOption(length);
    const canvasIds=rows.map(r=>r.id+" Joint-limited pointing");
    await page.locator("#reset").click();
    async function hashes(){
      await page.evaluate(async()=>{await new Promise(requestAnimationFrame); await UruWorkspace.ready();});
      const data=[];
      for(const name of canvasIds){
        const value=await page.getByRole("button",{name,exact:true}).locator("canvas").evaluate(c=>c.toDataURL());
        data.push(crypto.createHash("sha256").update(value).digest("hex"));
      }
      return data;
    }
    const actual=await page.evaluate(()=>UruWorkspace.rows().map(({id,abc,stops,registered_windows})=>({id,abc,stops,registered_windows})));
    assert.deepEqual(actual.map(x=>x.id),rows.map(r=>r.id));
    for(const [i,r] of rows.entries()){
      assert.deepEqual(actual[i].abc,r.abc);
      assert.deepEqual(actual[i].stops.slice(0,5),r.stops);
      assert.equal(actual[i].registered_windows[0].proof,r.grid_sha256);
      assert.equal(actual[i].registered_windows[0].centers,89**3);
    }
    const orbit=await hashes();
    await page.locator("#azimuth").fill("71");
    const rotated=await hashes();
    assert.ok(rotated.every((h,i)=>h!==orbit[i]),"camera moved both panes");
    await page.getByRole("button",{name:"Quarter cut"}).click();
    const quarter=await hashes();
    assert.ok(quarter.every((h,i)=>h!==rotated[i]),"quarter cut moved both panes");
    await page.getByRole("button",{name:"XY",exact:true}).click();
    await page.locator("#offset").fill("0.15");
    const section=await hashes();
    await page.locator("#overlay").check();
    const overlay=await hashes();
    assert.ok(overlay.every((h,i)=>h!==section[i]),"translucent reach changed both full-pointing panes");
    await page.screenshot({path:path.join(output,prefix+"-"+rows[0].id.slice(0,3)+".png")});
    const gainLabels=await page.locator("main").innerText();
    const gainNumbers=Object.values(saved.pairs[rows[0].id]).map(n=>String(n).replace(/\B(?=(\d{3})+(?!\d))/g,","));
    const gainShown=gainNumbers.every(n=>gainLabels.includes(n));
    const queries=[];
    for(const [i,name] of canvasIds.entries()){
      await page.getByRole("button",{name,exact:true}).click();
      await page.locator("#tip-x").fill("-1");
      await page.locator("#tip-y").fill("1/5");
      await page.locator("#tip-z").fill("0");
      await page.getByRole("button",{name:"Check tip"}).click();
      await page.waitForFunction(()=>document.getElementById("i-query").textContent.includes("verified center"));
      const query=await page.locator("#i-query").innerText();
      assert.ok(query.includes(rows[i].grid+" ["));
      assert.ok(query.includes(rows[i].grid_sha256));
      if(length==="1/10")assert.ok(query.includes(i===0?" · NO · ":" · YES · "));
      const link=page.getByRole("link",{name:"Sections JSON"});
      const sections=await link.getAttribute("href");
      assert.equal(await link.getAttribute("target"),"_blank");
      const content=JSON.parse(fs.readFileSync(path.join(atlas,sections),"utf-8"));
      assert.equal(content.profile,rows[i].id);
      assert.equal(content.units,"shoulder-frame model length");
      const obj=page.getByRole("link",{name:"OBJ",exact:true});
      const asset=await obj.getAttribute("href");
      const [download]=await Promise.all([page.waitForEvent("download"),obj.click()]);
      assert.deepEqual(fs.readFileSync(await download.path()),fs.readFileSync(path.join(atlas,asset)));
      queries.push(query);
      await page.getByRole("button",{name:"Close"}).click();
    }
    results.push({tool:length,ids:actual.map(r=>r.id),grades:queries,orbit,rotated,quarter,section,overlay,
      gains:saved.pairs[rows[0].id],gainShown});
  }
  return results;
}

(async()=>{
  const browser=await chromium.launch({headless:true,executablePath:process.env.PA_POINTING_CHROME});
  try{
    const context=await browser.newContext({offline:true,acceptDownloads:true,viewport:{width:1450,height:1000}});
    const page=await context.newPage();
    const rows=await check(page,pathToFileURL(path.join(atlas,"index.html")).href,"offline");
    const report={gate:rows.every(row=>row.gainShown)?"PASS":"PARTIAL_MISSING_GAIN_LABELS",offline:rows};
    fs.writeFileSync(path.join(output,"balanced-browser.json"),JSON.stringify(report,null,2)+"\n");
    console.log(report.gate,rows.map(row=>row.ids.join("/")).join(" "));
    assert.equal(report.gate,"PASS");
  }finally{await browser.close();}
})().catch(error=>{console.error(error);process.exitCode=1;});
