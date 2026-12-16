# UI Design Parity Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Make every screen of the web app look exactly like the boards in `docs/design/ui-design.html`, at the same size, with the same colours, type, spacing and layout, and prove it with a screenshot comparison.

**Architecture:** The design bundle is unpacked by a script into reference boards. A Playwright suite renders each board and the matching app route at the board's own size (1440 px wide), with the API mocked to the boards' demo data, and compares the two images. The design tokens replace the current CSS variables. The fonts are bundled. Then each screen is rebuilt on new base components, one task per screen.

**Tech Stack:** React 19, TanStack Router and Query, Tailwind v4 (`@theme` tokens), `@fontsource/ibm-plex-sans`, `@fontsource/ibm-plex-sans-condensed`, `@fontsource/ibm-plex-mono`, Vitest with Testing Library, `@playwright/test` with `pixelmatch` and `pngjs` for the comparison.

**Spec:** `docs/design/ui-design.html`, 12 boards: Sessions, Session viewer (prune mode), Send to another agent, Share a session, Add a shared session, Search, Skills, MCP servers (copy preview), Accounts, History and trash, First run, Design system. Also SDD 13.2 (screens and routes) and 13.6 (look and accessibility), and implementation-map Tier 7 ("write screens are release 2 and appear only as the empty or disabled states the design shows").

## What the design defines (read from the unpacked boards)

**Colours** (Design system board, verbatim):

| Token | Hex | Use |
|---|---|---|
| ink | `#18202B` | Text, primary buttons, the side rail |
| rail-active | `#2A3442` | Selected item in the rail |
| quiet | `#566070` | Meta lines and labels |
| page | `#F4F5F7` | App background behind panels |
| surface | `#FFFFFF` | Panels, tables, dialogs |
| line | `#E1E4E9` | Panel borders and table rules |
| control-edge | `#D5DAE1` | Buttons, inputs, chips |
| focus | `#3D63DD` | Keyboard focus ring only |
| brand-blue / brand-mint | `#4F7DF3` / `#35D0C0` | Logo only |
| match | `#FFE08A` | Search highlights |
| success | `#E3F1EA` on `#17603F` | |
| caution | `#FFF4D6` on `#6B4800`, border `#F2DB9A` | |
| danger | `#FCE8E6` on `#9A1C13`; `#B42318` for delete text | |

These secondary values appear on the boards but not in the table: row rule `#EEF0F3`, row hover and the search box `#F8F9FB`, selected row `#F1F4F9`, code chip `#F1F3F6`, body-secondary `#3B4452`, rail text `#C9D0DA`, rail heading and counts `#98A2B3`, rail-on-dark text `#E6EAF0`, dashed edge `#B8C0CC`, not-installed dot `#8A93A0`, differs ring `#C98A00`, segmented track `#E7EAEE`, dialog backdrop `#4A525F`, first-run panel `#0E141C`, prune-bar edge `#4A5566`.

**Type:** IBM Plex Sans (400, 500, 600) for body text, IBM Plex Sans Condensed (600) for titles, IBM Plex Mono (400, 500) for machine text.

| Role | Size and line height |
|---|---|
| Display | 52/58 |
| Page title | 34/40 |
| Viewer title | 30/36 |
| Dialog title | 28/34 |
| Search title | 28 |
| Section | 16/22 (600) |
| Panel heading | 15 (600) |
| Body | 14/21 |
| Meta | 13/19 |
| Label and badge | 12 |
| Code | 12.5/18 |

**Shapes:** controls inside panels have a 6 px radius, buttons and inputs 8 px, panels 10 px, banners and the dark callouts 10 to 12 px, dialogs 14 px. There are no shadows.

**Sizes:**
- Buttons are 40 px high with 16 px padding; the viewer's buttons are 38 px and those inside panels 36 or 30 px.
- Chips are 34 px with an 17 px radius; badges have 3/10 padding and an 11 px radius.
- Inputs are 42 px high at 15 px.
- The rail is 220 px with 20/14 padding.
- The top bar has 14/32 padding and a 40 px search box at most 560 px wide.
- The content area has 28/32/40 padding and a maximum width that depends on the screen: Sessions and Search 1240, Skills 1300, MCP 1320, Accounts and History 1180.

