import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import type { Block, Message } from "../../lib/messages";
import { nth } from "../../test-utils";
import { MessageView } from "./message-view";

function message(blocks: Block[], extra: Partial<Message> = {}): Message {
  return {
    id: "m1",
    parent_id: null,
    role: "assistant",
    timestamp: "2026-12-16T10:00:00Z",
    model: "claude-opus-5-5",
    surface: null,
    blocks,
    usage: null,
    other_branches: 0,
    ...extra,
  };
}

const show = (blocks: Block[], extra: Partial<Message> = {}) =>
  render(<MessageView message={message(blocks, extra)} />);

describe("a text block", () => {
  it("is rendered as Markdown, tables and lists included", () => {
    show([
      { type: "text", text: "# Title\n\nSome **bold** and `code`.\n\n- one\n- two\n\n| a | b |\n|---|---|\n| 1 | 2 |" },
    ]);
    expect(screen.getByRole("heading", { name: "Title" })).toBeInTheDocument();
    expect(screen.getByText("bold").tagName).toBe("STRONG");
    expect(screen.getByText("code").tagName).toBe("CODE");
    expect(screen.getAllByRole("listitem")).toHaveLength(2);
    expect(screen.getByRole("table")).toBeInTheDocument();
  });

  it("shows raw HTML as text instead of running it", () => {
    const { container } = show([{ type: "text", text: "<script>alert(1)</script> and <b>bold</b>" }]);
    expect(container.querySelector("script")).toBeNull();
    expect(container.querySelector("b")).toBeNull();
    expect(container).toHaveTextContent("<script>alert(1)</script>");
  });

  it("opens links in a new tab without handing over the page, and drops script addresses", () => {
    show([{ type: "text", text: "[site](https://example.com) and [bad](javascript:alert(1))" }]);
    const site = screen.getByRole("link", { name: "site" });
    expect(site).toHaveAttribute("href", "https://example.com");
    expect(site).toHaveAttribute("target", "_blank");
    expect(site.getAttribute("rel")).toContain("noopener");
    expect(screen.getByText("bad").closest("a")?.getAttribute("href") ?? "").not.toContain("javascript");
  });

  it("does not load an image a message points at", () => {
    const { container } = show([{ type: "text", text: "![tracker](https://evil.example/pixel.png)" }]);
    expect(container.querySelector("img")).toBeNull();
    expect(container).toHaveTextContent("[image: tracker]");
  });
});

describe("a thinking block", () => {
  it("is a quiet collapsed row that says it is read-only, and opens to its text", async () => {
    show([{ type: "thinking", text: "Let me think about **this**.", signed: false }]);
    const summary = screen.getByText("Thinking. Read-only, and it can't move to other agents.");
    expect(screen.queryByText(/Let me think/)).not.toBeInTheDocument();
    await userEvent.click(summary);
    expect(await screen.findByText(/Let me think about/)).toBeInTheDocument();
  });
});

describe("a tool call", () => {
  const call: Block = { type: "tool_call", call_id: "c1", name: "Bash", input: { command: "ls -la", timeout: 5 } };

  it("is one collapsed line with the tool and a short summary of its input", () => {
    show([call]);
    expect(screen.getByText("Bash")).toBeInTheDocument();
    expect(screen.getByText("ls -la")).toBeInTheDocument();
    expect(screen.queryByText(/timeout/)).not.toBeInTheDocument();
  });

  it("opens to the whole input", async () => {
    show([call]);
    await userEvent.click(screen.getByText("Bash"));
    expect(await screen.findByText(/"timeout": 5/)).toBeInTheDocument();
  });
});

describe("a tool result", () => {
  it("says how long it is, and opens to its output", async () => {
    show([{ type: "tool_result", call_id: "c1", output: "line one\nline two\nline three", is_error: false }]);
    expect(screen.getByText("Result")).toBeInTheDocument();
    expect(screen.getByText("3 lines")).toBeInTheDocument();
    expect(screen.queryByText(/line two/)).not.toBeInTheDocument();
    await userEvent.click(screen.getByText("Result"));
    expect(await screen.findByText(/line two/)).toBeInTheDocument();
  });

  it("marks an error", () => {
    show([{ type: "tool_result", call_id: "c1", output: "boom", is_error: true }]);
    expect(screen.getByText("Error")).toBeInTheDocument();
    expect(screen.getByText("1 line")).toBeInTheDocument();
  });

  it("reads output made of blocks, and says when it is empty", async () => {
    show([
      {
        type: "tool_result",
        call_id: "c1",
        is_error: false,
        output: [
          { type: "text", text: "part one" },
          { type: "image", media_type: "image/png" },
        ],
      },
      { type: "tool_result", call_id: "c2", output: "", is_error: false },
    ]);
    expect(screen.getByText("empty")).toBeInTheDocument();
    await userEvent.click(nth(screen.getAllByText("Result"), 0));
    const body = await screen.findByText(/part one/);
    expect(body).toHaveTextContent("[image]");
  });
});

