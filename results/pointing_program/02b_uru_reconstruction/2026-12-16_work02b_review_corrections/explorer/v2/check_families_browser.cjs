/* Offline browser integration and real rendered-pose capture for the family route. */
"use strict";
const assert=require("node:assert/strict");
const fs=require("node:fs/promises");
const path=require("node:path");
const {pathToFileURL,fileURLToPath}=require("node:url");
const {chromium}=require(process.env.PA_POINTING_PLAYWRIGHT || "playwright");
const destination=process.argv[2];

async function run() {
  if (destination) await fs.mkdir(destination,{recursive:true});
  const browser=await chromium.launch({headless:true,executablePath:process.env.PA_POINTING_CHROME});
  try {
    const page=await browser.newPage({offline:true,viewport:{width:1460,height:1080}});
    const errors=[],requests=[],poses=[],inventory=[];
    page.on("pageerror",e=>{errors.push(e.message); console.error(page.url(),e.stack);});
    page.on("requestfailed",r=>errors.push("failed "+r.url()));
    page.on("request",r=>requests.push(r.url()));
    const set=async (id,value)=>{
      await page.locator("#pa-"+id).evaluate((el,v)=>{
        el.value=String(v);el.dispatchEvent(new Event("input",{bubbles:true}));
      },value);
      await settle();
    };
    const go=family=>page.goto(pathToFileURL(path.join(__dirname,"index.html")).href+
      "?lab=v2"+(family?"&family="+family:""));
    const result=()=>page.evaluate(()=>pointingFamilyLab.getResult());
    const state=()=>page.evaluate(()=>pointingFamilyLab.getState());
    const shown=()=>page.evaluate(()=>pointingFamilyLab.getDisplayedPose());
    const settle=()=>page.evaluate(()=>new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve))));
    const frame=selector=>page.locator(selector).evaluate(el=>el.toDataURL());
    const status=kind=>page.waitForFunction(kind=>window.pointingFamilyLab?.getResult()?.classification.kind===kind,kind,{timeout:6500});
    const capture=async (name,selector) => {
      if (destination) await page.locator(selector).screenshot({path:path.join(destination,name+".png")});
    };
    async function record(label,child=false) {
      const q=await state();
      const pose=child?(await result()).child:await shown();
      assert(pose && pose.positionError<1e-8 && pose.directionError<1e-8,label);
      poses.push({label,family:q.family,lengths:q.lengths,p:pose.referenceTarget || q.p,
        d:pose.kind==="requested"?q.d:pose.direction,q:pose.q,kind:pose.kind});
    }

    await go();
    await page.waitForFunction(()=>window.pointingLab?.getDisplayedPose);
    assert(await page.locator("#sphere").isVisible());
    assert.equal(await page.locator(".pa-family-nav [aria-current=page]").innerText(),"A · U–R–U");
    assert.equal(await page.locator("#pa-arm").count(),0);
    const reference=await page.locator(".app:not([hidden])").evaluate(e=>({
      panes:[...e.querySelectorAll(".panel > h2")].map(x=>x.textContent),
      controls:[...e.querySelectorAll("input,select,button")].map(x=>x.id).filter(Boolean)
    }));
    inventory.push({family:"A",...reference});
    for (const family of ["B","C","D"]) {
      await page.locator(".pa-family-nav a").filter({hasText:new RegExp("^"+family+" ·")}).click();
      await status("FULL");
      assert.equal((await state()).family,family);
      assert.equal((await result()).requested.feasible,true);
      assert.equal((await shown()).kind,"requested");
      for (const canvas of ["arm","arm-skeleton","decomp-axes","decomp-groups","decomp-closure",
        "decomp-slice","world","child","radii","atlas","atlas-section","sphere","circle","interval-strip"]) {
        assert(await page.locator("#pa-"+canvas).isVisible(),family+" "+canvas);
      }
      for (const a of await page.locator(".pa-links a").all()) {
        await fs.access(fileURLToPath(await a.evaluate(link=>link.href)));
      }
      inventory.push(await page.locator(".pa-family-app").evaluate((e,family)=>({
        family,panes:[...e.querySelectorAll("[data-pa-slide] > h2")].map(x=>x.textContent),
        controls:[...e.querySelectorAll("input,select,button")].map(x=>x.id).filter(Boolean)
      }),family));
      await record(family+"-requested-full");
      assert(await page.getByRole("heading",{name:"Articulated 5R facsimile",exact:true}).isVisible());
      const cleanArm=await frame("#pa-arm");
      await page.locator("#pa-axes").setChecked(true);
      await settle();
      assert.notEqual(await frame("#pa-arm"),cleanArm,family+" axes through housings");
      const withAxes=await frame("#pa-arm");
      await page.locator("#pa-housing").selectOption(".8");
      await settle();
      assert.notEqual(await frame("#pa-arm"),withAxes,family+" compact housings");
      const compact=await frame("#pa-arm");
      await page.locator("#pa-focus").selectOption("0");
      await settle();
      assert.notEqual(await frame("#pa-arm"),compact,family+" physical group focus");
      await page.locator("#pa-focus").selectOption("all");
      await page.locator("#pa-housing").selectOption("1");
      await page.locator("#pa-reach").setChecked(true); await settle();
      const overlayReach=await frame("#pa-arm");
      assert.notEqual(overlayReach,withAxes,family+" reach overlay");
      await page.locator("#pa-full").setChecked(true); await settle();
      assert.notEqual(await frame("#pa-arm"),overlayReach,family+" full overlay");
      await capture(family+"-arm-overlay-axes",'[data-pa-slide="0"]');
      await page.locator("#pa-reach").setChecked(false);
      await page.locator("#pa-full").setChecked(false);
      await capture(family+"-decompositions",".pa-decompositions");
      const atlas=await frame("#pa-atlas");
      await page.locator("#pa-atlas-planes").setChecked(true); await settle();
      assert.notEqual(await frame("#pa-atlas"),atlas);
      const cut=await frame("#pa-atlas-section");
      await page.locator("#pa-slice-follow").setChecked(false);
      await set("slice-height",.22);
      const horizontal=(await result()).atlas.plane;
      assert(horizontal.kind==="horizontal" && Math.abs(horizontal.height-.22)<1e-10);
      assert.notEqual(await frame("#pa-atlas-section"),cut);
      await capture(family+"-atlas-horizontal",'[data-pa-slide="3"]');
      await page.locator("#pa-slice-mode").selectOption("armline"); await settle();
      assert(Math.abs((await result()).atlas.plane.signedDistance)<1e-10);
      assert(!(await page.locator("#pa-slice-height").isVisible()));
      await capture(family+"-atlas-armline",'[data-pa-slide="3"]');
      await page.locator("#pa-slice-mode").selectOption("horizontal");
      await page.locator("#pa-slice-follow").setChecked(true);
      await page.locator("#pa-atlas-planes").setChecked(false);
      const exampleBefore=await state();
      const [exampleId]=await page.locator("#pa-example").selectOption({index:2});
      await settle();
      const exampleState=await state();
      const expected=await page.evaluate(([family,id])=>
        PointingFamiliesWorkspace.examples[family].find(e=>e.id===id).lengths,[family,exampleId]);
      assert.deepEqual(exampleState.lengths,expected);
      assert.deepEqual(exampleState.p,exampleBefore.p);
      assert.deepEqual(exampleState.d,exampleBefore.d);
      await page.locator('[data-family-preset="full"]').click();
      await status("FULL");
      await capture(family+"-full-dashboard",".pa-main");
      const p=(await state()).p;
      const control=page.locator('[data-length="0"]');
      await control.fill("0.91");
      await control.press("Tab");
      await settle();
      assert.deepEqual((await state()).p,p);
      assert.equal((await state()).lengths[0],.91);
      const before=await frame("#pa-world");
      await page.locator("#pa-work-view").selectOption("3d");
      await settle();
      assert.notEqual(await frame("#pa-world"),before);
      assert.match(await page.locator("#pa-reach-key").innerText(),/Reachable envelope/);
      if (family==="B") await capture("B-revolved-workspace","#pa-world");
      const globe=await frame("#pa-sphere");
      await page.locator("#pa-sphere").press("ArrowLeft");
      await settle();
      assert.notEqual(await frame("#pa-sphere"),globe);
      await page.locator('[data-family-preset="full"]').click();
      await status("FULL");
      const arm=await frame("#pa-arm");
      await page.locator("#pa-reach").setChecked(true);
      await page.locator("#pa-full").setChecked(true);
      await settle();
      assert.notEqual(await frame("#pa-arm"),arm);
      await page.locator("#pa-reach").setChecked(false);
      await page.locator("#pa-full").setChecked(false);
      await page.locator("#pa-work-region").selectOption("full_pointing"); await settle();
      const noWire=await frame("#pa-world");
      await page.locator("#pa-wire").setChecked(true); await settle();
      assert.notEqual(await frame("#pa-world"),noWire,family+" mesh wires");
      const wire=await frame("#pa-world");
      await page.locator("#pa-cutaway").setChecked(false); await settle();
      assert.notEqual(await frame("#pa-world"),wire,family+" cutaway");
      for (const route of ["3d","sampled"]) {
        await page.locator("#pa-work-view").selectOption(route);
        if (route==="sampled") {
          await page.locator("#pa-generate-mesh").click();
          await page.waitForFunction(()=>document.querySelector("#pa-work-read").textContent.includes("Cartesian"));
        }
        const [mesh]=await Promise.all([page.waitForEvent("download"),page.locator("#pa-download-mesh").click()]);
        const bytes=await fs.readFile(await mesh.path(),"utf8");
        assert(bytes.includes("# Family "+family) && /^v /m.test(bytes));
      }
      const [mtl]=await Promise.all([page.waitForEvent("download"),page.locator("#pa-download-materials").click()]);
      assert.match(await fs.readFile(await mtl.path(),"utf8"),/newmtl full_pointing/);
      const [metadata]=await Promise.all([page.waitForEvent("download"),page.locator("#pa-download-metadata").click()]);
      const provenance=JSON.parse(await fs.readFile(await metadata.path(),"utf8"));
      assert.equal(provenance.family,family);
      assert.equal(provenance.extraction.grid_size,41);
      await page.locator("#pa-work-region").selectOption("combined");
      await page.locator("#pa-work-view").selectOption("section");
      await page.locator('[data-family-preset="partial"]').click();
      await status("PARTIAL");
      assert.equal((await result()).requested.feasible,false,family);
      assert.notEqual((await shown())?.kind,"requested",family);
      if (await shown()) await record(family+"-partial-reference");
      const direct=(await result()).section;
      assert(direct.method && direct.measure<=direct.upperMeasure+1e-12);
      const sampledGlobe=await frame("#pa-sphere");
      await page.locator("#pa-sampled").setChecked(false); await settle();
      assert.notEqual(await frame("#pa-sphere"),sampledGlobe);
      await page.locator("#pa-sampled").setChecked(true);
      await page.locator("#pa-direction-mode").selectOption("sweep");
      const fixed=await state();
      await set("beta",180);
      assert.deepEqual((await state()).p,fixed.p);
      assert.notDeepEqual((await state()).d,fixed.d);
      await page.locator("#pa-align-plane").click();
      await settle();
      if (family==="C") assert.equal((await result()).section.method,"Coplanar meridian shell");
      await page.locator('[data-family-preset="partial"]').click();
      await status("PARTIAL");
      await capture(family+"-partial-heading","#pa-heading-panel");
      const compare=new URL(await page.locator("#pa-compare").getAttribute("href"));
      assert.equal(compare.searchParams.get("target"),(await state()).p.join(","));
      for (const [index,traceType] of [["0","RETURNED_PHYSICAL"],["1","VERIFIED_OPEN_TRACE"]]) {
        await page.locator("#pa-trace").selectOption(index);
        await settle();
        assert.match(await page.locator("#pa-child-read").innerText(),new RegExp(traceType));
        const initial=await state();
        await record(family+"-trace-"+index+"-start",true);
        await page.locator("#pa-phase").evaluate(el=>{
          el.value=String(Math.floor(Number(el.max)*.46));
          el.dispatchEvent(new Event("input",{bubbles:true}));
        });
        await settle();
        const mid=await state();
        assert(mid.phase>0);
        for (const field of ["p","lengths","lambda","trace"]) assert.deepEqual(mid[field],initial[field]);
        await record(family+"-trace-"+index+"-mid",true);
        const measuredCircle=await frame("#pa-circle");
        await page.locator("#pa-measured").setChecked(false); await settle();
        assert.notEqual(await frame("#pa-circle"),measuredCircle);
        await page.locator("#pa-measured").setChecked(true);
        await page.locator("#pa-play").click();
        await page.waitForFunction(start=>pointingFamilyLab.getState().phase>start,mid.phase);
        if ((await page.locator("#pa-play").innerText())==="Pause") await page.locator("#pa-play").click();
        await capture(family+"-"+traceType,"#pa-child");
        if (family==="C" && index==="1") await capture("C-measured-section-gap","#pa-heading-panel");
      }
      await page.locator("#pa-lambda").evaluate(el=>{
        el.value="-50"; el.dispatchEvent(new Event("input",{bubbles:true}));
      });
      await settle();
      assert.equal((await state()).trace,null);
      assert.equal((await result()).child,null);
      assert(await page.locator("#pa-play").isDisabled());
      await page.setViewportSize({width:390,height:853});
      assert(await page.evaluate(()=>document.documentElement.scrollWidth<=window.innerWidth));
      await page.setViewportSize({width:1460,height:1080});
      const targetX=page.locator('[data-target="0"]');
      await targetX.fill("5"); await targetX.press("Tab");
      await status("NONE");
      const unreachable=await shown();
      assert.equal(unreachable?.kind,"target-reference",family+" verified position reference");
      assert.notDeepEqual(unreachable.position,(await state()).p);
      await record(family+"-unreachable-target-reference");
      await page.locator("#pa-reference").setChecked(false); await settle();
      assert.equal(await shown(),null);
      await page.locator("#pa-reference").setChecked(true);
      await page.locator('[data-family-preset="full"]').click();
      await status("FULL");
      const still=await state();
      for (const mode of ["great","target","targetOrbit","morph","story","joint"]) {
        await page.locator("#pa-animation").selectOption(mode);
        await set("progress",321);
        const motion=await state();
        if (mode==="great") {
          assert.deepEqual(motion.p,still.p); assert.notDeepEqual(motion.d,still.d);
        } else if (mode==="targetOrbit") {
          assert(motion.p.every((x,i)=>Math.abs(x-still.p[i])>1e-6));
          assert.deepEqual(motion.d,still.d);
        } else if (mode==="target") {
          assert.notDeepEqual(motion.p,still.p);assert.deepEqual(motion.d,still.d);
        } else if (mode==="morph") {
          assert.deepEqual(motion.p,still.p); assert.notDeepEqual(motion.lengths,still.lengths);
        } else if (mode==="joint") {
          assert.equal((await shown()).kind,"demo");
          await record(family+"-isolated-fk");
        }
        await page.locator("#pa-anim-step").click(); await settle();
        assert((await state()).animation.progress>.321);
        await page.locator("#pa-anim-reset").click(); await settle();
        assert.deepEqual((await state()).p,still.p);
        assert.deepEqual((await state()).d,still.d);
        assert.deepEqual((await state()).lengths,still.lengths);
      }
      await page.locator("#pa-speed").selectOption("2");
      await page.locator("#pa-anim-play").click();
      await page.waitForFunction(()=>pointingFamilyLab.getState().animation.progress>0);
      await page.locator("#pa-anim-play").click();
      assert.equal((await state()).animation.playing,false);
      await page.locator("#pa-anim-reset").click();
      await page.locator('[data-pa-camera="front"]').click();
      assert.equal(await page.locator('[data-pa-camera="front"]').getAttribute("aria-pressed"),"true");
      await page.locator('[data-pa-camera="iso"]').click();
      await page.locator("#pa-slides").click(); await settle();
      for (let index=0;index<7;index++) {
        assert.equal(await page.locator("[data-pa-slide]:visible").count(),1);
        assert.equal((await state()).slide,index);
        assert(await page.locator('[data-pa-slide="'+index+'"]').isVisible());
        if (index<6) await page.locator("#pa-slide-next").click();
      }
      for (const img of await page.locator("#pa-plate-assets img").all()) {
        assert(await img.evaluate(el=>el.complete && el.naturalWidth>1000));
      }
      await page.locator("#pa-slide-prev").click();
      assert.equal((await state()).slide,5);
      await page.evaluate(()=>{window.print=()=>{window.parityPrintInvoked=true;};});
      await page.locator("#pa-slide-print").click();
      assert(await page.evaluate(()=>window.parityPrintInvoked));
      await page.locator("#pa-dashboard").click();
      await page.locator('[data-family-preset="full"]').click();
      await status("FULL");
      const [view]=await Promise.all([page.waitForEvent("download"),page.locator("#pa-capture").click()]);
      assert.match(view.suggestedFilename(),/\.png$/);
      await go(family); await status("FULL");
    }

    await go("C");
    await status("FULL");
    await page.locator('[data-family-preset="partial"]').click();
    await status("PARTIAL");
    const discriminating=await state();
    await go("D");
    await page.locator('[data-family-preset="comparison"]').click();
    await settle();
    await status("FULL");
    assert.deepEqual((await state()).p,discriminating.p);
    assert.deepEqual((await state()).d,discriminating.d);
    assert((await result()).requested.feasible);
    await record("D-same-p-and-d-as-C-missing-control");
    await page.goto((await page.locator("#pa-compare").getAttribute("href")));
    await page.waitForFunction(()=>window.pointingFamilyLab?.getResult());
    assert.equal((await state()).family,"B");
    assert.deepEqual((await state()).p,discriminating.p);
    assert.deepEqual((await state()).lengths,discriminating.lengths);
    await page.locator(".pa-family-nav a").filter({hasText:/^A ·/}).click();
    await page.waitForFunction(()=>window.pointingLab?.getDisplayedPose);
    assert.equal(await page.locator("#pa-arm").count(),0);
    assert(requests.every(url=>url.startsWith("file:") || url.startsWith("blob:")));
    assert.deepEqual(errors,[]);
    if (destination) {
      await fs.writeFile(path.join(destination,"browser-poses.json"),JSON.stringify(poses,null,2)+"\n");
      await fs.writeFile(path.join(destination,"browser-inventory.json"),JSON.stringify(inventory,null,2)+"\n");
    }
    console.log("Offline Family A–D routes passed. Verified interaction and captured "+poses.length+" displayed poses.");
  } finally {
    await browser.close();
  }
}
run().catch(error=>{ console.error(error); process.exitCode=1; });
