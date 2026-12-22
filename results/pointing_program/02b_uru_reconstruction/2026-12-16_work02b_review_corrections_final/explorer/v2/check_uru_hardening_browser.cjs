/* Offline browser boundary checks for Work 01A decision and witness labels. */
"use strict";

const assert = require("node:assert/strict");
const fs = require("node:fs/promises");
const path = require("node:path");
const {pathToFileURL} = require("node:url");
const {chromium} = require(process.env.PA_POINTING_PLAYWRIGHT || "playwright");

const root = path.resolve(process.argv[2] || __dirname);
const output = process.argv[3];
const artifact = pathToFileURL(path.join(root,"index.html")).href;
const query = values => artifact+"?lab=v2&mode=sweep&"+new URLSearchParams(values);

async function snapshot(page,name) {
  if (!output) return;
  await fs.mkdir(output,{recursive:true});
  await page.screenshot({path:path.join(output,name+".png"),animations:"disabled",fullPage:true});
}

async function read(page) {
  return page.evaluate(() => ({
    pointing:pointingLab.getPointing(),
    displayed:pointingLab.getDisplayedPose(),
    circle:document.querySelector("#circleCoverage").textContent,
    sphere:document.querySelector("#sphereCoverage").textContent,
    request:document.querySelector("#requestCoverage").textContent,
    preview:document.querySelector(".preview-result").textContent,
    previewKind:document.querySelector(".preview-result").dataset.pose,
    previewCoverage:document.querySelector(".preview-result").dataset.coverage,
    armDecision:document.querySelector("#arm").dataset.decision,
    armAssembled:document.querySelector("#arm").dataset.assembled,
  }));
}

async function main() {
  const browser = await chromium.launch({
    headless:true,
    executablePath:process.env.PA_POINTING_CHROME,
  });
  try {
    const page = await browser.newPage({offline:true,viewport:{width:1360,height:980}});
    const errors=[];
    const requests=[];
    const poses=[];
    page.on("pageerror",error=>errors.push(error.message));
    page.on("console",message=>{if(message.type()==="error")errors.push(message.text());});
    page.on("request",request=>requests.push(request.url()));

    const cases = [
      {id:"c1",target:"0,0.75,0",beta:"90",circle:"full",direction:"yes"},
      {id:"c2-plus",target:"1e-14,0.75,0",beta:"90",circle:"partial",direction:"yes"},
      {id:"c2-minus",target:"1e-14,0.75,0",beta:"270",circle:"partial",direction:"no"},
      {id:"c3",target:"0,0.75000000000001,0",beta:"90",circle:"none",direction:"no"},
    ];
    for (const row of cases) {
      await page.goto(query({lengths:"1,0.25,1",target:row.target,lambda:"0",beta:row.beta}));
      const state=await read(page);
      assert.equal(state.pointing.sphere,"partial",row.id+" whole-sphere decision");
      assert.equal(state.pointing.circle.status,row.circle,row.id+" selected-circle decision");
      assert.equal(state.pointing.pose.decision,row.direction,row.id+" requested direction");
      assert.equal(state.armDecision,row.direction,row.id+" physical decision label");
      assert.equal(state.armAssembled,String(row.direction==="yes"),row.id+" physical witness");
      if (row.direction==="yes") {
        assert.equal(state.pointing.pose.valid,true,row.id+" FK-verified witness");
        assert.equal(state.displayed.pose.decision,"yes",row.id+" displayed affirmative decision");
        assert.equal(state.displayed.pose.valid,true,row.id+" displayed FK verification");
      } else {
        assert.equal(state.pointing.pose.valid,false,row.id+" excluded request has no verified pose");
        if (state.displayed.pose?.valid) {
          assert.equal(state.displayed.pose.decision,"yes",row.id+" fallback is independently feasible");
          assert.notDeepEqual(state.displayed.direction,state.pointing.direction,
            row.id+" fallback preserves a distinct request");
        }
      }
      if (state.displayed.pose?.valid && state.displayed.pose.decision==="yes") {
        poses.push({id:"work01a-"+row.id,lengths:[1,.25,1],
          p:state.displayed.target,d:state.displayed.direction,
          q:state.displayed.pose.jointAngles,W:state.displayed.pose.W});
      }
      await snapshot(page,"work01a-"+row.id);
    }

    await page.goto(query({
      lengths:"1,0.5,0.5",target:"2,0,0",lambda:"0",beta:"90",
      lambdaUncertaintyRad:"1e-16",
    }));
    const derived=await read(page);
    assert.equal(derived.pointing.sphere,"partial");
    assert.equal(derived.pointing.circle.status,"unknown");
    assert.equal(derived.pointing.pose.decision,"unknown");
    assert.equal(derived.armDecision,"unknown");
    assert.equal(derived.armAssembled,"false");
    assert.match(derived.circle,/Unresolved/i);
    assert.doesNotMatch(derived.preview,/Verified|Full pointing/i);
    await snapshot(page,"work01a-derived-plane");

    await page.goto(query({
      lengths:"1,0.8,0.3",target:"1.68,0,0",lambda:"0",beta:"220",
    }));
    const fallback=await read(page);
    if (fallback.displayed.pose?.valid) {
      assert.equal(fallback.displayed.pose.decision,"yes");
      assert.notEqual(fallback.previewKind,"unknown");
    }
    if (fallback.displayed.pose?.decision==="unknown") {
      assert.equal(fallback.displayed.pose.valid,false);
      assert.notMatch(fallback.preview,/Verified|feasible heading/i);
    }
    if (fallback.displayed.pose?.valid && fallback.displayed.pose.decision==="yes") {
      poses.push({id:"work01a-fallback-reference",lengths:[1,.8,.3],
        p:fallback.displayed.target,d:fallback.displayed.direction,
        q:fallback.displayed.pose.jointAngles,W:fallback.displayed.pose.W});
    }
    await snapshot(page,"work01a-fallback");

    // Changing only the opening section must leave the target and sphere set fixed.
    await page.goto(query({
      lengths:"1,0.8,0.3",target:"0.3,0,0",lambda:"0",beta:"90",
    }));
    const opening0=await read(page);
    await page.evaluate(()=>pointingLab.setSweep(90,90));
    const opening90=await read(page);
    assert.deepEqual(opening90.pointing.target,opening0.pointing.target);
    assert.deepEqual(opening90.pointing.sphereSet,opening0.pointing.sphereSet);
    assert.equal(opening0.pointing.circle.status,"partial");
    assert.equal(opening90.pointing.circle.status,"full");
    assert.equal(opening0.pointing.sphere,"partial");
    assert.equal(opening90.pointing.sphere,"partial");
    await snapshot(page,"work01a-opening-plane-90");

    assert.deepEqual(errors,[]);
    assert.equal(requests.filter(url=>/^https?:/i.test(url)).length,0);
    if (output) {
      await fs.writeFile(path.join(output,"browser-poses.json"),JSON.stringify(poses,null,2)+"\n");
    }
    console.log("Work 01A offline browser decisions, physical witnesses, resets, and fallbacks passed.");
  } finally {
    await browser.close();
  }
}

main().catch(error=>{console.error(error);process.exitCode=1;});
