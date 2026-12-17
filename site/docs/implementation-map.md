# Website implementation map

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build the new Tether.ai website (the scrolling-cord home page and about 40 hand-written docs pages) in `site/next/`, then switch `site/` over to it so GitHub Pages publishes it on each merge into `main`.

**Architecture:** React Router 8 in framework mode with `ssr: false` and `prerender: true` renders every route to HTML at build time. A post-build script lays the output out as the Pages root in `site/dist/`, adds `404.html`, the sitemap and the Pagefind index. One route registry drives routes, navigation, metadata and links. The home page cord is a client-only overlay that writes to the DOM through refs on each animation frame.

**Tech Stack:** React 19.3, React Router 8.5 (`react-router`, `@react-router/dev`), Vite 8.4, TypeScript (strict), Tailwind CSS 4.3, `@fontsource` IBM Plex, `@radix-ui/react-dialog`, Pagefind, Vitest, Testing Library, `axe-core`, Playwright, pnpm.

**Spec:** [site/docs/SDD.md](SDD.md). The visual reference is the design canvas "Tether.ai landing page" (boards Landing page, Feature illustration, Agent logo).

## Global Constraints

- All work stays inside `site/` until Tier W6. Every file outside `site/` needs the maintainer's approval first.
- Each task is **one commit** on `dev` that ticks its own box here. Commit types: `docs(site):` for pages and copy, `build(site):` for tooling and dependencies, `test(site):` for tests, `ci:` for workflows. **Never `feat:` or `fix:`**, which would make release-please cut an app release.
- Commit by path. The pre-commit hook runs in a container and fails on `git commit -- <paths>`: stage the files with `git add -- <paths>`, check that `git diff --cached --name-only` lists only them, then run `git commit` without paths.
- Node 24 in CI. React Router 8 needs Node 22.22 or later. pnpm version pinned in `package.json` (`pnpm@12.29.0`, as `web/` has it).
- Imports come from `react-router` and `react-router/dom`. There is no `react-router-dom`.
- `basename: "/tether-ai/"` in `react-router.config.ts` and `base: "/tether-ai/"` in `vite.config.ts`. Both end in `/`, or the dev server refuses to start.
- Site URL: `https://tether-org-ai.github.io/tether-ai/`. Internal URLs end in `/`.
- No request to any other origin: no web fonts from a CDN, no analytics, no cookies, no remote images or scripts. Links to other sites are plain `<a>` links.
- Copy: sentence case, plain verbs, no all-caps labels, no arrows on buttons, no middle-dot meta strings. An agent logo always sits beside the agent's name.
- Colours: `ink #141C27`, `page #F6F7F9`, `surface #FFFFFF`, `line #DCE1E8` (track and outlined buttons `#CDD4DE`), `quiet #566070` (home body `#4A5567`), `night #101722` (lines `#2A3548`), `blue #4F7DF3`, `mint #35D0C0`, `focus #3D63DD`, `match #FFE08A`. No shadows.
- Fonts: IBM Plex Sans Condensed 600 for titles, IBM Plex Sans 400/500/600 for text, IBM Plex Mono for commands, paths and file names only. Latin subset.
- WCAG 2.1 AA. Visible 2 px `focus` ring. `prefers-reduced-motion` respected as SDD section 6.2 says.
- "Changelog" links go to `https://github.com/tether-org-ai/tether-ai/releases`. There is no changelog page and no download button.
- Home page JavaScript under 150 KB compressed.

## Review Focus

1. **Fonts or the screenshot load after the first measurement.** The anchors move, and a cord measured too early runs beside its stations. Expected: the cord passes through every station node once the page has settled. The test goes in W3.5.
2. **The window is resized, or the page zoomed, halfway down.** Expected: the cord is rebuilt and still passes through every node, and the dot stays at 55% of the viewport. The test goes in W3.5.
3. **A visitor lands partway down** (`/tether-ai/#privacy`, or a reload that restores the scroll position). Expected: the dot is already at the right place, with no scroll needed. The test goes in W3.5.
4. **A hand-typed internal link without the trailing slash, or with a wrong path.** Expected: the build fails, never a redirect or a 404 on the live site. The test goes in W1.3.
5. **JavaScript is off or fails to load.** Expected: the home page shows the h1, the screenshot, the six station titles and the privacy points, and docs pages show their sidebar, text and previous and next links. The test goes in W1.5, extended in W3.3 and W4.1.

---

## Tier W1 · Skeleton and build pipeline

Goal: a two-page site in `site/next/` that builds into a Pages-ready `dist/`, with the checks that guard every later task.

### Task W1.1: Scaffold the React Router site

