import { chromium, expect, test } from "@playwright/test";

test("loads the installable manifest and a mobile offline shell without caching playback", async ({ page, context, request }, info) => {
  test.skip(process.env.CINEVORA_TEST_PRODUCTION_FRONTEND !== "1", "The app registers its service worker in production");
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/", { waitUntil: "domcontentloaded" });
  await expect(page.locator('link[rel="manifest"]')).toHaveAttribute("href", "/manifest.webmanifest");
  const manifest = await (await request.get("/manifest.webmanifest")).json() as {
    display: string; icons: { src: string; sizes: string; purpose?: string }[];
  };
  expect(manifest.display).toBe("standalone");
  expect(manifest.icons.some((entry) => entry.purpose === "maskable" && entry.sizes === "512x512")).toBe(true);
  for (const icon of manifest.icons) {
    const response = await request.get(icon.src);
    expect(response.status()).toBe(200);
    const bytes = await response.body();
    expect(`${bytes.readUInt32BE(16)}x${bytes.readUInt32BE(20)}`).toBe(icon.sizes);
  }
  const nav = page.getByRole("navigation", { name: "Mobile navigation" });
  await expect(nav).toBeVisible();
  await expect(nav.getByRole("link", { name: "Home" })).toHaveAttribute("aria-current", "page");
  await expect.poll(() => page.evaluate(() => navigator.serviceWorker.controller?.state ?? "uncontrolled")).toBe("activated");
  const installContext = await chromium.launchPersistentContext(info.outputPath("install-profile"), {
    channel: process.platform === "win32" ? "msedge" : undefined, headless: true,
  });
  try {
    const installPage = installContext.pages()[0];
    await installPage.goto(page.url(), { waitUntil: "domcontentloaded" });
    await expect.poll(() => installPage.evaluate(() => navigator.serviceWorker.controller?.state)).toBe("activated");
    const protocol = await installContext.newCDPSession(installPage);
    const installability = await protocol.send("Page.getInstallabilityErrors");
    expect(installability.installabilityErrors).toEqual([]);
  } finally {
    await installContext.close();
  }
  await nav.getByRole("link", { name: "Search" }).click();
  await expect(page).toHaveURL(/\/discover$/);
  await expect(nav.getByRole("link", { name: "Search" })).toHaveAttribute("aria-current", "page");
  const cached = await page.evaluate(async () => {
    const known = (await caches.keys()).filter((key) => key.startsWith("cinevora-offline-"));
    return (await Promise.all(known.map(async (key) => (await (await caches.open(key)).keys())
      .map((item) => new URL(item.url).pathname)))).flat();
  });
  expect(cached).toContain("/offline.html");
  expect(cached.every((path) => path === "/offline.html" || path.endsWith(".svg") || path.endsWith(".png"))).toBe(true);

  await context.setOffline(true);
  try {
    await page.goto("/watch/offline-check", { waitUntil: "domcontentloaded" });
    await expect(page.getByRole("heading", { name: "You’re offline." })).toBeVisible();
    const offlineMedia = await page.evaluate(async () => {
      try { await fetch("/api/v1/media/unavailable"); return true; } catch { return false; }
    });
    expect(offlineMedia).toBe(false);
  } finally {
    await context.setOffline(false);
  }
  await page.getByRole("link", { name: "Try again" }).click();
  await expect(nav).toBeVisible();
});
