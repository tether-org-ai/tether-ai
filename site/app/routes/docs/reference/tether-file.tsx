import { Code, Section, Table } from "../../../components/docs/blocks";
import { DocPage } from "../../../components/docs/DocPage";
import { FileTree } from "../../../components/docs/FileTree";
import { pageMeta } from "../../../meta";

export const meta = () => pageMeta("tether-file");

export default function TetherFile() {
  return (
    <DocPage id="tether-file">
      <p>
        A <Code>.tether</Code> file is a zip archive holding one session. It can be opened with any zip tool.
      </p>
      <Section id="layout" title="Inside the archive">
        <FileTree
          label="The files in a package"
          entries={[
            { name: "manifest.json", note: "who, when and from where; always first" },
            { name: "session.uir.json", note: "the session, with each message's original record" },
            { name: "media/", note: "images the session refers to" },
          ]}
        />
      </Section>
      <Section id="manifest" title="The manifest">
        <Table
          label="Manifest fields"
          head={["Field", "Holds"]}
          rows={[
            ["shared_by", "The name the sender chose; never an email unless typed"],
            ["shared_at", "When it was made"],
            ["note", "The sender's message, if any"],
            ["source", "The agent, its version and the session's id"],
            ["cwd", "The sender's working folder"],
            ["repo", "Remote address without credentials, branch, commit and uncommitted changes"],
            ["counts", "Messages, tool calls and images"],
            ["redactions", "How many pieces of text the sender hid"],
            ["files", "A hash of every file, checked when opened"],
          ]}
        />
      </Section>
      <Section id="checks" title="What is checked on opening">
        <p>
          The size (500 MB by default), that no entry reaches outside the archive, that there are no links, and that
          every hash matches. Opening adds nothing to any agent.
        </p>
      </Section>
    </DocPage>
  );
}
