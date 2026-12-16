import { defineConfig } from "@playwright/test";

/**
 * The acceptance suite (`pnpm test:accept`, SRS section 13): a pure client of a running Tether.ai built from the real
 * artefact (the wheel through uvx, the image, or the Compose file). `scripts/accept.sh` starts that server on a copy
 * of the fixture home, exports the TETHER_E2E_* variables and runs this config; nothing here starts a server. It
 * drives the Google Chrome installed on the machine, so nothing is downloaded.
 */
export default defineConfig({
  testDir: "accept",
  testMatch: "*.spec.ts",
  outputDir: "test-results/accept",
  reporter: [["list"]],
  workers: 1,
  retries: process.env.CI ? 1 : 0,
  use: {
    baseURL: process.env.TETHER_E2E_URL,
    channel: "chrome",
    locale: "en-US",
    timezoneId: "UTC",
    trace: "on-first-retry",
  },
});
