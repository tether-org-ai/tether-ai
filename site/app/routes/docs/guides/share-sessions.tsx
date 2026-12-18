import { Link } from "react-router";
import { Code, Note, Path, Section, Steps } from "../../../components/docs/blocks";
import { CodeBlock } from "../../../components/docs/CodeBlock";
import { DocPage } from "../../../components/docs/DocPage";
import { pageMeta } from "../../../meta";
import { href } from "../../../site-map";

export const meta = () => pageMeta("share-sessions");

export default function ShareSessions() {
  return (
    <DocPage id="share-sessions">
      <p>
        Hand a session to a teammate as one <Code>.tether</Code> file. Tether.ai writes and reads the file; you send it
        however you like. Nothing is uploaded anywhere.
      </p>
      <Section id="share" title="Share a session">
        <Steps>
          <li>
            Open the session and choose <strong>Share</strong>.
          </li>
          <li>Check the name the other person will see, and add a note if you like.</li>
          <li>Review the values that look like secrets. All of them are hidden unless you untick them.</li>
          <li>
            Choose <strong>Save package</strong>.
          </li>
        </Steps>
        <Note>
          The secret check is a help, not a guarantee. A session holds what you and the agent said and read: look at it
          before you send it.
        </Note>
      </Section>
      <Section id="open" title="Open a package">
        <p>
          Import it, or drop it on the app. You see who shared it, when, from which agent and the state of the
          repository, and you can read the whole session before adding it anywhere.
        </p>
        <p>
          If you have the same repository, Tether.ai proposes your folder and rewrites the paths to match. It tells you
          whether the shared commit is there and gives you the <Code>git</Code> command; it never changes your
          repository itself. Then pick the agent to add the session to. It can be a different one from the sender's.
        </p>
      </Section>
      <Section id="terminal" title="In the terminal">
        <CodeBlock
          code={'tether share 3f9a2c -o fix-login.tether --note "Stuck on the last test"\ntether import fix-login.tether --to claude'}
          lang="shell"
        />
        <p>
          What is inside the file is described in <Link to={href("tether-file")}>the .tether format</Link>. Opened
          packages are kept in <Path>~/.tether/inbox/</Path>.
        </p>
      </Section>
    </DocPage>
  );
}
