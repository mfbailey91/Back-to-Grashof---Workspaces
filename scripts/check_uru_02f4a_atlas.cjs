"use strict";

const assert=require("node:assert/strict");
const fs=require("node:fs/promises");
const path=require("node:path");
const {pathToFileURL}=require("node:url");
const {chromium}=require(process.env.PA_POINTING_PLAYWRIGHT||"playwright");

const [lab,output]=process.argv.slice(2);
if(!lab||!output)throw Error("Use check_uru_02f4a_atlas.cjs LAB_DIRECTORY NEW_OUTPUT_DIRECTORY");
const route=pathToFileURL(path.join(lab,"index.html")).href+"?lab=v2&family=A&workspace=limited&experiment=02f4";
const dims=[[480,360],[540,540],[700,500],[700,501],[800,400],[3200,600]];
const expected=[[233,-1.034],[1267,1.034]];
const timeout=35000;

async function selectGrid(page,value){
  await page.locator("#f4Grid").selectOption(value);
  await page.waitForFunction(grid=>document.querySelector("#f4Controls")?.dataset.grid===grid&&
    document.querySelector("#f4Controls").dataset.profileMatches==="true",value,{timeout});
}
async function numeric(page,index){
  await page.locator("#f4Index").fill(String(index));
  await page.locator("#f4UseIndex").click();
}
async function match(page,index){
  await page.waitForFunction(i=>window.uru02f2Lab?.atlas()?.index===i&&
    document.querySelector("#f4Row").textContent.startsWith("Center "+i+" ·"),index,{timeout});
  return page.evaluate(()=>({
    view:window.uru02f2Lab.atlas(),p:window.uru02f2Lab.snapshot().p,
    row:document.querySelector("#f4Row").textContent,
    status:document.querySelector("#f4Row").dataset.status,
    label:document.querySelector("#workspaceHeadingEvidence")?.textContent,
    arm:document.querySelector("#arm").dataset.f2Assembly,
    pin:window.uru02f2Lab.snapshot().pinState
  }));
}

async function paint(page,w,h,dpr){
  const result=await page.evaluate(({w,h,dpr,expected})=>{
    const canvas=document.createElement("canvas");
    canvas.id="axialProofCanvas";
    canvas.style.cssText="width:"+w+"px;height:"+h+"px;position:fixed;left:0;top:0;background:white;z-index:1000";
    canvas.width=w*dpr;canvas.height=h*dpr;
    document.body.append(canvas);
    const g=canvas.getContext("2d",{willReadFrequently:true});
    g.setTransform(dpr,0,0,dpr,0,0);
    const atlas=window.Uru02F4UI;
    const hit=atlas.draw(g,w,h,atlas.defaultView("w5-14-axial"),null,false);
    const gdata=g.getImageData(0,0,canvas.width,canvas.height).data;
    const marks=expected.map(([index,x])=>{
      const xp=38+(x+1.5)/3*(w-76), yp=h/2;
      let visible=0;
      for(let i=Math.floor((xp-4)*dpr);i<=Math.ceil((xp+4)*dpr);i++){
        for(let j=Math.floor((yp-28)*dpr);j<=Math.ceil((yp+11)*dpr);j++){
          const start=4*(j*canvas.width+i), [r,g,b,a]=gdata.subarray(start,start+4);
          if(a>75&&g-r>30&&g-b>8)visible++;
        }
      }
      return {index,x,paintedPixels:visible,hit:hit(xp,yp)};
    });
    return {w,h,dpr,marks};
  },{w,h,dpr,expected});
  for(const mark of result.marks){
    assert.ok(mark.paintedPixels>=8*dpr*dpr,JSON.stringify(result));
    assert.equal(mark.hit,mark.index);
  }
  if(w<=800)await page.locator("#axialProofCanvas").screenshot({path:path.join(output,"paint-"+w+"-"+h+"-dpr"+dpr+".png")});
  await page.locator("#axialProofCanvas").evaluate(node=>node.remove());
  return result;
}

async function pointer(page,index,x){
  const size=await page.locator("#workspace").boundingBox();
  const offset=await page.locator("#workspace").evaluate(canvas=>{
    const style=getComputedStyle(canvas);
    return [style.borderLeftWidth,style.borderRightWidth,style.borderTopWidth,style.borderBottomWidth].map(parseFloat);
  });
  const plotX=38+(x+1.5)/3*(size.width-76);
  await page.mouse.click(size.x+offset[0]+plotX*(size.width-offset[0]-offset[1])/size.width,size.y+size.height/2);
  if(await page.locator("#f4AxialChoices").isVisible()){
    await page.locator("#f4AxialChoice").selectOption(String(index));
    await page.locator("#f4ConfirmAxial").click();
  }
  const after=await match(page,index);
  assert.equal(after.status,"FULL");
  assert.equal(after.p[0],index===233?"-517/500":"517/500");
  return {size,after};
}

