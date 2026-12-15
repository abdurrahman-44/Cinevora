import { expect, test } from "@playwright/test";

test("plays adaptive HLS and switches quality, audio and subtitles", async ({ page }) => {
  await page.goto("/playback-test/hls");
  const video = page.getByTestId("video-player");
  const quality = page.getByLabel("Stream quality");
  const audio = page.getByLabel("Audio track");
  const subtitles = page.getByLabel("Subtitle track");

  await expect(quality).toBeVisible();
  await expect(audio).toBeVisible();
  await expect(subtitles).toBeVisible();
  await expect(page.getByText("Playback ready", { exact: true })).toBeVisible();
  await quality.selectOption({ label: "90p" });
  await page.getByRole("button", { name: "Play", exact: true }).click();
  await expect.poll(() => video.evaluate((element) => (element as HTMLVideoElement).currentTime)).toBeGreaterThan(0.5);
  await expect.poll(() => video.evaluate((element) => (element as HTMLVideoElement).videoHeight)).toBe(90);

  const audioResponse = page.waitForResponse((response) => response.url().includes("audio_ta_") && response.ok());
  await audio.selectOption({ label: "Tamil" });
  await audioResponse;
  const subtitleResponse = page.waitForResponse((response) => response.url().endsWith("subtitles.vtt") && response.ok());
  await subtitles.selectOption({ label: "English" });
  await subtitleResponse;
  await expect.poll(() => video.evaluate((element) => {
    const tracks = (element as HTMLVideoElement).textTracks;
    return Array.from(tracks).some((track) => track.mode === "showing" && (track.cues?.length ?? 0) > 0);
  })).toBe(true);

  await quality.selectOption({ label: "180p" });
  await expect.poll(() => video.evaluate((element) => (element as HTMLVideoElement).videoHeight), { timeout: 20_000 }).toBe(180);
  await subtitles.selectOption({ label: "Off" });
  await quality.selectOption({ label: "Auto" });
  await page.getByRole("button", { name: "Pause", exact: true }).click();
  expect(await video.evaluate((element) => (element as HTMLVideoElement).error)).toBeNull();
});
