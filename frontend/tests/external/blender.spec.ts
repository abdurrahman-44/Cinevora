import { expect, test } from "@playwright/test";
import { mkdir, writeFile } from "node:fs/promises";
import { dirname } from "node:path";

test("reviews an authorized source in the Cinevora player", async ({ page }, testInfo) => {
  test.skip(process.env.CINEVORA_TEST_PUBLIC_CATALOG === "1", "Public catalog check runs separately");
  const mediaRequests: string[] = [];
  page.on("response", (response) => {
    if (response.url().includes("video.blender.org/object-storage/")) {
      mediaRequests.push(`${response.status()} ${response.headers()["content-range"] ?? "no range"}`);
    }
  });
  page.on("requestfailed", (request) => {
    if (request.url().includes("video.blender.org/object-storage/")) mediaRequests.push(request.failure()?.errorText ?? "failed");
  });
  await page.goto("/playback-test/review", { waitUntil: "domcontentloaded" });
  const video = page.getByTestId("video-player");
  await expect(page.getByText("Playback ready", { exact: true })).toBeVisible();
  const metadata = await video.evaluate((element) => {
    const media = element as HTMLVideoElement;
    return { duration: media.duration, width: media.videoWidth, height: media.videoHeight, error: media.error?.code ?? null };
  });
  expect(metadata.duration).toBeGreaterThan(3);
  expect(metadata.width).toBeGreaterThan(0);
  expect(metadata.height).toBeGreaterThan(0);
  expect(metadata.error).toBeNull();

  await page.getByRole("button", { name: "Play", exact: true }).click();
  await expect.poll(() => video.evaluate((element) => (element as HTMLVideoElement).currentTime)).toBeGreaterThan(2);
  const frames = await video.evaluate((element) => (element as HTMLVideoElement).getVideoPlaybackQuality?.().totalVideoFrames ?? 0);
  expect(frames).toBeGreaterThan(0);

  const seek = page.getByRole("slider", { name: "Seek" });
  const bounds = await seek.boundingBox();
  expect(bounds).not.toBeNull();
  await seek.click({ position: { x: (bounds?.width ?? 0) * 0.55, y: (bounds?.height ?? 0) / 2 } });
  await expect.poll(() => video.evaluate((element) => (element as HTMLVideoElement).currentTime))
    .toBeGreaterThan(metadata.duration * 0.4);
  const target = await video.evaluate((element) => (element as HTMLVideoElement).currentTime);
  expect(target).toBeGreaterThan(metadata.duration * 0.4);
  try {
    await expect.poll(() => video.evaluate((element) => (element as HTMLVideoElement).currentTime), { timeout: 45_000 })
      .toBeGreaterThan(target + 0.5);
  } catch (error) {
    const state = await video.evaluate((element) => {
      const media = element as HTMLVideoElement;
      return { readyState: media.readyState, networkState: media.networkState, paused: media.paused,
        error: media.error?.code ?? null, buffered: Array.from({ length: media.buffered.length }, (_, i) =>
          [media.buffered.start(i), media.buffered.end(i)]) };
    });
    console.error("Playback after seek:", JSON.stringify({ state, mediaRequests }));
    throw error;
  }
  await page.getByRole("button", { name: "Pause", exact: true }).click();
  await expect.poll(() => video.evaluate((element) => (element as HTMLVideoElement).paused)).toBe(true);
  await page.getByRole("button", { name: "Play", exact: true }).click();
  await expect.poll(() => video.evaluate((element) => (element as HTMLVideoElement).paused)).toBe(false);
  expect(await video.evaluate((element) => (element as HTMLVideoElement).error)).toBeNull();

  if (process.env.CINEVORA_REVIEW_LOCAL_ASSET) {
    const creditsTime = Math.max(metadata.duration * 0.75, metadata.duration - 14);
    await video.evaluate((element, time) => { (element as HTMLVideoElement).currentTime = time; }, creditsTime);
    await expect.poll(() => video.evaluate((element) => (element as HTMLVideoElement).currentTime), { timeout: 45_000 })
      .toBeGreaterThan(creditsTime + 1);
    const screenshotPath = testInfo.outputPath("credits.png");
    await mkdir(dirname(screenshotPath), { recursive: true });
    await video.screenshot({ path: screenshotPath });
  }
  await mkdir(dirname(testInfo.outputPath("playback-evidence.json")), { recursive: true });
  const source = await video.evaluate((element) => (element as HTMLVideoElement).currentSrc);
  const report = {
    playback_url: source, checked_at: new Date().toISOString(), playback_started: true,
    time_advanced: true, played_seconds: 2, seek_attempted: true, seek_succeeded: true,
    paused_resumed: true, decoded_frames: frames, duration_seconds: metadata.duration,
    width: metadata.width, height: metadata.height, browser: "chromium",
  };
  await writeFile(testInfo.outputPath("playback-evidence.json"), JSON.stringify(report, null, 2), "utf8");
});
