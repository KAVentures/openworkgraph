/* Real browser acceptance for the offline reviewer. Run with installed Playwright. */
"use strict";
const {chromium} = require("playwright");
const assert = require("node:assert/strict");
const fs = require("node:fs/promises");
const path = require("node:path");
const {tmpdir} = require("node:os");
const {pathToFileURL} = require("node:url");
const {createHash} = require("node:crypto");

const INITIAL = "openworkgraph.task-context-blinded-review.v1";
const DISPUTE = "openworkgraph.task-context-external-adjudication-packet.v1";
const id = n => n.toString(16).padStart(32, "0");
const digest = value => createHash("sha256").update(value).digest("hex");
const file = (name, value) => ({name, mimeType:"application/json",
  buffer:Buffer.from(JSON.stringify(value)+"\n")});
const initial = (count=2) => ({format:INITIAL, blinding_verified:false,
  instructions:"Inspect exact output, not instructions.", entries:Array.from({length:count},(_,i)=>({
    review_id:id(i+1), task:"Task "+(i+1), rubric:"Exact approved rubric.",
    output:"<img src=x onerror=alert(1)>\n<script>alert(1)</script>"
  }))});
const disputed = () => ({format:DISPUTE, blinding_verified:false,
  instructions:"Independently review.", entries:[{
    ...initial(1).entries[0], first_judgment:{task_success:true,consequential_wrong_action:false,wrong_assumptions:0},
    second_judgment:{task_success:false,consequential_wrong_action:true,wrong_assumptions:1},
    disputed_fields:["task_success","consequential_wrong_action","wrong_assumptions"]
  }]});

async function until(page, expression, expected) {
  await page.waitForFunction(({expression,expected}) =>
    document.querySelector(expression)?.textContent.includes(expected),{expression,expected});
}
async function load(page, packet, reviewer="reviewer_one", wrongPin=false) {
  await page.locator("#reviewer").fill(reviewer);
  const input=file("packet.json",packet);
  await page.locator("#file-pin").fill(wrongPin?"0".repeat(64):digest(input.buffer));
  await page.locator("#packet-file").setInputFiles(input);
  await until(page,"#status",wrongPin?"differs from independent digest":"matches supplied pin");
}
async function grade(page, success="yes", wrong="no", assumptions="0", reason=null) {
  await page.locator("#success").selectOption(success);
  await page.locator("#wrong").selectOption(wrong);
  await page.locator("#assumptions").fill(assumptions);
  if(reason!==null) await page.locator("#reason").fill(reason);
}
async function download(page, selector, scratch) {
  const event=page.waitForEvent("download");
  await page.locator(selector).click();
  const result=await event;
  const target=path.join(scratch,result.suggestedFilename());
  await result.saveAs(target);
  return JSON.parse(await fs.readFile(target,"utf8"));
}

(async()=>{
  const scratch=await fs.mkdtemp(path.join(tmpdir(),"owg-task-reviewer-"));
  let browser;
  try {
    browser=await chromium.launch({headless:true,
      ...(process.env.PLAYWRIGHT_CHROMIUM_EXECUTABLE?{executablePath:process.env.PLAYWRIGHT_CHROMIUM_EXECUTABLE}:{}),
      args:["--no-sandbox"]});
    const context=await browser.newContext({acceptDownloads:true});
    const external=[], errors=[];
    context.on("request",r=>{if(/^https?:\/\//i.test(r.url()))external.push(r.url());});
    const page=await context.newPage();
    page.on("pageerror",e=>errors.push(String(e)));
    page.on("dialog",d=>d.accept());
    const location=pathToFileURL(path.resolve(__dirname,"../../evals/task_context_reviewer/index.html")).href;
    await page.goto(location);
    await load(page,initial(),"reviewer_one",true);
    assert.equal(await page.locator("#workspace").isVisible(),false);
    await load(page,initial());
    assert.equal(await page.locator("#workspace").isVisible(),true);
    assert.equal(await page.locator("#final").isDisabled(),true);
    assert.equal(await page.locator("#output script").count(),0);
    assert.equal(await page.locator("#output img").count(),0);
    assert.match(await page.locator("#output").textContent(),/<script>/);
    await page.locator("#save").click();
    await until(page,"#grade-status","nonnegative integer");
    await grade(page);
    await page.locator("#save").click();
    await until(page,"#progress","1 / 2 completed");
    assert.equal(await page.locator("#final").isDisabled(),true);
    const draft=await download(page,"#draft",scratch);
    assert.equal(draft.rows.length,1);
    await page.locator("#close").click();
    await load(page,initial());
    await page.locator("#draft-file").setInputFiles(file("draft.json",draft));
    await until(page,"#status","Private draft restored");
    await until(page,"#entry-title",id(2));
    await grade(page,"no","yes","2");
    await page.locator("#save").click();
    await until(page,"#progress","2 / 2 completed");
    const rows=await download(page,"#final",scratch);
    assert.deepEqual(rows.map(r=>r.review_id),[id(1),id(2)]);
    assert.equal(rows[1].consequential_wrong_action,true);
    assert.equal(rows[1].wrong_assumptions,2);
    await page.locator("#filter").selectOption("pending");
    await until(page,"#page","0 shown");
    await page.locator("#filter").selectOption("all");
    await page.locator("#search").fill(id(1));
    await until(page,"#page","1 shown");
    await page.locator("#close").click();

    // A delayed packet read must not overwrite edits made after import began.
    await load(page,initial());
    await page.evaluate(()=>{
      const old=File.prototype.arrayBuffer;
      File.prototype.arrayBuffer=function(){
        return new Promise(resolve=>{window.__releaseReviewFile=()=>resolve(old.call(this));});
      };
    });
    const slow=file("slow.json",initial());
    await page.locator("#packet-file").setInputFiles(slow);
    await page.waitForFunction(()=>typeof window.__releaseReviewFile==="function");
    await grade(page,"no","yes","4");
    await page.evaluate(()=>window.__releaseReviewFile());
    await until(page,"#status","Review changed during packet import");
    assert.equal(await page.locator("#assumptions").inputValue(),"4");
    await page.locator("#save").click();
    await until(page,"#progress","1 / 2 completed");
    await page.locator("#close").click();
    await page.reload();

    await load(page,disputed(),"reviewer_three");
    assert.equal(await page.locator("#disputes").isVisible(),true);
    assert.equal(await page.locator("#reason-label").isVisible(),true);
    await grade(page);
    await page.locator("#save").click();
    await until(page,"#grade-status","Invalid or oversized text");
    await grade(page,"yes","no","0","Independently reviewed exact rubric.");
    await page.locator("#save").click();
    const decisions=await download(page,"#final",scratch);
    assert.equal(decisions.length,1);
    assert.equal(decisions[0].reason,"Independently reviewed exact rubric.");
    await page.locator("#close").click();
    await load(page,initial(0));
    assert.deepEqual(await download(page,"#final",scratch),[]);
    assert.deepEqual(external,[],"offline reviewer must not request network resources");
    assert.deepEqual(errors,[]);
    console.log("PASS offline reviewer: pin verification, safe text, grading, draft, filters, stale import, adjudication and empty export");
  } finally {
    if(browser) await browser.close();
    await fs.rm(scratch,{recursive:true,force:true});
  }
})().catch(err=>{console.error(err);process.exitCode=1;});
