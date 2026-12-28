"use strict";
const assert=require("node:assert/strict");
const {createHash}=require("node:crypto");
const fs=require("node:fs/promises");
const path=require("node:path");
const {fileURLToPath,pathToFileURL}=require("node:url");
const {chromium}=require(process.env.PA_POINTING_PLAYWRIGHT||"playwright");
const [input,output]=process.argv.slice(2);
const entry=path.resolve(input),folder=output&&path.resolve(output);
const tau=2*Math.PI;
const identity=[[1,0,0],[0,1,0],[0,0,1]];
const matrix=(a,b)=>a.map(row=>b[0].map((_,i)=>row.reduce((sum,v,j)=>sum+v*b[j][i],0)));
function independent(lengths,angles){
  let basis=identity,point=[0,0,0],n=0;
  for(const [i,t] of angles.entries()){
    const c=Math.cos(t),s=Math.sin(t);
    const rotate=[0,3].includes(i)?[[c,-s,0],[s,c,0],[0,0,1]]:[[c,0,s],[0,1,0],[-s,0,c]];
    basis=matrix(basis,rotate);
    if([1,2,4].includes(i)){
      point=point.map((v,index)=>v+lengths[n]*basis[index][0]);n++;
    }
  }
  return {point,direction:basis.map(row=>row[0])};
}
const difference=(a,b)=>Math.hypot(...a.map((v,i)=>v-b[i]));
function verify(data){
  const pose=data.selected.pose;
  assert.equal(data.selected.retained,false);
  assert.equal(pose.angles.length,5);
  const check=independent(data.lengths,pose.angles),scale=data.lengths.reduce((a,b)=>a+b,0);
  assert(difference(check.point,data.target)/scale<=1e-10);
  assert(difference(check.direction,pose.direction)<=1e-10);
  return pose;
}
async function main(){
  if(folder)await fs.mkdir(folder,{recursive:true});
  const launch={headless:true};
  if(process.env.PA_POINTING_CHROME)launch.executablePath=process.env.PA_POINTING_CHROME;
  const browser=await chromium.launch(launch);
  const actions={},served=new Set();
  const result={schema:"uru01d.browser.v1",browser:browser.version(),offline:true,actions,errors:[],network:[],captures:[]};
  result.atlas_data_sha256=createHash("sha256").update(await fs.readFile(path.join(path.dirname(entry),"atlas-data.js"))).digest("hex");
  let page;
  try{
    const context=await browser.newContext({offline:true,acceptDownloads:true,viewport:{width:1440,height:1120}});
    const launchPage=async()=>{
      if(page)await page.close();
      page=await context.newPage();
      page.on("pageerror",e=>result.errors.push(e.message));
      page.on("console",m=>{if(m.type()==="error")result.errors.push(m.text());});
      page.on("request",request=>{
        const url=new URL(request.url());
        if(url.protocol==="file:")served.add(path.relative(path.dirname(entry),fileURLToPath(url)));
        if(url.protocol==="http:"||url.protocol==="https:")result.network.push(url.href);
      });
      await page.goto(pathToFileURL(entry).href);
    };
    await launchPage();
    const text=id=>page.locator("#"+id).innerText();
    const attr=(id,name)=>page.locator("#"+id).getAttribute(name);
    const click=id=>page.locator("#"+id).click();
    const select=(id,value)=>page.locator("#"+id).selectOption(String(value));
    const fill=(id,value)=>page.locator("#"+id).fill(String(value));
    const request=async(j,t)=>{await select("joint",j);await fill("angle",t);await click("request-angle");};
    async function exportSelection(){
      const [download]=await Promise.all([page.waitForEvent("download",{timeout:9000}),click("export-query")]);
      return JSON.parse(await fs.readFile(await download.path(),"utf8"));
    }
    async function capture(name){
      if(!folder)return;
      const png=name+".png";
      await page.screenshot({path:path.join(folder,png),fullPage:true});result.captures.push(png);
    }
    assert.match(await page.title(),/Joint Rotatability Atlas.*01D/);
    assert.equal(await page.locator("#case").inputValue(),"T2");
    assert.match(await text("compare-t2-card"),/360° · same endpoint pose/);
    assert.match(await text("compare-open-card"),/360° · different endpoint pose/);
    assert.match(await text("compare-separate-card"),/No component covers the circle/);
    await fill("compare-angle",180);await click("compare-request");
    for(const id of ["compare-t2-card","compare-open-card","compare-separate-card"]){
      assert.match(await text(id),/Pitch 180° · .* projected sheet/);
    }
    actions.comparison={case_ids:["T2","P-BLOCK","P-SEPARATE"],shared_pitch_deg:180};
    await capture("01d-three-cases");
    await click("guide-elbow");
    assert.equal(await page.locator("#joint-circles button").count(),5);
    assert.equal(await text("tool-status"),"FULL");
    assert.equal(await attr("joint-q3","data-state"),"ARCS");
    assert.match(await text("joint-q3"),/2 pieces/);
    assert.match(await text("guide-note"),/same radius|narrow arcs/);
    assert.equal(await attr("robot","data-pose"),"valid");
    const first=await exportSelection();
    assert.deepEqual(first.lengths,[1,1,.25]);assert.deepEqual(first.target,[1.5,0,0]);
    verify(first);
    assert.deepEqual(await exportSelection(),first);
    const robot=page.locator("#robot");
    await robot.scrollIntoViewIfNeeded();
    const pixels=await robot.evaluate(c=>c.toDataURL()),box=await robot.boundingBox();
    await page.mouse.move(box.x+box.width/2,box.y+box.height/2);await page.mouse.down();
    await page.mouse.move(box.x+box.width/2+50,box.y+box.height/2-30,{steps:5});await page.mouse.up();
    assert(await robot.evaluate((c,pixels)=>c.toDataURL()!==pixels,pixels),"orbit redraws the physical pose");
    assert.equal(await attr("robot","data-pose"),"valid");
    await click("camera-reset");
    await capture("01d-w-tool-elbow");
    for(let i=1;i<=5;i++){
      await click(`joint-q${i}`);
      assert.equal(await page.locator("#joint").inputValue(),String(i));
      assert.equal(await attr("robot","data-pose"),"valid");
      assert(+await attr("residual","data-value")<=1e-10);
    }
    await request(3,0);
    assert.match(await text("angle-result"),/Excluded angle/);
    assert.equal(await attr("robot","data-pose"),"retained");
    await request(3,80);
    assert.equal(await attr("robot","data-pose"),"valid");
    const alternatives=await page.locator("#assembly option").count();assert(alternatives>=2);
    const firstBranch=await text("pose-branch");await select("assembly",1);
    assert(+await attr("residual","data-value")<=1e-10);
    actions.w_angle_images={tool:"FULL",elbow:"ARCS",joint_requests:5,alternative_count:alternatives,first_branch:firstBranch};
    await click("guide-next");
    assert.equal(await page.locator("#case").inputValue(),"A02");
    assert.equal(await text("query-radius"),"1.5");assert.equal(await attr("joint-q1","data-state"),"FULL");
    await request(1,360);
    const seam=await exportSelection(),seamPose=verify(seam);
    assert(Math.abs(Math.atan2(Math.sin(seamPose.angles[0]),Math.cos(seamPose.angles[0])))<1e-10);
    actions.periodic_seam=seamPose.angles[0];
    await click("guide-motion");
    assert.equal(await page.locator("#case").inputValue(),"T2");
    assert.equal(await attr("joint-q2","data-state"),"FULL");
    assert.match(await text("angle-motion"),/One-turn closed loop\s*YES/);
    await click("play");await page.waitForFunction(()=>+document.querySelector("#trace-seek").value>0);
    await click("play");
    const last=await attr("trace-seek","max");
    await page.locator("#trace-seek").evaluate((range,value)=>{range.value=value;range.dispatchEvent(new Event("input"));},last);
    const t2=await exportSelection(),end=verify(t2);
    assert.deepEqual(t2.path.winding,[0,1,-1,0,0]);
    assert(Math.abs(end.angles[1]-t2.path.samples[0].angles[1]-tau)<1e-9);
    assert.match(await text("motion-facts"),/Closed endpoint\s*YES/);
    await capture("01d-t2-closed-turn");
    await click("guide-next");
    assert.equal(await page.locator("#case").inputValue(),"A05");
    assert.equal(await attr("joint-q2","data-state"),"FULL");
    assert.match(await text("angle-motion"),/Component covers the circle\s*NO/);
    assert.match(await text("angle-motion"),/One-turn closed loop\s*NO/);
    assert(await page.locator("#play").isDisabled());
    assert.match(await text("component-note"),/two yaw strips/);
    await request(2,0);const positive=verify(await exportSelection());
    await request(2,180);const negative=verify(await exportSelection());
    assert(Math.cos(positive.angles[0])*Math.cos(negative.angles[0])<0);
    await capture("01d-a05-disconnected-pitch");
    actions.pitch_comparison={T2:t2.path.winding,A05:"full image, disconnected yaw groups and no closed pitch turn"};
    await click("guide-wrist");
    assert.equal(await page.locator("#chart").inputValue(),"wrist");
    assert.equal(await page.locator("#case").inputValue(),"A06");
    const r=await text("query-radius");
    assert.equal(await attr("joint-q4","data-state"),"FULL");assert.equal(await attr("joint-q5","data-state"),"ARCS");
    await request(4,90);
    const pole=verify(await exportSelection());assert(Math.abs(Math.cos(pole.angles[4]))<1e-10);
    if(!(await page.locator("#play").isDisabled()))assert.match(await text("motion-facts"),/Stationary tool axis/);
    await capture("01d-a06-axial-wrist");
    await click("guide-next");
    assert.equal(await page.locator("#case").inputValue(),"A07");
    assert.equal(await text("query-radius"),r);assert.equal(await attr("joint-q5","data-state"),"FULL");
    await capture("01d-a07-horizontal-wrist");
    actions.wrist_elevation={radius:r,A06:"q4 FULL, q5 ARCS; quarter-turn yaw is at a pole",A07:"both FULL"};
    await select("case","A08");
    await fill("pair-q4",0);await fill("pair-q5",180);await click("request-pair");
    assert.match(await text("angle-result"),/Excluded wrist pair.*ellipse/);
    await fill("pair-q5",0);await click("request-pair");
    assert.match(await text("angle-result"),/Verified wrist pair/);
    await select("case","A09");
    for(let i=1;i<=5;i++)assert.equal(await attr(`joint-q${i}`,"data-state"),"EMPTY");
    assert.equal(await attr("robot","data-pose"),"none");
    await select("case","A10");
    assert.equal(await text("query-elevation"),"Origin");
    assert.equal(await attr("joint-q3","data-state"),"FINITE");
    await request(3,180);assert.match(await text("position-rank"),/singular position map/);
    actions.contacts="crossed wrist pair excluded, unreachable image empty, zero-offset origin shows isolated singular elbow";
    await select("case","A04");
    await request(2,0);
    const offPlane=verify(await exportSelection());
    assert(Math.abs(Math.sin(offPlane.angles[0]))>.2);
    await select("observable",2);await select("property","one_turn");
    assert.match(await text("parameter-readout"),/YES/);
    const cases=await page.locator("#case option").evaluateAll(nodes=>nodes.map(node=>node.value));
    for(const id of [...Array.from({length:10},(_,i)=>String(i+1).padStart(2,"0")),"W"]){
      assert(cases.includes(id),`missing ideal arm ${id}`);
      await select("case",id);
      assert.match(await text("query-source"),/Reviewed/);
    }
    await fill("target-x",1000);await fill("target-y",0);await fill("target-z",0);
    assert(await page.locator("#export-query").isDisabled());
    assert.match(await text("query-error"),/Edits pending/);
    await click("apply-target");
    assert.equal(await page.locator("#case").inputValue(),"custom");
    assert.equal(await text("tool-status"),"EMPTY");
    assert.match(await text("query-source"),/Browser preview/);
    assert.equal(await attr("robot","data-pose"),"none");
    actions.off_plane_pitch={q1:offPlane.angles[0],residual:offPlane.residual};
    await select("case","A08");
    await fill("target-x","3.0000000000000001");await click("apply-target");
    assert.equal(await text("tool-status"),"EMPTY");
    assert.equal(await attr("joint-q3","data-state"),"EMPTY");
    assert.equal(await attr("robot","data-pose"),"none");
    actions.authored_boundary={outer_excluded:"3.0000000000000001",fold_excluded:[]};
    await launchPage();
    const apply=async(lengths,target)=>{
      for(const [i,key] of ["a","b","c"].entries())await fill("length-"+key,lengths[i]);
      for(const [i,key] of ["x","y","z"].entries())await fill("target-"+key,target[i]);
      await click("apply-target");
    };
    for(const x of ["1.00000001","1.00000000000001"]){
      await apply([1,1,1],[x,0,0]);await request(3,180);
      assert.equal(await attr("joint-q3","data-state"),"ARCS");
      assert.match(await text("angle-result"),/Excluded angle/);
      const selected=await exportSelection();
      assert.equal(selected.exact_target[0],x);
      assert(selected.selected.retained||!selected.selected.pose);
      actions.authored_boundary.fold_excluded.push(x);
    }
    await apply([1,1,8],[6,0,0]);await request(1,.00002);
    assert.match(await text("angle-result"),/Excluded angle/);
    for(let i=1;i<=5;i++)assert.equal(await attr(`joint-q${i}`,"data-state"),"FINITE");
    actions.authored_boundary.inner_contact_kinds=Array(5).fill("FINITE");
    actions.ideal_arms=11;
    actions.orbit_and_export="orbit changes presentation; repeated selected evidence is stable; pending edit cannot export";
    const pick=index=>page.locator("#trace-seek").evaluate((range,value)=>{range.value=String(value);range.dispatchEvent(new Event("input"));},index);
    async function recordState(index){
      const state=await exportSelection(),p=verify(state);
      assert.equal(state.selected.mode,"path");assert.equal(state.selected.frame,index);
      assert.deepEqual(p.angles,state.path.samples[index].angles);
      assert.equal(state.selected.angle,p.angles[state.selected.joint-1]);
      assert(await page.locator("#assembly").isDisabled());
      assert.match(await text("frame-number"),new RegExp(`^${index+1} /`));
      return state;
    }
    await launchPage();
    await select("case","T2");
    const start=await recordState(0);
    assert.equal(start.selected.from_selected_pose.status,"YES");
    const middle=Math.floor((start.path.samples.length-1)/2);
    await pick(middle);const scrubbed=await recordState(middle);
    assert.equal(scrubbed.selected.from_selected_pose.status,"UNKNOWN");
    assert(!(await page.locator("#play").isDisabled()));
    assert.match(await text("motion-facts"),/Complete motion from selected pose\s*UNKNOWN/);
    await page.locator("#assembly").evaluate(select=>{select.value="1";select.dispatchEvent(new Event("change"));});
    const stale=await recordState(middle);assert.deepEqual(scrubbed.selected,stale.selected);
    await pick(start.path.samples.length-1);
    const closedEnd=await recordState(start.path.samples.length-1);
    assert.equal(closedEnd.selected.from_selected_pose.status,"YES");
    assert.match(closedEnd.selected.from_selected_pose.reason,/returns to its recorded start/);
    await click("rewind");assert.deepEqual((await recordState(0)).selected,start.selected);
    await request(2,90);
    const independent=await exportSelection();assert.equal(independent.selected.mode,"independent");assert.equal(independent.selected.frame,null);
    assert.match(await text("frame-number"),/Independent pose/);
    actions.authoritative_path={path:"T2",first:0,midpoint:middle,last:start.path.samples.length-1,stale_callback:"ignored",restart:"sample zero"};
    for(const id of ["A08","A13","A14"]){
      await select("case",id);const tool=await text("tool-status"),elbow=await attr("joint-q3","data-state");
      await page.locator("#elevation").evaluate(range=>{range.value="45";range.dispatchEvent(new Event("input"));});
      assert.equal(await text("tool-status"),tool);assert.equal(await attr("joint-q3","data-state"),elbow);
      assert.equal(await attr("parameters","data-point-count"),"400");
      assert.equal(await attr("parameters","data-section-elevation"),"45");
    }
    await click("guide-contact");await click("guide-next");
    assert.equal(await attr("joint-q3","data-state"),"FINITE");
    await capture("01d-a08-exact-tilt");
    actions.exact_tilts="A08, A13 and A14 retain radius-only labels and 400 design records";
    await launchPage();
    await click("guide-height");
    assert.equal(await page.locator("#case").inputValue(),"P-T01");
    assert.match(await text("turn-predicates"),/Meridian.*Fails.*Transverse.*Pass/s);
    assert.equal(await page.locator("#chart").inputValue(),"pitch");
    await capture("01d-pitch-transverse");
    await click("guide-next");
    assert.equal(await page.locator("#case").inputValue(),"P-MT");
    assert.match(await text("turn-predicates"),/Meridian.*equality.*Transverse.*equality/s);
    for(const route of ["M","T"]){
      await select("path-route",route);
      const saved=await recordState(0);assert.equal(saved.selected.route,route);
    }
    await select("path-route","both");assert(await page.locator("#play").isDisabled());
    await click("guide-next");
    assert.equal(await page.locator("#case").inputValue(),"P-BLOCK");
    assert.equal(await attr("joint-q2","data-state"),"FULL");
    assert.match(await text("angle-motion"),/One-turn closed loop\s*NO/);
    assert.match(await text("angle-motion"),/Component covers the circle\s*YES/);
    assert.match(await text("angle-motion"),/360° monotone sweep\s*YES/);
    assert.match(await text("connectivity-conditions"),/Maximum Q.*Closed winding|Closed winding.*Maximum Q/s);
    assert.match(await text("connectivity-conditions"),/M signed margin\s*-/);
    const openStart=await recordState(0),openFrames=openStart.path.samples.length;
    assert.equal(openStart.selected.from_selected_pose.status,"YES");
    assert.match(await text("endpoint-relation"),/Distinct endpoint poses/);
    await pick(Math.floor(openFrames/2));const openMiddle=await recordState(Math.floor(openFrames/2));
    assert.equal(openMiddle.selected.path_id,openStart.selected.path_id);
    assert.equal(openMiddle.selected.from_selected_pose.status,"UNKNOWN");
    assert(!(await page.locator("#play").isDisabled()));
    assert.match(await text("pose-authority"),/Playback can continue from this sample/);
    await click("show-end");const openEnd=await recordState(openFrames-1);
    assert.equal(openEnd.endpoint.relation,"open");assert.equal(openEnd.endpoint.winding,null);
    assert.equal(openEnd.selected.from_selected_pose.status,"UNKNOWN");
    assert.match(await text("motion-facts"),/Complete motion from selected pose\s*UNKNOWN/);
    assert(Math.abs(openEnd.endpoint.displacement_rad[1]-tau)<1e-10);
    assert(Math.abs(Math.abs(openEnd.endpoint.displacement_rad[0])-Math.PI)<1e-10);
    const maxMismatch=Math.max(...openStart.selected.pose.angles.map((t,i)=>Math.abs(Math.atan2(
      Math.sin(openEnd.selected.pose.angles[i]-t),Math.cos(openEnd.selected.pose.angles[i]-t)))));
    assert(Math.abs(maxMismatch-Math.PI)<1e-10);
    assert(await page.locator("#play").isDisabled());
    await page.locator("#play").evaluate(button=>button.onclick());
    assert.equal(await page.locator("#trace-seek").inputValue(),String(openFrames-1));
    assert.match(await text("rewind"),/Reset to start pose/);
    const baseImage=await page.locator("#robot").evaluate(c=>c.toDataURL());
    await page.locator("#endpoint-overlay").check();
    assert.notEqual(await page.locator("#robot").evaluate(c=>c.toDataURL()),baseImage);
    await capture("01d-pitch-open-endpoints");
    await click("rewind");assert.equal(await page.locator("#trace-seek").inputValue(),"0");
    actions.open_sweep={path_id:openStart.selected.path_id,frames:[0,Math.floor(openFrames/2),openFrames-1],
      displacement_rad:openEnd.endpoint.displacement_rad,maximum_wrapped_endpoint_mismatch_rad:maxMismatch,
      selected_start:[openStart,openMiddle,openEnd].map(frame=>frame.selected.from_selected_pose.status),
      terminal_playback:"disabled",reset:"explicit"};
    await click("guide-dwell");assert.equal(await page.locator("#case").inputValue(),"P-FOLD");
    const folded=await recordState(0);
    const dwellIndex=folded.path.samples.findIndex((sample,i,samples)=>i>0&&
      Math.abs(sample.angles[1]-samples[i-1].angles[1])<1e-10&&
      sample.angles.some((v,j)=>j!==1&&Math.abs(v-samples[i-1].angles[j])>1e-8));
    assert(dwellIndex>0);await pick(dwellIndex);assert.match(await text("route-event"),/Dwell.*[Ff]ree/);
    await capture("01d-pitch-folded-dwell");
    await click("guide-yawturn");assert.equal(await page.locator("#case").inputValue(),"Y-POLE");
    const yaw=await recordState(0);assert.equal(yaw.path.winding[0],1);
    assert.match(await text("turn-predicates"),/Worst-yaw diagonal interval/);
    const yawDwell=yaw.path.samples.findIndex((sample,i,samples)=>i>0&&
      Math.abs(sample.angles[0]-samples[i-1].angles[0])<1e-10&&
      sample.angles.some((v,j)=>j!==0&&Math.abs(v-samples[i-1].angles[j])>1e-8));
    assert(yawDwell>0);await pick(yawDwell);
    assert.match(await text("route-event"),/Dwell.*[Pp]ole/);
    await capture("01d-yaw-pole-dwell");
    actions.pitch_mechanisms={transverse:"observed and reviewed",both:"M and T replay sample zero",blocked_height:"full angle image, no winding",folded_dwell:dwellIndex};
    actions.yaw_mechanism={winding:yaw.path.winding,pole_dwell:yawDwell};
    await launchPage();
    await click("compare-separate");
    assert.equal(await page.locator("#case").inputValue(),"P-SEPARATE");
    assert.match(await text("angle-motion"),/Component covers the circle\s*NO/);
    for(let i=1;i<=5;i++)assert.equal(await attr(`joint-q${i}`,"data-state"),"FULL");
    const sheets=[];
    for(const side of ["positive","negative"]){
      await click("sheet-"+side);
      const saved=await exportSelection(),assembly=verify(saved);
      assert.equal(saved.selected.mode,"independent");assert.equal(saved.path,null);
      assert.equal(saved.selected.sheet_jump.sheet,side);
      const [x,y,z]=saved.target,yaw=assembly.angles[0],pitch=assembly.angles[1];
      const h=x*Math.cos(yaw)+y*Math.sin(yaw),sign=Math.sign(Math.sin(pitch-Math.atan2(-z,h)));
      assert.equal(sign,side==="positive"?1:-1);
      assert(await page.locator("#play").isDisabled());
      assert.match(await text("angle-result"),/selection.*discontinuous/i);
      sheets.push({side,joint_angles_rad:assembly.angles});
    }
    actions.separated_sheets=sheets;
    await capture("01d-separated-sheets");
    await click("guide-nearfold");assert.equal(await page.locator("#case").inputValue(),"W-NEAR-FOLD");
    await fill("pair-q4",90);await fill("pair-q5",0);await click("request-pair");
    const fold=await exportSelection(),poseW=verify(fold);
    assert(Math.abs(poseW.angles[3]-Math.PI/2)<=1e-10);assert(Math.abs(poseW.angles[4])<=1e-10);
    await capture("01d-w-near-fold");
    actions.near_fold=poseW.residual;
    await fill("length-a",.3);await fill("length-b",.3);await fill("length-c",.4);await fill("target-x",0);await fill("target-y",0);
    await fill("target-z",.8);await click("apply-target");await request(4,90);
    assert.equal(await attr("joint-q4","data-state"),"FULL");const atPole=await exportSelection();
    assert(Math.abs(Math.cos(verify(atPole).angles[4]))<1e-10);
    actions.authored_wrist_equality=atPole.selected.pose.residual;
    await click("guide-tilted");
    for(const id of ["P-45-T","P-45-B1","P-45-B2","P-45-B3"]){
      await page.locator("#tilted-controls").getByRole("button",{name:id,exact:true}).click();
      assert.equal(await page.locator("#case").inputValue(),id);assert.equal(await attr("parameters","data-point-count"),"400");
    }
    actions.tilted_controls=4;
    assert.deepEqual(result.errors,[]);assert.deepEqual(result.network,[]);
    result.status="PASS";
    console.log("PASS offline 01D: three pitch cases, open endpoint and sheet selection, exact contacts, synchronized replays and independent FK");
  }catch(e){
    result.status="HELD";result.error=String(e.stack||e);
    if(page&&folder)await page.screenshot({path:path.join(folder,"browser-failure.png"),fullPage:true}).catch(()=>{});
    throw e;
  }finally{
    result.executed_files=Object.fromEntries(await Promise.all([...served].sort().map(async name=>[name,
      createHash("sha256").update(await fs.readFile(path.join(path.dirname(entry),name))).digest("hex")])));
    if(folder)await fs.writeFile(path.join(folder,"01d-browser.json"),JSON.stringify(result,null,2)+"\n");
    await browser.close();
  }
}
main().catch(e=>{console.error(e);process.exitCode=1;});
