import { Code, Kbd, Section, Table } from "../../../components/docs/blocks";
import { CodeBlock } from "../../../components/docs/CodeBlock";
import { DocPage } from "../../../components/docs/DocPage";
import { pageMeta } from "../../../meta";
import search from "../../../assets/screens/search.webp";
import { Screen } from "../../../components/docs/Screen";

export const meta = () => pageMeta("find-sessions");

export default function FindSessions() {
  return (
    <DocPage id="find-sessions">
      <p>
        The <strong>Sessions</strong> screen lists every session from every agent, with its agent, account, project,
        title, times, number of messages and size. <strong>Search</strong> looks inside the messages.
      </p>
      <Screen
        src={search}
        width={1183}
        height={701}
        alt="The Search screen: matches grouped by session with the words highlighted, and filters for agent, project and who said it"
        caption="Matches are grouped by session with the words highlighted. Narrow them by agent, project or who said it."
      />
      <Section id="filter" title="Filter and sort">
        <p>
          Narrow the list by agent, account, project, model and date, or to sessions that were shared with you. Each
          session also shows where it was run, such as the command line, the desktop app or VS Code, and you can filter
          on that too. Filters live in the address bar, so you can bookmark a view.
        </p>
      </Section>
      <Section id="search" title="Search every message">
        <p>
          Type in the search box at the top, or press <Kbd>Ctrl</Kbd> <Kbd>K</Kbd> (<Kbd>⌘</Kbd> <Kbd>K</Kbd> on a
          Mac). Results are grouped by session, with the matching words highlighted; choosing one opens the session at
          that message. While you type a filter, the box suggests its values and how many sessions each one finds.
        </p>
        <Table
          label="Search filters"
          head={["Type", "To find"]}
          rows={[
            [<Code key="c">"connection refused"</Code>, "that exact phrase"],
            [<Code key="c">agent:codex</Code>, "sessions from one agent"],
            [<Code key="c">account:me@example.com</Code>, "sessions of one account"],
            [<Code key="c">project:billing</Code>, "sessions in a project folder"],
            [<Code key="c">after:2026-11-01</Code>, "sessions since a date"],
            [<Code key="c">role:user</Code>, "words you wrote; also role:assistant and role:tool"],
          ]}
        />
      </Section>
      <Section id="terminal" title="In the terminal">
        <CodeBlock code={'tether list --agent claude --since 2026-11-01\ntether search "connection refused"'} lang="shell" />
        <p>
          A session key can be shortened to any unique start of six characters or more. Add <Code>--json</Code> to any command for output
          a script can read.
        </p>
      </Section>
    </DocPage>
  );
}
