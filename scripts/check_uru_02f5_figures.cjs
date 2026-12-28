"use strict";
const assert = require("node:assert/strict");
const fs = require("node:fs/promises");
const path = require("node:path");
const { pathToFileURL } = require("node:url");
const { chromium } = require("playwright");

async function main() {
  const [source, output] = process.argv.slice(2);
  await fs.mkdir(output);
  const offline = path.join(output, "fresh offline figures");
  await fs.cp(source, offline, {recursive:true});
  const facts = JSON.parse(await fs.readFile(path.join(offline,"atlas-figures.json")));
  const chrome = await chromium.launch({headless:true,executablePath:process.env.PA_POINTING_CHROME});
  try {
    const context = await chrome.newContext({offline:true,viewport:{width:1160,height:900}});
    const page = await context.newPage();
    const errors = [];
    page.on("pageerror", error => errors.push(error.message));
    await page.goto(pathToFileURL(path.join(offline,"index.html")).href);
    const images = await page.locator("img").evaluateAll(items=>items.map(image=>({
      src:image.getAttribute("src"),width:image.naturalWidth,height:image.naturalHeight
    })));
    assert.equal(images.length,2);
    for (const image of images) assert.ok(image.width>900 && image.height>900,JSON.stringify(image));
    const visible = page.locator("#profiles-table tbody tr:visible");
    assert.equal(await visible.count(),189);
    const counts = {};
    for (const grade of ["NONEMPTY","EMPTY","OPEN"]) {
      await page.locator("#filter").selectOption(grade);
      counts[grade]=await visible.count();
      assert.equal(counts[grade],facts.profiles.filter(profile=>profile.outcomes.finite.status===grade).length);
    }
    assert.equal(errors.length,0,errors.join(", "));
    await page.locator("#filter").selectOption("all");
    await page.screenshot({path:path.join(output,"offline-figures-desktop.png")});
    await page.setViewportSize({width:420,height:780});
    assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth),420);
    await page.screenshot({path:path.join(output,"offline-figures-mobile.png")});
    await fs.writeFile(path.join(output,"offline-figures.json"),JSON.stringify({images,counts,errors,profiles:189,offline:true,mobileWidth:420}));
  } finally {
    await chrome.close();
  }
}
main().catch(error=>{console.error(error);process.exitCode=1;});
