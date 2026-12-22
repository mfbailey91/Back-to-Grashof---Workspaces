"use strict";
const assert=require("node:assert/strict"), fs=require("node:fs/promises");
const path=require("node:path"), {pathToFileURL}=require("node:url");
const {createHash}=require("node:crypto"), {chromium}=require("playwright");
const [lab,released,out]=process.argv.slice(2);
const profiles=[
  {name:"lab-v2",url:pathToFileURL(path.join(lab,"index.html")).href+"?lab=v2&family=A&workspace=limited",ready:()=>!!window.pointingLab?.getDisplayedPose&&!!document.querySelector("#workspace")},
  {name:"joint-editor",url:pathToFileURL(path.join(lab,"uru.html")).href,ready:()=>document.querySelectorAll("#limits input").length>=5},
  {name:"atlas",url:pathToFileURL(path.join(lab,"workspace_atlas/index.html")).href,ready:()=>document.body.dataset.ready==="true"},
  {name:"02f1",url:pathToFileURL(path.join(released,"lab/index.html")).href+"?lab=v2&family=A&workspace=limited&experiment=02f1",ready:()=>!!window.uru02f1Inspection},
];
const widths=[[1440,900],[1024,768],[390,844]];
const fileHash=data=>createHash("sha256").update(data).digest("hex");

async function freeze(page){
  await page.evaluate(async()=>{
    await document.fonts.ready;
    for(const animation of document.getAnimations()) animation.pause();
    window.scrollTo(0,0);
  });
}

async function visual(page){
  return page.evaluate(()=>{
    const selectors=["body","header","main",".app",".controls",".workspace-controls","#workspaceCompare",
      "#workspaceIdealPane","#workspaceLimitedPane","#workspace","#workspaceIdeal","#workspacePointEvidence",
      "#workspaceRoute","#uruProfile","#arm","#sphere","#atlasread","#workread","#setup","#limits","#profile",
      "#ideal","#pruned","#work","#sectionCounts","#plates","#case-01",".view-grid",".case-head","#open-lab",
      "#section-plate",".pilot-grid","#robot","#profile-form","#decision","#section","#volume-panel"];
    return Object.fromEntries(selectors.flatMap(selector=>{
      const el=document.querySelector(selector);
      if(!el)return [];
      const style=getComputedStyle(el);
      const b=el.getBoundingClientRect();
      const props=["fontFamily","fontWeight","fontSize","lineHeight","backgroundColor","color",
        "borderTopColor","borderTopWidth","borderRadius","margin","padding","display","gap","boxShadow"];
      return [[selector,{rect:[b.x,b.y,b.width,b.height],computed:Object.fromEntries(props.map(k=>[k,style[k]])),
        hidden:el.hidden}]];
    }));
  });
}

