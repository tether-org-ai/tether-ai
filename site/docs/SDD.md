# SDD: the Tether.ai website

Dec 17, 2026 · @mirage_14_48 · revised Dec 17, 2026 (changelog link and install page decided, section 13)

This document describes how to build the new Tether.ai website in `site/`: a React site with hand-written pages that replaces the Astro Starlight site. The look was settled first, on the "Tether.ai landing page" design canvas. The canvas is the visual reference for the home page, and this document turns it into code. The app's own design records stay in `docs/` (SRS, SDD, formats). The website takes its facts from them but does not import them.

## 1. Intent

The current site is Starlight showing our Markdown design records. It reads like a generic docs template and tells a new visitor little about what Tether.ai is. The new site has three jobs:

1. **Say what Tether.ai is in one look.** A visitor who uses two or more coding agents should understand, without scrolling far, that Tether.ai puts all their agents' sessions in one place on their own machine and lets them move a session from one agent to another.
2. **Give the product a brand.** The cord in the logo, a session moving from one agent to another, becomes the shape of the home page: one cord runs from top to bottom, and a dot carrying an agent logo follows the reader's scroll.
3. **Document the whole app.** Every feature, every agent and every file the app reads or writes gets a hand-written page, so users and contributors don't have to read the SRS.

### 1.1 Goals

| Goal | How the design meets it |
| --- | --- |
| A home page with its own identity | The scrolling cord with stations, the agent logo band and the real Sessions screen, drawn to the canvas (section 6) |
| Pages that work without JavaScript, for search engines and link previews | Every URL is rendered to HTML at build time by React Router (section 3) |
| Docs that are easy to read and to find | Hand-written pages in four kinds (getting started, guides, concepts, reference), a sidebar, "On this page" and local search (section 7) |
| The site lives by the product's privacy promise | No analytics, no cookies, and no request to any other site: fonts, logos and search all ship with the site (section 9) |
| Accessible | WCAG 2.1 AA, keyboard reachable, reduced motion respected, checked by `axe` in tests (section 9) |
| Publishes on its own schedule | GitHub Pages publishes on each merge into `main` that changes `site/`, not with app releases (section 11) |

### 1.2 Non-goals

- **No Markdown and no content pulled from `docs/`.** Every page is a React component written by hand.
- **No server.** GitHub Pages serves files only. Nothing on the site needs a backend.
- **A light theme and a dark theme.** The site has both. The app has one light theme with dark panels; the site's light theme matches it, and the privacy section is its one dark band.
- **No downloads, pricing or sign-up.** The app is not offered commercially. The calls to action are "Read the docs" and "View on GitHub".
- **No versioned docs.** The site describes the whole app as if fully released, the way it will be. There is one version of every page.

### 1.3 Anti-goals: what makes this a failure even if it works

- It looks like a template: an all-caps label above every heading, a grid of identical rounded cards, gradient washes, arrows on buttons.
- It makes a request to any other site (Google Fonts, an analytics script, a CDN), which contradicts "Nothing leaves your machine".
- The cord gets in the way of reading: it crosses text, jitters while scrolling, or moves when nobody is scrolling.
- An agent logo appears without its name, or the site suggests it is affiliated with an agent's maker.
- A docs page states something the app does not do, or contradicts the SRS.

## 2. Approaches

GitHub Pages serves only files under `https://tether-org-ai.github.io/tether-ai/`. A plain React app there sends an empty page to search engines and link previews, and refreshing a deep link returns a 404 unless the site works around it. So every page needs to exist as an HTML file at build time.

| Approach | Trade-off | Decision |
| --- | --- | --- |
| **React Router 8 in framework mode, `ssr: false` with build-time rendering** | The most proven way to write React pages as static HTML. The `basename` setting handles the `/tether-ai/` path, and rendered files are written under it. It is a different router from the app's TanStack Router | **Chosen** by the maintainer |
| TanStack Start with static rendering | Same router as the app. But Start is a full-stack framework, and the site would use only its build step | Not chosen |
| A plain Vite React app with no build-time rendering | Simplest, and closest to `web/`. Search engines and link previews see an empty page, and deep links need a 404 workaround | Rejected: weak for docs |
| Vite with our own rendering script | Full control, but the same idea as the first option with more code for us to maintain | Rejected |

## 3. Stack

