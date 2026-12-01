import { defineConfig, devices } from "@playwright/test";

// End-to-end tests run against an isolated instance (see tests/e2e/e2e-server.mjs): fresh database,
// demo WooCommerce store, rules-based AI, production frontend build served by FastAPI.
export default defineConfig({
  testDir: "./tests/e2e",
  timeout: 60_000,
  expect: { timeout: 10_000 },
  fullyParallel: false,
  workers: 1, // tests share one database, run them in order
  retries: 0,
  reporter: [["list"], ["html", { open: "never" }]],
  use: {
    baseURL: "http://127.0.0.1:8010",
    trace: "retain-on-failure",
    screenshot: "only-on-failure",
  },
  projects: [{ name: "chromium", use: { ...devices["Desktop Chrome"], viewport: { width: 1440, height: 900 } } }],
  webServer: {
    command: "node tests/e2e/e2e-server.mjs",
    url: "http://127.0.0.1:8010/api/v1/health",
    timeout: 180_000,
    reuseExistingServer: false,
    stdout: "ignore",
    stderr: "pipe",
  },
});
