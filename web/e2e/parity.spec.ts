import { readFileSync, mkdirSync, writeFileSync } from "node:fs";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";

import { expect, test } from "@playwright/test";
import pixelmatch from "pixelmatch";
import { PNG } from "pngjs";

import { NOW, respond, SEARCH_QUERY, VIEWED_KEY } from "./design-data";

const root = resolve(dirname(fileURLToPath(import.meta.url)), "..");
const boards = JSON.parse(readFileSync(join(root, ".design/boards.json"), "utf8")) as {
  file: string;
  width: number;
  height: number;
}[];

export type Screen = "sessions" | "viewer" | "search" | "skills" | "mcp" | "accounts" | "history" | "welcome";

/** Which board and route each screen is, in the board's own size. */
interface ScreenSpec {
  board: string;
  route: string;
  /** The board shows no warning, so the run has none either: a warning would only move everything down. */
  quiet?: boolean;
  /**
   * Rectangles (x, y, width, height, in board pixels) that are not compared, painted the same in both images and left
   * out of the share: what the board shows that this release does not build (prune mode, the copy preview, history rows).
   */
  masks?: [number, number, number, number][];
  /**
   * The text of a block of the board that this release does not build and that would only push the rest down (a
   * release 2 callout): the block that holds it is taken out of the board before it is shot.
   */
  dropFromBoard?: string;
}

const SCREENS: Record<Screen, ScreenSpec> = {
  // The board shows the period chip as "Last 30 days": 30 days before the fixed clock of the run.
  sessions: { board: "00-sessions.html", route: "/?after=2026-11-16" },
  // The conversation column of the board is prune mode (the bar, the checkboxes, the dimmed items), which is release 2.
  viewer: {
    board: "01-session-viewer-prune-mode.html",
    route: `/sessions/${encodeURIComponent(VIEWED_KEY)}`,
    quiet: true,
    masks: [[253, 161, 851, 919]],
  },
  search: {
    board: "05-search.html",
    route: `/search?q=${encodeURIComponent(`${SEARCH_QUERY} after:2026-11-01`)}`,
    quiet: true,
  },
  // The board opens a skill beside the matrix; the app opens it as a page of its own and gives the matrix the whole
  // width, so what is under the title is not compared.
  skills: { board: "06-skills.html", route: "/skills", quiet: true, masks: [[253, 110, 1187, 790]] },
  // The board's aside is the copy preview (release 2): the app shows the open server there, so it is not compared.
  mcp: {
    board: "07-mcp-servers-copy-preview.html",
    route: "/mcp/github?place=claude-code",
    quiet: true,
    masks: [[1010, 0, 430, 820]],
  },
  // The dark callout about moving sessions to another account is release 2: it is left out of the board.
  accounts: {
    board: "08-accounts.html",
    route: "/accounts",
    quiet: true,
    dropFromBoard: "sessions are only visible in the Old Pro account",
  },
  // The board shows a release 2 "Sent to Codex" banner and a table of changes with undo buttons: the banner is left out of the
  // board, and the table's rows (from the first one to the bottom of the screen) are not compared.
  history: {
    board: "09-history-and-trash.html",
    route: "/history",
    quiet: true,
    dropFromBoard: "Sent to Codex",
    masks: [[253, 150, 1117, 570]],
  },
  welcome: { board: "10-first-run.html", route: "/welcome" },
};

/**
 * The share of pixels that may differ from the board (pixelmatch, threshold 0.1) before a screen fails. A budget
 * only goes down: each screen's task sets it to what the finished screen measures, and the remaining difference is
 * what the app cannot show in release 1 (prune mode, the copy preview and the history rows are release 2).
 */
export const PARITY_BUDGET: Record<Screen, number> = {
  sessions: 0.017,
  viewer: 0.028,
  search: 0.004,
  skills: 0.03,
  mcp: 0.005,
  accounts: 0.006,
  history: 0.004,
  welcome: 0.01,
};

const only = process.env.PARITY_ONLY?.split(",");

for (const [name, { board, route, quiet, masks, dropFromBoard }] of Object.entries(SCREENS) as [Screen, ScreenSpec][]) {
  const size = boards.find((b) => b.file === board);
  if (size === undefined) throw new Error(`run "pnpm design:boards" first: no board ${board}`);
  test.describe(name, () => {
    test.skip(only !== undefined && !only.includes(name), "not selected by PARITY_ONLY");
    test.use({ viewport: { width: size.width, height: size.height } });

    test(`matches its board`, async ({ page }) => {
      const dir = join(root, "test-results/parity", name);
      mkdirSync(dir, { recursive: true });

      // The board, from the unpacked design.
      await page.goto(`file://${join(root, ".design", board)}`);
      await page.evaluate(() => document.fonts.ready);
      await page.waitForTimeout(800);
      if (dropFromBoard !== undefined) {
        await page.evaluate((text) => {
          const holder = [...document.querySelectorAll("main *")].find(
            (el) => el.children.length === 0 && el.textContent.includes(text),
          );
          let block = holder?.parentElement ?? null;
          while (
            block !== null &&
            block.parentElement?.tagName !== "MAIN" &&
            block.parentElement?.parentElement?.tagName !== "MAIN"
          ) {
            block = block.parentElement;
          }
          block?.remove();
        }, dropFromBoard);
      }
      const design = await page.screenshot({ path: join(dir, "design.png"), animations: "disabled" });

      // The app, with the demo data and a fixed clock.
      await page.clock.setFixedTime(NOW);
      await page.route(
        (url) => url.pathname.startsWith("/api/"),
        async (route) => {
          const url = new URL(route.request().url());
          if (url.pathname === "/api/events") {
            await route.fulfill({
              status: 200,
              headers: { "content-type": "text/event-stream" },
              body: "event: ready\ndata: {}\n\n",
            });
            return;
          }
          const body = respond(route.request().method(), url.pathname) as Record<string, unknown>;
          await route.fulfill({
            json: quiet === true && url.pathname === "/api/system/status" ? { ...body, warnings: [] } : body,
          });
        },
      );
      await page.goto(route);
      await page.waitForLoadState("networkidle");
      await page.evaluate(() => document.fonts.ready);
      await page.waitForTimeout(500);
      const app = await page.screenshot({ path: join(dir, "app.png"), animations: "disabled" });

      const a = PNG.sync.read(design);
      const b = PNG.sync.read(app);
      expect([b.width, b.height]).toEqual([a.width, a.height]);
      let masked = 0;
      for (const [mx, my, mw, mh] of masks ?? []) {
        for (let y = my; y < Math.min(my + mh, a.height); y++) {
          for (let x = mx; x < Math.min(mx + mw, a.width); x++) {
            const i = (y * a.width + x) * 4;
            a.data.fill(255, i, i + 4);
            b.data.fill(255, i, i + 4);
            masked += 1;
          }
        }
      }
      const diff = new PNG({ width: a.width, height: a.height });
      const different = pixelmatch(a.data, b.data, diff.data, a.width, a.height, { threshold: 0.1 });
      writeFileSync(join(dir, "diff.png"), PNG.sync.write(diff));
      const ratio = different / (a.width * a.height - masked);
      console.log(
        `parity ${name.padEnd(9)} ${(ratio * 100).toFixed(2).padStart(6)}%  (budget ${String(PARITY_BUDGET[name] * 100)}%)`,
      );
      expect(ratio).toBeLessThanOrEqual(PARITY_BUDGET[name]);
    });
  });
}
