import { defineConfig, devices } from "@playwright/test";

export default defineConfig({
  testDir: "./e2e-shop",
  fullyParallel: true,
  reporter: "list",
  timeout: 30_000,
  expect: { timeout: 7_000 },
  use: {
    baseURL: "http://127.0.0.1:4174",
    trace: "retain-on-failure",
    screenshot: "only-on-failure",
    ...devices["Desktop Chrome"],
  },
  webServer: {
    command: "node ./shop-server.mjs",
    url: "http://127.0.0.1:4174",
    reuseExistingServer: !process.env.CI,
    timeout: 30_000,
    env: {
      BOOKSTORE_SHOP_SERVER_HOST: "127.0.0.1",
      BOOKSTORE_SHOP_SERVER_PORT: "4174",
      BOOKSTORE_API_TARGET: "http://127.0.0.1:8000",
    },
  },
});
