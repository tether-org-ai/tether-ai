// Small HTML mockups of the app, one per station. Pictures, not controls: nothing inside can be used or read out.
import type { LogoId } from "../content/agents";
import type { Station } from "../content/stations";
import { AgentLogo } from "./AgentLogo";

const LABELS: Record<Station["kind"], string> = {
  search: "A search for flaky test finds three sessions, one each from Claude Code, Codex and Cursor",
  read: "The session viewer showing a question, a collapsed thought, a bash command with its output and the answer",
  move: "A session moving from Claude Code to Codex, with its messages and tool calls converted",
  sync: "A table of MCP servers by agent: one missing from Codex and one that differs in Cursor",
  share: "A .tether file with the text you chose hidden, ready to open in Claude Code or Codex",
  undo: "A list of recent changes, each with an Undo button",
};

const row = "flex justify-between gap-3";
const good = "font-medium text-good";
const pill = "inline-flex items-center gap-1.5 rounded-full bg-page px-2.5 py-1 text-ink";
const button = "rounded-[10px] border border-track bg-surface px-3.5 py-2 font-medium whitespace-nowrap text-ink";

function Hit({ logo, meta, children }: { logo: LogoId; meta: string; children: React.ReactNode }) {
  return (
    <div className="flex items-center gap-3 border-b border-hair px-3.5 py-3 last:border-0">
      <AgentLogo id={logo} size={20} />
      <div className="min-w-0">
        <div className="font-medium">{children}</div>
        <div className="mt-0.5 text-xs text-quiet">{meta}</div>
      </div>
    </div>
  );
}

const Match = ({ children }: { children: string }) => <mark className="rounded-[3px] bg-match text-inherit">{children}</mark>;

function Search() {
  return (
    <>
      <div className="flex items-center gap-2.5 rounded-xl border-2 border-focus px-3.5 py-2.5">
        <svg width="18" height="18" viewBox="0 0 24 24" fill="none" className="stroke-quiet" strokeWidth="2">
          <circle cx="11" cy="11" r="7" />
          <path d="M20 20l-4-4" />
        </svg>
        <span className="min-w-0 flex-1 text-[15px]">flaky test</span>
        <span className="text-xs text-quiet">3 sessions</span>
      </div>
      <div className="flex flex-col rounded-xl bg-page">
        <Hit logo="claude" meta="Claude Code, api-server, yesterday">
          Fix <Match>flaky test</Match> in auth CI
        </Hit>
        <Hit logo="codex" meta="Codex, api-server, Monday">
          Why is the upload <Match>test flaky</Match> on Linux
        </Hit>
        <Hit logo="cursor" meta="Cursor, web, last week">
          Retry the <Match>flaky</Match> e2e <Match>test</Match>
        </Hit>
      </div>
    </>
  );
}

function Read() {
  return (
    <>
      <div className="flex items-center gap-2.5 border-b border-hair pb-3">
        <AgentLogo id="claude" size={20} />
        <span className="font-semibold">Fix flaky auth test</span>
        <span className="ml-auto text-xs text-quiet">Claude Code</span>
      </div>
      <div className="max-w-[80%] self-end rounded-[14px] rounded-br-[4px] bg-page px-3.5 py-2.5">
        Why does the auth test only fail in CI?
      </div>
      <div className="flex items-center gap-2 text-[13px] text-quiet">
        <svg width="14" height="14" viewBox="0 0 24 24" fill="none" className="stroke-quiet" strokeWidth="2">
          <path d="M9 6l6 6-6 6" />
        </svg>
        Thinking, 6 seconds
      </div>
      <div className="flex flex-col gap-1.5 rounded-xl bg-night px-3.5 py-3 font-mono text-[13px] text-on-night">
        <div className="text-[#9fe8df]">bash</div>
        <div>pytest tests/auth -k token</div>
        <div className="text-[#c3cbd9]">1 failed, 23 passed in 4.1s</div>
      </div>
      <div className="leading-[1.55]">The token check runs before the clock is mocked, so it fails whenever CI is slower than a second.</div>
    </>
  );
}

function Tile({ logo, name, note }: { logo: LogoId; name: string; note: string }) {
  return (
    <div className="flex flex-col items-start gap-2 rounded-[14px] bg-page p-4">
      <AgentLogo id={logo} size={30} />
      <div className="font-semibold">{name}</div>
      <div className="text-xs text-quiet">{note}</div>
    </div>
  );
}

