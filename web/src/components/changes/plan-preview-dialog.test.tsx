import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import { json, stubApi } from "../../test-utils";
import type { Plan } from "../../lib/changes";
import { PlanPreviewDialog } from "./plan-preview-dialog";

afterEach(() => {
  vi.unstubAllGlobals();
});

const PLAN: Plan = {
  id: "plan-1",
  kind: "rename",
  title: "Rename “Fix the login bug”",
  preview: [
    {
      path: "/home/me/.claude/projects/p/s.jsonl",
      change: "change",
      summary: "Change the title line",
      diff: '- {"title":"Fix the login bug"}\n+ {"title":"Login"}',
    },
  ],
  warnings: [],
  cautions: ["Claude Code may have this session open. If you are unsure, close it before you go on."],
  snapshot_bytes: 0,
  expires_at: "2026-12-17T12:10:00Z",
};

function show(
  plan: Plan | null,
  handlers: { onClose?: () => void; onRebuild?: () => void; onApplied?: (id: string) => void } = {},
) {
  return render(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
      <PlanPreviewDialog plan={plan} onClose={handlers.onClose ?? vi.fn()} {...handlers} />
    </QueryClientProvider>,
  );
}

const JOB_DONE = { id: "j1", status: "done", result: { operation_id: "op-9" }, error: null, error_code: null };

