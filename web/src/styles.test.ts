import { readFileSync, readdirSync, statSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

import { describe, expect, it } from "vitest";

const here = dirname(fileURLToPath(import.meta.url));
const css = readFileSync(join(here, "styles.css"), "utf8");

/** The value a custom property is given in styles.css, with spaces and case normalised. */
function token(name: string): string | undefined {
  const match = new RegExp(`${name}:\\s*([^;]+);`).exec(css);
  return match?.[1]?.trim().toLowerCase();
}

/** Every colour of the design system board, by the name the app uses (docs/design/ui-design.html). */
const COLOURS: [string, string][] = [
  ["ink", "#18202b"],
  ["rail-active", "#2a3442"],
  ["quiet", "#566070"],
  ["page", "#f4f5f7"],
  ["surface", "#ffffff"],
  ["line", "#e1e4e9"],
  ["control-edge", "#d5dae1"],
  ["focus", "#3d63dd"],
  ["brand-blue", "#4f7df3"],
  ["brand-mint", "#35d0c0"],
  ["match", "#ffe08a"],
  ["success-bg", "#e3f1ea"],
  ["success-fg", "#17603f"],
  ["caution-bg", "#fff4d6"],
  ["caution-fg", "#6b4800"],
  ["caution-line", "#f2db9a"],
  ["danger-bg", "#fce8e6"],
  ["danger-fg", "#9a1c13"],
  ["danger", "#b42318"],
  // Seen on the boards but not in the colour table of the design system.
  ["rule", "#eef0f3"],
  ["hover", "#f8f9fb"],
  ["selected", "#f1f4f9"],
  ["chip", "#f1f3f6"],
  ["body-2", "#3b4452"],
  ["rail-text", "#c9d0da"],
  ["rail-quiet", "#98a2b3"],
  ["rail-bright", "#e6eaf0"],
  ["dashed", "#b8c0cc"],
  ["dot-off", "#8a93a0"],
  ["ring-differs", "#c98a00"],
  ["track", "#e7eaee"],
  ["backdrop", "#4a525f"],
  ["first-run", "#0e141c"],
  ["prune-edge", "#4a5566"],
];

describe("the design tokens", () => {
  it.each(COLOURS)("colour %s is %s", (name, hex) => {
    expect(token(`--color-${name}`)).toBe(hex);
  });

  it("sets the type in IBM Plex, with a system font behind it", () => {
    expect(token("--font-sans")).toMatch(/^"ibm plex sans",/);
    expect(token("--font-display")).toMatch(/^"ibm plex sans condensed",/);
    expect(token("--font-mono")).toMatch(/^"ibm plex mono",/);
  });

  // Pixel values, not rem: the boards are drawn at 1440 px wide, and the app has to match them at 100% zoom.
  it.each([
    ["display", "52px", "58px"],
    ["page-title", "34px", "40px"],
    ["viewer-title", "30px", "36px"],
    ["title", "28px", "34px"],
    ["section", "16px", "22px"],
    ["panel", "15px", "21px"],
    ["body", "14px", "21px"],
    ["meta", "13px", "19px"],
    ["label", "12px", "18px"],
    ["code", "12.5px", "18px"],
  ])("type role %s is %s on %s", (role, size, line) => {
    expect(token(`--text-${role}`)).toBe(size);
    expect(token(`--text-${role}--line-height`)).toBe(line);
  });

  it.each([
    ["control", "6px"],
    ["button", "8px"],
    ["panel", "10px"],
    ["callout", "12px"],
    ["dialog", "14px"],
  ])("corner %s is %s", (name, size) => {
    expect(token(`--radius-${name}`)).toBe(size);
  });

  it("counts space in pixels, so a different browser font size does not change the layout", () => {
    expect(token("--spacing")).toBe("4px");
  });
});

/** The colours of one theme by name: the light ones are the tokens, the dark ones are what `@variant dark` changes. */
function palette(theme: "light" | "dark"): Map<string, string> {
  const dark = css.indexOf("@variant dark");
  expect(dark).toBeGreaterThan(0);
  const read = (text: string) =>
    [...text.matchAll(/--color-([\w-]+):\s*(#[0-9a-f]{6});/gi)].map(([, name, hex]) => [name, hex] as [string, string]);
  const light = read(css.slice(0, dark));
  return new Map(theme === "light" ? light : [...light, ...read(css.slice(dark))]);
}

/** The WCAG contrast ratio of two colours. */
function contrast(one: string, two: string): number {
  const luminance = (hex: string) => {
    const [r = 0, g = 0, b = 0] = [1, 3, 5].map((at) => {
      const c = parseInt(hex.slice(at, at + 2), 16) / 255;
      return c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4;
    });
    return 0.2126 * r + 0.7152 * g + 0.0722 * b;
  };
  const [low = 0, high = 0] = [luminance(one), luminance(two)].sort((x, y) => x - y);
  return (high + 0.05) / (low + 0.05);
}

/** Text and what it is written on, as the screens use them. */
const TEXT_ON: [string, string[]][] = [
  ["ink", ["page", "surface", "hover", "selected", "chip", "match", "mine"]],
  ["body-2", ["surface", "chip", "rule", "track"]],
  ["quiet", ["page", "surface", "hover", "mine"]],
  ["mine-ink", ["mine"]],
  ["success-fg", ["success-bg"]],
  ["caution-fg", ["caution-bg", "surface"]],
  ["danger-fg", ["danger-bg"]],
  ["danger", ["surface", "page"]],
  ["on-ink", ["ink", "ink-hover", "danger"]],
  ["rail-bright", ["night"]],
  ["rail-text", ["night", "rail-active", "first-run"]],
  ["rail-quiet", ["night", "first-run"]],
  ["night-caution", ["night"]],
];

describe("the two themes", () => {
  it("follow the system, unless one of them was chosen", () => {
    expect(css).toMatch(/@media \(prefers-color-scheme: dark\)\s*{\s*&:where\(:root:not\(\[data-theme="light"\]\)/);
    expect(css).toMatch(/&:where\(:root\[data-theme="dark"\]/);
  });

  it.each(
    (["light", "dark"] as const).flatMap((theme) =>
      TEXT_ON.flatMap(([text, grounds]) => grounds.map((ground) => [theme, text, ground] as const)),
    ),
  )("%s: %s can be read on %s", (theme, text, ground) => {
    const colours = palette(theme);
    expect(contrast(colours.get(text) ?? "#000000", colours.get(ground) ?? "#000000")).toBeGreaterThanOrEqual(4.5);
  });
});

describe("fonts", () => {
  function sources(dir: string): string[] {
    return readdirSync(dir).flatMap((name) => {
      const path = join(dir, name);
      if (statSync(path).isDirectory()) return sources(path);
      return /\.(tsx?|css|html)$/.test(name) && !name.endsWith(".test.ts") ? [path] : [];
    });
  }

  it("are bundled with the app: nothing asks a font host for them", () => {
    const files = [...sources(here), join(here, "../index.html")];
    for (const file of files) {
      expect(readFileSync(file, "utf8"), file).not.toMatch(/fonts\.(googleapis|gstatic)\.com/);
    }
  });

  it("are imported by the entry point", () => {
    const main = readFileSync(join(here, "main.tsx"), "utf8");
    for (const face of [
      "ibm-plex-sans/latin-400",
      "ibm-plex-sans/latin-500",
      "ibm-plex-sans/latin-600",
      "ibm-plex-sans-condensed/latin-600",
      "ibm-plex-mono/latin-400",
      "ibm-plex-mono/latin-500",
    ]) {
      expect(main).toContain(`@fontsource/${face}.css`);
    }
  });
});
