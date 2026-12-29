import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { json, renderWithProviders, stubApi } from "../../test-utils";
import { BriefField } from "./brief-field";

afterEach(() => {
  vi.unstubAllGlobals();
});

const CHECK = {
  provider: "Anthropic",
  url: "https://api.anthropic.com",
  model: "m-1",
  is_local: false,
  is_encrypted: true,
  characters: 41200,
  left_out: 0,
  found: [],
  confirm: "c".repeat(64),
};

function Field() {
  const [text, setText] = useState<string | null>(null);
  return <BriefField sessionKey="abc" text={text} onChange={setText} />;
}

function show(over: { model?: object | null; check?: object; answer?: () => Response } = {}) {
  const sent: unknown[] = [];
  const checked: unknown[] = [];
  const model = over.model === undefined ? { url: CHECK.url, model: "m-1", problem: null } : over.model;
  stubApi({
    "POST /api/sessions/abc/handoff": () => json({ text: "By rules", model }),
    "POST /api/sessions/abc/handoff/model/check": async (request) => {
      checked.push(await request.json());
      return json({ ...CHECK, ...over.check });
    },
    "POST /api/sessions/abc/handoff/model": async (request) => {
      sent.push(await request.json());
      return over.answer?.() ?? json({ text: "By the model", problem: null });
    },
  });
  renderWithProviders(<Field />);
  return { sent, checked };
}

describe("ModelBrief", () => {
  it("is not there when no model is set up, and says what is missing when one is not ready", async () => {
    show({ model: null });
    expect(await screen.findByLabelText("Brief")).toHaveValue("By rules");
    expect(screen.queryByText(/model/i)).not.toBeInTheDocument();
  });

  it("says why the model cannot be asked", async () => {
    show({ model: { url: "", model: "", problem: "ANTHROPIC_API_KEY is not set." } });
    expect(await screen.findByText(/ANTHROPIC_API_KEY is not set/)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /write it/ })).not.toBeInTheDocument();
  });

  it("shows the address, the size and what is hidden before anything is sent", async () => {
    const found = [
      { conversation: 3, records: 0, left: 0 },
      { conversation: 0, records: 0, left: 0 },
    ];
    const { sent, checked } = show({ check: { found, left_out: 12 } });
    await userEvent.click(await screen.findByRole("button", { name: "Let m-1 write it" }));
    await userEvent.type(screen.getByLabelText(/must not be sent/), "Hunter22\nMissing");
    await userEvent.click(screen.getByRole("button", { name: "See what would be sent" }));

    expect(await screen.findByText("https://api.anthropic.com")).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: /another company or computer/ })).toHaveFocus();
    expect(screen.getByText(/41,200 characters, without 12 messages/)).toBeInTheDocument();
    const [first, second] = within(screen.getByRole("list", { name: "Text that is hidden" })).getAllByRole("listitem");
    expect(first).toHaveTextContent("Hunter22 hidden 3 times");
    expect(second).toHaveTextContent("Missing Not found");
    expect(checked).toEqual([{ hide_texts: ["Hunter22", "Missing"] }]);
    expect(sent).toEqual([]);

    await userEvent.click(screen.getByRole("button", { name: "Send it" }));
    expect(await screen.findByDisplayValue("By the model")).toBeInTheDocument();
    expect(sent).toEqual([{ hide_texts: ["Hunter22", "Missing"], confirm: CHECK.confirm }]);
    expect(screen.getByRole("button", { name: "Let m-1 write it" })).toBeInTheDocument();
  });

  it("warns when nothing is hidden and when the address is not encrypted, and Back sends nothing", async () => {
    const { sent } = show({ check: { is_encrypted: false } });
    await userEvent.click(await screen.findByRole("button", { name: "Let m-1 write it" }));
    await userEvent.click(screen.getByRole("button", { name: "See what would be sent" }));
    expect(await screen.findByText("Nothing in it is hidden.")).toBeInTheDocument();
    expect(screen.getByText(/starts with http/)).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Back" }));
    await userEvent.click(screen.getByRole("button", { name: "Keep the rules" }));
    expect(screen.getByLabelText("Brief")).toHaveValue("By rules");
    expect(sent).toEqual([]);
  });

  it("keeps the brief with the person's changes when the model writes nothing, and says why", async () => {
    show({ answer: () => json({ text: "By rules", problem: "The model declined to summarise this session." }) });
    await userEvent.type(await screen.findByLabelText("Brief"), ", and mine");
    await userEvent.click(screen.getByRole("button", { name: "Let m-1 write it" }));
    await userEvent.click(screen.getByRole("button", { name: "See what would be sent" }));
    await userEvent.click(await screen.findByRole("button", { name: "Send it" }));
    expect(await screen.findByRole("alert")).toHaveTextContent(/declined.*still the one from before/);
    expect(screen.getByLabelText("Brief")).toHaveValue("By rules, and mine");
    expect(screen.getByText(/made by rules/)).toBeInTheDocument();
  });

  it("asks to look again when the session went on since", async () => {
    show({
      answer: () =>
        json({ type: "about:blank", title: "t", status: 409, code: "HASH_CONFLICT", detail: "Look again." }, 409),
    });
    await userEvent.click(await screen.findByRole("button", { name: "Let m-1 write it" }));
    await userEvent.click(screen.getByRole("button", { name: "See what would be sent" }));
    await userEvent.click(await screen.findByRole("button", { name: "Send it" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Look again.");
    expect(screen.getByRole("button", { name: "See what would be sent" })).toBeEnabled();
    expect(screen.getByLabelText("Brief")).toHaveValue("By rules");
  });
});
