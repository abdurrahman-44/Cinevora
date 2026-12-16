import { expect, test } from "@playwright/test";

const cors = { "access-control-allow-origin": "http://127.0.0.1:3000", "access-control-allow-credentials": "true" };

test("offers cancellation and opens the next verified episode for autoplay", async ({ page }) => {
  await page.route("**/api/v1/auth/**", (route) => route.fulfill({ status: 401, json: { detail: "Authentication required" }, headers: cors }));
  await page.route("**/api/v1/movies/episode-*", (route) => {
    const id = new URL(route.request().url()).pathname.split("/").at(-1)!;
    return route.fulfill({ headers: cors, json: {
      id, title: id === "episode-one" ? "Episode One" : "Episode Two", description: "Test episode",
      release_year: 2024, genres: ["Animation"], playback_url: "http://127.0.0.1:3000/api/test-media",
      source_url: "https://example.invalid/source", license_type: "Test", license_url: "https://example.invalid/license",
      rights_holder: "Test", attribution: "Test fixture", language_code: "en", content_rating: "all",
      duration_seconds: 20, cast: [], directors: [], kind: "episode",
    } });
  });
  await page.route("**/api/v1/episodes/by-movie/episode-*", (route) => {
    const first = route.request().url().includes("episode-one");
    return route.fulfill({ headers: cors, json: {
      series_id: "series", series_title: "Test series", season_number: 1, season_title: "Season One",
      number: first ? 1 : 2, previous_movie_id: first ? null : "episode-one", next_movie_id: first ? "episode-two" : null,
    } });
  });
  await page.goto("/watch/episode-one");
  await expect(page.getByText("Playback ready", { exact: true })).toBeVisible();
  await expect(page.getByLabel("Autoplay next episode")).toBeChecked();
  await page.getByTestId("video-player").dispatchEvent("ended");
  await expect(page.getByRole("button", { name: "Cancel autoplay" })).toBeVisible();
  await page.getByRole("button", { name: "Cancel autoplay" }).click();
  await expect(page.getByRole("button", { name: "Cancel autoplay" })).toHaveCount(0);
  await page.getByTestId("video-player").dispatchEvent("ended");
  await expect(page).toHaveURL(/\/watch\/episode-two\?autoplay=1/, { timeout: 20_000 });
  await expect(page.getByRole("heading", { name: "Episode Two" })).toBeVisible();
});