async function main(){
  await fs.mkdir(out,{recursive:true});
  const browser=await chromium.launch({executablePath:process.env.PA_POINTING_CHROME,headless:true,
    args:["--disable-background-networking","--no-first-run"]});
  try{
    const rows=[];
    for(const [width,height] of widths){
      for(const p of profiles){
        const ctx=await browser.newContext({viewport:{width,height},deviceScaleFactor:1,
          offline:true,reducedMotion:"reduce",acceptDownloads:true});
        try {
          const page=await ctx.newPage(), errors=[], network=[], failed=[];
          page.on("pageerror",error=>errors.push(error.message));
          page.on("requestfailed",request=>failed.push({url:request.url(),error:request.failure()?.errorText}));
          page.on("request",request=>{if(/^https?:/.test(request.url()))network.push(request.url());});
          await page.goto(p.url);
          await page.waitForFunction(p.ready);
          if(p.name==="lab-v2")await page.waitForFunction(()=>document.querySelector("#workspaceRoute").value==="limited");
          const gallery=p.name==="atlas"?await page.evaluate(()=>({
            cardIds:[...document.querySelectorAll(".case-row")].map(e=>e.id),
            linked:document.querySelector("#linked").checked,
            href:document.querySelector("#open-lab").href,
          })):null;
          if(gallery)assert.equal(gallery.cardIds.length,10);
          await freeze(page);
          const style=await visual(page);
          const view=await page.evaluate(()=>window.pointingLab?.getView?.()??null);
          const title=await page.title(), png=p.name+"-"+width+"x"+height+".png";
          const shot=await page.screenshot({fullPage:true,animations:"disabled",path:path.join(out,png)});
          rows.push({name:p.name,width,height,dpr:1,title,url:page.url(),png,sha256:fileHash(shot),
            style,view,gallery,errors,network,failed});
          assert.deepEqual(errors,[]);
          assert.deepEqual(network,[]);
        }finally{await ctx.close();}
      }
    }
    await fs.writeFile(path.join(out,"visual-baseline.json"),
      JSON.stringify({status:"PASS",engine:browser.version(),rows},null,2)+"\n");

    const context=await browser.newContext({viewport:{width:1440,height:900},deviceScaleFactor:1,
      offline:true,acceptDownloads:true,reducedMotion:"reduce"});
    const page=await context.newPage();
    await page.goto(profiles[3].url);
    await page.waitForFunction(profiles[3].ready);
    await page.locator("#arm").selectOption("W");
    await page.locator("#n").selectOption("27");
    await page.locator("#mode").selectOption("pilot");
    const mark=await page.locator("#section").evaluate(el=>{
      const m=Math.min(el.width-107,el.height-85), L=2.25;
      return {x:(68+m/2+.5*m/(2*L))*el.clientWidth/el.width,
        y:(21+m/2-1*m/(2*L))*el.clientHeight/el.height};
    });
    await page.locator("#section").click({position:mark});
    const state=()=>page.evaluate(()=>window.uru02f1Inspection.exportRecord());
    const before=await state();
    assert.deepEqual(before.target,[0,.5,1]);
    assert.equal(before.position_status,"YES");
    const section=()=>page.locator("#section").evaluate(e=>{
      const dim=Math.min(e.width-107,e.height-85);
      const g=e.getContext("2d"), pixels=[];
      for(let j=0;j<27;j++) for(let i=0;i<27;i++){
        if(i===16&&j===19) continue; // Selection mark is independent of classifications.
        const x=68+dim*(i+.5)/27, y=21+dim*(26.5-j)/27;
        pixels.push(Array.from(g.getImageData(Math.floor(x+4),Math.floor(y),1,1).data));
      }
      return JSON.stringify(pixels);
    });
    const releasedSection=await section();
    const csv=async name=>{
      const [download]=await Promise.all([page.waitForEvent("download"),page.locator("#csv").click()]);
      await download.saveAs(path.join(out,name));
      return await fs.readFile(path.join(out,name));
    };
    const releasedCsv=await csv("legacy-W-27-released.csv");
    await page.locator("#wrist").fill("89");
    await page.locator("#profile-form button").first().click();
    const after=await state();
    const editedSection=await section(), editedCsv=await csv("legacy-W-27-q4-89.csv");
    assert.deepEqual(after.target,before.target);
    assert.equal(after.position_status,"OPEN");
    assert.equal(after.evidence,null);
    assert.equal(after.selected,null);
    assert.equal(editedSection,releasedSection,"old section should directly reproduce the stale released colors");
    assert.deepEqual(editedCsv,releasedCsv,"old CSV should directly reproduce the released grid bytes");
    await fs.writeFile(path.join(out,"legacy-profile-reproduction.json"),JSON.stringify({
      status:"REPRODUCED",scope:"archived comparison only",before,after,section_center_color_unchanged:true, compared_centers:728,
      csv_unchanged:true,csv_sha256:fileHash(releasedCsv),csv_rows:releasedCsv.toString().split("\n").length-2,
      note:await page.locator("#profile").textContent(),
    },null,2)+"\n");
    await page.screenshot({path:path.join(out,"legacy-W-q4-89-released-pixels.png"),fullPage:true,animations:"disabled"});
    console.log("PASS: 12 native/archived baseline captures. Reproduced archived profile invalidation with unchanged pixels and CSV.");
  } finally{await browser.close();}
}
main().catch(error=>{console.error(error);process.exitCode=1;});
