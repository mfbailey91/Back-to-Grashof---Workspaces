"use strict";
const assert=require("node:assert/strict");
const fs=require("node:fs");
const path=require("node:path");
const crypto=require("node:crypto");
const {pathToFileURL,fileURLToPath}=require("node:url");
const {chromium}=require(process.env.PA_POINTING_PLAYWRIGHT||"playwright");

const cases={
  "09":[["arm09-lower","YES"],["arm09-gap","NO"],["arm09-upper","YES"],["09-070",null],["09-253",null]],
  "10":[["arm10-pocket","YES"],["arm10-thin",null]],
  "W":[["w-ray-0.2","NO"],["w-ray-0.6","YES"],["w-ray-1.2","NO"],["w-ray-1.9","YES"],["w-ray-2.22","NO"],["W-019",null]],
};
const rotation=(l,q)=>{
  const rz=([x,y,z],t)=>[x*Math.cos(t)-y*Math.sin(t),x*Math.sin(t)+y*Math.cos(t),z];
  const ry=([x,y,z],t)=>[x*Math.cos(t)+z*Math.sin(t),y,z*Math.cos(t)-x*Math.sin(t)];
  const add=(a,b)=>a.map((x,i)=>x+b[i]);
  const E=rz(ry([l[0],0,0],q[1]),q[0]),W=add(E,rz(ry([l[1],0,0],q[1]+q[2]),q[0]));
  const d=rz(ry(rz(ry([1,0,0],q[4]),q[3]),q[1]+q[2]),q[0]);
  return {E,W,d,P:add(W,d.map(x=>x*l[2]))};
};

