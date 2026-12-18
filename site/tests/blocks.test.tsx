// @vitest-environment jsdom
import { act, cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { Code, Kbd, Note, Path, Section, Steps, Table } from "../app/components/docs/blocks";
import { CodeBlock } from "../app/components/docs/CodeBlock";
import { FileTree } from "../app/components/docs/FileTree";
import { Screen } from "../app/components/docs/Screen";
import { violations } from "./a11y";

afterEach(() => {
  cleanup();
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

const clipboard = (writeText: () => Promise<void>) => vi.stubGlobal("navigator", { ...navigator, clipboard: { writeText } });

describe("CodeBlock", () => {
  it("copies its code and says so for two seconds", async () => {
    vi.useFakeTimers();
    const writeText = vi.fn(() => Promise.resolve());
    clipboard(writeText);
    render(<CodeBlock code={"uvx tether-hub\n"} />);
    await act(async () => fireEvent.click(screen.getByRole("button", { name: "Copy" })));
    expect(writeText).toHaveBeenCalledWith("uvx tether-hub");
    expect(screen.getByRole("button").textContent).toBe("Copied");
    act(() => vi.advanceTimersByTime(2000));
    expect(screen.getByRole("button").textContent).toBe("Copy");
  });

  it("does not claim a copy the browser refused", async () => {
    clipboard(() => Promise.reject(new Error("denied")));
    render(<CodeBlock code="tether list" />);
    await act(async () => fireEvent.click(screen.getByRole("button", { name: "Copy" })));
    expect(screen.getByRole("button").textContent).toBe("Copy failed");
  });
});

it("links a section heading to itself", () => {
  render(<Section id="install" title="Install it" />);
  expect(screen.getByRole("link", { name: "Install it" }).getAttribute("href")).toBe("#install");
  expect(screen.getByRole("heading", { level: 2, name: "Install it" }).id).toBe("install");
});

it("numbers steps with an ordered list", () => {
  render(
    <Steps>
      <li>one</li>
      <li>two</li>
    </Steps>,
  );
  expect(screen.getByRole("list").tagName).toBe("OL");
});

it("nests a file tree as lists inside lists", () => {
  const { container } = render(
    <FileTree label="Data folder" entries={[{ name: "~/.tether/", children: [{ name: "tether.db", note: "the index" }] }]} />,
  );
  expect(container.querySelector("ul ul")?.textContent).toContain("tether.db");
  expect(container.textContent).toContain("the index");
});

it("uses every block on one page without axe violations", async () => {
  const { container } = render(
    <main>
      <h1>Blocks</h1>
      <Section id="all" title="All of them">
        <p>
          Run <Code>tether list</Code>, press <Kbd>Ctrl</Kbd>, open <Path>~/.tether/</Path>.
        </p>
        <CodeBlock code="tether list" lang="shell" />
        <Steps>
          <li>Install</li>
        </Steps>
        <Note>Keep a backup.</Note>
        <Table label="Commands" head={["Command", "Does"]} rows={[[<Code key="c">list</Code>, "Lists sessions"]]} />
        <FileTree label="Data folder" entries={[{ name: "tether.db" }]} />
        <Screen src="/x.png" alt="The Sessions screen" width={10} height={10} />
      </Section>
    </main>,
  );
  expect(screen.getByRole("complementary", { name: "Note" })).toBeTruthy();
  expect(screen.getByRole("table", { name: "Commands" })).toBeTruthy();
  expect(await violations(container)).toEqual([]);
});
