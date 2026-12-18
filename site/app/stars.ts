import data from "./content/stars.json";

/** 1234 becomes "1.2k"; counts under a thousand are shown whole. */
export function formatCount(count: number): string {
  if (count < 1000) return String(count);
  const thousands = count / 1000;
  return `${thousands < 10 ? thousands.toFixed(1).replace(/\.0$/, "") : Math.round(thousands)}k`;
}

/** The star count as of the last build. The site never asks GitHub from a visitor's browser. */
export const STARS: number = data.stars;
