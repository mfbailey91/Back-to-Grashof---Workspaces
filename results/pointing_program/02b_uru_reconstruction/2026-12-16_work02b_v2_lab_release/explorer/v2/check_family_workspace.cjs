"use strict";

const assert=require("node:assert/strict");
const fs=require("node:fs");
const path=require("node:path");
const vm=require("node:vm");
const {pathToFileURL,fileURLToPath}=require("node:url");
const {createHash}=require("node:crypto");

const sandbox=vm.createContext({});
for (const name of ["families_source","families_bd","families_c","families_c_map",
  "live_workspace_mesh","families_workspace"]) {
  vm.runInContext(fs.readFileSync(path.join(__dirname,name+".js"),"utf8"),sandbox,{filename:name+".js"});
}
const W=sandbox.PointingFamiliesWorkspace;
const expected={
  B:["FULL","PARTIAL","FULL","PARTIAL","FULL","NONE","FULL","FULL","PARTIAL","PARTIAL"],
  C:["FULL","PARTIAL","FULL","UNKNOWN","UNKNOWN","NONE","FULL","FULL","NONE","UNKNOWN"],
  D:["FULL","PARTIAL","FULL","FULL","FULL","NONE","FULL","FULL","PARTIAL","FULL"]
};

function checkMesh({indices,position}) {
  assert.equal(position.length%3,0);
  assert.equal(indices.length%3,0);
  assert(position.every(Number.isFinite));
  const counts=new Map();
  for (let i=0;i<indices.length;i+=3) {
    const tri=indices.slice(i,i+3);
    assert.equal(new Set(tri).size,3);
    assert(tri.every(v=>Number.isInteger(v)&&v>=0&&v<position.length/3));
    for (let j=0;j<3;j++) {
      const a=tri[j],b=tri[(j+1)%3],key=Math.min(a,b)+","+Math.max(a,b);
      counts.set(key,(counts.get(key)||0)+1);
    }
  }
  assert([...counts.values()].every(count=>count%2===0),"closed surface edge incidences");
}

function solidVolume(mesh) {
  let sum=0;
  const get=i=>mesh.position.slice(3*i,3*i+3);
  for (let j=0;j<mesh.indices.length;j+=3) {
    const [a,b,c]=Array.from(mesh.indices.slice(j,j+3),get);
    sum+=a[0]*(b[1]*c[2]-b[2]*c[1])+a[1]*(b[2]*c[0]-b[0]*c[2])+a[2]*(b[0]*c[1]-b[1]*c[0]);
  }
  return sum/6;
}

function checkNumerical() {
  for (const family of ["B","C","D"]) {
    const oracle=sandbox["PointingFamilies"+family],w=W.create(family);
    const cases=W.examples[family];
    assert.equal(cases.length,10);
    assert.equal(new Set(cases.map(e=>e.id)).size,10);
    const actual=Array.from(cases,e=>oracle.classify(e.lengths,e.p).kind);
    assert.deepEqual(actual,expected[family]);
    assert.equal(oracle.direction(cases[1].lengths,cases[1].p,cases[1].d).feasible,false);
    const lengths=cases[0].lengths;
    const direct=w.analytic(lengths),sampled=w.generate(lengths);
    assert.equal(sampled.n,41);
    for (const m of [direct.mesh.reachable,direct.mesh.full_pointing,sampled.mesh.reachable,sampled.mesh.full_pointing]) {
      checkMesh(m);
      assert(solidVolume(m)>0);
    }
    for (const [route,item] of [["analytical",direct],["sampled",sampled]]) {
      const obj=w.object(lengths,route,"combined");
      const manifest=w.manifest(lengths,route);
      assert.equal(manifest.family,family);
      assert.deepEqual(Array.from(manifest.physical_lengths),Array.from(lengths));
      assert(obj.includes("g reachable\nusemtl reachable\n"));
      assert(obj.includes("g full_pointing\nusemtl full_pointing\n"));
      assert.equal(obj.split("\nf ").length-1,Object.values(item.mesh).reduce((s,m)=>s+m.indices.length/3,0));
      if (family==="C") {
        assert(obj.includes("g unresolved\nusemtl unresolved\n"));
        assert(manifest.unresolved);
        assert(item.mesh.unresolved.indices.length);
      }
    }
    if (family==="B") {
      const volume=solidVolume(direct.mesh.full_pointing);
      const independentlySampledVolume=solidVolume(sampled.mesh.full_pointing);
      assert(Math.abs(volume-independentlySampledVolume)/volume<.12);
    }
    if (family==="C") {
      assert.equal(direct.full[0][1],.5);
      assert(direct.grid);
      const upper=4*Math.PI*.5**3/3;
      assert(Math.abs(solidVolume(direct.mesh.full_pointing)-upper)<upper*.012);
    }
    if (family==="D") {
      const equality = w.analytic(cases.find(e=>e.id==="equality").lengths);
      assert.equal(equality.mesh.full_pointing.points.length,1);
      assert(w.object(cases.find(e=>e.id==="equality").lengths,"analytical","full_pointing").includes("\np "));
      const zero = w.generate(cases.find(e=>e.id==="equality").lengths);
      assert.equal(zero.mesh.full_pointing.indices.length,0);
    }
  }
  const assetFolder=path.join(__dirname,"workspace_atlas","family_plates");
  const {assets}=JSON.parse(fs.readFileSync(path.join(assetFolder,"assets.json"),"utf8"));
  assert.equal(assets.length,12);
  for (const asset of assets) {
    const bytes=fs.readFileSync(path.join(assetFolder,asset.name));
    assert.equal(createHash("sha256").update(bytes).digest("hex"),asset.sha256);
    if (asset.name.endsWith(".png")) {
      assert.deepEqual([bytes.readUInt32BE(16),bytes.readUInt32BE(20)],[asset.width,asset.height]);
    } else {
      const pages=(bytes.toString("latin1").match(/\/Type\s*\/Page(?!s)\b/g)||[]).length;
      assert.equal(pages,asset.pages);
      assert.equal(pages,3);
    }
  }
  console.log("Verified 30 exact or certified control classes, independent Cartesian extraction, closed indexed solid surfaces, equality exports, C bounds, and 12 static assets.");
}

