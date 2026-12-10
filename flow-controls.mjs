const button=(page,name)=>page.getByRole("button",{name,exact:true});
export async function balance(page){
  const account=button(page,"Account details");
  if(await account.isVisible()) await account.click();
  else await page.locator(".header-user-button").click();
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

export async function newProject(page){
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
  return page.url();
}
export async function verifyPrice(ctx,page){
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
}

