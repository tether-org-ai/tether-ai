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
        height={640}
        alt="The Accounts screen: profiles grouped by agent, each with its account's name and email, its folder and its number of sessions"
        caption="Profiles grouped by agent, with the account, the folder and the number of sessions in each."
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
          Each account has the name that your agent keeps for it, with its email and organization under it. An account
          with no name on file is called <Code>Account1</Code>, <Code>Account2</Code> and so on; its email, when there is
          one, still tells it apart. Tether.ai shows these names and does not change them.
        </p>
      </Section>
      <Section id="wrong" title="A session under the wrong account">
        <p>
          Claude Code keeps the sessions of every account in one folder. Tether.ai shows the Claude Desktop account
          whose list holds the session, otherwise the account recorded in the session, otherwise the folder's own
          account.
        </p>
      </Section>
      <Section id="shared-history" title="Share one history">
        <p>
          Several Claude Code profiles can keep their sessions in one folder, so each sees the sessions of all. Close Claude
          Code in them, then choose <strong>Share history</strong>. The sessions move to <Path>~/.claude-shared/projects</Path>{" "}
          or a folder you choose; each profile keeps its own sign-in, settings and skills. Undo gives each profile its own
          sessions back. It is not available in Docker.
        </p>
      </Section>
      <Section id="terminal" title="In the terminal">
        <CodeBlock
          code={"tether accounts list\ntether accounts share-history ~/.claude ~/.claude-work --dry-run"}
          lang="shell"
        />
      </Section>
    </DocPage>
  );
}
