import { Code, Note, Section } from "../../../components/docs/blocks";
import { CodeBlock } from "../../../components/docs/CodeBlock";
import { DocPage } from "../../../components/docs/DocPage";
import { pageMeta } from "../../../meta";
import mcpServers from "../../../assets/screens/mcp-servers.webp";
import { Screen } from "../../../components/docs/Screen";

export const meta = () => pageMeta("mcp-servers");

export default function McpServers() {
  return (
    <DocPage id="mcp-servers">
      <p>
        The <strong>MCP</strong> screen shows every MCP server your agents are set up with, one row per server and one
        column per config file.
      </p>
      <Section id="compare" title="Compare">
        <p>
          A cell says set up, different settings or not set up. Where two agents read the same file, such as Cursor and
          Cursor CLI, they share a column.
        </p>
        <Screen
          src={mcpServers}
          width={1186}
          height={685}
          alt="The MCP servers screen: servers ticked to copy to Codex, and a side panel previewing the change to Codex's config file with a secret masked"
          caption="Tick servers to copy. The side panel previews the exact change to the other agent's config file, and secrets stay masked until you choose Reveal."
        />
      </Section>
      <Section id="secrets" title="Secrets stay hidden">
        <p>
          Environment values, headers and anything that looks like a key are masked. <strong>Reveal</strong> shows one
          value at a time, read from the agent's own file.
        </p>
      </Section>
      <Section id="change" title="Copy, edit and delete">
        <p>
          Copy servers to other agents and Tether.ai writes each one in the target's own format. Only the MCP part of the
          file changes; your other settings and comments stay, and you see the difference before it is written. Edit a
          server with a form or as raw JSON, or turn it off.
        </p>
        <Note>Some agents run only local (stdio) servers. A remote server cannot be copied to them, and you are told why.</Note>
      </Section>
      <Section id="terminal" title="In the terminal">
        <CodeBlock code={"tether mcp list\ntether mcp copy --help\ntether mcp check --help"} lang="shell" />
        <p>
          <Code>check</Code> starts or calls the server and lists its tools. It only runs when you ask.
        </p>
      </Section>
    </DocPage>
  );
}
