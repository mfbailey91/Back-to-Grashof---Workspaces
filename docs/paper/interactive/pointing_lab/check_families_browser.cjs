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
    const errors=[],requests=[],poses=[];
    page.on("pageerror",e=>{errors.push(e.message); console.error(page.url(),e.stack);});
    page.on("requestfailed",r=>errors.push("failed "+r.url()));
    page.on("request",r=>requests.push(r.url()));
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
      poses.push({label,family:q.family,lengths:q.lengths,p:q.p,
        d:pose.kind==="requested"?q.d:pose.direction,q:pose.q,kind:pose.kind});
    }

    await go();
    await page.waitForFunction(()=>window.pointingLab?.getDisplayedPose);
    assert(await page.locator("#sphere").isVisible());
    assert.equal(await page.locator(".pa-family-nav [aria-current=page]").innerText(),"A · U–R–U");
    assert.equal(await page.locator("#pa-arm").count(),0);
    for (const family of ["B","C","D"]) {
      await page.locator(".pa-family-nav a").filter({hasText:new RegExp("^"+family+" ·")}).click();
      await status("FULL");
      assert.equal((await state()).family,family);
      assert.equal((await result()).requested.feasible,true);
      assert.equal((await shown()).kind,"requested");
      for (const canvas of ["arm","world","child","atlas","sphere","circle"]) {
        assert(await page.locator("#pa-"+canvas).isVisible(),family+" "+canvas);
      }
      for (const a of await page.locator(".pa-links a").all()) {
        await fs.access(fileURLToPath(await a.evaluate(link=>link.href)));
      }
      await record(family+"-requested-full");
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
      await page.locator("#pa-work-view").selectOption("section");
      await page.locator('[data-family-preset="partial"]').click();
      await status("PARTIAL");
      assert.equal((await result()).requested.feasible,false,family);
      assert.notEqual((await shown())?.kind,"requested",family);
      if (await shown()) await record(family+"-partial-reference");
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
      assert.equal(await shown(),null);
      await go(family);
      await status("FULL");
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
    if (destination) await fs.writeFile(path.join(destination,"browser-poses.json"),JSON.stringify(poses,null,2)+"\n");
    console.log("Offline Family A–D routes passed. Verified interaction and captured "+poses.length+" displayed poses.");
  } finally {
    await browser.close();
  }
}
run().catch(error=>{ console.error(error); process.exitCode=1; });
