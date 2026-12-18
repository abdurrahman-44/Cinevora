import { expect, test } from "@playwright/test";

test("decodes and plays the local fixture with working seek and speed controls", async ({ page }) => {
  const range = await page.request.get("/api/test-media", { headers: { Range: "bytes=0-0" } });
  expect(range.status()).toBe(206);
  expect(range.headers()["content-type"]).toBe("video/mp4");
  expect(range.headers()["content-range"]).toMatch(/^bytes 0-0\/\d+$/);
  expect((await range.body()).length).toBe(1);

  await page.goto("/playback-test");
  const player = page.getByTestId("video-player");
  const seek = page.getByRole("slider", { name: "Seek" });

  await expect(page.getByText("Playback ready", { exact: true })).toBeVisible();
  await expect.poll(() => player.evaluate((element) => (element as HTMLVideoElement).readyState)).toBeGreaterThanOrEqual(2);
  const metadata = await player.evaluate((element) => {
    const video = element as HTMLVideoElement;
    return {
    duration: video.duration,
    width: video.videoWidth,
    height: video.videoHeight,
    error: video.error?.code ?? null,
    };
  });
  expect(metadata).toEqual({ duration: 20, width: 320, height: 180, error: null });

  await page.getByRole("button", { name: "Play", exact: true }).click();
  await expect.poll(() => player.evaluate((element) => (element as HTMLVideoElement).currentTime)).toBeGreaterThan(0.5);
  const decodedFrame = await player.evaluate((element) => {
    const video = element as HTMLVideoElement;
    const canvas = document.createElement("canvas");
    canvas.width = video.videoWidth;
    canvas.height = video.videoHeight;
    const context = canvas.getContext("2d");
    if (!context) return false;
    context.drawImage(video, 0, 0);
    const pixels = context.getImageData(0, 0, canvas.width, canvas.height).data;
    return pixels.some((channel) => channel !== 0);
  });
  expect(decodedFrame).toBe(true);

  await page.getByRole("button", { name: "Pause", exact: true }).click();
  await expect.poll(() => player.evaluate((element) => (element as HTMLVideoElement).paused)).toBe(true);

  await seek.press("End");
  await expect.poll(() => player.evaluate((element) => (element as HTMLVideoElement).currentTime)).toBeGreaterThan(19);
  await seek.press("Home");
  await expect.poll(() => player.evaluate((element) => (element as HTMLVideoElement).currentTime)).toBeLessThan(0.5);

  await page.getByRole("button", { name: "Forward 10 seconds" }).click();
  await expect.poll(() => player.evaluate((element) => (element as HTMLVideoElement).currentTime)).toBeGreaterThan(9.5);
  await page.getByRole("button", { name: "Rewind 10 seconds" }).click();
  await expect.poll(() => player.evaluate((element) => (element as HTMLVideoElement).currentTime)).toBeLessThan(0.5);

  await page.getByLabel("Playback speed").selectOption("1.5");
  await expect.poll(() => player.evaluate((element) => (element as HTMLVideoElement).playbackRate)).toBe(1.5);
});

test("saves and restores the local resume point after reload", async ({ page }) => {
  await page.goto("/playback-test");
  const player = page.getByTestId("video-player");
  await expect(page.getByText("Playback ready", { exact: true })).toBeVisible();

  await page.getByRole("button", { name: "Play", exact: true }).click();
  await expect.poll(() => player.evaluate((element) => (element as HTMLVideoElement).currentTime)).toBeGreaterThan(2);
  await page.getByRole("button", { name: "Pause", exact: true }).click();
  const savedProgress = () => page.evaluate(() => {
    const value = window.localStorage.getItem("cinevora:playback:local-playback-smoke-test");
    return value ? JSON.parse(value) as { currentTime: number; completed: boolean } : null;
  });
  // Chromium dispatches the pause event after the click has returned.
  await expect.poll(async () => (await savedProgress())?.currentTime ?? 0).toBeGreaterThan(2);
  const saved = await savedProgress();
  expect(saved?.completed).toBe(false);

  await page.reload();
  await expect(page.getByText("Playback ready", { exact: true })).toBeVisible();
  const resume = page.getByRole("button", { name: "Resume", exact: true });
  await expect(resume).toBeVisible();
  await resume.click();
  await expect.poll(() => player.evaluate(
    (element, targetTime: number) => Math.abs((element as HTMLVideoElement).currentTime - targetTime),
    saved?.currentTime ?? 0,
  )).toBeLessThan(0.5);
});
