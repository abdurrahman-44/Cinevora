import { expect, test } from "@playwright/test";

const corsHeaders = {
  "access-control-allow-origin": "http://127.0.0.1:3000",
  "access-control-allow-credentials": "true",
};

const sintel = {
  id: "sintel-open", kind: "film", title: "Sintel", description: "A reviewed animated fantasy short.",
  release_year: 2010, genres: ["Animation", "Fantasy"], language_code: "en", duration_seconds: 888,
  content_rating: "all", poster_url: null, license_type: "CC BY 3.0",
  license_url: "https://creativecommons.org/licenses/by/3.0/", rights_holder: "Blender Foundation",
  attribution: "Sintel credits", cast: [], directors: ["Blender Foundation"],
};

test("searches verified titles with suggestions and server-backed filters", async ({ page }) => {
  const searchUrls: URL[] = [];
  await page.route("**/api/v1/search?**", (route) => {
    const url = new URL(route.request().url());
    searchUrls.push(url);
    const isSintel = (url.searchParams.get("q") ?? "").toLowerCase().includes("sintel");
    const items = isSintel ? [sintel] : [sintel];
    return route.fulfill({ json: {
      items, total: items.length, offset: Number(url.searchParams.get("offset") ?? 0),
      limit: Number(url.searchParams.get("limit") ?? 24),
    }, headers: corsHeaders });
  });
  await page.route("**/api/v1/search/suggestions**", (route) => route.fulfill({
    json: [{ id: "sintel-open", kind: "film", title: "Sintel" }], headers: corsHeaders,
  }));
  await page.route("**/api/v1/search/options**", (route) => route.fulfill({ json: {
    genres: ["Animation", "Fantasy"], languages: [{ code: "en", name: "English" }],
    year_min: 2010, year_max: 2010, runtime_max_minutes: 15,
  }, headers: corsHeaders }));
  await page.route("**/api/v1/search/popular**", (route) => route.fulfill({ json: [], headers: corsHeaders }));

  await page.goto("/discover");
  const search = page.getByRole("textbox", { name: "Search titles, cast, directors, and keywords" });
  await search.fill("Sin");
  await page.getByRole("option", { name: "Sintel film" }).click();
  await expect(page.getByRole("heading", { name: "Results for “Sintel”" })).toBeVisible();
  await expect(page.getByRole("link", { name: "Watch film: Sintel" })).toBeVisible();

  await page.getByLabel("Content type").selectOption("film");
  await page.getByLabel("Genre").selectOption("Animation");
  await page.getByLabel("Language").selectOption("en");
  await page.getByLabel("From year").fill("2008");
  await page.getByLabel("To year").fill("2012");
  await page.getByLabel("Minimum runtime in minutes").fill("10");
  await page.getByRole("button", { name: "Apply filters" }).click();
  await expect.poll(() => searchUrls.at(-1)?.searchParams.get("genre")).toBe("Animation");
  const applied = searchUrls.at(-1)!;
  expect(applied.searchParams.get("content_type")).toBe("film");
  expect(applied.searchParams.get("language_code")).toBe("en");
  expect(applied.searchParams.get("year_from")).toBe("2008");
  expect(applied.searchParams.get("year_to")).toBe("2012");
  expect(applied.searchParams.get("min_runtime")).toBe("10");
  await expect(page.getByText("1 title")).toBeVisible();
});
