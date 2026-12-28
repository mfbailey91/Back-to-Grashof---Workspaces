"use strict";
const assert=require("node:assert/strict");
const fs=require("node:fs");
const path=require("node:path");
const {createHash}=require("node:crypto");
const {pathToFileURL}=require("node:url");
const {chromium}=require("playwright");

const [root,out]=process.argv.slice(2);
const load=name=>JSON.parse(fs.readFileSync(path.join(root,name)));
const atlas=load("atlas.json"),url=pathToFileURL(path.join(root,"index.html")).href;
const slug=caseId=>url+"#case="+encodeURIComponent(caseId);
const rowBy=id=>atlas.cases.find(row=>row.case===id);
const digest=bytes=>createHash("sha256").update(bytes).digest("hex");
const screenshotFiles=["arm10.png","comparison.png","mobile.png"];
fs.mkdirSync(out);
fs.mkdirSync(path.join(out,"downloaded"));
const stored={};

async function downloaded(page,selector,name){
  await page.bringToFront();
  let file;
  for(let retry=0;retry<3&&!file;retry++){
    const receipt=page.waitForEvent("download",{timeout:7000}).catch(()=>null);
    await page.locator(selector).click();
    file=await receipt;
  }
  assert.ok(file,"download absent for "+selector+" at "+page.url());
  const bytes=fs.readFileSync(await file.path());
  if(name){
    fs.writeFileSync(path.join(out,"downloaded",name),bytes);
    stored[name]=digest(bytes);
  }
  return bytes;
}
async function json(page,selector,name){return JSON.parse(await downloaded(page,selector,name));}

async function open(page,row){
  if(page.url()===slug(row.case))await page.reload({waitUntil:"domcontentloaded"});
  else await page.goto(slug(row.case),{waitUntil:"domcontentloaded"});
  await page.waitForFunction(q=>document.querySelector("#case-title").textContent.includes("Arm "+q.arm)
    &&document.querySelector("#case-title").textContent.endsWith(q.label),
    {arm:row.arm,label:{wide:"Wide",narrow:"Narrow",typical90:"Typical",typical180:"Open shoulder"}[row.profile]});
  await page.waitForFunction(p=>{
    const a=JSON.parse(document.querySelector("#model").dataset.pivots||"[]");
    return a.length===p.length&&a.every((v,i)=>v.every((x,j)=>Math.abs(x-p[i][j])<1e-6)) &&
      (document.querySelector("#model").dataset.mode||"kinematic")!=="kinematic";
  },row.poses[0].pivots);
  assert.equal(await page.locator("#views .pane").count(),4);
}
function index(row,test){
  const number=row.inspections.findIndex(test);
  assert.ok(number>=0,"missing physical regression in "+row.case);
  return String(number);
}
async function choose(page,row,test){
  await page.locator("#known").selectOption(index(row,test));
  await page.locator("#point-save:enabled").waitFor();
}
async function typed(page,p){
  for(let i=0;i<3;i++)await page.locator('input[name="'+["x","y","z"][i]+'"]').fill(p[i]);
  await page.locator("#tip-form button").click();
}

