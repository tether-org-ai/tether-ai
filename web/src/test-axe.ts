import axe from "axe-core";

/**
 * What axe finds wrong in a part of the page (the whole page by default), one line per problem. Colour contrast is
 * left out: jsdom has no layout and no styles, so axe cannot measure it. The colours come from the design tokens in
 * `styles.css`, and contrast is checked against them in the browser tests of the release tier.
 */
export async function violations(root: Element = document.body): Promise<string[]> {
  const result = await axe.run(root, {
    runOnly: { type: "tag", values: ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "best-practice"] },
    rules: { "color-contrast": { enabled: false } },
    resultTypes: ["violations"],
  });
  return result.violations.map(
    (violation) =>
      `${violation.id}: ${violation.help} [${violation.nodes.map((node) => node.target.join(" ")).join(" | ")}]`,
  );
}
