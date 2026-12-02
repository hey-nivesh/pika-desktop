export async function downloadClip(page,fresh){
    const card=fresh;
    await page.locator("flow-pending-tile:visible").waitFor({state:"hidden",timeout:600000});
    await card.scrollIntoViewIfNeeded();
    await card.hover();
    await card.getByRole("button",{name:/^More(?: options)?$/}).click();
    const download=page.waitForEvent("download",{timeout:120000});
    const menu=page.getByRole("menuitem",{name:/^Download$/}).or(page.getByRole("button",{name:"Download",exact:true}));
    const [asset]=await Promise.all([download,(async()=>{
      const submenu=await menu.getAttribute("aria-haspopup");
      await menu.click();
      const original=page.getByRole("menuitem",{name:/^720p Original size$/i});
      if(submenu==="menu" || submenu==="true" || await original.isVisible()) await original.click();
    })()]);
    return asset;
}