| Concern | Choice | Reason |
| --- | --- | --- |
| Framework | React 19, TypeScript (strict), Vite 8 | Same as the app (`web/`) |
| Routing and build-time HTML | React Router 8 framework mode: `ssr: false`, `prerender: true`, `basename: "/tether-ai/"` | Every static route becomes an HTML file (section 2) |
| Styles | Tailwind CSS 4, with the brand tokens as `@theme` variables named as in `web/src/styles.css` | Same tool and token names as the app |
| Fonts | `@fontsource/ibm-plex-sans`, `-sans-condensed`, `-mono`, Latin subset only | Self-hosted: no request to Google Fonts |
| Dialogs | `@radix-ui/react-dialog` (search, the mobile docs menu) | Accessible focus trapping; the app already uses it |
| Docs search | Pagefind, run on the built HTML, with a search dialog of our own | Search runs in the visitor's browser, with no external service |
| Unit tests | Vitest and Testing Library, `axe-core` on rendered components | Same as the app |
| Browser tests | Playwright (Chromium) against the built site, served under `/tether-ai/` | Checks the cord, the logo swaps, `axe` with contrast, and mobile |
| Package manager | pnpm, version pinned in `site/package.json` as the app does | Same as the app |

Versions to start from (checked Dec 17, 2026): `react-router` and `@react-router/dev` 8.5, Vite 8.4, React 19.3, Tailwind 4.3. React Router 8 needs Node 22.22 or later. CI uses Node 24. Imports come from `react-router` and `react-router/dom`. There is no `react-router-dom`.

### 3.1 Build output and the `/tether-ai/` path

- `react-router.config.ts` sets `ssr: false`, `prerender: true` and `basename: "/tether-ai/"`. `vite.config.ts` sets `base: "/tether-ai/"`, so asset URLs carry the path too.
- React Router writes rendered pages under `build/client/tether-ai/…`, while Vite's assets stay in `build/client/assets/`. That layout suits a server rooted at `/`. GitHub Pages instead serves the uploaded folder **as** `/tether-ai/`. So a post-build step, `scripts/assemble.mjs`, builds `site/dist/` as the Pages root:
  - It copies `build/client/tether-ai/**`, `build/client/assets/` and the files from `public/` into `dist/`.
  - It writes `dist/404.html` from React Router's SPA fallback (`build/client/index.html`), which can start the router at any address.
  - It runs Pagefind on `dist/` and writes `dist/sitemap.xml` from the route list.
  - The first task of the implementation map checks this layout on a two-page skeleton before any real page is written.
- **The 404 page.** A catch-all route `*` renders the not-found page. The fallback's `HydrateFallback` shows the same content, so it reads without JavaScript too. A rendered `/404/` page is not used: the router would hydrate it at an address it was not rendered for.
- **URLs end in `/`.** Pages serves `docs/install/index.html` at `/tether-ai/docs/install/` and redirects the address without the slash. Every internal link is written with the trailing slash, so it never goes through a redirect. Links are built with a helper from the route registry, never typed by hand (section 7.2).

## 4. Brand and tokens

The tokens come from the app's design system and the canvas.

| Token | Value | Use |
| --- | --- | --- |
| `ink` | `#141C27` | Text, the travelled cord, primary buttons |
| `page` | `#F6F7F9` | Page background (under the scroll gradient) |
| `surface` | `#FFFFFF` | Panels, screenshots, demos, footer |
| `line` | `#DCE1E8` | Borders; `#CDD4DE` for the cord's track and outlined buttons |
| `quiet` | `#566070` | Secondary text; `#4A5567` for body copy on the home page |
| `night` | `#101722` | The privacy band; `#2A3548` for its lines and the cord's track there |
| `blue` | `#4F7DF3` | The cord's start node, the scroll gradient's first glow |
| `mint` | `#35D0C0` | The landing ring, passed stations, the gradient's last glow |
| `focus` | `#3D63DD` | Focus rings and links |
| `match` | `#FFE08A` | Search highlights |

The table is the light theme. The dark theme has the same names with these values: `ink` `#E8EDF5`, `page` `#0E141D`, `surface` `#151D29`, `line` `#243044`, `track` `#3A4860`, `quiet` `#9AA7BA`, body `#B4BFD0`, `night` `#080D14`, `blue` `#6C95FF`, `focus` `#8DB0FF`. The rotating word uses `word-a`, `word-b` and `word-c` (blue, teal and violet, lighter in dark mode). Components use only the token names, never a colour literal.

