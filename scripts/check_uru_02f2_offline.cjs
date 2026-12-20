"use strict";
const assert = require("node:assert/strict");
const crypto = require("node:crypto");
const fs = require("node:fs/promises");
const path = require("node:path");
const {pathToFileURL} = require("node:url");
const {chromium} = require(process.env.PA_POINTING_PLAYWRIGHT || "playwright");
const [offlineRoot, liveOrigin, output] = process.argv.slice(2);
const lab = "/index.html?lab=v2&family=A&workspace=limited&experiment=02f2";
const digest = bytes => crypto.createHash("sha256").update(bytes).digest("hex");
const withStudy = (url,study) => {
  const route = new URL(url);
  route.searchParams.set("study",JSON.stringify(study));
  return route.href;
};
const fileRoute = root => pathToFileURL(path.join(root,"lab","index.html")).href+lab.slice(lab.indexOf("?"));
const render = page => page.evaluate(() => {
  const s = window.uru02f2Lab.snapshot();
  const view = window.pointingLab.getView();
  return {
    p:s.p,abc:s.abc,stops:s.stops,angles:s.angles,heading:s.heading,plane:s.plane,
    counts:s.counts,pinState:s.pinState,gridState:s.gridState,
    request:s.record?.request_id,receipt:s.record?.receipt_json,
    status:s.record?.status,strict:s.record?.strict_status,
    witness:document.querySelector("#arm").dataset.f2WitnessId,
    inspection:document.querySelector("#f2TableTarget").textContent,
    section:s.section?.grid.grid_id,camera:view.cam,
    layer:document.querySelector("#workspaceGroup").value,
    mode:document.querySelector("#f2Display").value,
  };
});