async function scope(page){
  const evidence=[];
  for(const name of ["w5-14-local","w5-14-local-xz","w5-14-local-yz"]){
    await selectGrid(page,name);
    await numeric(page,7320);
    const center=await match(page,7320);
    assert.equal(center.status,"FULL");
    assert.deepEqual(center.p,["517/500","0","0"]);
    assert.ok(center.view.proof_id);
    evidence.push(center);
  }
  await selectGrid(page,"w5-14-local");
  await numeric(page,7321);
  assert.equal(new Set(evidence.map(item=>item.view.proof_id)).size,1);
  const adjacent=await match(page,7321);
  await page.waitForFunction(()=>["ready","unavailable","error"].includes(window.uru02f2Lab.snapshot().pinState),{},{timeout});
  const settled=await match(page,7321);
  assert.equal(settled.status,"FULL");
  assert.deepEqual(adjacent.p,["20681/20000","0","0"]);
  assert.notEqual(adjacent.view.proof_id,evidence[0].view.proof_id);
  assert.equal(settled.arm,"false");
  assert.match(settled.row,/UNCOMPUTED/);
  const comparisons=await page.evaluate(async()=>{
    const UI=window.Uru02F4UI, row=await window.uru02f4Replay.row("w5-14-local",7321);
    const actual={physical_id:row.request_id,strict_status:"YES"};
    return {agree:UI.conflictingVerdicts(row,actual),
      mismatch:UI.conflictingVerdicts(row,{...actual,strict_status:"NO"}),
      wrongTip:UI.conflictingVerdicts(row,{physical_id:"other",strict_status:"NO"}),
      open:UI.conflictingVerdicts(row,{...actual,strict_status:"OPEN"})};
  });
  assert.deepEqual(comparisons,{agree:false,mismatch:true,wrongTip:false,open:false});
  const annotation=await page.locator("#f4Regions").textContent();
  if(await page.evaluate(()=>window.uru02f4Atlas.regions?.length)){
    assert.match(annotation,/Certified full-pointing cube/);
    if(await page.evaluate(()=>window.uru02f4Atlas.regions?.[0].axial))
      assert.match(annotation,/Analytical axial intervals/);
  }
  await page.locator("#f4UsePin").scrollIntoViewIfNeeded();
  await page.screenshot({path:path.join(output,"xy-7321-offline.png"),fullPage:true});

  await page.locator("#f4Parameters summary").click();
  const panel=page.locator("#f4Parameters");
  assert.match(await panel.locator("#f4ParameterStatus").textContent(),/MIXED/);
  const corners=[];
  for(const outcome of ["empty","nonempty"]){
    await panel.getByRole("button",{name:"Inspect "+outcome+" corner",exact:true}).click();
    const {point,request,proofId}=await page.evaluate(key=>{
      const index=Number(document.querySelector("#f4ParameterBox").value);
      const boxes=window.uru02f4Atlas.parameter_atlas.filter(x=>x.second_elbow);
      const corner=boxes[index].corners[key];
      return {point:window.uru02f2Lab.study(),request:corner.request,proofId:corner.proof_id};
    },outcome);
    assert.deepEqual(point.input.abc,request.abc);
    assert.deepEqual(point.input.p,request.p);
    assert.deepEqual(point.input.stops,request.stops);
    assert.equal(point.atlas,undefined);
    corners.push({outcome,point,proofId});
  }
  await panel.screenshot({path:path.join(output,"parameter-mixed-corners.png")});
  return {sharedLocal:evidence,adjacent:settled,corners,comparisons,annotation};
}

async function main(){
  await fs.mkdir(output);
  const browser=await chromium.launch({headless:true,executablePath:process.env.PA_POINTING_CHROME});
  const results=[];
  try{
    for(const dpr of [1,2]){
      const context=await browser.newContext({offline:true,deviceScaleFactor:dpr,viewport:{width:1440,height:900}});
      const page=await context.newPage();
      page.setDefaultTimeout(timeout);
      const errors=[],requests=[];
      page.on("pageerror",error=>errors.push(String(error)));
      page.on("request",request=>requests.push(request.url()));
      try{
        await page.goto(route);
        await selectGrid(page,"w5-14-axial");
        const paintings=[];
        for(const [w,h] of dims)paintings.push(await paint(page,w,h,dpr));
        const clicked=[];
        for(const pair of expected)clicked.push(await pointer(page,...pair));
        await page.setViewportSize({width:1060,height:760});
        const afterResize=await pointer(page,...expected[0]);
        await numeric(page,1267);
        const exact=await match(page,1267);
        assert.equal(exact.status,"FULL");
        const local=dpr===1?await scope(page):null;
        assert.deepEqual(errors,[]);
        assert.ok(requests.every(url=>!/^https?:/.test(url)));
        results.push({dpr,paintings,clicked,afterResize,exact,local,network:requests});
      }catch(error){
        await page.screenshot({path:path.join(output,"hold-"+dpr+".png"),fullPage:true}).catch(()=>{});
        throw error;
      }finally{await context.close();}
    }
    await fs.writeFile(path.join(output,"browser.json"),JSON.stringify({gate:"PASS",browser:browser.version(),results},null,2)+"\n");
  }finally{await browser.close();}
}
main().catch(error=>{console.error(error);process.exitCode=1;});