- **Type.** IBM Plex Sans Condensed 600 for titles (home h1 `clamp(54px, 7vw, 96px)` at line-height 0.95; h2 `clamp(40px, 5vw, 60px)`; station titles 36 px). IBM Plex Sans 400/500/600 for text (19 px lead, 17 to 18 px body on the home page, 16 px body in docs at line-height 1.65). IBM Plex Mono for commands, paths and file names only, never for labels.
- **Measure.** Body text stays under 72 characters a line (`max-width: 68ch` in docs, 420 to 500 px on the home page).
- **Shape.** Radii follow hierarchy, not one value: 22 px for the large panels, 18 px for the screenshot frame, 12 px for buttons and inputs, 999 px for the agent pills. There are no shadows, as in the app.
- **Voice.** Sentence case everywhere, plain verbs, no all-caps labels, no arrows on buttons, no middle-dot meta strings. A button says what happens: "Read the docs", "View on GitHub", "Copy".
- **Logos.** The Tether.ai lockups and marks come from `docs/design/brand/logo/svg/`. The agent marks come from `docs/design/brand/*.svg` and are drawn inline by `AgentLogo` (section 8). An agent logo is always shown with the agent's name. The footer carries the non-affiliation notice.

## 5. Information architecture

All routes live under `/tether-ai/`. The table lists them without that prefix.

| Route | Page | Kind |
| --- | --- | --- |
| `/` | Home | Landing (section 6) |
| `/privacy/` | Privacy: what the app reads, what it sends and who can open it | Standalone |
| `/docs/` | Docs home: what Tether.ai is, where to start, the agents table | Docs |
| `/docs/install/`, `/docs/first-run/`, `/docs/tour/` | Getting started: install with `uv tool install tether-hub`, pip or Docker, create the admin and name the profiles, a tour of the screens | Docs: getting started |
| `/docs/guides/find-sessions/` | Search and filters | Docs: guide |
| `/docs/guides/read-sessions/` | The session viewer: tool calls, thinking, images, branches | Docs: guide |
| `/docs/guides/move-sessions/` | Send a session to another agent or account (raw and handoff) and resume it | Docs: guide |
| `/docs/guides/prune-and-fork/` | Trim a long session and save it as a fork | Docs: guide |
| `/docs/guides/share-sessions/` | Export and open `.tether` files, and the secrets check | Docs: guide |
| `/docs/guides/skills/` | The skills matrix: compare, copy, edit | Docs: guide |
| `/docs/guides/mcp-servers/` | The MCP matrix (beta): compare, masked secrets; copy and edit from the terminal | Docs: guide |
| `/docs/guides/accounts/` | Profiles: find, add, rename, read-only agents | Docs: guide |
| `/docs/guides/undo/` | History and trash: undo a change, restore a deleted item | Docs: guide |
| `/docs/guides/docker/` | Run with Docker and Compose | Docs: guide |
| `/docs/guides/sign-in/` | The admin account, passwords, signing out everywhere, other machines on the network | Docs: guide |
| `/docs/agents/` and one page per agent: `claude/`, `codex/`, `cursor/`, `cursor-cli/`, `opencode/`, `antigravity/`, `antigravity-cli/`, `copilot-cli/`, `copilot/` | Where each agent keeps its data, what Tether.ai reads and can change, how to resume, known limits | Docs: agents |
| `/docs/concepts/safe-changes/` | Plan, snapshot, apply, verify, undo | Docs: concept |
| `/docs/concepts/one-format/` | Why every agent reads the same way (the UIR) | Docs: concept |
| `/docs/concepts/the-index/` | The index is a cache; what survives a rebuild | Docs: concept |
| `/docs/reference/cli/`, `configuration/`, `data-folder/`, `tether-file/`, `uir/`, `faq/` | Commands, settings and environment variables, `~/.tether/`, the `.tether` format, the UIR schema, questions | Docs: reference |
| `/docs/contributing/`, `/docs/contributing/adapters/`, `/docs/contributing/website/` | Development setup, writing an adapter, working on this site; links to the design records on GitHub | Docs: contributing |
| any other address | Not found, served from `404.html` | Standalone |

**Where the facts come from.** Each page is written from the matching parts of `docs/SRS.md`, `docs/SDD.md`, `docs/formats/`, `docs/quick-start.md`, `docs/faq.md` and `docs/adapter-guide.md`, rewritten for users. The register stays plain and user-facing: "secrets are masked before you share", not "values matching the redaction rules are replaced". The site says nothing about login files, by the maintainer's decision. The agents pages share one data file (section 7.3) so paths and commands are written once.

## 6. The home page

The canvas "Tether.ai landing page" (boards Landing page, Feature illustration and Agent logo) is the reference. The sections, from top to bottom:

