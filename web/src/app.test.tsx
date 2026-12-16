import { screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { json, renderApp, stubApi } from "./test-utils";

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("the app", () => {
  it("shows the product name", async () => {
    stubApi({ "/api/health": () => json({ status: "ok", version: "1.2.3" }) });
    renderApp("/");
    expect(await screen.findByRole("heading", { name: "Tether.ai" })).toBeInTheDocument();
  });

  it("shows the API version when the API answers", async () => {
    stubApi({ "/api/health": () => json({ status: "ok", version: "1.2.3" }) });
    renderApp("/");
    expect(await screen.findByText("API ok · version 1.2.3")).toBeInTheDocument();
  });

  it("says when the API is unreachable", async () => {
    stubApi({ "/api/health": () => new Response("", { status: 502 }) });
    renderApp("/");
    expect(await screen.findByText(/API unreachable/)).toBeInTheDocument();
  });
});