async function main(){
  if(!offlineRoot||!liveOrigin||!output)throw Error("Use check_uru_02f2_offline.cjs OFFLINE_ROOT LIVE_BASE_URL NEW_OUTPUT");
  assert.ok(offlineRoot.includes(" "),"test real extraction in a path with spaces");
  await fs.mkdir(output,{recursive:true});
  const root=path.resolve(offlineRoot);
  const browser=await chromium.launch({headless:true,executablePath:process.env.PA_POINTING_CHROME,
    args:["--disable-background-networking","--no-first-run"]});
  const errors=[],offlineNetwork=[];
  const offline=async()=>{
    const context=await browser.newContext({offline:true,viewport:{width:1440,height:900},acceptDownloads:true});
    const page=await context.newPage();
    page.on("pageerror",e=>errors.push(String(e)));
    page.on("request",r=>{if(/^https?:/.test(r.url()))offlineNetwork.push(r.url());});
    return {context,page};
  };
  const load=async(page,grade="YES",witness)=>{
    await page.waitForFunction(({grade,witness})=>{
      const s=window.uru02f2Lab?.snapshot();
      return s?.gridState==="ready"&&s.record?.strict_status===grade&&
        document.querySelector("#arm").dataset.f2Assembly===String(grade==="YES")&&
        (!witness||document.querySelector("#arm").dataset.f2WitnessId===witness);
    },{grade,witness},{timeout:180000,polling:100});
    return render(page);
  };
  const download=async(page,selector,name)=>{
    const [file]=await Promise.all([page.waitForEvent("download"),page.locator(selector).click()]);
    const report=path.join(output,name);
    await file.saveAs(report);
    return fs.readFile(report);
  };
  const importStudy=(page,bytes,name)=>page.locator("#f2StudyInput").setInputFiles({
    name:name+".json",mimeType:"application/json",buffer:Buffer.isBuffer(bytes)?bytes:Buffer.from(JSON.stringify(bytes))
  });
  const compare=(baseline,next)=>assert.deepEqual(next,baseline);
  try{
    const {context,page}=await offline();
    await page.goto(pathToFileURL(path.join(root,"index.html")).href);
    const native=page.getByRole("link",{name:/W · wrist contact at/}).first();
    assert.equal(await native.count(),1);
    await native.click();
    const known=await load(page);
    assert.deepEqual(known.p,[0,.5,1]);
    assert.ok(known.witness);
    const point=await download(page,"#f2PinReceipt","01-canonical-point.json");
    const csv=await download(page,"#downloadWorkspaceMesh","02-native-section.csv");
    const raw=await download(page,"#f2ExportStudy","03-exported-study.json");
    const study=JSON.parse(raw);
    assert.equal(study.schema,"uru.02f2.study.v1");
    assert.equal(study.evidence.receipt_json,point.toString());
    assert.equal(csv.toString().trimEnd().split("\n").length,730);
    await page.locator(".workspace-panel").screenshot({path:path.join(output,"04-offline-known-section.png")});
    await context.close();

    const clean=await offline();
    await clean.page.goto(fileRoute(root));
    await clean.page.locator("#f2StudyInput").waitFor({state:"attached"});
    await importStudy(clean.page,raw,"genuine");
    await clean.page.waitForFunction(()=>/same checked point receipt/i.test(document.querySelector("#f2StudyReadout")?.textContent));
    const reinstated=await load(clean.page,"YES",known.witness);
    compare(known,reinstated);
    const restoredPoint=await download(clean.page,"#f2PinReceipt","05-restored-point.json");
    const restoredCSV=await download(clean.page,"#downloadWorkspaceMesh","06-restored-section.csv");
    assert.deepEqual(restoredPoint,point);
    assert.deepEqual(restoredCSV,csv);

    // The file is a candidate, while the dependency-complete archive provides
    // independently checked evidence for the exact same physical query.
    const changedReceipt=JSON.parse(raw);
    changedReceipt.evidence.receipt_json+=" ";
    await importStudy(clean.page,changedReceipt,"altered-receipt");
    await clean.page.waitForFunction(()=>/receipt.*(changed|does not|mismatch)|changed.*receipt/i
      .test(document.querySelector("#f2StudyReadout")?.textContent));
    compare(known,await load(clean.page,"YES",known.witness));
    assert.deepEqual(await download(clean.page,"#f2PinReceipt","07-rechecked-point.json"),point);
    const changedInput=JSON.parse(raw);
    changedInput.input.stops[3]=[-88.777,88.777];
    await importStudy(clean.page,changedInput,"unrecorded-profile");
    await clean.page.waitForFunction(()=>{
      const s=window.uru02f2Lab?.snapshot();
      return s?.stops?.[3]?.[0]===-88.777&&s.pinState==="unavailable"&&s.gridState==="unavailable";
    },null,{timeout:30000});
    const unverified=await render(clean.page);
    assert.equal(unverified.status,undefined);
    assert.equal(unverified.request,undefined);
    assert.equal(unverified.witness,"");
    assert.equal(await clean.page.locator("#f2PinReceipt").isDisabled(),true);
    assert.equal(await clean.page.locator("#downloadWorkspaceMesh").isDisabled(),true);
    await clean.context.close();

    // A fresh live process recalculates the exact study without relying on
    // assets loaded in a different browser profile.
    const online=await browser.newContext({viewport:{width:1440,height:900},acceptDownloads:true});
    const live=await online.newPage();
    live.on("pageerror",e=>errors.push(String(e)));
    await live.goto(withStudy(new URL(lab,liveOrigin).href,study));
    const recomputed=await load(live,"YES",known.witness);
    compare(known,recomputed);
    assert.deepEqual(await download(live,"#downloadWorkspaceMesh","08-live-section.csv"),csv);
    assert.deepEqual(await download(live,"#f2PinReceipt","09-live-point.json"),point);
    await online.close();

    // A missing or corrupted replay shard affects the grid, not independent pin
    // evidence. Mutate only fresh copies of the dependency-complete extraction.
    const fixtures=await fs.readdir(path.join(root,"studies"));
    const studies=await Promise.all(fixtures.filter(name=>name.endsWith(".json")).map(async name=>
      JSON.parse(await fs.readFile(path.join(root,"studies",name),"utf8"))));
    const volume=studies.find(row=>row.input.abc.join(",")==="1,1,0.25"&&
      row.input.stops[3]?.[0]===-165&&row.view.mode==="volume"&&row.view.plane.n===27);
    assert.ok(volume,"W released 27³ study exists");
    const chunk="W-released-27-000729.js";
    const shard=path.join("lab","uru_02f2","replay",chunk);
    const integrity=[];
    for(const mutation of ["removed","corrupted"]){
      const copy=await fs.mkdtemp(path.join(path.dirname(path.resolve(output)),"Offline replay "+mutation+" "));
      await fs.cp(root,copy,{recursive:true,mode:fs.constants.COPYFILE_FICLONE});
      if(mutation==="removed")await fs.unlink(path.join(copy,shard));
      else {
        const source=await fs.readFile(path.join(copy,shard),"utf8");
        assert.match(source,/uru02f2AcceptChunk/);
        await fs.writeFile(path.join(copy,shard),source.replace("evidence_hash","changed_hash"));
      }
      const fault=await offline();
      await fault.page.goto(withStudy(fileRoute(copy),volume));
      await fault.page.waitForFunction(()=>{
        const s=window.uru02f2Lab?.snapshot();
        return s?.record&&s.gridState==="unavailable";
      },null,{timeout:60000,polling:100});
      const result=await render(fault.page);
      assert.equal(result.status,"YES");
      assert.ok(result.section);
      assert.equal(result.counts.MISSING,729);
      assert.equal(Object.values(result.counts).reduce((a,b)=>a+b),19683);
      const missing=await fault.page.evaluate(()=>window.uru02f2Lab.snapshot().section.rows
        .flatMap((row,index)=>row?[]:[index]));
      assert.deepEqual(missing,Array.from({length:729},(_,i)=>729+i));
      assert.equal(await fault.page.locator("#f2PinReceipt").isDisabled(),false);
      integrity.push({mutation,chunk,request:result.request,completed:19683-result.counts.MISSING,
        missingStart:missing[0],missingEnd:missing.at(-1)});
      await fault.context.close();
    }
    assert.deepEqual(errors,[]);
    assert.deepEqual(offlineNetwork,[]);
    await fs.writeFile(path.join(output,"offline-replay-browser.json"),JSON.stringify({
      status:"PASS",engine:browser.version(),cleanProfile:true,receiptSHA256:digest(point),sectionSHA256:digest(csv),
      exportedStudySHA256:digest(raw),known:{...known,receipt:undefined},
      alteredReceiptRejected:true,unknownProfileHidden:true,integrity,errors,offlineNetwork
    },null,2)+"\n");
    console.log("PASS: offline and live reopen identical physical evidence and downloadable bytes; receipt, changed stop and shard mutations invalidate only affected assertions.");
  }finally{await browser.close();}
}
main().catch(e=>{console.error(e);process.exitCode=1;});

