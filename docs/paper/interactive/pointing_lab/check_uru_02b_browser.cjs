/* Offline real-browser checks and visual evidence for Work 02B. */
"use strict";

const assert=require("node:assert/strict");
const crypto=require("node:crypto");
const fs=require("node:fs/promises");
const path=require("node:path");
const {pathToFileURL}=require("node:url");
const {chromium}=require(process.env.PA_POINTING_PLAYWRIGHT||"playwright");

const root=path.resolve(process.argv[2]||__dirname);
const output=process.argv[3]&&path.resolve(process.argv[3]);
const controls=require(path.join(root,"uru_02b_controls.json"));
const artifact=pathToFileURL(path.join(root,"uru.html")).href;
const close=(a,b,tolerance=1e-9)=>assert.ok(Math.abs(a-b)<=tolerance,`${a} versus ${b}`);

async function fillVector(page,id,values){
  const inputs=page.locator(`#${id} input`);
  assert.equal(await inputs.count(),values.length,`${id} vector arity`);
  for(let i=0;i<values.length;i++)await inputs.nth(i).fill(String(values[i]));
}
async function rebuild(page){await page.locator("#apply").click();}
async function capture(page,name,record){
  if(!output)return;
  const destination=path.join(output,name+".png");
  await page.screenshot({path:destination,animations:"disabled",fullPage:true});
  record.screenshots.push(path.basename(destination));
}
async function downloadedText(page,locator){
  const [download]=await Promise.all([page.waitForEvent("download"),locator.click()]);
  const saved=await download.path();
  assert(saved,"completed download has no retained file");
  return {name:download.suggestedFilename(),text:await fs.readFile(saved,"utf8")};
}
async function alphaCensus(page,selector){
  return page.locator(selector).evaluate(canvas=>{
    const pixels=canvas.getContext("2d").getImageData(0,0,canvas.width,canvas.height).data;
    let painted=0,translucent=0;
    for(let index=3;index<pixels.length;index+=4){
      if(pixels[index])painted++;
      if(pixels[index]>0&&pixels[index]<255)translucent++;
    }
    return {painted,translucent};
  });
}

