import { defineConfig, devices } from "@playwright/test";

// Expects the API, the worker and a seeded database to be running, with LLM_PROVIDER=offline
// so no test costs money. Starts the web app itself, unless STACK_IS_RUNNING is set.
export default defineConfig({
  testDir: "tests",
  timeout: 30_000,
  retries: process.env.CI ? 1 : 0,
  workers: 2,
  reporter: process.env.CI ? [["list"], ["html", { open: "never" }]] : "list",
  use: {
    baseURL: "http://localhost:3000",
    trace: "retain-on-failure",
    launchOptions: { executablePath: process.env.CHROMIUM_PATH },
  },
  projects: [
    { name: "desktop", use: { ...devices["Desktop Chrome"] } },
    { name: "mobile", use: { ...devices["Pixel 7"] } },
  ],
  webServer: process.env.STACK_IS_RUNNING ? undefined : {
    command: "npm run build && npm run start",
    url: "http://localhost:3000/login",
    timeout: 120_000,
    reuseExistingServer: !process.env.CI,
    env: {
      API_URL: process.env.API_URL ?? "http://localhost:8000",
      NEXTAUTH_URL: "http://localhost:3000",
      NEXTAUTH_SECRET: process.env.NEXTAUTH_SECRET ?? "only-for-tests",
    },
  },
});
