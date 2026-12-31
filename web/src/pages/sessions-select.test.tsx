import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import { authStatus, json, renderApp, STATUS, stubApi } from "../test-utils";

afterEach(() => {
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});

const row = (index: number, agent = "claude") => ({
  key: `k${String(index)}`,
  agent,
  agent_name: agent,
  profile_id: `${agent}:~`,
  account_email: null,
  account_name: null,
  title: `Session ${String(index)}`,
  cwd: "/work/tether",
  created_at: "2026-12-01T10:00:00Z",
  updated_at: "2026-12-10T10:00:00Z",
  message_count: 12,
  size_bytes: 2048,
  est_tokens: null,
  models: [],
  surfaces: ["cli"],
  started_in: "cli",
  archived: false,
  listed_in: [],
  history_profiles: [],
  live: false,
  preview: null,
});

const account = (agent: string) => ({
  id: `${agent}:~`,
  agent,
  kind: "config-dir",
  label: null,
  path: `~/.${agent}`,
  email: null,
  name: null,
  org_name: null,
  capabilities: [],
  takes_sessions: true,
  sessions: 1,
});

const item = (index: number, extra: Record<string, unknown> = {}) => ({
  session: `k${String(index)}`,
  title: `Session ${String(index)}`,
  warnings: ["The original stays as it is."],
  cautions: [],
  code: null,
  problem: null,
  operation_id: null,
  next_command: null,
  ...extra,
});

const PLAN = {
  id: "p1",
  kind: "delete",
  title: "Delete 2 sessions",
  preview: [],
  warnings: [],
  cautions: [],
  snapshot_bytes: 0,
  expires_at: "2026-12-17T12:10:00Z",
};

/** A server with three sessions. `sent` collects what each writing request had in its body. */
function server(routes: Record<string, (request: Request) => Response | Promise<Response>> = {}, writes = true) {
  const sent: { path: string; body: unknown }[] = [];
  const record =
    (answer: () => Response) =>
    async (request: Request): Promise<Response> => {
      sent.push({ path: new URL(request.url).pathname, body: await request.json().catch(() => null) });
      return answer();
    };
  stubApi({
    "/api/auth/status": () => authStatus(false, "me"),
    "/api/system/status": () => json({ ...STATUS, writes_enabled: writes }),
    "/api/sessions/facets": () => json({ agents: [], accounts: [], projects: [], models: [], newest: null, shared: 0 }),
    "/api/sessions/in-use": () => json({ keys: [] }),
    "/api/sessions": () => json({ items: [row(1), row(2), row(3, "codex")], total: 3, next_cursor: null }),
    "/api/accounts": () => json({ accounts: [account("claude"), account("codex")] }),
    "/api/plans/delete": record(() => json(PLAN)),
    "/api/plans/p1/apply": record(() => json({ job_id: "j-delete" }, 202)),
    "/api/jobs/j-delete": () => json({ id: "j", status: "done", result: { operation_id: "op1" } }),
    "/api/operations/op1/undo": record(() => json({ job_id: "j-delete" }, 202)),
    "/api/sessions/export": record(
      () =>
        new Response("zip", {
          headers: { "content-type": "application/zip", "content-disposition": 'attachment; filename="two.zip"' },
        }),
    ),
    ...routes,
  });
  return { sent, record };
}

const box = (index: number) => screen.findByRole("checkbox", { name: `Select Session ${String(index)}` });
const bar = () => screen.findByRole("region", { name: "Selected sessions" });

async function select(...indexes: number[]) {
  const user = userEvent.setup();
  renderApp("/");
  await user.click(await screen.findByRole("button", { name: "Select sessions" }));
  for (const index of indexes) await user.click(await box(index));
  return user;
}

