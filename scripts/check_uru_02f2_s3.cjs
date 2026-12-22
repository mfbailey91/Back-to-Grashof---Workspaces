"use strict";
const assert = require("node:assert/strict");
const fs = require("node:fs/promises");
const path = require("node:path");
const {chromium} = require(process.env.PA_POINTING_PLAYWRIGHT || "playwright");

async function main() {
  const [origin, output] = process.argv.slice(2);
  if (!origin || !output) throw Error("Use check_uru_02f2_s3.cjs BASE_URL NEW_OUTPUT");
  await fs.mkdir(output, {recursive:true});
  const browser = await chromium.launch({headless:true, executablePath:process.env.PA_POINTING_CHROME,
    args:["--disable-background-networking","--no-first-run"]});
  const context = await browser.newContext({viewport:{width:1440,height:900}, acceptDownloads:true});
  const page = await context.newPage();
  const requests=[], errors=[];
  page.on("pageerror", error => errors.push(String(error)));
  page.on("request", request => {
    const route = new URL(request.url()).pathname;
    if (route.startsWith("/api/02f2/")) requests.push({route, body:request.postDataJSON()});
  });
  // Keep the server-calculated response intact while simulating a transport
  // that delivers out of order even after its caller aborts.
  await page.addInitScript(() => {
    const fetchActual = window.fetch.bind(window);
    const gates = new Map();
    window.f2BrowserDelay = {
      observed:{},
      arm(name, route, match) {
        gates.set(name, {route, match});
      },
      release(name) {
        gates.get(name)?.release();
      }
    };
    window.fetch = async (input, init) => {
      const route = new URL(input, location.href).pathname;
      for (const [name, gate] of gates) {
        if (gate.used || gate.route !== route || !init?.body) continue;
        const body = JSON.parse(init.body);
        const match = gate.match;
        if (match.start !== undefined && body.start !== match.start) continue;
        if (match.target && JSON.stringify(body.request.p) !== JSON.stringify(match.target)) continue;
        if (match.wrist && JSON.stringify((body.request||body).stops[3].map(Number)) !== JSON.stringify(match.wrist)) continue;
        gate.used = true;
        const resume = new Promise(resolve => {gate.release = resolve;});
        const options = {...init};
        delete options.signal;
        const response = await fetchActual(input, options);
        const reply = await response.clone().json();
        window.f2BrowserDelay.observed[name] = {body, status:response.status, reply:{
          revision:reply.revision, selection:reply.selection, start:reply.start,
          count:reply.rows?.length, decision:reply.record?.strict_status, request:reply.record?.request_id}};
        await resume;
        window.f2BrowserDelay.observed[name].delivered=true;
        return response;
      }
      return fetchActual(input, init);
    };
  });
  const x0 = [0,.5,1], x1 = [0,-.5,1];
  const snapshot = () => page.evaluate(() => window.uru02f2Lab.snapshot());
  const hold = (name, route, match) => page.evaluate(({name, route, match}) =>
    window.f2BrowserDelay.arm(name,"/api/02f2/"+route,match), {name,route,match});
  const held = async (name) => {
    await page.waitForFunction(name => window.f2BrowserDelay.observed[name]?.status === 200, name);
    return page.evaluate(name => window.f2BrowserDelay.observed[name], name);
  };
  const release = async name => {
    await page.evaluate(name => window.f2BrowserDelay.release(name), name);
    await page.waitForFunction(name => window.f2BrowserDelay.observed[name]?.delivered, name);
    await page.evaluate(() => new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve))));
  };
  async function ready(revision, target, section = true) {
    await page.waitForFunction(({revision,target,section}) => {
      const s=window.uru02f2Lab?.snapshot();
      return s?.revision>=revision && JSON.stringify(s.p)===JSON.stringify(target) &&
        s.record && (!section || s.gridState==="ready");
    }, {revision,target,section}, {timeout:180000});
    return snapshot();
  }
  async function apply(wrist) {
    await page.locator("#f2WristLower").fill(String(wrist[0]));
    await page.locator("#f2WristUpper").fill(String(wrist[1]));
    await page.locator("#f2ApplyProfile").click();
  }
  async function pick(y) {
    const pane = page.locator("#workspace");
    const [w,h] = await pane.evaluate(el => [el.clientWidth,el.clientHeight]);
    const scale = Math.min(w,h)*.46/(2.25*1.12);
    await pane.click({position:{x:w/2+y*scale,y:h/2-scale}});
  }
  async function capture(name) {
    await page.screenshot({path:path.join(output,name+".png"),fullPage:true,animations:"disabled"});
  }
  async function download(selector,name) {
    const [artifact] = await Promise.all([page.waitForEvent("download"),page.locator(selector).click()]);
    const file=path.join(output,name);
    await artifact.saveAs(file);
    return fs.readFile(file,"utf8");
  }
  const identity = state => ({
    p:state.p, revision:state.revision, selection:state.selection,
    request:state.record.request_id, status:state.record.strict_status, counts:state.counts
  });
  const solveCount = () => requests.filter(r => /\/(point|grid)$/.test(r.route)).length;
  const evidence = async () => ({
    poseId:await page.locator("#arm").getAttribute("data-f2-witness-id"),
    poseDrawn:await page.locator("#arm").getAttribute("data-f2-assembly"),
    evidenceId:await page.locator("#workspaceReachEvidence").getAttribute("data-f2-request-id")
  });
  try {
    await page.goto(new URL("/index.html?lab=v2&family=A&workspace=limited&experiment=02f2",origin).href);
    const initial=await ready(0,x0);
    await hold("firstProfile","point",{target:x0,wrist:[-90,90]});
    await apply([-90,90]);
    const first = await held("firstProfile");
    assert.equal(first.reply.decision,"YES");
    await apply([-89,89]);
    const narrowed = await ready(initial.revision+2,x0);
    assert.equal(narrowed.record.strict_status,"NO");
    await capture("01-intermediate-no");
    await pick(x1[1]);
    await apply([-90,90]);
    const last = await ready(initial.revision+3,x1);
    assert.equal(last.record.strict_status,"YES");
    assert.notEqual(last.record.request_id,first.reply.request);
    const lastView=await evidence();
    const latestReceipt=await download("#f2PinReceipt","02-before-late-profile.json");
    await release("firstProfile");
    assert.deepEqual(identity(await snapshot()),identity(last));
    assert.deepEqual(await evidence(),lastView);
    assert.equal(await download("#f2PinReceipt","03-after-late-profile.json"),latestReceipt);
    await capture("04-newest-profile-only");

    await hold("oldSelection","point",{target:x0,wrist:[-90,90]});
    const beforeSelection=solveCount();
    await pick(x0[1]);
    const oldSelection=await held("oldSelection");
    await pick(x1[1]);
    const newSelection=await ready(last.revision,x1);
    const newView=await evidence();
    await release("oldSelection");
    assert.equal(oldSelection.reply.revision,last.revision);
    assert.notEqual(oldSelection.reply.request,newSelection.record.request_id);
    assert.equal(solveCount()-beforeSelection,2,"a point pick rescheduled the plane");
    assert.deepEqual(identity(await snapshot()),identity(newSelection));
    assert.deepEqual(await evidence(),newView);

    const beforeCamera = solveCount();
    const camera=await page.evaluate(() => window.pointingLab.getView().cam);
    await page.locator("[data-camera=side]").click();
    const side=await page.evaluate(() => window.pointingLab.getView().cam);
    assert.notDeepEqual(side,camera);
    assert.equal(solveCount(),beforeCamera,"a camera move recalculated physical evidence");
    assert.deepEqual(identity(await snapshot()),identity(newSelection));

    const fresh=[-88.43,87.67];
    await hold("lateChunk","grid",{start:192,wrist:fresh});
    await apply(fresh);
    const lateChunk=await held("lateChunk");
    assert.equal(lateChunk.reply.count,192);
    const beforeStop=await snapshot();
    assert.equal(beforeStop.counts.MISSING,537);
    const cancellation=page.waitForResponse(response => new URL(response.url()).pathname === "/api/02f2/cancel" &&
      response.request().postDataJSON().job === lateChunk.body.job);
    await page.locator("#f2StopGrid").click();
    const canceled=await cancellation;
    assert.equal(canceled.ok(),true);
    assert.equal((await snapshot()).gridState,"partial");
    await release("lateChunk");
    const partial=await snapshot();
    assert.equal(partial.gridState,"partial");
    assert.deepEqual(partial.counts,beforeStop.counts);
    assert.equal(partial.section.rows.filter(row=>row===null).length,537);
    assert.equal(partial.section.rows.filter(Boolean).length,192);
    assert.equal(Object.values(partial.counts).reduce((a,b)=>a+b,0),729);
    const csv=await download("#downloadWorkspaceMesh","05-partial-section.csv");
    assert.equal(csv.trimEnd().split("\n").length,730);
    assert.equal(csv.trimEnd().split("\n").slice(1).filter(row=>row.includes(",MISSING,")).length,537);
    await capture("06-partial-grid");
    const startResume=requests.length;
    await page.locator("#f2ResumeGrid").click();
    const restored=await ready(partial.revision,x1);
    assert.equal(restored.counts.MISSING,0);
    assert.equal(restored.section.grid.grid_id,partial.section.grid.grid_id);
    assert.deepEqual(restored.section.rows.slice(0,192),partial.section.rows.slice(0,192));
    const resumed = requests.slice(startResume).filter(r=>r.route.endsWith("/grid"));
    assert.equal(resumed[0].body.start,192);
    assert.equal(resumed.reduce((a,b)=>a+b.body.count,0),537);
    assert.notEqual(resumed[0].body.job,lateChunk.body.job);
    assert.deepEqual(errors,[]);
    await capture("07-resumed-grid");
    await fs.writeFile(path.join(output,"s3-browser.json"),JSON.stringify({
      status:"PASS", engine:browser.version(), first, newest:identity(last), finalPaint:lastView,
      oldSelection, newestSelection:identity(newSelection), camera:{before:camera,after:side,solverCalls:solveCount()>=beforeCamera?0:null},
      lateChunk,cancelResponse:await canceled.json(),partial:partial.counts,resumed:restored.counts,
      resumedStarts:resumed.map(r=>r.body.start),errors
    },null,2)+"\n");
    console.log("PASS: genuine stale profile and pin replies suppressed; camera makes zero solver calls; cancel keeps 192 and exports 537 missing, then resume computes only missing centers.");
  } finally { await browser.close(); }
}

main().catch(error=>{console.error(error);process.exitCode=1;});

