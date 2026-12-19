import { Link } from "react-router";
import accounts from "../../assets/screens/accounts.webp";
import mcpServers from "../../assets/screens/mcp-servers.webp";
import search from "../../assets/screens/search.webp";
import sessionPrune from "../../assets/screens/session-prune.webp";
import sessionsList from "../../assets/screens/sessions-list.webp";
import skills from "../../assets/screens/skills.webp";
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
        <Kbd>K</Kbd> on a Mac) opens a command palette from anywhere. The screenshots on this page use sample data.
      </p>
      <Section id="sessions" title="Sessions">
        <p>
          Every session on your machine, newest first. Filter by agent, account, project, date and model, or show only
          what was shared with you. Select several to act on them together, or drop a <code>.tether</code> file anywhere
          to open it.
        </p>
        <Screen
          src={sessionsList}
          width={1183}
          height={701}
          alt="The Sessions screen: a table of conversations from several agents, each with its account, project, size and age, under a yellow banner about a newer Codex version"
          caption="Every session from every agent in one list. The yellow banner shows when an agent is newer than Tether.ai has been tested with: reading and search still work, and changes wait for an update."
        />
      </Section>
      <Section id="viewer" title="A session">
        <p>
          The conversation, with tool calls and thinking folded away, and a bar with what you can do: resume, export,
          share, prune, fork, send to another agent and delete. See{" "}
          <Link to={href("read-sessions")}>reading a session</Link>.
        </p>
        <Screen
          src={sessionPrune}
          width={1183}
          height={701}
          alt="A session open in the viewer with prune mode on: tool output ticked to leave out, a bar showing the size before and after, and the resume command and details on the right"
          caption="A session as you read it, with the resume command and details on the right. Here prune mode is on: tick what to leave out, and the bar shows the size before and after."
        />
      </Section>
      <Section id="search" title="Search">
        <p>
          Full text across every session, with highlighted matches grouped by session. See{" "}
          <Link to={href("find-sessions")}>finding sessions</Link>.
        </p>
        <Screen
          src={search}
          width={1183}
          height={701}
          alt="The Search screen: matches grouped by session with the words highlighted, and filters for agent, project and who said it"
          caption="Matches are grouped by session with the words highlighted. Narrow them by agent, project or who said it."
        />
      </Section>
      <Section id="matrices" title="Skills and MCP servers">
        <p>
          One grid each: a row per skill or server, a column per config file, so you can see what is the same, what
          differs and what is missing. See <Link to={href("skills")}>skills</Link> and{" "}
          <Link to={href("mcp-servers")}>MCP servers</Link>.
        </p>
        <Screen
          src={skills}
          width={1198}
          height={671}
          alt="The Skills screen: a row per skill and a column per profile, showing installed, differs or not installed, with the selected skill's files on the right"
          caption="A row per skill and a column per profile. A filled dot is the same as the others, a ring means the contents differ, and a dashed dot means not installed."
        />
        <Screen
          src={mcpServers}
          width={1186}
          height={685}
          alt="The MCP servers screen: servers ticked to copy to Codex, and a side panel previewing the change to Codex's config file with a secret masked"
          caption="Tick servers to copy. The side panel previews the exact change to the other agent's config file, and secrets stay masked until you choose Reveal."
        />
      </Section>
      <Section id="accounts" title="Accounts">
        <p>Your profiles grouped by agent, each with its name, folder and number of sessions.</p>
        <Screen
          src={accounts}
          width={1186}
          height={667}
          alt="The Accounts screen: profiles grouped by agent, each with its folder and number of sessions, and a banner about sessions that only show in another account"
          caption="Profiles grouped by agent, with the folder and the number of sessions in each. A banner flags sessions that only show in another account."
        />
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
