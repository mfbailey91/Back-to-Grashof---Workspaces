/* Offline integration at the normal lab entry point. */
"use strict";
const assert = require("node:assert/strict");
const fs = require("node:fs/promises");
const path = require("node:path");
const {pathToFileURL} = require("node:url");
const {chromium} = require(process.env.PA_POINTING_PLAYWRIGHT || "playwright");
const {cases} = require("./workspace_cases.json");
const out = process.argv[2];

async function test() {
  if (out) await fs.mkdir(out,{recursive:true});
  const browser = await chromium.launch({headless:true,executablePath:process.env.PA_POINTING_CHROME});
  try {
    const page = await browser.newPage({
      offline:true,acceptDownloads:true,viewport:{width:1440,height:1080},
    });
    const errors = [], requests = [];
    page.on("pageerror",error => errors.push(error.message));
    page.on("requestfailed",request => errors.push(request.url()));
    page.on("request",request => requests.push(request.url()));
    const lab = pathToFileURL(path.join(__dirname,"index.html"));
    const snapshot = () => page.evaluate(() => pointingLab.getPointing());
    const slide = index => page.evaluate(id => {
      pointingLab.setView("slides");
      pointingLab.goToSlide(id);
    },index);
    const edit = (name,value) => page.locator("#"+name).evaluate((el,next) => {
      el.value=next;
      el.dispatchEvent(new Event("input",{bubbles:true}));
    },value);
    await page.goto(lab.href);
    const preserved = await snapshot();
    for (const item of cases) {
      await page.selectOption("#workspaceExample",item.id);
      const view = await snapshot();
      const lengths = await page.evaluate(() => {
        const {a,b,c} = pointingLab.getState();
        return [a,b,c];
      });
      assert.deepEqual(lengths,item.lengths_decimal.map(Number));
      assert.deepEqual(view.target,preserved.target);
      assert.deepEqual(view.direction,preserved.direction);
      assert.deepEqual(view.workspace,item.full_pointing_intervals);
    }
    const shared = new URL(lab.href);
    shared.search = new URLSearchParams({example:"06",target:"0,0,0",direction:"0,0,1"});
    await page.goto(shared.href);
    assert.deepEqual((await snapshot()).target,[0,0,0]);
    assert.equal((await snapshot()).pose.valid,false);
    assert.equal(await page.locator("#arm").getAttribute("data-assembled"),"false");
    await edit("c",.25);
    assert.deepEqual((await snapshot()).target,[0,0,0]);

    shared.search = new URLSearchParams({example:"09",target:"1.5,0,0",direction:"1,0,0"});
    await page.goto(shared.href);
    await slide(4);
    assert.equal((await snapshot()).atlas.full,true);
    await page.selectOption("#workspaceRoute","analytical");
    await page.selectOption("#workspaceGroup","full_pointing");
    assert.match(await page.locator("#workread").innerText(),/\{0\} ∪ \{1.5\}.*zero volume/);
    const exactDownload = page.waitForEvent("download");
    await page.locator("#downloadWorkspaceMesh").click();
    const exact = await exactDownload;
    const obj = await fs.readFile(await exact.path(),"utf8");
    assert.match(obj,/^p 1$/m);
    assert.match(obj,/^f /m);
    if (out) await exact.saveAs(path.join(out,"equality-origin-and-sphere.obj"));
    await page.selectOption("#workspaceRoute","sampled");
    await page.waitForFunction(() => !document.querySelector("#downloadWorkspaceMesh").disabled);
    assert.match(await page.locator("#workread").innerText(),/81³.*0\.08.*Isolated radii/);
    const emptyDownload = page.waitForEvent("download");
    await page.locator("#downloadWorkspaceMesh").click();
    const empty = await fs.readFile(await (await emptyDownload).path(),"utf8");
    assert.doesNotMatch(empty,/^f /m);

    await page.selectOption("#workspaceExample","03");
    await page.locator("#generateWorkspaceMesh").click();
    await page.waitForFunction(() => !document.querySelector("#downloadWorkspaceMesh").disabled);
    await page.selectOption("#workspaceGroup","combined");
    const selected = await snapshot();
    await page.locator("#workspaceCutaway").uncheck();
    await page.locator("#workspaceWire").check();
    await page.evaluate(() => pointingLab.setCamera("front"));
    assert.deepEqual(await snapshot(),selected);
    await page.locator("#workspaceCutaway").check();
    if (out) await page.locator("#workspace").screenshot({path:path.join(out,"lab-case-03-sampled.png")});

    await edit("a",1.43);
    assert.deepEqual((await snapshot()).target,selected.target);
    assert.equal(await page.locator("#downloadWorkspaceMesh").isDisabled(),true);
    await page.locator("#generateWorkspaceMesh").click();
    await page.waitForFunction(() => !document.querySelector("#downloadWorkspaceMesh").disabled);
    assert.match(await page.locator("#workread").innerText(),/41³/);
    const current = await snapshot();
    const sampledDownload = page.waitForEvent("download");
    await page.locator("#downloadWorkspaceMesh").click();
    const sampled = await sampledDownload;
    const custom = await fs.readFile(await sampled.path(),"utf8");
    assert.match(custom,/^g reachable$/m);
    assert.match(custom,/^g full_pointing$/m);
    assert.match(custom,/^f /m);
    if (out) await sampled.saveAs(path.join(out,"edited-arm-sampled.obj"));

    await slide(0);
    await page.locator("#armaxes").check();
    await page.selectOption("#housingScale",".8");
    assert.deepEqual(await snapshot(),current);
    await page.evaluate(() => {
      pointingLab.setAnimationMode("joint");
      pointingLab.scrub(.6);
    });
    const demo = await snapshot();
    assert(demo.pose.valid);
    assert.notDeepEqual(demo.target,current.target);
    assert.match(await page.locator("#jointDemoStamp").innerText(),/R4.*target follows source FK/);
    await page.evaluate(() => pointingLab.setAnimationMode("great"));
    const afterDemo = await snapshot();
    assert.deepEqual(afterDemo.target,current.target);
    assert.deepEqual(afterDemo.direction,current.direction);

    await slide(6);
    await page.waitForFunction(() => [...document.querySelectorAll(".gallery-plates img")]
      .every(img => img.naturalWidth>0));
    if (out) await page.pdf({path:path.join(out,"lab-gallery-slide.pdf"),printBackground:true,preferCSSPageSize:true});
    await page.setViewportSize({width:390,height:850});
    assert(await page.evaluate(() => document.documentElement.scrollWidth<=window.innerWidth));
    assert.deepEqual(errors,[]);
    assert(requests.every(url => url.startsWith("file:") || url.startsWith("blob:")));
    console.log("Passed ten fixed-target presets, deep links, mesh routes, OBJ exports, articulation, narrow and print.");
  } finally {
    await browser.close();
  }
}
test().catch(error => { console.error(error); process.exitCode=1; });
