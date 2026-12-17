import { DocPage } from "../../components/docs/DocPage";
import { Section } from "../../components/docs/blocks";
import { pageMeta } from "../../meta";

export const meta = () => pageMeta("docs");

export default function DocsHome() {
  return (
    <DocPage id="docs">
      <p>
        Tether.ai puts the sessions, skills and MCP servers of your coding agents in one place on your own machine.
      </p>
      <Section id="start" title="Where to start">
        <p>Install it, create the admin account, and name your profiles.</p>
      </Section>
    </DocPage>
  );
}
