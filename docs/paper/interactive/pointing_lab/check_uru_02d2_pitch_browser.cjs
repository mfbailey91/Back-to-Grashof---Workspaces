"use strict";

const assert=require("node:assert/strict");
const {createHash}=require("node:crypto");
const fs=require("node:fs/promises");
const path=require("node:path");
const {pathToFileURL}=require("node:url");
const {chromium}=require(process.env.PA_POINTING_PLAYWRIGHT||"playwright");
const R=require("./uru_request");
const E=require("./uru_evidence");
const P=require("./uru_position");

const lab=path.resolve(process.argv[2]||__dirname),out=path.resolve(process.argv[3]||"uru-02d2-browser");
const mount=pathToFileURL(path.join(lab,"uru.html")).href;
const W=[1,1,.25],pitch=(lo,hi)=>[null,null,null,null,[lo,hi]];
const request={geometry_id:"W",lengths:W,target:[1.74,0,0],direction:[0,0,1],limits:pitch(-60,60),
  target_provenance:"authored-decimal",direction_provenance:"authored-cardinal",resolution:52,direction_count:54};
const hash=bytes=>createHash("sha256").update(bytes).digest("hex");

const dot=(a,b)=>a.reduce((sum,x,i)=>sum+x*b[i],0);
const sub=(a,b)=>a.map((x,i)=>x-b[i]);
function minNorm(a,b,c){
  const u=sub(b,a),v=sub(c,a),x=dot(u,u),y=dot(v,v),z=dot(u,v);
  const determinant=x*y-z*z;
  assert(determinant>0);
  const s=(z*dot(v,a)-y*dot(u,a))/determinant,t=(z*dot(u,a)-x*dot(v,a))/determinant;
  if(s>=0&&t>=0&&s+t<=1)return Math.hypot(...a.map((value,i)=>value+s*u[i]+t*v[i]));
  return Math.min(...[[a,b],[b,c],[c,a]].map(([p,q])=>{
    const tangent=sub(q,p),f=Math.max(0,Math.min(1,-dot(p,tangent)/dot(tangent,tangent)));
    return Math.hypot(...p.map((value,i)=>value+f*tangent[i]));
  }));
}
function solidAudit(bytes,band,guard){
  const vertices=[],faces=[];
  let full=false,worst=0,incursions=0;
  for(const row of bytes.toString("utf8").split("\n")){
    if(row.startsWith("g "))full=row==="g full_pointing";
    if(row.startsWith("v "))vertices.push(row.slice(2).split(" ").map(Number));
    if(row.startsWith("f ")&&full)faces.push(row.slice(2).split(" ").map(x=>Number(x)-1));
  }
  const {lower,upper,error_limit}=band;
  const mid=(lower+upper)/2,boundaries=[0,0];
  for(const face of faces){
    const corners=face.map(index=>vertices[index]),radii=corners.map(p=>Math.hypot(...p));
    const shell=Number(radii[0]>mid),r=shell?upper:lower;
    assert(radii.every(x=>Number(x>mid)===shell));
    assert(new Set(face).size===3);
    const min=minNorm(...corners),max=Math.max(...radii);
    worst=Math.max(worst,Math.abs(min-r),Math.abs(max-r));boundaries[shell]++;
    if(min<lower-guard||max>upper+guard)incursions++;
  }
  assert(worst<=error_limit);
  return {triangles:faces.length,boundaries,worst_radial_error:worst,strict_incursions:incursions};
}

