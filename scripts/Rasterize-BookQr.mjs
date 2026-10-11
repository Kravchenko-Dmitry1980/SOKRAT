import { readFile, stat } from "node:fs/promises";
import { resolve } from "node:path";
import { chromium } from "@playwright/test";

const projectRoot = resolve(import.meta.dirname, "..");
process.env.PLAYWRIGHT_BROWSERS_PATH ??= resolve(projectRoot, ".cache/playwright");

const [sourceArg, targetArg, ...extraArgs] = process.argv.slice(2);
if (!sourceArg || !targetArg || extraArgs.length > 0) {
  process.stderr.write("Usage: node Rasterize-BookQr.mjs <source.svg> <target.png>\n");
  process.exit(2);
}

const sourcePath = resolve(sourceArg);
const targetPath = resolve(targetArg);
const sourceStat = await stat(sourcePath);
if (sourceStat.size < 32 || sourceStat.size > 512 * 1024) {
  throw new Error("SVG size is outside the supported QR artifact range.");
}

const svgBytes = await readFile(sourcePath);
const svgText = svgBytes.toString("utf8");
if (!/^\s*<\?xml[^>]*>\s*<svg\b|^\s*<svg\b/i.test(svgText)) {
  throw new Error("Input is not an SVG document.");
}
if (/<\s*(script|foreignObject)\b|(?:href|src)\s*=\s*["']\s*(?:https?:|file:|javascript:)/i.test(svgText)) {
  throw new Error("SVG contains an unsupported active or external reference.");
}

const browser = await chromium.launch({ headless: true });
try {
  const context = await browser.newContext({ serviceWorkers: "block" });
  const page = await context.newPage();
  await page.route("**/*", (route) => route.abort());
  const source = `data:image/svg+xml;base64,${svgBytes.toString("base64")}`;
  await page.setContent(
    `<!doctype html><html><body style="margin:0"><img id="qr" src="${source}" style="display:block" /></body></html>`,
    { waitUntil: "load" },
  );
  const image = page.locator("#qr");
  await image.evaluate((element) => element.decode());
  const box = await image.boundingBox();
  if (!box || box.width < 100 || box.height < 100 || box.width > 4096 || box.height > 4096) {
    throw new Error("SVG raster dimensions are outside the supported range.");
  }
  await page.screenshot({
    path: targetPath,
    clip: { x: box.x, y: box.y, width: box.width, height: box.height },
    animations: "disabled",
  });
  await context.close();
} finally {
  await browser.close();
}
