import { Link } from "react-router";
import { Code, Note, Path, Section, Steps } from "../../../components/docs/blocks";
import { DocPage } from "../../../components/docs/DocPage";
import { pageMeta } from "../../../meta";
import { href } from "../../../site-map";

export const meta = () => pageMeta("safe-changes");

export default function SafeChanges() {
  return (
    <DocPage id="safe-changes">
      <p>
        Your agents' files are hard to rebuild. Reading never changes them, and every change goes through the same
        steps.
      </p>
      <Section id="steps" title="The steps">
        <Steps>
          <li>
            <strong>Plan.</strong> Every file and database row the action will touch is listed, and you see the
            difference.
          </li>
          <li>
            <strong>Check.</strong> If the agent is using the file, or the file changed since the plan, nothing happens.
          </li>
          <li>
            <strong>Snapshot.</strong> Each file is copied to <Path>~/.tether/snapshots/</Path> with a record of its
            contents.
          </li>
          <li>
            <strong>Write.</strong> New content goes to a temporary file that then replaces the original in one move.
          </li>
          <li>
            <strong>Verify.</strong> The result is read back. If it does not read as planned, everything is put back.
          </li>
          <li>
            <strong>Record.</strong> The change appears in your history, where it can be{" "}
            <Link to={href("undo")}>undone</Link>.
          </li>
        </Steps>
        <p>A change ends one of two ways: fully done and recorded, or fully put back. If the power goes out halfway, the next start puts it back.</p>
      </Section>
      <Section id="versions" title="Newer agent versions">
        <p>
          Agent file formats change often, so every change is shown in a preview first and a copy is kept before it is
          made. Tether.ai shows the version of each agent it finds, in the app and in <Code>tether doctor</Code>. It does
          not switch changes off for a newer version.
        </p>
      </Section>
      <Section id="read-only" title="Turn changes off">
        <Note>
          Start with <Code>tether serve --read-only</Code> and every change is disabled.
        </Note>
      </Section>
    </DocPage>
  );
}
