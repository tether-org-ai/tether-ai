import { Code, Path, Section, Steps, Table } from "../../../components/docs/blocks";
import { CodeBlock } from "../../../components/docs/CodeBlock";
import { DocPage } from "../../../components/docs/DocPage";
import { REPO } from "../../../links";
import { pageMeta } from "../../../meta";

export const meta = () => pageMeta("adapters");

export default function Adapters() {
  return (
    <DocPage id="adapters">
      <p>
        An adapter teaches Tether.ai one agent: where its files are, how to read its sessions, skills and MCP servers,
        who owns each profile, and how to plan a change. The Claude adapter in <Path>src/tether/adapters/claude/</Path>{" "}
        is the worked example.
      </p>
      <Section id="rules" title="The rules">
        <ul>
          <li>One adapter per place where sessions are stored, even when two apps share it.</li>
          <li>
            An adapter never writes. It reads files read-only, opens databases read-only, and returns a plan that the
            write engine applies.
          </li>
          <li>Never a credential: every file opened goes through the SDK's deny list.</li>
          <li>Listing is fast: read the first and last records, never a whole transcript.</li>
          <li>Keep what you do not understand, so nothing is lost.</li>
          <li>Write the format report in the agent formats folder first, checked on a real install.</li>
        </ul>
      </Section>
      <Section id="contract" title="What an adapter provides">
        <Table
          label="Adapter members"
          head={["Member", "What it does"]}
          rows={[
            [<Code key="c">detect()</Code>, "The profiles on this machine"],
            [<Code key="c">installed_version()</Code>, "The agent's version, if it can be told"],
            [<Code key="c">account(profile)</Code>, "Who owns a profile, from non-secret data only"],
            [<Code key="c">list_sessions(profile)</Code>, "Title, folder, times, counts and models of each session"],
            [<Code key="c">read_session(ref)</Code>, "One session in the neutral format"],
            [<Code key="c">resume_command(ref)</Code>, "The command that resumes it"],
            [<Code key="c">list_skills, read_mcp, config_sources</Code>, "Skills, MCP servers and their config files"],
            [<Code key="c">is_live(profile)</Code>, "Whether the agent is using the profile now"],
          ]}
        />
        <p>Adapters are found through an entry point:</p>
        <CodeBlock lang="toml" code={'[project.entry-points."tether.adapters"]\nclaude = "tether.adapters.claude:Adapter"'} />
        <p>An adapter that fails to load is switched off and reported; it never stops the app.</p>
      </Section>
      <Section id="steps" title="A new agent, step by step">
        <Steps>
          <li>Write the format report from a real install.</li>
          <li>
            Make a test home with <Code>tether dev scrub</Code>, and read it before you commit it.
          </li>
          <li>
            Start the package with <Code>tether dev new-adapter</Code> and register its entry point.
          </li>
          <li>Pass the shared contract tests, then add tests for what is particular to the agent.</li>
          <li>Add the agent to the README and its folders to the Compose file.</li>
        </Steps>
        <p>
          The full guide is <a href={`${REPO}/blob/main/docs/adapter-guide.md`}>adapter-guide.md</a>.
        </p>
      </Section>
    </DocPage>
  );
}
