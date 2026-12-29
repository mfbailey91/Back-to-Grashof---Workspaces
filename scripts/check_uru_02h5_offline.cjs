"use strict";

const assert = require("node:assert/strict");
const fs = require("node:fs/promises");
const path = require("node:path");
const {pathToFileURL} = require("node:url");
const {chromium} = require(process.env.PA_POINTING_PLAYWRIGHT || "playwright");

const [input, output] = process.argv.slice(2);

function monitor(page, root) {
  const report = {remote: [], escaped: [], failed: [], errors: [], local: []};
  const base = pathToFileURL(path.resolve(root)+path.sep).href;
  page.on("pageerror", error => report.errors.push(error.message));
  page.on("console", event => {
    if (event.type() === "error") report.errors.push(event.text());
  });
  page.on("requestfailed", event => report.failed.push(event.url()));
  page.on("request", event => {
    const url = event.url();
    if (/^https?:/i.test(url)) report.remote.push(url);
    else if (url.startsWith(base)) report.local.push(decodeURIComponent(url.slice(base.length)));
    else if (!url.startsWith("blob:") && !url.startsWith("data:")) report.escaped.push(url);
  });
  return report;
}

async function waitAttribute(page, selector, name, value) {
  await page.waitForFunction(([selector, name, value]) =>
    document.querySelector(selector)?.getAttribute(name) === value, [selector, name, value], {timeout:30000});
}

async function point(page, values, reach, full) {
  for (const [i,id] of ["tip-x","tip-y","tip-z"].entries()) await page.locator("#"+id).fill(values[i]);
  assert.equal(await page.locator("#export").isDisabled(), true, "edited input invalidates the earlier export");
  await page.locator("#check-tip").press("Enter");
  await waitAttribute(page,"#point-status","data-reach",reach);
  await waitAttribute(page,"#point-status","data-full",full);
}

async function save(page, report, file, expected) {
  const [download] = await Promise.all([page.waitForEvent("download"),page.locator("#export").press("Enter")]);
  await download.saveAs(path.join(output,file));
  const packet = JSON.parse(await fs.readFile(path.join(output,file),"utf8"));
  assert.equal(packet.schema,"uru.02h5.inspection.v2");
  assert.equal(packet.selection.case,expected.case);
  assert.equal(packet.point.reach,expected.reach);
  assert.equal(packet.point.full_pointing,expected.full);
  if (expected.tip) assert.deepEqual(packet.point.tip,expected.tip);
  if (expected.method) assert.equal(packet.selection.method,expected.method);
  if (expected.format) assert.equal(packet.selection.format,expected.format);
  if (expected.hash) assert.equal(packet.selection.mesh_sha256,expected.hash);
  if (expected.section !== undefined) assert.equal(packet.selection.section_id,expected.section);
  if (expected.offset !== undefined) assert.equal(packet.presentation.offset,expected.offset);
  if (expected.method === "analytical") assert.equal(packet.selection.mesh_sha256,null);
  report.downloads.push({file,case:packet.selection.case,tip:packet.point.tip,reach:packet.point.reach,
    full_pointing:packet.point.full_pointing,method:packet.selection.method,format:packet.selection.format,
    section_id:packet.selection.section_id,mesh_sha256:packet.selection.mesh_sha256});
  return packet;
}