describe("selecting sessions", () => {
  it("ticks with the keyboard, says how many, and stops", async () => {
    server();
    const user = await select();
    expect(await screen.findByText("Tick the sessions you want.")).toHaveAttribute("role", "status");
    const first = await box(1);
    first.focus();
    await user.keyboard(" ");
    expect(first).toBeChecked();
    expect(within(await bar()).getByRole("status")).toHaveTextContent("1 session selected");

    const all = screen.getByRole<HTMLInputElement>("checkbox", { name: "Select all loaded sessions" });
    expect(all.indeterminate).toBe(true);
    await user.click(all);
    expect(await box(1)).not.toBeChecked();
    await user.click(all);
    expect(within(await bar()).getByRole("status")).toHaveTextContent("3 sessions selected");
    expect(all).toBeChecked();
    expect(all.indeterminate).toBe(false);

    await user.click(screen.getByRole("button", { name: "Clear" }));
    expect(screen.queryByRole("button", { name: "Delete" })).not.toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Stop selecting" }));
    expect(screen.queryByRole("checkbox")).not.toBeInTheDocument();
    expect(screen.queryByRole("region", { name: "Selected sessions" })).not.toBeInTheDocument();
  });

  it("deletes them as one change and offers one undo", async () => {
    const { sent } = server();
    const user = await select(1, 3);
    await user.click(within(await bar()).getByRole("button", { name: "Delete" }));
    await user.click(await screen.findByRole("button", { name: "Apply" }));
    await user.click(await screen.findByRole("button", { name: "Undo" }));
    expect(await screen.findByText("The sessions are back")).toBeInTheDocument();
    expect(sent.map((one) => one.path)).toEqual([
      "/api/plans/delete",
      "/api/plans/p1/apply",
      "/api/operations/op1/undo",
    ]);
    expect(sent[0]?.body).toEqual({ sessions: ["k1", "k3"] });
  });

  it("exports them as a zip, also where nothing can be changed", async () => {
    const { sent } = server({}, false);
    const save = vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(() => undefined);
    vi.stubGlobal("URL", Object.assign(URL, { createObjectURL: () => "blob:x", revokeObjectURL: () => undefined }));
    const user = await select(1, 2);
    const region = within(await bar());
    expect(region.getByRole("button", { name: "Delete" })).toBeDisabled();
    expect(region.getByRole("button", { name: "Send to another agent" })).toBeDisabled();
    await user.click(region.getByRole("button", { name: "Export" }));
    await user.click(await screen.findByRole("menuitem", { name: /^Markdown/ }));
    expect(await screen.findByText("Exported two.zip")).toBeInTheDocument();
    expect(save).toHaveBeenCalledOnce();
    expect(sent).toEqual([{ path: "/api/sessions/export", body: { sessions: ["k1", "k2"], format: "md" } }]);
  });

  it("sends them, says how each one went, and takes all of them back", async () => {
    let applied = false;
    const items = () => [
      item(1, applied ? { operation_id: "o1", next_command: "cd /work && codex resume 1" } : { cautions: ["Busy."] }),
      item(3, { code: "UNSUPPORTED", problem: "It is already a Codex session." }),
    ];
    const batch = () => json({ id: "b1", kind: "transfer", applied, snapshot_bytes: 2048, items: items() });
    const { sent, record } = server();
    const done = (result: unknown) => () => json({ id: "j", status: "done", result });
    server({
      "/api/batches/transfer": record(() => json({ job_id: "j-look" }, 202)),
      "/api/jobs/j-look": done({ batch_id: "b1" }),
      "/api/batches/b1": batch,
      "/api/batches/b1/apply": record(() => {
        applied = true;
        return json({ job_id: "j-send" }, 202);
      }),
      "/api/jobs/j-send": done({ batch_id: "b1" }),
      "/api/batches/b1/undo": record(() => json({ job_id: "j-undo" }, 202)),
      "/api/jobs/j-undo": done({ undone: 1, failed: [] }),
    });
    const user = await select(1, 3);
    await user.click(within(await bar()).getByRole("button", { name: "Send to another agent" }));
    await user.selectOptions(await screen.findByRole("combobox", { name: "Send to" }), "codex:~");
    await user.click(screen.getByRole("button", { name: "Preview" }));

    const list = await screen.findByRole("list", { name: "Sessions" });
    const lines = () => within(list).getAllByRole("listitem");
    expect(lines().map((line) => line.textContent)).toEqual([
      "Session 1Will be sentCheck first: Busy.",
      "Session 3Left outIt is already a Codex session.",
    ]);
    expect(screen.getByText("Copies for undo are kept first. They take 2.0 KB.")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Send 1 session" }));

    expect(await screen.findByRole("dialog", { name: "What was sent" })).toBeInTheDocument();
    expect(lines()[0]).toHaveTextContent("Session 1Sentcd /work && codex resume 1");
    expect(lines()[1]).toHaveTextContent("Not sent");
    await user.click(screen.getByRole("button", { name: "Close" }));
    await user.click(await screen.findByRole("button", { name: "Undo" }));
    expect(await screen.findByText("The new session is removed")).toBeInTheDocument();
    expect(sent).toEqual([
      { path: "/api/batches/transfer", body: { sessions: ["k1", "k3"], target: "codex:~" } },
      { path: "/api/batches/b1/apply", body: null },
      { path: "/api/batches/b1/undo", body: null },
    ]);
  });

  it("explains a refusal and lets the person choose again", async () => {
    server({ "/api/batches/handoff": () => json({ code: "INVALID_REQUEST", detail: "Pick fewer." }, 422) });
    const user = await select(1);
    await user.click(within(await bar()).getByRole("button", { name: "Send to another agent" }));
    await user.click(await screen.findByRole("radio", { name: "Short brief" }));
    await user.click(screen.getByRole("button", { name: "Preview" }));
    expect(await screen.findByText(/Pick fewer\./)).toHaveAttribute("role", "alert");
    await waitFor(() => {
      expect(screen.getByRole("button", { name: "Preview" })).toBeEnabled();
    });
  });
});
