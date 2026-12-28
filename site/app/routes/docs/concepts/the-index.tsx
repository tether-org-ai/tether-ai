import { Path, Section } from "../../../components/docs/blocks";
import { CodeBlock } from "../../../components/docs/CodeBlock";
import { DocPage } from "../../../components/docs/DocPage";
import { pageMeta } from "../../../meta";

export const meta = () => pageMeta("the-index");

export default function TheIndex() {
  return (
    <DocPage id="the-index">
      <p>
        To list and search thousands of sessions quickly, Tether.ai keeps an index in <Path>~/.tether/index.db</Path>.
        Your agents' files remain the truth.
      </p>
      <Section id="live" title="It follows your files">
        <p>
          While the server runs, new and changed sessions appear by themselves within a few seconds. Only what changed is
          read again.
        </p>
      </Section>
      <Section id="rebuild" title="Delete it any time">
        <p>Rebuilding reads your agents' files from the start and loses nothing.</p>
        <CodeBlock code="tether index rebuild" lang="shell" />
        <p>If the index is ever damaged, Tether.ai builds it again by itself.</p>
      </Section>
      <Section id="kept" title="What is kept elsewhere">
        <p>
          Your admin account, your history of changes and who shared each imported session are in{" "}
          <Path>history.db</Path>, which is never rebuilt. Your settings are in <Path>config.toml</Path>.
        </p>
      </Section>
    </DocPage>
  );
}