async function inspectOnset(page, root, comparisons, artifacts) {
  const find = name => page.evaluate(tag=>window.Uru02h5Science.failures.onset.findIndex(row=>row.id===tag),name);
  const tag = "false-gap-first-pp";
  await page.locator("#example").selectOption(String(await find(tag)));
  await page.locator("#open-example").press("Enter");
  const current = page.locator('#example-evidence [data-evidence-lane="current"] tr');
  const archive = page.locator('#example-evidence [data-evidence-lane="historical"] tr');
  const oldChart = archive.filter({hasText:/02H\.3 · C\/RL · L3 · JS/});
  assert.equal(await oldChart.count(),1);
  assert.match(await oldChart.innerText(),/Agreement PASS/);
  const select = async method => {
    await page.locator("#method").selectOption(method);
    await page.locator("#level").selectOption("3");
    await page.locator("#format").selectOption("JS");
    await waitAttribute(page,"#section-status","data-mesh","shown");
  };
  for (const [method,grade] of [["C","FAIL"],["C1","PASS"],["B","PASS"]]) {
    await select(method);
    const mesh = comparisons.rows["02-typical90"][method]["3"];
    const wire = mesh.formats.JS.wire_sha256;
    assert.equal(await current.count(),1);
    assert.equal(await current.getAttribute("data-candidate"),mesh.candidate);
    assert.equal(await current.getAttribute("data-source-stage"),"02H.4");
    assert.equal(await current.getAttribute("data-wire-sha256"),wire);
    assert.match(await current.innerText(),new RegExp("Agreement "+grade));
    const packet = await save(page,artifacts,`arm02-onset-${method}.json`,{case:"02-typical90",reach:"YES",full:"YES",
      method,format:"JS",hash:wire});
    assert.equal(packet.selection.source_stage,"02H.4");
    assert.equal(packet.selection.candidate,mesh.candidate);
    assert.equal(packet.failure_inspection.status,"MATCHED");
    assert.equal(packet.failure_inspection.observation.grade,grade);
    assert.equal(packet.failure_inspection.observation.wire_sha256,wire);
    assert.equal(packet.failure_inspection.observation.candidate,mesh.candidate);
    assert.equal(packet.failure_inspection.observation.request_id,packet.failure_inspection.current_request_id);
    assert.notEqual(packet.failure_inspection.request_id,packet.failure_inspection.current_request_id);
    if (method==="B") {
      const oldBoundary = archive.filter({hasText:/02H\.3 · B\/B-rep · L3 · JS/});
      assert.notEqual(await oldBoundary.getAttribute("data-wire-sha256"),wire);
      await page.screenshot({path:path.join(root,"onset-h4-boundary.png"),fullPage:true});
    }
    if (method==="C") await page.screenshot({path:path.join(root,"onset-chart-r.png"),fullPage:true});
  }
  await page.evaluate(id=>{
    const row = window.Uru02h5Science.failures.onset.find(item=>item.id===id)
      .current_observations.find(obs=>obs.method==="B" && obs.level===3 && obs.format==="JS");
    row.wire_sha256 = "0".repeat(64);
  },tag);
  await page.locator("#format").selectOption("OBJ");
  await page.locator("#format").selectOption("JS");
  await waitAttribute(page,"#example-evidence [data-failure-observation]","data-failure-observation","UNAVAILABLE");
  assert.equal(await current.count(),0,"stale hashes cannot reuse a current or an archived observation");
  const mesh = comparisons.rows["02-typical90"].B["3"];
  await page.evaluate(([id,digest])=>{
    const row = window.Uru02h5Science.failures.onset.find(item=>item.id===id)
      .current_observations.find(obs=>obs.method==="B" && obs.level===3 && obs.format==="JS");
    row.wire_sha256 = digest;
  },[tag,mesh.formats.JS.wire_sha256]);
  await page.locator("#example").selectOption(String(await find(`${tag}-reverse`)));
  assert.equal(await current.count(),0);
  await waitAttribute(page,"#example-evidence [data-failure-observation]","data-failure-observation","UNAVAILABLE");
  const unavailable = await save(page,artifacts,"arm02-onset-unavailable.json",{case:"02-typical90",reach:"YES",full:"YES",
    method:"B",format:"JS",hash:mesh.formats.JS.wire_sha256});
  assert.equal(unavailable.failure_inspection.status,"UNAVAILABLE");
  assert.equal(unavailable.failure_inspection.observation,null);
  assert.equal(unavailable.failure_inspection.current_request_id,null);
  artifacts.checks.push("single exact wire observation, separate historical variants and stages, stale hashes and missing readbacks");
}

function clean(report) {
  assert.deepEqual(report.remote,[],"no HTTP(S) requests");
  assert.deepEqual(report.escaped,[],"no local reads outside the extracted bundle");
  assert.deepEqual(report.failed,[],"every requested local resource opened");
  assert.deepEqual(report.errors,[],"no page or console errors");
}

