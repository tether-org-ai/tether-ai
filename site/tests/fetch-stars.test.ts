import { describe, expect, it } from "vitest";
import { fetchStars, parseStars } from "../scripts/fetch-stars.mjs";

const reply = (ok: boolean, body: unknown) => async () => ({ ok, json: async () => body }) as Response;

describe("star count", () => {
  it("reads a whole, non-negative count and nothing else", () => {
    expect(parseStars({ stargazers_count: 42 })).toBe(42);
    expect(parseStars({ stargazers_count: 0 })).toBe(0);
    for (const bad of [{}, null, { stargazers_count: "7" }, { stargazers_count: -1 }, { stargazers_count: 1.5 }]) {
      expect(parseStars(bad)).toBeNull();
    }
  });

  it("returns the count from GitHub, or null when GitHub fails, so the last count is kept", async () => {
    expect(await fetchStars(reply(true, { stargazers_count: 9 }), "")).toBe(9);
    expect(await fetchStars(reply(false, {}), "")).toBeNull();
    expect(await fetchStars(async () => { throw new Error("offline"); }, "")).toBeNull();
  });

  it("sends the token only when there is one", async () => {
    let seen: Record<string, string> = {};
    const spy = async (_url: string, init: { headers: Record<string, string> }) => {
      seen = init.headers;
      return { ok: true, json: async () => ({ stargazers_count: 1 }) } as Response;
    };
    await fetchStars(spy as never, "");
    expect(seen.authorization).toBeUndefined();
    await fetchStars(spy as never, "t0k3n");
    expect(seen.authorization).toBe("Bearer t0k3n");
  });
});
