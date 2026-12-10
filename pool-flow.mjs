import {chromium} from "playwright-core";
import fs from "node:fs/promises";
import path from "node:path";
import {createHash} from "node:crypto";
import {execFileSync,spawnSync} from "node:child_process";
import {balance,newProject,verifyPrice} from "./flow-controls.mjs";
import {downloadClip} from "./flow-download.mjs";

const run=path.resolve(process.argv[2]);
const file=name=>path.join(run,name);
const read=async name=>JSON.parse(await fs.readFile(file(name),"utf8"));
const exists=async name=>fs.access(file(name)).then(()=>true,()=>false);
const py=(...args)=>execFileSync(process.env.AGENT_PYTHON,["background_agent.py",...args],{stdio:"inherit",windowsHide:true});
let ctx,browser,page,state;
async function save(){
  await fs.writeFile(file("pipeline_state.tmp"),JSON.stringify(state,null,2));
  await fs.rename(file("pipeline_state.tmp"),file("pipeline_state.json"));
}
async function log(event,details={}){
  const row={time:new Date().toISOString(),event,...details};
  console.log(JSON.stringify(row));
  await fs.appendFile(file("pipeline.jsonl"),JSON.stringify(row)+"\n");
  await fs.appendFile(file("activity.jsonl"),JSON.stringify({time:row.time,message:event+" "+JSON.stringify(details)})+"\n");
}
async function close(){
  try{await ctx?.close();}finally{await browser?.close();ctx=browser=page=null;}
}
async function connect(account,accountState){
  const options={channel:"chrome",headless:true,chromiumSandbox:true};
  if(account.profileDir){
    ctx=await chromium.launchPersistentContext(path.resolve(account.profileDir),{...options,acceptDownloads:true});
  }else{
    browser=await chromium.launch(options);
    ctx=await browser.newContext({storageState:path.resolve(account.storageState),acceptDownloads:true});
  }
  page=ctx.pages()[0]??await ctx.newPage();
  await page.goto(accountState.project??"https://flow.google.com",{waitUntil:"domcontentloaded"});
  const ready=page.getByRole("button",{name:accountState.project?"Agent settings":"New project",exact:true});
  if(!accountState.project){
    const enter=page.getByRole("button",{name:"Create with Google Flow",exact:true}).first();
    await enter.or(ready).first().waitFor();
    if(await enter.isVisible()) await enter.click();
  }
  try{await ready.waitFor({timeout:25000});}catch{throw Error("Sign in manually to Flow for "+account.id+" and resume this job.");}
  if(account.identityProfile){
    const metadata=JSON.parse(await fs.readFile(path.join(process.env.LOCALAPPDATA,"Google/Chrome/User Data/Local State"),"utf8"));
    const email=metadata.profile.info_cache[account.identityProfile]?.user_name;
    if(!email) throw Error("Missing Chrome identity for "+account.id);
    const badge=page.getByRole("button",{name:/^Google Account:/}).first();
    if(await badge.isVisible()){
      const label=await badge.getAttribute("aria-label");
      if(!label?.toLowerCase().includes("("+email.toLowerCase()+")")) throw Error("Unexpected signed-in identity for "+account.id);
      return;
    }
    await page.getByRole("button",{name:"Account details",exact:true}).click();
    try{
      await page.getByText(email,{exact:true}).first().waitFor({timeout:5000});
    }catch{throw Error("Flow account identity could not be verified for "+account.id);}
    await page.keyboard.press("Escape");
  }
}
async function credits(account,ledger,cost){
  let available,source;
  try{available=await balance(page);source="browser";}
  catch(error){
    if(!Number.isFinite(ledger.balance)||!await page.getByRole("button",{name:"Account details",exact:true}).isVisible()) throw error;
    available=ledger.balance;source="tracked_after_reservations";
  }
  if(!Number.isFinite(available)||available<0) throw Error("Unreadable credit balance");
  ledger.balance=available;
  await save();
  await log("credit_check",{account:account.id,available,required:cost,source});
  return available;
}
const rejected=/insufficient (?:Google Flow |AI )?credits|not enough (?:Google Flow |AI )?credits|out of (?:Google Flow |AI )?credits/i;
function allCards(){
  const media=page.getByRole("img",{name:"Generated video thumbnail",exact:true}).or(page.getByRole("group",{name:"Generated video",exact:true}));
  return media.locator('xpath=ancestor::*[@role="group"][1]');
}
async function processClip(account,ledger,i,prompt){
  const cost=prompt.estimated_credit_cost;
  let clip=state.clips[i];
  const filename="clip_"+String(i).padStart(3,"0")+"_"+account.id+".mp4";
  const target=file("clips/"+filename);
  if(clip && clip.account!==account.id) throw Error("Pending submission belongs to "+clip.account);
  if(!clip){
    if(await credits(account,ledger,cost)<cost) return false;
    if(!ledger.project){
      ledger.project=await newProject(page);
      if(!/^https:\/\/flow\.google\.com\/project\/[\w-]+\/?$/.test(ledger.project)) throw Error("Project creation could not be verified");
      await save();
    }
    const prior=Object.values(state.clips).filter(c=>c.account===account.id);
    if(prior.length){
      await page.reload({waitUntil:"domcontentloaded"});
      await allCards().first().waitFor({timeout:30000});
    }
    const before=await allCards().evaluateAll(nodes=>nodes.map(n=>n.getAttribute("aria-label")));
    if(before.length!==prior.length || before.some(n=>!n) || new Set(before).size!==before.length) throw Error("Project contains ambiguous or unexpected media");
    const editor=page.getByRole("textbox",{name:"What do you want to create?"});
    const payload=JSON.stringify(prompt);
    await editor.fill(payload);
    if((await editor.evaluate(el=>el.value??el.innerText)).trim()!==payload) throw Error("Incomplete JSON in composer");
    await verifyPrice(ctx,page);
    const decision=spawnSync(process.env.AGENT_PYTHON,["buddy_events.py",run,String(i),String(state.count)],{stdio:"inherit",windowsHide:true});
    if(decision.status!==0) throw Error("Generation declined or approval unavailable");
    if(await credits(account,ledger,cost)<cost) return false;
    if(await exists("STOP")) throw Error("STOP requested");
    clip=state.clips[i]={index:i,account:account.id,status:"reserved",before,filename};
    ledger.balance-=cost;
    await save();
    await log("submission_reserved",{index:i,account:account.id,cost});
    await page.getByRole("button",{name:"Start generation",exact:true}).click();
  }
  // A reserved submission can be downloaded after restart, never silently clicked again.
  if(!await exists("clips/"+filename)){
    let fresh=allCards();
    for(const name of clip.before) fresh=fresh.and(page.locator(":not([aria-label="+JSON.stringify(name)+"])"));
    const warning=page.getByRole("alert").or(page.getByRole("dialog")).filter({hasText:rejected}).first();
    const outcome=await Promise.race([fresh.waitFor({timeout:600000}).then(()=>"tile"),warning.waitFor({timeout:600000}).then(()=>"quota")]);
    if(outcome==="quota"){
      if(await fresh.count()) throw Error("Quota warning and new media both present. Reconcile the pending submission.");
      await log("quota_rejected",{index:i,account:account.id});
      delete state.clips[i];ledger.balance=0;await save();
      return false;
    }
    if(await fresh.count()!==1) throw Error("Ambiguous result");
    const asset=await downloadClip(page,fresh);
    const partial=target+".partial.mp4";
    await asset.saveAs(partial);
    py("ingest",partial,target);
    await fs.unlink(partial);
  }
  py("verify-normalized",target);
  clip.status="downloaded";
  state.resume_from_clip_index=i+1;
  await save();
  await log("clip_downloaded",{index:i,account:account.id,file:filename});
  return true;
}
async function main(){
  const {accounts}=JSON.parse(await fs.readFile("accounts.json","utf8"));
  if(!Array.isArray(accounts)||!accounts.length||accounts.some(a=>!a||!/^acc[\w-]+$/.test(a.id)||Boolean(a.profileDir)===Boolean(a.storageState))||
     new Set(accounts.map(a=>a.id)).size!==accounts.length ||
     new Set(accounts.map(a=>path.resolve(a.profileDir??a.storageState).toLowerCase())).size!==accounts.length) throw Error("Invalid or duplicate account configuration");
  if(!await exists("script.json")) py("plan",run,"4");
  py("validate-plan",run);
  const story=await read("script.json");
  const hash=createHash("sha256").update(JSON.stringify(story.clips)).digest("hex");
  const ids=accounts.map(a=>a.id);
  state=await exists("pipeline_state.json")?await read("pipeline_state.json"):
    {version:1,count:story.clips.length,plan_hash:hash,account_ids:ids,active_account_index:0,accounts:{},clips:{},resume_from_clip_index:1,status:"running"};
  if(hash!==state.plan_hash || state.account_ids.some((id,k)=>ids[k]!==id)) throw Error("Storyboard or configured account order changed");
  state.account_ids=ids;
  if(state.status==="exhausted") state.active_account_index=0;
  state.status="running";
  await fs.mkdir(file("clips"),{recursive:true});await save();
  while(state.resume_from_clip_index<=state.count){
    const idx=state.active_account_index;
    const account=accounts[idx];
    const i=state.resume_from_clip_index;
    if(!account){
      state.status="exhausted";await save();
      await log("accounts_exhausted",{resume_from_clip_index:i,command:'py start --resume "'+run+'"'});
      return;
    }
    if(await exists("STOP")) throw Error("STOP requested");
    const ledger=state.accounts[account.id]??={};
    if(!ctx) await connect(account,ledger);
    if(!await processClip(account,ledger,i,story.clips[i-1])){
      state.active_account_index++;await save();
      await log("account_switch",{from:account.id,to:accounts[idx+1]?.id??null,resume_from_clip_index:i});
      await close();
    }
  }
  await close();
  py("merge-job",run);
  state.status="complete";await save();
  await log("final_render",{path:file("final_reel.mp4"),count:state.count});
}
try{await main();}catch(error){await log("pipeline_error",{message:error.message});process.exitCode=1;}finally{await close();}
