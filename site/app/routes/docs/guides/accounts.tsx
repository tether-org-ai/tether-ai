import { Code, Path, Section } from "../../../components/docs/blocks";
import { CodeBlock } from "../../../components/docs/CodeBlock";
import { DocPage } from "../../../components/docs/DocPage";
import { pageMeta } from "../../../meta";
import accounts from "../../../assets/screens/accounts.webp";
import { Screen } from "../../../components/docs/Screen";

export const meta = () => pageMeta("accounts");

export default function Accounts() {
  return (
    <DocPage id="accounts">
      <p>
        A <strong>profile</strong> is one agent identity on your machine: a config folder, or an account inside a desktop
        app. The <strong>Accounts</strong> screen lists them with the sessions each holds.
      </p>
      <Screen
        src={accounts}
        width={1186}
        height={667}
        alt="The Accounts screen: profiles grouped by agent, each with its folder and number of sessions, and a banner about sessions that only show in another account"
        caption="Profiles grouped by agent, with the folder and the number of sessions in each. A banner flags sessions that only show in another account."
      />
      <Section id="found" title="How they are found">
        <p>
          Tether.ai finds <Path>~/.claude</Path> and any <Path>~/.claude-*</Path> folder, <Path>~/.codex</Path> and any{" "}
          <Path>~/.codex-*</Path> folder, each Claude Desktop account, and the data folder of every other agent. The
          folders named by <Code>CLAUDE_CONFIG_DIR</Code> and <Code>CODEX_HOME</Code> are included. You can add a folder
          in Settings.
        </p>
      </Section>
      <Section id="names" title="Names">
        <p>
          Where an agent stores your email and name in plain settings, they are shown. Where only the login holds them,
          which Tether.ai never opens, you see an id: give the profile a name such as "Work" or "Personal".
        </p>
      </Section>
      <Section id="wrong" title="A session under the wrong account">
        <p>
          Claude Code keeps the sessions of every account in one folder. Tether.ai shows the Claude Desktop account
          whose list holds the session, otherwise the account recorded in the session, otherwise the folder's own
          account.
        </p>
      </Section>
      <Section id="terminal" title="In the terminal">
        <CodeBlock code={'tether accounts list\ntether accounts label claude:~/.claude "Work"'} lang="shell" />
      </Section>
    </DocPage>
  );
}
