import { readdirSync, lstatSync } from "node:fs";
import { join } from "node:path";

import { test, expect } from "@playwright/test";

import { env, expectFixtureSessionsListed } from "./helpers";

/**
 * AC-12 (SRS section 13): repeat AC-1 in Docker Compose (`scripts/accept.sh compose` runs the sample
 * docker/compose.yaml). Same result, and every file the container creates in the data folder belongs to the host user.
 */
function everything(folder: string): string[] {
  return readdirSync(folder).flatMap((name) => {
    const path = join(folder, name);
    return lstatSync(path).isDirectory() ? [path, ...everything(path)] : [path];
  });
}

test("AC-12: the fixture sessions are listed through Compose, and the data belongs to the host user", async ({
  page,
}) => {
  await expectFixtureSessionsListed(page);
  const data = env("TETHER_E2E_DATA");
  const files = everything(data);
  expect(
    files.some((path) => path.endsWith("/index.db")),
    "the data folder is the one in use",
  ).toBe(true);
  const uid = process.getuid?.();
  expect(files.filter((path) => lstatSync(path).uid !== uid)).toEqual([]);
});
