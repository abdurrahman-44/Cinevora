import { chromium } from "@playwright/test";
import { mkdir, readFile } from "node:fs/promises";
import { fileURLToPath } from "node:url";

const directory = new URL("../public/pwa/", import.meta.url);
const mark = await readFile(new URL("../public/cinevora-mark.svg", import.meta.url), "utf8");
const encoded = Buffer.from(mark, "utf8").toString("base64");
await mkdir(directory, { recursive: true });
const browser = await chromium.launch({ channel: process.platform === "win32" ? "msedge" : undefined });
try {
  const page = await browser.newPage({ deviceScaleFactor: 1 });
  for (const { size, name, markSize } of [
    { size: 180, name: "apple-touch-icon.png", markSize: 72 },
    { size: 192, name: "icon-192.png", markSize: 76 },
    { size: 512, name: "icon-512.png", markSize: 76 },
    { size: 512, name: "maskable-512.png", markSize: 61 },
  ]) {
    await page.setViewportSize({ width: size, height: size });
    await page.setContent(`<!doctype html><style>
      html, body { margin: 0; width: 100%; height: 100%; }
      body { display: grid; place-items: center; background: radial-gradient(circle at 60% 24%, #30304d, #08090f 77%); }
      img { width: ${markSize}%; height: auto; display: block; }
    </style><img alt="" src="data:image/svg+xml;base64,${encoded}">`);
    await page.screenshot({ path: fileURLToPath(new URL(name, directory)) });
  }
} finally {
  await browser.close();
}