function Move() {
  return (
    <>
      <div className="grid grid-cols-[minmax(0,1fr)_76px_minmax(0,1fr)] items-center">
        <Tile logo="claude" name="Claude Code" note="work account" />
        <svg viewBox="0 0 76 24" width="76" height="24">
          <path d="M10 12H64" className="stroke-ink" strokeWidth="4" />
          <circle cx="10" cy="12" r="8" className="fill-blue" />
          <circle cx="64" cy="12" r="6" className="fill-surface stroke-mint" strokeWidth="4" />
        </svg>
        <Tile logo="codex" name="Codex" note="same project" />
      </div>
      <div className="flex flex-col gap-1.5 px-0.5 py-1">
        <div className={row}><span>Messages</span><span className={good}>48 converted</span></div>
        <div className={row}><span>Tool calls</span><span className={good}>12 mapped</span></div>
        <div className={row}><span>Snapshot</span><span className="text-quiet">saved first</span></div>
      </div>
      <div className="rounded-[10px] bg-night px-3.5 py-2.5 font-mono text-[13px] text-on-night">codex resume 7f3a91</div>
    </>
  );
}

const matrix = "grid grid-cols-[minmax(0,1.5fr)_repeat(3,minmax(0,1fr))] items-center gap-2 text-center";
const yes = <span className="text-good">Yes</span>;

function Sync() {
  const agents: [LogoId, string][] = [["claude", "Claude"], ["codex", "Codex"], ["cursor", "Cursor"]];
  return (
    <>
      <div className={`${matrix} border-b border-hair pb-2.5 text-xs text-quiet`}>
        <span className="text-left">MCP server</span>
        {agents.map(([logo, name]) => (
          <span key={logo} className="flex flex-col items-center gap-1">
            <AgentLogo id={logo} size={18} />
            {name}
          </span>
        ))}
      </div>
      <div className={`${matrix} py-1`}><span className="text-left font-mono text-[13px]">github</span>{yes}{yes}{yes}</div>
      <div className={`${matrix} py-1`}>
        <span className="text-left font-mono text-[13px]">postgres</span>
        {yes}<span className="font-semibold text-bad">Missing</span>{yes}
      </div>
      <div className={`${matrix} py-1`}>
        <span className="text-left font-mono text-[13px]">playwright</span>
        {yes}{yes}<span className="font-semibold text-warn">Differs</span>
      </div>
      <div className="border-t border-hair pt-3 text-[13px] text-quiet">3 servers across 3 agents, 1 missing and 1 different</div>
    </>
  );
}

function Share() {
  return (
    <>
      <div className="flex items-center gap-3.5 rounded-[14px] bg-page p-4">
        <svg width="40" height="48" viewBox="0 0 40 48">
          <path d="M4 2h22l10 10v34H4z" className="fill-surface stroke-ink" strokeWidth="2" />
          <circle cx="14" cy="32" r="4" className="fill-blue" />
          <path d="M18 32C24 32 20 22 26 22" fill="none" className="stroke-ink" strokeWidth="2" />
          <circle cx="28" cy="22" r="2.5" fill="none" className="stroke-mint" strokeWidth="2" />
        </svg>
        <div className="flex min-w-0 flex-col gap-0.5">
          <div className="font-mono text-sm font-medium break-all">fix-flaky-auth-test.tether</div>
          <div className="text-xs text-quiet">214 KB, one session</div>
        </div>
      </div>
      <div className="flex flex-col gap-1.5 px-0.5 py-1">
        <div className={row}><span>Text you chose to hide</span><span className={good}>found 4 times</span></div>
        <div className={row}><span>Their project folder</span><span className={good}>swapped for yours</span></div>
      </div>
      <div className="flex flex-wrap items-center gap-2 text-[13px] text-quiet">
        Opens in
        <span className={pill}><AgentLogo id="claude" size={14} />Claude Code</span>
        <span className={pill}><AgentLogo id="codex" size={14} />Codex</span>
      </div>
    </>
  );
}

function Change({ logos, title, when }: { logos: LogoId[]; title: string; when: string }) {
  return (
    <div className="flex items-center justify-between gap-3 border-b border-hair pt-1 pb-3 last:border-0 last:pb-1">
      <div className="flex min-w-0 items-center gap-3">
        <span className="inline-flex items-center gap-1">
          {logos.map((logo) => <AgentLogo key={logo} id={logo} size={16} />)}
        </span>
        <div className="min-w-0">
          <div className="font-medium">{title}</div>
          <div className="text-xs text-quiet">{when}</div>
        </div>
      </div>
      <span className={button}>Undo</span>
    </div>
  );
}

function Undo() {
  return (
    <>
      <Change logos={["claude", "codex"]} title="Moved Fix flaky auth test" when="2 minutes ago" />
      <Change logos={["codex"]} title="Pruned Upload test on Linux" when="this morning" />
      <Change logos={["cursor"]} title="Deleted 14 empty sessions" when="yesterday" />
    </>
  );
}

const DEMOS = { search: Search, read: Read, move: Move, sync: Sync, share: Share, undo: Undo };

export function FeatureDemo({ kind }: { kind: Station["kind"] }) {
  const Demo = DEMOS[kind];
  return (
    <figure aria-label={LABELS[kind]} className="m-0 w-full max-w-[500px]">
      <div aria-hidden="true" className="station-card flex flex-col gap-3 rounded-[20px] border border-line bg-surface p-5 text-sm">
        <Demo />
      </div>
    </figure>
  );
}
