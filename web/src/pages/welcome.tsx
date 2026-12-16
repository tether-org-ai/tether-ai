import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useNavigate } from "@tanstack/react-router";
import { AlertTriangle } from "lucide-react";
import { useState, type SubmitEvent } from "react";

import { AgentMark } from "../components/agent-mark";
import mark from "../assets/tether-mark-on-dark.svg";
import { Spinner } from "../components/ui/spinner";
import { accountsQuery, setLabel, type Account } from "../lib/accounts";
import { systemStatusQuery } from "../lib/auth";
import { useEventStream } from "../lib/events";
import { formatCount } from "../lib/format";
import { describeError } from "../lib/problem";

const plural = (n: number, one: string, many: string) => `${formatCount(n)} ${n === 1 ? one : many}`;

/** What the agents panel says under an agent's name: its folders and accounts, and its version. */
function detailOf(accounts: Account[], fallbackVersion: string | null): string {
  const folders = accounts.filter((account) => account.kind !== "desktop-account").length;
  const desktop = accounts.length - folders;
  const parts = [
    ...(folders > 0 ? [plural(folders, "folder", "folders")] : []),
    ...(desktop > 0 ? [plural(desktop, "account", "accounts")] : []),
  ];
  const version = accounts.find((account) => account.agent_version !== null)?.agent_version ?? fallbackVersion;
  const text = `${folders > 0 && desktop > 0 ? "CLI and Desktop: " : ""}${parts.join(", ")}`;
  return version === null ? text : `${text}, version ${version}`;
}

/**
 * What a profile is, for the box that names it: where it lives, or whose account it is. An agent that has both a
 * command-line folder and a desktop account says which is which.
 */
function whereOf(account: Account, both: boolean): string {
  if (account.kind !== "desktop-account") return `${account.agent_name}${both ? " CLI" : ""} in ${account.root}`;
  return `${account.agent_name}${both ? " Desktop" : ""} account, ${account.email ?? account.root}`;
}

function ProfileForm({ accounts }: { accounts: Account[] }) {
  const queryClient = useQueryClient();
  const navigate = useNavigate();
  const [texts, setTexts] = useState<Record<string, string>>(() =>
    Object.fromEntries(accounts.map((account) => [account.id, account.label ?? ""])),
  );
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [busy, setBusy] = useState(false);
  const desktopAgents = new Set(accounts.filter((a) => a.kind === "desktop-account").map((a) => a.agent));
  const folderAgents = new Set(accounts.filter((a) => a.kind !== "desktop-account").map((a) => a.agent));

  async function submit(event: SubmitEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setErrors({});
    const changed = accounts.filter((account) => (texts[account.id] ?? "").trim() !== (account.label ?? ""));
    const failures = await Promise.all(
      changed.map(async (account): Promise<[string, string] | null> => {
        try {
          await setLabel(account.id, (texts[account.id] ?? "").trim() || null);
          return null;
        } catch (error) {
          return [account.id, describeError(error)];
        }
      }),
    );
    if (changed.length > 0) {
      await queryClient.invalidateQueries({ queryKey: ["accounts"] });
      // The label is part of what sessions show for their account.
      void queryClient.invalidateQueries({ queryKey: ["sessions"] });
    }
    setBusy(false);
    const failed = Object.fromEntries(failures.filter((failure) => failure !== null));
    if (Object.keys(failed).length > 0) {
      setErrors(failed);
      return;
    }
    await navigate({ to: "/" });
  }

  return (
    <form
      onSubmit={(event) => void submit(event)}
      noValidate
      className="box-content flex min-w-0 flex-[1_1_380px] flex-col gap-[18px] rounded-dialog bg-surface p-7 text-ink"
    >
      <div>
        <h2 className="text-[20px] font-semibold">Name your profiles</h2>
        <p className="mt-1.5 leading-5 text-quiet">
          {plural(accounts.length, "profile was", "profiles were")} found across{" "}
          {plural(new Set(accounts.map((account) => account.agent)).size, "agent", "agents")}. Short names make them
          easy to tell apart.
        </p>
      </div>
      {accounts.map((account) => {
        const error = errors[account.id];
        const id = `profile-${account.id}`;
        return (
          <div key={account.id} className="flex flex-col gap-1.5">
            <label htmlFor={id} className="flex items-center gap-2 text-[13px] text-quiet">
              <AgentMark agent={account.agent} className="size-4" />
              {whereOf(account, desktopAgents.has(account.agent) && folderAgents.has(account.agent))}
            </label>
            <input
              id={id}
              type="text"
              value={texts[account.id] ?? ""}
              onChange={(event) => {
                setTexts((current) => ({ ...current, [account.id]: event.target.value }));
              }}
              maxLength={80}
              aria-invalid={error !== undefined || undefined}
              aria-describedby={error === undefined ? undefined : `${id}-error`}
              className={`box-content h-[42px] rounded-button border bg-surface px-3 text-[15px] text-ink ${
                error === undefined ? "border-control-edge" : "border-danger"
              }`}
            />
            {error !== undefined && (
              <p id={`${id}-error`} role="alert" className="text-label text-danger">
                {error}
              </p>
            )}
          </div>
        );
      })}
      <button
        type="submit"
        disabled={busy}
        aria-busy={busy || undefined}
        className="mt-1.5 flex h-[46px] items-center justify-center rounded-[9px] bg-ink text-[15px] font-semibold text-white disabled:opacity-60"
      >
        Open my sessions
      </button>
      <p className="text-center text-[13px] text-quiet">You can change names later in Accounts.</p>
    </form>
  );
}