**Files:**
- Create: `site/next/package.json`, `site/next/pnpm-workspace.yaml`, `site/next/tsconfig.json`, `site/next/react-router.config.ts`, `site/next/vite.config.ts`, `site/next/app/root.tsx`, `site/next/app/routes.ts`, `site/next/app/routes/home.tsx`, `site/next/app/routes/docs/index.tsx`, `site/next/app/styles.css`, `site/next/vitest.config.ts`, `site/next/.gitignore` (`build/`, `dist/`, `node_modules/`, `test-results/`)
- Test: `site/next/tests/build-output.test.ts`

**Interfaces:**
- Produces: the scripts `dev`, `build` (`react-router build`, extended in W1.2), `typecheck` (`react-router typegen && tsc --noEmit`), `test` (`vitest run`). Later tasks add `check` and `e2e`.

- [x] **Step 1: Write the failing test.** `build-output.test.ts` runs only when `build/` exists (`describe.skipIf`) and asserts that `build/client/tether-ai/index.html` and `build/client/tether-ai/docs/index.html` exist, and that each contains `<h1` and a `<script` whose `src` starts with `/tether-ai/assets/`.
- [x] **Step 2: Run `pnpm --dir site/next build && pnpm --dir site/next test`.** Expected: FAIL (no project yet, so the build fails).
- [x] **Step 3: Scaffold.** Use the dependency versions from the Tech Stack line. `react-router.config.ts` is `{ ssr: false, prerender: true, basename: "/tether-ai/" }`. `vite.config.ts` uses `base: "/tether-ai/"` with the `reactRouter()` and `@tailwindcss/vite` plugins. `routes.ts` lists `index("routes/home.tsx")` and `route("docs/", "routes/docs/index.tsx")` for now (W1.4 replaces it). Each page renders one placeholder h1.
- [x] **Step 4: Run the build and the test again.** Expected: PASS. If React Router writes the pages somewhere other than `build/client/tether-ai/`, stop and record the actual layout in SDD section 3.1 before W1.2.
- [x] **Step 5: Commit** `build(site): scaffold the React Router site in site/next`.

### Task W1.2: Assemble `dist/` as the Pages root

**Files:**
- Create: `site/next/scripts/assemble.mjs`, `site/next/app/routes/not-found.tsx`, `site/next/public/robots.txt`, `site/next/public/favicon.svg` (copy of `site/public/favicon.svg`)
- Modify: `site/next/app/routes.ts`, `site/next/package.json` (`build` becomes `react-router build && node scripts/assemble.mjs`)
- Test: `site/next/tests/assemble.test.ts`

**Interfaces:**
- Produces: `assemble(opts: { buildDir: string; outDir: string; basename: string; siteUrl: string; paths: string[] }): Promise<void>`, exported from `assemble.mjs`. The file also runs it when executed directly. `paths` are the router paths (`"/"`, `"/docs/"`, …), and W1.4 feeds them from the registry.

- [ ] **Step 1: Write the failing tests** against a fixture `build/` made in a temporary folder:
  - `assemble moves pages to the root`: `out/index.html` and `out/docs/index.html` exist, and `out/tether-ai/` does not.
  - `assemble keeps assets and public files`: `out/assets/<file>`, `out/favicon.svg` and `out/robots.txt` exist.
  - `assemble writes 404.html`: it equals `out/404/index.html`.
  - `assemble drops the SPA fallback`: there is no `__spa-fallback.html`.
  - `assemble writes the sitemap`: `sitemap.xml` holds one `<loc>` per path, each `https://tether-org-ai.github.io/tether-ai/` plus the path without its leading `/`. `/404/` is excluded.
- [ ] **Step 2: Run `pnpm --dir site/next test`.** Expected: FAIL, `assemble` is not defined.
- [ ] **Step 3: Implement `assemble`, and add the not-found routes** `route("404/", "routes/not-found.tsx", { id: "not-found" })` and `route("*", "routes/not-found.tsx", { id: "catch-all" })`. The not-found page has the h1 "This page isn't here" and links to the home page and the docs. `robots.txt` allows everything and names the sitemap URL.
- [ ] **Step 4: Run the tests, then `pnpm --dir site/next build`.** Expected: PASS, and `dist/` matches the tests.
- [ ] **Step 5: Commit** `build(site): assemble the build into a Pages root`.

### Task W1.3: Check the built site

**Files:**
- Create: `site/next/scripts/check-dist.mjs`
- Modify: `site/next/package.json` (`check`: `node scripts/check-dist.mjs dist`)
- Test: `site/next/tests/check-dist.test.ts`

**Interfaces:**
- Produces: `checkDist(dir: string, opts: { basePath: string }): Promise<Problem[]>` with `type Problem = { file: string; message: string }`. Run directly, it prints each problem and exits 1 if there are any.

