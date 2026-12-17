import { expect, test } from "@playwright/test";
import { mkdir, writeFile } from "node:fs/promises";
import { dirname } from "node:path";

const assets = (process.env.CINEVORA_REVIEW_ASSETS ?? "").split(",").filter((asset) => /^[0-9a-f]{64}$/.test(asset));

test.skip(assets.length === 0, "Requires a list of authorized local assets");

for (const asset of assets) {
  test(`verifies local catalog asset ${asset}`, async ({ page, browser }, info) => {
    await page.goto(`/playback-test/review?asset=${asset}`, { waitUntil: "domcontentloaded" });
    const video = page.getByTestId("video-player");
    const clock = () => video.evaluate((media: HTMLVideoElement) => media.currentTime);
    await expect(page.getByText("Playback ready", { exact: true })).toBeVisible();
    await page.getByRole("button", { name: "Play", exact: true }).click();
    await expect.poll(clock).toBeGreaterThan(2);
    const metadata = await video.evaluate((media: HTMLVideoElement) => ({
      duration: media.duration, width: media.videoWidth, height: media.videoHeight, played: media.currentTime,
      frames: media.getVideoPlaybackQuality().totalVideoFrames, src: media.currentSrc,
    }));
    expect(metadata.src).toBe(`http://127.0.0.1:8000/api/v1/media/${asset}`);
    expect(metadata.duration).toBeGreaterThan(10);
    expect(metadata.frames).toBeGreaterThan(0);
    for (const fraction of [0.55, 0.92]) {
      const target = metadata.duration * fraction;
      await video.evaluate((media: HTMLVideoElement, time) => { media.currentTime = time; }, target);
      await expect.poll(clock).toBeGreaterThan(target + 0.8);
    }
    await page.getByRole("button", { name: "Pause", exact: true }).click();
    await expect.poll(() => video.evaluate((media: HTMLVideoElement) => media.paused)).toBe(true);
    const report = info.outputPath("playback-evidence.json");
    await mkdir(dirname(report), { recursive: true });
    // Sample several points in the ending credits for the rights reviewer.
    for (const secondsFromEnd of [45, 25, 9, 3]) {
      const target = metadata.duration - secondsFromEnd;
      if (target < metadata.duration * 0.6) continue;
      await video.evaluate((media: HTMLVideoElement, time) => { media.currentTime = time; }, target);
      await expect.poll(() => video.evaluate((media: HTMLVideoElement) => !media.seeking && media.readyState >= 2)).toBe(true);
      await video.screenshot({ path: info.outputPath(`credits-${secondsFromEnd}.png`) });
    }
    await page.getByRole("button", { name: "Play", exact: true }).click();
    await expect.poll(() => video.evaluate((media: HTMLVideoElement) => media.paused)).toBe(false);
    expect(await video.evaluate((media: HTMLVideoElement) => media.error)).toBeNull();
    await writeFile(report, JSON.stringify({
      playback_url: metadata.src, checked_at: new Date().toISOString(), playback_started: true,
      time_advanced: true, played_seconds: metadata.played, seek_attempted: true, seek_succeeded: true,
      paused_resumed: true, decoded_frames: metadata.frames, duration_seconds: metadata.duration,
      width: metadata.width, height: metadata.height, browser: browser.browserType().name(),
    }));
  });
}