1. **Header.** Lockup, then the links Features, Install, Privacy, Docs and Changelog (to GitHub Releases), a dark/light switch and the GitHub button with its mark and star count (top right). Below 768 px the links move into a menu button. The header stays at the top of every page: clear at first, then with a background and a line once the page scrolls under it. Headings and controls carry a scroll margin of its height, so links to a section stop below it. A "Skip to content" link comes first.
2. **Hero.** The h1 "Manage {sessions | MCPs | Skills} for the agent you like", then "in one place". The word in braces changes every two seconds, each with its own icon and colour (blue, teal, violet; lighter in dark mode), in one grid cell so the width never moves; it stops while the pointer is on the title or focus is in the hero, and stays on "sessions" under reduced motion. Beside it the lead paragraph, the buttons Install, Read the docs and View on GitHub, and the line "Open source under the MIT license. Runs on Linux, macOS and Windows." Below them, centred and at most 880 px wide, the real Sessions screen in a quiet browser frame with the address `127.0.0.1:8765/sessions` and its caption. The cord starts at a blue node on the middle of the screen's lower edge.
3. **Agent band.** The line "Works with the most popular coding agents" on a pill that sits on the cord, then all nine agents as logos with their names, moving right to left in a loop, with no strip or pills and faded edges. It pauses on hover and focus.
4. **Stations.** Six stations alternating right, left, right, and so on, each with a title, a short paragraph and a live HTML illustration (`FeatureDemo`), in this order: continue a session in another agent, send a session to a teammate, find any conversation, read them all the same way, compare skills and MCP servers (beta), undo any change. The section's heading, "What Tether.ai does", is for screen readers only. Agent names in the text carry their logos. A station's node glows while the pointer or focus is in its row.
5. **It doesn't run your agents.** A brief message after the stations, so nobody takes Tether.ai for a front end that launches agents: a smaller heading, two short sentences and three points of a few words. It names no other product; the FAQ answers "Is Tether.ai like T3 Code?" instead.
6. **Privacy band** (dark). "Nothing leaves your machine", with three points: no cloud and no tracking, secrets stay hidden, a snapshot before every change. The cord crosses it in white, in the centre gutter.
7. **Landing.** The mint ring where the cord ends, "It lands where you need it", and two buttons.
8. **Install** (`#install`). "Install Tether.ai": tabs for uv, pip and Docker and for Linux, macOS and Windows (the system is guessed from the browser), numbered steps with a copy button on each command, the MIT line and a link to the install guide.
9. **Questions people ask** (`#faq`). The last section before the footer: four small boxes in two columns, in this order: does it do the same thing as T3 Code, which agents it works with, does anything leave my machine, does it cost anything. A link "More answers in the docs" sits beside the heading. Where there is a pointer, a box is small and shows its question and a plus; while the pointer or keyboard focus is on it, the box grows downwards over what is below it, glows like a station card, and unveils the answer. Its slot never changes size, so the page does not move, and the section leaves room below for the bottom boxes to grow into. Where there is no hover, as on a phone, every box is open. The answer is always real text in the page. The T3 Code answer says only what each product is (a front end for running agents; manages what agents leave on the computer) and claims nothing about what the other lacks.
10. **Footer.** Lockup, link columns (Product, Docs, Project, with the MIT license) and the non-affiliation notice.

**Beta.** Skills and MCP servers are a read-only beta in the app, so the site says so with one label (`BetaBadge`, *تجريبي* in Arabic): on their station, their two guides (title and sidebar) and their part of the tour. The hero title carries no label; the text beside it says it. `beta: true` on a station or a page in the site map adds it. No text promises a change on those screens; the guides give the terminal commands that make them.

**Themes.** Every colour is a CSS variable (`--c-*`), light by default and dark under `[data-theme="dark"]`. One button in the header shows the other theme. Until it is used the page follows the operating system and changes with it while the page is open; a click shows the other theme and saves it (`localStorage`, key `tether-theme`), and a click that lands on the theme the system has saves nothing, so the page goes back to following the system. A script in the head sets the theme from the saved choice or the system setting before the first paint, so the page never flashes, and the button reads the system again when it loads. The agent marks drawn in black use the theme's ink. Axe with contrast runs in both themes.