async function main(){
  const [root,output]=process.argv.slice(2,4).map(p=>path.resolve(p));
  fs.mkdirSync(output);
  const browser=await chromium.launch({headless:true,executablePath:process.env.PA_POINTING_CHROME||undefined,
                                      args:["--disable-background-networking","--no-first-run"]});
  const context=await browser.newContext({offline:true,acceptDownloads:true,viewport:{width:1510,height:1220}});
  const page=await context.newPage(),files=new Set(),errors=[],network=[],shots=[],tips={},anchorDifferences=[],samples={};
  page.on("pageerror",err=>errors.push(err.message));
  page.on("request",req=>{
    const u=new URL(req.url());
    if(["http:","https:"].includes(u.protocol))network.push(req.url());
    if(u.protocol==="file:")files.add(fileURLToPath(u));
  });
  const snapshot=()=>page.evaluate(()=>({
    record:window.uru02fInspection.exportRecord(),drawn:window.uru02fInspection.drawn(),
    limited:document.querySelector("#robot").dataset.limited,
    scope:document.querySelector("#distance").textContent,
  }));
  const click=id=>page.locator("#"+id).click();
  const select=(id,value)=>page.locator("#"+id).selectOption(value);
  const proof=(state)=>{
    const r=state.record;
    if(r.status==="YES"){
      assert(r.selected&&state.drawn&&state.limited==="true");
      assert.deepEqual(r.selected.source,state.drawn.source);
      const t=rotation(r.lengths,r.selected.source),L=r.lengths.reduce((a,b)=>a+b,0);
      for(const [actual,bound] of [[r.target,t.P],[state.drawn.tip,t.P],[state.drawn.elbow,t.E],
                                    [state.drawn.wrist,t.W],[r.selected.heading,t.d]])
        assert(Math.hypot(...actual.map((x,i)=>x-bound[i]))/L<=1e-10);
      r.selected.physical.forEach((q,i)=>{
        const s=r.stops_deg[i];if(!s)return;
        assert(q>=s[0]*(Math.PI/180)&&q<=s[1]*(Math.PI/180));
      });
    }else{
      assert.equal(r.selected,null);assert.equal(state.drawn,null);assert.equal(state.limited,"false");
    }
  };
  const capture=async name=>{
    const filename=name+".png";await page.screenshot({path:path.join(output,filename),fullPage:true});shots.push(filename);
  };
  const getDownload=async(id,name)=>{
    const event=page.waitForEvent("download");await click(id);const download=await event;
    const filename=path.join(output,name);await download.saveAs(filename);return filename;
  };
  try{
    await page.goto(pathToFileURL(path.join(root,"index.html")).href);
    await page.getByRole("link",{name:"Open the articulated Pointing Lab"}).click();
    await page.waitForURL(/\/uru_02f\/index\.html/);
    await page.waitForFunction(()=>!!window.uru02fInspection);
    await capture("01-arm09-start");
    for(const [arm,anchors] of Object.entries(cases)){
      await select("arm",arm);
      tips[arm]={};
      samples[arm]={};
      await select("n","27");
      for(const mode of ["xy","xz","yz","meridian","detail"]){
        await select("mode",mode);
        if(["xy","xz","yz"].includes(mode)){
          await page.locator("#slice").evaluate(el=>{el.value=7;el.dispatchEvent(new Event("input",{bubbles:true}));});
          assert.match(await page.locator("#slice-value").textContent(),/^[XYZ] = /);
        }
        const r=await snapshot();proof(r);assert.match(r.scope,/model units|lies on this plane/);
      }
      for(const [layer,want] of [["outside","OUTSIDE_IDEAL"],["yes","YES"],["no","NO"],["open","OPEN"],["conflict","CONFLICT"]]){
        await select("layer",layer);
        const sample=await page.evaluate(()=>{
          const box=window.uru02fInspection.gridCanvas();
          return {box,glyph:window.uru02fInspection.visible().findLast(([x,y])=>x>15&&x<box.width-15&&y>15&&y<box.height-15)};
        });
        if(!sample.glyph){samples[arm][want]="class absent";continue;}
        await page.locator("#voxel").scrollIntoViewIfNeeded();
        const bounds=await page.locator("#voxel").boundingBox();
        const [x,y]=sample.glyph;
        await page.mouse.click(bounds.x+x*bounds.width/sample.box.width,bounds.y+y*bounds.height/sample.box.height);
        const r=await snapshot();
        assert.equal(r.record.locator.kind,"grid");
        assert.equal(r.record.status,want);
        const {n,i}=r.record.locator,L=r.record.lengths.reduce((a,b)=>a+b,0);
        assert.deepEqual(r.record.target,[i%n,Math.floor(i/n)%n,Math.floor(i/n**2)].map(k=>L*(2*k+1-n)/n));
        proof(r);samples[arm][want]=r.record.locator;
      }
      await select("layer","pair");
      assert(await page.locator("#voxel-limited").isVisible());
      await select("n","41");await select("layer","inside");await select("mode","detail");
      for(const [id,expected] of anchors){
        const exists=await page.locator("#pin option").evaluateAll((opts,key)=>opts.some(q=>q.value===key),id);
        if(!exists){
          if(!process.env.URU02F_FIXTURE)anchorDifferences.push({id,want:expected,actual:"MISSING"});
          continue;
        }
        await select("pin",id);const r=await snapshot();proof(r);
        assert.equal(r.record.locator.kind,"probe");assert.equal(r.record.locator.id,id);
        const original=await page.evaluate(([a,id])=>window.uru02f.arms[a].probes.find(p=>p.id===id).p,[arm,id]);
        assert.deepEqual(r.record.target,original);
        if(expected&&!process.env.URU02F_FIXTURE&&expected!==r.record.status)
          anchorDifferences.push({id,want:expected,actual:r.record.status});
        tips[arm][id]={status:r.record.status,target:r.record.target,source:r.drawn?.source||null};
        if(["arm09-gap","arm09-upper","arm10-pocket","w-ray-2.22"].includes(id))await capture("pin-"+id);
      }
    }
    await select("arm","09");
    if(await page.locator('#pin option[value="arm09-upper"]').count())await select("pin","arm09-upper");
    const prior=await snapshot();proof(prior);
    const options=await page.locator("#pose option").count();
    if(options>1){await select("pose","1");proof(await snapshot());}
    const beforeEdit=await snapshot();
    await page.locator("#heading").fill(".25, .5, 1");
    await page.locator("#heading-form button").click();
    await page.locator("#wrist").fill("166");
    await page.locator("#profile-form button").first().click();
    const edited=await snapshot();proof(edited);
    assert.deepEqual(edited.record.requested_heading,[.25,.5,1]);
    assert.deepEqual(edited.record.stops_deg[3],[-166,166]);
    if(beforeEdit.record.status==="YES"){
      assert.equal(edited.record.status,"YES");
      assert.deepEqual(edited.drawn,beforeEdit.drawn);
    }
    const saved=await getDownload("export","roundtrip.json");
    assert.deepEqual(JSON.parse(fs.readFileSync(saved,"utf8")),edited.record);
    if(await page.locator('#pin option[value="arm09-gap"]').count()){
      await select("pin","arm09-gap");
      assert.deepEqual((await snapshot()).record.stops_deg[3],[-166,166]);
    }
    await page.locator("#import").setInputFiles(saved);
    await page.waitForFunction(()=>document.querySelector("#status").textContent.startsWith("Reopened"));
    assert.deepEqual((await snapshot()).record,edited.record);
    const corrupt=JSON.parse(fs.readFileSync(saved,"utf8"));corrupt.target[1]+=.01;
    await page.locator("#import").setInputFiles({name:"invalid.json",mimeType:"application/json",buffer:Buffer.from(JSON.stringify(corrupt))});
    await page.waitForFunction(()=>document.querySelector("#status").textContent.startsWith("File rejected"));
    assert.deepEqual((await snapshot()).record,edited.record);
    const image=await getDownload("save-png","inspection.png");
    assert.equal(fs.readFileSync(image).subarray(0,8).toString("hex"),"89504e470d0a1a0a");
    await select("n","27");const csv=await getDownload("csv","points.csv");
    assert.equal(fs.readFileSync(csv,"utf8").trimEnd().split("\n").length,27**3+1);
    await page.goBack();assert(new URL(page.url()).pathname.endsWith("/index.html")&&!page.url().includes("/uru_02f/"));
    assert.deepEqual(errors,[]);assert.deepEqual(network,[]);
    const executed_files={};
    for(const file of [...files].sort())if(file.startsWith(root+path.sep)&&fs.existsSync(file)&&fs.statSync(file).isFile())
      executed_files[path.relative(root,file)]=crypto.createHash("sha256").update(fs.readFileSync(file)).digest("hex");
    const checks={schema:"uru.02f.browser.v1",rendering:"PASS",anchor_gate:anchorDifferences.length?"HELD":"PASS",
                  browser:browser.version(),offline:true,tips,samples,anchorDifferences,shots,
                  actions:["Axial and signed sections","All available classes","Shared camera comparison","Edited profile round-trip",
                           "Requested heading retained","Corrupt request rejected","PNG and CSV","Actual articulated draw and FK","Back navigation"],
                  executed_files,network,errors};
    fs.writeFileSync(path.join(output,"browser.json"),JSON.stringify(checks,null,2)+"\n");
    console.log(JSON.stringify({rendering:checks.rendering,anchor_gate:checks.anchor_gate,anchors:anchorDifferences}));
  }catch(error){
    fs.writeFileSync(path.join(output,"browser-failure.json"),
      JSON.stringify({schema:"uru.02f.browser.v1",rendering:"HELD",browser:browser.version(),
        error:String(error),network,errors,tips,samples,shots},null,2)+"\n");
    throw error;
  }finally{await browser.close();}
}
main().catch(e=>{console.error(e);process.exitCode=1;});
