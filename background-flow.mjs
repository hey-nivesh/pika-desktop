import {downloadClip} from "./flow-download.mjs";
import {chromium} from "playwright-core";
import fs from "node:fs/promises";
import path from "node:path";
import {execFileSync, spawn, spawnSync} from "node:child_process";

const run = path.resolve(process.argv[2]);
const profile = path.join(process.env.LOCALAPPDATA, "LocalVideoAgent", "FlowProfile");
const file = name => path.join(run, name);
const record = async (name, value) => {
  await fs.writeFile(file(name+".tmp"),JSON.stringify(value,null,2));
  await fs.rename(file(name+".tmp"),file(name));
};
const notify=message=>fs.appendFile(file("activity.jsonl"),JSON.stringify({time:new Date().toLocaleTimeString("en-GB"),message})+"\n");
let ctx;
async function browser() {
  ctx = await chromium.launchPersistentContext(profile,{channel:"chrome",headless:true,chromiumSandbox:true,acceptDownloads:true});
  const p = ctx.pages()[0] || await ctx.newPage();
  await p.goto("https://flow.google.com",{waitUntil:"domcontentloaded"});
  const enter=p.getByRole("button",{name:"Create with Google Flow",exact:true}).first();
  const home=p.getByRole("button",{name:"New project",exact:true});
  await enter.or(home).first().waitFor({timeout:30000}).catch(()=>{});
  if(await enter.isVisible()) await enter.click();
  return p;
}
async function workspace(timeout) {
  const deadline=Date.now()+timeout;
  while(Date.now()<deadline){
    for(const page of ctx.pages()){
      if(new URL(page.url()).hostname==="flow.google.com" &&
         await page.getByRole("button",{name:"New project",exact:true}).isVisible()) return page;
    }
    await new Promise(resolve=>setTimeout(resolve,500));
  }
}
const button=(page,name)=>page.getByRole("button",{name,exact:true});
async function balance(page){
  await button(page,"Account details").click();
  try {
    const link=page.getByRole("link",{name:/^[\d,]+ Google Flow credits$/});
    return Number((await link.innerText()).match(/[\d,]+/)[0].replaceAll(",",""));
  } finally {
    const backdrop=page.locator(".cdk-overlay-backdrop-showing").last();
    if(await backdrop.isVisible()) await backdrop.click({position:{x:2,y:2}});
    else await page.keyboard.press("Escape");
    await page.getByRole("link",{name:/^[\d,]+ Google Flow credits$/}).waitFor({state:"hidden"});
  }
}
try{
  await browser();
  let page=await workspace(12000);
  if(!page){
    await ctx.close();
    // Google sign-in takes place in a regular, user-operated Chrome session.
    // Wait for Chrome to release the dedicated profile before using it again.
    const candidates = ["ProgramFiles","ProgramFiles(x86)","LOCALAPPDATA"]
      .filter(key=>process.env[key])
      .map(key=>path.join(process.env[key],"Google","Chrome","Application","chrome.exe"));
    let executable;
    for (const candidate of candidates) {
      if(await fs.access(candidate).then(()=>true,()=>false)){executable=candidate;break;}
    }
    if(!executable) throw Error("Installed Google Chrome could not be located");
    console.log("Sign in to Flow in the regular Chrome window. After reaching the project list, close that dedicated window to continue.");
    const login=spawn(executable,["--user-data-dir="+profile,"--new-window","https://flow.google.com"],{stdio:"ignore"});
    await new Promise((resolve,reject)=>{
      login.once("error",reject);
      login.once("exit",code=>code===0 ? resolve() : reject(Error("Sign-in browser exited with code "+code)));
    });
    await browser();
    page=await workspace(30000);
    if(!page) throw Error("Signed-in Flow workspace unavailable in background Chrome");
  }
  const checkpoint=await fs.readFile(file("flow-state.json"),"utf8").then(JSON.parse,error=>{
    if(error.code==="ENOENT") return null;
    throw error;
  });
  let count;
  let localFrom;
  if(checkpoint){
    count=JSON.parse(await fs.readFile(file("budget.json"),"utf8")).count;
    if(!/^https:\/\/flow\.google\.com\/project\/[a-f0-9-]+$/.test(checkpoint.project) ||
       !Number.isInteger(count) || count<1 || count>4) throw Error("Invalid Flow checkpoint");
    await page.goto(checkpoint.project);
    console.log("Checking existing Flow submissions before any new generation");
  }else{
    const credits=await balance(page);
    count=Math.min(4,Math.floor(credits/24));
    if(count===0){
      count=4;
      localFrom=1;
      console.log("Balance below 24 credits. Rendering four local motion-graphics clips.");
    }
    console.log("Available credits:",credits,"planned clips:",count);
    await record("budget.json",{credits,count,costPerClip:24,plannedFlowClips:localFrom ? 0 : count});
    await notify("Writing "+count+" clip prompts with local Qwen.");
    const saved=await fs.readFile(file("script.json"),"utf8").then(JSON.parse,()=>null);
    if(saved?.beats?.length!==count) execFileSync(process.env.AGENT_PYTHON,["background_agent.py","plan",run,String(count)],{stdio:"inherit",windowsHide:true});
    if(!localFrom){
      await button(page,"New project").click();
      await button(page,"Agent settings").click();
      const never=page.getByRole("radio",{name:/^Never\b/});
      await never.check();
      if(!await never.isChecked()) throw Error("Confirmation setting did not persist");
      const defaults=page.getByRole("button",{name:/^Video defaults/});
      await defaults.click();
      await page.getByRole("radio",{name:"9:16",exact:true}).check();
      await page.getByRole("radio",{name:"x1",exact:true}).check();
      await button(page,"Back").click();
      if(!/Omni 1\.2 Flash, 9:16, 1 output/.test(await defaults.innerText())) throw Error("Unexpected video defaults");
      await button(page,"Back").click();
    }
  }
  const directory=file("agent-output/video-output");
  await fs.mkdir(directory,{recursive:true});
  const state=checkpoint ?? {project:page.url(),clips:[]};
  for(let i=1;!localFrom && i<=count;i++){
    if(await fs.stat(file("STOP")).then(()=>true,()=>false)) throw Error("STOP requested");
    const media=page.getByRole("img",{name:"Generated video thumbnail",exact:true}).or(page.getByRole("group",{name:"Generated video",exact:true}));
    const tiles=media.locator('xpath=ancestor::*[@role="group"][1]');
    const existing=state.clips.find(clip=>clip.index===i);
    if(existing?.status==="downloaded"){
      execFileSync(process.env.AGENT_PYTHON,["background_agent.py","verify",path.join(directory,i+".mp4")],{windowsHide:true});
      continue;
    }
    let approvedRetry=false;
    if(existing && process.argv.includes("--retry-first") && i===1 && !existing.retryReserved){
      await button(page,"Agent settings").waitFor();
      approvedRetry=await page.getByText("Start creating or drop media",{exact:true}).isVisible() && await tiles.count()===0;
    }
    if(!existing || approvedRetry){
    if(await balance(page)<24){
      if(existing) throw Error("Pending Flow submission must be reconciled before local rendering");
      localFrom=i;
      break;
    }
    // Mark earlier tiles before submitting.
    if(await tiles.count()!==i-1) throw Error("Unexpected media in project");

    const prompt=await fs.readFile(file("prompts/"+i+".json"),"utf8");
    const editor=page.getByRole("textbox",{name:"What do you want to create?"});
    const payload=JSON.stringify(JSON.parse(prompt));
    await editor.fill(payload);
    const readback=await editor.evaluate(el=>el.value ?? el.innerText);
    if(readback.trim()!==payload) throw Error("Flow composer did not retain the complete JSON prompt");
    console.log("Entered and verified JSON prompt",i,"of",count);
    const priceText=await page.locator("body").innerText();
    const prices=[...priceText.matchAll(/(\d+)\s+(?:Google Flow )?credits per (?:generation|video|clip)/gi)];
    if(prices.length){
      if(prices.some(p=>Number(p[1])!==24)) throw Error("Displayed clip price differs from the run budget");
    }else{
      const help=await ctx.newPage();
      try{
        await help.goto("https://support.google.com/flow/answer/16526234?hl=en",{waitUntil:"domcontentloaded"});
        const heading=help.getByRole("heading",{name:"Omni Flash 1.2 credit costs",exact:true});
        const table=heading.locator("xpath=following::table[1]");
        const rows=await table.locator("tr").allInnerTexts();
        const first=rows.findIndex(row=>/Generate or edit videos up to 10s/i.test(row));
        if(first<0 || !/720p\s+3 credits per second/i.test(rows.slice(first,first+2).join(" ")))
          throw Error("Could not verify the official Omni Flash 1.2 rate for eight seconds at 720p");
      }finally{await help.close();}
    }
    const decision=spawnSync(process.env.AGENT_PYTHON,["buddy_events.py",run,String(i),String(count)],{stdio:"inherit",windowsHide:true});
    if(decision.status===2){await notify("Run stopped before submission.");throw Error("Generation declined or stopped");}
    if(decision.status!==0) throw Error("Desktop approval unavailable");
    if(await balance(page)<24) throw Error("Flow balance changed while waiting for approval. Prompt was not sent.");
    if(await fs.stat(file("STOP")).then(()=>true,()=>false)) throw Error("STOP requested");
    if(approvedRetry){
      existing.retryReserved=new Date().toISOString();
    }else state.clips.push({index:i,status:"submission reserved"});
    await record("flow-state.json",state);
    page.on("response",response=>{
      if(response.status()>=400 && response.request().method()==="POST")
        console.log("Flow request returned",response.status(),new URL(response.url()).hostname);
    });
    await notify("Generating clip "+i+" of "+count+" in Flow.");
    await button(page,"Start generation").click();
    state.clips.at(-1).status="submitted; awaiting Flow result";
    await record("flow-state.json",state);
    }
    let fresh=tiles;
    for(const prior of state.clips.filter(clip=>clip.index<i)){
      if(!prior.tileName) throw Error("Cannot distinguish earlier clip without its tile name");
      fresh=fresh.and(page.locator(":not([aria-label="+JSON.stringify(prior.tileName)+"])"));
    }
    if(existing) {
      await page.getByRole("button",{name:"Agent settings",exact:true}).waitFor();
      const current=await page.locator("body").ariaSnapshot();
      await fs.writeFile(file("flow-pending.txt"),current);
      console.log("Pending session inspected; awaiting the original clip");
    }
    const failure=page.getByText(/generation failed|failed to generate|couldn.t generate|generation was blocked|something went wrong|unusual activity|try again later/i).first();
    await Promise.race([
      fresh.waitFor({timeout:600000}),
      failure.waitFor({timeout:600000}).then(async()=>{throw Error("Flow reports: "+await failure.innerText());})
    ]);
    if(await tiles.count()!==i) throw Error("Ambiguous generated result");
    const parent=fresh;
    const tileName=await parent.getAttribute("aria-label");
    if(tileName) state.clips.at(-1).tileName=tileName;
    await notify("Downloading clip "+i+" of "+count+".");
    const asset=await downloadClip(page,fresh);
    const partial=path.join(directory,i+".partial.mp4");
    await asset.saveAs(partial);
    execFileSync(process.env.AGENT_PYTHON,["background_agent.py","verify",partial],{stdio:"inherit",windowsHide:true});
    await fs.rename(partial,path.join(directory,i+".mp4"));
    state.clips.at(-1).status="downloaded";
    await record("flow-state.json",state);
  }
  if(localFrom){
    await ctx.close();
    ctx=null;
    await notify("Rendering remaining clips locally with HyperFrames.");
    execFileSync(process.env.AGENT_PYTHON,["background_agent.py","local-clips",run,String(localFrom),String(count)],{stdio:"inherit",windowsHide:true});
  }
  await record("clip-sources.json",Array.from({length:count},(_,i)=>({file:(i+1)+".mp4",source:localFrom && i+1>=localFrom ? "HyperFrames" : "Google Flow"})));
  await notify("Joining clips and adding captions.");
  execFileSync(process.env.AGENT_PYTHON,["background_agent.py","assemble",run,String(count)],{stdio:"inherit",windowsHide:true});
  await notify("Finished. Your video is ready.");
} catch(error){
  await notify(error.message);
  console.error(error.message);
  const projectPage=ctx?.pages().find(p=>p.url().startsWith("https://flow.google.com/project/"));
  if(projectPage) await fs.writeFile(file("flow-error.txt"),await projectPage.locator("body").ariaSnapshot()).catch(()=>{});
  process.exitCode=1;
}
finally{if(ctx) await ctx.close();}


















