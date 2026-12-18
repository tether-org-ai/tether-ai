# Website v2 implementation map

Version 2 of the home page and the shell. The documentation pages and their text are **not** part of it: they are the next step, discussed separately. The design rules of `SDD.md` still hold unless a task below changes them; Tier V7 updates the SDD to match.

**Execution:** native, task by task on `dev`, one commit per tier. Commit types are `docs(site):`, `build(site):`, `test(site):`, never `feat:` or `fix:`. Nothing outside `site/` is edited.

## What changes

| # | Request | Decision |
|---|---|---|
| 1 | Hero title "Manage {sessions, MCPs, Skills} for the agent you like", subtitle "in one place". The word changes every 2 seconds, in its own colour, with an icon | One `h1`. The three words sit in one grid cell, so the width never jumps. Screen readers get the whole sentence once. It pauses on hover and focus, and does not rotate under `prefers-reduced-motion` |
| 2 | Professional, beautiful, its own identity | Same tokens and type, one new accent for the third word (violet). No shadows except the station glow |
| 3 | Install section: uvx and Docker, on Linux, macOS and Windows | A section below the cord's landing ring, `#install`, with two method tabs and three system tabs, and a copy button on every command. The system is chosen from the visitor's browser |
| 4 | GitHub button with a stars counter, top right | The count is fetched **when the site is built**, never by a visitor's browser, so the site still makes no request to another origin. It shows the date it was built. If the fetch fails, the last count is kept |
| 5 | Stations glow on hover | The node glows (blue ring and soft halo) while the pointer or keyboard focus is anywhere in its row |
| 6 | Agent logos wherever an agent is named | `Rich` turns an agent name in running text into its logo and name. Used in the stations, the hero and the install section |
| 7 | Clearer station text | New titles and bodies (Tier V4) |
| 8 | Remove the band of the moving band; say what it means | Logos and names move right to left with no strip or pills, under the line "Works with the most popular coding agents". Pauses on hover and focus |
| 9 | "Open source under MIT" in the right place | Under the hero buttons, in the install section and in the footer, linked to the LICENSE file |
| 10 | Dark and light modes | Colour tokens become CSS variables. A toggle in the header. The first visit follows the system; the choice is remembered. No flash on load |
| 11 | Fully responsive | A menu button below 768 px, and a check at 320, 390, 768, 1024, 1440 and 1920 px, in both themes |

## Tier V1 · Themes

- [x] **V1.1** Tokens as variables. `--c-*` values in `:root` and `[data-theme="dark"]`; `@theme inline` maps `--color-*` to them. Hard-coded hex values in components (`#ebeef2`, `#3a4556`, `#b8c1cf`, the demo greens and reds) become tokens. Dark values: page `#0E141D`, surface `#151D29`, ink `#E8EDF5`, line `#243044`, track `#33415A`, quiet `#9AA7BA`, body `#B4BFD0`, night `#0A0F17`, night-line `#26324A`, blue `#6C95FF`, focus `#8DB0FF`, terminal `#0A0F17`. Done when no component carries a colour literal and the page looks right in both themes.
- [x] **V1.2** `ThemeToggle` and a pre-paint script in `root.tsx` (`<html data-theme>` set from `localStorage` or `prefers-color-scheme`, before first paint). Stored under the key `tether-theme`. `color-scheme` follows the theme. Done when a reload keeps the choice and there is no flash.
- [x] **V1.3** The agent marks with a dark fill use `ink`, so they show in both themes. The scroll gradient and its glows have a dark variant. `mark` keeps dark text in dark mode.
- [x] **V1.4** Tests: toggle persists and sets `data-theme`; axe with contrast passes on the home page, a docs page and the privacy page in **both** themes (e2e).

## Tier V2 · Header

- [x] **V2.1** `scripts/fetch-stars.mjs` runs first in `pnpm build`, asks `api.github.com` for the star count (with `GITHUB_TOKEN` when set, 5 second timeout) and writes `app/content/stars.json` (`{ stars, fetchedAt }`). On any failure it leaves the file as it is. `formatCount(1234)` is `1.2k`.
- [x] **V2.2** `SiteHeader`: logo, links (Features, Install, Privacy, Docs, Changelog), theme toggle, and the GitHub button with the mark, "GitHub", a star and the count (the count is left out at 0). Below 768 px the links move into a menu button (a disclosure with `aria-expanded`, closed by Escape and by choosing a link), and the GitHub button shows the mark and the count only.
- [x] **V2.3** Tests: `formatCount`; the header has the GitHub link with the count; the menu opens, closes with Escape and returns focus.

