"use strict";
const assert = require("node:assert/strict");
const fs = require("node:fs/promises");
const path = require("node:path");
const {createHash} = require("node:crypto");
const {chromium} = require(process.env.PA_POINTING_PLAYWRIGHT || "playwright");

// Browser-only inspection. Frozen truth is opened only after the live evidence
// and its files have been produced. The service gets the physical inputs alone.
const [origin, out, expectedLost] = process.argv.slice(2);
const hash = value => createHash("sha256").update(value).digest("hex");
const stops = [[-60,60],[-135,120],[15,145],[-90,90],[-165,165]];
const target = [0,.5,1];

function parseCSV(text) {
  const table = [];
  let row = [], cell = "", quoted = false;
  for (let i = 0; i < text.length; i++) {
    const c = text[i];
    if (c === '"') {
      if (quoted && text[i+1] === '"') {
        cell += '"';
        i++;
      } else quoted = !quoted;
    } else if (!quoted && (c === "," || c === "\n")) {
      row.push(c === "\n" ? cell.replace(/\r$/, "") : cell);
      cell = "";
      if (c === "\n") {
        table.push(row);
        row = [];
      }
    } else cell += c;
  }
  if (cell || row.length) table.push([...row, cell]);
  if (quoted || !table.length) throw new RangeError("Incomplete CSV");
  const [header, ...rows] = table;
  assert.equal(new Set(header).size, header.length);
  return rows.map(fields => {
    assert.equal(fields.length, header.length, "malformed CSV row");
    return Object.fromEntries(header.map((key, i) => [key, fields[i]]));
  });
}

function position(record) {
  return record?.lanes?.combined ?? record?.receipt?.lanes?.combined ??
         record?.decision?.lanes?.combined ?? record?.decision ?? record;
}

function sample(row) {
  const no = row.method === "ideal-shell" || row.method === "ideal_shell" ||
      /^(outside|outside_ideal|outside-ideal)$/i.test((row.position_status || row.status || row.position || row.state));
  return {
    i: Number(row.index),
    p: [Number(row.x), Number(row.y), Number(row.z)],
    status: no ? "OUTSIDE" : (row.position_status || row.status || row.position || row.state).toUpperCase(),
    row
  };
}

function sectionRows(buffer) {
  const rows = parseCSV(buffer.toString()).map(sample);
  assert.equal(rows.length, 729, "section CSV must include all 729 centers");
  assert.equal(new Set(rows.map(v => v.i)).size, 729, "duplicate index");
  assert.equal(new Set(rows.map(v => v.p.map(Number).join(","))).size, 729, "duplicate sample point");
  for (const row of rows) {
    assert.deepEqual(row.p,[0,2.25*(2*(row.i%27)+1-27)/27,2.25*(2*Math.floor(row.i/27)+1-27)/27]);
    assert.ok(["YES","NO","OUTSIDE","OPEN"].includes(row.status), "unknown status in completed section");
  }
  return rows.sort((a,b)=>a.i-b.i);
}

function tally(rows) {
  return Object.fromEntries(["YES","NO","OUTSIDE","OPEN"].map(k => [k,rows.filter(x=>x.status===k).length]));
}

