import { expect, test } from "@playwright/test";

const cors = { "access-control-allow-origin": "http://127.0.0.1:3000", "access-control-allow-credentials": "true" };

test("selects an authorized caption track, changes timing, and turns captions off", async ({ page }) => {
  const mediaResponse = await page.request.get("/api/test-media", { headers: { Range: "bytes=0-0" } });
  expect(mediaResponse.status()).toBe(206);
  await page.route("**/api/v1/auth/**", (route) => route.fulfill({ status: 401, headers: cors, json: { detail: "Authentication required" } }));
  await page.route("**/api/v1/movies/caption-film", (route) => route.fulfill({ headers: cors, json: {
    id: "caption-film", title: "Caption fixture", kind: "film", genres: ["Animation"], cast: [], directors: [],
    description: "Synthetic test pattern", release_year: 2026, duration_seconds: 20,
    playback_url: "http://127.0.0.1:3000/api/test-media", source_url: "https://example.com/test-media",
    rights_holder: "Cinevora fixture", license_type: "CC BY 4.0", license_url: "https://creativecommons.org/licenses/by/4.0/",
    attribution: "Synthetic video fixture",
  } }));
  await page.route("**/api/v1/movies/caption-film/subtitles", (route) => route.fulfill({ headers: cors, json: [{
    id: "caption-track", language_code: "ta", label: "Tamil", attribution: "Subtitle test author",
    license_type: "CC BY 4.0", license_url: "https://creativecommons.org/licenses/by/4.0/",
  }] }));
  await page.route("**/api/v1/movies/caption-film/subtitles/caption-track.vtt", (route) => route.fulfill({
    headers: cors, contentType: "text/vtt", body: "WEBVTT\n\n00:00:00.100 --> 00:00:19.000\nவணக்கம்\n",
  }));
  await page.goto("/watch/caption-film", { waitUntil: "domcontentloaded" });
  await expect(page.getByText("Playback ready", { exact: true })).toBeVisible();
  await page.getByRole("combobox", { name: "Catalog subtitles" }).selectOption("caption-track");
  const video = page.getByTestId("video-player");
  const showing = () => video.evaluate((media: HTMLVideoElement) =>
    Array.from(media.textTracks).find((track) => track.mode === "showing")?.cues?.[0]?.startTime ?? null);
  await expect.poll(showing).toBeCloseTo(0.1);
  await page.getByRole("button", { name: "Play", exact: true }).click();
  await expect.poll(() => video.evaluate((media: HTMLVideoElement) =>
    Array.from(media.textTracks).some((track) => track.mode === "showing" && !!track.activeCues?.length))).toBe(true);
  await page.getByText("Subtitle settings and credit", { exact: true }).click();
  await expect(page.getByText("Subtitle test author", { exact: false })).toBeVisible();
  await page.getByRole("spinbutton", { name: "Subtitle delay (seconds)" }).fill("1");
  await expect.poll(showing).toBeCloseTo(1.1);
  await page.getByRole("combobox", { name: "Subtitle color" }).selectOption("yellow");
  await expect(video).toHaveCSS("--caption-color", "#fff273");
  await page.getByRole("combobox", { name: "Catalog subtitles" }).selectOption("");
  await expect.poll(showing).toBeNull();
});