async function controlContrast(page) {
  return page.evaluate(() => {
    const channels = color => color.match(/[\d.]+/g).slice(0,3).map(Number);
    const linear = value => value <= .04045 ? value/12.92 : ((value+.055)/1.055)**2.4;
    const light = color => channels(color).map(value => linear(value/255))
      .reduce((sum,value,i) => sum+value*[.2126,.7152,.0722][i],0);
    return Object.fromEntries(["case","tip-x","check-tip","export"].map(id => {
      const style = getComputedStyle(document.getElementById(id));
      const a = light(style.color), b = light(style.backgroundColor);
      return [id,(Math.max(a,b)+.05)/(Math.min(a,b)+.05)];
    }));
  });
}

async function main() {
  assert.ok(input && output,"usage: node check_uru_02h5_offline.cjs EXTRACTED_SHEET NEW_EVIDENCE_DIR");
  await fs.mkdir(output);
  const root = path.resolve(input), file = pathToFileURL(path.join(root,"index.html")).href;
  const release = JSON.parse(await fs.readFile(path.join(root,"release.json"),"utf8"));
  const comparisons = JSON.parse(await fs.readFile(path.join(root,"comparisons.json"),"utf8"));
  const browser = await chromium.launch({headless:true,executablePath:process.env.PA_POINTING_CHROME,timeout:15000});
  const artifacts = {schema:"uru.02h5.offline-browser.v1",browser:browser.version(),offline:true,
    release_sha256:release.sha256,downloads:[],checks:[]};
  try {
    const native = await browser.newContext({offline:true,acceptDownloads:true,viewport:{width:1512,height:1100}});
    const page = await native.newPage();
    const net = monitor(page,root);
    await page.goto(file);
    await waitAttribute(page,"#robot","data-model","articulated");
    await waitAttribute(page,"#point-status","data-reach","YES");
    await waitAttribute(page,"#point-status","data-full","YES");
    assert.equal(await page.locator("#case").inputValue(),"02-typical90");
    assert.equal(await page.locator("#method").inputValue(),"analytical");
    assert.equal(await page.locator("#level").isDisabled(),true);
    await waitAttribute(page,"#section-status","data-mesh","off");
    assert.equal(net.local.filter(name => name.startsWith("assets/mesh-diagnostic/")).length,0);
    assert.equal(await page.getByRole("slider").count(),6);
    artifacts.control_contrast = await controlContrast(page);
    assert.ok(Object.values(artifacts.control_contrast).every(value => value>=4.5));
    await page.screenshot({path:path.join(output,"default-analytical.png"),fullPage:true});
    artifacts.checks.push("analytical-first articulated startup without loading a mesh");
    await save(page,artifacts,"arm02-default.json",{case:"02-typical90",reach:"YES",full:"YES",
      tip:["17/10","0","0"],method:"analytical"});
    const slider = page.getByRole("slider",{name:"J2 angle"});
    const before = await slider.inputValue();
    await slider.focus();
    await slider.press("ArrowRight");
    assert.notEqual(await slider.inputValue(),before);
    await waitAttribute(page,"#robot","data-pose","manual");
    await page.locator("#use-pose").press("Enter");
    await waitAttribute(page,"#robot","data-pose","manual");
    await point(page,["17/10","0","0"],"YES","YES");
    await slider.press("ArrowRight");
    await waitAttribute(page,"#robot","data-pose","manual");
    await page.locator("#use-witness").press("Enter");
    await waitAttribute(page,"#robot","data-pose","witness");
    artifacts.checks.push("native keyboard joint control and verified pose restoration");

    await point(page,["-1.1","0","0"],"YES","NO");
    await waitAttribute(page,"#robot","data-pose","witness");
    await save(page,artifacts,"arm02-yaw-stop.json",{case:"02-typical90",reach:"YES",full:"NO",
      tip:["-11/10","0","0"],method:"analytical"});

    await page.locator("#plane").selectOption("XY");
    await page.locator("#offset").fill("2.6");
    await page.locator("#offset").press("Tab");
    await page.locator("#sign").selectOption("negative");
    await page.locator("#layer").selectOption("full");
    await point(page,["0","0","-13/5"],"YES","YES");
    const pole = await save(page,artifacts,"arm02-south-pole.json",{case:"02-typical90",reach:"YES",full:"YES",
      tip:["0","0","-13/5"],method:"analytical",offset:"-13/5"});
    assert.equal(pole.selection.layer,"full");
    assert.ok(pole.selection.section_id && pole.selection.section_sha256,"exact named signed pole record");
    await page.locator("#plane").selectOption("YZ");
    await page.locator("#sign").selectOption("entered");
    await page.locator("#offset").fill("1/7");
    await page.locator("#offset").press("Tab");
    const openPlane = await save(page,artifacts,"arm02-open-plane.json",{case:"02-typical90",reach:"YES",full:"YES",
      method:"analytical",section:null,offset:"1/7"});
    assert.equal(openPlane.presentation.sampled_section,true);
    assert.match(await page.locator("#section-status").innerText(),/sample|unavailable|open/i);
    artifacts.checks.push("signed exact contact and unsupported sampled plane remain distinct");

    await page.locator("#case").selectOption("01-typical90");
    await waitAttribute(page,"#robot","data-model","articulated");
    assert.equal(await page.getByRole("slider",{name:"J1 angle"}).getAttribute("max"),"170");
    assert.equal(await page.getByRole("slider",{name:"J2 angle"}).getAttribute("max"),"90");
    assert.equal(await page.getByRole("slider",{name:"J3 angle"}).getAttribute("max"),"135");
    assert.equal(await page.getByRole("slider",{name:"J5 angle"}).getAttribute("max"),"120");
    await point(page,["0","0","9/5"],"YES","YES");
    await page.locator("#plane").selectOption("XY");
    await page.locator("#show-inspection").press("Enter");
    const arm01 = await save(page,artifacts,"arm01-north-pole.json",{case:"01-typical90",reach:"YES",full:"YES",
      tip:["0","0","9/5"],method:"analytical",offset:"9/5"});
    assert.ok(arm01.selection.section_id);
    await page.locator("#case").selectOption("06-typical90");
    await waitAttribute(page,"#robot","data-model","articulated");
    await point(page,["-1.1","0","0"],"NO","NO");
    await save(page,artifacts,"arm06-yaw-excluded.json",{case:"06-typical90",reach:"NO",full:"NO",
      tip:["-11/10","0","0"],method:"analytical"});
    await page.locator("#case").selectOption("02-typical90");
    await waitAttribute(page,"#point-status","data-full","YES");
    await page.locator("#layer").selectOption("both");
    await page.locator("#show-inspection").press("Enter");
    for (const method of ["V","C","C1","B"]) {
      await page.locator("#method").selectOption(method);
      await page.locator("#level").selectOption("2");
      await page.locator("#format").selectOption("JS");
      await waitAttribute(page,"#section-status","data-mesh","shown");
      assert.match(await page.locator("#mesh-evidence").innerText(),/Section fidelity/);
      assert.equal(await page.locator("#point-status").getAttribute("data-full"),"YES");
    }
    await page.locator("#level").selectOption("3");
    await page.locator("#view").selectOption("orbit");
    await page.locator("#format").selectOption("OBJ");
    await waitAttribute(page,"#section-status","data-mesh","shown");
    const candidate = comparisons.rows["02-typical90"].B["3"].formats.OBJ;
    await save(page,artifacts,"arm02-b3-literal.json",{case:"02-typical90",reach:"YES",full:"YES",
      method:"B",format:"OBJ",hash:candidate.wire_sha256});
    await page.screenshot({path:path.join(output,"diagnostic-orbit.png"),fullPage:true});
    assert.match(await page.locator("#section-status").innerText(),/numerical preview|diagnostic/i);
    assert.equal(await page.locator("#point-status").getAttribute("data-full"),"YES");
    await page.locator("#view").selectOption("section");
    await page.locator("#compare-formats").check();
    await waitAttribute(page,"#section-status","data-mesh","shown");
    assert.match(await page.locator("#section-status").innerText(),/paired with JS/);
    assert.equal(await page.locator("#second-wire-key").isVisible(),true);
    assert.equal(await page.locator("#wire-point-status").isVisible(),true);
    assert.match(await page.locator("#wire-point-status").innerText(),
      /Numerical OBJ wire (YES|NO|OPEN).*physical full pointing YES.*comparison (AGREES|DISAGREES|OPEN)/);
    const paired = await save(page,artifacts,"arm02-b3-paired.json",{case:"02-typical90",reach:"YES",full:"YES",
      method:"B",format:"OBJ",hash:candidate.wire_sha256});
    assert.equal(paired.presentation.paired_format,true);
    await page.locator("#layer").selectOption("reach");
    await waitAttribute(page,"#section-status","data-mesh","off");
    assert.equal(await page.locator("#wire-key").isVisible(),false);
    assert.equal(await page.locator("#wire-point-status").isVisible(),false);
    assert.equal(await page.locator("#second-wire-key").isVisible(),false);
    assert.match(await page.locator("#section-status").innerText(),/reach/i);
    await page.locator("#layer").selectOption("both");
    await waitAttribute(page,"#section-status","data-mesh","shown");
    artifacts.checks.push("V, C, C1 and B lazy meshes, both formats and orbit do not decide physical status");

    await inspectOnset(page, output, comparisons, artifacts);

    await page.locator("#method").selectOption("analytical");
    await page.locator("#view").selectOption("section");
    const examples = await page.locator("#example option").allTextContents();
    assert.ok(examples.length>=10);
    const crossing = examples.findIndex(label => /crossing|piercing/i.test(label));
    const cap = examples.findIndex(label => /cap|polar/i.test(label));
    assert.ok(crossing>0 && cap>0,"both crossing and polar evidence are selectable");
    for (const index of [crossing,cap]) {
      await page.locator("#example").selectOption({index});
      await page.locator("#open-example").press("Enter");
      assert.equal(await page.locator("#example-evidence").isVisible(),true);
      if (index === crossing) {
        assert.equal(await page.locator("#example-evidence .crossing").isVisible(),true);
        await page.screenshot({path:path.join(output,"recorded-crossing.png"),fullPage:true});
      }
    }
    await page.screenshot({path:path.join(output,"recorded-failure.png"),fullPage:true});
    artifacts.checks.push("frozen crossing and polar failure panels open by keyboard");
    clean(net);
    await native.close();

    const software = await browser.newContext({offline:true,viewport:{width:435,height:950}});
    await software.addInitScript(() => {
      const original = HTMLCanvasElement.prototype.getContext;
      HTMLCanvasElement.prototype.getContext = function(kind,...args) {
        return /^webgl/.test(kind) || kind === "experimental-webgl" ? null : original.call(this,kind,...args);
      };
    });
    const narrow = await software.newPage();
    const fallback = monitor(narrow,root);
    await narrow.goto(file);
    await waitAttribute(narrow,"#robot","data-model","articulated");
    assert.match(await narrow.locator("#renderer").innerText(),/Canvas/);
    assert.ok(await narrow.evaluate(() => document.documentElement.scrollWidth<=innerWidth+1));
    await narrow.locator("#method").selectOption("B");
    await narrow.locator("#level").selectOption("1");
    await waitAttribute(narrow,"#section-status","data-mesh","shown");
    await narrow.screenshot({path:path.join(output,"canvas-fallback-narrow.png"),fullPage:true});
    clean(fallback);
    await software.close();
    artifacts.checks.push("disconnected narrow canvas fallback with articulated arm and local mesh");
    artifacts.native = net;
    artifacts.fallback = fallback;
    await fs.writeFile(path.join(output,"browser.json"),JSON.stringify(artifacts,null,2)+"\n");
    console.log(`${artifacts.checks.length} pilot checks and ${artifacts.downloads.length} real files opened with zero network calls`);
  } finally {
    await browser.close();
  }
}

main().catch(error => {
  console.error(error);
  process.exitCode=1;
});
