import test from "node:test";
import assert from "node:assert/strict";
import {chromium} from "playwright-core";
import {downloadClip} from "./flow-download.mjs";

test("More downloads the selected video's file when two tiles are present",async()=>{
  const browser=await chromium.launch({channel:"chrome",headless:true,chromiumSandbox:true});
  try{
    const page=await browser.newPage();
    await page.setContent([1,2].map(i=>`<section role="group" aria-label="Shot ${i}">
      <div role="group" aria-label="Generated video"></div>
      <button onclick="this.nextElementSibling.hidden=false">More</button>
      <a role="menuitem" hidden download="${i}.mp4" href="data:application/octet-stream,fixture${i}">Download</a>
      </section>`).join(""));
    const tile=page.getByRole("group",{name:"Shot 2",exact:true});
    const asset=await downloadClip(page,tile);
    assert.equal(asset.suggestedFilename(),"2.mp4");
    assert.equal(await asset.failure(),null);
  }finally{await browser.close();}
});

