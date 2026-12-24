import { Link } from "react-router";
import { Code, Section } from "../../../components/docs/blocks";
import { CodeBlock } from "../../../components/docs/CodeBlock";
import { DocPage } from "../../../components/docs/DocPage";
import { pageMeta } from "../../../meta";
import { href } from "../../../site-map";
import { REPO } from "../../../links";

export const meta = () => pageMeta("faq");

export default function Faq() {
  return (
    <DocPage id="faq">
      <Section id="leaves" title="Does anything leave my machine?">
        <p>
          No. Tether.ai reads files that are already there, has no telemetry, loads nothing from the internet and keeps
          message text and secrets out of its logs. Only a handoff written by a model sends a session anywhere, and it
          asks first. See <Link to={href("privacy")}>privacy</Link>.
        </p>
      </Section>
      <Section id="t3" title="Is Tether.ai like T3 Code?">
        <p>
          No. T3 Code is a front end for running agents. Tether.ai doesn't run agents. It manages the sessions, skills,
          MCP servers and accounts they leave on your computer, and it works on the agents' own files, so you keep using
          Claude Code, Codex or Desktop as you do today. The two do different jobs and can be used together.
        </p>
      </Section>
      <Section id="break" title="Can it break my agents' files?">
        <p>
          Every change is checked, copied first and read back, and can be undone. See{" "}
          <Link to={href("safe-changes")}>safe changes</Link>.
        </p>
      </Section>
      <Section id="password" title="Why a password on my own machine?">
        <p>
          Because any web page you visit can send requests to <Code>127.0.0.1</Code>. See{" "}
          <Link to={href("sign-in")}>sign-in</Link>.
        </p>
      </Section>
      <Section id="missing" title="My sessions don't appear">
        <p>Check what Tether.ai found:</p>
        <CodeBlock code={"tether doctor\ntether list --agent claude"} lang="shell" />
        <p>
          <Code>doctor</Code> lists the profiles found and where it looked. The folders of each agent are on the{" "}
          <Link to={href("agents")}>agents pages</Link>. Add an unusual folder in Settings.
        </p>
      </Section>
      <Section id="terminal-count" title="Why does Claude Code in the terminal list more sessions?">
        <p>
          No session is missing. Claude Code's own list in the terminal shows every session file saved for a folder.
          Tether.ai shows your active sessions, as Claude Desktop does, so it leaves out two kinds of files:
        </p>
        <ul>
          <li>
            <strong>Archived sessions.</strong> Archiving a session in Claude Desktop hides it there, but its file stays
            on disk and the terminal still lists it.
          </li>
          <li>
            <strong>Older parts of a session.</strong> Claude Desktop sometimes continues a session in a new file.
            Tether.ai shows one session, with its newest part. The terminal lists each file, so the same title can appear
            more than once.
          </li>
        </ul>
        <p>Search still finds archived sessions. To list them too:</p>
        <CodeBlock code="tether list --archived --all" lang="shell" />
      </Section>
      <Section id="account" title="A session shows the wrong account">
        <p>
          See <Link to={href("accounts", "wrong")}>profiles and accounts</Link>.
        </p>
      </Section>
      <Section id="docker-paths" title="Docker shows paths like /host-home">
        <p>
          Add <Code>TETHER_HOME_MAP</Code>, as in the <Link to={href("docker", "paths")}>sample Compose file</Link>.
        </p>
      </Section>
      <Section id="bug" title="How do I report a bug?">
        <p>
          Open an <a href={`${REPO}/issues`}>issue on GitHub</a> with the output of <Code>tether doctor</Code>.{" "}
          <Code>tether doctor --bundle</Code> collects logs and settings without any session content. Report a security
          problem privately, as the <a href={`${REPO}/blob/main/SECURITY.md`}>security policy</a> explains.
        </p>
      </Section>
    </DocPage>
  );
}
