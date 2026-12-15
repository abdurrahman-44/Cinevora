import { expect, test } from "@playwright/test";

test("plays a published licensed film from the public catalog", async ({ page, request }) => {
  test.skip(process.env.CINEVORA_TEST_PUBLIC_CATALOG !== "1", "Requires the locally published catalog");
  const response = await request.get("http://127.0.0.1:8000/api/v1/movies");
  expect(response.ok()).toBe(true);
  const movies = await response.json() as Array<{ id: string; title: string; playback_url: string }>;
  const movie = movies.find((item) => item.title === "Big Buck Bunny");
  expect(movie).toBeDefined();
  if (!movie) throw new Error("Published film not found");
  const range = await request.get(`http://127.0.0.1:8000${movie.playback_url}`, { headers: { Range: "bytes=0-0" } });
  expect(range.status()).toBe(206);
  expect((await range.body()).length).toBe(1);

  await page.goto("/");
  await page.getByRole("link", { name: /Watch film/ }).first().waitFor();
  await page.goto(`/watch/${movie.id}`);
  await expect(page.getByRole("heading", { name: movie.title })).toBeVisible();
  await expect(page.getByRole("link", { name: "CC BY 3.0" })).toBeVisible();
  const video = page.getByTestId("video-player");
  await expect(page.getByText("Playback ready", { exact: true })).toBeVisible();
  await page.getByRole("button", { name: "Play", exact: true }).click();
  await expect.poll(() => video.evaluate((element) => (element as HTMLVideoElement).currentTime)).toBeGreaterThan(2);
  const target = await video.evaluate((element) => {
    const media = element as HTMLVideoElement;
    const time = media.duration * 0.7;
    media.currentTime = time;
    return time;
  });
  await expect.poll(() => video.evaluate((element) => (element as HTMLVideoElement).currentTime)).toBeGreaterThan(target + 1);
  await page.getByRole("button", { name: "Pause", exact: true }).click();
  await page.getByRole("button", { name: "Play", exact: true }).click();
  await expect.poll(() => video.evaluate((element) => (element as HTMLVideoElement).paused)).toBe(false);
  expect(await video.evaluate((element) => (element as HTMLVideoElement).error)).toBeNull();
});
