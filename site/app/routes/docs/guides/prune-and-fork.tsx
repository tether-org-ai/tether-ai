import { Link } from "react-router";
import { Code, Section, Steps } from "../../../components/docs/blocks";
import { CodeBlock } from "../../../components/docs/CodeBlock";
import { DocPage } from "../../../components/docs/DocPage";
import { pageMeta } from "../../../meta";
import { href } from "../../../site-map";
import sessionPrune from "../../../assets/screens/session-prune.webp";
import { Screen } from "../../../components/docs/Screen";

export const meta = () => pageMeta("prune-and-fork");

export default function PruneAndFork() {
  return (
    <DocPage id="prune-and-fork">
      <p>
        A huge stack trace or a long tool output stays in a session's context and costs tokens every time you resume.
        Cut it out and continue from a clean copy.
      </p>
      <Section id="prune" title="Prune and fork">
        <Steps>
          <li>
            Open the session and choose <strong>Prune</strong>.
          </li>
          <li>Tick the messages and tool outputs to remove. A bar shows the estimated tokens before and after.</li>
          <li>
            Choose <strong>Save as new session</strong>. The result is a new session in the same agent; the original does not
            change.
          </li>
        </Steps>
        <Screen
          src={sessionPrune}
          width={1183}
          height={701}
          alt="A session open in the viewer with prune mode on: tool output ticked to leave out, a bar showing the size before and after, and the resume command and details on the right"
          caption="A session as you read it, with the resume command and details on the right. Here prune mode is on: tick what to leave out, and the bar shows the size before and after."
        />
        <p>A tool call and its result are kept or removed together, so the agent can still read the session.</p>
      </Section>
      <Section id="folder" title="Fork into another folder">
        <p>
          If you moved a project or cloned it again, choose <strong>Fork</strong> and type the new folder. The paths in the
          copy then point there, and it resumes from that folder.
        </p>
      </Section>
      <Section id="edit" title="Edit, rename and delete">
        <p>
          You can change the text of your own messages (changing the agent's answers works too, with a warning), rename
          a session where the agent stores a title, or delete it. A deleted session goes to the trash, where you can{" "}
          <Link to={href("undo")}>restore it</Link> while its snapshot is kept (see the limits on that page).
        </p>
      </Section>
      <Section id="terminal" title="In the terminal">
        <CodeBlock code={"tether prune 3f9a2c\ntether fork 3f9a2c\ntether fork 3f9a2c --cwd ~/code/shop\ntether delete 3f9a2c --dry-run"} lang="shell" />
        <p>
          Every command that changes something shows the plan and asks first. <Code>--yes</Code> skips the question.
        </p>
      </Section>
    </DocPage>
  );
}
