import { Link } from "react-router";
import { Code, Note, Section, Steps } from "../../components/docs/blocks";
import { CodeBlock } from "../../components/docs/CodeBlock";
import { DocPage } from "../../components/docs/DocPage";
import { pageMeta } from "../../meta";
import { href } from "../../site-map";
import sessionsList from "../../assets/screens/sessions-list.webp";
import { Screen } from "../../components/docs/Screen";

export const meta = () => pageMeta("first-run");

export default function FirstRun() {
  return (
    <DocPage id="first-run">
      <p>Tether.ai has one account, the admin, and every page needs it, also on your own machine.</p>
      <Section id="admin" title="Create the admin account">
        <p>The first time it starts, the terminal shows a setup link and a one-time code:</p>
        <CodeBlock
          code={"Tether.ai has no admin account yet. Create it at:\n  http://127.0.0.1:8765/setup\nand enter this setup code: …"}
        />
        <Steps>
          <li>Open the setup page. Your browser usually opens it by itself.</li>
          <li>Type the code from the terminal.</li>
          <li>
            Choose a username (3 to 32 characters) and a password of at least 12 characters that is not a common one.
          </li>
        </Steps>
        <Note>
          The code works once, and only while this server runs: a restart prints a new one. It is there so that nobody
          who merely reaches the port can claim your instance.
        </Note>
        <p>After you sign in you land on the Sessions screen, which lists everything Tether.ai found on this computer.</p>
        <Screen
          src={sessionsList}
          width={1183}
          height={701}
          alt="The Sessions screen: a table of conversations from several agents, each with its account, project, size and age, under a yellow banner about a newer Codex version"
          caption="Every session from every agent in one list. The yellow banner shows when an agent is newer than Tether.ai has been tested with: reading and search still work, and changes wait for an update."
        />
      </Section>
      <Section id="unattended" title="Without the setup page">
        <p>
          For Docker and scripts, set <Code>TETHER_ADMIN_USERNAME</Code> and <Code>TETHER_ADMIN_PASSWORD_FILE</Code>,
          a file that holds the password, such as a Docker secret. The admin is created at start-up. A password is never
          accepted as a flag or a plain variable, because other users of the machine could read it.
        </p>
      </Section>
      <Section id="profiles" title="Name your profiles">
        <p>
          After you sign in, the welcome screen shows the agents and sessions it found, any warnings, and one box to
          name each profile, such as "Work" or "Personal". The same is available in the terminal:
        </p>
        <CodeBlock code="tether init" lang="shell" />
        <p>
          You can rename a profile later. See <Link to={href("accounts")}>profiles and accounts</Link>.
        </p>
      </Section>
    </DocPage>
  );
}
