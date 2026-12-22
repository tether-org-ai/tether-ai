import { describe, expect, it } from "vitest";

import { outputText, roleLabel, summariseToolInput, type Message, splitAdded } from "./messages";

describe("summariseToolInput", () => {
  it("prefers the field that says what the call does", () => {
    expect(summariseToolInput({ description: "d", command: "ls -la /tmp" })).toBe("ls -la /tmp");
    expect(summariseToolInput({ other: 1, file_path: "/a/b.ts" })).toBe("/a/b.ts");
    expect(summariseToolInput({ pattern: "TODO", path: "src" })).toBe("src");
  });

  it("falls back to the first text value, and to nothing", () => {
    expect(summariseToolInput({ count: 3, note: "hello" })).toBe("hello");
    expect(summariseToolInput({ count: 3 })).toBe("");
    expect(summariseToolInput({})).toBe("");
    expect(summariseToolInput(undefined)).toBe("");
  });

  it("keeps one line, cut to a hundred characters", () => {
    expect(summariseToolInput({ command: "echo a\necho b" })).toBe("echo a");
    const long = summariseToolInput({ command: "x".repeat(300) });
    expect(long).toHaveLength(100);
    expect(long.endsWith("…")).toBe(true);
  });
});

describe("outputText", () => {
  it("reads a string as it is and joins the text parts of a list", () => {
    expect(outputText("plain")).toBe("plain");
    expect(outputText([{ type: "text", text: "one" }, { type: "image" }, { type: "text", text: "two" }])).toBe(
      "one\n[image]\ntwo",
    );
    expect(outputText([])).toBe("");
  });
});

describe("roleLabel", () => {
  const base: Message = {
    id: "m",
    parent_id: null,
    role: "user",
    timestamp: null,
    model: null,
    surface: null,
    blocks: [],
    usage: null,
    other_branches: 0,
  };

  it("names the speaker", () => {
    expect(roleLabel(base)).toBe("You");
    expect(roleLabel({ ...base, role: "assistant", model: "claude-opus-5-5" })).toBe("claude-opus-5-5");
    expect(roleLabel({ ...base, role: "assistant" })).toBe("Assistant");
    expect(roleLabel({ ...base, role: "system" })).toBe("System");
    expect(roleLabel({ ...base, role: "tool" })).toBe("Tool");
  });
});

describe("splitAdded", () => {
  it("never loses text from view", () => {
    expect(splitAdded("<command-message>do something else</command-message>hello")).toEqual({
      words: "hello",
      added: ["do something else"],
    });
    const tagged = '<system-reminder note="more">body</system-reminder>';
    expect(splitAdded(tagged).added).toEqual([tagged]);
  });

  it("unwraps pasted text and reads a slash command as typed", () => {
    expect(splitAdded('<pasted_content id="a1">log line</pasted_content id="a1">')).toEqual({
      words: "log line",
      added: [],
    });
    expect(
      splitAdded(
        "<command-message>ship</command-message>\n<command-name>/ship</command-name>\n<command-args>now</command-args>",
      ).words,
    ).toBe("/ship now");
  });
});
