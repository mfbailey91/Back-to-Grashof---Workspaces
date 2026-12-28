"use strict";
const assert=require("node:assert/strict");
const fs=require("node:fs/promises");
const path=require("node:path");
const {chromium}=require("playwright");

const [origin,out]=process.argv.slice(2);
if(!out)throw Error("usage: check_uru_02f4b_selection_browser.cjs LIVE_ORIGIN OUTPUT");
const url=new URL("/index.html?lab=v2&family=A&workspace=limited&experiment=02f4",origin);
const target=index=>String(index/500-1.5);
const checks=[];

async function active(page){
  return page.evaluate(()=>{
    const s=window.uru02f2Lab.snapshot(),v=window.uru02f2Lab.atlas(),d=document.querySelector("#arm").dataset;
    return {p:s.p,index:v?.index,grid:v?.grid,heading:s.heading,position:s.record?.request_id,
      native:s.coverageRecord?.strict_status,selected:s.headingRecord?.heading?.strict_status,
      row:document.querySelector("#f4Row").textContent,grade:document.querySelector("#f4Row").dataset.status,
      arm:d.f2Assembly,witness:d.f2WitnessId};
  });
}
async function wait(page,index){
  await page.waitForFunction(i=>{
    const s=window.uru02f2Lab?.snapshot(),v=window.uru02f2Lab?.atlas();
    return v?.index===i&&s?.pinState==="ready"&&s?.headingState==="ready"&&
      Math.abs(window.Uru02F2State.numeric(s.p[0])-(i/500-1.5))<1e-12&&
      document.querySelector("#f4Row").textContent.startsWith("Center "+i+" ·");
  },index);
  return active(page);
}
async function pick(page,index,marker){
  await page.locator("#workspace").evaluate(canvas=>canvas.scrollIntoView({block:"center",inline:"center"}));
  await page.evaluate(()=>new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve))));
  const before=await active(page);
  const size=await page.locator("#workspace").evaluate(canvas=>{
    const rect=canvas.getBoundingClientRect(),style=getComputedStyle(canvas),css=name=>parseFloat(style[name])||0;
    const left=css("borderLeftWidth")+css("paddingLeft"),right=css("borderRightWidth")+css("paddingRight");
    const top=css("borderTopWidth")+css("paddingTop"),bottom=css("borderBottomWidth")+css("paddingBottom");
    return {x:rect.x,y:rect.y,width:rect.width,height:rect.height,left,top,
      contentWidth:rect.width-left-right,contentHeight:rect.height-top-bottom};
  });
  const x=38+index/1500*(size.width-76),y=size.height/2-(marker?20:0);
  await page.mouse.click(size.x+size.left+x*size.contentWidth/size.width,
    size.y+size.top+y*size.contentHeight/size.height);
  await page.locator("#f4AxialChoices").waitFor({state:"visible"});
  const options=await page.locator("#f4AxialChoice option").evaluateAll(rows=>rows.map(r=>({index:Number(r.value),text:r.textContent})));
  assert.ok(options.some(row=>row.index===index),JSON.stringify({size,index,marker,options}));
  assert.deepEqual(await active(page),before,"preview cannot change the active physical query");
  await page.locator("#f4AxialChoice").selectOption(String(index));
  await page.locator("#f4ConfirmAxial").click();
  return {size,options,before,after:await wait(page,index)};
}
async function download(page,dir,label,item,index){
  const [download]=await Promise.all([page.waitForEvent("download"),page.locator("#f2ExportStudy").click()]);
  const filename=path.join(dir,label+".study.json");
  await download.saveAs(filename);
  const study=JSON.parse(await fs.readFile(filename,"utf8"));
  assert.equal(study.atlas.index,index);
  assert.deepEqual(study.input.p,item.p);
  const sphere=JSON.parse(study.evidence.point_json).sphere;
  assert.equal(sphere.physical_id,item.position);
  assert.equal(sphere.strict_status,item.native);
  return {filename:path.basename(filename),physical_id:item.position,input:study.input};
}

async function main(){
  await fs.mkdir(out);
  const browser=await chromium.launch({headless:true,executablePath:process.env.PA_POINTING_CHROME});
  try {
    for(const dpr of [1,2]){
      const context=await browser.newContext({deviceScaleFactor:dpr,viewport:{width:1680,height:950},acceptDownloads:true});
      const page=await context.newPage();
      page.setDefaultTimeout(45000);
      try{
        await page.goto(url.href);
        for(const [yaw,width,indices] of [[14,358,[[1250,false],[1267,true],[233,true],[1266,false]]],
                                           [15,540,[[1250,false],[1233,true],[1232,false],[1267,false]]]]){
          await page.addStyleTag({content:`#workspace{width:${width}px!important;max-width:none!important;height:400px!important}`});
          await page.setViewportSize({width:yaw===14?1420:1690,height:yaw===14?830:940});
          const grid="w5-"+yaw+"-axial";
          await page.locator("#f4Grid").selectOption(grid);
          await page.waitForFunction(g=>document.querySelector("#f4Controls")?.dataset.grid===g&&
            document.querySelector("#f4Controls").dataset.profileMatches==="true",grid);
          for(const [index,marker] of indices){
            const record=await pick(page,index,marker).catch(async error=>{
              await page.screenshot({path:path.join(out,`failure-${yaw}-${index}-${dpr}.png`)});
              throw new Error(JSON.stringify({yaw,width,index,marker,dpr,prior:await active(page)}),{cause:error});
            });
            if(index===1250&&yaw===14){
              assert.equal(record.after.grade,"NO");
              assert.equal(record.after.native,"NO");
              assert.equal(record.after.selected,"YES");
              assert.equal(record.after.arm,"true");
              record.download=await download(page,out,`unit-${width}-${dpr}`,record.after,index);
            }
            if(marker)assert.equal(record.after.grade,"FULL");
            checks.push({dpr,grid,width,index,coordinate:target(index),marker,...record});
          }
          await page.locator("#f4Index").fill("1250");
          await page.locator("#f4UseIndex").click();
          assert.equal((await wait(page,1250)).index,1250);
          await page.locator("#workspace").screenshot({path:path.join(out,`axial-${width}-${dpr}.png`)});
        }
      }finally{await context.close();}
    }
  }finally{await browser.close();}
  await fs.writeFile(path.join(out,"browser.json"),JSON.stringify({gate:"PASS",checks},null,2)+"\n");
  console.log(`PASS: ${checks.length} precise native picks with preview, export and both DPRs`);
}
main().catch(error=>{console.error(error);process.exitCode=1;});
