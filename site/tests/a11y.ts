import axe from "axe-core";

/** axe's findings on a rendered tree, without contrast (jsdom has no layout; the browser tests check it). */
export async function violations(element: Element) {
  const result = await axe.run(element, { rules: { "color-contrast": { enabled: false }, region: { enabled: false } } });
  return result.violations.map((v) => `${v.id}: ${v.nodes.map((n) => n.html).join(" | ")}`);
}
