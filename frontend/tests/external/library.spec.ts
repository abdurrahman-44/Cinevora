import { expect, test } from "@playwright/test";
import { randomUUID } from "node:crypto";

test("syncs a saved title and resume point between independent browser sessions", async ({ page, browser }) => {
  test.skip(process.env.CINEVORA_TEST_LIBRARY !== "1", "Requires an isolated copy of the verified catalog");
  const email = `library-${randomUUID()}@example.com`;
  const password = "Mountain lanterns travel 527!";
  const api = "http://127.0.0.1:8000/api/v1";

  await page.goto("/account");
  await page.getByRole("button", { name: "Create account" }).click();
  await page.getByLabel("Viewer name").fill("Library viewer");
  await page.getByLabel("Email").fill(email);
  await page.getByLabel(/^Password/).fill(password);
  await page.getByRole("button", { name: "Create account" }).last().click();
  await expect(page.getByRole("button", { name: "Selected" })).toBeVisible();
  const profiles = await (await page.request.get(`${api}/profiles`)).json() as { id: string }[];
  const movies = await (await page.request.get(`${api}/movies`)).json() as { id: string; title: string }[];
  const movie = movies.find((item) => item.title === "Big Buck Bunny");
  expect(movie).toBeTruthy();
  const movieId = movie!.id;
  const profileId = profiles[0].id;

  await page.goto(`/watch/${movieId}`, { waitUntil: "domcontentloaded" });
  await page.getByRole("button", { name: "Add to My List" }).click();
  await expect(page.getByRole("button", { name: "Remove from My List" })).toBeVisible();
  await page.getByRole("button", { name: "Rate 5 out of 5" }).click();
  await expect(page.getByRole("button", { name: "Rate 5 out of 5" })).toHaveAttribute("aria-pressed", "true");
  await expect(page.getByText("Playback ready", { exact: true })).toBeVisible();
  await page.getByRole("button", { name: "Play", exact: true }).click();
  await expect.poll(() => page.getByTestId("video-player").evaluate((video) => (video as HTMLVideoElement).currentTime)).toBeGreaterThan(2.5);
  await page.getByRole("button", { name: "Pause", exact: true }).click();
  await expect.poll(async () => {
    const response = await page.request.get(`${api}/profiles/${profileId}/progress/${movieId}`);
    const progress = await response.json() as { current_time: number } | null;
    return progress?.current_time ?? 0;
  }).toBeGreaterThan(2);

  const other = await browser.newContext({ baseURL: "http://127.0.0.1:3001" });
  try {
    const second = await other.newPage();
    await second.goto("/account");
    await second.getByLabel("Email").fill(email);
    await second.getByLabel("Password", { exact: true }).fill(password);
    await second.getByRole("button", { name: "Sign in" }).last().click();
    await expect(second.getByRole("button", { name: "Selected" })).toBeVisible();
    await second.goto("/my-list");
    await expect(second.getByRole("heading", { name: "Big Buck Bunny" })).toBeVisible();
    await second.goto("/history");
    await expect(second.getByRole("heading", { name: "Big Buck Bunny" })).toBeVisible();
    await second.getByRole("link", { name: "Resume", exact: true }).click();
    await expect(second.getByRole("button", { name: "Rate 5 out of 5" })).toHaveAttribute("aria-pressed", "true");
    await expect(second.getByRole("button", { name: "Resume", exact: true })).toBeVisible();
    await second.getByRole("button", { name: "Resume", exact: true }).click();
    await expect.poll(() => second.getByTestId("video-player").evaluate((video) => (video as HTMLVideoElement).currentTime)).toBeGreaterThan(2);
    await second.getByRole("button", { name: "Mark as watched" }).click();
    await expect(second.getByRole("button", { name: "Marked as watched" })).toBeVisible();
    await second.goto("/history");
    await expect(second.getByRole("heading", { name: "Nothing to resume yet." })).toBeVisible();
    await second.getByRole("button", { name: "All activity" }).click();
    await expect(second.getByText("Completed", { exact: true })).toBeVisible();
  } finally {
    await other.close();
  }
});