**Languages.** English and Arabic. The language button, beside the theme button, is a link to the same page in the other language, named in that language ("العربية", "English"; a globe icon with that name on a phone), and it saves the choice (`tether-lang`). Arabic pages live under `/ar/` and are prerendered like the English ones, with `lang="ar"`, `dir="rtl"`, `hreflang` links between the two and an `og:locale`. Only the pages in `TRANSLATED` (`app/i18n/locale.ts`) have an Arabic twin: the home page, the privacy page and every documentation page except the contributor pages (`/docs/contributing/…`), which stay in English for people who write code. A docs page has its own page file under `app/routes/docs-ar/`, at the same place as the English one (`routes/docs/guides/undo.tsx` is `routes/docs-ar/guides/undo.tsx`), with the same section ids so that a link to `#section` works in both languages; its title and description are in `app/i18n/docs-ar.ts`, and the nine agent pages share one file that reads the sentences in `app/content/agents-ar.ts`. The sidebar, search, "on this page", previous and next, copy buttons and screenshots read their words from the messages. In Arabic the sidebar lists the pages with their Arabic titles, the contributor pages in English, and previous and next skip them. From a page with no twin the button goes to the Arabic home page, and links in an Arabic page go to the Arabic twin where there is one and to the English page where there is not. A visitor who chose Arabic is taken to the Arabic twin when they open an English page that has one; this happens once, when the site is opened. The words outside the documentation pages live in `app/i18n/en.ts` and `ar.ts`, typed by `messages.ts`, so a line missing from either fails the build. Arabic is Modern Standard Arabic. Product, agent and file names, commands and addresses stay in Latin letters, and what shows the app (the Sessions screenshot, the feature illustrations, the code blocks) stays left to right. A session is a *محادثة* in Arabic. The names of the app's own buttons and screens (Send to another agent, History and trash) stay in English, marked `lang="en"`, because the app has no Arabic interface; commands, paths and keys are `dir="ltr"` islands, and `.tether` in a plain sentence is wrapped in a bidirectional isolate so its dot stays in front. The font is IBM Plex Sans Arabic, self-hosted, with taller lines for headings. The layout mirrors: logical CSS properties, the cord and its stations on the other side, the gutter on the right on a phone. The plan and what is left are in `docs/implementation-map-i18n.md`.

**Star count.** `scripts/fetch-stars.mjs` reads the repository's stars from GitHub when the site is built and writes `app/content/stars.json`; if GitHub cannot be reached it keeps the last count. A visitor's browser never contacts GitHub, so the site still makes no request to any other origin. The count is as of the last publish.

### 6.1 Layout

Content is 1200 px wide with 40 px side padding. The stations and the privacy band use a three-column grid, `minmax(0,1fr) 240px minmax(0,1fr)`. The cord runs in the centre gutter, so it never crosses text. A station on the right puts its node at 216 px within the gutter, and one on the left at 24 px, so the cord swings visibly between them. Text beside the cord aligns towards it: right-aligned in the left column, left-aligned in the right column.

```text
 ┌───────────────────────── header ─────────────────────────┐
 │ One cord through all            │ lead, buttons, licence │
 │ your coding agents              │                        │
 │ ●──┌──────── Sessions screen (browser frame) ──────────┐ │
 │    └───────────────────────────────────────────────────┘ │
 ├──────────── agent band (scrolls sideways) ───────────────┤
 │    title + text                        ●   [demo]        │
 │    [demo]                           ●       title + text │
 │    …                                                     │
 │    It doesn't run your agents, in brief                  │
 ├─────────── privacy band (dark), cord in white ───────────┤
 │                            ◯                             │
 │                It lands where you need it                │
 └───────────────────────── footer ─────────────────────────┘
```

Below 860 px, the grid becomes a 56 px gutter on the left plus one column. The cord runs down the left edge, and each station shows its text, then its illustration. The hero stacks: headline, text, then the screen.

### 6.2 The cord

The cord is one SVG path from the start node to the ring. It is drawn over the whole page, behind the content.

