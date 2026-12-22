"use strict";
const assert = require("node:assert/strict");
const fs = require("node:fs/promises");
const path = require("node:path");
const {pathToFileURL} = require("node:url");
const {chromium} = require(process.env.PA_POINTING_PLAYWRIGHT || "playwright");
const [root, output, entry="index.html"] = process.argv.slice(2);
async function download(page,id) {
  const [item] = await Promise.all([page.waitForEvent("download"),page.locator("#"+id).click()]);
  return fs.readFile(await item.path(),"utf8");
}
async function main() {
  const b = await chromium.launch({headless:true,executablePath:process.env.PA_POINTING_CHROME});
  const signals = {browser:b.version(),entry,errors:[],network:[]};
  try {
    const context = await b.newContext({offline:true,acceptDownloads:true,viewport:{width:1360,height:1100}});
    const page = await context.newPage();
    page.on("pageerror",e=>signals.errors.push(e.message));
    page.on("console",msg=>{if(msg.type()==="error")signals.errors.push(msg.text());});
    page.on("request",req=>{if(/^https?:/.test(req.url()))signals.network.push(req.url());});
    await page.goto(pathToFileURL(path.join(root,entry)).href);
    assert.match(await page.title(),/02D.1/);
    assert.match(await page.locator("#w-result").innerText(),/YES.*YES.*PARTIAL/s);
    await page.locator("#heading").selectOption("1");
    assert.match(await page.locator("#w-result").innerText(),/YES.*NO.*PARTIAL/s);
    await page.locator("#phase").selectOption("0");
    const first=JSON.parse(await download(page,"download-section"));
    assert.equal(first.summary.decision,"OPEN");
    await page.locator("#phase").selectOption("2");
    const improved=JSON.parse(await download(page,"download-section"));
    assert.equal(improved.summary.decision,"IN");
    assert.equal(improved.summary.shift,.5);
    assert.deepEqual(improved.target,first.target);
    const [world, strips] = await Promise.all(["#b0", "#b1"].map(id => page.locator(id).boundingBox()));
    assert.equal(world.width, strips.width);
    assert.equal(world.height, strips.height);
    const table = await download(page,"download-table");
    assert.equal(table.trimEnd().split(/\r?\n/).length,5);
    assert.match(await page.locator("#surface-reason").innerText(),/OBJ/);
    assert.equal(await page.getByRole("link",{name:/B1.*OBJ|C.*candidate OBJ/}).count(),0);
    const mesh = await download(page,"download-reference");
    assert.match(mesh,/^v /m);
    assert.equal(mesh,await fs.readFile(path.join(root,"reference","10_A-refined.obj"),"utf8"));
    await fs.mkdir(output,{recursive:true});
    await page.screenshot({path:path.join(output,"02d1-same-coordinate-sections.png"),fullPage:true});
    const url = new URL(await page.locator("#arm09-editor").getAttribute("href"),page.url());
    const request = JSON.parse(url.searchParams.get("uru02b"));
    await page.locator("#arm09-editor").click();
    assert.match(await page.locator("#witness").innerText(),/Position NO/);
    const linked = await page.locator("#idealLink").getAttribute("href");
    assert.deepEqual(JSON.parse(new URL(linked,page.url()).searchParams.get("uru02b")).target,request.target);
    await page.locator("#idealLink").click();
    await page.locator("#workspaceCompare").waitFor();
    assert.equal(await page.locator("#workspaceCompare .workspace-pane").count(),2);
    await page.goBack();
    await page.goBack();
    assert.match(await page.title(),/02D.1/);
    assert.deepEqual(signals.errors,[]);
    assert.deepEqual(signals.network,[]);
    await fs.writeFile(path.join(output,"browser-receipt.json"),JSON.stringify(signals,null,2)+"\n");
    console.log("PASS equally scaled sections, JSON/CSV/reference OBJ downloads, and arm 09 articulated return");
  } finally {
    await b.close();
  }
}
main().catch(e=>{console.error(e);process.exitCode=1;});