## Tier V3 · Hero

- [x] **V3.1** `RotatingTitle`: "Manage {sessions | MCPs | Skills} for the agent you like", then "in one place". Each word has an icon (a chat bubble, a plug, a spark) and a colour (blue, teal, violet; lighter in dark mode). Words stack in one grid cell and cross-fade every 2000 ms. It pauses on hover and focus and stays on the first word under reduced motion. The `h1`'s name is "Manage sessions, MCPs and skills for the agent you like in one place".
- [x] **V3.2** Buttons "Install" (to `#install`), "Read the docs" and "View on GitHub" (with the mark). Under them the MIT line with its link. The Sessions screen stays as it is.
- [x] **V3.3** Tests: the three words and their order; rotation changes the visible word after 2 s (fake timers); no rotation under reduced motion; `h1` name; one `h1`.

## Tier V4 · Agents and stations

- [x] **V4.1** `AgentBand` without strip or pills: logos at 28 px with their names, scrolling right to left, edges fading out. Above it: "Works with the most popular coding agents". Pauses on hover and focus. Reduced motion: a wrapped static row.
- [x] **V4.2** `Rich`: replaces an agent's name in a text with its logo and name (longest names first, so "Cursor CLI" is not read as "Cursor"). Used in station bodies and the hero text.
- [x] **V4.3** Station text, as below. Glow on hover and focus-within.
- [x] **V4.4** Tests: every agent in `agents.ts` is in the band; `Rich` output; the station titles and bodies; no body longer than 190 characters; the glow rule exists (the node's `box-shadow` differs on hover, e2e).

| Station | Title | Text |
|---|---|---|
| search | Find any conversation | Search the messages of every agent and account in one box. Narrow by agent, project or date, then open the exact message that matched. |
| read | Read them all the same way | Every agent stores sessions in its own way. Tether.ai opens them in one viewer, so questions, answers, commands and images look the same whichever agent wrote them. |
| move | Continue in another agent | Start in Claude, finish in Codex. Move a session to another agent or account and pick up where you left off. The original stays untouched. |
| sync | Keep skills and MCP servers matching | See which agent has which skill and MCP server, and which are missing or different. Copy one to another agent in a click. |
| share | Share a session with a teammate | Export a session as one .tether file with its secrets hidden. Your teammate opens it in Claude, Codex or whichever agent they use. |
| undo | Undo any change | Tether.ai saves a copy of each file before it changes it, and keeps the copy for 30 days. Every move, edit and delete can be undone from History. |

## Tier V5 · Install section

- [x] **V5.1** `InstallSection` (`#install`) below the ring: "Install Tether.ai", one line saying what happens, then two method tabs (uvx, Docker) and three system tabs (Linux, macOS, Windows). Arrow keys move between tabs; the system is picked from the browser after load. Every panel is in the page (hidden ones with `hidden`).
- [x] **V5.2** Commands:
  - uvx on Linux and macOS: `curl -LsSf https://astral.sh/uv/install.sh | sh` (once), then `uvx tether-hub`.
  - uvx on Windows (PowerShell): `powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"` (once), then `uvx tether-hub`.
  - Docker on Linux and macOS: the three commands of the install guide. macOS adds the Claude Desktop line.
  - Docker on Windows (PowerShell): set `HOME`, create `.tether`, fetch `compose.yaml` with `curl.exe`, run `docker compose up -d`, read the log.
  - Under each: where it opens (`http://127.0.0.1:8765`), the link to the install guide, and "Free and open source under the MIT license".
- [x] **V5.3** Tests: the six combinations show the right commands; copy works; arrow keys; axe in both themes.

## Tier V6 · Responsive

- [x] **V6.1** Check the home page and a docs page at 320, 390, 768, 1024, 1440 and 1920 px in both themes: no sideways scroll, nothing cut off, the cord through every node, no text crossed. Fix what shows.
- [x] **V6.2** e2e: no sideways scroll at those widths on the home page.

## Tier V7 · Finish

- [x] **V7.1** `SDD.md` sections 5, 7 (header), 8 and 9, and `implementation-map.md`'s pointer, updated to match.
- [x] **V7.2** Full run: unit tests, build, check, browser tests; screenshots of both themes.
- [x] **V7.3** One fresh review, one fix pass.

Publishing the result is a separate pull request, like the first one.
