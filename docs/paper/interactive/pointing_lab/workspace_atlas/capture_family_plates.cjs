/* Local Chromium capture of the offline family workspace comparison galleries. */
"use strict";
const assert=require("node:assert/strict");
const fs=require("node:fs/promises");
const path=require("node:path");
const {createHash}=require("node:crypto");
const {pathToFileURL}=require("node:url");
const {chromium}=require(process.env.PA_POINTING_PLAYWRIGHT || "playwright");
const selection=process.argv[3] || "BCD";
const families={BCD:["B","C","D"],FG:["F","G"]}[selection];
if (!families) throw new Error("Usage: node capture_family_plates.cjs [OUTPUT_DIR] [BCD|FG]");
const folder=selection==="FG"?"family_plates_six":"family_plates";
const output=path.resolve(process.argv[2] || path.join(__dirname,folder));
const digest=buffer=>createHash("sha256").update(buffer).digest("hex");

async function run() {
  await fs.mkdir(output,{recursive:true});
  const browser=await chromium.launch({headless:true,executablePath:process.env.PA_POINTING_CHROME,
    args:["--enable-unsafe-swiftshader"]});
  const assets=[];
  try {
    const page=await browser.newPage({offline:true,deviceScaleFactor:2,viewport:{width:1000,height:1100}});
    const requests=[],errors=[];
    page.on("request",request=>requests.push(request.url()));
    page.on("pageerror",error=>errors.push(error.message));
    page.on("requestfailed",request=>errors.push(request.url()));
    const files=["families.html","families_gallery.js","families_gallery.css","gallery.css",
      "mesh_view.js","sampled_view.js","../families_source.js","../families_robot.js",
      "../families_workspace.js","../families_bd.js","../families_c.js","../families_c_map.js",
      "../families_f.js","../families_g.js","../live_workspace_mesh.js"];
    const sourceHashes=async()=>Object.fromEntries(await Promise.all(files.map(async file=>
      [file,digest(await fs.readFile(path.join(__dirname,file)))])));
    const sourcesSha256=await sourceHashes();
    for (const family of families) {
      const route=pathToFileURL(path.join(__dirname,"families.html"));
      route.searchParams.set("family",family);
      route.searchParams.set("raster","2");
      await page.goto(route.href);
      await page.waitForSelector("body[data-ready=true]");
      assert.equal(await page.locator(".case-row").count(),10);
      await page.evaluate(async()=>{
        document.body.classList.add("plate-export");
        await document.fonts.ready;
      });
      for (const [suffix,locator] of [
        ["plate-1","#family-plate-1"],["plate-2","#family-plate-2"],["cross-sections","#section-plate"]
      ]) {
        const name=family+"-"+suffix+".png";
        const buffer=await page.locator(locator).screenshot({path:path.join(output,name)});
        const width=buffer.readUInt32BE(16),height=buffer.readUInt32BE(20);
        assert(width>=1900 && height>=550);
        assets.push({family,name,width,height,sha256:digest(buffer)});
      }
      const name=family+"-comparison.pdf";
      const buffer=await page.pdf({path:path.join(output,name),preferCSSPageSize:true,printBackground:true});
      const pages=(buffer.toString("latin1").match(/\/Type\s*\/Page(?!s)\b/g)||[]).length;
      assert.equal(pages,3,family+" PDF must contain two comparison plates and one section plate");
      assets.push({family,name,pages,sha256:digest(buffer)});
    }
    assert.deepEqual(errors,[]);
    assert.deepEqual(await sourceHashes(),sourcesSha256);
    assert(requests.every(url=>url.startsWith("file:")||url.startsWith("blob:")));
    await fs.writeFile(path.join(output,"assets.json"),JSON.stringify({
      schema:"pointing-family-comparison-assets-v1",source:"families.html",
      query:{family:families,raster:2},renderer:"offline Chromium "+browser.version(),
      pixel_ratio:2,case_count_per_family:10,sourcesSha256,assets
    },null,2)+"\n");
    console.log(assets.map(a=>a.name+" "+(a.pages ? a.pages+" pages" : a.width+"×"+a.height)).join("\n"));
  } finally {
    await browser.close();
  }
}

run().catch(error=>{console.error(error);process.exitCode=1;});