- [ ] **Step 1: Write the failing tests**, each a fixture `dist/` with one fault and the expected message fragment:
  - `flags a broken internal link`: `href="/tether-ai/docs/nope/"` gives "no page at /tether-ai/docs/nope/".
  - `flags an internal link without the trailing slash`: `href="/tether-ai/docs"` gives "add a trailing slash". Links to files (with an extension) and bare `#hash` links are exempt.
  - `flags a resource from another origin`: `<link rel="stylesheet" href="https://fonts.googleapis.com/…">`, `<script src="https://…">` and `<img src="//cdn…">` each give "loads from another origin". `<a href="https://github.com/…">` gives nothing.
  - `flags missing metadata`: no `<title>`, no `meta name="description"`, zero or two `<h1>`, or no `lang` on `<html>`.
  - `flags missing site files`: no `404.html`, `sitemap.xml` or `pagefind/` (the last one only when `opts.requirePagefind` is true, until W4.3 makes it the default), or a page missing from the sitemap.
  - `passes a clean site`: returns `[]`.
- [ ] **Step 2: Run the tests.** Expected: FAIL.
- [ ] **Step 3: Implement `checkDist`.** Parse with `node-html-parser` (a dev dependency), not regular expressions. Resolve `/tether-ai/x/` to `dist/x/index.html` and `/tether-ai/x.ext` to `dist/x.ext`.
- [ ] **Step 4: Run the tests, then `pnpm --dir site/next build && pnpm --dir site/next check`.** Expected: PASS, with no problems on the skeleton.
- [ ] **Step 5: Commit** `test(site): check links, origins and metadata in the built site`.

### Task W1.4: Route registry, links and metadata

**Files:**
- Create: `site/next/app/site-map.ts`, `site/next/app/meta.ts`
- Modify: `site/next/app/routes.ts` (built from the registry), `site/next/scripts/assemble.mjs` (paths from the registry, through a small `scripts/paths.ts` loaded with `tsx`, or by reading `build/` as the builder prefers)
- Test: `site/next/tests/site-map.test.ts`

**Interfaces:**
- Produces, from `site-map.ts`:
  - `type Section = "site" | "start" | "guides" | "agents" | "concepts" | "reference" | "contributing"`
  - `type PageEntry = { id: string; path: string; file: string; title: string; description: string; section: Section; order: number }`. `path` is the router path with a trailing slash (`"/docs/install/"`).
  - `pages: readonly PageEntry[]`
  - `page(id: string): PageEntry` (throws on an unknown id)
  - `href(id: string, hash?: string): string` returns the router path, which a `<Link to>` takes and the router prefixes with the basename.
  - `docsNav(): { section: Section; title: string; pages: PageEntry[] }[]`, in the order Getting started, Guides, Agents, Concepts, Reference, Contributing.
  - `prevNext(id: string): { prev?: PageEntry; next?: PageEntry }`, following the `docsNav()` order.
- Produces, from `meta.ts`: `pageMeta(id: string): MetaDescriptor[]`, giving the title `"<title> | Tether.ai"` (the home page is just "Tether.ai"), the description, `link rel=canonical` with the full URL, `og:title`, `og:description`, `og:url`, `og:image` (`/tether-ai/og.png`, added in W2.1) and `twitter:card` `summary_large_image`.

- [ ] **Step 1: Write the failing tests.** Paths and ids are unique. Every path starts and ends with `/`. Every `file` exists under `app/`. Every description is 50 to 160 characters. Every docs page appears in `docsNav()` exactly once. `prevNext` of the first docs page has no `prev`, and of the last has no `next`. `href("install")` is `"/docs/install/"`, and `href("install", "uvx")` is `"/docs/install/#uvx"`. `pageMeta("home")` has the title "Tether.ai" and the canonical URL `https://tether-org-ai.github.io/tether-ai/`.
- [ ] **Step 2: Run the tests.** Expected: FAIL.
- [ ] **Step 3: Implement.** The registry starts with `home`, `docs` and `not-found` only, and each content task adds its own entries. `routes.ts` maps each entry to `route(path.slice(1), file, { id })`, with the home page as `index(file)`, then adds the catch-all from W1.2. Each route module exports `meta = () => pageMeta("<id>")`.
- [ ] **Step 4: Run the tests, the build and the check.** Expected: PASS.
- [ ] **Step 5: Commit** `build(site): add the route registry with links and metadata`.

### Task W1.5: Browser tests against the built site

**Files:**
- Create: `site/next/playwright.config.ts`, `site/next/scripts/serve-dist.mjs`, `site/next/e2e/smoke.spec.ts`
- Modify: `site/next/package.json` (`e2e`: `playwright test`)

**Interfaces:**
- Produces: `serve-dist.mjs <dir> <port>`, a static server built on Node's `http` that serves `dir` under `/tether-ai/`. It redirects an address without the trailing slash with a 301, and answers unknown paths with `404.html` and status 404, as Pages does. Playwright starts it as `webServer` on port 4321 with `baseURL` `http://127.0.0.1:4321/tether-ai/`.

