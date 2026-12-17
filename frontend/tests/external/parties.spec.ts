import { expect, test, type BrowserContext, type Page } from "@playwright/test";
import { randomUUID } from "node:crypto";

const api = "http://127.0.0.1:8000/api/v1";
const origin = "http://127.0.0.1:3001";
const headers = { Origin: origin };

async function viewer(context: BrowserContext, name: string) {
  const response = await context.request.post(`${api}/auth/register`, { headers, data: {
    email: `party-${randomUUID()}@example.com`, password: "Misty Orbit Lantern 481!", display_name: name,
  } });
  expect(response.status()).toBe(201);
  const user = await response.json() as { id: string };
  const profiles = await (await context.request.get(`${api}/profiles`)).json() as { id: string }[];
  await context.addInitScript(({ accountId, profileId }) => {
    window.localStorage.setItem("cinevora:profile-selection", JSON.stringify({ state: { accountId, profileId }, version: 0 }));
  }, { accountId: user.id, profileId: profiles[0].id });
  return profiles[0].id;
}

const time = (page: Page) => page.getByTestId("party-video").evaluate((video: HTMLVideoElement) => video.currentTime);

test("synchronizes real playback and chat across independent browsers", async ({ browser }) => {
  test.skip(process.env.CINEVORA_TEST_PARTIES !== "1", "Requires the verified local catalog");
  const host = await browser.newContext({ baseURL: origin });
  const attendee = await browser.newContext({ baseURL: origin });
  try {
    for (const context of [host, attendee]) context.setDefaultTimeout(30_000);
    await viewer(host, "Party host");
    await viewer(attendee, "Party guest");
    const titles = await (await host.request.get(`${api}/movies`)).json() as { id: string; title: string }[];
    const film = titles.find((item) => item.title === "Big Buck Bunny");
    expect(film).toBeTruthy();
    const first = await host.newPage();
    await first.goto(`/watch/${film!.id}`, { waitUntil: "domcontentloaded" });
    await first.getByRole("button", { name: "Start watch party" }).click();
    await expect(first).toHaveURL(/\/party\/[\w-]{16}$/);
    const second = await attendee.newPage();
    await second.goto(first.url(), { waitUntil: "domcontentloaded" });
    await second.getByRole("button", { name: "Join room", exact: true }).click();
    await expect(first.getByRole("button", { name: "Mute Party guest" })).toBeVisible();
    await first.getByRole("button", { name: "Enable synchronized playback" }).click();
    await second.getByRole("button", { name: "Enable synchronized playback" }).click();
    await first.getByRole("button", { name: "Play together", exact: true }).click();
    await expect.poll(() => time(first)).toBeGreaterThan(2);
    await expect.poll(() => time(second)).toBeGreaterThan(2);
    await expect.poll(async () => Math.abs((await time(first)) - (await time(second)))).toBeLessThan(2);
    await first.getByRole("button", { name: "Pause together" }).click();
    await expect.poll(() => second.getByTestId("party-video").evaluate((video: HTMLVideoElement) => video.paused)).toBe(true);
    await first.getByLabel("Seek to seconds").fill("26");
    await first.getByRole("button", { name: "Seek together" }).click();
    await expect.poll(() => time(second)).toBeCloseTo(26, 1);
    await second.getByRole("textbox", { name: "Message", exact: true }).fill("Synchronized from another browser.");
    await second.getByRole("button", { name: "Send", exact: true }).click();
    await expect(first.getByText("Synchronized from another browser.", { exact: false })).toBeVisible();
    await second.reload({ waitUntil: "domcontentloaded" });
    await second.getByRole("button", { name: "Enable synchronized playback" }).click();
    await expect.poll(() => time(second)).toBeCloseTo(26, 1);
    await first.getByRole("button", { name: "Mute Party guest" }).click();
    await expect(second.getByRole("textbox", { name: "Message", exact: true })).toBeDisabled();
    await first.getByRole("button", { name: "End room", exact: true }).click();
    await expect(second.getByText("Watch party not found or expired")).toBeVisible();
  } finally {
    await Promise.allSettled([host.close(), attendee.close()]);
  }
});
