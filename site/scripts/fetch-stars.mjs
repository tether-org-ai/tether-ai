// Writes the repository's star count to app/content/stars.json, once per build. The count is part of the built page,
// so a visitor's browser never contacts GitHub. If GitHub cannot be reached, the file keeps its last count.
import { readFile, writeFile } from "node:fs/promises";
import { fileURLToPath } from "node:url";

const file = fileURLToPath(new URL("../app/content/stars.json", import.meta.url));
const repo = "tether-org-ai/tether-ai";

/** Reads the count from GitHub's response; null when it is not a usable count. */
export function parseStars(body) {
  const count = body?.stargazers_count;
  return Number.isInteger(count) && count >= 0 ? count : null;
}

export async function fetchStars(fetchImpl = fetch, token = process.env.GITHUB_TOKEN) {
  try {
    const headers = { accept: "application/vnd.github+json", "user-agent": "tether-site-build" };
    if (token) headers.authorization = `Bearer ${token}`;
    const response = await fetchImpl(`https://api.github.com/repos/${repo}`, { headers, signal: AbortSignal.timeout(5000) });
    return response.ok ? parseStars(await response.json()) : null;
  } catch {
    return null;
  }
}

if (process.argv[1] === fileURLToPath(import.meta.url)) {
  const stars = await fetchStars();
  if (stars === null) {
    const kept = JSON.parse(await readFile(file, "utf8"));
    console.log(`Could not read the star count; keeping ${kept.stars}.`);
  } else {
    await writeFile(file, `${JSON.stringify({ stars, fetchedAt: new Date().toISOString().slice(0, 10) }, null, 2)}\n`);
    console.log(`Stars: ${stars}`);
  }
}
