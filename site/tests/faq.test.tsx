// @vitest-environment jsdom
import { cleanup, render, screen } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router";
import { afterEach, describe, expect, it } from "vitest";
import DocsLayout from "../app/routes/docs/layout";
import Faq from "../app/routes/docs/reference/faq";

afterEach(cleanup);

describe("the FAQ", () => {
  it("says how Tether.ai differs from a front end for running agents, claiming nothing about the other product's gaps", () => {
    render(
      <MemoryRouter basename="/tether-ai/" initialEntries={["/tether-ai/docs/reference/faq/"]}>
        <Routes>
          <Route element={<DocsLayout />}>
            <Route path="/docs/reference/faq/" element={<Faq />} />
          </Route>
        </Routes>
      </MemoryRouter>,
    );
    const heading = screen.getByRole("heading", { level: 2, name: "Is Tether.ai like T3 Code?" });
    const answer = heading.parentElement!.textContent!;
    expect(answer).toMatch(/front end for running agents/);
    expect(answer).toMatch(/Tether\.ai doesn't run agents/);
    expect(answer).toMatch(/used together/);
    expect(answer).not.toMatch(/doesn't (do|have|offer)|lacks|no cross-agent/i);
  });
});