async function main(){
  await fs.mkdir(out,{recursive:true});
  const browser=await chromium.launch({headless:true,executablePath:process.env.PA_POINTING_CHROME});
  const receipt={requests:[],shells:[],errors:[],network:[]};
  try{
    const context=await browser.newContext({offline:true,acceptDownloads:true,viewport:{width:1340,height:1010}});
    const page=await context.newPage();
    page.on("pageerror",error=>receipt.errors.push(error.message));
    page.on("request",event=>{if(/^https?:/i.test(event.url()))receipt.network.push(event.url());});
    const open=async q=>{
      await page.goto(mount+R.toSearch(q));
      await page.waitForFunction(()=>document.querySelector("#reachEvidence")?.textContent,
        null,{timeout:30000});
    };
    const read=async(id,filename)=>{
      const [file]=await Promise.all([page.waitForEvent("download"),page.locator("#"+id).click()]);
      const bytes=await fs.readFile(await file.path());
      await fs.writeFile(path.join(out,filename),bytes);
      return bytes;
    };
    const readJson=async filename=>JSON.parse(await read("save",filename));
    const checkIdentity=async evidence=>{
      const route=R.fromSearch(await page.locator("#idealLink").getAttribute("href"));
      assert.deepEqual(route,evidence.request);
      assert.equal(E.assess(route).request_digest,evidence.request_digest);
      return route;
    };

    await open({...request,resolution:12,limits:pitch(-59,59),coverage_mode:"heading-only"});
    assert.equal(await page.locator("#fullEvidence").textContent(),"Full pointing undecided");
    await page.locator("#showMissing").click();
    await page.waitForFunction(()=>document.querySelector("#fullEvidence")?.textContent==="Partial pointing");
    for(const [i,x] of ["0","0","1"].entries())await page.locator("#direction input").nth(i).fill(x);
    await page.getByRole("button",{name:"Test request",exact:true}).click();
    const before=await readJson("W-59-linked.json"),route=await checkIdentity(before);
    assert.equal(before.limited,"PARTIAL");
    assert(before.request.missing_heading);
    await open(route);
    const after=await readJson("W-59-reopened.json");
    assert.equal(after.limited,"PARTIAL");
    assert.equal(after.request_digest,before.request_digest);
    await page.locator("#target input").first().fill("1.5");
    assert(await page.locator("#save").isDisabled());
    await page.getByRole("button",{name:"Test request",exact:true}).click();
    const edited=await readJson("W-59-edited.json");
    assert(!edited.request.missing_heading&&!edited.missing_heading_evidence);
    assert.notEqual(edited.request_digest,after.request_digest);
    receipt.requests.push({linked:before.request_digest,reopened:after.request_digest,edited:edited.request_digest});

    for(const [angle,n] of [[60,52],[60,76],[49.66,52],[49.66,76]]){
      const q={...request,target:[angle===60?1.74:1.5447,0,0],limits:pitch(-angle,angle),resolution:n};
      const stem="W-"+angle+"-n"+n;
      await open(q);
      const evidence=await readJson(stem+"-section.json"),audit=evidence.full_export;
      await checkIdentity(evidence);
      assert.equal(evidence.limited,"FULL");
      assert(evidence.section_radial[0].band_width>0);
      assert.match(await page.locator("#sectionText").textContent(),/Green contours show analytical full pointing/);
      const checked=P.independentPosition(W,evidence.solution.q);
      assert(Math.hypot(...sub(checked,q.target))<1e-10);
      const both=await read("download",stem+"-combined.obj");
      assert.equal(hash(both),evidence.obj_artifact.sha256);
      assert.equal(both.length,evidence.obj_artifact.byte_length);
      const csv=(await read("sectionCsv",stem+"-section.csv")).toString("utf8").trim().split("\n");
      assert.equal(csv.length,evidence.section_samples.inside_ideal+1);
      assert(csv[1].startsWith(evidence.request_digest+","));
      const combined=solidAudit(both,audit.bands[0],audit.audit?.containment_guard??0);
      await page.locator('button[data-mode="full_pointing"]').click();
      const selected=await readJson(stem+"-full-selection.json");
      let fullHash=null,fullAudit=null;
      if(angle===60){
        assert.equal(audit.status,"BOUNDED_APPROXIMATION");
        const full=await read("download",stem+"-full.obj");
        assert.equal(hash(full),selected.obj_artifact.sha256);
        fullHash=hash(full);
        fullAudit=solidAudit(full,audit.bands[0],audit.audit.containment_guard);
        assert.deepEqual(fullAudit,combined);
        assert.equal(fullAudit.triangles,audit.face_count);
        assert.equal(fullAudit.strict_incursions,audit.audit.strict_incursions);
      }else{
        assert.equal(audit.status,"WITHHELD");
        assert.equal(selected.obj_artifact.status,"WITHHELD");
        assert(await page.locator("#download").isDisabled());
        assert.match(await page.locator("#caution").textContent(),/Full-pointing solid unavailable/);
        assert(evidence.integrated_full_volume>0&&evidence.mesh_volumes.limited[1]===null);
        assert.equal(combined.triangles,0);
      }
      await page.screenshot({path:path.join(out,stem+".png"),fullPage:true});
      receipt.shells.push({angle,n,target:q.target,position:evidence.position_evidence.decision,
        heading:evidence.direction_evidence.decision,classification:evidence.limited,
        selected:evidence.request_digest,combined_sha256:hash(both),full_sha256:fullHash,
        reopened:combined,export:audit});
    }
  }finally{
    await browser.close();
    await fs.writeFile(path.join(out,"receipt.json"),JSON.stringify(receipt,null,2)+"\n");
  }
  assert.deepEqual(receipt.network,[]);
  assert.deepEqual(receipt.errors,[]);
  console.log(JSON.stringify(receipt,null,2));
}
main().catch(error=>{console.error(error);process.exitCode=1;});
