import { chromium } from "playwright-core";
import { lookup } from "node:dns/promises";
import { BlockList, isIP } from "node:net";

const blocked = new BlockList();
for (const [network, prefix] of [["0.0.0.0",8],["10.0.0.0",8],["127.0.0.0",8],["169.254.0.0",16],["172.16.0.0",12],["192.168.0.0",16],["100.64.0.0",10],["224.0.0.0",4]]) blocked.addSubnet(network,prefix);
const blocked6=new BlockList();
for (const [network,prefix] of [["::",96],["::ffff:0:0",96],["fc00::",7],["fe80::",10],["ff00::",8]]) blocked6.addSubnet(network,prefix,"ipv6");
const allowed = new Map();
async function publicUrl(raw) {
  const u=new URL(raw);
  if(!["https:","http:"].includes(u.protocol)||u.username||u.password||u.port) return false;
  const host=u.hostname.replace(/^\[|\]$/g,"");
  if(!allowed.has(host)) allowed.set(host,lookup(host,{all:true}).then(ips=>ips.length>0 && ips.every(({address})=>!(isIP(address)===6?blocked6.check(address,"ipv6"):blocked.check(address,"ipv4")))).catch(()=>false));
  return allowed.get(host);
}
let input="";
for await (const chunk of process.stdin) input+=chunk;
const {query,deep}=JSON.parse(input);
const browser=await chromium.launch({channel:"chrome",headless:true,chromiumSandbox:true});
try {
  const ctx=await browser.newContext({acceptDownloads:false,serviceWorkers:"block"});
  await ctx.route("**/*",async route=>{
    const req=route.request();
    if(["image","media","font"].includes(req.resourceType()) || !(await publicUrl(req.url()).catch(()=>false))) return route.abort();
    return route.continue();
  });
  const page=await ctx.newPage();
  const sources=[];
  for(const term of deep?[query,query+" evidence analysis"]: [query]){
    await page.goto("https://www.google.com/search?hl=en&q="+encodeURIComponent(term),{waitUntil:"domcontentloaded",timeout:25000}).catch(()=>{});
    await page.locator("a h3").first().waitFor({timeout:7000}).catch(()=>{});
    let links=await page.locator("a:has(h3)").evaluateAll(nodes=>nodes.map(a=>({url:a.href,title:a.querySelector("h3").innerText})));
    let provider="Google";
    if(!links.length){
      provider="Wikipedia search and cited references";
      const api=new URL("https://en.wikipedia.org/w/api.php");
      api.search=new URLSearchParams({action:"query",list:"search",srsearch:term,srlimit:"3",format:"json"}).toString();
      const response=await page.goto(api.href,{waitUntil:"domcontentloaded",timeout:18000});
      const records=(await response.json()).query.search;
      links=records.map(record=>({title:record.title,url:"https://en.wikipedia.org/wiki/"+encodeURIComponent(record.title.replaceAll(" ","_"))}));
      if(links.length){
        await page.goto(links[0].url,{waitUntil:"domcontentloaded",timeout:18000});
        const citations=await page.locator("li[id^='cite_note'] a.external").evaluateAll(nodes=>nodes.slice(0,15).map(a=>({title:a.innerText,url:a.href})));
        links.splice(1,0,...citations);
      }
    }
    for(const link of links.slice(0,10)){
      const u=new URL(link.url);
      if(/(^|\.)google\.com$/.test(u.hostname)||sources.some(s=>new URL(s.url).hostname===u.hostname)||!await publicUrl(link.url)) continue;
      const article=await ctx.newPage();
      try{
        await article.goto(link.url,{waitUntil:"domcontentloaded",timeout:9000});
        const excerpt=(await article.locator("article p, main p, body p").allTextContents()).map(p=>p.trim()).filter(p=>p.length>70).join(" ").slice(0,3000);
        if(excerpt.length>150) sources.push({url:article.url(),title:link.title,excerpt,provider});
      }catch{}finally{await article.close();}
      if(sources.length>=(deep?5:3)) break;
    }
    if(sources.length>=5) break;
  }
  if(sources.length<(deep?2:1)) throw Error("Too few readable source pages for this search.");
  console.log(JSON.stringify(sources));
}finally{await browser.close();}


