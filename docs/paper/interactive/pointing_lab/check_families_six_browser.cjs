/* Offline integration of the two added physical sources and their distinct evidence. */
"use strict";
const assert=require("node:assert/strict");
const fs=require("node:fs/promises");
const path=require("node:path");
const {pathToFileURL}=require("node:url");
const {chromium}=require(process.env.PA_POINTING_PLAYWRIGHT || "playwright");

const tau=2*Math.PI;
const directory=process.argv[2];
const norm=v=>Math.hypot(...v);
const delta=(a,b)=>norm(a.map((x,i)=>x-b[i]));
const entry=pathToFileURL(path.join(__dirname,"v2.html"));

async function run() {
  if (directory) await fs.mkdir(directory,{recursive:true});
  const browser=await chromium.launch({headless:true,executablePath:process.env.PA_POINTING_CHROME});
  try {
    const page=await browser.newPage({offline:true,viewport:{width:1450,height:1050}});
    const poses=[],errors=[],requests=[];
    page.on("pageerror",error=>errors.push(error.message));
    page.on("requestfailed",r=>errors.push(r.url()));
    page.on("request",r=>requests.push(r.url()));
    const dom=id=>page.locator("#pa-"+id);
    const state=()=>page.evaluate(()=>pointingFamilyLab.getState());
    const result=()=>page.evaluate(()=>pointingFamilyLab.getResult());
    const shown=()=>page.evaluate(()=>pointingFamilyLab.getDisplayedPose());
    const settle=()=>page.evaluate(()=>new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve))));
    async function route(family) {
      const url=new URL(entry.href);
      url.searchParams.set("family",family);
      await page.goto(url.href);
      if (family==="A") return page.waitForFunction(()=>window.pointingLab?.getDisplayedPose);
      await page.waitForFunction(family=>window.pointingFamilyLab?.getState().family===family &&
        Boolean(window.pointingFamilyLab.getResult()),family);
    }
    async function set(id,value) {
      await dom(id).evaluate((el,v)=>{
        el.value=String(v);
        el.dispatchEvent(new Event("input",{bubbles:true}));
      },value);
      await settle();
    }
    async function preset(key,expected) {
      await page.locator('[data-family-preset="'+key+'"]').click();
      await settle();
      assert.equal((await result()).classification.kind,expected);
    }
    async function capture(name,id) {
      if (directory) await dom(id).screenshot({path:path.join(directory,name+".png")});
    }
    async function record(label) {
      const s=await state(),r=await shown();
      assert(r,label);
      assert(r.positionError<1e-8 && r.directionError<1e-8,label);
      poses.push({label,family:s.family,lengths:s.lengths,p:r.referenceTarget || s.p,
        d:r.kind==="requested"?s.d:r.direction,q:r.q,kind:r.kind});
    }

    await route("A");
    assert.equal(await page.locator(".pa-family-nav a").count(),6);
    await route("B");
    const sameB={state:await state(),class:(await result()).classification.kind};
    await page.locator("#pa-matched-f").click();
    await page.waitForFunction(()=>window.pointingFamilyLab?.getState().family==="F" &&
      Boolean(pointingFamilyLab.getResult()));
    assert.deepEqual((await state()).lengths,sameB.state.lengths);
    assert.deepEqual((await state()).p,sameB.state.p);
    assert.equal((await result()).classification.kind,sameB.class);
    assert.equal((await shown()).kind,"requested");
    await record("F-matched-B-query");
    await dom("axes").setChecked(true); await dom("reach").setChecked(true); await dom("full").setChecked(true);
    await settle();
    await capture("F-physical-arm","arm");
    for (const mode of ["horizontal","armline"]) {
      await dom("slice-mode").selectOption(mode); await settle();
      const a=(await result()).atlas;
      assert.equal(a.plane.kind,mode);
      assert(Math.abs(a.plane.signedDistance)<1e-9);
    }
    await capture("F-parameter-cut","atlas-section");
    const fP=(await state()).p;
    await set("length-a",0);
    assert.deepEqual((await state()).p,fP);
    await preset("partial","PARTIAL");
    assert.equal((await result()).requested.feasible,false);
    await record("F-partial-heading-witness");
    await dom("trace").selectOption("0"); await settle();
    await record("F-admitted-full-start");
    await set("phase",18);
    await record("F-admitted-full-frame");

    await route("G");
    assert.equal((await result()).classification.kind,"PARTIAL");
    assert.equal((await result()).workspace_kind,"empty");
    assert.equal((await result()).section.intervals.length,0);
    assert.equal((await result()).section.singletons.length,2);
    assert.equal((await result()).section.measure,0);
    assert.equal((await result()).requested.feasible,true);
    await record("G-regular-request");
    await capture("G-pointing-curves","heading-panel");
    const geometry=await page.evaluate(()=>{
      const q=pointingFamilyLab.getState(),w=PointingFamiliesWorkspace.create("G");
      const a=w.analytic(q.lengths),sample=w.generate(q.lengths);
      return [a.mesh.reachable.indices.length,a.mesh.full_pointing.indices.length,
        sample.mesh.reachable.indices.length,sample.mesh.full_pointing.indices.length];
    });
    assert(geometry[0]>0 && geometry[2]>0);
    assert.equal(geometry[1]+geometry[3],0);
    await dom("trace").selectOption("0"); await settle();
    const start=(await shown()).direction,from=await state();
    await record("G-measured-return-start");
    await set("phase",32);
    const end=(await shown()).direction;
    assert(delta(start,end)<1e-8);
    assert.deepEqual((await state()).p,from.p);
    assert.deepEqual((await state()).lengths,from.lengths);
    assert.equal((await result()).selected_motion,"MEASURED");
    assert.equal((await result()).source_ranks.fixed_position_pointing_rank,1);
    assert.equal((await result()).section.singletons.length,2);
    await record("G-measured-return-frame");
    await capture("G-measured-roll","child");
    await dom("analytic-roll").click(); await settle();
    assert.equal((await result()).selected_motion,"ANALYTICAL");
    assert.equal((await shown()).kind,"analytic-roll");
    await record("G-analytic-roll-start");
    await set("phase",64);
    assert(delta(start,(await shown()).direction)<1e-8);
    await record("G-analytic-roll-frame");

    await preset("empty","NONE");
    assert.equal(await shown(),null);
    assert.equal((await result()).child,null);
    await preset("singleton","FULL");
    assert.deepEqual((await state()).lengths,[0,1,1]);
    assert.equal((await result()).workspace_kind,"singleton");
    assert.equal((await result()).workspace_dimension,0);
    assert.equal((await result()).section.measure,tau);
    assert(await dom("play").isDisabled());
    await record("G-singular-full-point");
    await dom("work-view").selectOption("3d"); await settle();
    await capture("G-full-singleton","world");

    await preset("surface","FULL");
    assert.equal((await result()).workspace_kind,"surface");
    assert.equal((await result()).workspace_dimension,2);
    assert(await dom("play").isDisabled());
    const surface=await page.evaluate(()=>{
      const s=pointingFamilyLab.getState(),w=PointingFamiliesWorkspace.create("G");
      const a=w.analytic(s.lengths),b=w.generate(s.lengths);
      return [w.manifest(s.lengths,"sampled"),a.mesh.full_pointing.indices.length,
        b.mesh.full_pointing.indices.length];
    });
    assert.equal(surface[0].full_pointing_stratum.dimension,2);
    assert(surface[1]>0 && surface[1]===surface[2]);
    assert.match(surface[0].extraction.method,/surface tessellation/);
    await record("G-singular-full-surface");
    await capture("G-full-surface","world");
    await page.locator('[data-target="0"]').fill("1.5");
    await page.locator('[data-target="0"]').press("Tab");
    await settle();
    assert.equal((await result()).classification.kind,"NONE");
    assert.equal(await shown(),null);

    await preset("section","PARTIAL");
    assert.equal((await result()).section.measure,tau);
    await set("lambda",90);
    assert.equal((await result()).section.measure,0);
    assert.equal((await result()).section.singletons.length,2);
    await page.setViewportSize({width:390,height:844});
    assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
    await page.setViewportSize({width:1450,height:1050});
    for (const family of ["F","G"]) {
      const gallery=new URL("./workspace_atlas/families.html",entry);
      gallery.searchParams.set("family",family);
      await page.goto(gallery.href);
      await page.waitForSelector("body[data-ready=true]");
      assert.equal(await page.locator(".case-row").count(),10);
      assert.match(await page.locator('[data-family="'+family+'"]').getAttribute("aria-current"),/page/);
    }
    assert.deepEqual(errors,[]);
    assert(requests.every(url=>url.startsWith("file:") || url.startsWith("blob:")));
    if (directory) await fs.writeFile(path.join(directory,"browser-poses.json"),JSON.stringify(poses,null,2)+"\n");
    console.log("Six-family lab passed offline F/G controls, meshes, source/child playback, singular strata and 20 new gallery cases. Captured "+poses.length+" F/G poses.");
  } finally {
    await browser.close();
  }
}
run().catch(error=>{console.error(error);process.exitCode=1;});