describe("an image block", () => {
  it("is described, not loaded", () => {
    const { container } = show([{ type: "image", media_type: "image/png", path: "/tmp/a.png" }]);
    expect(container.querySelector("img")).toBeNull();
    expect(container).toHaveTextContent("[Image, image/png: /tmp/a.png]");
  });
});

describe("the message around its blocks", () => {
  it("names the speaker and the time", () => {
    show([{ type: "text", text: "hi" }]);
    const article = screen.getByRole("article");
    expect(article.getAttribute("aria-label")).toMatch(/^claude-opus-5-5, /);
    expect(within(article).getByText("claude-opus-5-5")).toBeInTheDocument();
    expect(article.querySelector("time")).toHaveAttribute("datetime", "2026-12-16T10:00:00Z");
  });

  it("says which agent said it when the screen knows, as the design does: Claude, 09:12", () => {
    render(<MessageView message={message([{ type: "text", text: "hi" }])} speaker="Claude" />);
    const article = screen.getByRole("article");
    expect(article.getAttribute("aria-label")).toMatch(/^Claude, /);
    expect(within(article).getByText("Claude")).toBeInTheDocument();
    expect(within(article).queryByText("claude-opus-5-5")).not.toBeInTheDocument();
  });

  it("calls a user message 'You'", () => {
    show([{ type: "text", text: "hi" }], { role: "user", model: null, timestamp: null });
    expect(screen.getByRole("article", { name: "You" })).toBeInTheDocument();
  });

  it("shows the tokens, and says when they are an estimate", () => {
    show([{ type: "text", text: "hi" }], { usage: { input_tokens: 1200, output_tokens: 30, estimated: true } });
    expect(screen.getByText("about 1,200 in · 30 out")).toBeInTheDocument();
  });

  it("marks where the conversation branched", () => {
    const { unmount } = show([{ type: "text", text: "hi" }], { other_branches: 1 });
    expect(screen.getByText("1 other branch from here")).toBeInTheDocument();
    unmount();
    show([{ type: "text", text: "hi" }], { other_branches: 2 });
    expect(screen.getByText("2 other branches from here")).toBeInTheDocument();
  });

  it("marks a message a link pointed at", () => {
    render(<MessageView message={message([{ type: "text", text: "hi" }])} highlighted />);
    expect(screen.getByRole("article")).toHaveAttribute("data-highlighted", "true");
  });
});

describe("who wrote a message", () => {
  const card = () => screen.getByRole("article");

  it("tints what you typed and not what the agent wrote", () => {
    const { unmount } = show([{ type: "text", text: "merge it" }], { role: "user" });
    expect(card()).toHaveClass("bg-mine");
    unmount();
    show([{ type: "text", text: "Merged." }]);
    expect(card()).toHaveClass("bg-surface");
    expect(card()).not.toHaveClass("bg-mine");
  });

  it("outlines a tool result, which neither of you wrote", () => {
    show([{ type: "tool_result", call_id: "c1", output: "ok", is_error: false }], { role: "tool" });
    expect(card()).toHaveClass("border-dashed");
  });

  it("folds what the app added to your turn, and keeps your words", async () => {
    show([{ type: "text", text: "<system-reminder>be careful</system-reminder>\n\nmerge it" }], { role: "user" });
    expect(card()).toHaveClass("bg-mine");
    expect(screen.getByText("merge it")).toBeInTheDocument();
    expect(screen.queryByText("be careful")).not.toBeInTheDocument();
    await userEvent.click(screen.getByText("Added by the app, not typed by you"));
    expect(screen.getByText("be careful")).toBeInTheDocument();
  });

  it("does not call a turn yours when the app wrote all of it", () => {
    show([{ type: "text", text: "<task-notification>done</task-notification>" }], { role: "user" });
    expect(card()).not.toHaveClass("bg-mine");
    expect(screen.getByRole("article", { name: /^App/ })).toBeInTheDocument();
  });
});
