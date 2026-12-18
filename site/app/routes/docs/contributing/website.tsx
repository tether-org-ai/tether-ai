import { Code, Path, Section, Steps } from "../../../components/docs/blocks";
import { CodeBlock } from "../../../components/docs/CodeBlock";
import { DocPage } from "../../../components/docs/DocPage";
import { REPO } from "../../../links";
import { pageMeta } from "../../../meta";

export const meta = () => pageMeta("website");

export default function Website() {
  return (
    <DocPage id="website">
      <p>
        This site is a React app in <Path>site/</Path>, rendered to static pages. Every page is written by hand; nothing
        is generated from Markdown.
      </p>
      <Section id="run" title="Run it">
        <CodeBlock code={"cd site\npnpm install\npnpm dev"} lang="shell" />
        <p>
          Search needs the built site: <Code>pnpm build</Code> makes it in <Path>dist/</Path>.
        </p>
      </Section>
      <Section id="page" title="Add a page">
        <Steps>
          <li>
            Add an entry to <Path>app/site-map.ts</Path>: id, address, file, title, description, section and order.
          </li>
          <li>
            Write the file under <Path>app/routes/docs/</Path> with <Code>DocPage</Code> and <Code>Section</Code>.
          </li>
          <li>
            Link to other pages with <Code>href(id)</Code>, never with a typed address.
          </li>
          <li>Run the checks below.</li>
        </Steps>
        <CodeBlock code={"pnpm test\npnpm build\npnpm check\npnpm e2e"} lang="shell" />
        <p>
          The navigation, previous and next, the sitemap and the page's title all come from that one entry. The checks
          fail on a broken link, a missing description or a request to another site.
        </p>
      </Section>
      <Section id="publish" title="Publishing">
        <p>
          Merging into <Code>main</Code> a change under <Path>site/</Path> publishes the site to GitHub Pages. It does not
          wait for a release of the app. Start the commit message with <Code>docs(site):</Code> so it does not raise the
          app's version. The design is in <a href={`${REPO}/blob/main/site/docs/SDD.md`}>the website's design record</a>.
        </p>
      </Section>
    </DocPage>
  );
}
