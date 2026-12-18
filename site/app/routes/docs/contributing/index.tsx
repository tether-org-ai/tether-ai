import { Link } from "react-router";
import { Code, Section } from "../../../components/docs/blocks";
import { CodeBlock } from "../../../components/docs/CodeBlock";
import { DocPage } from "../../../components/docs/DocPage";
import { REPO } from "../../../links";
import { pageMeta } from "../../../meta";
import { href } from "../../../site-map";

export const meta = () => pageMeta("contributing");

const file = (path: string) => `${REPO}/blob/main/${path}`;

export default function Contributing() {
  return (
    <DocPage id="contributing">
      <p>
        Tether.ai is open source under the MIT license. The app runs in containers with your code mounted, so you need
        only git, Docker with Compose, <Code>make</Code> and an editor.
      </p>
      <Section id="setup" title="Set up">
        <CodeBlock
          code={"git clone https://github.com/tether-org-ai/tether-ai && cd tether-ai\ngit switch dev\nmake setup\nmake dev"}
          lang="shell"
        />
        <p>
          <Code>make setup</Code> builds the development image and enables the git hooks. <Code>make dev</Code> serves
          the API on port 8765 and the web app on port 5173, both reloading when you save. <Code>make help</Code> lists
          the rest.
        </p>
      </Section>
      <Section id="change" title="Make a change">
        <p>
          Work goes on <Code>dev</Code>, one task per commit, with{" "}
          <a href="https://www.conventionalcommits.org/">Conventional Commits</a> messages, which drive versions and the
          changelog. Before you open a pull request, <Code>make check</Code> passes, the change is tested, and test data
          holds nothing real (<Code>tether dev scrub</Code> anonymises it).
        </p>
        <p>
          The details are in <a href={file("CONTRIBUTING.md")}>CONTRIBUTING.md</a>.
        </p>
      </Section>
      <Section id="design" title="The design records">
        <ul>
          <li>
            <a href={file("docs/SRS.md")}>Requirements</a>: what Tether.ai must do.
          </li>
          <li>
            <a href={file("docs/SDD.md")}>Design</a>: how it is built.
          </li>
          <li>
            <a href={file("docs/formats/README.md")}>Agent formats</a>: where each agent keeps its data.
          </li>
          <li>
            <a href={file("docs/engineering-handbook.md")}>Engineering handbook</a>: how the team works.
          </li>
        </ul>
      </Section>
      <Section id="next" title="Where to help">
        <p>
          <Link to={href("adapters")}>Write an adapter</Link> for another agent, or{" "}
          <Link to={href("website")}>improve this website</Link>.
        </p>
      </Section>
    </DocPage>
  );
}
