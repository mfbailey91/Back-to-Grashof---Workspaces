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
  const page=watch(await context.newPage()), passed=[],empty=[];
  page.setDefaultTimeout(18000);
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
    if(row.layers.FL.qualification==="exact-empty"){
      for(const tip of [["0.123457","0.001","0.001"],["-0.231737","0.109731","0.997261"]]){
        const form=page.locator("#tip-form");
        for(let i=0;i<3;i++)await form.locator(`input[name="${"xyz"[i]}"]`).fill(tip[i]);
        await form.locator("button").click();
        const query=page.locator("#query");
        await page.waitForFunction(tip=>document.querySelector("#query").textContent.startsWith("("+tip.join(", ")+")"),tip);
        assert.match(await query.innerText(),/Full pointing NO.*verified empty FL/);
      }
      empty.push(row.case);
    }
    passed.push(row.case);
  }
  await page.close();
  return {passed,empty};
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
    page.setDefaultTimeout(24000);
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
    assert.match(await page.locator("#display-status").innerText(),/Dashed contour.*JS/);
    checks.push("analytical interval and actual diagnostic wire");

    await enter(page,["-1.01","0","1.6"]);
    await page.locator("#verdict[data-full=NO][data-reach=YES]").waitFor();
    assert.match(await page.locator("#verdict").innerText(),/Verified missing heading \(1, 0, 0\)/);
    const missing=JSON.parse(await download(page,"#point-json","exclusion.json"));
    assert.equal(missing.missing_heading.proof.strict_status,"NO");
    assert.ok(missing.position_witness);
    checks.push("blocked direction distinct from legal position");
    await enter(page,["-0.99","0.2","1.6"]);
    await page.locator("#verdict[data-full=NO][data-reach=YES]").waitFor();
    assert.equal(JSON.parse(await download(page,"#point-json","true-gap.json")).missing_heading.proof.strict_status,"NO");
    await page.locator("#cut-choice").selectOption("5");
    assert.match(await page.locator("#section-title").innerText(),/XY.*8\/5/);
    assert.equal(await page.locator("#cut-result li").count(),2);
    await page.locator("#section[data-diagnostic=drawn]").waitFor();
    await download(page,"#section-json","paired-js.json");
    await download(page,"#section-csv","paired.csv");
    await page.locator("#wire").selectOption("OBJ");
    await page.waitForFunction(()=>document.querySelector("#display-status").textContent.includes("OBJ"));
    assert.equal(JSON.parse(await download(page,"#section-json","paired-obj.json")).displayed_mesh.format,"OBJ");
    await page.locator("#cut-choice").selectOption("6");
    assert.equal(await page.locator("#cut-result li").count(),1);
    await enter(page,["-0.98175","0.20872","1.6"]);
    await page.locator("#verdict[data-full=YES][data-reach=YES]").waitFor();
    const continuous=JSON.parse(await download(page,"#point-json","false-gap.json"));
    assert.ok(continuous.full_certificate && continuous.position_witness);
    await page.locator("#section[data-diagnostic=drawn]").waitFor();
    await page.screenshot({path:path.join(out,"paired-false-gap.png"),timeout:15000});
    if(await page.locator("#variant").isEnabled()){
      await page.locator("#variant").selectOption("refined");
      await page.waitForFunction(()=>document.querySelector("#display-status").textContent.includes("OBJ · 02G.5 RL"));
      await download(page,"#section-json","refined-obj.json");
      await page.locator("#wire").selectOption("JS");
      await page.waitForFunction(()=>document.querySelector("#display-status").textContent.includes("JS · 02G.5 RL"));
      await download(page,"#section-json","refined-js.json");
      await page.screenshot({path:path.join(out,"refined-arm02.png"),timeout:15000});
    }
    await page.locator("#contacts").uncheck();
    await page.locator("#trace").uncheck();
    await page.locator("#contacts").check();
    await page.locator("#trace").check();
    checks.push("paired physical lines, controls and both numerical wires");
    const outer=[
      ["outer",["3","0","0"],"YES"],["outer-side",["0","3","0"],"YES"],
      ["outer-vertical",["0","0","3"],"YES"],["outer-oblique",["9/5","0","12/5"],"YES"],
      ["outer-interior",["2.999999","0","0"],"YES"],["outer-exterior",["3.000001","0","0"],"NO"],
      ["outer-rear",["-3","0","0"],"NO"]
    ];
    for(const [name,xyz,reach] of outer){
      await enter(page,xyz);
      await page.locator(`#verdict[data-full=NO][data-reach=${reach}]`).waitFor();
      const found=JSON.parse(await download(page,"#point-json",name+".json"));
      assert.equal(Boolean(found.position_witness),reach==="YES");
      assert.equal(found.full_certificate,null);
    }
    checks.push("exact outer contacts and radial perturbations");

    await page.locator("#diagnostic").uncheck();
    await page.locator("#plane").selectOption("XZ");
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
    await enter(page,["-0.23","0","0"]);
    await page.locator("#verdict[data-full=NO][data-reach=YES]").waitFor();
    assert.match(await page.locator("#verdict").innerText(),/Verified missing heading \(-1, 0, 0\).*wrist radius 0.18/);
    const inner=JSON.parse(await download(page,"#point-json","inner.json"));
    assert.equal(inner.missing_heading.proof.strict_status,"NO");
    assert.ok(inner.position_witness);
    checks.push("Narrow folded-radius exclusion with same-tip legal position");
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
    assert.deepEqual(normal.empty,fallbackRoutes.empty);
    assert.deepEqual(errors,[]);assert.deepEqual(external,[]);
    fs.writeFileSync(path.join(out,"browser.json"),JSON.stringify({status:"PASS",checks,normal_routes:normal.passed,
      fallback_routes:fallbackRoutes.passed,exact_empty:normal.empty,errors,external_attempts:external})+"\n");
  }finally{await browser.close();}
}
run().catch(error=>{console.error(error);process.exitCode=1;});
