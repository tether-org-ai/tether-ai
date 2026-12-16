import { defineConfig } from "@playwright/test";

/**
 * The parity suite (`pnpm test:parity`): each screen of the app against its board of the design, at the board's own
 * size. It drives the Google Chrome that is installed on the machine, so nothing is downloaded, and it needs the dev
 * stack running (`make dev`): the app is served by Vite on :5173, and every /api request is answered from
 * `e2e/design-data.ts` inside the browser.
 */
export default defineConfig({
  testDir: "e2e",
  testMatch: "*.spec.ts",
  outputDir: "test-results/parity",
  reporter: [["list"]],
  workers: 1,
  use: {
    baseURL: process.env.TETHER_WEB_URL ?? "http://localhost:5173",
    channel: "chrome",
    locale: "en-US",
    timezoneId: "UTC",
    colorScheme: "light",
    deviceScaleFactor: 1,
  },
});
