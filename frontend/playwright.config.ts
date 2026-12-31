import { defineConfig, devices } from "@playwright/test"

const baseURL = process.env.MCCARTHY_BASE_URL ?? "http://127.0.0.1:5173"

export default defineConfig({
  testDir: "./e2e",
  fullyParallel: true,
  reporter: "list",
  use: {
    baseURL,
    trace: "retain-on-failure",
  },
  projects: [{ name: "chromium", use: { ...devices["Desktop Chrome"] } }],
  webServer: process.env.MCCARTHY_BASE_URL
    ? undefined
    : {
        command: "npm run dev",
        url: "http://127.0.0.1:5173",
        reuseExistingServer:
          !process.env.CI && process.env.MCCARTHY_LIVE_E2E !== "1",
        timeout: 30_000,
      },
})