- [ ] **Step 1: Write the failing tests:**
  - `home and docs render`: each has one visible h1.
  - `unknown address shows the not-found page without errors`: `/tether-ai/nope/` has status 404, shows "This page isn't here", and logs no console error after hydration.
  - `pages read without JavaScript`: in a context with `javaScriptEnabled: false`, the home h1 and the docs h1 are visible.
- [ ] **Step 2: Run `pnpm --dir site/next build && pnpm --dir site/next e2e`.** Expected: FAIL (no config yet).
- [ ] **Step 3: Implement** the server and the config, with the Chromium project only.
- [ ] **Step 4: Run again.** Expected: PASS.
- [ ] **Step 5: Commit** `test(site): run browser tests against the built site`.

## Tier W2 · Brand and shell

### Task W2.1: Tokens, fonts, the page shell and the header and footer

**Files:**
- Create: `site/next/app/components/SiteHeader.tsx`, `site/next/app/components/SiteFooter.tsx`, `site/next/app/assets/tether-lockup.svg`, `site/next/app/assets/tether-lockup-on-dark.svg` (copied from `docs/design/brand/logo/svg/`), `site/next/public/og.png` (1200×630: the lockup and the cord on `page`, drawn once from the brand files)
- Modify: `site/next/app/styles.css` (`@theme` with the colours of Global Constraints under the names `ink`, `page`, `surface`, `line`, `track`, `quiet`, `body`, `night`, `night-line`, `blue`, `mint`, `focus`, `match`; the `@fontsource` imports; a `:focus-visible` ring), `site/next/app/root.tsx` (`lang="en"`, the skip link "Skip to content" to `#main`, the `<main id="main">` outlet, an error boundary that renders the not-found layout)
- Test: `site/next/tests/shell.test.tsx`, `site/next/e2e/shell.spec.ts`

**Interfaces:**
- Produces: `<SiteHeader />` with the links Features (`/#features`), Privacy, Docs, Changelog (releases URL) and GitHub (an outlined button). `<SiteFooter />` with the columns Product, Docs and Project, and the notice: "Tether.ai is an independent project, not affiliated with or endorsed by Anthropic, OpenAI, Anysphere, Google, GitHub, Microsoft or the OpenCode project. Their names and logos identify the agents Tether.ai works with."

- [ ] **Step 1: Write the failing tests.** In jsdom, header and footer render, the link texts match the list above, Changelog points to the releases URL, and `axe` finds no violations with the contrast rule off. In Playwright, Tab first reaches "Skip to content", Enter moves focus to `main`, and `axe` with contrast passes on the home page.
- [ ] **Step 2: Run the tests.** Expected: FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run `test`, `build`, `check` and `e2e`.** Expected: PASS, and `check` reports no font loaded from another origin.
- [ ] **Step 5: Commit** `build(site): add the brand tokens, fonts and page shell`.

### Task W2.2: Agent data and logos

**Files:**
- Create: `site/next/app/content/agents.ts`, `site/next/app/components/AgentLogo.tsx`
- Test: `site/next/tests/agents.test.tsx`

**Interfaces:**
- Produces:
  - `type LogoId = "claude" | "codex" | "cursor" | "opencode" | "antigravity" | "copilot"`
  - `type Agent = { slug: string; name: string; logo: LogoId; folders: { linux: string[]; macos: string[]; windows: string[] }; reads: string[]; changes: string[]; resume?: string; limits: string[] }`
  - `agents: readonly Agent[]`: nine entries in band order (Claude, Codex, Cursor, Cursor CLI, OpenCode, Antigravity, Antigravity CLI, Copilot CLI, Copilot), with slugs as in SDD section 5. Folder and fact fields may hold placeholders until W5.3 fills them from `docs/formats/`.
  - `<AgentLogo id={LogoId} size?: number (default 16) onDark?: boolean />` draws an inline `svg` with `aria-hidden="true"`. The paths, viewBoxes and colours are those of the canvas's Agent logo board (Claude `#D97757` on `0 0 100 100`, Codex `#111111` on `0 0 24 24`, Cursor on `0 0 747 851`, OpenCode `M384 416H128V96H384ZM320 160H192V352H320Z` on `64 64 384 384`, Antigravity `#3186FF` on `14 14 152 152`, Copilot on `0 0 24 24`). With `onDark`, Codex, Cursor, OpenCode and Copilot are drawn in white.

- [ ] **Step 1: Write the failing tests.** Nine agents with unique slugs. Every `logo` is a `LogoId`. `AgentLogo` renders an `svg` with `aria-hidden` at the given size for each `LogoId`, and white fills with `onDark` for the four dark marks.
- [ ] **Step 2: Run the tests.** Expected: FAIL.
- [ ] **Step 3: Implement.** Take the path strings from `docs/design/brand/*.svg`. They are the same marks the canvas used.
- [ ] **Step 4: Run the tests.** Expected: PASS.
- [ ] **Step 5: Commit** `build(site): add the agent data and logos`.

