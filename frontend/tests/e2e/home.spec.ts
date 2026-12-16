import { expect, test } from "@playwright/test";

const film = {
  id: "test-film", title: "Big Buck Bunny", description: "An animated open film.",
  release_year: 2008, genres: ["Animation"], poster_url: "/artwork/big-buck-bunny-90s.webp",
  license_type: "CC BY 3.0", license_url: "https://creativecommons.org/licenses/by/3.0/",
  attribution: "Blender Foundation",
};
const corsHeaders = {
  "access-control-allow-origin": "http://127.0.0.1:3000",
  "access-control-allow-credentials": "true",
};

test("features verified catalog data and filters the collection", async ({ page }) => {
  await page.route("**/api/v1/movies**", (route) => route.fulfill({
    json: [film], headers: corsHeaders,
  }));
  await page.goto("/");
  await expect(page.getByRole("heading", { name: "Big Buck Bunny", level: 1 })).toBeVisible();
  await expect(page.getByRole("link", { name: "Watch film" }).first()).toHaveAttribute("href", "/watch/test-film");
  await expect(page.getByText(/Film still · Blender Foundation/)).toBeVisible();
  await page.getByRole("textbox", { name: "Search films" }).fill("missing title");
  await expect(page.getByText("No matching films")).toBeVisible();
  await page.getByRole("button", { name: "Clear search" }).click();
  await expect(page.getByRole("heading", { name: "Big Buck Bunny", level: 3 })).toBeVisible();
});

test("retries an unavailable catalog", async ({ page }) => {
  let attempts = 0;
  await page.route("**/api/v1/movies**", (route) => {
    attempts += 1;
    return route.fulfill({ status: attempts === 1 ? 503 : 200, json: attempts === 1 ? {} : [],
      headers: corsHeaders });
  });
  await page.goto("/");
  await expect(page.getByText("The collection is unavailable.")).toBeVisible();
  await page.getByRole("button", { name: "Try again" }).click();
  await expect(page.getByText("The opening credits are rolling.")).toBeVisible();
});

test("mobile navigation fits the viewport", async ({ page }) => {
  await page.setViewportSize({ width: 375, height: 812 });
  await page.route("**/api/v1/movies**", (route) => route.fulfill({
    json: [film], headers: corsHeaders,
  }));
  await page.goto("/");
  await page.getByRole("link", { name: "Discover" }).click();
  await expect(page).toHaveURL(/#catalog$/);
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true);
});

test("shows only API published episodes and opens their verified player", async ({ page }) => {
  const series = { id: "open-series", title: "Open Stories", description: "A reviewed series.",
    release_year: 2024, language_code: "en", genres: ["Drama"],
    seasons: [{ id: "open-season", number: 1, title: "First season", episode_count: 1 }] };
  await page.route("**/api/v1/series**", (route) => route.fulfill({ json: [series], headers: corsHeaders }));
  await page.route("**/api/v1/series/open-series**", (route) => route.fulfill({ json: series, headers: corsHeaders }));
  await page.route("**/api/v1/series/open-series/seasons/open-season/episodes**", (route) => route.fulfill({ json: [
    { id: "episode-row", season_id: "open-season", season_number: 1, number: 1, title: "Episode One",
      description: "Verified playback.", movie_id: "open-episode", duration_seconds: 72 },
  ], headers: corsHeaders }));
  await page.route("**/api/v1/movies/open-episode**", (route) => route.fulfill({ json: {
    ...film, id: "open-episode", title: "Episode One", description: "Verified playback.", kind: "episode",
    playback_url: "https://media.example.org/verified.mp4", source_provider: "test-reviewed",
    source_url: "https://media.example.org/source", rights_holder: "Open maker", cast: [], directors: [],
  }, headers: corsHeaders }));
  await page.goto("/");
  await page.getByRole("link", { name: /1 verified episodes/ }).click();
  await expect(page.getByRole("heading", { name: "Episode One" })).toBeVisible();
  await page.getByRole("link", { name: "Play Episode One" }).click();
  await expect(page.getByRole("heading", { name: "Episode One" })).toBeVisible();
  await expect(page.getByRole("link", { name: "CC BY 3.0" })).toBeVisible();
});
