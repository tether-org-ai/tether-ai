import { Link } from "react-router";
import { Code, Note, Path, Section, Steps } from "../../../components/docs/blocks";
import { CodeBlock } from "../../../components/docs/CodeBlock";
import { DocPage } from "../../../components/docs/DocPage";
import { pageMeta } from "../../../meta";
import { href } from "../../../site-map";
import shareSession from "../../../assets/screens/share-session.webp";
import addShared from "../../../assets/screens/add-shared.webp";
import { Screen } from "../../../components/docs/Screen";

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
          <li>
            Type the text that must not be in the file, such as a password or a customer's name: one on each line, exactly
            as it is in the session, with at least 3 characters.
          </li>
          <li>
            Choose <strong>Find this text</strong>. You see how many times each one was found.
          </li>
          <li>
            Choose <strong>Proceed</strong>. Each one is replaced with <Code>[hidden by sharer]</Code> and the file is
            saved. With nothing to hide, <strong>Save the file</strong> saves it straight away.
          </li>
        </Steps>
        <Screen
          src={shareSession}
          width={640}
          height={629}
          alt="The share dialog: the name the other person will see, a note, a box with two texts to hide, and a line about the repository"
          caption="Sharing writes one file. Type what must not be in it, and see how often it was found before you save."
        />
        <Note>
          Tether.ai hides only what you type. It does not look for secrets, and it does not search the text inside
          pictures. A session holds what you and the agent said and read: read it before you send it.
        </Note>
      </Section>
      <Section id="open" title="Open a package">
        <p>
          Import it, or drop it on the app. You see who shared it, when and from which agent, and you can read the whole
          session before adding it anywhere.
        </p>
        <Screen
          src={addShared}
          width={1440}
          height={810}
          alt="A shared session opened in Tether.ai: who shared it, the conversation, the sender's note, and a form with the folder it will belong to and the account to add it to"
          caption="Read the session first. Then type the folder it belongs to on your computer and pick the account to add it to."
        />
        <p>
          To add it, type the whole path of the folder it belongs to on your computer, and pick an account. It can be in a
          different agent from the sender's, and Claude Desktop accounts are in the list too. The sender's folder is
          swapped for yours in the session. You see what will change first, and you can undo it.
        </p>
      </Section>
      <Section id="terminal" title="In the terminal">
        <CodeBlock
          code={'tether share 3f9a2c -o fix-login.tether --hide "a password"\ntether open fix-login.tether\ntether import <id> --to claude --cwd ~/code/billing-api'}
          lang="shell"
        />
        <p>
          <Code>tether share</Code> says how often it found each text to hide and asks before it writes the file. Repeat{" "}
          <Code>--hide</Code> for each text, or put them in a file, one on each line, and use <Code>--hide-from</Code>.{" "}
          <Code>tether open</Code> prints the id that <Code>tether import</Code> needs.
        </p>
        <p>
          What is inside the file is described in <Link to={href("tether-file")}>the .tether format</Link>. Opened
          packages are kept in <Path>~/.tether/inbox/</Path>.
        </p>
      </Section>
    </DocPage>
  );
}
