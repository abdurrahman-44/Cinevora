import { expect, test } from "@playwright/test";

test("displays the authorized English sidecar on the real Sintel release", async ({ page, request }) => {
  test.skip(process.env.CINEVORA_TEST_SINTEL_CAPTIONS !== "1", "Requires reviewed local Sintel media and captions");
  const response = await request.get("http://127.0.0.1:8000/api/v1/movies");
  const films = await response.json() as { id: string; title: string }[];
  const film = films.find((entry) => entry.title === "Sintel");
  expect(film).toBeTruthy();
  await page.goto(`/watch/${film!.id}`, { waitUntil: "domcontentloaded" });
  await expect(page.getByText("Playback ready", { exact: true })).toBeVisible();
  await page.getByRole("combobox", { name: "Catalog subtitles" }).selectOption({ label: "English" });
  const video = page.getByTestId("video-player");
  const firstCue = () => video.evaluate((media: HTMLVideoElement) =>
    Array.from(media.textTracks).find((track) => track.mode === "showing")?.cues?.[0]?.startTime ?? -1);
  await expect.poll(firstCue).toBeGreaterThanOrEqual(0);
  const start = await firstCue();
  await video.evaluate((media: HTMLVideoElement, position) => { media.currentTime = position; }, start + 0.3);
  await expect.poll(() => video.evaluate((media: HTMLVideoElement) =>
    Array.from(media.textTracks).some((track) => track.mode === "showing" && !!track.activeCues?.length))).toBe(true);
  await page.getByRole("button", { name: "Play", exact: true }).click();
  await expect.poll(() => video.evaluate((media: HTMLVideoElement) => media.currentTime)).toBeGreaterThan(start + 0.6);
  await page.getByText("Subtitle settings and credit").click();
  await expect(page.getByText("© Blender Foundation | durian.blender.org", { exact: false }).first()).toBeVisible();
});
