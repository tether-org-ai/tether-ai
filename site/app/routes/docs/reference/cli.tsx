import { Code, Section, Table } from "../../../components/docs/blocks";
import { DocPage } from "../../../components/docs/DocPage";
import { pageMeta } from "../../../meta";

export const meta = () => pageMeta("cli");

/** Keeps an option such as --host from breaking after its dashes; the text around it wraps as usual. */
const whole = (text: string) =>
  text.split(/(--[a-z-]+)/).map((part, i) =>
    i % 2 ? (
      <span key={i} className="whitespace-nowrap">
        {part}
      </span>
    ) : (
      part
    ),
  );

const commands = (label: string, rows: [string, string][]) => (
  <Table
    label={label}
    head={["Command", "What it does"]}
    rows={rows.map(([command, does]) => [<Code key="c">{whole(command)}</Code>, whole(does)])}
  />
);

export default function Cli() {
  return (
    <DocPage id="cli">
      <p>
        The <Code>tether</Code> command does the core actions without the browser. Add <Code>--help</Code> to any command
        for its options.
      </p>
      <Section id="server" title="Server and setup">
        {commands("Server and setup commands", [
          ["tether", "Start the server and open the browser, like tether serve"],
          ["tether serve", "Start the server. Options: --host, --port, --no-browser, --read-only"],
          ["tether init", "Show the agents and accounts it found, with their names and emails"],
          ["tether doctor", "Agent versions, folders, watcher state and anything unverified"],
          ["tether index rebuild", "Delete the search index and build it again"],
          ["tether admin show", "The admin's username and when the password last changed"],
          ["tether admin reset-password", "Set a new password and sign out everywhere (--generate makes one)"],
        ])}
      </Section>
      <Section id="sessions" title="Sessions">
        {commands("Session commands", [
          ["tether list", "List sessions. Filters: --agent, --account, --project, --since"],
          ["tether search <query>", "Full text search, with the same filters as the app"],
          ["tether show <key>", "Print a session"],
          ["tether export <key> --format md|uir", "Export as Markdown or JSON"],
          ["tether fork|prune|delete|rename <key>", "Change a session"],
          ["tether transfer <key> --to <agent>[:profile]", "Send to another agent. Options: --cwd PATH, --title"],
          ["tether handoff <key> --to <agent>", "Start a new session there from a short brief. Options: --file writes HANDOFF.md instead, --print only shows it, --model"],
          ["tether share <key>", "Write a .tether package. Options: -o FILE, --by NAME, --note TEXT, --hide TEXT (repeat it), --hide-from FILE, --yes, --force"],
          ["tether open <file>", "Check a package someone sent you, and print its id"],
          ["tether import <id> --to <agent>", "Add an opened package to an agent. Options: --cwd PATH, your folder for it; --title"],
        ])}
      </Section>
      <Section id="more" title="Skills, MCP, accounts and history">
        {commands("Skills, MCP, account and history commands", [
          ["tether skills list|show|copy|delete|sync", "Work with skills, and fix the drift in a sync group (beta)"],
          ["tether mcp list|show|copy|edit|enable|disable|delete|sync", "Work with MCP servers, and fix the drift in a sync group (beta)"],
          ["tether accounts list|move|copy", "Your accounts, and moving or copying sessions between Claude Desktop accounts"],
          ["tether accounts share-history <folder> <folder>", "Let Claude Code profiles share one history"],
          ["tether history", "Every change made"],
          ["tether undo <op-id>", "Undo a change"],
          ["tether gc", "Remove snapshots that are past their limits"],
        ])}
      </Section>
      <Section id="contributors" title="For contributors">
        {commands("Contributor commands", [["tether dev scrub|new-adapter", "Anonymise test data; start a new adapter"]])}
      </Section>
      <Section id="conventions" title="Every command">
        <p>
          <Code>--json</Code> prints output for scripts. Every change prints its plan and asks first: <Code>--yes</Code>{" "}
          skips the question, <Code>--dry-run</Code> stops after the plan. A session key can be shortened to any unique
          start of six characters or more. <Code>delete</Code>, <Code>transfer</Code>, <Code>handoff</Code> and{" "}
          <Code>export</Code> take several keys.
        </p>
        <Table
          label="Exit codes"
          head={["Exit code", "Meaning"]}
          rows={[
            ["0", "Success"],
            ["1", "Error"],
            ["2", "Wrong usage"],
            ["3", "Blocked: the agent is running, or read-only mode"],
            ["4", "Conflict: a file changed, or a name is taken"],
          ]}
        />
      </Section>
    </DocPage>
  );
}