**"Same zooming level"** means pixel sizes: the boards are drawn at 1440 px wide at 1× scale. The app must use the same px values (not a different base font size or rem scale), so that at 100 % browser zoom in a 1440 px wide window it matches the board pixel for pixel. The parity suite checks exactly that viewport.

## Decisions (settled on 2026-12-16: every default in bold was chosen)

- **D1 Dark theme.** The design is light only, with a dark rail. **Default: light only.** The dark theme and its CSS variables are removed, and SDD 13.6 changes to match. Alternative: keep a dark theme derived from the tokens. It would not be checked against the design.
- **D2 Release 2 controls the boards show.** These are Import, Select sessions, Share, Fork, Delete, Send to another agent, Copy skills, Add server, the matrix checkboxes, Add a profile folder, and History's Undo and Restore. **Default: show them disabled, with the tooltip "Comes in release 2"**, so the screen has the design's layout. Alternative: hide them.
- **D3 Settings.** The design's rail has no Settings item. **Default: Settings is reached from the account menu and the command palette, not the rail.** Alternative: a Settings item at the bottom of the rail.
- **D4 Data the design shows that the API lacks:**
  - each session's first message, under its title in the list;
  - the "Who said it" filter in search, which needs a `role:` operator;
  - "Last change N ago" at the foot of the rail.

  **Default: add these three small fields and operator to the API**, in task 2. Alternative: leave those parts out of the screens.
- **Not designed:** Login, Setup, Settings, the command palette, the account menu and toasts. They are built from the design system's parts, with Login and Setup in the First run style (dark page, white card). They have no board to compare with, so they are checked by eye only.
- **Narrow windows:** at 1024 px and wider the layout is the design's. Below that the rail collapses to icons, as it does today. The boards would wrap the rail above the content instead, which wastes the screen.

## Global Constraints

- No network calls from the app (SDD 15, NFR-PRIV-01): the fonts are bundled from `@fontsource`. Nothing loads from `fonts.googleapis.com`. The built `dist/` must not contain that host.
- Accessibility stays at WCAG 2.1 AA (NFR-A11Y-01). The 29 tests in `a11y.test.tsx` and their keyboard tests keep passing. Focus is a 2 px `#3D63DD` ring with a 2 px offset. Status always has words, not only colour.
- Agent logos come from `web/src/assets/agents/`. They are already byte-identical to the design's except for one trailing newline. Codex, Cursor and Copilot use their white versions on the dark rail. Logos are 16 px inline, 20 px in section headings, and sit on a white tile at 38 px and above.
- Copy follows the boards word for word where the data allows: "Index up to date", "In use now", "Read only for now", "Changes allowed", "Showing N of M. Scroll to load more.", and so on.
- One task is one Conventional Commit on `dev` that ticks its box in the map. The work is one phase, 7.6, and one PR. The full check (Python and web) runs once, before the push.

## Review Focus

1. **Long text.** A 200-character session title, a deep path or a long skill name must end in an ellipsis inside its column, not widen the table. Tasks 5, 7 and 8 test this with long values in their stubs.
2. **Agents with no sessions, or unknown agents.** The rail's Agents list shows only agents with sessions, and an agent without a mark shows its name only. Tested in task 4.
3. **Focus on the dark rail.** The focus ring must stay visible on `#18202B`: `#3D63DD` on it is about 3.1:1, above the 3:1 needed for non-text. Task 4 checks that the rail links get `:focus-visible` and the ring colour.
4. **Fonts offline.** A build that still asks Google for the fonts would break NFR-PRIV-01 silently. Task 3 adds a test that greps `dist/` after the build.
5. **Read-only and empty states.** A profile that is read only, an empty index, and History with no operations all keep the design's frame and say what they mean. Tasks 9 to 11 render the empty stubs.

---

### Task 1: Design reference boards and the parity suite

