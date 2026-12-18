import { Link } from "react-router";
import { Section } from "../../../components/docs/blocks";
import { DocPage } from "../../../components/docs/DocPage";
import { pageMeta } from "../../../meta";
import { href } from "../../../site-map";

export const meta = () => pageMeta("one-format");

export default function OneFormat() {
  return (
    <DocPage id="one-format">
      <p>
        Every agent stores conversations its own way. Tether.ai reads each into one neutral format, so one viewer, one
        search and one transfer work for all of them.
      </p>
      <Section id="holds" title="What the format holds">
        <p>
          The session's title, folder, account, models and dates; each message with who wrote it and when; and inside a
          message, its text, tool calls, tool results, thinking and images. Branches from rewinding stay.
        </p>
      </Section>
      <Section id="keeps" title="What is kept as it was">
        <p>
          Anything an agent writes that Tether.ai does not understand is carried along unchanged, so editing a session
          in its own agent loses nothing. The full shape is in the <Link to={href("uir")}>format reference</Link>.
        </p>
      </Section>
      <Section id="transfer" title="How a transfer uses it">
        <p>
          The source session is read into the neutral format, tool names are mapped to the target's, anything that cannot
          travel is listed, and the target agent writes a new session of its own. Then it is read back and compared.
        </p>
      </Section>
    </DocPage>
  );
}
