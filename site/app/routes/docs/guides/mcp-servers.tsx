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
        The <strong>MCP servers</strong> screen shows every MCP server your agents are set up with, one row per server and one
        column per config file. The servers that come with Claude and Codex plugins are listed too.
      </p>
      <Note>This screen is a beta, and read-only for now. Only a sync group (below) changes files from it.</Note>
      <Section id="compare" title="Compare">
        <p>
          A cell says set up, different settings or not set up. Where two agents read the same file, such as Cursor and
          Cursor CLI, they share a column.
        </p>
        <Screen
          src={mcpServers}
          width={1440}
          height={810}
          alt="The MCP servers screen, marked Beta and read-only: a row per server and a column per agent, with the selected server's settings on the right and its secret masked"
          caption="A row per server and a column per agent. Open a server to see its settings; its secrets stay masked until you choose Reveal."
        />
      </Section>
      <Section id="secrets" title="Secrets stay hidden">
        <p>
          Environment values, headers and anything that looks like a key are masked. <strong>Reveal</strong> shows one
          value at a time, read from the agent's own file.
        </p>
      </Section>
      <Section id="sync" title="Keep them the same">
        <p>
          A sync group is a list of servers that should be the same in several places, with one place as the source. Choose{" "}
          <strong>Add a group</strong> to make one. The screen then shows what differs, and <strong>Fix drift</strong> shows
          the change before you apply it. Nothing runs by itself and nothing is deleted. A fix keeps the secret values a place already has.
        </p>
        <CodeBlock code="tether mcp sync --dry-run" lang="shell" />
      </Section>
      <Section id="terminal" title="Copy, edit and delete, in the terminal">
        <CodeBlock
          code={"tether mcp list\ntether mcp copy github --to codex\ntether mcp disable github\ntether mcp delete github"}
          lang="shell"
        />
        <p>
          Tether.ai writes a copied server in the target's own format. Only the MCP part of the file changes; your other
          settings and comments stay, and you see the difference before it is written. <Code>tether mcp edit --help</Code>{" "}
          shows how to change one. The servers of a plugin can only be viewed.
        </p>
        <p>Some agents run only local (stdio) servers. A remote server cannot be copied to them, and you are told why.</p>
      </Section>
    </DocPage>
  );
}
