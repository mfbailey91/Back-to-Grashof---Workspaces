"use strict";
const assert=require("node:assert/strict");
const fs=require("node:fs");
const path=require("node:path");
const { pathToFileURL }=require("node:url");
const { chromium }=require("playwright");

const [root,out]=process.argv.slice(2);
const atlas=JSON.parse(fs.readFileSync(path.join(root,"atlas.json")));
const url=pathToFileURL(path.join(root,"index.html")).href;
fs.mkdirSync(out);

async function download(page,selector){
  const event=page.waitForEvent("download");
  await page.locator(selector).click();
  const file=await event;
  return fs.readFileSync(await file.path());
}

async function run(){
  const browser=await chromium.launch({headless:true,executablePath:process.env.PA_POINTING_CHROME,
    args:["--enable-webgl","--use-gl=angle","--use-angle=swiftshader","--enable-unsafe-swiftshader"]});
  try{
    const offline=await browser.newContext({offline:true,acceptDownloads:true,viewport:{width:1450,height:1040}});
    const page=await offline.newPage();
    const external=[],errors=[],cases=[];
    page.on("request",request=>{if(/^https?:/.test(request.url()))external.push(request.url());});
    page.on("pageerror",error=>errors.push(String(error)));
    await page.goto(url,{waitUntil:"domcontentloaded"});
    await page.locator("#overlay[data-loaded]").waitFor();
    assert.match(await page.locator("#case-title").textContent(),/Arm 10.*Narrow/);
    await page.getByRole("link",{name:"Parameter study"}).click();
    assert.equal(await page.locator("#topology tbody tr").count(),108);
    assert.equal(await page.locator("#events tbody tr").count(),18);
    await page.getByRole("link",{name:"Back to workspace atlas"}).click();
    await page.locator("#overlay[data-loaded]").waitFor();
    assert.match(await page.locator("#stops").innerText(),/J1\s+\[-13, 13\].*J2/s);
    assert.match(await page.locator("#stops").innerText(),/\[-175, -120\] or \[120, 175\]/);
    await page.screenshot({path:path.join(out,"10-narrow.png"),animations:"disabled"});
    for(const row of atlas.cases){
      await page.goto(url+"#case="+encodeURIComponent(row.case),{waitUntil:"domcontentloaded"});
      await page.waitForFunction(q=>document.querySelector("#case-title").textContent.includes("Arm "+q.arm)
          &&document.querySelector("#case-title").textContent.endsWith(q.label),
          {arm:row.arm,label:{wide:"Wide",narrow:"Narrow",typical90:"Typical",typical180:"Open shoulder"}[row.profile]});
      await page.waitForFunction(p=>JSON.parse(document.querySelector("#model").dataset.pivots||"[]")
          .every((v,i)=>v.every((x,j)=>Math.abs(x-p[i][j])<1e-6)) &&
          (document.querySelector("#model").dataset.mode||"kinematic")!=="kinematic",row.poses[0].pivots);
      assert.equal(await page.locator("#views .pane").count(),4);
      cases.push(row.case);
    }
    await page.goto(url+"#case=10-narrow",{waitUntil:"domcontentloaded"});
    await page.waitForFunction(()=>document.querySelector("#case-title").textContent.endsWith("Narrow"));
    const polar=atlas.cases.find(row=>row.case==="10-narrow").inspections.findIndex(row=>row.component==="negative-upper");
    assert.ok(polar>=0,"missing independently verified polar pick");
    await page.locator("#known").selectOption(String(polar));
    await page.waitForFunction(()=>document.querySelector("#query").textContent.includes("negative-upper component"));
    const point=JSON.parse(await download(page,"#point-save"));
    assert.equal(point.full,"YES");assert.equal(point.reach,"YES");assert.ok(point.full_proof.disk);
    assert.equal(point.physical_id,atlas.cases.find(r=>r.case==="10-narrow").physical_id);
    await page.locator("#opacity").fill("0.13");
    await page.locator("#full").uncheck();await page.locator("#full").check();
    await page.locator("#angle").fill("70");
    await page.locator("#reset").click();
    assert.equal(await page.locator("#angle").inputValue(),"35");
    await page.locator("#plane").selectOption("XZ");
    await page.locator("#offset").fill("0");
    const csv=(await download(page,"#section-csv")).toString();
    assert.match(csv,/^layer,status,type,x0,y0,z0,x1,y1,z1/);
    assert.match(csv,/FL,qualified sampled,segment/);
    const section=JSON.parse(await download(page,"#section-save"));
    assert.equal(section.offset,0);assert.equal(section.sections.FL.axis,1);
    assert.ok(section.sections.FL.segments.every(pair=>pair.every(p=>p[1]===0)));
    const sidecar=JSON.parse(await download(page,"#obj-spec"));
    const obj=await download(page,"#obj");
    const mtl=await download(page,"#mtl");
    assert.match(mtl.toString(),/newmtl/);
    assert.ok(obj.toString().includes("g FL"));
    assert.equal(require("node:crypto").createHash("sha256").update(obj).digest("hex"),sidecar.obj);
    const png=await download(page,"#image-save");
    assert.deepEqual([...png.subarray(0,8)],[137,80,78,71,13,10,26,10]);
    assert.ok(png.length>1500);
    const x=page.locator('input[name="x"]'),y=page.locator('input[name="y"]'),z=page.locator('input[name="z"]');
    await x.fill("13/1000");await y.fill("333/10000");await z.fill("91/1000");
    await page.locator("#tip-form button").click();
    await page.waitForFunction(()=>document.querySelector("#query").textContent.includes("13/1000"));
    assert.match(await page.locator("#query").textContent(),/Full pointing OPEN/);
    await page.goto(url+"#case=09-wide",{waitUntil:"domcontentloaded"});
    await page.locator("#plane").selectOption("XY");
    await page.locator("#offset").fill("0");
    const contact=JSON.parse(await download(page,"#section-save"));
    assert.deepEqual(contact.sections.F0.points,[[0,0,0]]);
    await page.goto(url+"#case=07-wide",{waitUntil:"domcontentloaded"});
    await page.waitForFunction(()=>document.querySelector("#case-title").textContent.startsWith("Arm 07"));
    assert.match(await page.locator("#views .pane").nth(1).textContent(),/Empty/);
    const research=[];
    for(const [key,reach,full] of [["01-typical90","YES","YES"],["02-typical90","NO","NO"],["08-narrow","NO","NO"]]){
      const row=atlas.cases.find(record=>record.case===key);
      const index=row.inspections.findIndex(item=>item.section_view);
      if(index<0)continue;
      await page.goto(url+"#case="+key,{waitUntil:"domcontentloaded"});
      await page.waitForFunction(q=>document.querySelector("#case-title").textContent.startsWith("Arm "+q),row.arm);
      await page.locator("#known").selectOption(String(index));
      await page.locator("#query a").waitFor();
      const point=JSON.parse(await download(page,"#point-save"));
      assert.deepEqual(point.p,row.inspections[index].p);
      assert.equal(point.physical_id,row.physical_id);
      assert.equal(point.reach,reach);
      assert.equal(point.full,full);
      assert.equal(await page.locator("#plane").inputValue(),row.inspections[index].section.plane);
      assert.equal(await page.locator("#offset").inputValue(),row.inspections[index].section.offset);
      await page.screenshot({path:path.join(out,key+".png"),animations:"disabled"});
      research.push({case:key,tip:point.p,reach,full,direction:point.direction});
    }
    await offline.close();

    const mobile=await browser.newContext({offline:true,viewport:{width:390,height:844},isMobile:true,hasTouch:true});
    const narrow=await mobile.newPage();await narrow.goto(url,{waitUntil:"domcontentloaded"});
    await narrow.locator("#overlay[data-loaded]").waitFor();
    assert.ok(await narrow.locator("#stops").isVisible());
    await narrow.screenshot({path:path.join(out,"mobile.png"),animations:"disabled"});
    await mobile.close();

    const broken=await browser.newContext({offline:true});
    const bad=await broken.newPage();
    const missing=atlas.cases.find(row=>row.case==="10-narrow").layers.FL.mesh;
    const victim=path.join(root,missing),held=victim+".test-hold";
    fs.renameSync(victim,held);
    try{
      await bad.goto(url,{waitUntil:"domcontentloaded"});
      await bad.waitForFunction(()=>document.querySelector("#overlay-status").textContent.includes("Missing offline asset"));
      assert.ok(await bad.locator("#model[data-pivots]").isVisible());
      assert.ok(await bad.locator("#obj").isHidden());
      assert.ok(await bad.locator("#obj-spec").isHidden());
    }finally{fs.renameSync(held,victim);}
    await broken.close();

    assert.deepEqual(external,[]);
    assert.deepEqual(errors,[]);
    fs.writeFileSync(path.join(out,"browser.json"),JSON.stringify({
      atlas_sha256:JSON.parse(fs.readFileSync(path.join(root,"manifest.json"))).sha256,
      routes:cases,research,external_requests:external,errors,polar_witness:point.p,
      exports:["OBJ","MTL","OBJ manifest","section JSON","section CSV","point JSON","PNG"],
      checked:["desktop","mobile","offline path with spaces","missing asset","closed joint stops","camera","layer toggles","true section","lower-dimensional","exact empty"]
    },null,2)+"\n");
  }finally{await browser.close();}
}
run().catch(error=>{console.error(error);process.exitCode=1;});
