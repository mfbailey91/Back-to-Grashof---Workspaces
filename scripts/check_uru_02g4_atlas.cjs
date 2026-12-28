"use strict";
const assert=require("node:assert/strict");
const fs=require("node:fs");
const path=require("node:path");
const {pathToFileURL}=require("node:url");
const {chromium}=require("playwright");

const [root,out]=process.argv.slice(2);
const base=pathToFileURL(path.join(root,"index.html")).href;
const legacy=pathToFileURL(path.join(root,"mesh-atlas.html")).href;
const rows=JSON.parse(fs.readFileSync(path.join(root,"atlas.json"))).cases;
fs.mkdirSync(out);

async function download(page,id,name){
  const [file]=await Promise.all([page.waitForEvent("download",{timeout:12000}),page.locator(id).click()]);
  const raw=fs.readFileSync(await file.path());
  fs.writeFileSync(path.join(out,name),raw);
  return raw;
}
async function enter(page,p){
  for(let i=0;i<3;i++)await page.locator(`#point-form input[name="${"xyz"[i]}"]`).fill(p[i]);
  await page.locator("#point-form button").click();
}
async function openCase(page,id){
  await page.locator("#case").selectOption(id);
  await page.waitForFunction(id=>new URLSearchParams(location.hash.slice(1)).get("case")===id,id);
}
async function oldRoutes(context, watch, fallback){
  const page=watch(await context.newPage()), passed=[];
  for(const row of rows){
    await page.goto(legacy+"#case="+row.case,{waitUntil:"domcontentloaded"});
    const label={wide:"Wide",typical90:"Typical",narrow:"Narrow",typical180:"Open shoulder"}[row.profile];
    await page.waitForFunction(({wanted,title})=>{
      const p=JSON.parse(document.querySelector("#model").dataset.pivots||"null");
      return document.querySelector("#case-title").textContent===title
        &&p&&p.every((row,i)=>row.every((x,j)=>Math.abs(x-wanted[i][j])<1e-7))
        &&document.querySelector("#model").dataset.mode!=="kinematic";
    },{wanted:row.poses[0].pivots,title:"Arm "+row.arm+" · "+label});
    assert.equal(await page.locator("#views .pane").count(),4);
    if(fallback)assert.equal(await page.locator("body").getAttribute("data-renderer"),"canvas");
    passed.push(row.case);
  }
  await page.close();
  return passed;
}
async function run(){
  const browser=await chromium.launch({headless:true,executablePath:process.env.PA_POINTING_CHROME,
    args:["--enable-webgl","--use-gl=angle","--use-angle=swiftshader","--enable-unsafe-swiftshader"]});
  const errors=[],external=[],checks=[];
  const watch=page=>{
    page.on("pageerror",error=>errors.push(String(error)));
    page.on("console",message=>{if(message.type()==="error")errors.push(message.text());});
    page.on("request",request=>{if(/^https?:/.test(request.url()))external.push(request.url());});
    return page;
  };
  try{
    const context=await browser.newContext({offline:true,acceptDownloads:true,viewport:{width:1380,height:1000}});
    const page=watch(await context.newPage());
    page.setDefaultTimeout(12000);
    await page.goto(base,{waitUntil:"domcontentloaded"});
    await page.locator("#verdict[data-full=YES]").waitFor();
    assert.match(await page.locator("#verdict").innerText(),/Reach YES.*Full pointing YES/s);
    assert.match(await page.locator("#witness").innerText(),/Legal pose/);
    assert.match(await page.locator("#stops").innerText(),/J6\s*\[-360, 360\]/);
    assert.match(await page.locator("#cut-result").innerText(),/Closed singleton at t = 1\/2 · dimension 0/);
    checks.push("exact contact and checked witness");
    console.log(checks.at(-1));
    await page.screenshot({path:path.join(out,"typical-contact.png"),timeout:10000});

    const point=JSON.parse(await download(page,"#point-json","point.json"));
    assert.deepEqual(point.tip,["-1","0","8/5"]);
    assert.equal(point.full_pointing,"YES");assert.ok(point.full_certificate);
    assert.ok(point.position_witness.position_error<1e-9);
    const section=JSON.parse(await download(page,"#section-json","section.json"));
    assert.equal(section.displayed_mesh.engineering_export,false);
    assert.equal(section.analytic_cut.contacts[0].dimension,0);
    assert.deepEqual(section.analytic_cut.contacts[0].parameter,["1/2","1/2"]);
    const csv=String(await download(page,"#section-csv","section.csv")).trim().split("\n");
    assert.ok(csv[1].startsWith("CONTACT,"));
    assert.ok(csv[1].endsWith(",0,true,1/2,1/2,1/2,1/2"));
    checks.push("actual point and both section exports");

    await page.locator("#cut-choice").selectOption("3");
    assert.match(await page.locator("#cut-result").innerText(),/Closed interval.*dimension 1/s);
    assert.match(await page.locator("#section-title").innerText(),/-?3\/125000/);
    await page.locator("#diagnostic").check();
    await page.locator("#section[data-diagnostic=drawn]").waitFor();
    assert.match(await page.locator("#display-status").innerText(),/Dashed contour.*diagnostic|Dashed contour.*mesh/);
    checks.push("analytical interval and actual diagnostic wire");

    await enter(page,["-1.01","0","1.6"]);
    await page.locator("#verdict[data-full=NO][data-reach=YES]").waitFor();
    assert.match(await page.locator("#verdict").innerText(),/Verified missing heading \(1, 0, 0\)/);
    const missing=JSON.parse(await download(page,"#point-json","exclusion.json"));
    assert.equal(missing.missing_heading.proof.strict_status,"NO");
    assert.ok(missing.position_witness);
    checks.push("blocked direction distinct from legal position");

    await page.locator("#diagnostic").uncheck();
    await openCase(page,"02-narrow");
    await page.locator("#verdict[data-full=YES]").waitFor();
    assert.match(await page.locator("#section-title").innerText(),/XZ/);
    await page.locator("#offset").fill("0");await page.locator("#apply-offset").click();
    const box=await page.locator("#section").boundingBox();
    await page.mouse.click(box.x+box.width*.65,box.y+box.height*.49);
    const clicked=JSON.parse(await download(page,"#point-json","clicked.json"));
    assert.equal(clicked.physical_id,JSON.parse(fs.readFileSync(path.join(root,"research-data.json"))).cases[1].physical_id);
    assert.equal(clicked.tip[1],"0");
    assert.notDeepEqual(clicked.tip,["6/5","0","0"]);
    checks.push("canvas click reenters exact shoulder coordinates");

    await openCase(page,"10-narrow");
    await page.locator("#verdict[data-full=OPEN][data-reach=YES]").waitFor();
    assert.match(await page.locator("#verdict").innerText(),/Negative-sheet/);
    assert.ok(Number(await page.locator("#section").getAttribute("data-open-pixels"))>0);
    await page.screenshot({path:path.join(out,"narrow-open.png"),timeout:10000});
    const opened=JSON.parse(await download(page,"#point-json","open.json"));
    assert.equal(opened.full_pointing,"OPEN");assert.equal(opened.full_certificate,null);
    checks.push("explicit OPEN beside a legal position witness");
    await page.getByRole("link",{name:"Open this mechanism in the mesh atlas"}).click();
    await page.locator("#case-title").waitFor();
    assert.match(await page.locator("#case-title").innerText(),/Arm 10.*Narrow/);
    checks.push("legacy atlas navigation");
    console.log(checks.at(-1));

    const normal=await oldRoutes(context,watch,false);
    await context.close();
    const fallback=await browser.newContext({offline:true,viewport:{width:760,height:800}});
    await fallback.addInitScript(()=>{
      const get=HTMLCanvasElement.prototype.getContext;
      HTMLCanvasElement.prototype.getContext=function(kind,...rest){
        return String(kind).toLowerCase().includes("webgl")?null:get.call(this,kind,...rest);
      };
    });
    const alternate=watch(await fallback.newPage());
    await alternate.goto(base,{waitUntil:"domcontentloaded"});
    await alternate.locator("#verdict[data-full=YES]").waitFor();
    await alternate.screenshot({path:path.join(out,"fallback.png"),timeout:10000});
    await alternate.close();
    const fallbackRoutes=await oldRoutes(fallback,watch,true);
    await fallback.close();
    assert.deepEqual(errors,[]);assert.deepEqual(external,[]);
    fs.writeFileSync(path.join(out,"browser.json"),JSON.stringify({status:"PASS",checks,normal_routes:normal,
      fallback_routes:fallbackRoutes,errors,external_attempts:external})+"\n");
  }finally{await browser.close();}
}
run().catch(error=>{console.error(error);process.exitCode=1;});
