import { Code, Path, Section } from "../components/docs/blocks";
import { pageMeta } from "../meta";

export const meta = () => pageMeta("privacy");

export default function Privacy() {
  return (
    <div className="mx-auto max-w-[1200px] px-5 pt-10 pb-24 md:px-10">
      <article className="doc mx-auto">
        <h1>Privacy</h1>
        <p>
          Tether.ai reads private conversations and settings, so it is built to keep them on your machine. This page says
          what it reads, what it never opens and what it never sends.
        </p>
        <Section id="reads" title="What it reads">
          <p>
            The session files, skills folders and MCP settings that your coding agents already keep on your computer,
            and, to label accounts, the plain account details some agents record.
          </p>
        </Section>
        <Section id="never" title="What it never opens">
          <p>
            Login files and tokens, such as <Path>auth.json</Path> and <Path>.credentials.json</Path>, your system
            keyring, and the cookies and browser storage of desktop apps. They are refused by name, also through a link.
            Snapshots, logs and exports never include them.
          </p>
        </Section>
        <Section id="sends" title="What it sends">
          <p>
            Nothing. There is no telemetry, the app loads nothing from the internet, and its logs hold no message text or
            secrets. There is one exception you must turn on: a handoff written by a model sends the session to the
            provider you chose, after showing you the size and destination each time.
          </p>
          <p>A package you share goes only where you send it yourself.</p>
        </Section>
        <Section id="protects" title="Who can open it">
          <p>
            It listens on <Code>127.0.0.1</Code> by default, and every page needs your admin password. The password is stored
            only as a hash, sign-ins only as hashes, and repeated wrong passwords have to wait. Values that look like
            secrets are masked until you reveal them.
          </p>
        </Section>
        <Section id="website" title="This website">
          <p>
            No analytics, no cookies, no fonts or scripts from other sites. It is hosted on GitHub Pages, which keeps its
            own server logs.
          </p>
        </Section>
      </article>
    </div>
  );
}
