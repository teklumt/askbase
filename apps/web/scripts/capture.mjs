// Takes the README pictures from a running, seeded stack: `make screenshots`.
import { execFileSync } from "node:child_process";
import { mkdtempSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { chromium } from "@playwright/test";

const base = process.env.WEB_URL ?? "http://localhost:3000";
const out = new URL("../../../docs/", import.meta.url).pathname;
const frames = mkdtempSync(join(tmpdir(), "askbase-"));

const browser = await chromium.launch({ executablePath: process.env.CHROMIUM_PATH });
const page = await browser.newPage({ viewport: { width: 1360, height: 850 }, colorScheme: "light" });

await page.goto(`${base}/login`);
let frame = 0;
let recording = true;
const record = (async () => {
  while (recording) {
    // A picture can fail while a page changes. Its number is used again, because ffmpeg
    // stops at the first gap.
    const image = await page.screenshot().catch(() => null);
    if (image) writeFileSync(join(frames, `${String(frame++).padStart(4, "0")}.png`), image);
    await page.waitForTimeout(110).catch(() => undefined);
  }
})();

async function ask(question) {
  await page.getByLabel("Your question").pressSequentially(question, { delay: 35 });
  await page.waitForTimeout(400);
  await page.keyboard.press("Enter");
  await page.getByText("How this was answered").last().waitFor({ timeout: 120_000 });
  await page.waitForTimeout(1800);
}

await page.waitForTimeout(1800);
await page.screenshot({ path: join(out, "home.png") });
await page.getByRole("button", { name: /I live in Hawaii/ }).click();
await page.waitForTimeout(1800);
await page.getByRole("button", { name: "Open the demo" }).click();
await page.waitForURL("**/chat");
await page.waitForTimeout(800);
await ask("Who pays for return shipping if I live in Hawaii?");
await page.screenshot({ path: join(out, "chat.png") });
await page.getByText("How this was answered").click();
await page.waitForTimeout(1500);
await page.getByTestId("trace").evaluate((trace) => trace.scrollIntoView({ block: "center" }));
await page.waitForTimeout(1200);
await page.screenshot({ path: join(out, "trace.png") });
await page.getByRole("link", { name: "Read the whole document" }).click();
await page.locator("mark").waitFor();
await page.waitForTimeout(1800);
recording = false;
await record;

await page.setViewportSize({ width: 1360, height: 960 });
await page.goto(`${base}/usage`);
await page.getByText("Token budget this month").waitFor();
await page.waitForTimeout(500);
await page.screenshot({ path: join(out, "usage.png") });
await browser.close();

execFileSync("ffmpeg", [
  ...["-y", "-loglevel", "error", "-framerate", "6", "-i", join(frames, "%04d.png")],
  "-vf",
  "scale=960:-1:flags=lanczos,split[a][b];[a]palettegen=max_colors=200[p];[b][p]paletteuse=dither=none",
  join(out, "demo.gif"),
]);
