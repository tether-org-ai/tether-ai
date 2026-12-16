import { describe, expect, it } from "vitest";

import { isMasked, placesOf, splitFrontMatter, type Matrix } from "./extensions";

const matrix: Matrix = {
  columns: [
    {
      id: "c1",
      label: "Claude · global",
      path: "/h/.claude/skills",
      agents: ["claude"],
      agent_names: ["Claude"],
      profile_ids: ["p"],
      scope: "global",
      project: null,
    },
    {
      id: "c2",
      label: "Codex · global",
      path: "/h/.codex/skills",
      agents: ["codex"],
      agent_names: ["Codex"],
      profile_ids: ["q"],
      scope: "global",
      project: null,
    },
    {
      id: "c3",
      label: "Cursor · global",
      path: "/h/.cursor/skills",
      agents: ["cursor"],
      agent_names: ["Cursor"],
      profile_ids: ["r"],
      scope: "global",
      project: null,
    },
  ],
  rows: [
    {
      name: "review",
      cells: {
        c1: { state: "same", key: "k1", detail: {} },
        c2: { state: "differs", key: "k2", detail: {} },
        c3: { state: "absent", detail: {} },
      },
    },
  ],
};

describe("placesOf", () => {
  it("lists the places a name is in, in column order, without the absent ones", () => {
    expect(placesOf(matrix, "review").map(({ column, cell }) => [column.id, cell.state])).toEqual([
      ["c1", "same"],
      ["c2", "differs"],
    ]);
  });

  it("is empty for a name that is not there", () => {
    expect(placesOf(matrix, "nope")).toEqual([]);
  });
});

describe("splitFrontMatter", () => {
  it("splits the block at the top from the text after it", () => {
    expect(splitFrontMatter("---\nname: review\ndescription: x\n---\n# Title\n\nBody")).toEqual({
      frontMatter: "name: review\ndescription: x",
      text: "# Title\n\nBody",
    });
  });

  it("copes with Windows line ends and an empty block", () => {
    expect(splitFrontMatter("---\r\nname: a\r\n---\r\ntext")).toEqual({ frontMatter: "name: a", text: "text" });
    expect(splitFrontMatter("---\n\n---\ntext").text).toBe("text");
  });

  it("leaves text with no front matter, or with a rule in the middle, whole", () => {
    expect(splitFrontMatter("# Title\n\n---\n\nmore")).toEqual({ frontMatter: null, text: "# Title\n\n---\n\nmore" });
    expect(splitFrontMatter("---\nnever closed")).toEqual({ frontMatter: null, text: "---\nnever closed" });
    expect(splitFrontMatter("")).toEqual({ frontMatter: null, text: "" });
  });
});

describe("isMasked", () => {
  it("knows a masked value", () => {
    expect(isMasked("••••")).toBe(true);
    expect(isMasked("••••abcd")).toBe(true);
    expect(isMasked("https://x.example/mcp?key=••••9f2a")).toBe(true);
    expect(isMasked("--token=••••")).toBe(true);
    expect(isMasked("npx")).toBe(false);
    expect(isMasked("")).toBe(false);
  });
});
