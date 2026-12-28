"use strict";
const assert=require("node:assert/strict");
const fs=require("node:fs/promises");
const path=require("node:path");
const {fileURLToPath,pathToFileURL}=require("node:url");
const {chromium}=require(process.env.PA_POINTING_PLAYWRIGHT||"playwright");
const [root,out]=process.argv.slice(2);
const specs=[
  ["02e","Arm 09 · 02E section","uru-02e-inspection-v1","section-data.js"],
  ["02f","02F · Joint-limit explorer","uru.02f.inspection.v1","data.js"],
  ["02f1","02F.1 · Analytical closure","uru.02f1.inspection.v1","data.js"]
];

async function main(){
  if(!root||!out)throw Error("Use check_uru_02f2_archived_routes.cjs CLEAN_OFFLINE_ROOT NEW_OUTPUT");
  await fs.mkdir(out,{recursive:true});
  const base=path.resolve(root,"lab");
  const browser=await chromium.launch({headless:true,executablePath:process.env.PA_POINTING_CHROME});
  const page=await browser.newPage({offline:true,viewport:{width:1440,height:900}});
  const issues=[], visited=[];
  page.on("pageerror",e=>issues.push(String(e)));
  page.on("request",r=>{
    const url=new URL(r.url());
    if(url.protocol!=="file:"||!fileURLToPath(url).startsWith(base+path.sep))issues.push(url.href);
    visited.push(url.href);
  });
  try {
    const results=[];
    for(const [name,link,schema,source] of specs){
      await page.goto(pathToFileURL(path.join(base,"workspace_atlas","index.html")).href);
      await page.getByRole("link",{name:link,exact:true}).click();
      await page.waitForFunction(({name,schema})=>{
        const value={
          "02e":()=>window.uru02eInspection?.request(),
          "02f":()=>window.uru02fInspection?.exportRecord(),
          "02f1":()=>window.uru02f1Inspection?.exportRecord()
        };
        return value[name]()?.schema===schema;
      },{name,schema});
      const target=path.join(base,"uru_"+name,"index.html");
      const asset=pathToFileURL(path.join(base,"uru_"+name,source)).href;
      assert.equal(fileURLToPath(new URL(page.url())),target);
      assert.ok(visited.includes(asset));
      const unexpected=await page.evaluate(()=>Boolean(window.uru02f2Lab));
      assert.equal(unexpected,false);
      await page.screenshot({path:path.join(out,name+"-archived.png"),animations:"disabled"});
      results.push({name,schema,target,asset});
    }
    assert.deepEqual(issues,[]);
    await fs.writeFile(path.join(out,"archived-routes-browser.json"),JSON.stringify({status:"PASS",engine:browser.version(),results,issues},null,2)+"\n");
    console.log("PASS: old 02E, 02F and 02F.1 Gallery links reopen archived data offline with no 02F.2 activation.");
  }finally{await browser.close();}
}
main().catch(e=>{console.error(e);process.exitCode=1;});