async function run(){
  const browser=await chromium.launch({headless:true,executablePath:process.env.PA_POINTING_CHROME,
    args:["--enable-webgl","--use-gl=angle","--use-angle=swiftshader","--enable-unsafe-swiftshader"]});
  const errors=[],external=[],routes=[],fallbackRoutes=[],checked=[];
  const listen=page=>{
    page.on("request",r=>{if(/^https?:/.test(r.url()))external.push(r.url());});
    page.on("pageerror",e=>errors.push(String(e)));
    return page;
  };
  const record=name=>checked.push(name);
  try{
    const normal=await browser.newContext({offline:true,acceptDownloads:true,viewport:{width:1450,height:1040}});
    const page=listen(await normal.newPage());
    await page.goto(url,{waitUntil:"domcontentloaded"});
    await page.locator("#overlay[data-loaded]").waitFor();
    assert.match(await page.locator("#case-title").textContent(),/Arm 10.*Narrow/);
    assert.match(await page.locator("#stops").innerText(),/J1\s+\[-13, 13\].*J2/s);
    assert.match(await page.locator("#stops").innerText(),/J6\s+\[-360, 360\]/);
    assert.equal(await page.locator("#diagnostic").isChecked(),false);
    await page.screenshot({path:path.join(out,"arm10.png"),animations:"disabled"});
    await page.locator("#diagnostic").check();
    assert.equal(await page.locator("#diagnostic").isChecked(),true);
    record("diagnostic opt-in");

    await page.getByRole("link",{name:"Parameter study"}).click();
    assert.equal(await page.locator("#topology tbody tr").count(),108);
    assert.equal(await page.locator("#events tbody tr").count(),18);
    await page.locator("#filter").fill("no-such-profile");
    assert.equal(await page.locator("#topology tbody tr:visible").count(),0);
    await page.getByRole("link",{name:"Back to workspace atlas"}).click();
    await page.getByRole("link",{name:"Section plates"}).click();
    assert.equal(await page.locator('a[href*="#case="]').count(),40+Object.keys(atlas.cases.filter(r=>r.comparison)).length);
    await page.getByRole("link",{name:"Back to workspace atlas"}).click();
    record("five atlas views");

    for(const row of atlas.cases){await open(page,row);routes.push(row.case);}
    const fallback=await browser.newContext({offline:true,viewport:{width:1000,height:800}});
    await fallback.addInitScript(()=>{
      const original=HTMLCanvasElement.prototype.getContext;
      HTMLCanvasElement.prototype.getContext=function(kind,...rest){
        if(String(kind).toLowerCase().includes("webgl"))return null;
        return original.call(this,kind,...rest);
      };
    });
    const alternate=listen(await fallback.newPage());
    for(const row of atlas.cases){
      await open(alternate,row);
      assert.equal(await alternate.locator("body").getAttribute("data-renderer"),"canvas");
      fallbackRoutes.push(row.case);
    }
    await fallback.close();
    record("normal and fallback 40-route articulation");

    for(const id of ["01-narrow","03-narrow","04-narrow","05-narrow"]){
      const row=rowBy(id);
      await open(page,row);
      for(const [ray,direction] of [[[1,0,0],"YES"],[[-1,0,0],"YES"],[[0,1,0],"NO"]]){
        await choose(page,row,item=>item.p.every(x=>x==="0")&&JSON.stringify(item.ray)===JSON.stringify(ray));
        await page.waitForFunction(({ray,direction})=>document.querySelector("#query").textContent.includes(
          "Reach YES · Full pointing NO · Ray ("+ray.join(", ")+") "+direction),{ray,direction});
      }
    }
    record("origin direction isolation");

    const arm=rowBy("10-narrow");
    for(const [row,p] of [[arm,["0.83911","0","0"]],[rowBy("01-typical90"),["-1.275","-0.8625","-0.9"]]]){
      await open(page,row);await typed(page,p);
      const v=await json(page,"#point-save");
      assert.deepEqual([v.reach,v.full,v.direction],["YES","YES","OPEN"]);
      assert.ok(v.full_proof);assert.equal(v.heading_proof,null);
    }
    record("exact coordinate reentry");
    await open(page,arm);
    await choose(page,arm,item=>item.component==="positive");
    assert.ok(Number(await page.locator("#joints input").nth(2).inputValue())>0);
    await page.locator("#pose").selectOption("witness1");
    const second=await json(page,"#point-save","point.json");
    assert.ok(second.pose.q_deg[2]<0);
    assert.equal(second.pose.kind,"verified-witness");
    assert.ok(Math.abs(second.pose.q_deg[2]+149.508711)<0.01);
    assert.equal(arm.physical_id,second.physical_id);
    assert.deepEqual(["83911/100000","0","0"],second.p);
    record("negative elbow export");
    await choose(page,arm,item=>item.component==="negative-upper");
    const polar=await json(page,"#point-save");
    assert.ok(polar.full_proof.disk);

    for(const [id,center] of [["02-narrow",1.06565],["06-narrow",1.33127],["10-narrow",0.83911]]){
      const row=rowBy(id);
      await open(page,row);
      await page.locator("#plane").selectOption("orbit");
      await page.locator("#component").selectOption(index(row,p=>p.component==="positive"));
      await page.locator("#center-feature").click();
      assert.equal(await page.locator("#plane").inputValue(),"YZ");
      assert.ok(Math.abs(Number(await page.locator("#offset").inputValue())-center)<1e-6);
      const cut=await json(page,"#section-save");
      assert.ok(cut.sections.FL.geometry.segments.length>0);
    }
    record("centered material cut");

    await open(page,arm);
    await page.locator("#first-cut").click();
    assert.equal(await page.locator("#plane").inputValue(),"XY");
    assert.equal(Number(await page.locator("#offset").inputValue()),1.4);
    await page.waitForFunction(()=>document.querySelector("#comparison-figure").complete&&document.querySelector("#comparison-figure").naturalWidth>0);
    await page.screenshot({path:path.join(out,"comparison.png"),animations:"disabled"});
    const section=await json(page,"#section-save","section.json");
    assert.equal(section.offset,1.4);
    assert.equal(section.physical_id,arm.physical_id);
    assert.equal(section.sections.FL.qualification,"partial");
    const csv=(await downloaded(page,"#section-csv","section.csv")).toString();
    assert.match(csv,/FL,diagnostic,partial,/);
    record("analytical comparison");

    const specification=await json(page,"#obj-spec","workspace.json");
    const obj=await downloaded(page,"#obj","workspace.obj");
    assert.equal(digest(obj),specification.obj);
    assert.doesNotMatch(obj.toString(),/^g (RL|FL)$/m);
    const mtl=await downloaded(page,"#mtl","workspace.mtl");
    assert.equal(digest(mtl),specification.mtl);
    const glb=await downloaded(page,"#glb","arm.glb");
    assert.equal(glb.subarray(0,4).toString(),"glTF");
    const png=await downloaded(page,"#image-save","section.png");
    assert.deepEqual([...png.subarray(0,8)],[137,80,78,71,13,10,26,10]);
    await typed(page,["13/1000","333/10000","91/1000"]);
    const unknown=await json(page,"#point-save");
    assert.equal(unknown.full,"OPEN");
    record("unknown tip");

    const tangent=await browser.newContext({offline:true,acceptDownloads:true,viewport:{width:1150,height:930}});
    const tangentPage=listen(await tangent.newPage());
    await open(tangentPage,rowBy("09-wide"));
    for(const [plane,axis] of [["YZ",0],["XZ",1],["XY",2]]){
      await tangentPage.locator("#plane").selectOption(plane);
      for(const offset of ["1.5","-1.5"]){
        await tangentPage.locator("#offset").fill(offset);
        const result=await json(tangentPage,"#section-save");
        const point=[0,0,0];point[axis]=Number(offset);
        assert.deepEqual(result.sections.F0.geometry.points,[point]);
        assert.equal(result.sections.F0.dimension,0);
      }
    }
    await tangentPage.locator("#offset").fill("0");
    assert.ok((await json(tangentPage,"#section-save")).sections.F0.geometry.points.some(p=>p.every(x=>x===0)));
    await tangent.close();
    record("tangent point");

    const mobile=await browser.newContext({offline:true,viewport:{width:390,height:844},isMobile:true,hasTouch:true});
    const small=listen(await mobile.newPage());await small.goto(url,{waitUntil:"domcontentloaded"});
    await small.locator("#overlay[data-loaded]").waitFor();
    assert.ok(await small.locator("#stops").isVisible());
    await small.screenshot({path:path.join(out,"mobile.png"),animations:"disabled"});
    await mobile.close();
    record("mobile");

    const broken=await browser.newContext({offline:true,acceptDownloads:true});
    const bad=listen(await broken.newPage());
    const victim=path.join(root,arm.layers.R0.mesh),held=victim+".test-hold";
    fs.renameSync(victim,held);
    try{
      await bad.goto(url,{waitUntil:"domcontentloaded"});
      await bad.locator("#overlay[data-loaded]").waitFor();
      await bad.locator("#plane").selectOption("XY");
      const cut=await json(bad,"#section-save");
      assert.deepEqual([cut.sections.R0.availability,cut.sections.R0.geometry],["unavailable",null]);
      const csv2=(await downloaded(bad,"#section-csv")).toString();
      assert.match(csv2,/R0,unavailable,analytic,/);
      assert.ok(await bad.locator("#obj").isHidden());
    }finally{fs.renameSync(held,victim);}
    await broken.close();await normal.close();
    record("missing layer export status");
    assert.deepEqual(external,[]);assert.deepEqual(errors,[]);
    fs.writeFileSync(path.join(out,"downloaded.json"),JSON.stringify(stored,null,2)+"\n");
    fs.writeFileSync(path.join(out,"browser.json"),JSON.stringify({
      atlas_sha256:load("manifest.json").sha256,physical_id:arm.physical_id,
      routes,fallback_routes:fallbackRoutes,polar_witness:polar.p,errors,external_requests:external,
      exports:["OBJ","MTL","OBJ manifest","section JSON","section CSV","point JSON","PNG","GLB"],
      screenshots:screenshotFiles,checked
    },null,2)+"\n");
  }finally{await browser.close();}
}
run().catch(error=>{console.error(error);process.exitCode=1;});
