// @vitest-environment jsdom
import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { cleanup, render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router";
import { afterEach, describe, expect, it } from "vitest";
import { stations } from "../app/content/stations";
import Home from "../app/routes/home";
import { Section } from "../app/components/docs/blocks";

afterEach(cleanup);

const read = (file: string) => readFileSync(resolve(process.cwd(), file), "utf8");

describe("claims that must agree with the rest of the site", () => {
  it("the home privacy band admits the one thing that can leave: a handoff written by a model", () => {
    render(<MemoryRouter basename="/tether-ai/" initialEntries={["/tether-ai/"]}><Home /></MemoryRouter>);
    const band = document.getElementById("privacy")!.textContent!;
    expect(band).toMatch(/handoff/i);
    expect(band).not.toMatch(/runs in your own browser/);
  });

  it("the undo station states the retention limit", () => {
    const undo = stations.find((s) => s.kind === "undo")!;
    expect(undo.body).toMatch(/30 days/);
    expect(undo.body).not.toMatch(/until you no longer need/);
  });

  it("the server address is said to be the default, not a rule", () => {
    expect(read("app/routes/privacy.tsx")).toMatch(/127\.0\.0\.1<\/Code> by default/);
    expect(read("app/routes/docs/guides/sign-in.tsx")).toMatch(/127\.0\.0\.1<\/Code> by default/);
  });

  it("session keys are described as in the command reference", () => {
    expect(read("app/routes/docs/guides/find-sessions.tsx")).not.toMatch(/first six characters/);
  });

  it("the restore window names its size limit too", () => {
    expect(read("app/routes/docs/guides/prune-and-fork.tsx")).not.toMatch(/restore it<\/Link> for 30 days/);
  });
});

describe("the build and the docs landmarks", () => {
  it("pnpm build type-checks first, as the SDD says", () => {
    expect(JSON.parse(read("package.json")).scripts.build).toMatch(/^pnpm typecheck && /);
  });

  it("a docs section is not a named landmark of its own", () => {
    render(
      <Section id="a" title="A">
        <p>text</p>
      </Section>,
    );
    expect(screen.queryAllByRole("region")).toHaveLength(0);
  });

  it("the search hint is not a fixed Ctrl", () => {
    expect(read("app/components/docs/SearchDialog.tsx")).toMatch(/⌘/);
  });
});