- **Anchors.** The component measures these elements' centres relative to the page root: the start node, the gutter above the first station, the six station nodes, the gutter beside "It doesn't run your agents", the top and bottom of the privacy gutter, and the ring. Each element gets a callback ref.
- **Path.** Each pair of anchors `a`, `b` is joined by a cubic curve with vertical tangents, `C a.x (a.y+m), b.x (b.y−m), b.x b.y` with `m = (b.y − a.y) / 2`. This is a pure function, `buildCordPath(points)`, tested on its own.
- **Strokes.** A 2 px track in `#CDD4DE` shows the whole route. The travelled part is a 4 px round-capped `ink` stroke with `stroke-dasharray: L L` and `stroke-dashoffset: L − s`, where `L` is the path length and `s` is the dot's distance along it. Inside the privacy band, a clip path (a rectangle measured from that section) draws a `#2A3548` track and a white travelled stroke instead.
- **The dot.** A 46 px white circle with a 2 px `ink` border holds a 22 px agent logo. Its position is the point on the cord whose height is 55% down the viewport. The component samples its own curves into a table once per measurement (`sampleCord`), and a binary search in that table finds the point (`atHeight`), because reading points off an SVG path costs a fraction of a millisecond each. It works because the cord always moves downwards. On a tall screen, where the ring is still below that line at full scroll, the line moves down over the last screen so the dot reaches the ring. If the page cannot scroll, the dot rests on the ring and the cord is drawn in full.
- **Stations.** A station's node turns mint with an `ink` border once the dot has passed it. The logo changes at each station, in this order: Claude, Codex, Cursor, OpenCode, Antigravity, Copilot, then Claude again after the last station. On a change, the dot grows to 1.22 times its size for 240 ms, a short pop.
- **Background.** Two soft glows over the `page` colour follow the reader's progress `q` (0 to 1). A blue glow starts at the top left and moves right as it fades (x from 12% to 82%, opacity 0.24 to 0.07). A mint glow grows from the bottom right towards the left (x from 88% to 18%, opacity 0.05 to 0.27). They are drawn on a fixed, full-screen layer behind the page (not `background-attachment: fixed`, which stutters on iOS), driven by one CSS variable `--q`.
- **Layers.** Cord SVG at `z-index: 1`. Content blocks, the band and the dot at `z-index: 2`, so the cord and the dot pass under the band and behind panels. Both the cord and the dot are `aria-hidden`.

**Performance.** Scrolling must not re-render React. The scroll handler is passive and throttled to one `requestAnimationFrame`. Each frame writes `stroke-dashoffset`, the dot's `transform`, `--q` and the station classes straight to the DOM through refs. React state changes only when the logo changes. Measuring happens on mount, on `ResizeObserver` for the page root, on window resize, after `document.fonts.ready` and after the screenshot loads. Nothing is measured on scroll.

**Without JavaScript and before hydration.** The rendered HTML has no cord and no dot. The page reads completely without them, and the stations' nodes show in their resting state.

**Reduced motion.** The cord and the dot still follow the scroll, because that motion answers the reader's own action. The pop and every transition are off, and the agent band stops scrolling and wraps into a static row.

### 6.3 Agent band

Logos at 28 px with their names in a list drawn twice and moved by half its width, 48 s a loop, right to left. The edges fade out with a mask. Under `prefers-reduced-motion` it shows one wrapped static row. The caption pill carries `data-on-cord`, which the text-crossing test skips, because the cord passes behind its opaque background.

### 6.4 Feature illustrations

`FeatureDemo` draws six small mockups of the app in HTML, each on a white panel: search results, the viewer, a move from Claude Code to Codex, the MCP matrix, a `.tether` file, the undo list. They carry agent logos where the app does. They are illustrations, not controls: each is a `figure` with an `aria-label` that says what it shows, its insides are `aria-hidden`, and there are no real buttons inside (button-shaped spans only).

### 6.5 The Sessions screen

The hero image is the app's Sessions screen as WebP with a PNG fallback, `width` and `height` set, `fetchpriority="high"`, and alt text that says what it shows. The first version uses the screenshot the maintainer provided (1183×663 once the version banner was cut out, so 1×). Later it is regenerated at 2× from the app's parity demo data, with a fixed clock, so it can be refreshed when the screen changes. The start node's position on the screen (the first row) is a percentage of the image height, kept next to the image so a new screenshot updates one number.

## 7. Documentation pages

### 7.1 Layout