async function main(){
  if(output)await fs.mkdir(output,{recursive:true});
  const browser=await chromium.launch({headless:true,executablePath:process.env.PA_POINTING_CHROME});
  const errors=[],requests=[];
  const record={schema:"uru_02b_offline_browser_v1",checks:{},screenshots:[]};
  try{
    const context=await browser.newContext({offline:true,viewport:{width:1360,height:980},acceptDownloads:true});
    const watch=page=>{
      page.on("pageerror",error=>errors.push(error.message));
      page.on("console",message=>{if(message.type()==="error")errors.push(message.text());});
      page.on("request",request=>requests.push(request.url()));
    };
    const page=await context.newPage();watch(page);
    await page.goto(artifact);assert.match(await page.title(),/URU/);

    // Authored decimal contacts must retain their exact provenance through
    // the visible controls and the saved JSON, not only in a direct solver
    // call.  These two controls deliberately reverse under rounded routing.
    const authored=[];
    for(const control of controls.boundary_requests){
      await page.locator("#profile").selectOption(control.profile);
      await fillVector(page,"lengths",control.lengths);
      await fillVector(page,"target",control.position);
      await fillVector(page,"direction",control.direction);
      await rebuild(page);
      assert.equal(await page.locator("#answer").getAttribute("data-kind"),control.expected,
        control.id);
      const saved=JSON.parse((await downloadedText(page,page.locator("#save"))).text);
      assert.equal(saved.solution.status,control.expected,control.id+" saved solution");
      assert.equal(saved.request.target_provenance,"authored-decimal");
      assert.equal(saved.request.direction_provenance,"authored-decimal");
      authored.push({id:control.id,decision:saved.solution.status});
    }
    record.checks.authored_boundaries=authored;

    // Exact W narrow exclusion and canonical saved request.
    await fillVector(page,"lengths",[1,1,.25]);
    await page.locator("#profile").selectOption("worked");
    await fillVector(page,"target",[0,1,0]);await rebuild(page);
    assert.equal(await page.locator("#lstate").getAttribute("data-kind"),"NONE");
    assert.equal((await page.locator("#lstate").innerText()).trim(),"Unreachable");
    assert.equal(await page.locator("#answer").getAttribute("data-kind"),"NO");
    assert.match(await page.locator("#witness").innerText(),/Position NO .*direct search UNKNOWN/i);
    const narrowHref=await page.locator("#idealLink").getAttribute("href");
    const narrowPayload=JSON.parse(new URL(narrowHref,artifact).searchParams.get("uru02b"));
    assert.deepEqual(narrowPayload.target,[0,1,0]);assert.equal(narrowPayload.profile,"worked");
    const narrowDownload=await downloadedText(page,page.locator("#save"));
    const narrowRecord=JSON.parse(narrowDownload.text);
    assert.equal(narrowRecord.limited,"NONE");
    assert.equal(narrowRecord.position_evidence.decision,"NO");
    assert.equal(narrowRecord.position_evidence.direct_decision,"UNKNOWN");
    await capture(page,"uru-02b-narrow-side-by-side",record);
    record.checks.narrow={classification:"NONE",position:"NO",direction:"NO"};
    const wIntegrated=await context.newPage();watch(wIntegrated);
    await wIntegrated.goto(new URL(narrowHref,artifact).href);
    assert.equal(await wIntegrated.locator("#workspaceExample").inputValue(),"W");
    const wReturn=await wIntegrated.locator("#uruCompare").getAttribute("href");
    const wPayload=JSON.parse(new URL(wReturn,wIntegrated.url()).searchParams.get("uru02b"));
    assert.equal(wPayload.geometry_id,"W");assert.deepEqual(wPayload.lengths,[1,1,.25]);
    record.checks.w_roundtrip={geometry_id:"W",lengths:[1,1,.25]};
    await wIntegrated.close();

    // The preferred V2 shell remains the primary Family-A experience: its
    // physical robot, motion controls and shared camera surround the new
    // side-by-side Ideal / Joint-limited workspace comparison.  Both mesh
    // panes retain translucent pixels rather than reverting to opaque plates.
    const v2=await context.newPage();watch(v2);
    await v2.goto(pathToFileURL(path.join(root,"index.html")).href+"?lab=v2&family=A");
    assert.equal(await v2.locator("#workspaceRoute").inputValue(),"limited");
    assert.equal(await v2.locator("#arm").isVisible(),true);
    assert.equal(await v2.locator("#playpause").isVisible(),true);
    assert((await v2.locator("#sliders input[type=range]").count())>=8);
    assert.equal(await v2.locator("#workspaceCompare .workspace-pane").count(),2);
    assert.equal(await v2.locator("#workspaceIdeal").isVisible(),true);
    assert.equal(await v2.locator("#workspace").isVisible(),true);
    const idealAlpha=await alphaCensus(v2,"#workspaceIdeal");
    const limitedAlpha=await alphaCensus(v2,"#workspace");
    assert(idealAlpha.painted>1000&&idealAlpha.translucent>1000);
    assert(limitedAlpha.painted>1000&&limitedAlpha.translucent>1000);
    await capture(v2,"uru-02b-v2-robot-workspace",record);
    const initialCanvases=await v2.locator("#arm,#workspaceIdeal,#workspace").evaluateAll(
      canvases=>canvases.map(canvas=>canvas.toDataURL()));
    await v2.locator('[data-camera="top"]').click();
    const topCanvases=await v2.locator("#arm,#workspaceIdeal,#workspace").evaluateAll(
      canvases=>canvases.map(canvas=>canvas.toDataURL()));
    assert.notEqual(topCanvases[0],initialCanvases[0]);
    assert.notEqual(topCanvases[1],initialCanvases[1]);
    assert.notEqual(topCanvases[2],initialCanvases[2]);
    await v2.locator("#a").evaluate(element=>{
      element.value="1.1";element.dispatchEvent(new Event("input",{bubbles:true}));
    });
    assert.equal((await v2.locator("#v_a").innerText()).trim(),"1.1");
    const movedCanvases=await v2.locator("#arm,#workspaceIdeal,#workspace").evaluateAll(
      canvases=>canvases.map(canvas=>canvas.toDataURL()));
    assert.notEqual(movedCanvases[0],topCanvases[0]);
    assert.notEqual(movedCanvases[1],topCanvases[1]);
    assert.notEqual(movedCanvases[2],topCanvases[2]);
    record.checks.v2_shell={robot:true,motion_controls:true,workspace_panes:2,
      shared_camera:true,arm_slider_updates_robot_and_both_panes:true,
      ideal_translucent_pixels:idealAlpha.translucent,
      limited_translucent_pixels:limitedAlpha.translucent};
    await v2.close();

    // Edits block stale mesh/query/atlas exports until committed.
    await page.locator("#target input").nth(0).fill("0.1");
    assert.equal(await page.locator("#download").isDisabled(),true);
    assert.equal(await page.locator("#save").isDisabled(),true);
    assert.equal(await page.locator("#csv").isDisabled(),true);
    assert.match(await page.locator("#status").innerText(),/Pending target or direction/);
    await page.locator("#probe button[type=submit]").click();
    assert.equal(await page.locator("#download").isEnabled(),true);

    // Exact locked q5 shell and real downloads.
    await page.locator("#profile").selectOption("free");
    await page.locator("#enable4").check();
    await page.locator("#low4").fill("0");await page.locator("#high4").fill("0");
    await page.locator("#count").selectOption("54");
    await fillVector(page,"target",controls.locked_wrist_shell.witness_position);
    await fillVector(page,"direction",[1,0,0]);await rebuild(page);
    const lockedCaution=await page.locator("#caution").innerText();
    assert.match(lockedCaution,/Reviewed W q5=0 meridian proof excludes full pointing/);
    assert.doesNotMatch(lockedCaution,/five-stop/i);
    const lockedVolume=Number.parseFloat(await page.locator("#lstat > div").first().locator("b").innerText());
    assert(Math.abs(lockedVolume-controls.locked_wrist_shell.volume)/controls.locked_wrist_shell.volume<.007);
    const lockedDownload=await downloadedText(page,page.locator("#save"));
    const lockedRecord=JSON.parse(lockedDownload.text);
    assert.equal(lockedRecord.position_status,"EXACT");assert.equal(lockedRecord.directions,0);
    assert.deepEqual(lockedRecord.request.limits,controls.locked_wrist_shell.limits);
    const objDownload=await downloadedText(page,page.locator("#download"));
    assert.match(objDownload.name,/URU_W_custom_combined_limited\.obj/);
    assert.match(objDownload.text,/^g reachable$/m);
    await capture(page,"uru-02b-locked-reach-shell",record);
    record.checks.locked_shell={reference_volume:controls.locked_wrist_shell.volume,
      displayed_mesh_volume:lockedVolume,position_status:"EXACT",directions_used:0};

    // Periodic +180 wrist lift and its alternate solution.
    await page.locator("#profile").selectOption("free");
    await page.locator("#enable3").check();
    await page.locator("#low3").fill("170");await page.locator("#high3").fill("190");
    await page.locator("#enable4").check();
    await page.locator("#low4").fill("-130");await page.locator("#high4").fill("-110");
    await fillVector(page,"target",controls.alternate_wrist.position);
    await fillVector(page,"direction",controls.alternate_wrist.direction);await rebuild(page);
    assert.equal(await page.locator("#answer").getAttribute("data-kind"),"YES");
    const angles=await page.locator("#angles b").allTextContents();
    close(Number.parseFloat(angles[3]),180,1e-8);close(Number.parseFloat(angles[4]),-120,1e-8);
    record.checks.periodic_seam={direction:"YES",q4_degrees:180,q5_degrees:-120};

    // Case 03: full pointing is proof-empty, while reach remains nonempty.
    await page.locator("#case").selectOption("03");await page.locator("#profile").selectOption("five");
    await fillVector(page,"target",controls.case03_exclusion.position);
    await fillVector(page,"direction",controls.case03_exclusion.direction);await rebuild(page);
    assert.equal((await page.locator("#lstate").innerText()).trim(),"Full pointing excluded");
    assert.match(await page.locator("#layers").innerText(),/Full \/ proved empty/);
    assert.match(await page.locator("#witness").innerText(),/Exact five-stop proof/);
    assert(Number.parseFloat(await page.locator("#lstat > div").first().locator("b").innerText())>0);
    await capture(page,"uru-02b-case03-rejected-heading",record);
    record.checks.case03={full_pointing:"PROVED_EMPTY",reach_nonempty:true,
      missing_direction:controls.case03_exclusion.direction};

    // Every frozen atlas card is routed back to the matching reconstruction.
    await page.locator("#res").selectOption("32");await page.locator("#atlasTab").click();
    const atlasReady=()=>document.querySelectorAll("#cards > button").length===10&&!document.querySelector("#csv").disabled;
    await page.waitForFunction(atlasReady);
    for(let index=0;index<10;index++){
      const expected=String(index+1).padStart(2,"0"),card=page.locator("#cards > button").nth(index);
      assert.match(await card.innerText(),new RegExp(`^${expected}\\b`));
      await card.click();assert.equal(await page.locator("#case").inputValue(),expected);
      assert.notEqual((await page.locator("#lstate").innerText()).trim(),"");
      if(index<9){await page.locator("#atlasTab").click();await page.waitForFunction(atlasReady);}
    }
    record.checks.atlas={cards_exercised:10};

    // Changing only direction count must rebuild diagnostic metadata.  Then a
    // custom 52/54 identity must survive the integrated offline route.
    await fillVector(page,"lengths",[1.31,1.07,.43]);
    await page.locator("#res").selectOption("52");await page.locator("#count").selectOption("54");
    await rebuild(page);
    let custom=JSON.parse((await downloadedText(page,page.locator("#save"))).text);
    assert.equal(custom.directions,54);
    await page.locator("#count").selectOption("126");
    custom=JSON.parse((await downloadedText(page,page.locator("#save"))).text);
    assert.equal(custom.directions,126);
    await page.locator("#count").selectOption("54");
    const customHref=await page.locator("#idealLink").getAttribute("href");
    const payload=JSON.parse(new URL(customHref,artifact).searchParams.get("uru02b"));
    assert.equal(payload.geometry_id,"custom");assert.deepEqual(payload.lengths,[1.31,1.07,.43]);
    assert.equal(payload.resolution,52);assert.equal(payload.direction_count,54);
    const integrated=await context.newPage();watch(integrated);
    await integrated.goto(new URL(customHref,artifact).href);
    assert.equal(await integrated.locator("#workspaceExample").inputValue(),"");
    close(Number(await integrated.locator("#a").inputValue()),1.31,1e-12);
    close(Number(await integrated.locator("#b").inputValue()),1.07,1e-12);
    close(Number(await integrated.locator("#c").inputValue()),.43,1e-12);
    assert.match(await integrated.locator("#workread").innerText(),/52 divisions · 54 direction controls/);
    assert.doesNotMatch(await integrated.locator("#workread").innerText(),/fallback/i);
    record.checks.custom_roundtrip={geometry_id:"custom",lengths:[1.31,1.07,.43],resolution:52,direction_count:54};
    const unchangedHref=await integrated.locator("#uruCompare").getAttribute("href");
    const unchanged=JSON.parse(new URL(unchangedHref,integrated.url()).searchParams.get("uru02b"));
    assert.equal(unchanged.evidence_id,payload.evidence_id);
    await integrated.locator("#rho").evaluate(element=>{
      element.value="1.1";element.dispatchEvent(new Event("input",{bubbles:true}));
    });
    const editedHref=await integrated.locator("#uruCompare").getAttribute("href");
    const edited=JSON.parse(new URL(editedHref,integrated.url()).searchParams.get("uru02b"));
    assert.equal(edited.evidence_id,"lab-live-request");
    assert.equal(edited.target_provenance,"derived-slider");
    record.checks.provenance={unchanged_evidence_preserved:true,edited_evidence_id:"lab-live-request",
      edited_target_provenance:"derived-slider"};

    // Browser history restoration must not make restored controls export a
    // stale pre-navigation mesh or evidence record.
    await Promise.all([
      page.waitForNavigation({waitUntil:"domcontentloaded"}),
      page.locator("#idealLink").click(),
    ]);
    await page.goBack({waitUntil:"domcontentloaded"});
    const historyPending=await page.locator("#download").isDisabled();
    assert.equal(await page.locator("#save").isDisabled(),historyPending);
    if(historyPending){
      assert.match(await page.locator("#status").innerText(),/Restored browser controls/);
      await page.locator("#apply").click();
    }else{
      const restoredHref=await page.locator("#idealLink").getAttribute("href");
      const restored=JSON.parse(new URL(restoredHref,artifact).searchParams.get("uru02b"));
      const visible=await page.locator("#lengths input").evaluateAll(nodes=>nodes.map(node=>Number(node.value)));
      assert.deepEqual(visible,restored.lengths);
      assert.match(await page.locator("#summary").innerText(),new RegExp(`a, b, c = ${visible.join(" · ")}`));
    }
    record.checks.history_restore={stale_exports_blocked:historyPending,consistent_if_restored:!historyPending};

    await page.locator("#top").click();await page.locator("#reset").click();
    assert.deepEqual(errors,[]);assert.equal(requests.filter(url=>/^https?:/i.test(url)).length,0);
    record.checks.offline={console_errors:0,network_requests:0,
      downloads:[narrowDownload.name,lockedDownload.name,objDownload.name]};
    if(output){
      record.screenshots_sha256={};
      for(const name of record.screenshots){
        const bytes=await fs.readFile(path.join(output,name));
        record.screenshots_sha256[name]=crypto.createHash("sha256").update(bytes).digest("hex");
      }
      await fs.writeFile(path.join(output,"browser-record.json"),JSON.stringify(record,null,2)+"\n");
    }
    console.log("PASS Work 02B offline standalone/integrated browser, atlas routes, downloads, and captures.");
  }finally{await browser.close();}
}

main().catch(error=>{console.error(error);process.exitCode=1;});
