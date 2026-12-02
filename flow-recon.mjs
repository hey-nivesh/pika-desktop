import { chromium } from "playwright-core";
import { mkdir, writeFile } from "node:fs/promises";
import path from "node:path";
import { randomUUID } from "node:crypto";

const evidence = path.resolve("recon", randomUUID());
await mkdir(evidence, { recursive: true });
const profile = path.join(process.env.LOCALAPPDATA, "LocalVideoAgent", "FlowProfile");
const context = await chromium.launchPersistentContext(profile, {
  channel: "chrome", headless: false, viewport: {width: 1440, height: 900}
});
const page = context.pages()[0] || await context.newPage();
async function capture(label) {
  const url = new URL(page.url());
  console.log(label, url.origin + url.pathname);
  await page.screenshot({path: path.join(evidence, label + ".png"), fullPage: true});
  await writeFile(path.join(evidence, label + ".txt"), await page.locator("body").ariaSnapshot());
}
try {
  await page.goto("https://flow.google.com", {waitUntil: "domcontentloaded", timeout: 60000});
  await page.locator("body").waitFor();
  await capture("landing");
  const enter = page.getByRole("button", {name: "Create with Google Flow", exact: true}).first();
  if (await enter.isVisible()) await enter.click();
  console.log("Evidence:", evidence);
  console.log("Chrome will remain open for manual sign-in. Close it to end reconnaissance.");
  await new Promise(resolve => context.once("close", resolve));
} catch (error) {
  console.error(error.message);
  if (!page.isClosed()) await capture("navigation-error").catch(() => {});
  process.exitCode = 1;
  await context.close();
}

