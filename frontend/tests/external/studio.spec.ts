import { expect, test } from "@playwright/test";
import { execFile } from "node:child_process";
import { mkdir, readFile, writeFile } from "node:fs/promises";
import { dirname, resolve } from "node:path";
import { promisify } from "node:util";

const run = promisify(execFile);
const origin = "http://127.0.0.1:3001";
const api = "http://127.0.0.1:8000/api/v1";
const headers = { Origin: origin };
const operatorEmail = "studio-operator@example.com";
const incoming = "Synthetic studio test film";

test("uploads, reviews, independently plays, publishes, and withdraws a creator film", async ({ browser }, info) => {
  const manifest = process.env.CINEVORA_TEST_STUDIO_MANIFEST;
  test.skip(!manifest, "Requires a disposable studio environment and FFprobe");
  const env = { ...process.env, ...JSON.parse(await readFile(manifest!, "utf8")) };
  const creator = await browser.newContext({ baseURL: origin });
  const operator = await browser.newContext({ baseURL: origin });
  const guest = await browser.newContext({ baseURL: origin });
  for (const context of [creator, operator, guest]) context.setDefaultTimeout(30_000);
  try {
    const registration = await creator.request.post(`${api}/auth/register`, { headers, data: {
      email: "studio-creator@example.com", display_name: "Creator test", password: "Orbit Lantern 329! Circus",
    } });
    expect(registration.status()).toBe(201);
    const creatorPage = await creator.newPage();
    await creatorPage.goto("/studio", { waitUntil: "domcontentloaded" });
    await creatorPage.getByLabel("Creator name").fill("Fixture Studio");
    await creatorPage.getByLabel("Biography").fill("Studio for synthetic playback fixtures.");
    await creatorPage.getByRole("button", { name: "Apply as a creator" }).click();
    await expect(creatorPage.getByText("pending", { exact: true })).toBeVisible();

    const login = await operator.request.post(`${api}/auth/login`, { headers, data: {
      email: operatorEmail, password: process.env.CINEVORA_TEST_STUDIO_PASSWORD,
    } });
    expect(login.ok()).toBe(true);
    const adminPage = await operator.newPage();
    await adminPage.goto("/admin/creators", { waitUntil: "domcontentloaded" });
    await adminPage.getByLabel("Review decision").selectOption("approve");
    await adminPage.getByLabel("Review notes").fill("Confirmed fixture creator application.");
    await adminPage.getByRole("button", { name: "Save decision" }).click();
    await expect(adminPage.getByText("approved", { exact: true })).toBeVisible();

    await creatorPage.reload({ waitUntil: "domcontentloaded" });
    await creatorPage.getByText("Start a film submission").click();
    await creatorPage.getByLabel("Film title").fill(incoming);
    await creatorPage.getByLabel("Description").fill("A generated test pattern with a synthetic audio track.");
    await creatorPage.getByLabel("Official source URL").fill("https://example.com/synthetic-film");
    await creatorPage.locator('select[name="license_type"]').selectOption("CC BY 4.0");
    await creatorPage.getByLabel("License or agreement URL").fill("https://creativecommons.org/licenses/by/4.0/");
    await creatorPage.getByLabel("Rights holder").fill("Cinevora fixture author");
    await creatorPage.getByRole("textbox", { name: "Attribution", exact: true }).fill("Synthetic fixture, Cinevora");
    await creatorPage.getByLabel("Rights evidence URL").fill("https://example.com/synthetic-rights");
    await creatorPage.getByLabel("Rights declaration").fill("Synthetic footage and audio created for this test.");
    await creatorPage.getByRole("checkbox").check();
    await creatorPage.getByRole("button", { name: "Create draft" }).click();
    await creatorPage.getByLabel("MP4 video").setInputFiles(resolve("tests/fixtures/playback-smoke.mp4"));
    await creatorPage.getByRole("button", { name: "Upload video" }).click();
    await creatorPage.getByRole("button", { name: "Submit for review" }).click();
    await expect(creatorPage.getByText(/submitted · pending review/)).toBeVisible();

    const rows = await (await creator.request.get(`${api}/creators/submissions`)).json() as { id: string }[];
    const movieId = rows[0].id;
    const movieUrl = `${api}/movies/${movieId}`;
    expect((await guest.request.get(movieUrl)).status()).toBe(404);
    await adminPage.getByRole("button", { name: "submissions", exact: true }).click();
    await adminPage.getByLabel("Review decision").selectOption("approve");
    await adminPage.getByLabel("Review notes").fill("The generated fixture is authorized for this isolated integration.");
    await adminPage.getByRole("button", { name: "Save decision" }).click();
    await expect(adminPage.getByText(/Processing: queued/)).toBeVisible();
    await run("uv", ["run", "--project", "backend", "python", "-m", "app.media.worker", "--once"], { cwd: resolve(".."), env });
    const previewUrl = `${api}/admin/creators/submissions/${movieId}/preview`;
    expect((await guest.request.get(previewUrl)).status()).toBe(401);
    await adminPage.reload({ waitUntil: "domcontentloaded" });
    await adminPage.getByRole("button", { name: "submissions", exact: true }).click();
    await adminPage.getByText("Preview processed video").click();
    const video = adminPage.locator("video");
    await video.evaluate((media: HTMLVideoElement) => { media.muted = true; return media.play(); });
    await expect.poll(() => video.evaluate((media: HTMLVideoElement) => media.currentTime)).toBeGreaterThan(1);
    const initial = await video.evaluate((media: HTMLVideoElement) => ({
      played: media.currentTime, frames: media.getVideoPlaybackQuality().totalVideoFrames,
      duration: media.duration, width: media.videoWidth, height: media.videoHeight, src: media.currentSrc,
    }));
    expect(initial.frames).toBeGreaterThan(0);
    await video.evaluate((media: HTMLVideoElement) => { media.currentTime = media.duration * 0.6; });
    await expect.poll(() => video.evaluate((media: HTMLVideoElement) => media.currentTime)).toBeGreaterThan(initial.duration * 0.6 + 1);
    await video.evaluate((media: HTMLVideoElement) => media.pause());
    await expect.poll(() => video.evaluate((media: HTMLVideoElement) => media.paused)).toBe(true);
    await video.evaluate((media: HTMLVideoElement) => media.play());
    await expect.poll(() => video.evaluate((media: HTMLVideoElement) => media.paused)).toBe(false);
    const publication = { headers, data: { action: "publish", notes: "Independently verified playback and seeking." } };
    const reviewUrl = `${api}/admin/creators/submissions/${movieId}`;
    expect((await operator.request.post(reviewUrl, publication)).status()).toBe(409);
    const report = info.outputPath("creator-playback.json");
    await mkdir(dirname(report), { recursive: true });
    await writeFile(report, JSON.stringify({
      playback_url: initial.src, checked_at: new Date().toISOString(), playback_started: true,
      time_advanced: true, played_seconds: initial.played, seek_attempted: true, seek_succeeded: true,
      paused_resumed: true, decoded_frames: initial.frames, duration_seconds: initial.duration,
      width: initial.width, height: initial.height, browser: browser.browserType().name(),
    }));
    await run("uv", ["run", "--project", "backend", "python", "backend/scripts/record_creator_playback.py",
      movieId, report, "--reviewer", operatorEmail], { cwd: resolve(".."), env });
    const published = await operator.request.post(reviewUrl, publication);
    expect(published.status(), await published.text()).toBe(200);
    expect((await guest.request.get(movieUrl)).status()).toBe(200);
    const viewerPage = await guest.newPage();
    await viewerPage.goto(`/watch/${movieId}`, { waitUntil: "domcontentloaded" });
    await viewerPage.getByRole("button", { name: "Play", exact: true }).click();
    await expect.poll(() => viewerPage.getByTestId("video-player").evaluate((media: HTMLVideoElement) => media.currentTime))
      .toBeGreaterThan(1);
    await creatorPage.getByRole("button", { name: "Withdraw film" }).click();
    await creatorPage.getByRole("button", { name: "Confirm withdrawal" }).click();
    await expect(creatorPage.getByText(/withdrawn · disabled/)).toBeVisible();
    expect((await guest.request.get(movieUrl)).status()).toBe(404);
  } finally {
    await Promise.allSettled([creator.close(), operator.close(), guest.close()]);
  }
});
