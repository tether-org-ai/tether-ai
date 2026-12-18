import { Link } from "react-router";
import { Code, Section, Steps } from "../../../components/docs/blocks";
import { CodeBlock } from "../../../components/docs/CodeBlock";
import { DocPage } from "../../../components/docs/DocPage";
import { pageMeta } from "../../../meta";
import { href } from "../../../site-map";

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
            Choose <strong>Save as fork</strong>. The result is a new session in the same agent; the original does not
            change.
          </li>
        </Steps>
        <p>A tool call and its result are kept or removed together, so the agent can still read the session.</p>
      </Section>
      <Section id="edit" title="Edit, rename and delete">
        <p>
          You can change the text of your own messages (changing the agent's answers works too, with a warning), rename
          a session where the agent stores a title, or delete it. A deleted session goes to the trash, where you can{" "}
          <Link to={href("undo")}>restore it</Link> while its snapshot is kept (see the limits on that page).
        </p>
      </Section>
      <Section id="terminal" title="In the terminal">
        <CodeBlock code={"tether prune 3f9a2c\ntether fork 3f9a2c\ntether delete 3f9a2c --dry-run"} lang="shell" />
        <p>
          Every command that changes something shows the plan and asks first. <Code>--yes</Code> skips the question.
        </p>
      </Section>
    </DocPage>
  );
}
