import { Link } from "react-router";
import { Code, Note, Section } from "../../../components/docs/blocks";
import { CodeBlock } from "../../../components/docs/CodeBlock";
import { DocPage } from "../../../components/docs/DocPage";
import { pageMeta } from "../../../meta";
import { href } from "../../../site-map";

export const meta = () => pageMeta("undo");

export default function Undo() {
  return (
    <DocPage id="undo">
      <p>
        Before Tether.ai changes anything, it copies every file the change will touch. So every change can be undone
        while that copy exists.
      </p>
      <Section id="history" title="Undo a change">
        <p>
          Right after a change, a message offers <strong>Undo</strong>. Later, open <strong>History and trash</strong>{" "}
          and undo it from the list. If one of the files has changed since, you are told which, and you decide whether
          to go on.
        </p>
      </Section>
      <Section id="trash" title="Restore a deleted session">
        <p>
          The <strong>Deleted items</strong> tab lists what you deleted. <strong>Restore</strong> puts it back.
        </p>
      </Section>
      <Section id="kept" title="How long copies are kept">
        <p>
          30 days, or up to 2 GB, whichever fills first. Both limits are in your{" "}
          <Link to={href("configuration")}>settings file</Link>.
        </p>
        <Note>Undo works on changes made through Tether.ai. It cannot undo what an agent did itself.</Note>
      </Section>
      <Section id="terminal" title="In the terminal">
        <CodeBlock code={"tether history\ntether undo <op-id>\ntether gc"} lang="shell" />
        <p>
          <Code>gc</Code> removes copies that are past the limits now. How a change is made safe is in{" "}
          <Link to={href("safe-changes")}>safe changes</Link>.
        </p>
      </Section>
    </DocPage>
  );
}