/**
 * `/welcome`: the first screen after setup, on the design's ink page (SDD 13.2). What was found on this computer, what
 * needs attention, and a form to name the profiles before going on to the sessions.
 */
export function WelcomePage() {
  // The shell keeps the page current while a scan runs; this screen is outside the shell, so it listens itself.
  useEventStream(useQueryClient());
  const status = useQuery(systemStatusQuery);
  const accounts = useQuery(accountsQuery);
  const found = status.data?.adapters.filter((adapter) => adapter.profiles > 0) ?? [];
  const missing = status.data?.adapters.filter((adapter) => adapter.profiles === 0) ?? [];
  const sessions = status.data?.index.sessions ?? 0;
  const scanning = status.data?.index.scan?.running === true;

  return (
    <main className="min-h-full bg-ink px-8 py-14 text-[14px] leading-[normal] text-rail-bright">
      <div className="mx-auto flex max-w-[1160px] flex-wrap items-start gap-12">
        <div className="flex min-w-0 flex-[1_1_420px] flex-col gap-7">
          <div className="flex items-center gap-[10px]">
            <img src={mark} alt="" width={45} height={45} className="m-[-4.5px] block flex-none" />
            <span className="font-display text-[22px] font-semibold text-white">tether.ai</span>
          </div>

          {status.isPending && <Spinner label="Looking for your agents" />}
          {status.isError && (
            <p role="alert" className="text-caution-line">
              {describeError(status.error)}
            </p>
          )}
          {status.isSuccess && (
            <>
              <h1 className="max-w-[560px] font-display text-[52px] leading-[58px] font-semibold text-white">
                {scanning
                  ? `Reading sessions: ${formatCount(sessions)} so far`
                  : `Found ${plural(found.length, "agent", "agents")} and ${plural(sessions, "session", "sessions")} on this computer`}
              </h1>
              <p className="max-w-[520px] text-[17px] leading-[27px] text-rail-text">
                tether.ai reads them where they are. In this version it changes nothing, and nothing leaves this
                computer.
              </p>

              {found.length === 0 ? (
                <p className="max-w-[560px] text-rail-text">No agents were found on this computer.</p>
              ) : (
                <ul aria-label="Agents found" className="m-0 max-w-[560px] list-none rounded-dialog bg-first-run py-2">
                  {found.map((adapter) => {
                    const mine = accounts.data?.filter((account) => account.agent === adapter.id) ?? [];
                    return (
                      <li key={adapter.id} className="flex items-center gap-4 px-5 py-[14px]">
                        <span className="grid size-[38px] flex-none place-items-center rounded-[9px] bg-white">
                          <AgentMark agent={adapter.id} className="size-6" />
                        </span>
                        <div className="min-w-0 flex-1">
                          <div className="font-semibold text-white">{adapter.name}</div>
                          <div className="text-[13px] text-rail-quiet">
                            {accounts.isSuccess
                              ? detailOf(mine, adapter.version)
                              : plural(adapter.profiles, "profile", "profiles")}
                          </div>
                        </div>
                        <div className="text-right tabular-nums">
                          <div className="font-medium text-white">
                            {formatCount(mine.reduce((sum, account) => sum + account.sessions, 0))}
                          </div>
                          <div className="text-label text-rail-quiet">sessions</div>
                        </div>
                      </li>
                    );
                  })}
                </ul>
              )}
              {missing.length > 0 && (
                <p className="max-w-[560px] text-[13px] text-rail-quiet">
                  Not found on this computer: {missing.map((adapter) => adapter.name).join(", ")}.
                </p>
              )}

              {status.data.warnings.map((warning) => (
                <div
                  key={`${warning.code}:${warning.agent ?? ""}:${warning.message}`}
                  role="status"
                  className="flex max-w-[560px] gap-3 rounded-panel border border-first-run-edge px-4 py-[14px] leading-[21px] text-caution-line"
                >
                  <AlertTriangle aria-hidden="true" className="mt-0.5 size-[18px] flex-none" />
                  <span>{warning.message}</span>
                </div>
              ))}
            </>
          )}
        </div>

        {accounts.isPending && <Spinner label="Reading the profiles" />}
        {accounts.isError && (
          <p role="alert" className="text-caution-line">
            {describeError(accounts.error)}
          </p>
        )}
        {accounts.isSuccess &&
          (accounts.data.length === 0 ? (
            <p className="min-w-0 flex-[1_1_380px] text-rail-text">No agent profiles were found on this computer.</p>
          ) : (
            <ProfileForm accounts={accounts.data} />
          ))}
      </div>
    </main>
  );
}
