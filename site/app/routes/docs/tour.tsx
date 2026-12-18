import { Link } from "react-router";
import sessions from "../../assets/screens/sessions.webp";
import { Kbd, Section } from "../../components/docs/blocks";
import { DocPage } from "../../components/docs/DocPage";
import { Screen } from "../../components/docs/Screen";
import { pageMeta } from "../../meta";
import { href } from "../../site-map";

export const meta = () => pageMeta("tour");

export default function Tour() {
  return (
    <DocPage id="tour">
      <p>
        A dark rail on the left takes you between the screens, and <Kbd>Ctrl</Kbd> <Kbd>K</Kbd> (<Kbd>⌘</Kbd>{" "}
        <Kbd>K</Kbd> on a Mac) opens a command palette from anywhere.
      </p>
      <Section id="sessions" title="Sessions">
        <p>
          Every session on your machine, newest first. Filter by agent, account, project, date and model, or show only
          what was shared with you. Select several to act on them together, or drop a <code>.tether</code> file anywhere
          to open it.
        </p>
        <Screen
          src={sessions}
          width={1183}
          height={717}
          alt="The Sessions screen: a list of conversations from several agents, each with its account, project, size and age"
        />
      </Section>
      <Section id="viewer" title="A session">
        <p>
          The conversation, with tool calls and thinking folded away, and a bar with what you can do: resume, export,
          share, prune, fork, send to another agent and delete. See{" "}
          <Link to={href("read-sessions")}>reading a session</Link>.
        </p>
      </Section>
      <Section id="search" title="Search">
        <p>
          Full text across every session, with highlighted matches grouped by session. See{" "}
          <Link to={href("find-sessions")}>finding sessions</Link>.
        </p>
      </Section>
      <Section id="matrices" title="Skills and MCP servers">
        <p>
          One grid each: a row per skill or server, a column per config file, so you can see what is the same, what
          differs and what is missing. See <Link to={href("skills")}>skills</Link> and{" "}
          <Link to={href("mcp-servers")}>MCP servers</Link>.
        </p>
      </Section>
      <Section id="accounts" title="Accounts">
        <p>Your profiles grouped by agent, each with its name, folder and number of sessions.</p>
      </Section>
      <Section id="history" title="History and trash">
        <p>
          Every change Tether.ai made, with undo, and the sessions you deleted, with restore. See{" "}
          <Link to={href("undo")}>undo and restore</Link>.
        </p>
      </Section>
      <Section id="settings" title="Settings">
        <p>Profile folders, how long snapshots are kept, the handoff provider, and your account and sign-ins.</p>
      </Section>
    </DocPage>
  );
}