describe("the plan preview", () => {
  it("says how much space the copy for undo takes, and nothing when there is none", () => {
    show({ ...PLAN, snapshot_bytes: 3 * 1024 * 1024 });
    expect(screen.getByText("A copy for undo is kept first. It takes 3.0 MB.")).toBeInTheDocument();
    cleanup();
    show(PLAN);
    expect(screen.queryByText(/copy for undo/)).not.toBeInTheDocument();
  });

  it("shows nothing for no plan", () => {
    show(null);
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  });

  it("says what happens to each file, with the difference on demand, and shows the points to consider", () => {
    show(PLAN);
    const dialog = screen.getByRole("dialog", { name: "Rename “Fix the login bug”" });
    expect(
      within(dialog).getByText(
        "Nothing has been changed yet. Check what will happen, then apply it. You can undo it for 5 seconds after that.",
      ),
    ).toBeInTheDocument();
    expect(within(dialog).getByText("/home/me/.claude/projects/p/s.jsonl")).toBeInTheDocument();
    expect(within(dialog).getByText("Change the title line")).toBeInTheDocument();
    expect(within(dialog).getByText("Show the difference")).toBeInTheDocument();
    expect(within(dialog).getByText(/may have this session open/)).toBeInTheDocument();
  });

  it("shows several notes as one calm list under “Points to consider”, not as one alert each", () => {
    show({
      ...PLAN,
      warnings: [
        "996 messages carried over.",
        "482 tool calls carried as hidden assistant context: the model reads them and the conversation does not show them.",
        "The original Codex session stays as it is.",
      ],
    });
    const dialog = screen.getByRole("dialog");
    expect(within(dialog).getByRole("heading", { name: "Points to consider" })).toBeInTheDocument();
    const points = within(dialog).getByRole("region", { name: "Points to consider" });
    expect(within(points).getAllByRole("list")).toHaveLength(1);
    expect(within(points).getAllByRole("listitem")).toHaveLength(4);
    expect(within(dialog).queryByRole("status")).not.toBeInTheDocument();
    expect(within(dialog).queryByRole("alert")).not.toBeInTheDocument();
  });

  it("puts a caution first with a lead-in, so it stands out from the plain points", () => {
    show({ ...PLAN, warnings: ["996 messages carried over."] });
    const items = within(screen.getByRole("region", { name: "Points to consider" })).getAllByRole("listitem");
    expect(items[0]).toHaveTextContent(/^Check first: Claude Code may have this session open/);
    expect(items[1]).toHaveTextContent("996 messages carried over.");
    expect(items[1]).not.toHaveTextContent("Check first");
  });

  it("folds the plain points past the first three, and never a caution", () => {
    const notes = ["one", "two", "three", "four", "five"].map((word) => `Point ${word}.`);
    show({ ...PLAN, warnings: notes });
    const dialog = screen.getByRole("dialog");
    expect(within(dialog).getByText("Show 2 more points")).toBeInTheDocument();
    expect(within(dialog).getByText(/may have this session open/)).toBeVisible();
    expect(within(dialog).getByText("Point three.")).toBeVisible();
    expect(within(dialog).getByText("Point four.")).not.toBeVisible();
  });

  it("shows no section for a plan with nothing to say", () => {
    show({ ...PLAN, warnings: [], cautions: [] });
    expect(screen.queryByText("Points to consider")).not.toBeInTheDocument();
  });

  it("applies the plan, waits for the job and tells what was written", async () => {
    const fetchMock = stubApi({
      "POST /api/plans/plan-1/apply": () => json({ job_id: "j1" }, 202),
      "/api/jobs/j1": () => json(JOB_DONE),
    });
    const onApplied = vi.fn();
    const onClose = vi.fn();
    show(PLAN, { onApplied, onClose });
    await userEvent.click(screen.getByRole("button", { name: "Apply" }));
    await vi.waitFor(() => {
      expect(onApplied).toHaveBeenCalledWith("op-9");
    });
    expect(onClose).toHaveBeenCalled();
    expect(fetchMock).toHaveBeenCalledTimes(2);
  });

  it("explains a file that changed, names it and offers a new plan instead of Apply", async () => {
    stubApi({
      "POST /api/plans/plan-1/apply": () =>
        json(
          {
            title: "A file changed",
            status: 409,
            code: "HASH_CONFLICT",
            detail: "These files changed since the plan was made.",
            errors: [{ path: "/home/me/.claude/history.jsonl" }],
          },
          409,
          { "content-type": "application/problem+json" },
        ),
    });
    const onRebuild = vi.fn();
    show(PLAN, { onRebuild });
    await userEvent.click(screen.getByRole("button", { name: "Apply" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("These files changed since the plan was made.");
    expect(screen.getByText("/home/me/.claude/history.jsonl")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Apply" })).toBeDisabled();
    await userEvent.click(screen.getByRole("button", { name: "Build the plan again" }));
    expect(onRebuild).toHaveBeenCalled();
  });

  it("says why a change is blocked once: the refusal replaces the caution that said the same", async () => {
    const reason = "codex is in use: the Codex app server's pid file names pid 41";
    stubApi({
      "POST /api/plans/plan-1/apply": () =>
        json({ title: "In use", status: 409, code: "LIVE_TARGET", detail: reason }, 409, {
          "content-type": "application/problem+json",
        }),
    });
    show({
      ...PLAN,
      warnings: ["996 messages carried over."],
      cautions: [`${reason}. Close it before you apply this.`],
    });
    expect(screen.getByText(/Close it before you apply this/)).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Apply" }));
    expect(await screen.findByRole("alert")).toHaveTextContent(reason);
    expect(screen.getAllByText(new RegExp(reason))).toHaveLength(1);
    expect(screen.getByText("996 messages carried over.")).toBeInTheDocument();
  });

  it("says why a write that was rolled back failed", async () => {
    stubApi({
      "POST /api/plans/plan-1/apply": () => json({ job_id: "j1" }, 202),
      "/api/jobs/j1": () =>
        json({
          id: "j1",
          status: "failed",
          result: null,
          error: "The result did not read back; every file was put back.",
          error_code: "VERIFY_FAILED",
        }),
    });
    show(PLAN);
    await userEvent.click(screen.getByRole("button", { name: "Apply" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("every file was put back");
    expect(screen.getByRole("button", { name: "Apply" })).toBeEnabled();
  });

  it("wants a typed word before it deletes more than ten files", async () => {
    const many: Plan = {
      ...PLAN,
      preview: Array.from({ length: 11 }, (_, i) => ({
        path: `/home/me/.claude/projects/p/${String(i)}.jsonl`,
        change: "delete" as const,
        summary: "Move to the trash",
        diff: null,
      })),
    };
    show(many);
    const apply = screen.getByRole("button", { name: "Apply" });
    expect(apply).toBeDisabled();
    await userEvent.type(screen.getByLabelText(/Type apply to go ahead/), "apply");
    expect(apply).toBeEnabled();
  });

  it("closes without writing when Cancel is pressed", async () => {
    const fetchMock = stubApi({});
    const onClose = vi.fn();
    show(PLAN, { onClose });
    await userEvent.click(screen.getByRole("button", { name: "Cancel" }));
    expect(onClose).toHaveBeenCalled();
    expect(fetchMock).not.toHaveBeenCalled();
  });
});
