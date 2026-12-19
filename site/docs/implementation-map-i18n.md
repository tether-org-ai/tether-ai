# Arabic on the website: implementation map

The plan for adding Arabic and the single theme button. The decisions were made with the maintainer: the first Arabic
publish covers the home page (which holds the install section and the questions) and the privacy page; the other docs
stay in English until they are translated. See `SDD.md`, "Languages".

## Rules

- Only `site/` changes. Commits are `docs(site):` or `test(site):`, never `feat:` or `fix:`.
- Arabic is Modern Standard Arabic. A session is a *محادثة*. Product, agent and file names, commands and addresses stay
  in Latin letters. The maintainer reads the Arabic before each publish.
- What shows the app stays left to right and in English: the Sessions screenshot, the feature illustrations, code blocks.
- Nothing is loaded from another address. The Arabic font files are part of the site.

## Phase 0: the theme button

- [x] One button for light and dark; the page follows the system until it is used.
- [x] A click on the system's own theme goes back to following the system.
- [x] Tests: unit (logic, labels, storage) and browser (live follow, reload, a phone).

## Phase 1: language foundation, right-to-left shell, home and privacy

- [x] `app/i18n/locale.ts`: paths, twins, `TRANSLATED`, the language key.
- [x] `app/i18n/messages.ts`, `en.ts`, `ar.ts`: the words outside the docs pages, typed so both files match.
- [x] Routes at `/ar/…` for the translated pages, prerendered, with `hreflang` and `og:locale`.
- [x] `<html lang dir>` from the path; the language button; the remembered language, once per visit.
- [x] Right-to-left layout: logical properties, the cord's nodes and gutter, text beside the cord, the band kept as it moves.
- [x] IBM Plex Sans Arabic, 400, 500 and 600, and taller heading lines.
- [x] Arabic home page: hero, rotating title, band, "it doesn't run your agents", stations, privacy band, landing, install, questions, header and footer.
- [x] Arabic privacy page.
- [x] Tests: message parity, install text, no English sentence left outside the app pictures, page head, remembered language,
      axe in both themes, no sideways scroll from 320 to 1920 px, the cord through every station and never through text,
      the language button.

## Phase 2: the docs in Arabic (not started)

Each docs page gets an Arabic twin over time, and `TRANSLATED` grows with it. Needed first:

- [ ] The docs layout in Arabic: sidebar, page titles, previous and next, the table of contents, the search dialog.
- [ ] Search: one index per language (Pagefind reads each page's `lang`); check how well it handles Arabic before relying on it.
- [ ] Batches: install, first run and the FAQ; then the guides; then agents, concepts and reference.
- [ ] The Arabic twin of a page can differ in length: check that anchors (`#reads`, `#never`, …) are the same in both.

## Phase 3: review

- [ ] The maintainer reads the Arabic of each batch before it is published.
- [ ] Screenshots of the app in Arabic, if the app itself gets an Arabic interface.
