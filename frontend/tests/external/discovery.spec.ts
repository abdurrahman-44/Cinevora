import { expect, test } from "@playwright/test";

test("discovery reads the migrated verified local catalog through the real API", async ({ page }) => {
  await page.goto("/discover?q=Big%20Buck&content_type=film");
  await expect(page.getByRole("heading", { name: "Results for “Big Buck”" })).toBeVisible();
  await expect(page.getByRole("link", { name: "Watch film: Big Buck Bunny" })).toBeVisible();
  await expect(page.getByText("1 title")).toBeVisible();
});
