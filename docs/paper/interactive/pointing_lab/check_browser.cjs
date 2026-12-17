"use strict";
const assert = require("node:assert/strict");
const fs = require("node:fs/promises");
const path = require("node:path");
const {pathToFileURL} = require("node:url");
const {chromium} = require(process.env.PA_POINTING_PLAYWRIGHT || "playwright");

const root = path.resolve(process.argv[2] || __dirname);
const out = process.argv[3];
const artifact = pathToFileURL(path.join(root,"index.html")).href;
const close = (a,b,tol=1e-9) => assert.ok(Math.abs(a-b)<=tol, a+" versus "+b);
const closeVec = (a,b,tol) => a.forEach((x,i)=>close(x,b[i],tol));
const state = page => page.evaluate(()=>pointingLab.getPointing());
const sweep = (page,lambda,beta) => page.evaluate(([l,b])=>pointingLab.setSweep(l,b),[lambda,beta]);
const slide = (page,n) => page.evaluate(i=>{pointingLab.setView("slides");pointingLab.goToSlide(i);},n);
const value = (page,id,n) => page.locator("#"+id).evaluate((el,value)=>{
  el.value=value;el.dispatchEvent(new Event("input",{bubbles:true}));
},n);
const fixed = (before,after) => {
  assert.deepEqual(after.target,before.target);
  assert.deepEqual(after.atlas,before.atlas);
  assert.deepEqual(after.workspace,before.workspace);
};
function checkSection(section) {
  const vertices = [...section.outline,...section.zones.flatMap(z=>z.vertices)];
  assert.ok(vertices.length>=3);
  for (const v of vertices) {
    const [A,B,C]=v;
    close(v.reduce((r,x,i)=>r+(x-section.origin[i])*section.normal[i],0),0,1e-7);
    assert.ok(Math.abs(C)+2*Math.max(Math.abs(A),Math.abs(B))<=1+1e-8);
  }
  for (const zone of section.zones) {
    const [A,B,C]=[0,1,2].map(j=>zone.vertices.reduce((acc,p)=>acc+p[j],0)/zone.vertices.length);
    const kind = C>0&&Math.abs(B)>Math.abs(A)?"full":C<0&&Math.abs(B)<Math.abs(A)?"other":"non";
    assert.equal(zone.kind,kind);
  }
}
async function image(page,name) {
  if (out) await page.screenshot({path:path.join(out,name+".png"),animations:"disabled"});
}
async function main() {
  if(out) await fs.mkdir(out,{recursive:true});
  const browser=await chromium.launch({executablePath:process.env.PA_POINTING_CHROME,headless:true});
  try {
    const context=await browser.newContext({viewport:{width:1440,height:1040},offline:true});
    const errors=[],requests=[],poses=[];
    const page=await context.newPage();
    async function recordPose(id,snapshot) {
      const {a,b,c}=await page.evaluate(()=>pointingLab.getState());
      poses.push({id,lengths:[a,b,c],p:snapshot.target,d:snapshot.direction,q:snapshot.pose.jointAngles,W:snapshot.pose.W});
    }
    page.on("pageerror",e=>errors.push(e.message));
    page.on("console",msg=>{if(msg.type()==="error")errors.push(msg.text());});
    page.on("request",req=>requests.push(req.url()));
    const methodsArtifact = artifact+"?lab=v2&lengths=1%2C0.8%2C0.3&target=0.3%2C0%2C0&mode=sweep&lambda=0&beta=90";
    await page.goto(methodsArtifact);
    const methodStart = await state(page);
    const methodState = await page.evaluate(()=>pointingLab.getState());
    assert.deepEqual([methodState.a,methodState.b,methodState.c],[1,.8,.3]);
    assert.deepEqual(methodStart.target,[.3,0,0]);
    assert.equal(methodStart.lambda,0);
    assert.equal(methodStart.beta,90);
    assert.equal(methodStart.circle.status,"partial");
    assert.equal(methodStart.sphere,"partial");
    close(methodStart.sphereSet.fraction,8/9);
    close(methodStart.circle.measure,2*Math.PI-2*Math.acos(7/9));
    assert.equal(methodStart.pose.valid,false);
    assert.match(await page.locator("#requestCoverage").innerText(),/88\.9% sphere area.*infeasible/i);
    const methodFallback = await page.evaluate(()=>pointingLab.getDisplayedPose());
    assert.equal(methodFallback.kind,"heading");
    assert.notDeepEqual(methodFallback.direction,methodStart.direction);
    assert(methodFallback.pose.valid);
    await recordPose("uru-methods-fallback",methodFallback);
    await slide(page,0);
    await image(page,"uru-methods-physical-plane-0");
    await slide(page,5);
    await image(page,"uru-methods-plane-0");
    await sweep(page,90,90);
    const methodAcross = await state(page);
    fixed(methodStart,methodAcross);
    assert.equal(methodAcross.circle.status,"full");
    assert.equal(methodAcross.sphere,"partial");
    close(methodAcross.sphereSet.fraction,8/9);
    assert(methodAcross.pose.valid);
    await recordPose("uru-methods-plane-90",methodAcross);
    await slide(page,0);
    await image(page,"uru-methods-physical-plane-90");
    await slide(page,5);
    await image(page,"uru-methods-plane-90");

    // At the outer shell the exact positive-c limit is partial. The requested
    // -x direction is excluded even though the legacy radial tolerance said full.
    const limitArtifact = artifact+"?lab=v2&lengths=1%2C0.8%2C1e-14&target=1.8%2C0%2C0&mode=sweep&lambda=0&beta=270";
    await page.goto(limitArtifact);
    const limitState = await state(page);
    assert.equal(limitState.sphere,"partial");
    assert.equal(limitState.sphereSet.referenceStatus,"partial");
    assert.equal(limitState.sphereSet.numericalStatus,"full");
    assert(limitState.sphereSet.fractionInterval[0]<.5
      && limitState.sphereSet.fractionInterval[1]>.49999999999999);
    assert.equal(limitState.circle.status,"partial");
    assert.equal(limitState.circle.numericalStatus,"partial");
    assert.equal(await page.locator("#v_c").innerText(),"1.00e-14");
    assert.match(await page.locator("#status").innerText(),/PARTIAL SPHERE/);
    assert.equal(await page.locator("#sphereCoverage").innerText(),"Partial");
    assert.equal(await page.locator("#circleCoverage").innerText(),"Partial");
    assert.doesNotMatch(await page.locator("#circleArc").innerText(),/unresolved/i);
    assert.match(await page.locator("#requestCoverage").innerText(),/50\.0% sphere area.*infeasible/i);
    const limitDisplay=await page.evaluate(()=>pointingLab.getDisplayedPose());
    assert.equal(limitDisplay.kind,"heading");
    assert.equal(limitDisplay.pose.decision,"yes");
    assert.equal(limitDisplay.pose.valid,true);
    assert.match(await page.locator(".preview-result").innerText(),/limited pointing.*feasible reference heading/is);
    assert.equal(await page.locator(".preview-result").getAttribute("data-coverage"),"partial");
    assert.equal(await page.evaluate(()=>PointingLabPreview.coverage(
      pointingLab.getPointing().atlas,pointingLab.getPointing().sphere)),"partial");
    assert.equal(await page.locator("#status b").evaluate(element=>getComputedStyle(element).color),
      "rgb(180, 91, 57)");
    assert.equal(await page.locator("#arm").getAttribute("data-assembled"),"false");
    assert.equal(await page.locator("#arm").getAttribute("data-decision"),"no");
    assert.equal(await page.locator("#arm").getAttribute("data-verified"),"false");
    await slide(page,0);
    await image(page,"uru-methods-limit-physical");
    await slide(page,5);
    await image(page,"uru-methods-limit-sphere");
    const outsideArtifact = artifact+"?lab=v2&lengths=1%2C0.8%2C1e-15&target=1.800000000000008%2C0%2C0&mode=sweep&lambda=0&beta=90";
    await page.goto(outsideArtifact);
    const outsideState = await state(page);
    assert.equal(outsideState.sphere,"none");
    assert.equal(outsideState.sphereSet.referenceStatus,"none");
    assert.equal(outsideState.sphereSet.numericalStatus,"full");
    assert.equal(outsideState.circle.status,"none");
    assert.equal(outsideState.circle.numericalStatus,"none");
    assert.match(await page.locator("#status").innerText(),/NONE SPHERE/);
    assert.equal(await page.locator("#sphereCoverage").innerText(),"None");
    assert.match(await page.locator("#requestCoverage").innerText(),/0\.0% sphere area.*infeasible/i);
    const outsideDisplay=await page.evaluate(()=>pointingLab.getDisplayedPose());
    assert.equal(outsideDisplay.kind,"target");
    assert.equal(outsideDisplay.pose.decision,"yes");
    assert.equal(outsideDisplay.pose.valid,true);
    await slide(page,0);
    await image(page,"uru-methods-outside-physical");
    await slide(page,5);
    await image(page,"uru-methods-outside-sphere");

    await page.goto(artifact);
    assert.match(await page.title(),/Pointing Laboratory/);
    assert.equal(await page.locator(".decompcell").count(),4);
    let base=await state(page);
    closeVec(base.workspace[0],[0,.1]);
    closeVec(base.workspace[1],[.5,1.5]);
    await slide(page,5);
    await sweep(page,0,50);
    assert.equal((await state(page)).circle.status,"full");
    assert.equal((await state(page)).sphere,"full");
    await image(page,"full-circle-full-sphere");

    await page.getByRole("button",{name:"Partial pointing",exact:true}).click();
    await sweep(page,0,90);
    base = await state(page);
    assert.equal(base.circle.status,"partial");
    assert.equal(base.sphere,"partial");
    assert.equal(base.pose.valid,false);
    assert.equal(await page.locator("#arm").getAttribute("data-assembled"),"false");
    await image(page,"partial-circle");
    await sweep(page,90,90);
    const across = await state(page);
    fixed(base,across);
    assert.equal(across.circle.status,"full");
    assert.equal(across.sphere,"partial");
    assert.equal(across.pose.valid,true);
    await recordPose("analytic-between-boundaries",across);
    await image(page,"full-circle-partial-sphere");
    if(out) await page.pdf({path:path.join(out,"pointing-slide.pdf"),printBackground:true,preferCSSPageSize:true});
    const plot = await page.locator("#sphere").boundingBox();
    await page.mouse.move(plot.x+plot.width/2,plot.y+plot.height/2);
    const camera = await page.evaluate(()=>({...pointingLab.getView().cam}));
    await page.mouse.down();
    await page.mouse.move(plot.x+plot.width/2+45,plot.y+plot.height/2+13);
    await page.mouse.up();
    assert.notDeepEqual(await page.evaluate(()=>pointingLab.getView().cam),camera);
    const rotated=await state(page);
    fixed(across,rotated);
    assert.deepEqual(rotated.circle,across.circle);
    assert.deepEqual(rotated.direction,across.direction);

    await sweep(page,90,180);
    closeVec((await state(page)).direction,[0,0,-1]);
    await value(page,"lambda",47);
    const pole=await state(page);
    assert.equal(pole.lambda,47); assert.equal(pole.beta,180);
    closeVec(pole.direction,[0,0,-1]);
    await slide(page,2);
    assert.equal((await state(page)).beta,180);
    await slide(page,5);
    await sweep(page,47,0);
    const start=await state(page);
    await value(page,"progress",1000);
    const end=await state(page);
    assert.equal(end.beta,360);
    closeVec(start.direction,end.direction);
    fixed(start,end);
    assert.match(await page.locator("#betaValue").innerText(),/360/);
    await page.locator("#stepFrame").click();
    assert.equal((await state(page)).turn,1);
    await page.locator("#playpause").click();
    await page.waitForFunction(()=>pointingLab.getPointing().beta>8.5);
    await page.locator("#playpause").click();
    assert.equal(await page.evaluate(()=>pointingLab.getView().playing),false);
    await page.locator("#resetAnim").click();
    assert.equal((await state(page)).beta,0);
    await page.selectOption("#directionMode","direction");
    await value(page,"theta",65);
    await value(page,"phi",-40);
    const beforeMode = await state(page);
    await page.selectOption("#directionMode","sweep");
    const afterMode=await state(page);
    closeVec(beforeMode.direction,afterMode.direction);
    fixed(beforeMode,afterMode);

    for (const [id,winding] of [["uru-0.68-0.14-0",-1],["uru-0.98-0.24-0",0]]) {
      await page.evaluate(label=>pointingLab.loadReplay(label),id);
      const zero=await state(page);
      assert.equal(zero.replay.winding,winding);
      assert.equal(zero.replay.a,0);
      assert.ok(zero.pose.valid);
      assert.equal(await page.locator("#rho").isDisabled(),true);
      await value(page,"progress",650);
      const sample=await state(page);
      assert.ok(Math.abs(sample.replay.a)>1e-2&&sample.pose.valid);
      fixed(zero,sample);
      await recordPose(id,sample);
    }
    await image(page,"saved-replay");
    await page.selectOption("#directionMode","direction");
    fixed(beforeMode,await state(page));
    assert.equal(await page.locator("#rho").isDisabled(),false);
    await page.evaluate(()=>{pointingLab.setAnimationMode("morph");pointingLab.scrub(.28);});
    const morphed=await state(page);
    assert.deepEqual(morphed.target,beforeMode.target);
    assert.notDeepEqual(morphed.atlas,beforeMode.atlas);
    await page.evaluate(()=>{pointingLab.setAnimationMode("target");pointingLab.scrub(.6);});
    assert.notDeepEqual((await state(page)).target,morphed.target);
    await page.getByRole("button",{name:"Ball + shell",exact:true}).click();

    await slide(page,3);
    let section = await page.evaluate(()=>pointingLab.getSection());
    close(section.activeSignedDistance,0);
    checkSection(section);
    const half=(1-Math.abs(section.height))/2;
    for(const vertex of section.outline){
      close(Math.abs(vertex[0]),half);close(Math.abs(vertex[1]),half);
    }
    await image(page,"atlas-horizontal");
    await page.evaluate(()=>pointingLab.setSectionHeight(0));
    assert.match(await page.locator("#sliceReadout").innerText(),/equality\/change-point/);
    await page.selectOption("#sliceMode","armline");
    section=await page.evaluate(()=>pointingLab.getSection());
    checkSection(section);
    close(section.activeSignedDistance,0);
    for(const endpoint of section.lineEndpoints) close(endpoint.reduce((v,x,i)=>v+x*section.normal[i],0),0);
    await image(page,"atlas-armline");
    await slide(page,4);
    await page.selectOption("#workspaceRoute","analytical");
    assert.equal(await page.locator("#workspace").getAttribute("data-three-d"),"true");
    await slide(page,1);
    assert.equal(await page.locator(".decompcell:visible").count(),4);

    await slide(page,5);
    await page.setViewportSize({width:390,height:850});
    await sweep(page,90,115);
    await page.locator("#sphere").scrollIntoViewIfNeeded();
    assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),true);
    assert.equal(await page.locator("#faceCircle").isVisible(),true);
    await image(page,"narrow");
    assert.deepEqual(errors,[]);
    assert.equal(requests.filter(url=>/^https?:/.test(url)).length,0);

    if(out) {
      await fs.writeFile(path.join(out,"browser-poses.json"),JSON.stringify(poses));
      if(process.env.PA_POINTING_CAPTURE_ANIMATION==="1"){
        const frames=path.join(out,"frames");
        await fs.mkdir(frames,{recursive:true});
        await page.setViewportSize({width:1280,height:960});
        await page.getByRole("button",{name:"Partial pointing",exact:true}).click();
        await slide(page,5);
        await page.evaluate(()=>pointingLab.setCamera("iso"));
        for(let i=0;i<64;i++){
          await sweep(page,i<32?0:90,360*(i%32)/31);
          assert.match(await page.locator("#v2story").innerText(),/Fixed arm/);
          await page.screenshot({path:path.join(frames,String(i).padStart(3,"0")+".png"),animations:"disabled"});
        }
      }
    }
    console.log("Passed offline browser checks for modes, exact seam/poles, fixed-query invariants, camera, saved replay, V3 sections and morph, narrow layout and print.");
  } finally { await browser.close(); }
}
main().catch(error=>{console.error(error);process.exitCode=1;});
