import { defineConfig } from "@playwright/test";
import { randomBytes } from "node:crypto";
import process from "node:process";
import { resolve } from "node:path";

const localAsset = process.env.CINEVORA_REVIEW_LOCAL_ASSET;
const localAssets = process.env.CINEVORA_REVIEW_ASSETS;
const publicCatalog = process.env.CINEVORA_TEST_PUBLIC_CATALOG === "1";
const accounts = process.env.CINEVORA_TEST_ACCOUNTS === "1";
const library = process.env.CINEVORA_TEST_LIBRARY === "1";
const parties = process.env.CINEVORA_TEST_PARTIES === "1";
const studio = !!process.env.CINEVORA_TEST_STUDIO_MANIFEST;
const builtFrontend = process.env.CINEVORA_TEST_PRODUCTION_FRONTEND === "1";
if (studio) process.env.CINEVORA_TEST_STUDIO_PASSWORD ??= randomBytes(24).toString("hex");

export default defineConfig({
  testDir: "./tests/external",
  timeout: 360_000,
  expect: { timeout: 45_000 },
  workers: 1,
  reporter: "list",
  use: {
    baseURL: "http://127.0.0.1:3001",
    browserName: "chromium",
    channel: process.platform === "win32" ? "msedge" : undefined,
    headless: true,
    trace: "retain-on-failure",
  },
  webServer: [
    ...(localAsset || localAssets || publicCatalog || accounts || library || studio || parties ? [{
      command: accounts || library || studio || parties ? "uv run --project backend python backend/scripts/run_test_api.py" : "uv run --project backend uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8000",
      cwd: resolve(".."), url: "http://127.0.0.1:8000/health", reuseExistingServer: false,
      env: { APP_ENV: "development", MEDIA_REVIEW_ENABLED: publicCatalog ? "false" : "true",
        ALLOWED_ORIGINS: "http://127.0.0.1:3001" }, timeout: 120_000,
    }] : []),
    {
    command: `npm run ${builtFrontend ? "start" : "dev"} -- --hostname 127.0.0.1 --port 3001`,
    url: "http://127.0.0.1:3001",
    stdout: "pipe",
    stderr: "pipe",
    env: { CINEVORA_REVIEW_SOURCE: process.env.CINEVORA_REVIEW_SOURCE ?? "blender-bbb-480",
      CINEVORA_REVIEW_LOCAL_ASSET: localAsset ?? "", CINEVORA_REVIEW_ASSETS: localAssets ?? "",
      NEXT_PUBLIC_API_URL: "http://127.0.0.1:8000" },
    reuseExistingServer: false,
    timeout: 300_000,
    },
  ],
});
