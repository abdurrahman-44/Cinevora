import { expect, test } from "@playwright/test";

const film = {
  id: "test-film", title: "Big Buck Bunny", description: "An animated open film.",
  release_year: 2008, genres: ["Animation"], poster_url: "/artwork/big-buck-bunny-90s.webp",
  license_type: "CC BY 3.0", license_url: "https://creativecommons.org/licenses/by/3.0/",
  attribution: "Blender Foundation",
};

test("features verified catalog data and filters the collection", async ({ page }) => {
  await page.route("**/api/v1/movies", (route) => route.fulfill({
    json: [film], headers: { "access-control-allow-origin": "*" },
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
  await page.route("**/api/v1/movies", (route) => {
    attempts += 1;
    return route.fulfill({ status: attempts === 1 ? 503 : 200, json: attempts === 1 ? {} : [],
      headers: { "access-control-allow-origin": "*" } });
  });
  await page.goto("/");
  await expect(page.getByText("The collection is unavailable.")).toBeVisible();
  await page.getByRole("button", { name: "Try again" }).click();
  await expect(page.getByText("The opening credits are rolling.")).toBeVisible();
});

test("mobile navigation fits the viewport", async ({ page }) => {
  await page.setViewportSize({ width: 375, height: 812 });
  await page.route("**/api/v1/movies", (route) => route.fulfill({
    json: [film], headers: { "access-control-allow-origin": "*" },
  }));
  await page.goto("/");
  await page.getByRole("link", { name: "Discover" }).click();
  await expect(page).toHaveURL(/#catalog$/);
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true);
});
