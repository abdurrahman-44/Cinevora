import { expect, test } from "@playwright/test";

const cors = {
  "access-control-allow-origin": "http://127.0.0.1:3000", "access-control-allow-credentials": "true",
  "access-control-allow-methods": "GET,POST,PUT,DELETE,OPTIONS", "access-control-allow-headers": "content-type",
};
const title = {
  id: "verified-film", title: "Verified Animation", description: "An animated short", release_year: 2024,
  genres: ["Animation"], language_code: "ta", duration_seconds: 900, poster_url: null,
  license_type: "CC BY", license_url: "https://creativecommons.org/licenses/by/4.0/", attribution: "Test attribution",
  reasons: ["Matches requested genre"],
};

test("refines a conversational search with prior requests", async ({ page }) => {
  const requests: { query: string; context: string[] }[] = [];
  await page.route("**/api/v1/auth/**", (route) => route.fulfill({ status: 401, json: { detail: "Authentication required" }, headers: cors }));
  await page.route("**/api/v1/discovery/finder", (route) => {
    if (route.request().method() === "OPTIONS") return route.fulfill({ status: 204, headers: cors });
    requests.push(route.request().postDataJSON() as { query: string; context: string[] });
    return route.fulfill({ headers: cors, json: {
      items: [title], mode: "rules", message: "These verified titles match your request.",
      intent: { genres: ["Animation"], language_code: "ta", max_runtime_minutes: 30,
        family_friendly: false, keywords: [], exclude_watched: false },
    } });
  });
  await page.goto("/finder");
  await page.getByLabel("Describe a movie").fill("Find an animated movie in Tamil");
  await page.getByRole("button", { name: "Find movies" }).click();
  await expect(page.getByRole("heading", { name: "Verified Animation" })).toBeVisible();
  await page.getByLabel("Describe a movie").fill("Under 30 minutes");
  await page.getByRole("button", { name: "Find movies" }).click();
  await expect(page.getByRole("heading", { name: "Verified Animation" })).toHaveCount(2);
  expect(requests[1].context).toEqual(["Find an animated movie in Tamil"]);
  await page.getByRole("button", { name: "Start over" }).click();
  await expect(page.getByRole("heading", { name: "Verified Animation" })).toHaveCount(0);
});

test("surprise picker submits selected filters and shows the verified result", async ({ page }) => {
  let selection: Record<string, unknown> | undefined;
  await page.route("**/api/v1/auth/**", (route) => route.fulfill({ status: 401, json: { detail: "Authentication required" }, headers: cors }));
  await page.route("**/api/v1/movies", (route) => route.fulfill({ json: [], headers: cors }));
  await page.route("**/api/v1/discovery/rails", (route) => route.fulfill({ json: { rails: [] }, headers: cors }));
  await page.route("**/api/v1/search/options", (route) => route.fulfill({ json: {
    genres: ["Animation"], languages: [{ code: "ta", name: "Tamil" }],
  }, headers: cors }));
  await page.route("**/api/v1/discovery/surprise", (route) => {
    if (route.request().method() === "OPTIONS") return route.fulfill({ status: 204, headers: cors });
    selection = route.request().postDataJSON() as Record<string, unknown>;
    return route.fulfill({ json: { item: title }, headers: cors });
  });
  await page.goto("/");
  await page.getByRole("button", { name: "Surprise me" }).click();
  await page.getByLabel("Genre").selectOption("Animation");
  await page.getByLabel("Language").selectOption("ta");
  await page.getByLabel("Maximum minutes").fill("30");
  await page.getByRole("button", { name: "Pick a title" }).click();
  await expect(page.getByRole("heading", { name: "Verified Animation" })).toBeVisible();
  expect(selection).toMatchObject({ genre: "Animation", language_code: "ta", max_runtime_minutes: 30 });
});
