import createClient from "openapi-fetch";

import type { paths } from "./schema";

/**
 * The one HTTP client of the web app. Its types come from the backend's OpenAPI document (`web/openapi.json`, written
 * by `tether dev export-openapi`, turned into `schema.d.ts` by `pnpm api`), so a route or field that changes in the
 * backend stops this build until the code that uses it is changed too.
 *
 * Same-origin: the app is served by the API (or proxied to it in development), so requests go to the page's own
 * origin and the session cookie goes along by itself. `fetch` is looked up at each call, not once at start-up.
 */
export const api = createClient<paths>({
  baseUrl: window.location.origin,
  fetch: (request) => globalThis.fetch(request),
});
