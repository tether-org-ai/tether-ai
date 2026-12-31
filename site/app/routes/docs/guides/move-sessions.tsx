import { Link } from "react-router";
import { Code, Note, Section, Steps } from "../../../components/docs/blocks";
import { CodeBlock } from "../../../components/docs/CodeBlock";
import { DocPage } from "../../../components/docs/DocPage";
import { pageMeta } from "../../../meta";
import { href } from "../../../site-map";
import sendReview from "../../../assets/screens/send-review.webp";
import { Screen } from "../../../components/docs/Screen";

export const meta = () => pageMeta("move-sessions");

export default function MoveSessions() {
  return (
    <DocPage id="move-sessions">
      <p>
        Send a session to another agent when your quota runs out or another model suits the task better. The original
        stays where it was.
      </p>
      <Section id="send" title="Send a session to another agent">
        <Steps>
          <li>
            Open the session and choose <strong>Send to another agent</strong>.
          </li>
          <li>Pick the target agent and profile.</li>
          <li>Choose the whole conversation, or a short handoff (below), and the folder it should resume in.</li>
          <li>Check the preview: the files that will be written and anything that cannot be carried over.</li>
          <li>Apply, then copy the resume command from the result.</li>
        </Steps>
        <Screen
          src={sendReview}
          width={754}
          height={562}
          alt="The last step of sending a session to another agent: what carries over as it is, what becomes text, what is left out, and the file that will be written"
          caption="The last step before sending: what carries over, what changes, and the file that will be written. Nothing happens until you choose Send."
        />
        <p>
          Some things belong to one provider, such as signed thinking blocks, or have no match in the other agent. They
          are left out or turned into text, and the report lists each one.
        </p>
      </Section>
      <Section id="handoff" title="A short handoff instead">
        <p>
          For a very long session, or an agent with little room, a handoff sends a brief: the goal, the latest requests,
          the files touched, the commands run, the last error and where things stand. It can start a new session or
          write <Code>HANDOFF.md</Code> in the project.
        </p>
        <Note>
          The brief is built on your machine by default. You can choose to have a model write it, with your own provider
          and key; Tether.ai then shows what will be sent, and where, and asks each time.
        </Note>
      </Section>
      <Section id="several" title="Several at once">
        <p>
          On the <strong>Sessions</strong> screen, tick up to 100 sessions to send, hand over, export or delete them
          together. If one cannot be done, the others still are, and you are told which one and why. One undo puts them
          all back.
        </p>
      </Section>
      <Section id="which" title="Which agents take a session">
        <p>
          Claude Code, Codex, OpenCode, Cursor CLI, Antigravity and Antigravity CLI do. A chat from the Cursor editor can be
          sent to one of them, but none can be sent to it. For Cursor, write <Code>HANDOFF.md</Code> and ask the agent to
          read it.
        </p>
      </Section>
      <Section id="accounts" title="Between Claude Desktop accounts">
        <p>
          <strong>Move to account</strong> takes a session out of one account's sidebar and puts it in another's.{" "}
          <strong>Copy to account</strong> makes it available in both, as two copies that continue on their own. If the
          accounts belong to different organizations, Tether.ai warns that their rules may not allow it.
        </p>
      </Section>
      <Section id="terminal" title="In the terminal">
        <CodeBlock
          code={"tether transfer 3f9a2c --to codex --dry-run\ntether transfer 3f9a2c --to codex --cwd ~/code/shop\ntether handoff 3f9a2c --to codex\ntether handoff 3f9a2c --file\ntether accounts move --help"}
          lang="shell"
        />
        <p>
          <Code>--dry-run</Code> shows the plan and changes nothing. Every change can be{" "}
          <Link to={href("undo")}>undone</Link>.
        </p>
      </Section>
    </DocPage>
  );
}
