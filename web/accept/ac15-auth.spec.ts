import { execSync } from "node:child_process";
import { readFileSync } from "node:fs";
import { randomBytes } from "node:crypto";
import { join } from "node:path";

import { expect, request, test, type APIRequestContext } from "@playwright/test";

import { env } from "./helpers";

/**
 * AC-15 (SRS section 13): on an empty data folder, setup is refused without the code and works with it; the API answers
 * 401 to anyone signed out; the sixth wrong password has to wait; `tether admin reset-password` ends every sign-in and
 * the old password. It runs against the harness's fresh server, which has no admin yet.
 */
const PUBLIC = new Set([
  "GET /api/health",
  "GET /api/auth/status",
  "POST /api/auth/setup",
  "POST /api/auth/login",
  "POST /api/auth/logout",
]);
const METHODS = ["get", "put", "post", "delete", "patch"];
const USERNAME = "acceptance";

/** Every method and path the API documents (web/openapi.json, which CI keeps in step with the server). */
function documentedRoutes(): [string, string][] {
  const document = JSON.parse(readFileSync(join(import.meta.dirname, "..", "openapi.json"), "utf8")) as {
    paths: Record<string, Record<string, unknown>>;
  };
  return Object.entries(document.paths).flatMap(([path, operations]) =>
    METHODS.filter((method) => method in operations).map((method): [string, string] => [method.toUpperCase(), path]),
  );
}

async function signInStatus(api: APIRequestContext, password: string) {
  return api.post("/api/auth/login", { data: { username: USERNAME, password } });
}

test("AC-15: setup needs the code, the API is closed, wrong passwords wait, a reset ends every sign-in", async ({
  browser,
}) => {
  test.setTimeout(180_000);
  const base = env("TETHER_E2E_FRESH_URL");
  const password = `first ${randomBytes(18).toString("base64url")}`;
  const anonymous = await request.newContext({ baseURL: base });

  // Setup without the code is refused, and nothing is created.
  const refused = await anonymous.post("/api/auth/setup", {
    data: { code: "guess", username: USERNAME, password },
  });
  expect(refused.status()).toBe(403);
  expect(((await refused.json()) as { code: string }).code).toBe("SETUP_CODE_INVALID");
  expect(((await (await anonymous.get("/api/auth/status")).json()) as { setup_required: boolean }).setup_required).toBe(
    true,
  );

  // With the code (the link the server printed), the admin is created and the app opens.
  const context = await browser.newContext({ baseURL: base });
  const page = await context.newPage();
  await page.goto(env("TETHER_E2E_SETUP_URL"));
  await page.getByLabel("Username").fill(USERNAME);
  await page.getByLabel("Password", { exact: true }).fill(password);
  await page.getByLabel("Password again").fill(password);
  await page.getByRole("button", { name: "Create account" }).click();
  await expect(page).not.toHaveURL(/\/setup/);
  await page.getByRole("button", { name: "Open my sessions" }).click();
  await expect(page.getByRole("table", { name: "Sessions" })).toBeVisible();
  expect((await page.request.get("/api/sessions")).status()).toBe(200);
  const again = await anonymous.post("/api/auth/setup", { data: { code: "guess", username: "x", password } });
  expect(again.status()).not.toBe(200);

  // Signed out, every documented route but the public ones answers 401.
  const routes = documentedRoutes().filter(([method, path]) => !PUBLIC.has(`${method} ${path}`));
  expect(routes.length).toBeGreaterThan(15);
  for (const [method, path] of routes) {
    const response = await anonymous.fetch(path.replace(/\{[^}]+\}/g, "x"), {
      method,
      data: ["POST", "PUT", "PATCH"].includes(method) ? {} : undefined,
    });
    expect(response.status(), `${method} ${path}`).toBe(401);
  }

  // Five wrong passwords are refused, the sixth has to wait, and so does the right one.
  for (let attempt = 1; attempt <= 5; attempt++) {
    expect((await signInStatus(anonymous, "not the password at all")).status(), `attempt ${String(attempt)}`).toBe(401);
  }
  const sixth = await signInStatus(anonymous, "not the password at all");
  expect(sixth.status()).toBe(429);
  const wait = Number(sixth.headers()["retry-after"]);
  expect(wait).toBeGreaterThan(0);
  expect((await signInStatus(anonymous, password)).status(), "the right password waits too").toBe(429);

  // Reset on the machine: the browser's sign-in ends, the old password stops working and the new one works.
  const printed = execSync(`${env("TETHER_E2E_FRESH_CLI")} admin reset-password --generate`, { encoding: "utf8" });
  const renewed = /New password: (.+)/.exec(printed)?.[1]?.trim() ?? "";
  expect(renewed.length).toBeGreaterThanOrEqual(12);
  expect((await page.request.get("/api/sessions")).status(), "the sign-in from before the reset").toBe(401);

  // The wait still runs (it lives in the server's memory), so sit it out, then sign in: the new password first, which
  // clears the address's count, then the old one.
  await page.waitForTimeout((wait + 1) * 1_000);
  const later = await request.newContext({ baseURL: base });
  expect((await signInStatus(later, renewed)).status(), "the new password").toBe(200);
  expect((await signInStatus(anonymous, password)).status(), "the old password").toBe(401);

  await context.close();
  await anonymous.dispose();
  await later.dispose();
});