async function checkBrowser(out) {
  const {chromium}=require(process.env.PA_POINTING_PLAYWRIGHT || "playwright");
  const browser=await chromium.launch({headless:true,executablePath:process.env.PA_POINTING_CHROME,
    args:["--enable-unsafe-swiftshader"]});
  if (out) fs.mkdirSync(out,{recursive:true});
  try {
    const page=await browser.newPage({offline:true,acceptDownloads:true,viewport:{width:1280,height:950}});
    const errors=[],requests=[];
    page.on("pageerror",e=>errors.push(e.message));
    page.on("request",r=>requests.push(r.url()));
    const start=pathToFileURL(path.join(__dirname,"workspace_atlas","families.html"));
    for (const family of ["B","C","D"]) {
      start.searchParams.set("family",family);
      await page.goto(start.href);
      await page.waitForSelector("body[data-ready=true]");
      assert.equal(await page.locator(".case-row").count(),10);
      assert.equal(await page.locator(".view-grid canvas").count(),40);
      assert.equal(await page.locator(".sections canvas").count(),10);
      assert.equal(await page.locator('[aria-current=page]').innerText(),{
        B:"B · R–U–U",C:"C · U–U–R",D:"D · S–R–R"}[family]);
      for (const id of ["pdf-plates","png-plate-1","png-plate-2","png-sections"]) {
        const href=await page.locator("#"+id).evaluate(link=>link.href);
        assert(fs.existsSync(fileURLToPath(href)),href);
      }
      const open=new URL(await page.locator("#case-partial a").getAttribute("href"));
      assert.equal(open.searchParams.get("family"),family);
      assert.equal(open.searchParams.get("lab"),"v2");
      const canvas=page.locator("#case-full .combined canvas");
      const snapshot=()=>canvas.evaluate(el=>el.toDataURL());
      const original=await snapshot();
      await page.locator("#wire").check();
      await page.waitForFunction(prior=>document.querySelector("#case-full .combined canvas").toDataURL()!==prior,original);
      await page.selectOption("#route","sampled");
      await page.waitForFunction(()=>document.getElementById("route-status").textContent.includes("81³"));
      const analytical=original;
      assert.notEqual(await snapshot(),analytical);
      const arm=page.locator("#case-full .arm canvas");
      assert.equal(await arm.getAttribute("data-stage"),"robot");
      await page.locator("#robot").uncheck();
      await page.waitForFunction(()=>document.querySelector("#case-full .arm canvas").dataset.stage==="axes");
      await page.locator("#robot").check();
      await page.waitForFunction(()=>document.querySelector("#case-full .arm canvas").dataset.stage==="robot");
      await page.locator('[data-gallery-camera="front"]').click();
      await page.waitForFunction(()=>Number(document.getElementById("zoom").value)===1);
      await page.selectOption("#example",family==="C"?"partial":"full");
      for (const [button,ext] of [["download","obj"],["materials","mtl"],["provenance","json"]]) {
        const result=page.waitForEvent("download");
        await page.locator("#"+button).click();
        const download=await result;
        assert(download.suggestedFilename().endsWith("."+ext));
        const data=fs.readFileSync(await download.path(),"utf8");
        if (ext==="obj") assert(data.includes("# Family "+family)&&data.includes("g reachable"));
        if (ext==="json") assert.equal(JSON.parse(data).family,family);
        if (out) await download.saveAs(path.join(out,family+"-"+download.suggestedFilename()));
      }
      await page.selectOption("#route","section");
      await page.waitForFunction(()=>document.querySelector("#wire").disabled);
      await page.setViewportSize({width:380,height:820});
      assert(await page.evaluate(()=>document.documentElement.scrollWidth<=window.innerWidth));
      await page.setViewportSize({width:1280,height:950});
      await page.selectOption("#route","analytical");
      await page.waitForFunction(()=>!document.querySelector("#wire").disabled);
      if (out) await page.locator("#family-plate-1").screenshot({path:path.join(out,family+"-gallery.png")});
    }
    assert.deepEqual(errors,[]);
    assert(requests.every(url=>url.startsWith("file:")||url.startsWith("blob:")));
    console.log("Offline B, C, D galleries verified for layer controls, local links, sampled meshes, exports, and narrow layout.");
  } finally {
    await browser.close();
  }
}

checkNumerical();
if (process.argv[2]==="--browser") checkBrowser(process.argv[3]).catch(error=>{
  console.error(error);
  process.exitCode=1;
});
