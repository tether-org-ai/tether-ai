import { Code, Path, Section } from "../../../components/docs/blocks";
import { DocPage } from "../../../components/docs/DocPage";
import { FileTree } from "../../../components/docs/FileTree";
import { pageMeta } from "../../../meta";

export const meta = () => pageMeta("data-folder");

export default function DataFolder() {
  return (
    <DocPage id="data-folder">
      <p>
        Tether.ai keeps its own files in <Path>~/.tether</Path>, or in the folder named by <Code>TETHER_HOME</Code>. Only
        your user can read it.
      </p>
      <Section id="contents" title="What is in it">
        <FileTree
          label="The data folder"
          entries={[
            {
              name: "~/.tether/",
              children: [
                { name: "config.toml", note: "your settings and profile names" },
                { name: "index.db", note: "the search index; safe to delete" },
                { name: "history.db", note: "the admin account and your history of changes" },
                { name: "snapshots/", note: "copies taken before changes" },
                { name: "plans/", note: "changes waiting for your approval" },
                { name: "inbox/", note: "packages you opened" },
                { name: "run/", note: "the server's process id and write lock" },
                { name: "logs/", note: "without message text or secrets" },
              ],
            },
          ]}
        />
      </Section>
      <Section id="backup" title="Back up and remove">
        <p>
          To move your settings and history to another machine, copy the folder. To remove Tether.ai completely,
          uninstall it and delete the folder. Your agents' files are not part of it.
        </p>
      </Section>
    </DocPage>
  );
}