## Tier W3 · Home page

The canvas's Landing page board is the reference for spacing and copy. Copy that tasks don't quote comes from the canvas word for word.

### Task W3.1: Hero with the Sessions screen

**Files:**
- Create: `site/next/app/components/SessionsScreen.tsx`, `site/next/app/assets/screens/sessions.webp` and `sessions.png` (from the maintainer's screenshot, 1183×717)
- Modify: `site/next/app/routes/home.tsx`

**Interfaces:**
- Produces: `<SessionsScreen startRef={(el: HTMLElement | null) => void} />`. It renders the browser frame (three grey dots, the address `127.0.0.1:8765/sessions`), the picture, the figcaption "Every conversation on your computer in one list, whichever agent and account it came from.", and the start node: a 26 px `blue` circle with a 44 px `ink` stub to the frame, at `START_ROW = 0.434` of the image height, kept as a named constant in the file.

- [ ] **Step 1: Write the failing test** (`tests/home.test.tsx`). The h1 reads "One cord through all your coding agents". The buttons "Read the docs" (to `href("docs")`) and "View on GitHub" are present. The image has non-empty alt text, `width="1183"`, `height="717"` and `fetchpriority="high"`.
- [ ] **Step 2: Run it.** Expected: FAIL.
- [ ] **Step 3: Implement** the hero grid `minmax(0,1.25fr) minmax(0,1fr)` (h1 left, text right), with the screen full width below, offset 44 px to leave room for the start node. Below 860 px, it stacks.
- [ ] **Step 4: Run `test` and `build`.** Expected: PASS.
- [ ] **Step 5: Commit** `docs(site): add the home hero with the Sessions screen`.

### Task W3.2: Agent band

**Files:**
- Create: `site/next/app/components/AgentBand.tsx`
- Modify: `site/next/app/routes/home.tsx`
- Test: `site/next/tests/agent-band.test.tsx`, `site/next/e2e/home.spec.ts` (new)

- [ ] **Step 1: Write the failing tests.** In jsdom, a `section` named "Supported agents" contains a list of nine items with the agents' names, and the duplicate copy is `aria-hidden`. In Playwright, the band's track moves over one second; with `reducedMotion: "reduce"`, it does not move and shows one copy only. On hover, it stops moving.
- [ ] **Step 2: Run them.** Expected: FAIL.
- [ ] **Step 3: Implement** the band: `translateX(-50%)` over 48 s, linear and infinite; paused on `:hover` and `:focus-within`; white pills with a 22 px `AgentLogo` and the name. Under reduced motion, one copy wraps.
- [ ] **Step 4: Run them.** Expected: PASS.
- [ ] **Step 5: Commit** `docs(site): add the moving agent band`.

### Task W3.3: Stations, privacy band and landing

**Files:**
- Create: `site/next/app/components/Station.tsx`, `site/next/app/components/FeatureDemo.tsx`, `site/next/app/content/stations.ts`
- Modify: `site/next/app/routes/home.tsx`
- Test: `site/next/tests/stations.test.tsx`, `site/next/e2e/home.spec.ts`

**Interfaces:**
- Produces:
  - `type Station = { kind: "search" | "read" | "move" | "sync" | "share" | "undo"; title: string; body: string }`
  - `stations: readonly Station[]`: the six titles and bodies of the canvas, in that order.
  - `<Station station side="right" | "left" nodeRef={(el) => void} passed={boolean} />`. The node is 22 px, sitting at 216 px within the 240 px gutter when `side` is right and at 24 px when it is left. Stations alternate starting with right. Text aligns towards the gutter.
  - `<FeatureDemo kind />`: a `figure` with an `aria-label` describing it, insides `aria-hidden`, and no `button` elements.
  - On the home page, refs for the anchors `featuresTop`, `privacy` (the section), `privacyTop`, `privacyBottom` and `ring`, collected in one `anchors` object that W3.5 consumes. Its type is `type HomeAnchors = { start; featuresTop; stations: (HTMLElement|null)[]; privacy; privacyTop; privacyBottom; ring }`, defined in `app/components/cord/types.ts`.

- [ ] **Step 1: Write the failing tests.** Six stations render in order, with sides right, left, right, left, right, left. Each `FeatureDemo` has an `aria-label` and no `button`. The privacy band has the h2 "Nothing leaves your machine" and three h3s. The landing has the h2 "It lands where you need it". In Playwright without JavaScript, all six station titles and the three privacy points are visible. Below 860 px, every station shows its title above its illustration.
- [ ] **Step 2: Run them.** Expected: FAIL.
- [ ] **Step 3: Implement** the grid `minmax(0,1fr) 240px minmax(0,1fr)` and the `night` band. Below 860 px, the grid becomes a 56 px left gutter with nodes at 28 px. The demos follow the canvas's Feature illustration board, with agent logos.
- [ ] **Step 4: Run them, and `axe` with contrast on the home page.** Expected: PASS.
- [ ] **Step 5: Commit** `docs(site): add the stations, privacy band and landing`.

### Task W3.4: Cord geometry

**Files:**
- Create: `site/next/app/components/cord/path.ts`
- Test: `site/next/tests/cord-path.test.ts`

**Interfaces:**
- Produces:
  - `type Point = { x: number; y: number }`
  - `buildCordPath(points: Point[]): string`: `M x0 y0`, then for each pair `C a.x (a.y+m) b.x (b.y−m) b.x b.y` with `m = (b.y − a.y) / 2`, numbers rounded to one decimal.
  - `type PathLike = { getTotalLength(): number; getPointAtLength(s: number): Point }`
  - `lengthAtHeight(path: PathLike, y: number): number`: binary search, 24 steps, for the largest `s` whose point lies above `y`. It clamps to `0` and to the total length.
  - `AGENT_SEQUENCE: readonly LogoId[] = ["claude", "codex", "cursor", "opencode", "antigravity", "copilot", "claude"]`
  - `logoAfter(stationsPassed: number): LogoId`, clamped to the sequence.
  - `stationsPassed(stationYs: number[], dotY: number): number` counts stations with `y <= dotY + 2`.

- [ ] **Step 1: Write the failing tests:**
  - `buildCordPath([{x:0,y:0},{x:100,y:200}])` returns `"M0.0 0.0 C0.0 100.0 100.0 100.0 100.0 200.0"`.
  - `lengthAtHeight` on a straight vertical fake path of length 1000 returns 550 ± 0.1 for `y = 550`, 0 for `y = -5` and 1000 for `y = 5000`.
  - `logoAfter(0)` is `"claude"`, `logoAfter(2)` is `"cursor"`, and `logoAfter(9)` is `"claude"`.
  - `stationsPassed([100, 300, 500], 301)` is 2.
- [ ] **Step 2: Run them.** Expected: FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run them.** Expected: PASS.
- [ ] **Step 5: Commit** `build(site): add the cord geometry`.

### Task W3.5: The scrolling cord

**Files:**
- Create: `site/next/app/components/cord/Cord.tsx`, `site/next/app/components/cord/Glow.tsx`
- Modify: `site/next/app/routes/home.tsx`, `site/next/app/styles.css` (the glow layer, the `.passed` station style, the pop)
- Test: `site/next/e2e/cord.spec.ts`

**Interfaces:**
- Consumes: `HomeAnchors` (W3.3), and `buildCordPath`, `lengthAtHeight`, `stationsPassed` and `logoAfter` (W3.4).
- Produces: `<Cord anchors={HomeAnchors} root={HTMLElement | null} />`, rendered only after mount. It exposes `data-cord-ready="true"` on its SVG once measured, and `data-logo="<LogoId>"` on the dot, for the tests.

- [ ] **Step 1: Write the failing tests** (Playwright, desktop 1440×900 unless stated):
  - `cord passes through every station`: once `data-cord-ready` is set and after `document.fonts.ready`, the distance from each station node's centre to the nearest path point (sampled every 2 px with `getPointAtLength`) is under 1.5 px. *(Review Focus 1)*
  - `cord follows a resize`: resize to 1100×900 halfway down, wait two frames, and the same assertion holds. *(Review Focus 2)*
  - `dot follows the scroll`: at several scroll positions, the dot's centre y equals `scrollY + 0.55 × innerHeight` (relative to the page root) ± 2 px.
  - `logo changes at each station`: scrolling to just past each station's node gives `data-logo` values in the order of `AGENT_SEQUENCE`, and the station has the class `passed`.
  - `landing partway down`: `goto("/tether-ai/#privacy")`, and without scrolling, the dot's y lies within the privacy section's box. *(Review Focus 3)*
  - `no scroll room`: with a 1440×8000 viewport, the dot rests on the ring and the travelled stroke's `stroke-dashoffset` is 0.
  - `reduced motion`: the dot has no `transition` during a logo change.
  - `phone`: at 390×844, every station node's centre lies within 30 px of the left edge and on the path.
- [ ] **Step 2: Run them.** Expected: FAIL.
- [ ] **Step 3: Implement** as SDD section 6.2 says:
  - Measure the anchors' centres on mount, on `ResizeObserver(root)`, on window resize, after `document.fonts.ready` and after the screenshot's `load`.
  - Draw the track `#CDD4DE` at 2 px, then the travelled `ink` stroke at 4 px with round caps, dash-array `L L` and offset `L − s`.
  - In the privacy band, draw the clipped copies: track `#2A3548`, travelled white.
  - On scroll (passive, one `requestAnimationFrame`), write the offset, the dot's `transform`, `--q = s / L` on the root and the `passed` classes directly through refs. Change React state only when the logo changes.
  - The pop scales the dot to 1.22 for 240 ms, and is skipped under reduced motion.
  - `Glow` is a fixed, full-screen layer behind the page with the two radial gradients driven by `--q`: blue at `calc(12% + 70% * q)` 0%, opacity `0.24 − 0.17q`; mint at `calc(88% − 70% * q)` 100%, opacity `0.05 + 0.22q`. Both are 70% radius fades over `linear-gradient(#F6F7F9, #F1F4F8)`.
  - Layers: cord at `z-index: 1`; content, band and dot at 2. Both the cord and the dot are `aria-hidden`.
- [ ] **Step 4: Run `e2e`, then check the home page's JavaScript size** in the build output. Expected: PASS, and under 150 KB compressed.
- [ ] **Step 5: Commit** `docs(site): add the scrolling cord`.

## Tier W4 · Docs shell

### Task W4.1: Docs layout

**Files:**
- Create: `site/next/app/components/docs/DocPage.tsx`, `Sidebar.tsx`, `Toc.tsx`, `PrevNext.tsx`, `DocsMenu.tsx` (a Radix dialog), `site/next/app/routes/docs/layout.tsx`
- Modify: `site/next/app/routes.ts` (docs routes nested under the layout)
- Test: `site/next/tests/docs-layout.test.tsx`, `site/next/tests/docs-toc.test.tsx`, `site/next/e2e/docs.spec.ts`

**Interfaces:**
- Consumes: `docsNav`, `prevNext` and `page` (W1.4).
- Produces: `<DocPage id={string} toc={…}>{children}</DocPage>`. It renders the h1 from `page(id).title`, the main column with `data-pagefind-body`, the previous and next links, and "Edit this page on GitHub" to `https://github.com/tether-org-ai/tether-ai/blob/main/site/app/<file>`. The `toc` mechanism is the builder's choice (SDD section 12), as long as the test below holds.

- [ ] **Step 1: Write the failing tests.** The sidebar lists every `docsNav()` page, and the current one has `aria-current="page"`. Previous and next match `prevNext`. `docs-toc.test.tsx` renders **every** docs page in the registry and asserts that the "On this page" entries equal its h2 and h3 ids and texts, in order. In Playwright: at 1440 px the three columns show; at 390 px, "Docs menu" opens a dialog with focus trapped, and Escape closes it; without JavaScript, the sidebar and the previous and next links are present.
- [ ] **Step 2: Run them.** Expected: FAIL.
- [ ] **Step 3: Implement.** Fonts get size-matched fallbacks (`size-adjust` on a local fallback face), so text doesn't shift when Plex loads. The centre column is at most `68ch`. The current page's sidebar marker is a 6 px `blue` node on a 1 px `line` rail, plus bold text.
- [ ] **Step 4: Run them, and `axe` with contrast on `/docs/`.** Expected: PASS.
- [ ] **Step 5: Commit** `docs(site): add the docs layout`.

### Task W4.2: Page building blocks

**Files:**
- Create: `site/next/app/components/docs/blocks.tsx` (`Section`, `Code`, `Kbd`, `Path`, `Steps`, `Note`, `Table`), `CodeBlock.tsx`, `FileTree.tsx`, `Screen.tsx`
- Test: `site/next/tests/blocks.test.tsx`

**Interfaces:**
- Produces:
  - `<Section id title level={2 | 3}>`, with a heading anchor link labelled "Link to this section".
  - `<CodeBlock code lang?>`, with a "Copy" button that changes to "Copied" for 2 s.
  - `<Steps>` renders an `ol`.
  - `<Note>` is an `aside` with the accessible name "Note".
  - `<FileTree entries={{ name: string; note?: string; children?: … }[]}>`
  - `<Screen src alt width height>`

- [ ] **Step 1: Write the failing tests.** Copy writes the code to `navigator.clipboard` and shows "Copied". The anchor link points to `#id`. `Steps` is an ordered list. `axe` passes on a page that uses every block.
- [ ] **Step 2: Run them.** Expected: FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run them.** Expected: PASS.
- [ ] **Step 5: Commit** `docs(site): add the docs building blocks`.

### Task W4.3: Search

**Files:**
- Create: `site/next/app/components/docs/SearchDialog.tsx`
- Modify: `site/next/scripts/assemble.mjs` (run Pagefind on `outDir`; add `pagefind` as a dev dependency), `site/next/scripts/check-dist.mjs` (`pagefind/` now required by default), docs header
- Test: `site/next/e2e/search.spec.ts`

- [ ] **Step 1: Write the failing tests.** `Ctrl+K` (and `Meta+K`) opens the dialog with focus in the input. Typing "flaky" or another word from a docs page lists that page, with the match highlighted in a `mark`. Arrow keys and Enter open a result. Escape closes. The home page is not in the results. No request leaves `127.0.0.1` (a `page.on("request")` assertion).
- [ ] **Step 2: Run them.** Expected: FAIL.
- [ ] **Step 3: Implement.** Import `/tether-ai/pagefind/pagefind.js` dynamically on first open. In `dev`, where there is no index, show "Search works in the built site. Run pnpm build first."
- [ ] **Step 4: Run `build`, `check` and `e2e`.** Expected: PASS.
- [ ] **Step 5: Commit** `docs(site): add docs search`.

## Tier W5 · Content

Each task adds its pages to the registry, writes them with the W4.2 blocks, and passes `test` (the "On this page" test covers every new page), `build`, `check` and `e2e`. The commit type is `docs(site):`. Facts come from the sources named. They are rewritten for users, never copied, and every claim must match the SRS. Writes are described as available, since the site describes the full app.

| ID | Task | Pages (ids) | Sources | Done when |
|---|---|---|---|---|
| W5.1 | [ ] Docs home and getting started | `docs`, `install` (`uvx tether-hub`, Docker, the Compose file; no download buttons), `first-run`, `tour` | `quick-start.md`, SRS FR-AUTH and FR-ACC, SDD 13.2 | the four pages built; install commands copied from `quick-start.md` |
| W5.2 | [ ] Guides | `find-sessions`, `read-sessions`, `move-sessions`, `prune-and-fork`, `share-sessions`, `skills`, `mcp-servers`, `accounts`, `undo`, `docker`, `sign-in` | SRS FR-SES (search, viewer, transfer, prune and fork), FR-SHR, FR-SKL, FR-MCP, FR-ACC, FR-SAFE, FR-AUTH; SDD 7 to 13 | eleven pages; each names the screen and the CLI command |
| W5.3 | [ ] Agents: fill `agents.ts`, then the overview and one page per agent | `agents`, `agent-claude` … `agent-copilot` (9) | `formats/*.md`, SDD 5.4 to 5.8 | folders for Linux, macOS and Windows filled for all nine; files never opened listed per agent |
| W5.4 | [ ] Concepts | `safe-changes`, `one-format`, `the-index` | SDD 1.2, 6, 7, 8 | three pages |
| W5.5 | [ ] Reference | `cli`, `configuration`, `data-folder`, `tether-file`, `uir`, `faq` | SDD 12, 14, 9.5, 6.1; `faq.md` | six pages; every CLI command of SDD 12.1 listed |
| W5.6 | [ ] Contributing | `contributing`, `adapters`, `website` (how to add a page to the registry) | handbook, `adapter-guide.md`, this map | three pages; links to the design records on GitHub |
| W5.7 | [ ] Privacy page | `privacy` | SRS NFR-SEC and NFR-PRIV, SDD 11.2 | the page built; it says the website itself has no analytics or cookies |
| W5.8 | [ ] Content pass | all pages | the SRS | 🧑 the maintainer reads the site, and every correction is made |

## Tier W6 · Switch-over and first publish

Each task here touches files outside `site/` and starts only with the maintainer's approval. The switch is **one commit**, so the first merge into `main` after it is the first publish.

| ID | Task | Owner | Done when |
|---|---|---|---|
| W6.1 | [ ] 🧑 Approve the edits of SDD section 11.2: `.github/actions/build-site/action.yml`, `.github/workflows/docs.yml`, `.github/workflows/publish.yml`, `tests/test_workflows.py`, `docs/SDD.md`, `docs/engineering-handbook.md` | 🧑 | approval given in chat |
| W6.2 | [ ] The switch commit (`ci: switch the website to the React site`): move `site/next/*` to `site/`; delete the Astro files, `scripts/sync-docs.mjs` and its test; update the build action (install, `test`, `build`, `check`, install Chromium, `e2e`, upload `site/dist`); `docs.yml` builds on pull requests that change `site/**` and publishes on pushes to `main` that change `site/**` and on a manual run; remove the `site` and `pages` jobs from `publish.yml`; update `tests/test_workflows.py` | 🤖 | `pytest tests/test_workflows.py` passes; the action runs green on the pull request |
| W6.3 | [ ] Replace ADR-13 in `docs/SDD.md` and rewrite section 11 of `docs/engineering-handbook.md` (`docs: describe the React website and its publishing`) | 🤖 | both say what SDD section 11 of this document says |
| W6.4 | [ ] 🧑 Merge into `main` with the next phase pull request, and check the live site: home cord, a docs page, search, the 404, a link preview | 🧑 | the site is live at `https://tether-org-ai.github.io/tether-ai/` |
| W6.5 | [ ] Regenerate the hero screenshot at 2× from the app's parity demo data with a fixed clock, and update `START_ROW` | 🤖 | the screenshot is sharp on a 2× screen; the cord test passes |