**Files:**
- Create: `web/scripts/design-boards.mjs`. It unpacks `docs/design/ui-design.html` (gzip+base64 manifest, then each page's own manifest) into `web/.design/<nn>-<slug>.html`, and points the Google Fonts `<link>` to the local `@fontsource` files.
- Create: `web/e2e/design-data.ts`, the boards' demo data as API responses (sessions, facets, status, accounts, skills, MCP, search). It is fictional data from the boards and contains nothing real.
- Create: `web/e2e/parity.spec.ts`, `web/playwright.config.ts`.
- Modify: `web/package.json` (devDependencies `@playwright/test`, `pixelmatch`, `pngjs`; scripts `design:boards`, `test:parity`), `.gitignore` (`web/.design/`, `web/test-results/`).

**Interfaces:**
- Produces: `pnpm --dir web test:parity [screen]`. For each screen it writes `test-results/parity/<screen>/{design,app,diff}.png` and fails when the share of differing pixels (pixelmatch threshold 0.1) is above the screen's budget in `PARITY_BUDGET: Record<Screen, number>`.
- `Screen = "sessions" | "viewer" | "search" | "skills" | "mcp" | "accounts" | "history" | "welcome"`. Each screen maps to a board, a route and a viewport: 1440×1080 for sessions and viewer, 1440×780 for search, 1440×800 for skills and accounts, 1440×820 for mcp, history and welcome.

- [ ] **Step 1:** Write `parity.spec.ts` with one test per screen. Each test routes `**/api/**` to `design-data.ts`, opens the route, waits for `document.fonts.ready`, takes a full-page screenshot, and compares it with the board. Every budget starts at `1` (always passes). The first run records today's mismatch ratios in the report.
- [ ] **Step 2:** Run `pnpm --dir web design:boards && pnpm --dir web test:parity`. Expected: 8 passes and a printed table of mismatch ratios. Save that table in the PR description as the starting point.
- [ ] **Step 3:** Commit: `test(web): compare each screen with its design board`.

### Task 2: API fields the design shows (D4)

**Files:**
- Modify: the session indexer and `SessionSummary` so they carry `preview: str | None`, the first user message cut to 160 characters with whitespace collapsed. Modify the search query parser so it accepts `role:user|assistant|tool`. Modify `IndexStatus` so it carries `last_change: datetime | None`, the time of the last index write.
- Test: one test for each field under `tests/`, next to the existing indexer, search-parser and status tests. Regenerate `web/openapi.json` and `web/src/api/schema.d.ts`.

- [ ] **Step 1: Failing tests:**
  - A fixture session whose first user message is `"  Fix   the\nflaky test  "` lists with `preview == "Fix the flaky test"`.
  - `parse("token role:user")` gives `roles == ["user"]`, and the search returns only user hits.
  - After a scan, `GET /api/system/status` has `index.last_change` set.
- [ ] **Step 2:** Implement them, run `pytest -q`, then `tether dev export-openapi` and `pnpm --dir web api`.
- [ ] **Step 3:** Commit: `feat(api): add the session preview, the role filter and the last index change`.

### Task 3: Tokens, fonts and type

**Files:**
- Modify: `web/src/styles.css`. Replace the variables with the colour table above. Remove the dark blocks (D1). Set `--font-sans: "IBM Plex Sans"`, `--font-display: "IBM Plex Sans Condensed"` and `--font-mono: "IBM Plex Mono"`. Add the type roles as utilities (`text-display`, `text-page-title`, `text-viewer-title`, `text-dialog-title`, `text-section`, `text-meta`, `text-code`) with px sizes and line heights. Add radii `--radius-control: 6px`, `--radius-button: 8px`, `--radius-panel: 10px`, `--radius-callout: 12px` and `--radius-dialog: 14px`. Set the body to 14px with a line height of 21px.
- Modify: `web/src/main.tsx` to import `@fontsource/ibm-plex-sans/{400,500,600}.css`, `@fontsource/ibm-plex-sans-condensed/600.css` and `@fontsource/ibm-plex-mono/{400,500}.css`.
- Remove: the theme toggle and `data-theme` handling, if any is left.
- Test: `web/src/styles.test.ts`, which reads `styles.css` and checks that each token in the colour table has its hex. Add `web/scripts/check-offline.mjs` to `pnpm build`; it fails if `dist/` contains `fonts.googleapis.com` or `fonts.gstatic.com`.

- [ ] **Step 1:** Write `styles.test.ts` with the expectations from the table (for example `--ink: #18202b`), and the offline check. Run them: FAIL.
- [ ] **Step 2:** Implement, then run `pnpm --dir web test styles && pnpm --dir web build`. Both pass, and `dist/assets` contains the `.woff2` files.
- [ ] **Step 3:** Commit: `feat(web): use the design's colours, IBM Plex type and shapes`.

### Task 4: Base components and the shell

**Files:**
- Modify the base components:
  - `components/ui/button.tsx`: variants `primary` (ink, white, 500), `secondary` (white, control-edge border), `danger` (secondary with `#B42318` text), `quiet` (transparent, quiet text), `on-dark` (white on ink, 600). Sizes `md` 40, `viewer` 38, `sm` 36, `xs` 30. A `releaseTwo` prop renders it disabled with the title "Comes in release 2" (D2).
  - `badge.tsx`: tones `success`, `caution`, `danger` and `neutral` (`#EEF0F3` on `#3B4452`), and a `tag` variant (11.5 px, `#F1F3F6`, control-edge border, 4 px radius) for Desktop and CLI.
  - `table.tsx`: th 12px quiet 500 with 12/16 padding and a line rule; td with a `#EEF0F3` rule; row hover `#F8F9FB`; selected row `#F1F4F9`.
  - `tabs.tsx`: a segmented style (track `#E7EAEE` with 3 px padding, 34 px tabs, a white selected tab with a 7 px radius).
  - `field.tsx`: inputs 42 px, 15 px, control-edge, 8 px.
  - `dialog.tsx`: 14 px radius, backdrop `#4A525F` at 0.85, header with a 28/34 condensed title, footer `#F8F9FB` with a top line.
- Create:
  - `components/ui/chip.tsx`: `Chip({ selected, children, menu })`, 34 px pill.
  - `components/ui/state-dot.tsx`: `StateDot({ state: "same" | "differs" | "absent" })` with its words.
  - `components/ui/banner.tsx`: `Banner({ tone: "caution" | "success", icon, action })`.
  - `components/ui/panel.tsx`.
  - `components/shell/rail.tsx`.
  - `components/shell/icons.tsx`: the design's six stroke icons, copied from the board's SVG paths, which replace lucide in the rail.
- Modify: `components/shell/shell.tsx`, `global-search.tsx`, `alerts.tsx`, `account-menu.tsx` (now with Settings, D3), `command-palette.tsx`.
- Test: `shell.test.tsx`, `ui.test.tsx`, `a11y.test.tsx`.

**Interfaces:**
- Produces:
  - `Page({ title, subtitle, actions, width, children })` in `components/shell/page.tsx`: the 34/40 title row with the subtitle and the right-hand buttons, in the content area with its 28/32/40 padding. `width: 1180 | 1240 | 1300 | 1320`.
  - `Rail`: it reads `facetsQuery` for the Agents list with counts, and `systemStatusQuery` for the footer ("Index up to date" or "Indexing…", then "Last change {relative}").

- [ ] **Step 1: Failing tests in `shell.test.tsx`:**
  - The rail lists Sessions, Search, Skills, MCP servers, Accounts and History in that order, with no Settings.
  - It lists only agents with a count greater than 0, each with its count.
  - Its footer reads "Index up to date".
  - Settings is in the account menu.

  Update the a11y keyboard test: the rail order is the 6 items, and the palette still reaches all 8 screens.
- [ ] **Step 2:** Implement, then run `pnpm --dir web test`. Expected: all pass, and axe reports no violations.
- [ ] **Step 3:** Run `test:parity sessions` and confirm that the rail and top bar area match.
- [ ] **Step 4:** Commit: `feat(web): rebuild the shell and base components on the design system`.

### Task 5: Sessions screen

**Files:** `pages/sessions.tsx`, `components/sessions/sessions-table.tsx`, `components/sessions/facet-panel.tsx` (replaced by `filter-chips.tsx`), and `sessions.test.tsx`.

The screen follows the board:
- a caution banner per adapter warning;
- the title "Sessions" with the subtitle "{n} conversations from {a} agents and {p} profiles on this computer";
- the buttons Import and Select sessions (release 2) and Export, which works today;
- the chips "All agents", "Any account", "Any project", "Last 30 days" and "Any model", each a menu over the facet;
- the columns Conversation (title, preview, "In use now"), Agent (logo, name and surface tag), Account, Project (mono 12.5), Tokens (right aligned, "88k") and Updated (relative time);
- the foot "Showing {loaded} of {total}. Scroll to load more."

The table stays virtualised.

- [ ] **Step 1: Failing tests:**
  - The column headers are, in order, Conversation, Agent, Account, Project, Tokens and Updated.
  - A live session shows "In use now".
  - A preview shows under the title.
  - Picking "Codex" in the agent chip calls `/api/sessions?agent=codex`.
  - The foot text matches.
  - A 200-character title has `text-overflow: ellipsis`.
- [ ] **Step 2:** Implement, run the tests, then run `test:parity sessions` and set its budget to the measured ratio, at most 0.02.
- [ ] **Step 3:** Commit: `feat(web): rebuild the sessions screen to the design`.

### Task 6: Session viewer

**Files:** `pages/session-viewer.tsx`, `components/sessions/message-view.tsx`, `timeline.tsx`, `export-menu.tsx`, and their tests.

The viewer follows the board:
- a white header band with the "Sessions" breadcrumb, a 30/36 title, and a meta row with the agent, account, mono path, "{n} messages" and "Started {date}";
- the buttons Export (works), Share, Fork and Delete (release 2), and a primary "Send to another agent" (release 2);
- messages as panels (16 px padding, line border, 10 px radius) with a "You, 09:12" or "{Agent}, 09:12" label;
- tool calls as `#F4F5F7` rows with the tool name, mono input and a status badge;
- thinking as a quiet row: "Thinking. Read-only, and it can't move to other agents.";
- an aside "Resume in {agent}" with a dark command box and copy button;
- a Details list with a 96 px label column showing Account (with the email), Model, Also in and Stored at. A row without data is left out.

Prune mode is release 2 and is not built.

- [ ] **Step 1: Failing tests:**
  - The breadcrumb links to `/`.
  - The h1 has the session title.
  - Details shows "Stored at" with the source path.
  - Clicking the copy button copies `resume_command`.
  - Send to another agent is disabled with "Comes in release 2".
- [ ] **Step 2:** Implement, run the tests, run `test:parity viewer` (budget at most 0.03, because the board's checkboxes are prune mode), then commit `feat(web): rebuild the session viewer to the design`.

### Task 7: Search

**Files:** `pages/search.tsx` and `search.test.tsx`.

The page has a 240 px aside "Narrow results" with three checkbox groups that change the query:
- Agent, with logos and counts from the results (`agent:`);
- Project, in mono (`project:`);
- Who said it, with You, Agent and Tool output (`role:`, from task 2).

The results have a 28 px condensed title "{n} matches in {s} sessions". Each session is an `article` panel: a head row with the logo, title link, "agent, account, date" and "{n} matches", then hit rows with a "You, 09:12" label and `mark` highlights in `#FFE08A`. The button "Show {n} more sessions" loads more.

- [ ] **Step 1: Failing tests:**
  - Unticking Codex rewrites the URL query without `agent:codex`.
  - Ticking "Tool output" adds `role:tool`.
  - Highlights render as `mark`.
  - The heading counts are right.
- [ ] **Step 2:** Implement, run the tests, run `test:parity search` (budget at most 0.02), then commit `feat(web): rebuild search to the design`.

### Task 8: Skills and MCP servers

**Files:** `pages/skills.tsx`, `pages/mcp.tsx`, `components/extensions/{matrix-table,state-cell,place-nav,file-tree,secret-value}.tsx`, and their tests.

The two screens share one layout: the page head, then a legend of state dots, then the matrix panel (`flex 999 1 560px`) next to an aside (`flex 1 1 320px` for skills, `420px` for MCP).
- Each column header has a logo, the agent name and the profile label underneath.
- A cell shows "Installed", "Differs" (`#6B4800`, 500) or a dashed "Add" button. The Add button is release 2.
- `/skills/$name` and `/mcp/$name` render the same page with that row selected (`#F1F4F9`) and its detail in the aside, so the detail page goes away.
- The skill aside shows the name (mono 17), the description, the caution box for differing copies, the Files tree with "differs" marks, and the actions. The actions are release 2.
- The MCP aside shows the server's settings with Form and JSON tabs and masked secrets with Reveal. The R1 detail moves here; the copy preview is release 2.
- The MCP matrix keeps the design's select column, disabled (D2).

- [ ] **Step 1: Failing tests:**
  - At `/skills/frontend-design` the row has `aria-selected` and the aside's heading is "frontend-design".
  - A differing cell reads "Differs".
  - At `/mcp/github` the aside shows `GITHUB_TOKEN` masked and Reveal shows it.
  - Escape or the close button goes back to `/skills` or `/mcp`.
- [ ] **Step 2:** Implement, run the tests, run `test:parity skills mcp` (budgets at most 0.03, because the MCP board's aside is the release 2 copy preview), then commit `feat(web): rebuild the skills and MCP matrices to the design`.

### Task 9: Accounts

**Files:** `pages/accounts.tsx`, `components/accounts/{account-card,label-editor}.tsx` (the card becomes `profile-row.tsx`), and `accounts.test.tsx`.

The profiles are grouped by agent and kind ("Claude · CLI profiles", "Claude · Desktop accounts", "Codex", …). Each group has an h2 with a 20 px logo and "version {v}", then one panel of rows. A row shows:
- the label in 600 with a pencil "Rename {label}" that opens the existing in-place editor;
- the email, or "No account name on file";
- the mono path with an ellipsis;
- "{n} sessions", in tabular figures;
- the badge "Changes allowed" or "Read only for now".

"Add a profile folder" is release 2. The dark "move sessions" callout is release 2 and is not shown.

- [ ] **Step 1: Failing tests:** the groups' headings, the row texts, both badge texts, and that rename still saves with Enter and that focus returns to the pencil button.
- [ ] **Step 2:** Implement, run the tests, run `test:parity accounts` (budget at most 0.02), then commit `feat(web): rebuild accounts to the design`.

### Task 10: History

**Files:** `pages/history.tsx` and `history.test.tsx`.

The page has the title "History" with the subtitle "Every change tether.ai made. A copy of each file is kept, so any change can be undone for 30 days." and segmented tabs "All changes" and "Deleted items". The table has the columns When, Change, Where, Result and Actions. In R1 its body is one empty row: "Nothing has been changed yet. Changes you make in release 2 will show here."

- [ ] **Step 1:** Write failing tests for the tabs, the headers and the empty row. Implement, run the tests and `test:parity history`. The budget is set after the first run, because the board shows rows and the app shows the empty state. Commit `feat(web): rebuild history to the design`.

### Task 11: First run, sign-in and setup

**Files:** `pages/welcome.tsx`, `pages/login.tsx`, `pages/setup.tsx`, `components/auth-card.tsx`, `router.tsx` (`/welcome` moves outside the shell), and the tests.

The welcome page follows the board:
- a full ink page with 56/32 padding;
- the 45 px mark and "tether.ai" in condensed 22;
- the display h1 "Found {a} agents and {s} sessions on this computer";
- the 17/27 lead text;
- an agents panel on `#0E141C` with 38 px white tiles, detail lines and counts;
- the warnings in a box with a `#6B5A2A` border and `#F2DB9A` text;
- a white form "Name your profiles" with one 42 px input per profile, labelled "{agent} in {root}" or "{agent} account, {email}";
- a 46 px "Open my sessions" button that saves the changed labels and goes to `/`;
- the note "You can change names later in Accounts."

Login and Setup use the same ink page with the white card (14 px radius, 28 px padding) and the design system's fields and buttons.

- [ ] **Step 1: Failing tests:**
  - The welcome page has no navigation rail.
  - Changing two labels and pressing "Open my sessions" sends two PATCH requests and lands on `/`.
  - A failed PATCH keeps the page open with the error on that field.
  - Login and setup still pass `auth.test.tsx`.
- [ ] **Step 2:** Implement, run the tests, run `test:parity welcome` (budget at most 0.02), then commit `feat(web): rebuild first run, sign-in and setup to the design`.

### Task 12: Settings, palette, menus, toasts, and the finish

**Files:** `pages/settings.tsx`, `components/settings/*`, `components/shell/command-palette.tsx`, `components/ui/toast.tsx`, `docs/SDD.md` 13.2 and 13.6, and `docs/implementation-map.md` (new phase 7.6 with tasks 7.6.1 to 7.6.12).

- Settings uses `Page` (width 1180), the segmented tabs, and panels with 16 px section headings.
- The palette and the menus use the dialog and panel styles.
- Toasts are ink with white text and an 8 px radius.
- In SDD 13.6, "Light and dark themes" becomes the light design (D1). Add the fonts, the token table, and the parity suite as the check.

- [ ] **Step 1:** Run the whole suite: `pnpm --dir web lint typecheck test build test:parity`. Expected: everything passes, with every parity budget at its final value.
- [ ] **Step 2:** Run the full phase check (Python 3.12 and 3.13, plus the web checks), push `dev`, open the PR "Phase 7.6: match the UI design", and merge it once CI is green.
