import { render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { App } from "./App";

function mockFetch(response: Response | Error) {
  vi.stubGlobal(
    "fetch",
    vi.fn(() => (response instanceof Error ? Promise.reject(response) : Promise.resolve(response))),
  );
}

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("App", () => {
  it("shows the product name", () => {
    mockFetch(new Response(JSON.stringify({ status: "ok", version: "1.2.3" })));
    render(<App />);
    expect(screen.getByRole("heading", { name: "Tether.ai" })).toBeInTheDocument();
  });

  it("shows the API version when the API answers", async () => {
    mockFetch(new Response(JSON.stringify({ status: "ok", version: "1.2.3" })));
    render(<App />);
    expect(await screen.findByText("API ok · version 1.2.3")).toBeInTheDocument();
  });

  it("says when the API is unreachable", async () => {
    mockFetch(new Response("", { status: 502 }));
    render(<App />);
    expect(await screen.findByText(/API unreachable/)).toBeInTheDocument();
  });
});
