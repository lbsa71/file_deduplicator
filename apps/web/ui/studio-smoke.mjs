// Only the temporary query_fixture.py --studio --port 18096 is supported.
import { chromium, expect } from "@playwright/test";
const browser = await chromium.launch();
const context = await browser.newContext({
  ignoreHTTPSErrors: true,
  viewport: { width: 1390, height: 875 },
});
const page = await context.newPage();
const errors = [];
page.on("pageerror", (err) => errors.push(err.message));
page.on("dialog", (dialog) => dialog.accept());
const b = (name) => page.getByRole("button", { name });
const input = (id) => page.locator("#studio-" + id);
async function run() {
  await page.goto("https://127.0.0.1:18096/studio");
  await page.getByLabel("Linux username").fill("fixture");
  await page.getByLabel("Password", { exact: true }).fill("fixture-local-only");
  await b("Sign in").click();
  await expect(b(/To review 30/)).toBeVisible();
  await expect(page.locator(".studio-stage img")).toBeVisible({
    timeout: 15000,
  });
  await expect(page.locator(".studio-strip img").first()).toBeVisible({
    timeout: 15000,
  });
  await page.screenshot({ path: "/tmp/photoflow-studio-desktop.png" });
  await page.setViewportSize({ width: 390, height: 844 });
  await page.screenshot({
    path: "/tmp/photoflow-studio-mobile.png",
    fullPage: true,
  });
  expect(
    await page.evaluate(() => document.documentElement.scrollWidth),
  ).toBeLessThanOrEqual(390);
  await page.setViewportSize({ width: 1390, height: 875 });
  await b(/Original filename/).click();
  await expect(input("date")).toHaveValue("2020-06-13T14:23:00");
  await page.keyboard.press("p");
  await expect(input("people")).toBeFocused();
  await input("people").fill("Jim, Jo");
  await input("people").press("Enter");
  await expect(b(/Reviewed 1/)).toBeVisible();
  await b(/Date clues 2/).click();
  await b("Check 2 suggested dates").click();
  await page.locator(".studio-date-list input").last().uncheck();
  await b("Save 1 suggested dates").click();
  await expect(b(/Date clues 1/)).toBeVisible();
  await b("Check 1 suggested dates").click();
  await b("Save 1 suggested dates").click();
  await expect(b(/Date clues 0/)).toBeVisible();
  await b(/To review/).click();
  await b("Next page").click();
  await expect(page.getByText("Page 2 of 2")).toBeVisible();
  await page.locator(".studio-strip input").nth(0).check();
  await page.locator(".studio-strip input").nth(1).check();
  await input("date").fill("2009");
  await b(/Save 2 items/).click();
  await expect(b(/Reviewed 5/)).toBeVisible();
  await b(/Possible junk/).click();
  await b(/Archive 1 small graphic/).click();
  await expect(b(/Archive 1$/)).toBeVisible();
  await b(/Archive 1$/).click();
  await b(/Restore to library/).click();
  await expect(b(/Archive 0$/)).toBeVisible();
  await b(/To review/).click();
  await b(/Analyze with OpenAI/).click();
  await page.getByLabel(/Auto-archive/).check();
  await b(/Analyze 1 preview/).click();
  await expect(b(/Archive 1$/)).toBeVisible({ timeout: 18000 });
  await page.reload();
  await expect(b(/Reviewed 5/)).toBeVisible();
  await expect(b(/To review 24/)).toBeVisible();
  await b(/Reviewed 5/).click();
  await b(/Show IMG_20200613/).click();
  await expect(page.getByText(/Already tagged · Jim, Jo/)).toBeVisible();
  await b(/Show IMG_20200614/).click();
  await expect(input("date")).toHaveAttribute(
    "placeholder",
    "2020-06-14T09:00:00",
  );
  await b(/Show IMG_20200615/).click();
  await expect(input("date")).toHaveAttribute(
    "placeholder",
    "2020-06-15T18:00:00",
  );
  expect(errors).toEqual([]);
  console.log("Studio browser flow passed");
}
try {
  await run();
} catch (e) {
  console.error(errors, await page.locator("body").innerText());
  throw e;
} finally {
  await browser.close();
}