- **Desktop (1200 px and wider).** A sidebar on the left, the page in a centre column of at most 68 characters, and "On this page" on the right.
- **Narrower.** The right column moves to the top of the page as a short list. Below 860 px, the sidebar becomes a "Docs menu" button that opens a Radix dialog.
- **Sidebar.** It lists the sections in order: Getting started, Guides, Agents, Concepts, Reference, Contributing. The current page is marked by a small blue node on a thin vertical line, echoing the cord, together with bold text and `aria-current="page"`.
- **Page footer.** Previous and next links (from the registry order) and "Edit this page on GitHub" (to the page's source file).
- **Search.** A box in the docs header and `Ctrl/⌘ K` open the search dialog. It loads Pagefind's script from `/tether-ai/pagefind/` only when first opened, shows results grouped by page with highlighted excerpts in `match` yellow, and works with the keyboard alone. Only the docs' main column carries `data-pagefind-body`, so the home page, headers, sidebars and footers stay out of the index.

The docs are quiet on purpose. The bold element of the site is the home page cord. Docs pages use the same type and colours, with no cord and no background glow.

### 7.2 The route registry

One typed file, `app/site-map.ts`, lists every page: path, file, title, description, section and order. It is the single source of:

- `app/routes.ts`, which maps each entry to `route(path, file)`, so a page cannot exist without an entry, and an entry cannot exist without a page;
- the sidebar, previous and next;
- each page's `meta` (title as "Page title | Tether.ai", description, canonical URL, Open Graph tags);
- `sitemap.xml`;
- `href(id)`, the only way internal links are built, which adds the trailing slash.

### 7.3 Writing a page

A page is a route module that renders `<DocPage>` with plain JSX and a small set of building blocks:

| Block | Use |
| --- | --- |
| `Section` (h2 or h3 with an anchor link) | Headings; the ids feed "On this page" |
| `CodeBlock` with a Copy button | Commands, config and JSON, in Plex Mono; no colour highlighting in the first version |
| `Code`, `Kbd`, `Path` | Inline code, keys and file paths |
| `Steps` | Numbered steps, only where the order matters (install, first run) |
| `Note` | One kind of aside, for something the reader must not miss; used sparingly |
| `Table` | Reference tables |
| `FileTree` | `~/.tether/` and agent folders |
| `AgentLogo` with a name | Wherever an agent is named in a table or heading |
| `Screen` | Screenshots of the app, with alt text |

`app/content/agents.ts` holds each agent's facts once: name, logo id, data folders per OS, what Tether.ai reads, what it can change, the resume command and known limits. The agents pages, the docs home table and the home band all read from it.

"On this page" must appear in the rendered HTML and match the page's headings. How it is collected (an explicit list per page or collection during rendering) is left to the builder. A unit test renders each page and fails if the list and the headings differ.

## 8. Components and files

```text
site/
├── docs/SDD.md                    # this document, later the implementation map
├── react-router.config.ts         # ssr: false, prerender: true, basename
├── vite.config.ts                 # base "/tether-ai/", Tailwind, React Router plugin
├── app/
│   ├── root.tsx                   # html shell, fonts, skip link, meta defaults, error boundary
│   ├── routes.ts                  # built from site-map.ts
│   ├── site-map.ts                # route registry (section 7.2)
│   ├── styles.css                 # Tailwind import, @theme tokens, @font-face via fontsource
│   ├── content/agents.ts          # agent facts (section 7.3)
│   ├── components/
│   │   ├── SiteHeader.tsx, SiteFooter.tsx
│   │   ├── AgentLogo.tsx          # inline SVG paths for the six marks, with size; always beside a name
│   │   ├── AgentBand.tsx
│   │   ├── cord/Cord.tsx          # overlay, measuring, rAF loop (section 6.2)
│   │   ├── cord/path.ts           # buildCordPath, sampleCord, atHeight (pure, unit-tested)
│   │   ├── Station.tsx, FeatureDemo.tsx, SessionsScreen.tsx
│   │   └── docs/                  # DocPage, Sidebar, Toc, PrevNext, SearchDialog, the blocks of 7.3
│   ├── routes/
│   │   ├── home.tsx, privacy.tsx, not-found.tsx
│   │   └── docs/…                 # one file per docs page, folders as in section 5
│   └── assets/                    # lockups, marks, the Sessions screenshot, og image
├── public/                        # favicon.svg, favicon.ico, apple-touch-icon.png, robots.txt
├── scripts/assemble.mjs           # dist/ for Pages, 404.html, Pagefind, sitemap (section 3.1)
├── scripts/check-dist.mjs         # the built-site checks (section 10)
├── tests/                         # Vitest unit and component tests
└── e2e/                           # Playwright tests
```

`AgentLogo` draws the marks inline (the canvas already holds each mark's path, viewBox and colour) so a logo costs no request and can be coloured for dark backgrounds. Agents that share a maker share a mark: Cursor and Cursor CLI, Antigravity and Antigravity CLI, Copilot CLI and Copilot.

## 9. Quality floor

- **Accessibility.** WCAG 2.1 AA. Visible focus on every control (a 2 px `focus` ring with offset). A skip link. One h1 per page and headings in order. Landmarks for header, nav, main and footer. Colour is never the only signal, which is why passed stations also change their border. `prefers-reduced-motion` handled as in section 6.2.
- **No outside requests.** No analytics, cookies, embeds, web fonts from a CDN or remote images. Links to GitHub and other sites are plain links. The built-site check enforces this (section 10).
- **Performance targets.** Home page JavaScript under 150 KB compressed. Docs pages work fully before hydration. The hero screenshot is the largest image and loads first. No layout shift from fonts (`font-display: swap` with size-matched fallbacks) or images (dimensions set).
- **Metadata.** Every page has a unique title and description, a canonical URL on `https://tether-org-ai.github.io/tether-ai/`, Open Graph tags with one shared 1200×630 image drawn from the brand, and `lang="en"`. `robots.txt` points to the sitemap.
- **Browsers.** The last two versions of Chrome, Edge, Firefox and Safari, desktop and mobile.

## 10. Testing

| Command | What it checks |
| --- | --- |
| `pnpm test` | Vitest. `buildCordPath`, `sampleCord` and `atHeight`; the registry (unique paths, every route has a file and a description, every page reachable from the sidebar, previous and next in order); every docs page renders with an "On this page" list that matches its headings; `axe` on each page component (contrast rule off in jsdom) |
| `pnpm build` | Type check, React Router build, then `assemble.mjs` |
| `pnpm check` | `check-dist.mjs` on `dist/`. Every internal `href` and `src` resolves to a built file. No `script`, `link`, `img`, `source` or `iframe` loads from another origin. Each HTML file has a title, a description, one h1 and `lang`. `404.html`, `sitemap.xml` and `pagefind/` exist, and the sitemap lists every page |
| `pnpm e2e` | Playwright on `dist/` served under `/tether-ai/`. The home page renders. Scrolling moves the dot down the cord, and the logo changes at each station in order. With the page unable to scroll (a tall viewport), the dot rests on the ring. With reduced motion, the band does not move. `axe` with contrast on the home page, a guide, an agent page and the 404. The skip link and the search dialog work with the keyboard. A 390 px wide run checks the cord on the left edge |

These replace the current `node --test` sync test and `starlight-links-validator`.

## 11. Build, publish and switch-over

### 11.1 Building beside the old site

The new site is built in `site/` while `site/` still holds the Starlight site, so a merge into `main` in the meantime never publishes a half-built site. In the switch commit, `site/*` moves up to `site/`, and the Astro files, `scripts/sync-docs.mjs` and its test are deleted. The CI changes below go in the same commit, so the first publish of the new site is the merge of that commit.

### 11.2 CI changes (outside `site/`, each needs the maintainer's approval)

| File | Change |
| --- | --- |
| `.github/actions/build-site/action.yml` | Install, `pnpm test`, `pnpm build`, `pnpm check`, then the Playwright run with Chromium, and upload `site/dist` as the Pages artifact. Drop the docs sync |
| `.github/workflows/docs.yml` | On a pull request that changes `site/**`, the action or the workflow: build and check only. On a push to `main` that changes `site/**`: build and publish to GitHub Pages. A manual run rebuilds `main` and publishes. The release-tag logic goes, and the trigger on `docs/**` goes |
| `.github/workflows/publish.yml` | Remove the `site` and `pages` jobs: a release no longer publishes the site |
| `tests/test_workflows.py` | Update the assertions for the new triggers and jobs |
| `docs/SDD.md` | A new ADR replaces ADR-13: a React Router site with hand-written pages, rendered at build time, published on merges to `main` |
| `docs/engineering-handbook.md` | Rewrite section 11 for the new site and the new publishing rule |

### 11.3 Commits

Website work never uses `feat:` or `fix:`, which would make release-please cut an app release. Pages and copy use `docs(site):`, tooling and dependencies use `build(site):`, workflows use `ci:` and tests use `test(site):`.

## 12. Left to the builder

- How "On this page" is collected, as long as it is in the rendered HTML and tested (section 7.3).
- The exact Pagefind UI, within section 7.1.
- Component internals, file names below `app/components/`, and test file layout.
- The order the docs pages are written in, set by the implementation map. The home page and the docs shell come first.
- Small visual adjustments the canvas doesn't settle (spacing at in-between widths, focus ring placement on pills), within the tokens of section 4.

## 13. Decisions after review

1. **Changelog.** There is no changelog page. The "Changelog" links in the header and footer go to the repository's GitHub Releases (`https://github.com/tether-org-ai/tether-ai/releases`), until the app is offered publicly.
2. **Install page.** `/docs/install/` shows the real install paths: `uv tool install tether-hub`, `uvx tether-hub` for a quick try, pip in a virtual environment (many systems refuse a bare `pip install`), and the Docker command, with the Compose file as an option. There are no download buttons anywhere on the site.
