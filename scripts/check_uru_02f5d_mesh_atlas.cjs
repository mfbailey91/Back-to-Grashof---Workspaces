"use strict";
const {chromium}=require("playwright");
const assert=require("node:assert/strict");
const {pathToFileURL}=require("node:url");
const fs=require("node:fs/promises");
const path=require("node:path");
const [folder,origin,output]=process.argv.slice(2);

async function snapshot(page,target){
  await page.evaluate(()=>UruWorkspace.ready());
  await page.screenshot({path:target,fullPage:true});
}

async function blood(page){
  await page.evaluate(()=>UruWorkspace.ready());
  const stats=await page.locator(".view canvas").first().evaluate(canvas=>{
    const data=canvas.getContext("2d").getImageData(0,0,canvas.width,canvas.height).data;
    let color=0;
    for(let i=0;i<data.length;i+=4)if(data[i+3] && Math.min(data[i],data[i+1],data[i+2])<245)color++;
    return color;
  });
  assert.ok(stats>120,"rendered viewport should contain colored geometry");
  return stats;
}

async function run(browser,use,viewport){
  const context=await browser.newContext({offline:use==="offline", viewport,acceptDownloads:true});
  const page=await context.newPage(), errors=[];
  page.on("pageerror", err=>errors.push(String(err)));
  const target=use==="offline"?pathToFileURL(path.join(folder,"index.html")).href:origin;
  await page.goto(target);
  await page.waitForFunction(()=>window.UruWorkspace);
  assert.deepEqual(await page.evaluate(()=>Object.values(URU_ATLAS.cohorts).sort((a,b)=>a-b)),[6,9,30]);
  assert.equal(await page.locator(".row").count(),2);
  const pixels=await blood(page);
  if(use==="offline")await snapshot(page,path.join(output,"P047-P155.png"));
  await page.getByRole("button",{name:"Quarter cut",exact:true}).click();
  await page.locator("#azimuth").evaluate(input=>{input.value="74";input.dispatchEvent(new Event("input",{bubbles:true}));});
  await page.getByRole("button",{name:"XZ",exact:true}).click();
  await page.locator("#offset").evaluate(input=>{input.value=".04";input.dispatchEvent(new Event("input",{bubbles:true}));});
  await page.locator("#overlay").check();
  assert.equal((await page.evaluate(()=>UruWorkspace.state())).cut,.04);
  await page.getByRole("button",{name:"P155 Joint-limited pointing",exact:true}).click();
  await page.locator("#tip-x").fill("-89/100");
  await page.locator("#tip-y").fill("0");
  await page.locator("#tip-z").fill("1/25");
  await page.getByRole("button",{name:"Check tip",exact:true}).click();
  await page.waitForFunction(()=>document.querySelector("#i-query").textContent.includes("76793")&&document.querySelector("#i-query").textContent.includes("NO"));
  const query=await page.locator("#i-query").textContent();
  assert.equal(await page.locator("#sections").getAttribute("target"),"_blank");
  const [download]=await Promise.all([page.waitForEvent("download"),page.getByRole("link",{name:"OBJ",exact:true}).click()]);
  const data=await fs.readFile(await download.path());
  assert.deepEqual(data,await fs.readFile(path.join(folder,"geometry/P155.obj")));
  await page.getByRole("button",{name:"Close",exact:true}).click();
  await page.locator("#mechanism").selectOption("W5-13");
  assert.equal(await page.locator(".row").count(),3);
  await page.getByRole("button",{name:"W5-13 Joint-limited pointing",exact:true}).click();
  assert.match(await page.locator("#i-facts").textContent(),/Empty set/);
  await page.getByRole("button",{name:"Close",exact:true}).click();
  await page.locator("#scale").selectOption("fit");
  await snapshot(page,path.join(output,use+"-W5-sections.png"));
  await page.getByRole("button",{name:"Shoulder pairs",exact:true}).click();
  assert.equal(await page.locator(".row").count(),2);
  const pairRows=await page.locator("#balanced-gains tbody tr").allTextContents();
  assert.deepEqual(pairRows,["1/25+9,574+12,179","1/10+7,425+13,707","1/5+3,992+15,089"]);
  await page.locator("#mechanism").selectOption("1/10");
  assert.equal(await page.locator("#balanced-gains .selected-gain").textContent(),pairRows[1]);
  await page.getByRole("button",{name:"B10-S90 Joint-limited pointing",exact:true}).click();
  await page.locator("#tip-x").fill("-1");
  await page.locator("#tip-y").fill("1/4");
  await page.locator("#tip-z").fill("0");
  await page.getByRole("button",{name:"Check tip",exact:true}).click();
  await page.waitForFunction(()=>document.querySelector("#i-query").textContent.includes("B10-S90-comparison")&&document.querySelector("#i-query").textContent.includes("NO"));
  const balancedTip=await page.locator("#i-query").textContent();
  await snapshot(page,path.join(output,use+"-balanced-query.png"));
  await page.getByRole("button",{name:"Close",exact:true}).click();
  await snapshot(page,path.join(output,use+"-balanced-gains.png"));
  await page.getByRole("button",{name:"Elbow travel",exact:true}).click();
  assert.equal(await page.locator(".row").count(),3);
  await page.locator("#mechanism").selectOption("09");
  await page.locator("#elbow").selectOption("170");
  assert.equal(await page.locator(".row").count(),1);
  assert.deepEqual(await page.evaluate(()=>UruWorkspace.rows()[0].layers.F0.dimensions),["point","sphere"]);
  await page.getByRole("button",{name:"Reset view",exact:true}).click();
  assert.equal((await page.evaluate(()=>UruWorkspace.state())).scale,"common");
  await snapshot(page,path.join(output,use+"-arm-09.png"));
  assert.deepEqual(errors,[]);
  assert.equal(await page.evaluate(()=>document.body.scrollWidth<=innerWidth),true);
  await context.close();
  return {mode:use,viewport,renderedPixels:pixels,registeredTip:query,balancedTip,pairRows,exportBytes:data.length,
    noDocumentOverflow:true,errors};
}

(async()=>{
  await fs.mkdir(output);
  const browser=await chromium.launch({headless:true,executablePath:process.env.PA_POINTING_CHROME});
  try{
    const offline=await run(browser,"offline",{width:1440,height:1000});
    const served=await run(browser,"served",{width:390,height:844});
    await fs.writeFile(path.join(output,"browser.json"),JSON.stringify({gate:"PASS",offline,served},null,2)+"\n");
  }finally{await browser.close();}
})().catch(error=>{console.error(error);process.exitCode=1;});
