// Optional real Chromium smoke test. Requires Node + Playwright + browser.
// Usage: node scripts/test_explorer_browser.cjs runs/.../index.html
const {chromium}=require("playwright");
const {pathToFileURL}=require("node:url");
const path=require("node:path");
const assert=require("node:assert/strict");
(async()=>{
 const browser=await chromium.launch({headless:true});
 try{
  const page=await browser.newPage({viewport:{width:1500,height:950}});
  const errors=[],network=[];
  page.on("pageerror",e=>errors.push(String(e)));
  page.on("request",r=>{if(/^https?:/.test(r.url()))network.push(r.url())});
  await page.goto(pathToFileURL(path.resolve(process.argv[2])).href);
  await page.locator("#content .card").first().waitFor();
  for(const name of ["Architecture","Operation catalog","Deployment","Evidence library","Coverage & quality","Overview"]){
   await page.locator("#primary-nav").getByRole("button",{name,exact:true}).click();
   assert.ok(await page.locator("#content .card").count(),name);
  }
  if(await page.locator("#ops-nav button").count()){
   await page.locator("#ops-nav button").first().click();
   for(const name of ["Data flow","State changes","Deployment","Explanation","Journey"]){
    await page.locator(".tabs").getByRole("button",{name,exact:true}).click();
    assert.ok(await page.locator("#content .card").count(),name);
   }
   await page.getByText("Explore local control flow",{exact:true}).locator("..").locator(".listrow button").first().click();
   assert.match(await page.locator("#content h2").first().innerText(),/Local control flow/);
  }
  const term=await page.evaluate(()=>JSON.parse(document.getElementById("model").textContent).graph.nodes.find(n=>n.kind==="function")?.label??"component");
  await page.locator("#search").fill(term);
  await page.locator("#searchGo").click();
  if(await page.locator("#content .listrow button").count()){
   await page.locator("#content .listrow button").first().click();
   assert.ok(await page.locator("#inspection h2").innerText());
  }
  await page.locator("#primary-nav").getByRole("button",{name:"Overview",exact:true}).click();
  await page.setViewportSize({width:390,height:844});
  assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+2),"Mobile page overflow");
  assert.deepEqual(errors,[]);
  assert.deepEqual(network,[]);
  console.log("PASS: Chromium navigation, operation tabs, CFG, search, mobile overflow and no network.");
 }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
