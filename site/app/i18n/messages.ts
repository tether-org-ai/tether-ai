// The words of the site that are not in a documentation page, in each language. The Arabic file must have the same shape
// as the English one: the type below makes the build fail when a line is missing from either.

import type { StationKind } from "../content/stations";

type Pair = readonly [title: string, body: string];

export type Messages = {
  skip: string;
  /** The label of a feature that is not finished. */
  beta: string;
  header: {
    homeLabel: string;
    features: string;
    install: string;
    privacy: string;
    docs: string;
    changelog: string;
    menu: string;
    mainNav: string;
    github: string;
    stars: (count: number) => string;
  };
  theme: { toDark: string; toLight: string };
  /** The language button names the other language, in that language. */
  language: { other: string; otherLang: Locale2 };
  footer: {
    tagline: string;
    product: string;
    docs: string;
    project: string;
    gettingStarted: string;
    guides: string;
    reference: string;
    contributing: string;
    security: string;
    license: string;
    disclaimer: string;
  };
  notFound: { title: string; description: string; heading: string; home: string; or: string; docs: string };
  meta: { home: { title: string; description: string }; privacy: { title: string; description: string } };
  hero: {
    srTitle: string;
    lead: string;
    words: readonly [string, string, string];
    line2: string;
    line3: string;
    description: string;
    install: string;
    docs: string;
    github: string;
    license: { before: string; link: string; after: string };
    screenAlt: string;
    screenCaption: string;
  };
  band: string;
  features: string;
  notRunning: { title: string; body: string; points: readonly [string, string, string] };
  stations: Record<StationKind, { title: string; body: string }>;
  privacyBand: { title: string; body: string; points: readonly [Pair, Pair, Pair] };
  landing: { title: string; body: string; docs: string; github: string };
  install: {
    title: string;
    description: string;
    method: string;
    system: string;
    license: { before: string; link: string; middle: string; guide: string; after: string };
    /** The step titles and notes of the install tabs, by their English text. */
    titles: Record<string, string>;
    notes: Record<string, string>;
  };
  /** The furniture of the documentation pages: sidebar, search, "on this page", previous and next, screenshots, copy. */
  docs: {
    nav: string;
    menu: string;
    close: string;
    search: string;
    searchTitle: string;
    results: string;
    searchDev: string;
    searchFailed: string;
    resultCount: (count: number) => string;
    noResults: (term: string) => string;
    onThisPage: string;
    prevNext: string;
    previous: string;
    next: string;
    edit: string;
    note: string;
    scrollable: (label: string) => string;
    openFull: string;
    screenshot: string;
    copy: string;
    copied: string;
    copyFailed: string;
    sections: Record<"start" | "guides" | "agents" | "concepts" | "reference" | "contributing", string>;
  };
  faq: {
    title: string;
    more: string;
    t3: Pair;
    agents: { question: string; answer: (names: readonly string[]) => string };
    leave: Pair;
    cost: Pair;
  };
};
type Locale2 = "en" | "ar";
