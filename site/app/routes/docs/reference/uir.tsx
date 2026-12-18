import { Code, Section, Table } from "../../../components/docs/blocks";
import { CodeBlock } from "../../../components/docs/CodeBlock";
import { DocPage } from "../../../components/docs/DocPage";
import { pageMeta } from "../../../meta";

export const meta = () => pageMeta("uir");

export default function Uir() {
  return (
    <DocPage id="uir">
      <p>
        The UIR (universal intermediate representation) is the neutral session format. Exporting a session as JSON gives
        you this shape.
      </p>
      <Section id="session" title="A session">
        <CodeBlock
          lang="json"
          code={`{
  "uir_version": "1.0",
  "id": "…",
  "source": { "agent": "claude", "agent_version": "…", "native_id": "…", "paths": ["…"] },
  "title": "Fix login test",
  "cwd": "/home/me/code/api",
  "account": null,
  "created_at": "2026-11-02T09:14:00Z",
  "updated_at": "2026-11-02T10:02:00Z",
  "messages": [],
  "passthrough": [],
  "dropped": []
}`}
        />
      </Section>
      <Section id="messages" title="Messages and blocks">
        <p>
          A message has an <Code>id</Code>, a <Code>parent_id</Code>, a role (<Code>user</Code>, <Code>assistant</Code>,{" "}
          <Code>system</Code> or <Code>tool</Code>), a time, a model, token usage where recorded, and a list of blocks.
          Parents make a tree; the active path runs from the first message to the newest leaf.
        </p>
        <Table
          label="Content blocks"
          head={["Block", "Holds"]}
          rows={[
            [<Code key="c">text</Code>, "The text"],
            [<Code key="c">tool_call</Code>, "A call id, the tool's name and its input"],
            [<Code key="c">tool_result</Code>, "The call id, the output and whether it failed"],
            [<Code key="c">thinking</Code>, "The text, and whether it is signed by the provider"],
            [<Code key="c">image</Code>, "A media type and a file or data"],
          ]}
        />
      </Section>
      <Section id="rules" title="Rules">
        <p>
          Every tool call has one result with the same id later on the active path. Native records that have no place in
          the format are kept in <Code>passthrough</Code>. What a transfer could not carry is listed in{" "}
          <Code>dropped</Code>, with the reason. New optional fields raise the minor version; removing or renaming one
          raises the major version.
        </p>
      </Section>
    </DocPage>
  );
}