async function one() {
  if (!origin || !out || !expectedLost) throw new Error("usage: check_uru_02f2_s1.cjs BASE_URL NEW_OUTPUT EXPECTED_LOST_CSV");
  await fs.mkdir(out, {recursive:true});
  const browser=await chromium.launch({headless:true,executablePath:process.env.PA_POINTING_CHROME,
    args:["--disable-background-networking","--no-first-run"]});
  const ctx=await browser.newContext({viewport:{width:1440,height:900},deviceScaleFactor:1,
    acceptDownloads:true,reducedMotion:"reduce"});
  const page=await ctx.newPage();
  const errors=[], network=[], outside=[];
  const base=new URL(origin);
  page.on("pageerror",e=>errors.push(String(e)));
  page.on("request",r=>{
    const u=new URL(r.url());
    if(!["http:","https:"].includes(u.protocol))return;
    if(u.origin!==base.origin)outside.push(u.href);
    if(!u.pathname.startsWith("/api/02f2/"))return;
    network.push({route:u.pathname,method:r.method(),body:r.postData()&&JSON.parse(r.postData())});
  });

  async function download(selector, name) {
    const [file] = await Promise.all([page.waitForEvent("download"), page.locator(selector).click()]);
    const dest = path.join(out,name);
    await file.saveAs(dest);
    return await fs.readFile(dest);
  }
  const snapshot=()=>page.evaluate(()=>window.uru02f2Lab.snapshot());
  const witness=state=>position(state.record)?.witness ?? position(state.record)?.pose ?? null;
  const camera=()=>page.evaluate(()=>window.pointingLab.getView().cam);
  const pixels = async id => hash(await page.locator(id).evaluate(e=>e.toDataURL()));

  async function waitReady(width,minRevision) {
    await page.waitForFunction(({width,minRevision})=>{
      const s=window.uru02f2Lab?.snapshot();
      const button=document.querySelector("#downloadWorkspaceMesh");
      const grade=document.querySelector("#workspaceReachEvidence")?.dataset.f2Status;
      return s?.revision>minRevision && Number(s.stops?.[3]?.[0])===width[0] &&
        Number(s.stops?.[3]?.[1])===width[1] && !!s.record && s.section?.complete &&
        (!s.referenceInput || s.referenceState==="ready") &&
        /^(YES|NO|OPEN|CONFLICT)$/i.test(grade??"") && !!button && !button.disabled;
    },{width,minRevision},{timeout:240000});
    return await snapshot();
  }

  async function capture(name,width,minRevision) {
    const s=await waitReady(width,minRevision);
    assert.deepEqual(s.p,target);
    assert.deepEqual(s.abc,[1,1,.25]);
    const raw=await download("#downloadWorkspaceMesh",name+".csv");
    const exported=await download("#f2PinReceipt",name+".json");
    const csv=sectionRows(raw);
    const reach=position(s.record);
    const view=await page.screenshot({fullPage:true,path:path.join(out,name+".png"),animations:"disabled"});
    return {s,reach,csv,raw,exported,screen:hash(view),ideal:await pixels("#workspaceIdeal"),
      limited:await pixels("#workspace"),camera:await camera(),
      arm:await page.locator("#arm").evaluate(el=>({...el.dataset})),
      text:await page.locator("#workspaceReachEvidence").textContent()};
  }

  async function apply(lo,hi) {
    await page.locator("#f2WristLower").fill(String(lo));
    await page.locator("#f2WristUpper").fill(String(hi));
    await page.locator("#f2ApplyProfile").click();
  }

  try{
    const url=new URL("/index.html",base);
    const params=new URLSearchParams({lab:"v2",family:"A",workspace:"limited",experiment:"02f2",
      stops:JSON.stringify(stops)});
    url.search=params;
    await page.goto(url.href);
    await page.waitForFunction(()=>!!window.uru02f2Lab?.snapshot);
    await page.evaluate(()=>{window.__f2SameDocument="native-lab-02f2";});
    const before=await capture("W-q4-90",[-90,90],-1);
    assert.equal(before.reach.status,"YES");
    assert.equal(before.reach.strict_status,"YES");
    assert.equal(before.arm.f2Assembly,"true");
    assert.equal(before.arm.f2WitnessId,witness(before.s)?.witness_id);
    assert.ok(witness(before.s),"contact evidence lacks its articulated witness");
    assert.deepEqual(tally(before.csv),{YES:143,NO:434,OUTSIDE:152,OPEN:0});
    assert.ok(witness(before.s).active_stops?.[3]?.some(Boolean),"wrist contact must remain active");
    await apply(-89,89);
    const after=await capture("W-q4-89",[-89,89],before.s.revision);
    assert.equal(after.reach.status,"NO");
    assert.equal(after.reach.strict_status,"NO");
    assert.equal(witness(after.s),null);
    assert.equal(after.arm.f2Assembly,"false");
    assert.equal(after.arm.f2WitnessId,"");
    assert.deepEqual(tally(after.csv),{YES:107,NO:470,OUTSIDE:152,OPEN:0});
    assert.deepEqual(after.camera,before.camera);
    assert.equal(after.ideal,before.ideal,"ideal pane changed when only stops changed");
    assert.notEqual(after.limited,before.limited,"limited workspace did not repaint");
    assert.notEqual(after.raw.toString(),before.raw.toString());
    assert.notEqual(after.exported.toString(),before.exported.toString());
    const lost=[], gains=[], outsideParity=[];
    for(const [i,a] of before.csv.entries()){
      const b=after.csv[i];
      assert.deepEqual(a.p,b.p);
      if(a.status==="YES" && b.status==="NO")lost.push({i:a.i,p:a.p});
      if(a.status==="NO" && b.status==="YES")gains.push({i:a.i,p:a.p});
      if((a.status==="OUTSIDE") !== (b.status==="OUTSIDE"))outsideParity.push(i);
    }
    assert.deepEqual(gains,[]);
    assert.deepEqual(outsideParity,[]);
    assert.equal(lost.length,36);
    const truth = parseCSV(await fs.readFile(expectedLost,"utf8")).map(row=>({i:Number(row.index),
      p:[Number(row.x), Number(row.y), Number(row.z)]}));
    assert.deepEqual(lost,truth,"incorrect per-center lost set");

    await page.locator("#f2UndoProfile").click();
    const restored=await capture("W-q4-90-restored",[-90,90],after.s.revision);
    assert.deepEqual(restored.camera,before.camera);
    assert.equal(restored.ideal,before.ideal);
    assert.equal(restored.reach.status,"YES");
    assert.deepEqual(witness(restored.s),witness(before.s),"undo failed to recover the same checked pose");
    assert.deepEqual(restored.raw,before.raw,"undo changed the proof-backed CSV");
    assert.deepEqual(restored.exported,before.exported,"undo failed to recover the same receipt");
    const called=network.length;
    await apply(-88.625,88.875);
    const asym=await capture("W-q4-asymmetric",[-88.625,88.875],restored.s.revision);
    assert.equal(asym.ideal,before.ideal);
    assert.deepEqual(asym.camera,before.camera);
    assert.equal(await page.evaluate(()=>window.__f2SameDocument),"native-lab-02f2","opt-in replaced the Lab document");
    assert.ok(network.slice(called).some(v=>v.route.endsWith("/point")&&v.method==="POST"),
      "uncached asymmetric profile did not call the live point service");
    assert.ok(network.slice(called).some(v=>v.route.endsWith("/grid")&&v.method==="POST"),
      "uncached asymmetric profile did not call the live section service");
    assert.deepEqual(errors,[]);
    assert.deepEqual(outside,[]);
    await fs.writeFile(path.join(out,"W-q4-lost.csv"),
      "index,x,y,z,q4_pm90,q4_pm89\n"+lost.map(v=>[v.i,...v.p,"YES","NO"].join(",")).join("\n")+"\n");
    await fs.writeFile(path.join(out,"s1-browser.json"),JSON.stringify({status:"PASS",engine:browser.version(),
      url:page.url(),states:[before,after,restored,asym].map(entry=>({revision:entry.s.revision,
        stops:entry.s.stops,position:entry.reach.status,grade:entry.reach.strict_status,counts:tally(entry.csv),
        ideal:entry.ideal,limited:entry.limited,camera:entry.camera,arm:entry.arm,receipt:hash(entry.exported),
        csv:hash(entry.raw),screen:entry.screen})),lost,gains,outsideParity,network:network.map(r=>({route:r.route,
        method:r.method})),errors},null,2)+"\n");
    console.log("PASS: native W edit, 36 exact lost centers, receipts and downloads, undo, and live asymmetric profile.");
  }finally{await browser.close();}
}
one().catch(error=>{console.error(error);process.exitCode=1;});