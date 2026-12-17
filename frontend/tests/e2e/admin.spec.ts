import { expect, test } from "@playwright/test";

const headers = { "access-control-allow-origin": "http://127.0.0.1:3000",
  "access-control-allow-credentials": "true", "access-control-allow-methods": "GET,PUT,OPTIONS",
  "access-control-allow-headers": "content-type" };

test("administration edits platform settings through the protected API", async ({ page }) => {
  let settings = { brand_name: "Cinevora", maintenance: false, featured_movie_ids: [] as string[] };
  await page.route("**/api/v1/auth/me", (route) => route.fulfill({ headers, json: {
    id: "operator", email: "operator@example.com", role: "administrator", permissions: ["platform:manage"],
  } }));
  await page.route("**/api/v1/admin/dashboard", (route) => route.fulfill({ headers, json: {
    users: 2, published_films: 1, published_series: 0, verified_sources: 1, failed_sources: 0,
    viewing_records: 0, recorded_position_seconds: 0, popular_genres: [],
  } }));
  await page.route("**/api/v1/admin/settings", async (route) => {
    if (route.request().method() === "OPTIONS") return route.fulfill({ status: 204, headers });
    if (route.request().method() === "PUT") settings = route.request().postDataJSON() as typeof settings;
    return route.fulfill({ headers, json: settings });
  });
  await page.goto("/admin");
  await expect(page.getByRole("heading", { name: "Administration" })).toBeVisible();
  await page.getByRole("button", { name: "settings" }).click();
  await page.getByLabel("Brand name").fill("Cinevora Studio");
  await page.getByLabel("Maintenance mode").check();
  await page.getByRole("button", { name: "Save settings" }).click();
  await expect(page.getByText("Changes saved.")).toBeVisible();
  expect(settings).toMatchObject({ brand_name: "Cinevora Studio", maintenance: true });
});
